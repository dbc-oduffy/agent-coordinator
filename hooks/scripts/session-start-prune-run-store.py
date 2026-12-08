"""session-start-prune-run-store.py -- throttled SessionStart trigger for the engine's run-store prune.

The async SessionStart leg (folded into `sessionstart-async-dispatch.py`; sources
startup|resume|compact). It holds no retention rule: the engine entry point
`coordinator-prune-run-store` (published agent-klabauter engine, `coordinator/bin/`) owns the
store location, the age rule and the deletion; this file only decides when to run it. At most one
run per hour per repo, gated by `<repo>/.coordinator-local/run-store-prune/last-run.json`; every
attempt appends one line naming the entry point to `prune.log` beside it. An unresolved engine, an
absent entry point, a timeout or a non-zero exit is logged and leaves the stamp unwritten so the
next session retries. Fail-open: boot is never blocked and `main` returns 0.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _win_portability import no_console_spawn_kwargs  # noqa: E402

ENTRY_POINT = "coordinator-prune-run-store"
THROTTLE_S = 3600
STATE_DIRNAME = Path(".coordinator-local") / "run-store-prune"
STAMP = "last-run.json"
LOG = "prune.log"
INVOKE_TIMEOUT_S = 20.0


def _repo_root(start: str) -> Optional[Path]:
    p = Path(start or os.getcwd()).resolve()
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def _stamp_due(stamp: Path, now: float) -> bool:
    try:
        ts = float(json.loads(stamp.read_text(encoding="utf-8")).get("ts", 0))
    except (OSError, ValueError, AttributeError, TypeError):
        return True
    return now - ts >= THROTTLE_S


def _write_stamp(stamp: Path, now: float) -> None:
    stamp.parent.mkdir(parents=True, exist_ok=True)
    tmp = stamp.with_name(stamp.name + ".tmp")
    tmp.write_text(json.dumps({"ts": now}), encoding="utf-8")
    os.replace(tmp, stamp)


def _log(state: Path, now: float, outcome: str, detail: str = "") -> None:
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(now))}Z entry_point={ENTRY_POINT} outcome={outcome}"
    if detail:
        line += " detail=" + json.dumps(detail[:400])
    try:
        state.mkdir(parents=True, exist_ok=True)
        with open(state / LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        sys.__stderr__.write(f"[session-start-prune-run-store] {line}\n")


def _engine_gate() -> tuple[Optional[Path], str]:
    import _engine_root

    root = _engine_root.resolve_agent_klabauter_root()
    if not root:
        return None, "no stamped agent-klabauter engine registered"
    gate = Path(root) / "coordinator" / "bin" / ENTRY_POINT
    if not gate.is_file():
        return None, f"published engine {root} has no coordinator/bin/{ENTRY_POINT}"
    return gate, ""


def run_hook(cwd: str, now: Optional[float] = None) -> Optional[str]:
    """One throttled prune for the repo containing `cwd`; returns the logged outcome, None when skipped."""
    repo = _repo_root(cwd)
    if repo is None:
        return None
    wall = time.time() if now is None else now
    state = repo / STATE_DIRNAME
    stamp = state / STAMP
    if not _stamp_due(stamp, wall):
        return None
    gate, why = _engine_gate()
    if gate is None:
        _log(state, wall, "entry-point-absent", why)
        return "entry-point-absent"
    try:
        proc = subprocess.run(
            [sys.executable, str(gate)],
            cwd=str(repo),
            capture_output=True,
            timeout=INVOKE_TIMEOUT_S,
            check=False,
            **no_console_spawn_kwargs(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _log(state, wall, "failed", repr(exc))
        return "failed"
    tail = (proc.stdout or b"").decode("utf-8", "replace").strip()[-300:]
    if proc.returncode != 0:
        err = (proc.stderr or b"").decode("utf-8", "replace").strip()[-300:]
        _log(state, wall, f"exit-{proc.returncode}", err or tail)
        return "failed"
    _log(state, wall, "ok", tail)
    _write_stamp(stamp, wall)
    return "ok"


def main(argv=None) -> int:
    try:
        raw = sys.stdin.read()
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        cwd = payload.get("cwd") if isinstance(payload, dict) else ""
        run_hook(cwd if isinstance(cwd, str) else "")
    except BaseException as exc:  # noqa: BLE001 -- fail-open: boot must never wedge
        try:
            sys.__stderr__.write(f"[session-start-prune-run-store] prune failed (fail-open): {exc!r}\n")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
