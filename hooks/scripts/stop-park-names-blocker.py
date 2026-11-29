"""Stop-dispatch REGISTRY member: advises when an EM park instruction names no durable record path."""

from __future__ import annotations

import json
import os
import re
import sys

_KILL_SWITCH = "COORDINATOR_HOOK_STOP_PARK_NAMES_BLOCKER_DISABLED"
_TAIL_BYTES = 262144

_PARK_RE = re.compile(
    r"\b(?:park(?:ing)?|hold)\b[^.!?\n]*\b(?:until|once|pending)\b"
    r"|\brefire once\b",
    re.IGNORECASE,
)
_RECORD_PATH_RE = re.compile(r"\b(?:state|docs)/\S+\.(?:md|ya?ml)\b")

ADVISORY = (
    "[park] A-PARK-NAMES-ITS-BLOCKER-IN-A-DURABLE-RECORD: this message parks or holds work "
    "but cites no record path. Name the blocker, write it to a durable record (handoff, "
    "queue row or plan row, by repo-relative path) and surface the park to the PM."
)


def _final_assistant_text(transcript_path: str) -> str:
    if not transcript_path or not os.path.isfile(transcript_path):
        return ""
    size = os.path.getsize(transcript_path)
    with open(transcript_path, "rb") as fh:
        if size > _TAIL_BYTES:
            fh.seek(size - _TAIL_BYTES)
        tail = fh.read().decode("utf-8", "replace")
    last = ""
    for line in tail.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("type") != "assistant":
            continue
        msg = entry.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        parts = [
            b.get("text", "")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        ]
        last = "\n".join(parts) if parts else ""
    return last


def is_unanchored_park(text: str) -> bool:
    # invariant: the record path is the durable-record test; a blocker name is only the advisory's ask.
    return bool(_PARK_RE.search(text)) and not _RECORD_PATH_RE.search(text)


def main() -> int:
    try:
        if os.environ.get(_KILL_SWITCH) == "1":
            return 0
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict) or payload.get("agent_id"):
            return 0
        text = _final_assistant_text(payload.get("transcript_path") or "")
        if text and is_unanchored_park(text):
            sys.stdout.write(ADVISORY + "\n")
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
