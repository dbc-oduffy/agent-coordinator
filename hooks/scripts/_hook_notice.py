"""Plain-English user notice for a coordinator hook that could not run, shown once per session per cause.

The notice is a top-level ``systemMessage`` on stdout and nothing else: no ``additionalContext``,
no ``decision``, no ``permissionDecision``, no ``continue`` -- so it never blocks and never makes a
model keep working, on any event. The once-record is an exclusive-create flag file under the
settings home; a missing session id or an unwritable record emits nothing (the stderr banner stays).

invariant: ``fail_open_launcher.LOADER`` cannot import this module (its job is the case where the
plugin tree is gone), so it carries an inline copy of the ``bootstrap`` cause and of ``flag_path``'s
layout; ``test_hook_registrations_fail_open.py`` pins the two against each other.
"""
import json
import os
import re
import sys
from pathlib import Path

NOTICE_DIR = "hook-seam-notified"

_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")
_SESSION_ENV_KEYS = (
    "CLAUDE_CODE_SESSION_ID",
    "ANTIGRAVITY_CONVERSATION_ID",
    "CODEX_SESSION_ID",
    "VIBE_SESSION_ID",
    "COORDINATOR_SESSION_ID",
)

_TEMPLATE = (
    "Coordinator checks did not run: %s. Your work is unaffected; automatic checks were skipped. %s"
)

_FIX_DOOR = "Run /coordinator:setup to restore them."
_FIX_PLUGIN = "Update or reinstall the plugin, then run /reload-plugins."

CAUSES = {
    "door-missing": ("the hook engine (hook-run) is not installed at %s", _FIX_DOOR),
    "door-not-runnable": ("the hook engine (hook-run) could not be started: %s", _FIX_DOOR),
    "bootstrap": ("a plugin file is missing (%s)", _FIX_PLUGIN),
    "script-missing": ("a hook script is missing (%s)", _FIX_PLUGIN),
}


def settings_home() -> Path:
    """The settings home. ``COORDINATOR_SETTINGS_HOME`` wins unless it is exactly the legacy
    ``<CLAUDE_HOME or ~>/.coordinator-claude-settings``; that override and the default resolve to
    ``.agent-coordinator-settings`` when it exists, else to the legacy name."""
    env = os.environ.get("COORDINATOR_SETTINGS_HOME")
    base = Path(os.environ.get("CLAUDE_HOME") or Path.home())
    legacy, new = base / ".coordinator-claude-settings", base / ".agent-coordinator-settings"
    if env and os.path.normpath(env) != os.path.normpath(str(legacy)):
        return Path(env)
    return new if new.is_dir() else legacy


def flag_path(session_id: str, cause: str) -> Path:
    """The once-record for ``(session_id, cause)``."""
    return settings_home() / NOTICE_DIR / ("%s.%s.flag" % (session_id, cause))


def message(cause: str, detail: str) -> str:
    """What the user reads for ``cause``: what did not run, why, that work is unaffected, what to do."""
    why, fix = CAUSES[cause]
    return _TEMPLATE % (why % detail, fix)


def notify_once(cause: str, detail: str, payload: dict | None = None) -> bool:
    """Write the ``systemMessage`` for ``cause`` to stdout the first time this session hits it.

    Returns True only when it wrote. Never raises: no session id, an unsafe id, or an unwritable
    record means no notice, never a repeat on every turn and never a failed hook.
    """
    try:
        session_id = (
            (payload.get("session_id") or payload.get("conversationId") or "")
            if isinstance(payload, dict)
            else ""
        )
        if not isinstance(session_id, str) or not session_id:
            session_id = next((os.environ[k] for k in _SESSION_ENV_KEYS if os.environ.get(k)), "")
        if not _SAFE_ID.fullmatch(session_id):
            return False
        flag = flag_path(session_id, cause)
        flag.parent.mkdir(parents=True, exist_ok=True)
        with open(flag, "x", encoding="utf-8"):
            pass
        sys.stdout.write(json.dumps({"systemMessage": message(cause, detail)}) + "\n")
        sys.stdout.flush()
        return True
    except Exception:
        return False
