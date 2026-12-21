"""PreToolUse Grep guard denying non-scoped search targets without walking trees."""

from __future__ import annotations

import json
import os
import sys

from _runaway_patterns import classify_search_target


def main() -> int:
    """Read hook JSON; emit a deny envelope or silently pass unparseable input."""
    try:
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict) or payload.get("tool_name", "Grep") != "Grep":
            return 0
        inputs = payload.get("tool_input")
        if not isinstance(inputs, dict):
            return 0
        cwd = payload.get("cwd", os.getcwd())
        if not isinstance(cwd, str) or not cwd:
            return 0
        target = inputs.get("path", cwd)
        if not isinstance(target, str) or not target:
            return 0
        classification = classify_search_target(target, cwd)
        if classification == "scoped":
            return 0
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "[guard] DENY-GREP-TOOL-SCOPE: non-scoped Grep target "
                f"({classification}) is box poison. Use the project index "
                "(`project_symbol`, `project_semantic_search`) for discovery or supply "
                "a scoped file or subpath. A file-type glob does not lift this denial."
            ),
        }}))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
