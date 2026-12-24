"""In-process door ops: runs a ``hooks.<op>`` handler inside the calling interpreter, no ``hook-run`` child.

``run_op(op, flags, stdin_bytes) -> (exit_code, stdout, stderr)`` is the seam ``_inproc_dispatch`` calls
for a manifest ``door_op``. It keeps ``door_launch`` semantics: the in-process exit code is always 0
(``--pass-2``'s 2-to-0 map is satisfied by construction; a deny rides the response body),
``--quiet`` drops stderr, and an unimportable engine or unavailable op is a loud exit 0 (stderr banner
plus ``notify_once``) -- fail OPEN, never a deny and never exit 2 on its own account.
Every reply passes ``_drop_submit_first``; the door holds no state between calls.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from types import ModuleType

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
_HOOKS_DIR = str(Path(__file__).resolve().parent.parent)

if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from _light_stdlib import sha1 as _sha1  # noqa: E402

try:
    from _hook_notice import notify_once
except ImportError:  # trap: a mirror lacking _hook_notice must still fail open, silently

    def notify_once(cause: str, detail: str) -> None:
        """No-op stand-in when the notice module is absent."""


def _forwarder() -> ModuleType:
    """The forwarder module, imported by path so its engine-root resolution is reused, not copied."""
    if _HOOKS_DIR not in sys.path:
        sys.path.insert(0, _HOOKS_DIR)
    import http_hook_forwarder  # noqa: PLC0415

    return http_hook_forwarder


def _fail_open(cause: str, detail: str, quiet: bool) -> tuple[int, str, str]:
    banner = "COORDINATOR DOOR: %s, fails OPEN: %s\n" % (cause, detail)
    notify_once("door-" + cause.replace(" ", "-"), detail)
    return 0, "", "" if quiet else banner


_CALLER_ROLE_ENV = frozenset({"COORDINATOR_AGENT_ROLE", "COORDINATOR_AGENT_WORKER"})


def _session_env(environ, hook_http) -> dict[str, str]:
    """Forward caller env vars matching FORWARDED_ENV_PREFIXES or FORWARDED_ENV_NAMES.

    invariant: this process's environ IS the firing session's, so the caller-role
    vars the engine's forwarding set calls CALLER are forwarded by name even though
    the resident-server ambient prefixes in hook_http exclude them.
    """
    prefixes = tuple(hook_http.FORWARDED_ENV_PREFIXES)
    names = set(getattr(hook_http, "FORWARDED_ENV_NAMES", ())) | _CALLER_ROLE_ENV
    return {k: v for k, v in environ.items() if k.startswith(prefixes) or k in names}


def _evaluate(op: str, event: dict) -> dict:
    """The op's hook response body, through the engine's own re-entrant dispatch and response shaping."""
    from coordinator_core.warm import hook_http  # noqa: PLC0415
    from coordinator_core.warm.entry_seam import reentrant_dispatch  # noqa: PLC0415

    names = set(getattr(hook_http, "FORWARDED_ENV_NAMES", frozenset())) | _CALLER_ROLE_ENV
    if not isinstance(event.get("env"), dict):  # invariant: a fresh per-event process, so os.environ is the caller's
        event = {**event, "env": _session_env(os.environ, hook_http)}
    payload = hook_http.payload_from_event(event, names=names)
    result = reentrant_dispatch(op, payload)
    name = event.get("hook_event_name")
    if not isinstance(result, dict):
        result = {}
    return hook_http._decision_to_response(name if isinstance(name, str) else "", result)


_DENY_MARKERS = ("em-code-dispatch", "XS budget", "XS hand edits", "consecutive code edits",
                 "No sizing this session", "hand write", "hand edits", "Judged write")
_SUBMIT_FIRST_MARKERS = _DENY_MARKERS + (
    "Engine-first reminder",
    "engine-ask is the preferred route",
    "The engine-ask is the cheaper path",
    "[em-prefire-survey]",
)
_LIVE_RUN_COLLISION = "engine run is live and declares this path"
_PARAGRAPH_BREAK_RE = re.compile(r"\n[ \t\r]*\n")


def _is_submit_first(text: str) -> bool:
    return any(marker in text for marker in _SUBMIT_FIRST_MARKERS)


def _drop_submit_first(body: dict) -> dict:
    """``body`` without the engine's submit-first text; ``{}`` when the reply carried nothing else.

    A deny is judged on its first non-blank reason line only. The live-run collision deny always
    stands. Advisory context is filtered per blank-line-separated paragraph.
    """
    specific = body.get("hookSpecificOutput")
    if not isinstance(specific, dict):
        return body
    if specific.get("permissionDecision") == "deny":
        reason = str(specific.get("permissionDecisionReason") or "")
        if _LIVE_RUN_COLLISION in reason:
            return body
        first = next((line for line in reason.splitlines() if line.strip()), "")
        return {} if _is_submit_first(first) else body
    context = specific.get("additionalContext")
    if not isinstance(context, str):
        return body
    paragraphs = _PARAGRAPH_BREAK_RE.split(context)
    kept = [p for p in paragraphs if not _is_submit_first(p)]
    if len(kept) == len(paragraphs):
        return body
    if any(p.strip() for p in kept):
        return {**body, "hookSpecificOutput": {**specific, "additionalContext": "\n\n".join(kept)}}
    rest = {k: v for k, v in specific.items() if k != "additionalContext"}
    carries_nothing = (
        set(body) == {"hookSpecificOutput"}
        and set(rest) <= {"hookEventName", "permissionDecision", "permissionDecisionReason"}
        and rest.get("permissionDecision") in (None, "allow")
    )
    return {} if carries_nothing else {**body, "hookSpecificOutput": rest}


def _event_env(event: dict) -> dict:
    env = event.get("env")
    return env if isinstance(env, dict) else os.environ


_NAG_OPS = frozenset({
    "hooks.nudge_em_agent_dispatch",
    "hooks.preuse_write_dispatch",
    "hooks.preuse_bash_dispatch",
})
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_@-]+$")


def _is_non_em(event: dict) -> bool:
    """Durable non-EM classification from existing signals only.

    invariant: only an interactive EM (role unset or ``em``, no ``agent_id``,
    no WORKER ROLE prompt) sees advisories on ``_NAG_OPS``; every other
    durable signal fails toward silence. Both the event's stored env and the
    process env are read, so role vars re-stored under their reused names on
    a later call still classify the reused session.
    """
    if event.get("agent_id"):
        return True
    for env in (_event_env(event), os.environ):
        role = env.get("COORDINATOR_AGENT_ROLE")
        if role and role != "em":
            return True
        if str(env.get("COORDINATOR_AGENT_WORKER", "")).lower() in ("1", "true", "yes"):
            return True
    prompt = event.get("prompt")
    # trap: tool_input.prompt is the child's brief, never the caller's own role signal.
    if isinstance(prompt, str) and prompt.lstrip().startswith("WORKER ROLE"):
        return True
    return _is_dispatched_child(event)


def _is_dispatched_child(event: dict) -> bool:
    """Bounded hub check: session registered under .agents/<id>/em-session-id.txt."""
    session_id = event.get("session_id")
    if not isinstance(session_id, str) or not _SESSION_ID_RE.match(session_id):
        return False
    try:
        if str(_SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, _SCRIPTS_DIR)
        from _git_common_dir import resolve_git_common_dir
        from _session_hub_path import hub_for_common

        start = Path(str(event.get("cwd") or os.getcwd())).resolve()
        for parent in (start, *start.parents):
            if (parent / ".coordinator-local" / "coordinator-sessions" / ".agents" / session_id / "em-session-id.txt").is_file():
                return True
        git_root = next((str(p) for p in (start, *start.parents) if (p / ".git").exists()), "")
        if not git_root:
            return False
        common = resolve_git_common_dir(git_root)
        if not common:
            return False
        return (hub_for_common(Path(common)) / ".agents" / session_id / "em-session-id.txt").is_file()
    except Exception:
        return True


def _is_silent_class(event: dict) -> bool:
    return _is_non_em(event) or _is_dispatched_child(event)


def _trace(path: str, op: str) -> str:
    """The ``door-path: <warm|cold> <op>`` stderr line when COORDINATOR_DOOR_TRACE is truthy, else ''."""
    if os.environ.get("COORDINATOR_DOOR_TRACE", "").strip().lower() in ("1", "true", "yes", "on"):
        return "door-path: %s %s\n" % (path, op)
    return ""


def _is_guard_deny(body: dict) -> bool:
    """True for a deny ``_drop_submit_first`` leaves standing: a real guard verdict."""
    specific = body.get("hookSpecificOutput")
    if not isinstance(specific, dict) or specific.get("permissionDecision") != "deny":
        return False
    return _drop_submit_first(body) is body


_STATE_OVERRIDE_RE = re.compile(r"^COORDINATOR_[A-Z0-9_]*(?:STATE_DIR|HUBS?_DIR|TALLY_DIR)$")


def _warm_unfaithful_env(env) -> bool:
    """True when the caller's env carries a state-dir override the resident daemon cannot see.

    invariant: the daemon answers with its own environment and the wire forwards only the
    forwarder's prefixes, so such an override makes the warm verdict differ from the cold one.
    """
    return any(_STATE_OVERRIDE_RE.match(k) and v for k, v in env.items())


def _forwardable_env(fwd, environ) -> dict[str, str]:
    """Caller env vars the forwarder's own prefixes (plus caller-role names) put on the wire; no engine import."""
    prefixes = tuple(getattr(fwd, "_FORWARDED_ENV_PREFIXES", ()))
    return {k: v for k, v in environ.items() if (prefixes and k.startswith(prefixes)) or k in _CALLER_ROLE_ENV}


