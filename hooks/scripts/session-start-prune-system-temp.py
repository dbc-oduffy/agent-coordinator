"""session-start-prune-system-temp.py -- detached, wall-capped reaper for `<gettempdir()>/coordinator` and `/claude`; the hook leg only arms the child. Fail-open."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Generator
from types import ModuleType

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _coordinator_temp  # noqa: E402
from _coordinator_temp import claude_temp_base  # noqa: E402
from _win_portability import no_console_spawn_kwargs  # noqa: E402

TEMP_THRESHOLD_ENV = "COORDINATOR_DISK_BUDGET_TEMP_THRESHOLD_BYTES"
DEFAULT_TEMP_THRESHOLD = 20 * 1024**3
MAX_AGE_S = 24 * 3600
MIN_UNMARKED_SESSION_AGE_S = 3600
LIVE_PID_STALE_S = 7 * 24 * 3600
THROTTLE_S = 3600
DEFAULT_MAX_WALL_S = 120.0
KEPT_MARK = ".coordinator-kept-failing"
KEPT_MAX = 3
ACTIVITY_PROBE_ENTRIES = 5000
REAPING = ".doe-reaping"
STAMP = ".doe-prune-stamp"
LOCK = ".doe-prune.lock"
CLONE_KIND = "clean-clone"
CLONE_STAMP = ".doe-clean-clone-stamp"
CLONE_LOCK = ".doe-clean-clone.lock"
CLONE_REAPING = ".doe-clean-clone-reaping"
CLONE_SLOT = "clean-clone"
CLONE_ASIDE = ".clean-clone-aside"
CLONE_STAGING_PREFIX = ".clean-clone-new."
CLONE_MAX_AGE_S = 48 * 3600
CLONE_MAX_OPS = 50000
CLONE_MAX_DIR_ENTRIES = 2000
BUSY_PROBE_S = 1.5

_PYTEST_ENTRY = re.compile(r"^(\d+)-[0-9a-fA-F]+$")
_SESSION_ID = re.compile(r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")


class _WallCap(Exception):
    """The child's monotonic deadline passed."""


class _Backoff(Exception):
    """A measured volume is busy; the pass is skipped and its stamp left unwritten."""


class _Run:
    def __init__(self, now: float, deadline: float, session_id: str, projects: str) -> None:
        self.now = now
        self.deadline = deadline
        self.session_id = session_id
        self.projects = projects
        self.candidates = 0
        self.removed = 0
        self.unfinished = False
        self.backed_off = False
        self.over_after: bool | None = None
        self.ops = 0
        self.ops_cap: int | None = None

    def check(self) -> None:
        if time.monotonic() > self.deadline:
            raise _WallCap()
        if self.ops_cap is not None:
            self.ops += 1
            if self.ops > self.ops_cap:
                raise _WallCap()


_PRUNE: ModuleType | None = None


