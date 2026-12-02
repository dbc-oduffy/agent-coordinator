"""Grok SessionStart: deliver the EM payload. Grok reads a top-level systemMessage on this event.

Subagent sessions do not fire SessionStart. A worker marker skips the payload. Fail open.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from types import ModuleType

_WORKER_ROLES = {"worker", "reviewer", "workflow-agent"}
_STEER = (
    "Dispatch goes through the engine: submit work with "
    "`coordinator-invoke engine_ask.submit --params-file <file>` "
    "(the engine-ask skill), not native spawn_agent."
)


def _context_module() -> ModuleType:
    path = Path(__file__).resolve().parent / "grok-session-context.py"
    spec = importlib.util.spec_from_file_location("grok_session_context", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def role_of(payload) -> str:
    """EM unless this process is marked a worker. SessionStart does not fire for a subagent."""
    if payload.get("subagentType"):
        return "worker"
    env_role = os.environ.get("COORDINATOR_AGENT_ROLE", "").strip().lower()
    if env_role in _WORKER_ROLES:
        return env_role
    if os.environ.get("COORDINATOR_AGENT_WORKER", "").lower() in ("1", "true", "yes"):
        return "worker"
    return "em"


def payload_text(payload, role: str) -> str:
    if role != "em":
        return ""
    text = _context_module().render_context(payload, "em")
    if _STEER not in text:
        text = f"{text}\n\n{_STEER}"
    return text


def main(argv=None) -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    text = payload_text(payload, role_of(payload))
    if not text:
        return 0
    json.dump(
        {
            "systemMessage": text,
            "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text},
        },
        sys.stdout,
    )
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(0)