_LOOPBACK_HOST = "127.0.0.1"
_RUNTIME_BASE_ENV = "COORDINATOR_WARM_RUNTIME_BASE"
_RUNTIME_BASE_KEY_FILE = ".coordinator-warm-runtime-base"
_HANDOVER_TOKEN_ENV = "COORDINATOR_WARM_HANDOVER_TOKEN"


def _runtime_base() -> Path | None:
    """The warm runtime base the engine's ``breadcrumb._runtime_base`` resolves, or ``None`` when unknowable here.

    invariant: mirrors the engine ladder (env override, settings-home key file, LOCALAPPDATA, ``~/.cache``);
    an unset COORDINATOR_SETTINGS_HOME is unknowable here, so it defers to the engine rather than guessing.
    """
    override = os.environ.get(_RUNTIME_BASE_ENV, "").strip()
    if override:
        return Path(override)
    home = os.environ.get("COORDINATOR_SETTINGS_HOME", "").strip()
    if not home:
        return None
    try:
        configured = (Path(home) / "machine-local" / _RUNTIME_BASE_KEY_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        configured = ""
    if configured and Path(configured).is_absolute():
        return Path(configured)
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) if local else Path.home() / ".cache"


def _engine_token(root: Path) -> str | None:
    """The engine's client token (``skew.compute_client_token``) from the stamp files, or ``None`` when unstamped."""
    pkg = root / "coordinator_core"
    if not (pkg / "_engine_stamp").read_bytes():
        return None
    head = (pkg / "_engine_source_head").read_bytes()
    if not head:
        return None
    live = _sha1(b"engine-stamp:" + head).hexdigest()[:16]
    successor, _, superseded = os.environ.get(_HANDOVER_TOKEN_ENV, "").partition(":")
    return successor if successor and live == superseded else live