def _prune() -> ModuleType:
    """The age-sweep module, loaded once by path; its `_remove`, `_is_link` and `_owner_verdict` are reused."""
    global _PRUNE
    if _PRUNE is None:
        path = os.path.join(_SCRIPTS_DIR, "session-start-prune-coordinator-temp.py")
        spec = importlib.util.spec_from_file_location("_doe_prune_coordinator_temp", path)
        if spec is None or spec.loader is None:
            raise ImportError(path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PRUNE = mod
    return _PRUNE


def _remove_bounded(path: str, run: _Run) -> None:
    prune = _prune()
    st = os.lstat(path)
    if prune._is_link(path, st) or not stat.S_ISDIR(st.st_mode):
        prune._remove(path)
        return
    with os.scandir(path) as it:
        children = [e.path for e in it]
    for child in children:
        run.check()
        _remove_bounded(child, run)
    os.rmdir(path)


def _reap(path: str, reaping: str, run: _Run) -> bool:
    """Rename `path` into `reaping`, then delete it; an unrenamable entry (in use) is left alone. True when renamed."""
    run.candidates += 1
    try:
        os.makedirs(reaping, exist_ok=True)
        dest = os.path.join(reaping, f"{os.path.basename(path)}.{time.time_ns()}")
        os.rename(path, dest)
    except OSError:
        return False
    try:
        _remove_bounded(dest, run)
        run.removed += 1
    except OSError:
        pass
    return True


def _drain(reaping: str, run: _Run) -> None:
    try:
        with os.scandir(reaping) as it:
            leftovers = [e.path for e in it]
    except OSError:
        return
    for path in leftovers:
        run.check()
        run.candidates += 1
        try:
            _remove_bounded(path, run)
            run.removed += 1
        except OSError:
            continue


def _subdirs(path: str) -> list[os.DirEntry]:
    try:
        with os.scandir(path) as it:
            return [e for e in it if not e.name.startswith(".") and _real_dir(e)]
    except OSError:
        return []


def _real_dir(entry: os.DirEntry) -> bool:
    try:
        return entry.is_dir(follow_symlinks=False) and not _prune()._is_link(entry.path, entry.stat(follow_symlinks=False))
    except OSError:
        return False


def _is_real_dir_path(path: str) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and not _prune()._is_link(path, st)


def _pid_reapable(pid: int, mtime: float, now: float) -> bool:
    import _scratch_root as sroot

    exists, _start = sroot._probe(pid)
    if exists is False:
        return now - mtime > MAX_AGE_S
    if exists is True:
        return now - mtime > LIVE_PID_STALE_S
    return False


def _scan_pytest(pytest_dir: str, reaping: str, run: _Run) -> None:
    entries = []
    for e in _subdirs(pytest_dir):
        m = _PYTEST_ENTRY.match(e.name)
        if m is None:
            continue
        try:
            mtime = e.stat(follow_symlinks=False).st_mtime
        except OSError:
            continue
        entries.append((e.path, int(m.group(1)), mtime, os.path.lexists(os.path.join(e.path, KEPT_MARK))))
    protected = {p for p, _pid, _mt, _k in sorted((x for x in entries if x[3]), key=lambda x: x[2], reverse=True)[:KEPT_MAX]}
    for path, pid, mtime, _kept in entries:
        run.check()
        if path in protected or not _pid_reapable(pid, mtime, run.now):
            continue
        _reap(path, reaping, run)


def _newest_mtime(path: str, own: float, run: _Run) -> float:
    """Newest mtime across `path` and a bounded walk beneath it; a directory's own mtime misses work inside the tree."""
    newest = own
    stack = [path]
    seen = 0
    while stack and seen < ACTIVITY_PROBE_ENTRIES:
        run.check()
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    seen += 1
                    try:
                        if e.is_symlink():
                            continue
                        newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                    except OSError:
                        continue
                    if seen >= ACTIVITY_PROBE_ENTRIES or run.now - newest <= MAX_AGE_S:
                        return newest
        except OSError:
            continue
    return newest


def _scan_slug(slug: os.DirEntry, reaping: str, run: _Run) -> None:
    try:
        slug_mtime = slug.stat(follow_symlinks=False).st_mtime
        with os.scandir(slug.path) as it:
            names = [e.name for e in it]
    except OSError:
        return
    prune = _prune()
    for name in names:
        run.check()
        path = os.path.join(slug.path, name)
        if name == "pytest" and _is_real_dir_path(path):
            _scan_pytest(path, reaping, run)
            continue
        try:
            st = os.lstat(path)
            verdict = prune._owner_verdict(path) if stat.S_ISDIR(st.st_mode) and not prune._is_link(path, st) else "none"
        except OSError:
            continue
        if verdict == "alive" or (verdict == "none" and run.now - _newest_mtime(path, st.st_mtime, run) <= MAX_AGE_S):
            continue
        _reap(path, reaping, run)
    if run.now - slug_mtime > MAX_AGE_S:
        with contextlib.suppress(OSError):
            os.rmdir(slug.path)


def _scan_coordinator(root: str, reaping: str, run: _Run) -> None:
    for slug in _subdirs(root):
        run.check()
        if slug.name.startswith("_"):
            continue
        _scan_slug(slug, reaping, run)


def _volumes_busy(dirs: list[str]) -> bool:
    """True when a small synced write into any of `dirs` takes longer than BUSY_PROBE_S."""
    for d in dirs:
        started = time.monotonic()
        try:
            with tempfile.TemporaryFile(dir=d) as fh:
                fh.write(b"x" * 4096)
                fh.flush()
                os.fsync(fh.fileno())
        except OSError:
            continue
        if time.monotonic() - started > BUSY_PROBE_S:
            return True
    return False


def _bounded_names(path: str, keep: Callable[[str], bool] = lambda _name: True) -> tuple[list[str], bool]:
    """Up to CLONE_MAX_DIR_ENTRIES names under `path` passing `keep`; the flag is True when more existed."""
    names: list[str] = []
    try:
        with os.scandir(path) as it:
            for e in it:
                if not keep(e.name):
                    continue
                if len(names) >= CLONE_MAX_DIR_ENTRIES:
                    return names, True
                names.append(e.name)
    except OSError:
        pass
    return names, False


def _scan_clean_clones(root: str, reaping: str, run: _Run) -> None:
    """Per repo dir under the scratch root: drain the aside dir, reap a slot clone or abandoned staging dir idle past CLONE_MAX_AGE_S."""
    if _volumes_busy([root, tempfile.gettempdir()]):
        run.backed_off = True
        raise _Backoff()
    prune = _prune()
    run.ops, run.ops_cap = 0, CLONE_MAX_OPS
    repos, more = _bounded_names(root, lambda name: not name.startswith("."))
    if more:
        run.unfinished = True
    for repo in repos:
        run.check()
        base = os.path.join(root, repo)
        if repo.startswith(".") or not _is_real_dir_path(base):
            continue
        aside = os.path.join(base, CLONE_ASIDE)
        if _is_real_dir_path(aside):
            _drain(aside, run)
        children, more = _bounded_names(base, lambda name: name == CLONE_SLOT or name.startswith(CLONE_STAGING_PREFIX))
        if more:
            run.unfinished = True
        for name in children:
            run.check()
            if name != CLONE_SLOT and not name.startswith(CLONE_STAGING_PREFIX):
                continue
            path = os.path.join(base, name)
            try:
                st = os.lstat(path)
                if not stat.S_ISDIR(st.st_mode) or prune._is_link(path, st) or prune._owner_verdict(path) == "alive":
                    continue
                if run.now - _newest_mtime(path, st.st_mtime, run) <= CLONE_MAX_AGE_S:
                    continue
            except OSError:
                continue
            _reap(path, reaping, run)


def _temp_threshold() -> int:
    try:
        return int(os.environ.get(TEMP_THRESHOLD_ENV, DEFAULT_TEMP_THRESHOLD))
    except ValueError:
        return DEFAULT_TEMP_THRESHOLD


def _pytest_size_candidates(pytest_dir: str, run: _Run) -> list[tuple[float, str]]:
    found = []
    for e in _subdirs(pytest_dir):
        run.check()
        if _PYTEST_ENTRY.match(e.name) is None or os.path.lexists(os.path.join(e.path, KEPT_MARK)):
            continue
        try:
            mtime = e.stat(follow_symlinks=False).st_mtime
        except OSError:
            continue
        import _scratch_root as sroot

        if sroot._probe(int(e.name.split("-", 1)[0]))[0] is True:
            continue
        found.append((_newest_mtime(e.path, mtime, run), e.path))
    return found


def _size_candidates(root: str, run: _Run) -> list[tuple[float, str]]:
    """Entries the age pass kept only for age: no live pid, no live owner mark, no link, not `_`-slug, not this session."""
    prune = _prune()
    found: list[tuple[float, str]] = []
    for slug in _subdirs(root):
        run.check()
        if slug.name.startswith("_"):
            continue
        try:
            with os.scandir(slug.path) as it:
                names = [e.name for e in it]
        except OSError:
            continue
        for name in names:
            run.check()
            if name.startswith(".") or (run.session_id and run.session_id in name):
                continue
            path = os.path.join(slug.path, name)
            if name == "pytest" and _is_real_dir_path(path):
                found.extend(_pytest_size_candidates(path, run))
                continue
            try:
                st = os.lstat(path)
                if prune._is_link(path, st):
                    continue
                verdict = prune._owner_verdict(path) if stat.S_ISDIR(st.st_mode) else "none"
            except OSError:
                continue
            if verdict != "alive":
                found.append((_newest_mtime(path, st.st_mtime, run), path))
    return found


def _entry_bytes(path: str, run: _Run) -> int:
    try:
        st = os.lstat(path)
    except OSError:
        return 0
    if not stat.S_ISDIR(st.st_mode):
        return st.st_size
    return _coordinator_temp.tree_bytes(path, run.deadline)["bytes"]


def _size_pass(root: str, reaping: str, run: _Run) -> None:
    """While the base is over the threshold (an incomplete measure reads as over), reap candidates oldest-first."""
    threshold = _temp_threshold()
    measured = _coordinator_temp.tree_bytes(root, run.deadline)
    remaining, known = measured["bytes"], measured["complete"]
    run.over_after = remaining > threshold or not known
    if not run.over_after:
        return
    for _mtime, path in sorted(_size_candidates(root, run)):
        run.check()
        size = _entry_bytes(path, run)
        if _reap(path, reaping, run):
            remaining -= size
            run.over_after = remaining > threshold or not known
        if not run.over_after:
            return


def _census(max_wall_s: float) -> dict:
    """Bytes of the coordinator base by slug and by producer, plus `total_bytes`."""
    deadline = time.monotonic() + max_wall_s
    bases = _coordinator_temp.coordinator_temp_bases()
    result = dict(_coordinator_temp.temp_census(bases[0], deadline))
    result["total_bytes"] = sum(result["by_slug"].values())
    for base in bases[1:]:
        extra = _coordinator_temp.temp_census(base, deadline)
        extra["total_bytes"] = sum(extra["by_slug"].values())
        result.setdefault("bases", {})[_base_label(base)] = extra
        result["complete"] = result["complete"] and extra["complete"]
    return result


def _transcript_mtime(project_dirs: list[str], session: str) -> float | None:
    newest = None
    for d in project_dirs:
        try:
            m = os.stat(os.path.join(d, f"{session}.jsonl")).st_mtime
        except OSError:
            continue
        newest = m if newest is None else max(newest, m)
    return newest


def _scan_claude(root: str, reaping: str, run: _Run) -> None:
    try:
        with os.scandir(run.projects) as it:
            project_dirs = [e.path for e in it if e.is_dir()]
    except OSError:
        return
    for project in _subdirs(root):
        for session in _subdirs(project.path):
            run.check()
            if session.name == run.session_id or _SESSION_ID.match(session.name) is None:
                continue
            try:
                dir_mtime = session.stat(follow_symlinks=False).st_mtime
            except OSError:
                continue
            seen = _transcript_mtime(project_dirs, session.name)
            if seen is None:
                if run.now - _newest_mtime(session.path, dir_mtime, run) <= MIN_UNMARKED_SESSION_AGE_S:
                    continue
            elif run.now - seen <= MAX_AGE_S:
                continue
            _reap(session.path, reaping, run)


@contextlib.contextmanager
def _lock(root: str, max_wall_s: float, name: str = LOCK) -> Generator[bool]:
    """Yield True when this process holds `<root>/<name>`; a lock older than the wall cap is taken over."""
    path = os.path.join(root, name)
    held = False
    for _attempt in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                age = time.time() - os.stat(path).st_mtime
            except OSError:
                continue
            if age <= max_wall_s:
                break
            try:
                os.unlink(path)
            except OSError:
                break
            continue
        except OSError:
            break
        with os.fdopen(fd, "w") as fh:
            fh.write(str(os.getpid()))
        held = True
        break
    try:
        yield held
    finally:
        if held:
            with contextlib.suppress(OSError):
                os.unlink(path)


def _root_files(kind: str) -> tuple[str, str, str]:
    """(stamp, lock, reaping) names for a root kind; the scratch root gets its own so it never shares the temp roots' marks."""
    if kind == CLONE_KIND:
        return CLONE_STAMP, CLONE_LOCK, CLONE_REAPING
    return STAMP, LOCK, REAPING


def _stamp_fresh(root: str, name: str = STAMP) -> bool:
    try:
        return time.time() - os.stat(os.path.join(root, name)).st_mtime < THROTTLE_S
    except OSError:
        return False


def _touch_stamp(root: str, name: str = STAMP) -> None:
    with contextlib.suppress(OSError):
        with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
            fh.write(str(time.time()))


def _claude_projects_dir() -> str:
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(home, "projects")


def _base_label(base: object) -> str:
    return f"coordinator@{base}"


def _roots() -> tuple[tuple[str, str, Callable[[str, str, _Run], None]], ...]:
    import _scratch_root as sroot

    bases = _coordinator_temp.coordinator_temp_bases()
    roots = [("coordinator", str(bases[0]), _scan_coordinator)]
    roots += [(_base_label(base), str(base), _scan_coordinator) for base in bases[1:]]
    roots.append(("claude", str(claude_temp_base()), _scan_claude))
    scratch = sroot._root_from_registry()
    if scratch is not None:
        roots.append((CLONE_KIND, str(scratch), _scan_clean_clones))
    return tuple(roots)


def _live_root(root: str) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(root).st_mode) and not _prune()._is_link(root, os.lstat(root))
    except OSError:
        return False


