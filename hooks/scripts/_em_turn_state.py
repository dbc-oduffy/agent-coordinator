"""Per-session EM turn state and pre-submit probe telemetry (stdlib only, fail-open).

State lives in <hub>/<session_id>/: em-turn-state.json holds the open turn,
em-presubmit-probes.jsonl holds one line per counted probe. CLI:
`python3 _em_turn_state.py count <session_id>` prints the session's probe count.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import NamedTuple

STATE_NAME = "em-turn-state.json"
PROBES_NAME = "em-presubmit-probes.jsonl"
ADVISED_PREFIX = "em-presubmit-advised-"
SUBMITTED_PREFIX = "em-turn-submitted-"

ENGINE_SUBMIT_RE = re.compile(
    r"(?:^|[;&|\n`(])\s*(?:\w+=\S*\s+)*(?:python3?\s+)?"
    r"[^\s;&|]*coordinator-invoke\S*\s+[\"']?(?:engine_ask\.submit|workflow\.fire)\b"
)


class ProbeResult(NamedTuple):
    """counted: the probe was appended to the telemetry; advise: emit the one-line advisory."""

    counted: bool
    advise: bool


def _session_dir(hub, session_id: str) -> Path:
    return Path(hub) / session_id


def _read_state(hub, session_id: str) -> dict | None:
    try:
        data = json.loads((_session_dir(hub, session_id) / STATE_NAME).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_state(hub, session_id: str, state: dict) -> bool:
    try:
        sdir = _session_dir(hub, session_id)
        sdir.mkdir(parents=True, exist_ok=True)
        tmp = sdir / f"{STATE_NAME}.{uuid.uuid4().hex}.tmp"
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, sdir / STATE_NAME)
        return True
    except Exception:
        return False


def _reap_markers(sdir: Path, keep_turn_id: str) -> None:
    """Delete per-turn marker files left by earlier turns."""
    try:
        for pattern in (f"{ADVISED_PREFIX}*", f"{SUBMITTED_PREFIX}*"):
            for marker in sdir.glob(pattern):
                if not marker.name.endswith(keep_turn_id):
                    marker.unlink(missing_ok=True)
    except Exception:
        pass


def open_turn(hub, session_id: str, task: bool) -> bool:
    """Start a new turn: fresh turn_id, unsubmitted, earlier turns' markers reaped. True when persisted."""
    turn_id = uuid.uuid4().hex
    ok = _write_state(hub, session_id, {"turn_id": turn_id, "task": bool(task), "submitted": False})
    if ok:
        _reap_markers(_session_dir(hub, session_id), turn_id)
    return ok


def _is_submitted(sdir: Path, state: dict) -> bool:
    return bool(state.get("submitted")) or (sdir / f"{SUBMITTED_PREFIX}{state.get('turn_id')}").exists()


def mark_submitted(hub, session_id: str) -> bool:
    """Record that the open turn reached the engine; later probes are not counted.

    The flag is an exclusive per-turn marker, so a concurrent open_turn rewriting the
    state file cannot erase it; the state file's submitted field is updated best-effort.
    """
    state = _read_state(hub, session_id)
    if state is None or not state.get("turn_id"):
        return False
    sdir = _session_dir(hub, session_id)
    try:
        fd = os.open(sdir / f"{SUBMITTED_PREFIX}{state['turn_id']}", os.O_CREAT | os.O_WRONLY)
        os.close(fd)
    except Exception:
        return False
    state["submitted"] = True
    _write_state(hub, session_id, state)
    return True


def _claim_advisory(sdir: Path, turn_id: object) -> bool:
    """Exclusive-create a per-turn marker so concurrent probes emit the advisory once."""
    try:
        fd = os.open(sdir / f"{ADVISED_PREFIX}{turn_id}", os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        return True
    except Exception:
        return False


def find_git_root(start: str | None = None) -> Path | None:
    """Nearest ancestor of start (default cwd) containing .git; None when absent."""
    try:
        base = Path(start).resolve() if start else Path.cwd().resolve()
        for candidate in (base, *base.parents):
            if (candidate / ".git").exists():
                return candidate
    except Exception:
        pass
    return None


def record_probe(hub, session_id: str, tool: str) -> ProbeResult:
    """Count a probe made in a task turn with no submission yet.

    advise is True only for the first counted probe of the turn. A missing,
    conversational, or submitted turn counts nothing.
    """
    try:
        state = _read_state(hub, session_id)
        sdir = _session_dir(hub, session_id)
        if not state or not state.get("task") or _is_submitted(sdir, state):
            return ProbeResult(False, False)
        line = json.dumps({"ts": time.time(), "turn_id": state.get("turn_id"), "tool": tool})
        sdir.mkdir(parents=True, exist_ok=True)
        with (sdir / PROBES_NAME).open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return ProbeResult(True, _claim_advisory(sdir, state.get("turn_id")))
    except Exception:
        return ProbeResult(False, False)


def probe_count(hub, session_id: str) -> int:
    """Number of counted probes this session (non-empty JSONL lines); 0 on any error."""
    try:
        text = (_session_dir(hub, session_id) / PROBES_NAME).read_text(encoding="utf-8")
        return sum(1 for ln in text.splitlines() if ln.strip())
    except Exception:
        return 0


def _resolve_hub() -> Path | None:
    try:
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from _git_common_dir import resolve_git_common_dir
        from _session_hub_path import hub_for_common

        root = find_git_root()
        if root is not None:
            common = resolve_git_common_dir(str(root))
            return hub_for_common(Path(common)) if common else None
    except Exception:
        pass
    return None


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "count":
        hub = _resolve_hub()
        print(probe_count(hub, argv[1]) if hub else 0)
        return 0
    print("usage: _em_turn_state.py count <session_id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
