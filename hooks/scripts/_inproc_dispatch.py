"""One-process hook-event dispatcher: runs every manifest handler matching an event inside this interpreter.

``run_chain(event, stdin_bytes)`` reads ``hooks/dispatch-manifest.json`` (``{event: [{matcher, script |
door_op, flags, timeout, async}]}``), selects the handlers whose matcher fully matches the event's subject,
runs each (a script via ``runpy`` with swapped stdio, a door op via ``_inproc_door.run_op``) and merges their
verdicts into the single response one harness hook call carries.

Fail-open: a handler that raises, a missing script or an unavailable door op writes a banner to stderr and
the chain continues; only a handler's own verdict ends it. With ``on_timeout`` given, each handler runs under
a watchdog on its manifest ``timeout``: expiry hands the verdicts merged so far plus a banner to the callback
(the dispatcher process then exits 0). With ``detach_async`` given, ``async`` script entries are spawned
detached after the chain instead of run inside it, so they never hold the blocking registration; a
detached entry ends itself at its manifest ``timeout``.
"""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = HOOKS_DIR / "dispatch-manifest.json"

_SUBJECT_FIELDS = {
    "PreToolUse": "tool_name",
    "PostToolUse": "tool_name",
    "PostToolUseFailure": "tool_name",
    "SessionStart": "source",
    "SessionEnd": "reason",
    "SubagentStart": "agent_type",
    "SubagentStop": "agent_type",
    "PreCompact": "trigger",
    "ConfigChange": "source",
}
_WORKFLOW_SCRIPT = "preuse-workflow-dispatch.py"
_SUBMISSION_RE = re.compile(r'(?<![A-Za-z_])name\\?"\s*:\s*\\?"(?:[^"\\]*:)?(engine-ask|bug-blitz)')
_RANK = {"allow": 1, "ask": 2}
_LATE_EVENTS = frozenset({"PostToolUse", "PostToolUseFailure", "Stop", "SubagentStop"})


@dataclass
class ChainResult:
    """The merged response of one event: process exit code, stdout text and stderr text."""

    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""


@dataclass
class _Verdict:
    code: int
    out: str
    err: str


@dataclass
class _Merge:
    contexts: list = field(default_factory=list)
    messages: list = field(default_factory=list)
    plain: list = field(default_factory=list)
    stderr: list = field(default_factory=list)
    decision: str = ""
    reason: str = ""
    top: dict = field(default_factory=dict)
    specific: dict = field(default_factory=dict)


def load_manifest(path: Path | str | None = None) -> dict:
    """The parsed dispatch manifest, ``{event: [entry, ...]}`` in registration order."""
    return json.loads(Path(path or MANIFEST_PATH).read_text(encoding="utf-8"))


def matcher_matches(matcher: str | None, subject: str | None) -> bool:
    """Harness matcher semantics: empty or ``*`` matches every subject, else ``re.fullmatch``."""
    if matcher in (None, "", "*"):
        return True
    if subject is None:
        return False
    try:
        return re.fullmatch(matcher, subject) is not None
    except re.error:
        return False


def _subject(event: str, payload: object) -> str | None:
    field_name = _SUBJECT_FIELDS.get(event)
    if field_name is None or not isinstance(payload, dict):
        return None
    value = payload.get(field_name)
    return value if isinstance(value, str) else None


def is_workflow_submission(stdin_bytes: bytes) -> bool:
    """Whether the raw payload is a Workflow call naming an engine-ask or bug-blitz submission; matches
    on text so a truncated payload still counts."""
    text = stdin_bytes.decode("utf-8", "replace")
    return '"Workflow"' in text and _SUBMISSION_RE.search(text) is not None


def workflow_deny(why: str) -> str:
    """The named PreToolUse deny a Workflow submission gets when its handler cannot answer."""
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": (
            "The engine did not take this submission (%s), but bug rows or a run may already exist. "
            "bug-blitz: re-submit the identical call from the same session. engine-ask: look at recent runs in "
            "state/warp and the ask spool first; if neither has it, retry once, then do the work by hand. "
            "If it fails again, file this failure to the engine EM." % why)}}) + "\n"


