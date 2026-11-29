"""SessionStart advisory for command-local BLAS and Git thread caps."""

from __future__ import annotations

import json
import os

from _runaway_patterns import GIT_THREAD_KEYS, THREAD_CAP_ENV_KEYS, thread_cap


def main() -> int:
    """Emit fallback context without persisting caps before engine isolation is proven."""
    cap = thread_cap()
    reason = (
        "CLAUDE_ENV_FILE is unset"
        if not os.environ.get("CLAUDE_ENV_FILE")
        else "engine descendant environment isolation is unproven"
    )
    blas = " ".join(f"{key}={cap}" for key in THREAD_CAP_ENV_KEYS)
    git = " ".join(f"-c {key}={cap}" for key in GIT_THREAD_KEYS)
    context = (
        f"Thread caps are not session-wide: {reason}; inherited exports are disabled "
        "until engine descendant environment isolation is proven. "
        f"Use the spawn guard's command-local remedy for ad hoc commands: {blas} "
        f"python <script>, or git {git} <command>; preserve engine entrypoints, "
        "engine worker capacity, explicit processes=N and G-EM box-saving operations."
    )
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart", "additionalContext": context,
    }}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
