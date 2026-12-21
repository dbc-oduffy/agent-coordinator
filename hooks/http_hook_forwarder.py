"""
coordinator.hooks.http_hook_forwarder -- the client library the in-process hook door
(`scripts/_inproc_door.py`) uses to find and call the engine's warm listener.

The module resolves the engine checkout onto `sys.path`, reads the engine's discovery record for
the routed clone to learn the listener's ephemeral port, and POSTs the hook body to it. It starts no
process and binds no port; importing it must stay light, so the engine and `http.client` are
imported only on the paths that need them.

Properties a future edit must keep:

  - **Re-reads discovery on every call, never caches the backend port.** The listener is
    ephemeral by design and the discovery record is rewritten on token rotation; a cached port is
    stale from the first respawn. Only the engine root, a pure function of the checkout, is cached,
    and `invalidate_engine_root` drops it when it demonstrably stops working.
  - **Dials the `127.0.0.1` literal, never `localhost`.** Dialling the name costs ~2s per call on
    dual-stack hosts. The literal comes from `http_listener.bind_host()`.
  - **Authors no guard policy.** Every verdict relayed is one the engine's own `_serve_line`
    returned; the engine's supervisor self-stamps the skew token, so none is minted or forwarded
    here.
  - **Below-warm rungs are durable.** `_record_rung` writes the invalidation row to
    `degrade_log_path()` using only the standard library, so it survives an unimportable engine.
"""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

__all__ = [
    "COOKIE_HEADER_NAME",
    "DEGRADE_LOG_PATH_ENV",
    "degrade_log_path",
]

#: Same cap `http_listener.py` applies to its own POST bodies.
MAX_BODY_BYTES = 1 << 20

#: How long the CONNECT leg may take before the backend is treated as unreachable. Small: the
#: backend is loopback-local and sub-millisecond when up.
_FORWARD_CONNECT_TIMEOUT_SECS = 2.0

#: How long the backend may spend RESPONDING once the socket is established. Deliberately an order
#: of magnitude above the connect bound and above the engine's own per-op dispatch budget (30 s),
#: because this leg measures guard EXECUTION, not transport: a live backend still serving an
#: expensive guard must never be reported as unreachable. `HTTPConnection(timeout=N)` applies N to
#: connect, send and read alike, which is why the two legs cannot share one number.
_FORWARD_READ_TIMEOUT_SECS = 45.0

#: Credential header the warm listener's cookie gate requires on every forwarded request
#: (`coordinator_core/warm/cookie.py` `COOKIE_HEADER`).
#:
#: Spelt as a literal rather than imported from the engine so this module keeps forwarding when
#: `coordinator_core` is unimportable; the value is pinned against the engine by
#: `test_http_hook_forwarder_cookie.py`.
COOKIE_HEADER_NAME = "X-Coordinator-Cookie"

#: Wall-clock ceiling on the bounded wait `_resolve_backend` spends re-reading discovery before it
#: reports no backend. Three seconds: this runs inside a `PreToolUse` hook on the hot path of every
#: Bash call, so the budget is set by the slowest host (a 15s hold is not defensible). A thread
#: blocked on `time.sleep` between reads consumes ~0 process time.
_BACKEND_WAIT_DEADLINE_SECS = 3.0

#: Gap between discovery re-reads inside the wait.
_BACKEND_WAIT_TICK_SECS = 0.1

#: Why a call that reached `_resolve_backend` got no backend. The arm is the coarse whose-bug-is-it
#: axis; the `CAUSE_*` below is the finer axis, one per return site. A cause never changes a
#: verdict.
DENY_ARM_NO_BACKEND = "no_backend"
DENY_ARM_SKEW = "skew"

#: Not a rung of any ladder -- a lifecycle event recorded on the degrade log so a reader sees the
#: engine root changing in the same timeline as the calls around it.
RUNG_ENGINE_ROOT_INVALIDATED = "engine_root_invalidated"

CAUSE_NO_ROUTING_KEY = "no_routing_key"
CAUSE_CLONE_UNRESOLVED = "clone_root_unresolvable"
CAUSE_NO_ENGINE_ROOT = "engine_root_unresolved"
CAUSE_ENGINE_UNIMPORTABLE = "coordinator_core_unimportable"
CAUSE_NOT_ENGINE_ROOT = "not_a_stamped_engine_root"
CAUSE_NO_DISCOVERY_RECORD = "no_discovery_record"
CAUSE_DISCOVERY_RAISED = "discovery_read_raised"
CAUSE_RECORD_MALFORMED = "record_not_a_dict"
CAUSE_RECORD_BAD_PORT = "record_port_missing_or_invalid"
CAUSE_NO_BIND_HOST = "bind_host_unresolvable"
CAUSE_SKEWED = "record_version_skewed"

