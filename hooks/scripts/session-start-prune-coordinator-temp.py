"""session-start-prune-coordinator-temp.py -- age sweep of `~/.coordinator-temp/`.

The async SessionStart leg (folded into `sessionstart-async-dispatch.py`; sources
startup|resume|compact). `~/.coordinator-temp/` is the one sanctioned temp location directly under
the home folder (see AN-AGENT-WRITE-TO-THE-HOME-ROOT-IS-REFUSED); this removes each top-level entry
there whose newest mtime, including its descendants, is older than 24 h. An entry holding an owner
mark (`.owner.json`, see `_scratch_root.py`) is keyed on its owner, not its age: a live or unknowable
owner spares it whatever its age, a provably dead owner removes it regardless of age. Unmarked
entries keep the 24 h rule.

Invariants: nothing outside the temp dir is touched; a symlink or junction is unlinked as a link and
never followed or recursed into; a temp dir that is itself a link is skipped. Bounded by an entry
cap and a deadline. In-process stdlib only (no spawn, no console window). Fail-open: any exception
is swallowed and `main` returns 0.
"""
from __future__ import annotations

import os
import stat
import sys
import time
from pathlib import Path

TEMP_DIRNAME = ".coordinator-temp"
MAX_AGE_S = 24 * 3600
MAX_ENTRIES = 20000
DEADLINE_S = 10.0


_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))


def _owner_verdict(path: str) -> str:
    """'none' (unmarked), 'alive' (live or unknowable owner), or 'dead' (provably dead owner).

    Trap: when `_scratch_root` cannot load, a present mark reads 'alive' so a live run's dir is never
    aged out blind.
    """
    mark_path = os.path.join(path, ".owner.json")
    try:
        if _SCRIPTS_DIR not in sys.path:
            sys.path.insert(0, _SCRIPTS_DIR)
        import _scratch_root as sroot

        mark = sroot.read_owner(Path(path))
        if mark is None:
            return "none"
        return "dead" if sroot.owner_alive(mark) is False else "alive"
    except Exception:
        return "alive" if os.path.lexists(mark_path) else "none"


def _is_link(path: str, st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or bool(getattr(os.path, "isjunction", lambda _p: False)(path))


def _newest(path: str, st: os.stat_result, budget: list[int]) -> float:
    """Newest lstat mtime under `path`; links count as leaves. Budget exhaustion reads as 'now'."""
    newest = st.st_mtime
    if not stat.S_ISDIR(st.st_mode) or _is_link(path, st):
        return newest
    try:
        with os.scandir(path) as it:
            for entry in it:
                budget[0] -= 1
                if budget[0] <= 0:
                    return time.time()
                child = os.lstat(entry.path)
                newest = max(newest, _newest(entry.path, child, budget))
    except OSError:
        return time.time()
    return newest


def _remove(path: str) -> None:
    st = os.lstat(path)
    if _is_link(path, st):
        try:
            os.unlink(path)
        except OSError:
            os.rmdir(path)
        return
    if stat.S_ISDIR(st.st_mode):
        with os.scandir(path) as it:
            children = [e.path for e in it]
        for child in children:
            _remove(child)
        os.rmdir(path)
        return
    try:
        os.unlink(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE)
        os.unlink(path)


def prune(home: str, now: float | None = None, max_age_s: float = MAX_AGE_S) -> list[str]:
    """Delete stale top-level entries of `<home>/.coordinator-temp`; return the removed names."""
    now = time.time() if now is None else now
    temp = os.path.join(home, TEMP_DIRNAME)
    try:
        st = os.lstat(temp)
    except OSError:
        return []
    if _is_link(temp, st) or not stat.S_ISDIR(st.st_mode):
        return []
    deadline = time.monotonic() + DEADLINE_S
    budget = [MAX_ENTRIES]
    removed: list[str] = []
    with os.scandir(temp) as it:
        names = [e.name for e in it]
    for name in names:
        if time.monotonic() > deadline:
            break
        path = os.path.join(temp, name)
        try:
            est = os.lstat(path)
            verdict = _owner_verdict(path) if stat.S_ISDIR(est.st_mode) and not _is_link(path, est) else "none"
            if verdict == "alive":
                continue
            if verdict == "none" and now - _newest(path, est, budget) < max_age_s:
                continue
            _remove(path)
            removed.append(name)
        except OSError:
            continue
    return removed


def main() -> int:
    try:
        try:
            sys.stdin.read()
        except Exception:
            pass
        home = os.path.expanduser("~")
        if home and home != "~":
            prune(home)
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