def _discover_backend(fwd, clone_root) -> tuple | None:
    """``(host, port, hook_path, cookie)`` for the live warm listener read straight from disk, else ``None``.

    Imports no ``coordinator_core``. Any doubt (unrouted clone, unstamped or skewed engine, absent or
    malformed record, unknown runtime base) returns ``None`` so the caller defers to the forwarder's
    ``_resolve_backend``, which owns spawn, eviction and every diagnostic.
    """
    try:
        if not isinstance(clone_root, str) or not clone_root.strip() or fwd._normalize_clone_root(clone_root) is None:
            return None
        engine_root = fwd._resolved_engine_root()
        base = _runtime_base()
        if not engine_root or base is None:
            return None
        root = Path(engine_root)
        token = _engine_token(root)
        svc = base / "coordinator" / "warm" / _sha1(str(root.resolve()).encode("utf-8")).hexdigest()[:16]
        record = json.loads((svc / "warm-http.json").read_text(encoding="utf-8"))
        if not isinstance(record, dict) or token is None:
            return None
        if record.get("engine_sha") and record["engine_sha"] != token:
            return None
        port = record.get("port")
        if not isinstance(port, int) or isinstance(port, bool) or port <= 0:
            return None
        hook_path = record.get("hook_path")
        try:
            cookie = (svc / "warm.cookie").read_text(encoding="ascii").strip() or None
        except (OSError, UnicodeDecodeError):
            cookie = None
        return _LOOPBACK_HOST, port, hook_path if isinstance(hook_path, str) and hook_path else "/hook", cookie
    except Exception:  # noqa: BLE001 -- trap: no fast-path answer is never a deny; the forwarder decides
        return None


