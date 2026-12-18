#!/usr/bin/env python3
"""PreToolUse telemetry hook: EM probes made before the turn's engine submission.

Purpose: in an interactive EM task turn that has not yet reached the engine, count each
Read/Grep/Glob/Bash/Edit-class probe as engine-friction telemetry (per-session JSONL read by
`_em_turn_state.py count <session_id>`). An `engine-ask`/`bug-blitz` Workflow call, or a
Bash/PowerShell command naming `engine_ask.submit`/`workflow.fire`, marks the turn submitted;
any other Workflow call is neither a submission nor a probe.

Contract: TELEMETRY ONLY. Exit 0 on every path; writes nothing to stdout, no additionalContext
and no verdict. Fail-open to silence on any error.
Silent for non-EM roles, worker flag, agent_id payloads, WORKER ROLE prompts and dispatched
children (same signals as em-engine-nag.py). Turn state is opened by em-engine-nag.py.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

_ID_CHARSET_RE = re.compile(r"^[A-Za-z0-9_@-]+$")
_WORKFLOW_SUBMISSION_RE = re.compile(r"^(?:[^:]*:)?(?:engine-ask|bug-blitz)$")
_SHELL_TOOLS = ("Bash", "PowerShell")


def _is_workflow_submission(tool_input: object) -> bool:
    """True when the Workflow call's own top-level name is engine-ask or bug-blitz."""
    if not isinstance(tool_input, dict):
        return False
    name = tool_input.get("name")
    return isinstance(name, str) and bool(_WORKFLOW_SUBMISSION_RE.match(name))


def _shell_command(tool_input: object) -> str:
    if isinstance(tool_input, dict):
        cmd = tool_input.get("command")
        if isinstance(cmd, str):
            return cmd
    return ""


def main(argv: "list | None" = None) -> int:
    del argv
    try:
        role = os.environ.get("COORDINATOR_AGENT_ROLE")
        if (role and role != "em") or os.environ.get(
            "COORDINATOR_AGENT_WORKER", ""
        ).lower() in ("1", "true", "yes"):
            return 0

        raw = sys.stdin.read()
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            return 0
        if payload.get("agent_id"):
            return 0

        session_id = payload.get("session_id")
        tool = payload.get("tool_name")
        if not isinstance(session_id, str) or not _ID_CHARSET_RE.match(session_id):
            return 0
        if not isinstance(tool, str) or not tool:
            return 0
        tool_input = payload.get("tool_input")

        from _em_turn_state import ENGINE_SUBMIT_RE, find_git_root, mark_submitted, record_probe, remember_hub
        from _git_common_dir import resolve_git_common_dir
        from _session_hub_path import hub_for_common

        git_root = find_git_root(payload.get("cwd") if isinstance(payload.get("cwd"), str) else None)
        if git_root is None:
            return 0
        common = resolve_git_common_dir(str(git_root))
        if not common:
            return 0
        hub = hub_for_common(Path(common))
        if (hub / ".agents" / session_id / "em-session-id.txt").is_file():
            return 0

        if tool == "Workflow":
            if _is_workflow_submission(tool_input):
                mark_submitted(hub, session_id)
            return 0
        if tool in _SHELL_TOOLS and ENGINE_SUBMIT_RE.search(_shell_command(tool_input)):
            mark_submitted(hub, session_id)
            return 0

        if record_probe(hub, session_id, tool):
            remember_hub(hub, session_id)
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