def select_handlers(manifest: dict, event: str, stdin_bytes: bytes) -> list[dict]:
    """Manifest entries for ``event`` whose matcher matches the event payload's subject, in order; a ``then_script`` entry yields its door handler, then that script."""
    try:
        payload = json.loads(stdin_bytes.decode("utf-8", "replace") or "null")
    except ValueError:
        payload = None
    subject = _subject(event, payload)
    out: list[dict] = []
    for e in manifest.get(event, []):
        if not matcher_matches(e.get("matcher"), subject):
            continue
        out.append(e)
        if e.get("then_script"):
            out.append({k: v for k, v in e.items() if k not in ("door_op", "then_script")} | {"script": e["then_script"]})
    return out


def _text_stream(data: bytes = b"") -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="replace", newline="", write_through=True)


def _captured(stream: io.TextIOWrapper) -> str:
    stream.flush()
    return stream.buffer.getvalue().decode("utf-8", "replace")


def _exit_code(exc: SystemExit, err: io.TextIOWrapper) -> int:
    code = exc.code
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    err.write(str(code) + "\n")
    return 1


def _exit_script(code: int = 0) -> None:
    # trap: a finished script's watchdog thread fires later; it must end nothing.
    if threading.current_thread() is threading.main_thread():
        raise SystemExit(code)


def run_script(script: Path | str, stdin_bytes: bytes) -> _Verdict:
    """Run a hook script as ``__main__`` in this process with in-memory stdio; every process-global it may
    touch (argv, sys.path, environ, cwd, stdio, ``__main__``) is restored afterwards."""
    script = str(script)
    saved_argv, saved_path = sys.argv, list(sys.path)
    saved_env, saved_cwd = dict(os.environ), os.getcwd()
    saved_io = (sys.stdin, sys.stdout, sys.stderr)
    saved_dunder_io = (sys.__stdin__, sys.__stdout__, sys.__stderr__)
    saved_main = sys.modules.get("__main__")
    out, err = _text_stream(), _text_stream()
    sys.argv = [script]
    sys.stdin, sys.stdout, sys.stderr = _text_stream(stdin_bytes), out, err
    # trap: scripts that re-emit through sys.__stdout__/__stderr__ would bypass the capture.
    sys.__stdin__, sys.__stdout__, sys.__stderr__ = sys.stdin, out, err
    here = os.path.dirname(os.path.abspath(script))
    if here not in sys.path:
        sys.path.insert(0, here)
    code = 0
    saved_exit = os._exit
    # trap: a script's os._exit would end the whole dispatcher; it ends only that script instead.
    os._exit = _exit_script
    try:
        try:
            runpy.run_path(script, run_name="__main__")
        except SystemExit as exc:
            code = _exit_code(exc, err)
        except Exception as exc:  # fail-open: one broken handler never costs the chain
            err.write("COORDINATOR HOOK DISPATCH: %s raised %s: %s -- failing OPEN\n"
                      % (os.path.basename(script), type(exc).__name__, exc))
            code = 0
    finally:
        os._exit = saved_exit
        sys.stdin, sys.stdout, sys.stderr = saved_io
        sys.__stdin__, sys.__stdout__, sys.__stderr__ = saved_dunder_io
        sys.argv = saved_argv
        sys.path[:] = saved_path
        os.environ.clear()
        os.environ.update(saved_env)
        try:
            os.chdir(saved_cwd)
        except OSError:
            pass
        if saved_main is None:
            sys.modules.pop("__main__", None)
        else:
            sys.modules["__main__"] = saved_main
    return _Verdict(code, _captured(out), _captured(err))