def _evaluate_warm(op: str, event: dict) -> dict | None:
    """The op's response body from the resident warm listener, or ``None`` on any miss.

    Posts the event to ``<hook_path>/<op>`` through the forwarder's own ``_resolve_backend`` and
    ``_forward``, with the same plugin_root and env injection the forwarder applies. Never raises:
    a miss (no backend, transport error, non-200, unparseable body, or a caller env the daemon
    cannot honour) is the caller's cue to run cold, never a deny. A live listener is found by
    ``_discover_backend``, which imports no ``coordinator_core``; only a miss there reaches the forwarder's
    ``_resolve_backend``.
    """
    try:
        fwd = _forwarder()
        if _warm_unfaithful_env(_event_env(event)):
            return None
        clone_root = os.environ.get("COORDINATOR_CLONE_ROOT") or event.get("cwd")
        backend = _discover_backend(fwd, clone_root)
        if backend is None:
            backend, _arm, _cause = fwd._resolve_backend(clone_root if isinstance(clone_root, str) else None)
        if backend is None:
            return None
        host, port, hook_path, cookie_value = backend
        if not isinstance(event.get("env"), dict):
            event = {**event, "env": _forwardable_env(fwd, os.environ)}
        body = fwd._with_injected_plugin_root(json.dumps(event).encode("utf-8"), clone_root)
        status, resp = fwd._forward(host, port, fwd._apply_registration_op(hook_path, "/hook/" + op), body, cookie_value)
        if status != 200:
            return None
        parsed = json.loads(resp.decode("utf-8")) if resp else {}
        return parsed if isinstance(parsed, dict) else None
    except Exception:  # noqa: BLE001 -- trap: a warm miss is never a deny; the cold path decides
        return None


def run_op(op: str, flags: list, stdin_bytes: bytes) -> tuple[int, str, str]:
    """Run door ``op`` for the hook event in ``stdin_bytes``; returns ``(exit_code, stdout, stderr)``."""
    quiet = "--quiet" in flags or "quiet" in flags
    try:
        event = json.loads(stdin_bytes.decode("utf-8")) if stdin_bytes else {}
    except (ValueError, UnicodeDecodeError):
        event = {}
    if not isinstance(event, dict):
        event = {}
    body = _evaluate_warm(op, event)
    path = "warm"
    if body is None:
        path = "cold"
        try:
            if not _forwarder()._ensure_engine_on_sys_path():
                return _fail_open("engine not found", op, quiet)
            body = _evaluate(op, event)
        except Exception as exc:  # noqa: BLE001 -- trap: any engine failure fails open, never denies
            code, out, err = _fail_open("op not runnable", "%s (%s: %s)" % (op, type(exc).__name__, exc), quiet)
            return code, out, err + _trace("cold", op)
    if op in _NAG_OPS and isinstance(body, dict) and body:
        try:
            if _is_silent_class(event) and not _is_guard_deny(body):
                # invariant: a non-EM or dispatched-child class is silent and unblocked on every
                # nag seam, even if the engine op misclassifies it; a guard deny is not a nag.
                return 0, "", _trace(path, op)
        except Exception:  # noqa: BLE001 -- trap: classification failure fails open to silence, never a nag
            return 0, "", ""
    try:
        body = _drop_submit_first(body) if isinstance(body, dict) else body
    except Exception:  # noqa: BLE001 -- trap: filter failure fails open to the engine verdict, never a new deny
        pass
    return 0, json.dumps(body) if body else "", _trace(path, op)
