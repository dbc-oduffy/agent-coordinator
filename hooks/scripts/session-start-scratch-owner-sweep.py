"""session-start-scratch-owner-sweep.py -- owner-keyed sweep of `paths.scratch_root/<repo>/<tool>/<run_id>`.

The async SessionStart leg (folded into `sessionstart-async-dispatch.py`; sources
startup|resume|compact). Removes a scratch leaf only when its `.owner.json` mark (see
`_scratch_root.py`) names an owner that is provably dead on this host. A live, other-host or
unknowable owner, an unmarked leaf and a leaf whose mark is unreadable are all left alone: age is never
the key here (the audit, `coordinator/scripts/scratch_audit.py`, reports what this leaves).

Invariants: only the leaf depth `<root>/<repo>/<tool>/<run_id>` is considered, so nothing at the root
or repo level is touched; a `<tool>` folder goes only when this pass emptied it, since an empty one it
did not empty may be another session's new folder; a symlink or junction is unlinked as a link and never followed; a root that
is itself a link is skipped. Bounded by a visit cap and a deadline. In-process stdlib only (no spawn,
no console window). Fail-open: any exception is swallowed and `main` returns 0. Each removal is appended,
as it happens, to the engine's `<settings-home>/disk-budget/deletions.log`.
"""
from __future__ import annotations

import importlib.util
import os
import stat
import sys
import time
from pathlib import Path
from types import ModuleType

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import _scratch_root as _sroot  # noqa: E402

MAX_VISITS = 20000
DEADLINE_S = 10.0

_PRUNE_MODULE: ModuleType | None = None


def _prune() -> ModuleType:
    """The sibling prune script, loaded once for its link-safe `_remove`/`_is_link`."""
    global _PRUNE_MODULE
    if _PRUNE_MODULE is None:
        spec = importlib.util.spec_from_file_location(
            "_scratch_owner_sweep_prune", str(_SCRIPTS_DIR / "session-start-prune-coordinator-temp.py")
        )
        if spec is None or spec.loader is None:
            raise ImportError("session-start-prune-coordinator-temp.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PRUNE_MODULE = mod
    return _PRUNE_MODULE


def _subdirs(path: str) -> list[str]:
    """Names of real (non-link) child directories of `path`; empty on any error."""
    prune = _prune()
    names: list[str] = []
    try:
        with os.scandir(path) as it:
            for entry in it:
                st = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(st.st_mode) and not prune._is_link(entry.path, st):
                    names.append(entry.name)
    except OSError:
        return []
    return names


def _log_removal(path: str, reason: str) -> None:
    """Append one line in the engine's `append_deletion_log` format; bytes are 0 because no size is measured."""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    name = path.replace("\n", " ")
    try:
        log = _sroot._settings_home() / "disk-budget" / "deletions.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(f"{stamp}\t0\tscratch-owner-sweep:{reason}\t{name}\n")
    except (OSError, UnicodeError):
        pass


def sweep(root: Path | None = None) -> list[str]:
    """Delete dead-owner leaves under `root` (default `paths.scratch_root`); return `repo/tool/run_id` names,
    plus `repo/tool` for each folder that emptied."""
    resolved = _sroot._root_from_registry() if root is None else Path(root)
    if resolved is None:
        return []
    base = str(resolved)
    prune = _prune()
    try:
        if prune._is_link(base, os.lstat(base)) or not os.path.isdir(base):
            return []
    except OSError:
        return []
    deadline = time.monotonic() + DEADLINE_S
    visits = MAX_VISITS
    removed: list[str] = []
    for repo in _subdirs(base):
        for tool in _subdirs(os.path.join(base, repo)):
            tool_dir = os.path.join(base, repo, tool)
            removed_leaf = False
            for run_id in _subdirs(tool_dir):
                visits -= 1
                if visits <= 0 or time.monotonic() > deadline:
                    return removed
                leaf = os.path.join(tool_dir, run_id)
                mark = _sroot.read_owner(Path(leaf))
                if mark is None or _sroot.owner_alive(mark) is not False:
                    continue
                try:
                    prune._remove(leaf)
                    removed.append(f"{repo}/{tool}/{run_id}")
                    removed_leaf = True
                    _log_removal(leaf, "dead-owner")
                except OSError:
                    continue
            if not removed_leaf:
                continue
            try:
                os.rmdir(tool_dir)
                removed.append(f"{repo}/{tool}")
                _log_removal(tool_dir, "emptied-tool-dir")
            except OSError:
                pass
    return removed


def main() -> int:
    try:
        try:
            sys.stdin.read()
        except Exception:
            pass
        sweep()
    except BaseException:  # noqa: BLE001 -- fail-open: boot must never wedge
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