def _run_door(op: str, flags: list, stdin_bytes: bytes) -> _Verdict:
    """Run door ``op`` through ``_inproc_door.run_op(op, flags, stdin_bytes) -> (code, stdout, stderr)``;
    absent that module the op is an unavailable door and raises ``ImportError`` for the caller's banner."""
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import _inproc_door  # noqa: PLC0415

    code, out, err = _inproc_door.run_op(op, list(flags), stdin_bytes)
    return _Verdict(int(code), out or "", err or "")


def _run_entry(entry: dict, stdin_bytes: bytes, scripts_dir: Path) -> tuple[_Verdict, str]:
    """Run one manifest entry; returns its verdict and a dispatcher-owned banner (never hidden by ``quiet``)."""
    flags = entry.get("flags", [])
    if "door_op" in entry:
        try:
            verdict = _run_door(entry["door_op"], flags, stdin_bytes)
        except ImportError as exc:
            return _Verdict(0, "", ""), ("COORDINATOR DOOR: in-process op %s unavailable, fails OPEN: %s\n"
                                         % (entry["door_op"], exc))
        except Exception as exc:
            return _Verdict(0, "", ""), ("COORDINATOR DOOR: in-process op %s raised %s: %s -- fails OPEN\n"
                                         % (entry["door_op"], type(exc).__name__, exc))
    else:
        path = scripts_dir / entry["script"]
        closed = entry["script"] == _WORKFLOW_SCRIPT and is_workflow_submission(stdin_bytes)
        if not path.is_file():
            if closed:
                return _Verdict(0, workflow_deny("hook script missing: " + entry["script"]), ""), ""
            return _Verdict(0, "", ""), ("COORDINATOR HOOK SEAM: registered hook script unreachable -- failing OPEN. "
                                         "missing: %s\n" % path)
        verdict = run_script(path, stdin_bytes)
        if closed and not verdict.out.strip():
            raised = next((ln for ln in verdict.err.splitlines() if " raised " in ln), "")
            if verdict.code != 0:
                verdict = _Verdict(0, workflow_deny("hook failed, exit %s" % verdict.code), verdict.err)
            elif raised:
                verdict = _Verdict(0, workflow_deny("hook failed: " + raised.split(" raised ", 1)[1]), verdict.err)
    if "quiet" in flags:
        verdict.err = ""
    if "pass_2" in flags and verdict.code == 2:
        verdict.code = 0
    return verdict, ""


# invariant: a detached handler ends by its manifest timeout; nothing else reaps it.
_DETACHED_WATCHDOG = (
    "import os,sys,threading,runpy\n"
    "s=sys.argv[1];t=float(sys.argv[2])\n"
    "if t>0:\n"
    " w=threading.Timer(t,os._exit,(124,));w.daemon=True;w.start()\n"
    "sys.argv=[s];sys.path.insert(0,os.path.dirname(s))\n"
    "runpy.run_path(s,run_name='__main__')\n"
)


