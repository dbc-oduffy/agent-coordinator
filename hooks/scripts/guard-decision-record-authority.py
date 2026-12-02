# guard-not-a-hook-entrypoint -- invoked via the in-process guard runner's
# REAL_GUARD_REGISTRY (coordinator/hooks/scripts/_guard_runner.py), which
# preuse-write-dispatch.py calls in-process. Never referenced literally in hooks.json.
"""PreToolUse guard: deny Write/Edit/MultiEdit that would leave a new decision record (a `.md`
under `docs/decisions/` or `coordinator/docs/decisions/`, absent from HEAD) without PM authority.

Contract:
  - Applies to every caller, EM and subagent alike.
  - Judges the text as it would stand after the tool call; a record already in HEAD passes.
  - Any failure fails open (exit 0, no stdout); the corpus lint is the backstop for Bash writes.
"""

from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
from _decision_record_authority import (  # noqa: E402
    deny_reason,
    evaluate,
    is_new,
    locate,
    text_after,
)
from _sentinel_write_guard import extract_target_path  # noqa: E402

_GUARDED_TOOLS = ("Write", "Edit", "MultiEdit")


def denial_for(tool_name: str, tool_input: dict) -> "dict | None":
    target = extract_target_path(tool_input)
    located = locate(target)
    if located is None:
        return None
    root, rel = located
    if not is_new(target, root, rel):
        return None
    text = text_after(tool_name, tool_input, target)
    if text is None:
        return None
    missing = evaluate(text)
    if not missing:
        return None
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": deny_reason(rel, missing),
        }
    }


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict) or payload.get("tool_name") not in _GUARDED_TOOLS:
            return 0
        result = denial_for(payload["tool_name"], payload.get("tool_input") or {})
    except Exception:
        return 0
    if result:
        sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