def run_child(
    max_wall_s: float = DEFAULT_MAX_WALL_S,
    session_id: str = "",
    ignore_throttle: bool = False,
    now: float | None = None,
) -> dict:
    """One reaper run over the temp roots and, when `paths.scratch_root` is set, its clean-clone slots; returns {candidates, removed, unfinished, backed_off, roots, over_threshold_after (None when the coordinator size pass did not run)}."""
    run = _Run(
        time.time() if now is None else now,
        time.monotonic() + max_wall_s,
        session_id,
        _claude_projects_dir(),
    )
    ran: list[str] = []
    roots = _roots()
    end = run.deadline
    for index, (kind, root, scan) in enumerate(roots):
        run.deadline = min(end, time.monotonic() + max(0.0, end - time.monotonic()) / (len(roots) - index))
        stamp, lock, reaping_name = _root_files(kind)
        run.ops_cap = None
        try:
            if not _live_root(root) or (not ignore_throttle and _stamp_fresh(root, stamp)):
                continue
            with _lock(root, max_wall_s, lock) as held:
                if not held:
                    continue
                reaping = os.path.join(root, reaping_name)
                _drain(reaping, run)
                scan(root, reaping, run)
                if kind.startswith("coordinator"):
                    over_before = run.over_after
                    _size_pass(root, reaping, run)
                    run.over_after = bool(over_before) or run.over_after
                ran.append(kind)
                _touch_stamp(root, stamp)
        except _WallCap:
            run.unfinished = True
        except _Backoff:
            continue
    return {
        "candidates": run.candidates,
        "removed": run.removed,
        "unfinished": run.unfinished,
        "backed_off": run.backed_off,
        "roots": ran,
        "over_threshold_after": run.over_after,
    }