#: Env var overriding where the rung records are persisted. Exists for tests; a deployment never
#: sets it.
DEGRADE_LOG_PATH_ENV = "COORDINATOR_FORWARDER_DEGRADE_LOG_PATH"

#: Cap on the rung record file before it is truncated and restarted. A bounded breadcrumb, not an
#: archive.
_DEGRADE_LOG_MAX_BYTES = 2 << 20

# Guards the stat/truncate/append sequence in `_record_rung` across threads.
_degrade_log_lock = threading.Lock()


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


_SCRIPTS_DIR = str(Path(__file__).resolve().parent / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

try:
    from _engine_root import (  # noqa: E402
        place_engine_root_on_path as _place_engine_root,
        resolve_agent_klabauter_root_with_provenance as _resolve_engine,
    )
except Exception:
    def _resolve_engine() -> "Tuple[Optional[str], str, str]":
        return None, "unresolved", "none"

    def _place_engine_root(root: str) -> str:
        return root


_engine_root_lock = threading.Lock()
_engine_root_cache: Optional[str] = None
_engine_root_provenance: Optional[Tuple[str, str]] = None
_engine_root_resolved_at: Optional[str] = None
_engine_root_last_reresolve: float = 0.0
_engine_discovery_path: Optional[str] = None

_ENGINE_ROOT_RERESOLVE_MIN_GAP_SECS = 30.0


def _ensure_engine_on_sys_path() -> bool:
    """Resolve the sibling engine checkout onto `sys.path`, caching the resolved root.

    Only the `sys.path` insertion is cached -- never the discovery record or the backend port,
    which this module re-reads on every call (see module docstring). Re-running the engine
    resolution ladder on every fire would spend real work (registry reads) for no benefit.

    The cache is invalidatable (`invalidate_engine_root`): a root cached here is the one piece of
    per-process state that can be wrong and stay wrong, because every discovery read is keyed on
    it (`read_discovery` hashes the resolved root to pick a per-clone svc dir).
    """
    with _engine_root_lock:
        return _ensure_engine_on_sys_path_locked() is not None


def _ensure_engine_on_sys_path_locked() -> Optional[str]:
    global _engine_root_cache, _engine_root_provenance, _engine_root_resolved_at
    if _engine_root_cache is not None:
        return _engine_root_cache
    root, resolution_class, provenance = _resolve_engine()
    if not root:
        return None
    _place_engine_root(root)
    _engine_root_cache = root
    _engine_root_provenance = (str(resolution_class), str(provenance))
    _engine_root_resolved_at = _utc_now()
    return root


def invalidate_engine_root(reason: str) -> bool:
    """Drop the cached engine root so the next resolution re-runs the ladder. Returns whether it
    actually dropped one.

    CALLED ONLY FROM THE FAILURE PATH, AND DEBOUNCED. The caller invokes this when the cached root
    has demonstrably stopped working -- it no longer passes `is_engine_root`, or no discovery
    record has appeared behind it -- never on a healthy call. Without the debounce a genuinely
    engine-less box would re-run the registry ladder on every Bash call on the machine.

    THE STALE `sys.path` ENTRY IS REMOVED, so a later, different root is not inserted behind a
    stale one. `sys.modules` is deliberately not evicted: tearing modules out from under live
    threads mid-request is a worse failure than a stale import.
    """
    global _engine_root_cache, _engine_root_provenance, _engine_root_resolved_at
    global _engine_root_last_reresolve, _engine_discovery_path
    now = time.monotonic()
    with _engine_root_lock:
        if _engine_root_cache is None:
            return False
        if now - _engine_root_last_reresolve < _ENGINE_ROOT_RERESOLVE_MIN_GAP_SECS:
            return False
        _engine_root_last_reresolve = now
        stale = _engine_root_cache
        _engine_root_cache = None
        _engine_root_provenance = None
        _engine_root_resolved_at = None
        _engine_discovery_path = None
        try:
            while stale in sys.path:
                sys.path.remove(stale)
        except ValueError:
            pass
    _record_rung(
        RUNG_ENGINE_ROOT_INVALIDATED,
        reason,
        "<none>",
        detail="dropped engine root {0}".format(stale),
        kind="lifecycle",
    )
    return True


def engine_root_snapshot() -> Dict[str, Optional[str]]:
    """What this process currently believes about the engine: the root, how the resolution ladder
    produced it, when, and which discovery file it reads. The one reader of that state."""
    with _engine_root_lock:
        provenance = _engine_root_provenance
        return {
            "engine_root": _engine_root_cache,
            "resolution_class": provenance[0] if provenance else None,
            "provenance": provenance[1] if provenance else None,
            "resolved_at": _engine_root_resolved_at,
            "discovery_path": _engine_discovery_path,
        }


def _resolved_engine_root() -> Optional[str]:
    """The engine root the resolution ladder answered with, or `None` if it answered nothing.

    DISCOVERY IS KEYED ON THE ENGINE ROOT, NEVER ON THE ROUTED CLONE. `supervisor.read_discovery`
    takes a *stamped engine build* (`is_engine_root`); a doctrine-repo clone is not one and never
    becomes one, so passing the routing key's value straight through returns `None` for every
    clone on every request.
    """
    with _engine_root_lock:
        return _ensure_engine_on_sys_path_locked()


def _record_is_skewed(record: "dict", root: Path) -> bool:
    """True when `record` names a listener whose engine has since been republished.

    A skewed listener is ALIVE and answers `GET /health` 200; only the fire itself discovers the
    skew, by which time `_serve_line` has answered ENGINE_SKEW (-32002) and the guard has NOT
    run. Classifying at the read is what lets this be a no-backend case instead of a verdict.

    Resolved by name at call time, public alias preferred, private name as fallback. THE FALLBACK
    IS NOT VESTIGIAL AND MUST NOT BE COLLAPSED INTO A HARD CALL: hooks and the engine are
    provisioned by separate layers, so a clone can resolve an engine older than this one, and a
    hard call would raise on it. Degrading to not-skewed is strictly better.
    """
    mod = _sup_mod()
    fn = getattr(mod, "record_is_skewed", None) or getattr(mod, "_record_is_skewed", None)
    if fn is None:
        return False
    try:
        return bool(fn(record, root))
    except Exception:
        return False


def _sup_mod() -> "Any":
    from coordinator_core.warm import supervisor as _supervisor

    return _supervisor


def degrade_log_path() -> Path:
    """Where THIS module writes its own durable rung records.

    Deliberately not the engine's `warm/degrade.jsonl`: this record is written when the engine
    could not be imported or could not run, the one condition under which reaching for the
    engine's telemetry writer is guaranteed to fail. The path resolves through `CLAUDE_HOME`, then
    `~/.claude`, and needs nothing but the standard library.
    """
    override = os.environ.get(DEGRADE_LOG_PATH_ENV)
    if override and override.strip():
        return Path(override.strip())
    base = os.environ.get("CLAUDE_HOME") or str(Path.home())
    return Path(base) / ".claude" / "http-hook-forwarder-degrade.jsonl"


def _record_rung(
    rung: str,
    cause: str,
    hook_event_name: str,
    detail: str = "",
    kind: str = "rung",
) -> None:
    """Append one durable, attributable row to the degrade log. Never raises.

    `kind` DISCRIMINATES THE ROW SHAPE (`rung` | `lifecycle` | `marker`). The `rung` key is
    populated ONLY when `kind == "rung"`; the other two kinds carry their identifier under `event`
    instead, so a reader filtering on `rung` never has to know the other shapes exist.

    `cause` IS THE MACHINE-READABLE TOKEN, NEVER PROSE: a `CAUSE_*`/arm constant or a short reason
    string.

    TRUNCATED, NEVER ROTATED. This sits on a hot path, so it must not grow without bound and must
    not pay for a rotation dance. When the file exceeds the cap it is truncated and restarted with
    a marker row.
    """
    try:
        path = degrade_log_path()
        row = {
            "at": _utc_now(),
            "kind": kind,
            "cause": cause,
            "hook_event_name": hook_event_name,
            "pid": os.getpid(),
        }
        if kind == "rung":
            row["rung"] = rung
        else:
            row["event"] = rung
        if detail:
            row["detail"] = detail[:500]
        line = json.dumps(row, sort_keys=True) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        with _degrade_log_lock:
            try:
                if path.stat().st_size > _DEGRADE_LOG_MAX_BYTES:
                    path.write_text(
                        json.dumps(
                            {"at": _utc_now(), "kind": "marker", "cause": "degrade log capped"}
                        )
                        + "\n",
                        encoding="utf-8",
                    )
            except OSError:
                pass
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
    except Exception:
        return


def _normalize_clone_root(raw: str) -> Optional[Path]:
    """Resolve the routing-key value to a clone root `Path`, or `None` when it does not name a
    real clone -- never a prefix match, never a best-effort pick.

    Accepts either the repo root or `<repo root>/coordinator`: a value whose final path segment is
    literally `coordinator` is folded back to its parent. This is a structural check on the
    value's own last segment, never a substring/prefix match against anything else.

    The resolved path must actually exist and be a directory; a value that resolves to nothing on
    disk resolves to no clone.
    """
    value = raw.strip()
    if not value:
        return None
    try:
        candidate = Path(value)
    except (TypeError, ValueError):
        return None
    if candidate.name == "coordinator":
        candidate = candidate.parent
    try:
        if not candidate.is_dir():
            return None
    except OSError:
        return None
    return candidate


def _wait_for_discovery(
    supervisor,
    engine_root: Path,
    predicate,
    deadline_secs: float = _BACKEND_WAIT_DEADLINE_SECS,
    tick_secs: float = _BACKEND_WAIT_TICK_SECS,
) -> Any:
    """Re-read the discovery record until `predicate(record)` accepts one, or the deadline lapses.

    Returns the accepted record, or the last record read (possibly `None`) when the deadline
    lapses -- the caller decides what a rejected record means. Never raises: `read_discovery` is
    documented never to raise, and the belt-and-braces `except` mirrors the caller's.

    NEGATIVE SPEC -- A TICK RE-READS DISCOVERY AND NOTHING ELSE. No `ensure_listener`, no
    `check_health`, no skew recompute, no spawn. That restraint is the entire basis for calling
    this wait cheap: re-entering `ensure_listener` per tick would turn a blocked wait into a spawn
    amplifier on the hottest path on the box. EXACTLY ONE SPAWN TRIGGER PER REQUEST, at ladder
    entry, from the `ensure_listener` call the caller already makes.
    """
    record = None
    deadline = time.monotonic() + max(0.0, deadline_secs)
    while True:
        try:
            record = supervisor.read_discovery(engine_root)
        except Exception:
            record = None
        if record is not None and predicate(record):
            return record
        if time.monotonic() >= deadline:
            return record
        time.sleep(tick_secs)


_ensure_listener_lock = threading.Lock()
_ensure_listener_last_at: float = 0.0

#: Minimum gap between two `ensure_listener` calls from THIS process, across threads.
#:
#: `ensure_listener` health-checks and, when nothing answers, best-effort spawns a detached
#: interpreter, and the engine's own `should_spawn` returns True unconditionally while the
#: discovery record is absent. One trigger per request against a down backend would mean one
#: interpreter start per Bash call. The point of the trigger is that a listener exists for a LATER
#: call, so one attempt every few seconds recovers a downed listener just as surely. Process-local
#: on purpose: nothing that can itself fail on the hot path.
_ENSURE_LISTENER_MIN_GAP_SECS = 5.0


def _ensure_listener_debounced(supervisor, engine_root: Path) -> None:
    """`supervisor.ensure_listener(engine_root)`, at most once per `_ENSURE_LISTENER_MIN_GAP_SECS`.

    Never raises: the call it wraps is already best-effort.
    """
    global _ensure_listener_last_at
    now = time.monotonic()
    with _ensure_listener_lock:
        if now - _ensure_listener_last_at < _ENSURE_LISTENER_MIN_GAP_SECS:
            return
        _ensure_listener_last_at = now
    try:
        supervisor.ensure_listener(engine_root)
    except Exception:
        return


def _resolve_backend(
    clone_root_header: Optional[str],
) -> Tuple[Optional[Tuple[str, int, str, Optional[str]]], Optional[str], Optional[str]]:
    """Fresh discovery read for THIS request -- never cached across requests (module docstring).

    `clone_root_header` is the raw routing-key value (or `None`/empty when absent). Missing,
    blank/whitespace, or present but unresolvable to a real clone all return a `None` backend.

    Returns `(backend, arm, cause)`. `backend` is `(host, port, hook_path, cookie)` for a
    discovery record that names a plausible live listener, or `None` when there is nothing to
    forward to: no routing key, no engine root resolvable, the engine package itself unimportable,
    no discovery record published for the routed clone, or a record missing/malforming the fields a
    forward needs. `arm` is `None` when `backend` resolved, and otherwise `DENY_ARM_NO_BACKEND` or,
    for the skewed-record case, `DENY_ARM_SKEW`; `cause` is the matching `CAUSE_*`.
    """
    if not clone_root_header or not clone_root_header.strip():
        return None, DENY_ARM_NO_BACKEND, CAUSE_NO_ROUTING_KEY
    clone_root = _normalize_clone_root(clone_root_header)
    if clone_root is None:
        return None, DENY_ARM_NO_BACKEND, CAUSE_CLONE_UNRESOLVED

    engine_root = _resolved_engine_root()
    if not engine_root:
        return None, DENY_ARM_NO_BACKEND, CAUSE_NO_ENGINE_ROOT
    try:
        from coordinator_core.warm import cookie as _cookie
        from coordinator_core.warm import http_listener as _http_listener
        from coordinator_core.warm import supervisor as _supervisor
    except Exception:
        return None, DENY_ARM_NO_BACKEND, CAUSE_ENGINE_UNIMPORTABLE

    try:
        stamped = _supervisor.is_engine_root(Path(engine_root))
    except Exception:
        stamped = False
    if not stamped:
        invalidate_engine_root(CAUSE_NOT_ENGINE_ROOT)
        return None, DENY_ARM_NO_BACKEND, CAUSE_NOT_ENGINE_ROOT

    _note_discovery_path(_supervisor, engine_root)

    try:
        record = _supervisor.read_discovery(Path(engine_root))
        if record is None:
            # NO BACKEND IS A TRIGGER, NOT JUST A VERDICT. `ensure_listener` is the engine's own
            # autostart entry: it NEVER WAITS, returns `None` this call, and best-effort spawns
            # one for the next. Without it, a single engine republish is a permanent outage
            # rather than one cold call: the republish rotates `engine_sha`, the skew check
            # evicts the stale record, and nothing else writes a new one.
            #
            # ORDERED AFTER THE READ, DELIBERATELY. `ensure_listener` health-checks and may
            # spawn; calling it ahead of the read spends that on EVERY fire. The happy path must
            # cost one discovery read and nothing else.
            #
            # AND THE SPAWN IT TRIGGERS TAKES TIME, so a single re-read behind it asks the
            # question before the answer can exist. The wait below ticks on discovery reads
            # alone, per `_wait_for_discovery`'s negative spec.
            _ensure_listener_debounced(_supervisor, Path(engine_root))
            record = _wait_for_discovery(
                _supervisor, Path(engine_root), lambda rec: not _record_is_skewed(rec, Path(engine_root))
            )

        # SKEW IS THE SAME FACT AS ABSENCE, arriving as a record that parses. `read_discovery`
        # does no version check, so a skewed record is not `None` and would sail past the branch
        # above; the listener is alive, so a refused dial never fires either. Forwarding it buys
        # one unguarded Bash call per republish.
        if record is not None and _record_is_skewed(record, Path(engine_root)):
            _ensure_listener_debounced(_supervisor, Path(engine_root))
            record = _wait_for_discovery(
                _supervisor, Path(engine_root), lambda rec: not _record_is_skewed(rec, Path(engine_root))
            )
            if record is not None and _record_is_skewed(record, Path(engine_root)):
                # COUNTED, BECAUSE IT WAS INVISIBLE: the arm names it; it never changes the
                # verdict.
                return None, DENY_ARM_SKEW, CAUSE_SKEWED
    except Exception:
        return None, DENY_ARM_NO_BACKEND, CAUSE_DISCOVERY_RAISED
    if not isinstance(record, dict):
        if record is None:
            invalidate_engine_root(CAUSE_NO_DISCOVERY_RECORD)
            return None, DENY_ARM_NO_BACKEND, CAUSE_NO_DISCOVERY_RECORD
        return None, DENY_ARM_NO_BACKEND, CAUSE_RECORD_MALFORMED

    port = record.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or port <= 0:
        return None, DENY_ARM_NO_BACKEND, CAUSE_RECORD_BAD_PORT

    hook_path = record.get("hook_path")
    if not isinstance(hook_path, str) or not hook_path:
        hook_path = "/hook"

    try:
        host = _http_listener.bind_host()
    except Exception:
        return None, DENY_ARM_NO_BACKEND, CAUSE_NO_BIND_HOST
    if not isinstance(host, str) or not host:
        return None, DENY_ARM_NO_BACKEND, CAUSE_NO_BIND_HOST

    # BEST-EFFORT, AND DELIBERATELY NOT A FAILURE ON ABSENCE. The listener's cookie gate refuses an
    # uncredentialed caller with a bare 401, so this header is required against any gated backend.
    # But failing HERE when the cookie cannot be read would invent a new box-wide outage: one
    # unreadable file and every Bash call fails, including against a backend that never wanted a
    # cookie. A gated backend plus an unreadable cookie still ends in the backend's refusal; what
    # best-effort buys is only the ungated case.
    #
    # `cookie.read` is documented never to raise and to return `None` for missing/unreadable; the
    # `except` is belt-and-braces against an engine-side regression.
    try:
        cookie_value = _cookie.read(Path(engine_root))
    except Exception:
        cookie_value = None

    return (host, port, hook_path, cookie_value), None, None


def _note_discovery_path(supervisor, engine_root: str) -> None:
    """Memoise WHICH FILE this process reads for discovery, once per resolved root.

    `svc_dir` is keyed by a hash of the resolved engine root, so two roots resolve two different
    `warm-http.json` files. A process resolving a different root than the running listener reads a
    different file and reports a stable, self-consistent absence while a healthy listener answers.
    Recording the resolved path makes that comparison a diff of two strings.

    Memoised because it is a pure function of the root, which changes only across an
    invalidation -- `invalidate_engine_root` clears this with it. Best-effort and silent: an
    engine too old to expose `discovery_path` must not take the hot path down over a log field.
    """
    global _engine_discovery_path
    if _engine_discovery_path is not None:
        return
    try:
        resolved = str(supervisor.discovery_path(Path(engine_root)))
    except Exception:
        return
    with _engine_root_lock:
        if _engine_discovery_path is not None or engine_root != _engine_root_cache:
            return
        _engine_discovery_path = resolved


def _compute_plugin_root(clone_root: Path) -> Optional[Path]:
    """Pick the plugin root under `clone_root`, probing for the `snippets/` ARTIFACT, never for
    bare directory existence.

    Two on-disk shapes, same two `provision_report.resolve_plugin_root`'s own rung 2 probes: a
    dev clone nests plugin content under `coordinator/` (`<clone_root>/coordinator`); a
    marketplace/OSS-mirror clone holds it directly (`<clone_root>`). Checked in that order. A
    bare `is_dir()` probe would return the first candidate that merely EXISTS -- on this fleet's
    dev-clone install that is a real directory holding only `bin`, composing empty contract
    blocks everywhere (see `resolve_plugin_root`'s own docstring). Probing for `snippets/`
    avoids that trap.
    """
    for candidate in (clone_root / "coordinator", clone_root):
        try:
            if (candidate / "snippets").is_dir():
                return candidate
        except OSError:
            continue
    return None


#: Exactly `hook_http.FORWARDED_ENV_PREFIXES`. A caller's environment is not forwarded
#: wholesale; only these four prefixes are guard-relevant, and widening this tuple puts
#: unrelated session state on the wire.
_FORWARDED_ENV_PREFIXES = (
    "COORDINATOR_ALLOW_",
    "COORDINATOR_OVERRIDE_",
    "COORDINATOR_PROBE_",
    "COORDINATOR_SCOPE_",
)


def _with_injected_plugin_root(body: bytes, clone_root_header: Optional[str]) -> bytes:
    """Inject a `plugin_root` this module computed onto `body`, or hand `body` back byte-for-
    byte unchanged when it should not.

    The engine expects `plugin_root` as a body field the CALLER computes, never the resident
    engine itself -- the engine's own caller-context fallback reads its ambient environment,
    frozen to whichever session booted it. This function is the caller-side half: it has access to
    the per-request routing key the engine never sees.

    DEGRADE TO TODAY'S BEHAVIOUR, NEVER TO A WRONG VALUE. Every failure mode below returns
    `body` untouched, so a miss here falls through to the engine's existing fallback ladder
    rather than injecting a value that could point the governed-surfaces manifest read at the
    wrong clone:

      - no routing key, or a blank one
      - `body` does not parse as a JSON object
      - `body` already carries a non-empty `plugin_root` -- this function is a fallback author,
        never an authority that overrides a caller-supplied value
      - the key does not normalize to a real clone root (`_normalize_clone_root`)
      - neither on-disk candidate under that clone root carries `snippets/`
      - the re-serialized body would exceed `MAX_BODY_BYTES`
    """
    if not clone_root_header or not clone_root_header.strip():
        return body
    try:
        obj = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return body
    if not isinstance(obj, dict):
        return body
    existing = obj.get("plugin_root")
    if isinstance(existing, str) and existing.strip():
        return body

    clone_root = _normalize_clone_root(clone_root_header)
    if clone_root is None:
        return body
    plugin_root = _compute_plugin_root(clone_root)
    if plugin_root is None:
        return body

    obj["plugin_root"] = str(plugin_root)
    try:
        new_body = json.dumps(obj).encode("utf-8")
    except (TypeError, ValueError):
        return body
    if len(new_body) > MAX_BODY_BYTES:
        return body
    return new_body


def _apply_registration_op(backend_hook_path: str, incoming_path: Optional[str]) -> str:
    """Carry the per-registration op from the INCOMING url onto the backend path.

    The listener routes `/hook/<namespace>.<name>` to that op, while a bare `/hook` is dispatched
    by `hook_event_name`, and `PostToolUse` has no event-level dispatch -- so a registration's op
    segment must reach the backend.

    NEGATIVE SPEC -- a bare or unrecognized path must change NOTHING. The op segment is taken only
    when the incoming path has one and it looks like an op (`<namespace>.<name>`); anything else
    falls through to the discovery record's own `hook_path` untouched. This function never invents
    a segment the caller did not send.
    """
    op = _registration_op(incoming_path)
    if op is None:
        return backend_hook_path
    return backend_hook_path.rstrip("/") + "/" + op


def _registration_op(incoming_path: Optional[str]) -> Optional[str]:
    """The `<namespace>.<name>` op segment of an incoming url, or `None` for a bare/odd path."""
    if not incoming_path:
        return None
    op = incoming_path.split("?", 1)[0].split("#", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    if not op or "." not in op:
        return None
    return op


_PLAIN_PATH_RE = re.compile(r"[\x21-\x7e]+")
_PLAIN_HEADER_VALUE_RE = re.compile(r"[\x20-\x7e]+")
_STATUS_LINE_RE = re.compile(rb"HTTP/1\.[01] ([2-5][0-9]{2})(?: [^\r\n]*)?")
_HEADER_LINE_RE = re.compile(rb"([!#$%&'*+.^_`|~0-9A-Za-z-]+):[ \t]*([^\r\n]*?)[ \t]*")
_HEADER_END_RE = re.compile(rb"\r?\n\r?\n")
_MAX_REPLY_HEAD_BYTES = 65536


def _plain_socket_request(
    host: object, port: object, hook_path: object, body: object, cookie_value: object
) -> Optional[bytes]:
    """The request bytes `http.client` would send, or `None` when the call must go through `http.client`.

    `None` means the host is not an IPv4 literal, or the path or cookie holds a character
    `http.client` would reject or encode differently.
    """
    if not (isinstance(host, str) and isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536):
        return None
    if not (isinstance(hook_path, str) and isinstance(body, (bytes, bytearray))):
        return None
    if not _PLAIN_PATH_RE.fullmatch(hook_path):
        return None
    if cookie_value and not (isinstance(cookie_value, str) and _PLAIN_HEADER_VALUE_RE.fullmatch(cookie_value)):
        return None
    try:
        socket.inet_pton(socket.AF_INET, host)
    except (OSError, ValueError):
        return None
    host_header = host if port == 80 else "%s:%d" % (host, port)
    lines = [
        "POST %s HTTP/1.1" % hook_path,
        "Host: %s" % host_header,
        "Accept-Encoding: identity",
        "Content-Type: application/json",
        "Content-Length: %d" % len(body),
    ]
    if cookie_value:
        lines.append("%s: %s" % (COOKIE_HEADER_NAME, cookie_value))
    return ("\r\n".join(lines) + "\r\n\r\n").encode("ascii") + bytes(body)


def _replay_into_http_client(sock: socket.socket, already_read: bytes) -> Tuple[int, bytes]:
    """Parse the reply with `http.client`, fed the bytes already read plus the rest of `sock`.

    Never resends the request. Raises what `http.client` raises for the same stream.
    """
    import http.client
    import io

    class _Replay(io.RawIOBase):
        def __init__(self) -> None:
            self._pending = already_read

        def readable(self) -> bool:
            return True

        def readinto(self, buf: Any) -> int:
            if self._pending:
                n = min(len(buf), len(self._pending))
                buf[:n] = self._pending[:n]
                self._pending = self._pending[n:]
                return n
            return sock.recv_into(buf)

    class _ReplaySocket:
        def makefile(self, *_args: Any, **_kwargs: Any) -> Any:
            return io.BufferedReader(_Replay())

    resp = http.client.HTTPResponse(_ReplaySocket(), method="POST")  # type: ignore[arg-type]
    resp.begin()
    return resp.status, resp.read()


def _forward_over_socket(sock: socket.socket, request: bytes) -> Tuple[int, bytes]:
    """Send `request` and read the reply; only the plain reply the listener sends is parsed here."""
    sock.sendall(request)
    data = b""
    head_end = None
    while head_end is None:
        if len(data) > _MAX_REPLY_HEAD_BYTES:
            return _replay_into_http_client(sock, data)
        chunk = sock.recv(65536)
        if not chunk:
            return _replay_into_http_client(sock, data)
        data += chunk
        head_end = _HEADER_END_RE.search(data)
    head, rest = data[: head_end.start()], data[head_end.end():]
    if head_end.group() != b"\r\n\r\n" or b"\n" in head.replace(b"\r\n", b""):
        return _replay_into_http_client(sock, data)
    first, *header_lines = head.split(b"\r\n")
    status_match = _STATUS_LINE_RE.fullmatch(first)
    if status_match is None or status_match.group(1) in (b"204", b"304"):
        return _replay_into_http_client(sock, data)
    lengths = []
    for line in header_lines:
        parsed = _HEADER_LINE_RE.fullmatch(line)
        if parsed is None:
            return _replay_into_http_client(sock, data)
        name = parsed.group(1).lower()
        if name == b"transfer-encoding":
            return _replay_into_http_client(sock, data)
        if name == b"content-length":
            lengths.append(parsed.group(2))
    if len(lengths) != 1 or not lengths[0].isdigit() or not lengths[0].isascii():
        return _replay_into_http_client(sock, data)
    expected = int(lengths[0])
    while len(rest) < expected:
        chunk = sock.recv(65536)
        if not chunk:
            import http.client

            raise http.client.IncompleteRead(rest, expected - len(rest))
        rest += chunk
    return int(status_match.group(1)), rest[:expected]


def _forward(
    host: str, port: int, hook_path: str, body: bytes, cookie_value: Optional[str] = None
) -> Tuple[int, bytes]:
    """POST `body` to the listener; returns `(status, reply body)`.

    A plain TCP socket carries the call when the host is an IPv4 literal and the reply is the plain
    one the listener sends. Every other shape runs through `http.client`, imported at that moment.
    """
    request = _plain_socket_request(host, port, hook_path, body, cookie_value)
    if request is None:
        return _forward_with_http_client(host, port, hook_path, body, cookie_value)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(_FORWARD_CONNECT_TIMEOUT_SECS)
        sock.connect((host, port))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(_FORWARD_READ_TIMEOUT_SECS)
        return _forward_over_socket(sock, request)
    finally:
        sock.close()


def _forward_with_http_client(
    host: str, port: int, hook_path: str, body: bytes, cookie_value: Optional[str] = None
) -> Tuple[int, bytes]:
    from http.client import HTTPConnection

    headers = {"Content-Type": "application/json", "Content-Length": str(len(body))}
    if cookie_value:
        headers[COOKIE_HEADER_NAME] = cookie_value
    conn = HTTPConnection(host, port, timeout=_FORWARD_CONNECT_TIMEOUT_SECS)
    try:
        # CONNECT UNDER THE SHORT BOUND, READ UNDER THE LONG ONE. `connect()` is called
        # explicitly rather than left to `request()` so the socket exists before the deadline is
        # widened; re-arming it afterwards is what stops the read leg inheriting the down-case
        # bound (see `_FORWARD_READ_TIMEOUT_SECS`). `conn.sock` is None only if `connect()`
        # raised, which this function deliberately does not catch.
        conn.connect()
        if conn.sock is not None:
            conn.sock.settimeout(_FORWARD_READ_TIMEOUT_SECS)
        conn.request("POST", hook_path, body=body, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        return resp.status, data
    finally:
        conn.close()
