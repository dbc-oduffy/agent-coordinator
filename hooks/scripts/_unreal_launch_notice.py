"""Shared body of the two Unreal-Engine launch notices.

Two audiences, one module: `subagent-start-unreal-training-notice.py` (every agent, SubagentStart)
and `session-start-unreal-em-notice.py` (the EM session, SessionStart). In a repo that
`_ue_repo_kind.is_ue_repo(payload cwd)` calls UE, each emits the installed UE addon package's own text
for its audience and nothing coordinator-authored: the addon owns UE messaging. Only when the addon is
absent or unreadable does the bare `UNRELIABLE_LINE` stand in. The rule: the repo-root
`coordinator.local.md` declaration decides (`unreal-engine`, or `game-dev` with the `unreal` subtype,
is UE; any other declared kind is not, whatever a root `.uproject` says); with no declaration a root
`.uproject` decides. The detector is stdlib-only, so the bare registered hook command runs it. Every
failure is swallowed: a notice that cannot be built is no notice, never a blocked launch.
"""
from __future__ import annotations

import importlib.resources
import importlib.util
import json
import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _ue_repo_kind  # noqa: E402

ADDON_PACKAGE = "project_rag_ue_addon"
MESSAGING_DIR = "ue_messaging"
AGENT_SOLUTION_FILE = "ue-solution-agent.txt"
EM_SOLUTION_FILE = "ue-solution-em.txt"

UNRELIABLE_LINE = (
    "UNREAL ENGINE REPO: your training data on Unreal Engine is unreliable -- about 25% of the "
    "time you will confidently hallucinate an API, signature or behaviour."
)


def _payload(raw: str) -> dict:
    try:
        obj = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return obj if isinstance(obj, dict) else {}


def solution_text(filename: str) -> str:
    """Verbatim text of `ue_messaging/<filename>` in the installed addon package; "" on any failure."""
    try:
        if importlib.util.find_spec(ADDON_PACKAGE) is None:
            return ""
        text = (importlib.resources.files(ADDON_PACKAGE) / MESSAGING_DIR / filename).read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001 -- absent, broken or unreadable addon: no solution text
        return ""
    return text if text.strip() else ""


def notice(raw_stdin: str, solution_file: str) -> str:
    """The addon text for this audience, else `UNRELIABLE_LINE`; "" when `is_ue_repo(payload cwd)` is False."""
    if not _ue_repo_kind.is_ue_repo(_payload(raw_stdin).get("cwd")):
        return ""
    return solution_text(solution_file) or UNRELIABLE_LINE


def run(event: str, solution_file: str) -> int:
    """Reads the hook payload from stdin; prints one `additionalContext` envelope or nothing. Always 0."""
    try:
        text = notice(sys.stdin.read(), solution_file)
        if text:
            sys.stdout.write(json.dumps(
                {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))
            sys.stdout.write("\n")
    except Exception:  # noqa: BLE001 -- fail open: a launch is never blocked by this notice
        pass
    return 0
