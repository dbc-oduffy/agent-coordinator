"""SessionStart async leg: start `_converge_box_branches.py` detached, at most once per 4 h per box.

The trigger for cross-box convergence of coordinator-content-repo's per-box day branches (see that script).
Every box loads its hooks from its own coordinator-content-repo checkout, so any session starting anywhere keeps
every box branch merged with every other one. Reads only the checkout's origin URL; the job works
in its own bare mirror. No-op when the hooks are not loaded from a coordinator-content-repo git checkout (an
installed plugin copy) or when COORDINATOR_BOX_CONVERGE=0. Fails open everywhere.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

_HOOKS_DIR = Path(__file__).resolve().parent
if str(_HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOKS_DIR))

THROTTLE_S = 4 * 3600
REPO_ROOT = _HOOKS_DIR.parents[2]
JOB = _HOOKS_DIR / "_converge_box_branches.py"
REPO_NAME = "DoE-claude"


def _origin_url(repo: Path) -> Optional[str]:
    from _win_portability import no_console_spawn_kwargs

    try:
        url = subprocess.run(["git", "-C", str(repo), "config", "--get", "remote.origin.url"],
                             capture_output=True, text=True, timeout=10,
                             **no_console_spawn_kwargs()).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    tail = url.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1].removesuffix(".git")
    return url if tail == REPO_NAME else None


def _stamp_path() -> Path:
    home = os.environ.get("COORDINATOR_SETTINGS_HOME") or str(
        Path(os.environ.get("CLAUDE_HOME") or Path.home()) / ".coordinator-claude-settings")
    return Path(home) / "cache" / "box-branch-converge" / "last-start.json"


def _due(stamp: Path, now: float) -> bool:
    try:
        return now - float(json.loads(stamp.read_text(encoding="utf-8"))["ts"]) >= THROTTLE_S
    except (OSError, ValueError, KeyError, TypeError):
        return True


def _spawn_detached(argv: list) -> bool:
    from _win_portability import no_console_spawn_kwargs

    hidden = no_console_spawn_kwargs()
    flags = hidden.pop("creationflags", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags,
                         start_new_session=os.name != "nt", close_fds=True, **hidden)
        return True
    except (OSError, ValueError):
        return False


def run_hook(now: Optional[float] = None, spawn=_spawn_detached) -> bool:
    if os.environ.get("COORDINATOR_BOX_CONVERGE", "1") == "0" or not JOB.is_file():
        return False
    origin = _origin_url(REPO_ROOT)
    if origin is None:
        return False
    now = time.time() if now is None else now
    stamp = _stamp_path()
    if not _due(stamp, now):
        return False
    if not spawn(["nice", "-n", "19", sys.executable, str(JOB), "--origin", origin] if os.name != "nt"
                 else [sys.executable, str(JOB), "--origin", origin]):
        return False
    stamp.parent.mkdir(parents=True, exist_ok=True)
    tmp = stamp.with_name(stamp.name + ".tmp")
    tmp.write_text(json.dumps({"ts": now}), encoding="utf-8")
    os.replace(tmp, stamp)
    return True


def main() -> int:
    try:
        sys.stdin.read()
    except Exception:
        pass
    try:
        run_hook()
    except Exception as exc:  # noqa: BLE001 -- fail-open: boot must never wedge
        try:
            sys.stderr.write(f"[session-start-converge-box-branches] skipped (fail-open): {exc!r}\n")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
