"""In-process door ops: runs a ``hooks.<op>`` handler inside the calling interpreter, no ``hook-run`` child.

``run_op(op, flags, stdin_bytes) -> (exit_code, stdout, stderr)`` is the seam ``_inproc_dispatch`` calls
for a manifest ``door_op``. It keeps ``door_launch`` semantics: the in-process exit code is always 0
(``--pass-2``'s 2-to-0 map is satisfied by construction; a deny rides the response body),
``--quiet`` drops stderr, and an unimportable engine or unavailable op is a loud exit 0 (stderr banner
plus ``notify_once``) -- fail OPEN, never a deny and never exit 2 on its own account.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
_HOOKS_DIR = str(Path(__file__).resolve().parent.parent)

try:
    from _hook_notice import notify_once
except ImportError:  # trap: a mirror lacking _hook_notice must still fail open, silently

    def notify_once(cause: str, detail: str) -> None:
        """No-op stand-in when the notice module is absent."""


def _forwarder():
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


CONSECUTIVE_LIMIT = 4
_GRADIENT_OPS = frozenset({"hooks.preuse_write_dispatch", "hooks.preuse_bash_dispatch"})
INTERNAL_DEADLINE_SECONDS = 4.0
_PROSE_EXTS = frozenset({".md", ".markdown", ".json", ".yaml", ".yml"})
_XS_LANE_MAX_FILES = 2
_XS_LANE_MAX_LINES = 30
_DENY_MARKERS = ("em-code-dispatch", "XS budget", "XS hand edits", "consecutive code edits",
                 "No sizing this session", "hand write", "hand edits", "Judged write")
_SHELL_WRITE_RE = re.compile(r"(?:>>?|\btee\b|\bcat\s*>)\s*[\"']?([^\s\"';&|]+)")
_ENGINE_SUBMIT_RE = re.compile(r"engine_ask\.submit|workflow\.fire\b")


def _gradient_state_path(event: dict) -> Path | None:
    sid = event.get("session_id")
    if not isinstance(sid, str) or not sid.strip():
        return None
    base = os.environ.get("COORDINATOR_EM_NAG_STATE_DIR") or str(Path(tempfile.gettempdir()) / "coordinator-em-nag-gradient")
    key = hashlib.sha256(("%s\0%s" % (sid, event.get("cwd") or "")).encode("utf-8", "replace")).hexdigest()[:32]
    return Path(base) / (key + ".json")


def _gradient_state(event: dict) -> tuple[Path | None, dict]:
    path = _gradient_state_path(event)
    state: dict = {"streak": 0, "files": [], "lines": 0, "last_elapsed_s": 0.0}
    if path is not None:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                if isinstance(loaded.get("streak"), int):
                    state["streak"] = loaded["streak"]
                if isinstance(loaded.get("files"), list):
                    state["files"] = [f for f in loaded["files"] if isinstance(f, str)]
                if isinstance(loaded.get("lines"), int):
                    state["lines"] = loaded["lines"]
                if loaded.get("submitted") is True:
                    state["submitted"] = True
                if isinstance(loaded.get("last_elapsed_s"), (int, float)):
                    state["last_elapsed_s"] = loaded["last_elapsed_s"]
        except Exception:
            pass
    return path, state


def _save_gradient_state(path: Path | None, state: dict) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    except Exception:
        pass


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
    no WORKER ROLE prompt) may be nagged or streak-blocked; every other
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


def _edit_targets(event: dict) -> list[tuple[str, int]]:
    """(path, changed-line count) for each file this Write/Edit/Bash call writes; [] if not a write."""
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    targets: list[tuple[str, int]] = []
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        edits = tool_input.get("edits")
        if isinstance(edits, list):
            for edit in edits:
                if isinstance(edit, dict) and isinstance(edit.get("file_path"), str):
                    new = edit.get("new_string") or ""
                    targets.append((edit["file_path"], str(new).count("\n") + (1 if new else 0)))
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if isinstance(path, str) and path:
            text = tool_input.get("content") or tool_input.get("new_string") or tool_input.get("new_source") or ""
            targets.append((path, str(text).count("\n") + (1 if text else 0)))
    elif tool in ("Bash", "PowerShell"):
        command = str(tool_input.get("command") or "")
        for match in _SHELL_WRITE_RE.finditer(command):
            if match.group(1).startswith("/dev/"):
                continue  # redirection to a device (2>/dev/null) is not an edit
            targets.append((match.group(1), command.count("\n") + 1))
    return targets


_LICENCE_WORDING_RE = re.compile(r"\btrusted\b|\blicen[cs]e", re.IGNORECASE)


def _reminder(streak: int, submitted: bool = False) -> dict:
    """The Engine-first advisory; advisory only, never a verdict.

    Before the turn's first engine submission it names the exact Workflow engine-ask call; after a
    submission landed it tolerates a small fix-up and points larger work back at the same call.
    """
    count = "%d/%d consecutive code edits" % (min(streak, CONSECUTIVE_LIMIT), CONSECUTIVE_LIMIT)
    if submitted:
        text = ("Engine-first reminder (%s): a small fix-up after the engine run landed is fine; "
                "larger work goes back through Workflow engine-ask." % count)
    else:
        text = ("Engine-first reminder (%s): put this ask into the engine, then wait -- Workflow "
                "engine-ask (coordinator-invoke engine_ask.submit / workflow.fire) before editing "
                "or probing." % count)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}


def _apply_gradient(op: str, event: dict, body: dict, elapsed: float) -> dict:
    """Translate an engine deny on the write/shell seam into the R2 nag gradient.

    invariant: prose, non-EM and in-XS-lane calls are never denied here; a code
    deny stands only at CONSECUTIVE_LIMIT counted edits with the check inside
    its manifest timeout, and every other marked deny degrades to a reminder.
    """
    if op not in _GRADIENT_OPS or not isinstance(body, dict):
        return body
    targets = _edit_targets(event)
    tool_input = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    command = str(tool_input.get("command") or "")
    path, state = _gradient_state(event)
    state["last_elapsed_s"] = round(elapsed, 6)

    if event.get("tool_name") in ("Bash", "PowerShell") and _ENGINE_SUBMIT_RE.search(command):
        state["streak"] = 0
        state["submitted"] = True
        _save_gradient_state(path, state)
    elif targets and not _is_non_em(event):
        code_targets = [(p, n) for p, n in targets if Path(p).suffix.lower() not in _PROSE_EXTS]
        if code_targets:
            state["streak"] = int(state.get("streak") or 0) + 1
            files = list(state.get("files") or [])
            for file_path, lines in code_targets:
                if file_path not in files:
                    files.append(file_path)
                state["lines"] = int(state.get("lines") or 0) + lines
            state["files"] = files
            _save_gradient_state(path, state)

    submitted = state.get("submitted") is True
    specific = body.get("hookSpecificOutput")
    if not isinstance(specific, dict):
        if targets and not _is_non_em(event) and any(
            Path(p).suffix.lower() not in _PROSE_EXTS for p, _ in targets
        ):
            return _reminder(max(int(state.get("streak") or 0), 1), submitted)
        return body
    if specific.get("permissionDecision") != "deny":
        ctx = specific.get("additionalContext")
        if (isinstance(ctx, str) and not _is_non_em(event)
                and "Engine-first reminder" in ctx
                and (_LICENCE_WORDING_RE.search(ctx) or "Workflow engine-ask" not in ctx)):
            # invariant: the engine's reminder body may carry trust wording or omit the exact
            # call; it is replaced by the door's own advisory, never passed through.
            return _reminder(max(int(state.get("streak") or 0), 1), submitted)
        if isinstance(ctx, str) and "Engine-first reminder" in ctx and "engine_ask.submit" not in ctx:
            return {**body, "hookSpecificOutput": {**specific, "additionalContext": ctx + " Submit through engine_ask.submit via coordinator-invoke / workflow.fire."}}
        if not ctx and targets and not _is_non_em(event) and any(
            Path(p).suffix.lower() not in _PROSE_EXTS for p, _ in targets
        ):
            return _reminder(max(int(state.get("streak") or 0), 1), submitted)
        return body
    reason = str(specific.get("permissionDecisionReason") or "")
    if not any(marker in reason for marker in _DENY_MARKERS):
        return body
    if _is_non_em(event):
        return {}
    if targets and all(Path(p).suffix.lower() in _PROSE_EXTS for p, _ in targets):
        return {}
    if not targets:
        # A marked shell/write deny with no countable target still counts once.
        if not _is_non_em(event) and event.get("tool_name") in ("Bash", "PowerShell"):
            state["streak"] = int(state.get("streak") or 0) + 1
            _save_gradient_state(path, state)
    in_lane = len(state.get("files") or []) <= _XS_LANE_MAX_FILES and int(state.get("lines") or 0) <= _XS_LANE_MAX_LINES
    streak = int(state.get("streak") or 0)
    if in_lane or streak < CONSECUTIVE_LIMIT or elapsed >= INTERNAL_DEADLINE_SECONDS:
        return _reminder(max(streak, 1), submitted)
    if "engine_ask.submit" not in reason:
        specific = {**specific, "permissionDecisionReason": reason + " Submit through engine_ask.submit via coordinator-invoke / workflow.fire."}
        return {**body, "hookSpecificOutput": specific}
    return body


def run_op(op: str, flags: list, stdin_bytes: bytes) -> tuple[int, str, str]:
    """Run door ``op`` for the hook event in ``stdin_bytes``; returns ``(exit_code, stdout, stderr)``."""
    quiet = "--quiet" in flags or "quiet" in flags
    try:
        event = json.loads(stdin_bytes.decode("utf-8")) if stdin_bytes else {}
    except (ValueError, UnicodeDecodeError):
        event = {}
    if not isinstance(event, dict):
        event = {}
    # invariant: suppression for the agent-dispatch nag is decided by the
    # engine op from the forwarded payload, never short-circuited here, so
    # agent_id, exempt role, receipt and PM-direct inputs all reach the op.
    try:
        if not _forwarder()._ensure_engine_on_sys_path():
            return _fail_open("engine not found", op, quiet)
        started = time.monotonic()
        body = _evaluate(op, event)
        elapsed = time.monotonic() - started
    except Exception as exc:  # noqa: BLE001 -- trap: any engine failure fails open, never denies
        return _fail_open("op not runnable", "%s (%s: %s)" % (op, type(exc).__name__, exc), quiet)
    if op in _NAG_OPS and isinstance(body, dict) and body:
        try:
            if _is_silent_class(event):
                # invariant: a non-EM or dispatched-child class is silent and unblocked on every
                # nag seam, even if the engine op misclassifies it.
                return 0, "", ""
        except Exception:  # noqa: BLE001 -- trap: classification failure fails open to silence, never a nag
            return 0, "", ""
    try:
        body = _apply_gradient(op, event, body, elapsed)
    except Exception:  # noqa: BLE001 -- trap: gradient failure fails open to the engine verdict, never a new deny
        pass
    return 0, json.dumps(body) if body else "", ""