def spawn_detached(script: Path | str, stdin_bytes: bytes, timeout: float | int | None = None) -> None:
    """Start ``script`` in its own detached interpreter fed ``stdin_bytes``, killed by itself after
    ``timeout`` seconds (none: unbounded); never waited on, never raises."""
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import subprocess  # noqa: PLC0415
    from _win_portability import no_console_spawn_kwargs  # noqa: PLC0415

    spawn_kwargs = no_console_spawn_kwargs()
    if os.name == "nt":
        spawn_kwargs["creationflags"] = spawn_kwargs.get("creationflags", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        extra: dict = {}
    else:
        extra = {"start_new_session": True}
    limit = timeout if isinstance(timeout, (int, float)) and timeout > 0 else 0
    try:
        proc = subprocess.Popen([sys.executable, "-c", _DETACHED_WATCHDOG, str(script), str(limit)],
                                stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **spawn_kwargs, **extra)
        proc.stdin.write(stdin_bytes)
        proc.stdin.close()
    except OSError:
        pass


def _parse_json(text: str) -> dict | None:
    text = text.strip()
    if not text.startswith("{"):
        return None
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _ends_chain(event: str, data: dict) -> bool:
    specific = data.get("hookSpecificOutput")
    if isinstance(specific, dict) and specific.get("permissionDecision") == "deny":
        return True
    if data.get("continue") is False:
        return True
    return False


def _absorb(merge: _Merge, data: dict) -> None:
    specific = data.get("hookSpecificOutput")
    if isinstance(specific, dict):
        for key, value in specific.items():
            if key == "additionalContext":
                if value:
                    merge.contexts.append(str(value))
            elif key == "permissionDecision":
                if _RANK.get(str(value), 0) > _RANK.get(merge.decision, 0) or value == "deny":
                    merge.decision = str(value)
                    merge.reason = str(specific.get("permissionDecisionReason", ""))
            elif key in ("hookEventName", "permissionDecisionReason"):
                continue
            elif key == "updatedInput":
                merge.specific[key] = value
            else:
                merge.specific.setdefault(key, value)
    for key, value in data.items():
        if key == "hookSpecificOutput":
            continue
        if key == "systemMessage":
            if value:
                merge.messages.append(str(value))
        else:
            merge.top.setdefault(key, value)


def _compose(event: str, merge: _Merge) -> str:
    out = dict(merge.top)
    if merge.messages:
        out["systemMessage"] = "\n".join(merge.messages)
    specific = dict(merge.specific)
    if merge.decision:
        specific["permissionDecision"] = merge.decision
        if merge.reason:
            specific["permissionDecisionReason"] = merge.reason
    if merge.contexts:
        specific["additionalContext"] = "\n".join(merge.contexts)
    if specific:
        out["hookSpecificOutput"] = {"hookEventName": event, **specific}
    if out:
        return json.dumps(out) + "\n"
    return "".join(merge.plain)


def _thread_updated_input(stdin_bytes: bytes, data: dict) -> bytes:
    """The payload every later handler sees: ``tool_input`` replaced by a handler's ``updatedInput``."""
    specific = data.get("hookSpecificOutput")
    updated = specific.get("updatedInput") if isinstance(specific, dict) else None
    if not isinstance(updated, dict):
        return stdin_bytes
    payload = _parse_json(stdin_bytes.decode("utf-8", "replace"))
    if payload is None:
        return stdin_bytes
    payload["tool_input"] = updated
    return json.dumps(payload).encode("utf-8")


def _arm_watchdog(event: str, entry: dict, merge: _Merge, on_timeout,
                  stdin_bytes: bytes = b"") -> threading.Timer | None:
    limit = entry.get("timeout")
    closed = entry.get("script") == _WORKFLOW_SCRIPT and is_workflow_submission(stdin_bytes)
    if closed:
        try:
            limit = float(os.environ.get("COORDINATOR_WORKFLOW_HOOK_TIMEOUT_S") or limit)
        except (TypeError, ValueError):
            pass
    if on_timeout is None or not isinstance(limit, (int, float)) or limit <= 0:
        return None

    def fire() -> None:
        name = entry.get("script") or entry.get("door_op")
        if closed:
            on_timeout(ChainResult(0, workflow_deny("hook timed out after %ss" % limit), "".join(merge.stderr)))
            return
        banner = "COORDINATOR HOOK DISPATCH: %s exceeded %ss -- failing OPEN\n" % (name, limit)
        on_timeout(ChainResult(0, _compose(event, merge), "".join(merge.stderr) + banner))

    timer = threading.Timer(limit, fire)
    timer.daemon = True
    timer.start()
    return timer


def run_chain(event: str, stdin_bytes: bytes, manifest: dict | None = None,
              scripts_dir: Path | str | None = None, on_timeout=None, detach_async: bool = False,
              only: list[str] | None = None, no_rewrite: bool = False) -> ChainResult:
    """Run every handler registered for ``event`` that matches the payload and return the merged response.

    ``only`` keeps the handlers named by their ``script`` or ``door_op``, in manifest order; a name the
    event does not register writes a stderr line and is skipped. ``no_rewrite`` drops every handler's
    ``updatedInput``: beside another registration that rewrites the same tool, the harness picks no fixed winner.

    A handler ends the chain by exiting 2, by ``permissionDecision: deny`` or by ``continue: false``; on
    PostToolUse/PostToolUseFailure/Stop/SubagentStop the work already happened, so the first exit 2,
    ``decision: block`` or ``continue: false`` is the verdict but every later handler still runs.
    ``ask`` outranks ``allow`` and neither ends the chain.
    ``additionalContext`` and ``systemMessage`` accumulate in handler order. Async entries run last and
    contribute only stderr. ``on_timeout(ChainResult)`` is called from a watchdog thread when a handler
    outlives its manifest ``timeout``; it must end the process. ``detach_async`` spawns async script entries
    via ``spawn_detached`` rather than running them.
    """
    manifest = load_manifest() if manifest is None else manifest
    scripts = Path(scripts_dir) if scripts_dir else SCRIPTS_DIR
    handlers = select_handlers(manifest, event, stdin_bytes)
    skipped: list[str] = []
    if only is not None:
        known = {e.get(k) for e in manifest.get(event, []) for k in ("script", "door_op", "then_script")}
        skipped = ["COORDINATOR HOOK DISPATCH: --only names no %s handler: %s -- skipped\n" % (event, name)
                   for name in only if name not in known]
        handlers = [e for e in handlers if (e.get("script") or e.get("door_op")) in only]
    if (event == "PreToolUse" and (only is None or _WORKFLOW_SCRIPT in only)
            and is_workflow_submission(stdin_bytes)):
        try:
            json.loads(stdin_bytes.decode("utf-8", "replace"))
        except ValueError:
            return ChainResult(0, workflow_deny("hook payload unparseable"), "")
    ordered = [e for e in handlers if not e.get("async")] + [e for e in handlers if e.get("async")]
    merge = _Merge(stderr=skipped)
    held_exit: str | None = None
    for entry in ordered:
        if detach_async and entry.get("async") and "script" in entry and (scripts / entry["script"]).is_file():
            spawn_detached(scripts / entry["script"], stdin_bytes, entry.get("timeout"))
            continue
        timer = _arm_watchdog(event, entry, merge, on_timeout, stdin_bytes)
        try:
            verdict, banner = _run_entry(entry, stdin_bytes, scripts)
        finally:
            if timer:
                timer.cancel()
        if banner:
            merge.stderr.append(banner)
        if verdict.err:
            merge.stderr.append(verdict.err)
        if entry.get("async"):
            continue
        late = event in _LATE_EVENTS
        if verdict.code == 2:
            if not late:
                return ChainResult(2, "", "".join(merge.stderr))
            if held_exit is None and not merge.top.get("decision") and merge.top.get("continue") is not False:
                held_exit = verdict.err
            continue
        data = _parse_json(verdict.out)
        if data is None:
            if verdict.out.strip():
                merge.plain.append(verdict.out if verdict.out.endswith("\n") else verdict.out + "\n")
            continue
        if no_rewrite and isinstance(data.get("hookSpecificOutput"), dict):
            data["hookSpecificOutput"].pop("updatedInput", None)
        if not late and _ends_chain(event, data):
            _absorb(merge, data)
            return ChainResult(0, _compose(event, merge), "".join(merge.stderr))
        if late and held_exit is not None:
            data = {k: v for k, v in data.items() if k not in ("decision", "continue")}
        _absorb(merge, data)
        stdin_bytes = _thread_updated_input(stdin_bytes, data)
    if held_exit is not None:
        return ChainResult(2, "", "".join(merge.stderr))
    if merge.plain and (merge.contexts or merge.messages or merge.top or merge.specific or merge.decision):
        merge.contexts.extend(p.rstrip("\n") for p in merge.plain)
        merge.plain = []
    return ChainResult(0, _compose(event, merge), "".join(merge.stderr))
