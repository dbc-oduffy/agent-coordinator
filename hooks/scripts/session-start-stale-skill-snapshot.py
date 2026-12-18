"""session-start-stale-skill-snapshot.py -- flag skill bodies re-injected stale after a compaction (SessionStart leg).

A StartGuard in `sessionstart-dispatch.py`, `compact` only. The harness re-injects every skill the
session loaded, frozen as loaded. When a skill file changes on disk after that load, the re-injected
body states rules that are no longer doctrine, and a session acts on them and copies them into its
compaction summaries. This leg reads the payload's `transcript_path`, takes each skill directory's
latest load time (`Base directory for this skill: <dir>`), and names every skill whose `SKILL.md`
is newer on disk, as one short line naming the path. Silent when no snapshot is stale. Fail-open;
exit 0.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from typing import Dict, List, Tuple

_MARKER = "Base directory for this skill:"
_DIR = re.compile(r"Base directory for this skill:\s*(\S+)")
#: Skills named at most; keeps the leg under the per-leg ceiling in sessionstart-injection-budget.json.
MAX_NAMED = 8
#: Hard byte cap (exclusive) on the injected line.
MAX_BYTES = 199
#: mtime slack: a write landing in the same second as the load is not drift.
SLACK_SECONDS = 2.0


def _ts(value) -> float:
    if not isinstance(value, str):
        return 0.0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _texts(content) -> List[str]:
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        return [b.get("text", "") for b in content if isinstance(b, dict) and isinstance(b.get("text"), str)]
    return []


def skill_loads(transcript_path: str) -> Dict[str, float]:
    """Each skill directory mapped to its latest timestamped load in the transcript."""
    loads: Dict[str, float] = {}
    with open(transcript_path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if _MARKER not in line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            at = _ts(obj.get("timestamp"))
            if not at:
                continue
            msg = obj.get("message")
            for text in _texts(msg.get("content") if isinstance(msg, dict) else None):
                m = _DIR.search(text) if text.startswith(_MARKER) else None
                if m:
                    loads[m.group(1)] = max(loads.get(m.group(1), 0.0), at)
    return loads


def stale_skills(loads: Dict[str, float]) -> List[Tuple[str, str]]:
    """(skill name, SKILL.md path) for each loaded skill whose file changed after its load."""
    out = []
    for skill_dir, at in sorted(loads.items()):
        path = os.path.join(skill_dir, "SKILL.md")
        try:
            if os.path.getmtime(path) > at + SLACK_SECONDS:
                out.append((os.path.basename(skill_dir.rstrip("/\\")), path))
        except OSError:
            continue
    return out


def build(raw_stdin: str) -> str:
    try:
        payload = json.loads(raw_stdin) if raw_stdin else {}
    except ValueError:
        return ""
    path = payload.get("transcript_path") if isinstance(payload, dict) else None
    if not path:
        return ""
    stale = stale_skills(skill_loads(path))
    if not stale:
        return ""
    return _line([p for _, p in stale[:MAX_NAMED]], len(stale))


def _line(paths: List[str], total: int) -> str:
    """One line naming stale SKILL.md paths, always under MAX_BYTES; overflow becomes a count."""
    head = "Stale skill, re-read: "
    out = head
    named = 0
    for p in paths:
        sep = "" if named == 0 else "; "
        tail_reserve = len(f" +{total - named - 1} more") if total - named - 1 else 0
        room = MAX_BYTES - len((out + sep).encode("utf-8")) - tail_reserve
        if len(p.encode("utf-8")) > room:
            if named:
                break
            p = "..." + p.encode("utf-8")[-(room - 3):].decode("utf-8", "ignore")
        out += sep + p
        named += 1
    if total > named:
        out += f" +{total - named} more"
    return out


def main(argv=None) -> int:
    try:
        text = build(sys.stdin.read())
        if text:
            sys.stdout.write(json.dumps(
                {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
            sys.stdout.write("\n")
    except Exception:  # noqa: BLE001 -- fail open: a session start is never blocked by this leg
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