def child_argv(session_id: str, max_wall_s: float = DEFAULT_MAX_WALL_S) -> list:
    """argv of the detached child: this script by absolute path, capped at `max_wall_s`."""
    argv = [sys.executable, os.path.abspath(__file__), "--child", "--max-wall-s", str(max_wall_s)]
    if session_id:
        argv += ["--session-id", session_id]
    return argv


def _spawn_detached(argv: list) -> None:
    kwargs = no_console_spawn_kwargs()
    kwargs.update(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if sys.platform == "win32":
        base = kwargs["creationflags"] | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        kwargs["creationflags"] = base | 0x01000000
        try:
            subprocess.Popen(argv, **kwargs)
            return
        except OSError:
            kwargs["creationflags"] = base
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(argv, **kwargs)


def _any_due() -> bool:
    return any(_live_root(root) and not _stamp_fresh(root, _root_files(kind)[0]) for kind, root, _scan in _roots())


def main(argv=None) -> int:
    try:
        if argv is not None:
            ap = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
            ap.add_argument("--child", action="store_true")
            ap.add_argument("--max-wall-s", type=float, default=DEFAULT_MAX_WALL_S)
            ap.add_argument("--session-id", default="")
            ap.add_argument("--ignore-throttle", action="store_true")
            ap.add_argument("--census", action="store_true")
            args, _unknown = ap.parse_known_args(argv)
            if args.child and args.census:
                print(json.dumps(_census(args.max_wall_s)))
                return 0
            if args.child:
                print(json.dumps(run_child(args.max_wall_s, args.session_id, args.ignore_throttle)))
                return 0
        raw = sys.stdin.read()
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        sid = payload.get("session_id") if isinstance(payload, dict) else ""
        if _any_due():
            _spawn_detached(child_argv(sid if isinstance(sid, str) else ""))
    except BaseException as exc:  # noqa: BLE001 -- fail-open: boot must never wedge
        with contextlib.suppress(Exception):
            sys.stderr.write(f"[session-start-prune-system-temp] failed (fail-open): {exc!r}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
