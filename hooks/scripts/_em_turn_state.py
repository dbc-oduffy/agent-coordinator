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
from pathlib import Path

STATE_NAME = "em-turn-state.json"
PROBES_NAME = "em-presubmit-probes.jsonl"
SUBMITTED_PREFIX = "em-turn-submitted-"

ENGINE_SUBMIT_RE = re.compile(
    r"(?:^|[;&|\n`(])\s*(?:\w+=\S*\s+)*(?:python3?\s+)?"
    r"[^\s;&|]*coordinator-invoke\S*\s+[\"']?(?:engine_ask\.submit|workflow\.fire)\b"
)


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
        tmp = sdir / f"{STATE_NAME}.{os.urandom(16).hex()}.tmp"
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, sdir / STATE_NAME)
        return True
    except Exception:
        return False


def _reap_markers(sdir: Path, keep_turn_id: str) -> None:
    """Delete per-turn marker files left by earlier turns."""
    try:
        for marker in sdir.glob(f"{SUBMITTED_PREFIX}*"):
            if not marker.name.endswith(keep_turn_id):
                marker.unlink(missing_ok=True)
    except Exception:
        pass


def open_turn(hub, session_id: str, task: bool) -> bool:
    """Start a new turn: fresh turn_id, unsubmitted, earlier turns' markers reaped. True when persisted."""
    turn_id = os.urandom(16).hex()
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


def record_probe(hub, session_id: str, tool: str) -> bool:
    """Count a probe made in a task turn with no submission yet; True when appended.

    A missing, conversational, or submitted turn counts nothing.
    """
    try:
        state = _read_state(hub, session_id)
        sdir = _session_dir(hub, session_id)
        if not state or not state.get("task") or _is_submitted(sdir, state):
            return False
        line = json.dumps({"ts": time.time(), "turn_id": state.get("turn_id"), "tool": tool})
        sdir.mkdir(parents=True, exist_ok=True)
        with (sdir / PROBES_NAME).open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return True
    except Exception:
        return False


def _hub_index_dir() -> Path:
    override = os.environ.get("COORDINATOR_EM_PROBE_HUBS_DIR")
    if override:
        return Path(override)
    uid = os.getuid() if hasattr(os, "getuid") else 0
    from _light_stdlib import temp_dir

    return Path(temp_dir()) / f"coordinator-em-probe-hubs-{uid}"


def _private_index_dir() -> Path | None:
    """The index dir, created 0700; None when it exists but belongs to another user."""
    index = _hub_index_dir()
    index.mkdir(mode=0o700, parents=True, exist_ok=True)
    if hasattr(os, "getuid") and index.stat().st_uid != os.getuid():
        return None
    return index


def remember_hub(hub, session_id: str) -> bool:
    """Record where session_id's telemetry lives so the count CLI finds it from any cwd."""
    try:
        if Path(session_id).name != session_id or session_id in ("", ".", ".."):
            return False
        index = _private_index_dir()
        if index is None:
            return False
        entry = index / session_id
        if entry.is_file() and entry.read_text(encoding="utf-8") == str(hub):
            return True
        entry.write_text(str(hub), encoding="utf-8")
        return True
    except Exception:
        return False


def _remembered_hub(session_id: str) -> Path | None:
    try:
        if Path(session_id).name != session_id or session_id in ("", ".", ".."):
            return None
        entry = _hub_index_dir() / session_id
        if hasattr(os, "getuid") and entry.stat().st_uid != os.getuid():
            return None
        text = entry.read_text(encoding="utf-8").strip()
        return Path(text) if text else None
    except Exception:
        return None


def probe_count(hub, session_id: str) -> int:
    """Number of counted probes this session (non-empty JSONL lines); 0 on any error."""
    try:
        text = (_session_dir(hub, session_id) / PROBES_NAME).read_text(encoding="utf-8")
        return sum(1 for ln in text.splitlines() if ln.strip())
    except Exception:
        return 0


def _resolve_hub(session_id: str) -> Path | None:
    """The hub holding session_id's state: the cwd repo's when it has the session, else the remembered one."""
    cwd_hub = None
    try:
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from _git_common_dir import resolve_git_common_dir
        from _session_hub_path import hub_for_common

        root = find_git_root()
        common = resolve_git_common_dir(str(root)) if root is not None else ""
        cwd_hub = hub_for_common(Path(common)) if common else None
    except Exception:
        pass
    if cwd_hub is not None and _session_dir(cwd_hub, session_id).is_dir():
        return cwd_hub
    return _remembered_hub(session_id) or cwd_hub


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "count":
        hub = _resolve_hub(argv[1])
        print(probe_count(hub, argv[1]) if hub else 0)
        return 0
    print("usage: _em_turn_state.py count <session_id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
