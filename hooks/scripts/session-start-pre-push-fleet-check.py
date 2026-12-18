"""SessionStart report: the session's own repo has a pre-push hook that runs a test runner or
unjustified git-lfs, or whose hook in an LFS repo never runs `git lfs pre-push`.

Rule token: PRE-PUSH-RUNS-NO-TESTS-AND-NO-LFS. The classification is
`_pre_push_policy.classify` (file reads only, no `git` spawn) on the session's own repo
only; the output is one pointer line naming `_pre_push_policy.py --sweep`. Another repo's
verdict is never printed.

Runs on an author-profile box only, so the OSS payload imposes nothing on a
consumer's repos. Silent when the session's own repo is clean or the cwd is in no repo. Fails open: any exception
prints nothing and returns 0, because a SessionStart hook must never stand
between an operator and a session.

Negative-spec:
    Does NOT delete or rewrite any hook; the owning repo's EM removes it.
    Does NOT spawn `git` or `git lfs`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

TOKEN = "PRE-PUSH-RUNS-NO-TESTS-AND-NO-LFS"
LINE = f"{TOKEN}: this repo's pre-push hook needs attention; list findings with `_pre_push_policy.py --sweep`"


def _session_cwd() -> Path:
    """The SessionStart payload `cwd` on stdin when present, else the process cwd."""
    try:
        if not sys.stdin.isatty():
            raw = sys.stdin.read()
            if raw.strip():
                cwd = json.loads(raw).get("cwd")
                if isinstance(cwd, str) and cwd.strip():
                    return Path(cwd)
    except Exception:  # noqa: BLE001 -- a bad payload falls back to the process cwd.
        pass
    return Path.cwd()


def _own_repo_root(start: Path) -> "Path | None":
    """Nearest ancestor of `start` (inclusive) holding a `.git`, or None outside any repo."""
    start = start.resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def main() -> int:
    try:
        import _machine_profile

        if not _machine_profile.is_author():
            return 0
        import _pre_push_policy

        root = _own_repo_root(_session_cwd())
        if root is None:
            return 0
        if _pre_push_policy.classify(root).status not in ("violation", "unclassified"):
            return 0
    except Exception:  # noqa: BLE001 -- fail open, see module docstring.
        return 0
    sys.stdout.buffer.write((LINE + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
