"""session-start-unreal-em-notice.py -- the EM-session Unreal Engine notice (SessionStart leg).

A StartGuard in `sessionstart-dispatch.py`. In a repo `_ue_repo_kind.is_ue_repo` calls UE, emits the
installed project-rag-ue-addon's `ue-solution-em.txt` to the EM, or a bare unreliability line when the
addon is absent. Body in `_unreal_launch_notice`. `is_ue_repo`: the root `coordinator.local.md`
declaration decides (`unreal-engine`, or `game-dev` with the `unreal` subtype, is UE; any other
declared kind is not, whatever a root `.uproject` says); with no declaration a root `.uproject` decides.
Fail-open; exit 0.
"""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _unreal_launch_notice as _n  # noqa: E402


def main(argv=None) -> int:
    return _n.run("SessionStart", _n.EM_SOLUTION_FILE)


if __name__ == "__main__":
    sys.exit(main())
