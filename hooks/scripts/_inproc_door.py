"""In-process door ops: runs a ``hooks.<op>`` handler inside the calling interpreter, no ``hook-run`` child.

``run_op(op, flags, stdin_bytes) -> (exit_code, stdout, stderr)`` is the seam ``_inproc_dispatch`` calls
for a manifest ``door_op``. It keeps ``door_launch`` semantics: the in-process exit code is always 0
(``--pass-2``'s 2-to-0 map is satisfied by construction; a deny rides the response body),
``--quiet`` drops stderr, and an unimportable engine or unavailable op is a loud exit 0 (stderr banner
plus ``notify_once``) -- fail OPEN, never a deny and never exit 2 on its own account.
"""
from __future__ import annotations

import json
import os
import sys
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


def _session_env(environ, hook_http) -> dict[str, str]:
    """Forward caller env vars matching FORWARDED_ENV_PREFIXES or FORWARDED_ENV_NAMES."""
    prefixes = tuple(hook_http.FORWARDED_ENV_PREFIXES)
    names = getattr(hook_http, "FORWARDED_ENV_NAMES", ())
    return {k: v for k, v in environ.items() if k.startswith(prefixes) or k in names}


def _evaluate(op: str, event: dict) -> dict:
    """The op's hook response body, through the engine's own re-entrant dispatch and response shaping."""
    from coordinator_core.warm import hook_http  # noqa: PLC0415
    from coordinator_core.warm.entry_seam import reentrant_dispatch  # noqa: PLC0415

    names = getattr(hook_http, "FORWARDED_ENV_NAMES", frozenset())
    if not isinstance(event.get("env"), dict):  # invariant: a fresh per-event process, so os.environ is the caller's
        event = {**event, "env": _session_env(os.environ, hook_http)}
    payload = hook_http.payload_from_event(event, names=names)
    result = reentrant_dispatch(op, payload)
    name = event.get("hook_event_name")
    if not isinstance(result, dict):
        result = {}
    return hook_http._decision_to_response(name if isinstance(name, str) else "", result)


def run_op(op: str, flags: list, stdin_bytes: bytes) -> tuple[int, str, str]:
    """Run door ``op`` for the hook event in ``stdin_bytes``; returns ``(exit_code, stdout, stderr)``."""
    quiet = "--quiet" in flags or "quiet" in flags
    try:
        event = json.loads(stdin_bytes.decode("utf-8")) if stdin_bytes else {}
    except (ValueError, UnicodeDecodeError):
        event = {}
    if not isinstance(event, dict):
        event = {}
    try:
        if not _forwarder()._ensure_engine_on_sys_path():
            return _fail_open("engine not found", op, quiet)
        body = _evaluate(op, event)
    except Exception as exc:  # noqa: BLE001 -- trap: any engine failure fails open, never denies
        return _fail_open("op not runnable", "%s (%s: %s)" % (op, type(exc).__name__, exc), quiet)
    return 0, json.dumps(body) if body else "", ""
