#!/usr/bin/env python3
"""warm-idle-cpu-measure -- what an idle warm server and supervisor cost, over a private copy of real records.

Default call (no arguments): boots a private server and supervisor pair over copies of each registered
repo's record folders, serves one request per repo, waits for discovery to settle, sends nothing for
`--seconds` (600), then prints one JSON object with the server, workers, supervisor and total percent of
one core and the requests served in the window, and stops the pair. Exit 0 under 1.0% total, 1 at or
above it, 2 when requests is not 0 or a pair process was replaced or died mid-window.

    warm-idle-cpu-measure                      # 600 s window over the registered repos
    warm-idle-cpu-measure --seconds 60 --repo <root> [--repo <root> ...]
    warm-idle-cpu-measure --engine-root <dir>  # measure another engine tree (needs coordinator_core/)
    warm-idle-cpu-measure --legs               # per-leg cpu_ms, opens, listings, one JSON line per leg per pass

`--legs` runs the real `_ServerContext._idle_tick` in this process over the same copies, one pass at a
time with the clock advanced `--tick-advance` seconds per pass, until the per-leg opens and listings
repeat for `--settle-passes` passes, then prints that last pass. Each leg is timed with `time.thread_time`
and counted with an audit hook on `open`, `os.listdir` and `os.scandir`; `_tick_other` is the tick's own
code around the legs and `_other_threads` is the process CPU no tick thread spent (threads a leg starts).

Without `--work-dir` the copy is a mirror kept between runs, one per source list: only files whose size or
mtime differ are copied again, and everything but the record folders is rebuilt.

The private copy never touches a live repo: records are copied with timestamps kept, pids and session ids
live on this machine are replaced, and every spawn other than `git` is refused in the measured processes
(a refused spawn is counted as `blocked_spawns`). The private settings home leaves `paths.scratch_root` and
`paths.build_root` unset: `recovery_roots.served_root_excluded` drops a repo under them.

Launch with the thread caps the box guard asks for:
    OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \\
        python3 coordinator/bin/warm-idle-cpu-measure.py
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import inspect
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

BUDGET_PCT = 1.0
DEFAULT_SECONDS = 600.0
SAMPLE_SECS = 2.0
EXIT_OK, EXIT_OVER_BUDGET, EXIT_INVALID = 0, 1, 2

#: Record folders copied from each source repo into its private checkout.
REPO_RECORD_DIRS = (
    "state/warp",
    "scratch/warp",
    ".coordinator-local/ask-spool",
    ".coordinator-local/unlanded-ask",
    ".coordinator-local/coordinator-sessions/workflow-fires",
)
#: Record folders copied from the real settings home into the private one.
SETTINGS_RECORD_DIRS = ("host-sessions", "ceremony-runs")
IDLE_MINUTES_FLOOR = 60
SETTLE_STABLE_SECS = 30.0
SETTLE_MIN_SECS = 120.0
SETTLE_MAX_SECS = 900.0
SETTLE_REL_TOLERANCE = 0.2
FLUSH_WAIT_SECS = 17.0
_PID_FIELD = re.compile(r'("(?:[A-Za-z_]*_)?pid"\s*:\s*)(\d+)')
_STUB_LOG_ENV = "WARM_IDLE_MEASURE_STUB_LOG"
_LISTENER_AUTOSTART_ENV = "COORDINATOR_WARM_LISTENER_AUTOSTART"

#: The legs `_ServerContext._idle_tick` runs: (name, module or class path, attribute).
LEGS = (
    ("maintain_fire_owners", "coordinator_core.warm.server:_DrainTrigger", "maintain_fire_owners"),
    ("completion", "coordinator_core.ops.workflow_fire.completion", "on_idle_tick"),
    ("atlas_catchup", "coordinator_core.cartography.atlas_catchup", "on_idle_tick"),
    ("land_resume", "coordinator_core.warm.server:_ServerContext", "_land_resume_tick"),
    ("staged_stall", "coordinator_core.ops.dispatch_emit.staged_stall", "on_idle_tick"),
    ("stranded_wait", "coordinator_core.ops.dispatch_emit.stranded_wait", "on_idle_tick"),
    ("held_tick", "coordinator_core.ask_spool.drain", "held_tick"),
    ("pending_tick", "coordinator_core.warm.server:_DrainTrigger", "pending_tick"),
    ("pending_oracle", "coordinator_core.ops.dispatch_emit.pending_oracle", "on_idle_tick"),
    ("maintenance_tick", "coordinator_core.git.maintenance_tick", "on_idle_tick"),
    ("retry_pending_notifications", "coordinator_core.session_ceremonies", "retry_pending_notifications"),
)


def _bootstrap(engine_root: Optional[str]) -> Path:
    """Put the engine on `sys.path` (`engine_root` first when given) and return the tree `coordinator_core` loads from."""
    if engine_root:
        root = str(Path(engine_root).resolve())
        sys.path.insert(0, root)
    else:
        lib = str(Path(__file__).resolve().parent / "lib")
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import cc_invoke

        cc_invoke.ensure_engine_on_path(__file__)
    import coordinator_core

    return Path(coordinator_core.__file__).resolve().parent.parent


def _install_spawn_stub() -> None:
    """Refuse every subprocess spawn except `git`, counting refusals in `WARM_IDLE_MEASURE_STUB_LOG`.

    Self-contained: `stub_source` ships this function's source as the measured processes' `sitecustomize`.
    """
    import errno
    import os
    import subprocess

    log = os.environ.get("WARM_IDLE_MEASURE_STUB_LOG")
    real_init = subprocess.Popen.__init__

    def guarded(self, args, *a, **k) -> None:
        if isinstance(args, (list, tuple)):
            first = os.fsdecode(args[0]) if args else ""
        else:
            parts = os.fsdecode(args).split()
            first = parts[0] if parts else ""
        name = os.path.basename(first).lower()
        if name not in ("git", "git.exe"):
            if log:
                try:
                    with open(log, "a", encoding="utf-8") as fh:
                        fh.write(name + "\n")
                except OSError:
                    pass
            raise OSError(errno.EPERM, "spawn refused by warm-idle-cpu-measure: " + name)
        return real_init(self, args, *a, **k)

    subprocess.Popen.__init__ = guarded  # type: ignore[method-assign]


def stub_source() -> str:
    """The `sitecustomize.py` text that installs the spawn stub in a measured process."""
    return inspect.getsource(_install_spawn_stub) + "\n\n_install_spawn_stub()\n"


def _git(cwd: Path, args: list) -> None:
    from coordinator_core.git.run import run_git

    res = run_git(["-c", "user.name=measure", "-c", "user.email=measure@example.invalid", *args], cwd=str(cwd))
    if res.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed in {cwd}: {(res.stderr or '').strip()[:200]}")


def init_checkout(dest: Path) -> None:
    """A fresh git checkout on `main` with one empty commit: `recovery_roots.eligible` reads its HEAD."""
    dest.mkdir(parents=True, exist_ok=True)
    _git(dest, ["init", "-q", "-b", "main"])
    _git(dest, ["commit", "-q", "--allow-empty", "-m", "measure base"])


def _remove(path: Path) -> None:
    """Delete a file, link or folder, making a read-only entry writable when the platform refuses it."""

    def retry(func: Callable[[str], None], target: str, _exc: object) -> None:
        os.chmod(target, stat.S_IRWXU)
        func(target)

    if path.is_symlink() or not path.is_dir():
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except PermissionError:
            retry(os.unlink, str(path), None)
    else:
        shutil.rmtree(path, **{"onexc" if sys.version_info >= (3, 12) else "onerror": retry})


def _copy_tree(src: Path, dst: Path) -> int:
    """Make `dst` match `src`, keeping file and folder timestamps; the number of files copied.

    A file is copied only when its size or mtime_ns differs, and what `src` lacks is deleted from `dst`.
    invariant: symlinks are left out, since a copied absolute link would lead the measured engine back into the live repo."""
    if src.is_symlink() or not src.is_dir():
        if os.path.lexists(dst):
            _remove(dst)
        return 0
    if dst.is_symlink() or (os.path.lexists(dst) and not dst.is_dir()):
        _remove(dst)
    dst.mkdir(parents=True, exist_ok=True)
    with os.scandir(dst) as entries:
        have = {entry.name: entry for entry in entries}
    copied = 0
    with os.scandir(src) as entries:
        wanted = [entry for entry in entries if not entry.is_symlink()]
    for entry in wanted:
        old = have.pop(entry.name, None)
        target = dst / entry.name
        if entry.is_dir(follow_symlinks=False):
            copied += _copy_tree(Path(entry.path), target)
            continue
        try:
            new = entry.stat(follow_symlinks=False)
            if old is not None:
                if old.is_file(follow_symlinks=False):
                    st = os.lstat(target)
                    if (st.st_size, st.st_mtime_ns) == (new.st_size, new.st_mtime_ns):
                        continue
                _remove(target)
            shutil.copy2(entry.path, target)
        except FileNotFoundError:  # the live source dropped it mid-walk
            continue
        copied += 1
    for name in have:
        _remove(dst / name)
    shutil.copystat(src, dst)
    return copied


def _repo_copy(work: Path, index: int, src: Path) -> Path:
    return work / "repos" / f"{index}-{src.name}"


def mirror_dir(sources: list) -> Path:
    """The persistent work folder for this source list, under the managed temp root."""
    from coordinator_core.temp_layout import managed_tempdir

    key = hashlib.sha256("\n".join(str(src) for src in sources).encode("utf-8")).hexdigest()[:16]
    path = managed_tempdir() / "warm-idle-mirror" / key
    path.mkdir(parents=True, exist_ok=True)
    return path


def wipe_mirror(work: Path, sources: list) -> None:
    """Delete everything in the tool's own mirror except the copied record folders."""
    keep = {_repo_copy(work, i, src) / rel for i, src in enumerate(sources) for rel in REPO_RECORD_DIRS}
    keep.update(work / "settings" / rel for rel in SETTINGS_RECORD_DIRS)
    keep.update(work.glob("settings/machine-local/engine-records/*/coordinator-warp-stage-waits"))
    above = {parent for path in keep for parent in path.parents}

    def prune(folder: Path) -> None:
        for path in list(folder.iterdir()):
            real_dir = path.is_dir() and not path.is_symlink()
            if real_dir and path in keep:
                continue
            if real_dir and path in above:
                prune(path)
            else:
                _remove(path)

    prune(work)


@contextlib.contextmanager
def _work_dir(requested: Optional[str], sources: list) -> Iterator[Path]:
    """The private work folder: `requested` as is, else the locked and wiped mirror, else a fresh temp dir."""
    if requested:
        work = Path(requested).resolve()
        work.mkdir(parents=True, exist_ok=True)
        yield work
        return
    from coordinator_core.locked_write import _plat_try_lock, _plat_unlock
    from coordinator_core.temp_layout import make_managed_temp_dir

    mirror = mirror_dir(sources)
    fd = os.open(mirror.with_name(mirror.name + ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if _plat_try_lock(fd):
            try:
                wipe_mirror(mirror, sources)
                yield mirror
            finally:
                _plat_unlock(fd)
            return
    finally:
        os.close(fd)
    print("another run holds the mirror; copying into a fresh temp dir", file=sys.stderr, flush=True)
    fresh = make_managed_temp_dir("warm-idle-cpu-measure")
    try:
        yield fresh
    finally:
        shutil.rmtree(fresh, ignore_errors=True)


def _stage_wait_dir(root: Path) -> Optional[Path]:
    try:
        from coordinator_core.ops.dispatch_emit import stage_wait

        return stage_wait._wait_dir(root)
    except Exception:  # noqa: BLE001 -- a tree without the folder simply has none to copy
        return None


def dead_pid(exists: Callable[[int], bool]) -> int:
    """A pid no process on this machine holds."""
    for candidate in range(99998, 1000, -1):
        if not exists(candidate):
            return candidate
    return 0


def live_session_ids(settings_copy: Path, pid_alive: Callable[[int], bool]) -> list:
    """Ids of the copied host-session rows that name a live pid and are not ended."""
    found = []
    base = settings_copy / "host-sessions"
    if not base.is_dir():
        return found
    for row in base.glob("*/*.json"):
        try:
            data = json.loads(row.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pid = data.get("pid") if isinstance(data, dict) else None
        if isinstance(pid, int) and not data.get("ended_at") and pid_alive(pid):
            found.append(row.stem)
    return found


def _renamed(sid: str) -> str:
    return "dead" + sid[4:]


def strip_live_ids(roots: list, *, live_sids: list, pid_alive: Callable[[int], bool], dead: int) -> int:
    """Rewrite the copies so nothing in them names a live process or session; the number of files rewritten.

    A pid field naming a live pid becomes `dead`; a live session id becomes `_renamed(id)` in file text and
    in file names. Every touched file and its parent folder keep their original timestamps.
    """
    sids = [s for s in live_sids if len(s) > 4 and not s.startswith("dead")]
    sid_pattern = re.compile("|".join(re.escape(s) for s in sids)) if sids else None

    def pid_sub(match: "re.Match[str]") -> str:
        return match.group(1) + (str(dead) if pid_alive(int(match.group(2))) else match.group(2))

    changed = 0
    for root in roots:
        for dirpath, _dirs, files in os.walk(root):
            folder_stat = os.stat(dirpath)
            touched = False
            for name in files:
                path = Path(dirpath) / name
                new_name = sid_pattern.sub(lambda m: _renamed(m.group(0)), name) if sid_pattern else name
                if path.is_symlink():
                    continue
                try:
                    before = path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    before = None
                if before is not None:
                    after = _PID_FIELD.sub(pid_sub, before)
                    if sid_pattern:
                        after = sid_pattern.sub(lambda m: _renamed(m.group(0)), after)
                    if after != before:
                        st = path.stat()
                        path.write_text(after, encoding="utf-8", newline="")
                        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
                        changed += 1
                if new_name != name:
                    st = path.stat()
                    target = path.with_name(new_name)
                    path.rename(target)
                    os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))
                    touched = True
            if touched:
                os.utime(dirpath, ns=(folder_stat.st_atime_ns, folder_stat.st_mtime_ns))
    return changed


def _toml_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def write_settings_home(home: Path, repos: list, *, idle_minutes: int) -> Path:
    """The private settings home's registry: the copied repos and a long `engine.warm.idle_minutes`; no `paths.*` keys."""
    local = home / "machine-local"
    local.mkdir(parents=True, exist_ok=True)
    lines = ["schema = 1", "", "[repos]"]
    lines += [f"measure_r{i} = {_toml_str(str(repo))}" for i, repo in enumerate(repos)]
    lines += ["", "[engine.warm]", f"idle_minutes = {int(idle_minutes)}", ""]
    (local / "registry.toml").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return local


def build_fixture(
    sources: list, src_waits: dict, work: Path, real_settings_home: Optional[Path], *, idle_minutes: int,
    out: Callable[[str], None],
) -> dict:
    """Copies of each source repo's records in fresh checkouts under `work`, and a private settings home.

    `src_waits` maps a source repo to its stage-wait folder, resolved while the real settings home was
    active; each copy's own folder is resolved here, so the caller holds `private_env` open. Returns
    `{"home": Path, "repos": [Path], "copied": {...}}`. Nothing is written outside `work`.
    """
    import psutil

    home = work / "settings"
    repos: list = []
    copied: dict = {}
    for index, src in enumerate(sources):
        src = Path(src).resolve()
        dst = _repo_copy(work, index, src)
        init_checkout(dst)
        counts = {rel: _copy_tree(src / rel, dst / rel) for rel in REPO_RECORD_DIRS}
        waits_src, waits_dst = src_waits.get(src), _stage_wait_dir(dst)
        if waits_src is not None and waits_dst is not None:
            counts["stage-waits"] = _copy_tree(waits_src, waits_dst)
        copied[str(src)] = counts
        repos.append(dst)
    home.mkdir(parents=True, exist_ok=True)
    for rel in SETTINGS_RECORD_DIRS:
        source = real_settings_home / rel if real_settings_home else home / "absent"
        copied.setdefault("settings", {})[rel] = _copy_tree(source, home / rel)
    write_settings_home(home, repos, idle_minutes=idle_minutes)
    alive = psutil.pid_exists
    sids = live_session_ids(home, alive)
    roots = [home / rel for rel in SETTINGS_RECORD_DIRS] + [r / rel for r in repos for rel in REPO_RECORD_DIRS]
    waits = [w for w in (_stage_wait_dir(r) for r in repos) if w is not None]
    rewritten = strip_live_ids(
        [p for p in roots + waits if p.is_dir()], live_sids=sids, pid_alive=alive, dead=dead_pid(alive)
    )
    out(f"fixture: {len(repos)} repos, {rewritten} files stripped of live ids, copied={json.dumps(copied)}")
    return {"home": home, "repos": repos, "copied": copied}


@contextlib.contextmanager
def private_env(home: Path, work: Path, *, stub: bool) -> Iterator[Path]:
    """The environment a measured process inherits: private settings home and registry, runtime base, spawn stub.

    Yields the stub log path. `PYTHONPATH` gets a `sitecustomize` that refuses non-git spawns when `stub`.
    """
    from coordinator_core.warm import breadcrumb

    # external-constraint: the server's socket path must fit 100 bytes, and `work` sits too deep for that.
    runtime = Path(os.path.realpath(tempfile.mkdtemp(prefix="ic-", dir="/tmp" if os.name == "posix" else None)))
    stubdir = work / "stub"
    stubdir.mkdir(parents=True, exist_ok=True)
    log = work / "blocked-spawns.log"
    log.write_text("", encoding="utf-8")
    overrides = {
        "COORDINATOR_SETTINGS_HOME": str(home),
        "MACHINE_LOCAL_REGISTRY_DIR": str(home / "machine-local"),
        breadcrumb.RUNTIME_BASE_ENV: str(runtime),
        _STUB_LOG_ENV: str(log),
    }
    if stub:
        (stubdir / "sitecustomize.py").write_text(stub_source(), encoding="utf-8", newline="\n")
        existing = os.environ.get("PYTHONPATH")
        overrides["PYTHONPATH"] = str(stubdir) + (os.pathsep + existing if existing else "")
    saved = {key: os.environ.get(key) for key in overrides}
    os.environ.update(overrides)
    try:
        yield log
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(runtime, ignore_errors=True)


def blocked_spawns(log: Path) -> dict:
    try:
        names = [line for line in log.read_text(encoding="utf-8").splitlines() if line]
    except OSError:
        return {}
    counts: dict = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    return counts


class CpuLedger:
    """Cumulative CPU of the server, its descendants and the supervisor over one window.

    A descendant is keyed by (pid, create time) and keeps its last observed CPU after it exits, so a
    worker recycled mid-window still counts what it spent up to its last sample.
    """

    def __init__(self, server_pid: int, supervisor_pid: Optional[int]) -> None:
        import psutil

        self._psutil = psutil
        self.server = psutil.Process(server_pid)
        self.supervisor = psutil.Process(supervisor_pid) if supervisor_pid else None
        self._identity = {server_pid: self.server.create_time()}
        if self.supervisor is not None:
            self._identity[supervisor_pid] = self.supervisor.create_time()
        self.replaced: list = []
        self._base: dict = {}
        self._last: dict = {}
        self._role: dict = {}
        self._started = False

    @staticmethod
    def _cpu(proc: Any) -> float:
        t = proc.cpu_times()
        return t.user + t.system

    def _track(self, key: Any, role: str, cpu: float) -> None:
        if key not in self._base:
            self._base[key] = 0.0 if self._started else cpu
            self._role[key] = role
        self._last[key] = cpu

    def sample(self) -> None:
        ps = self._psutil
        for pid, created in self._identity.items():
            proc = self.server if pid == self.server.pid else self.supervisor
            try:
                if abs(proc.create_time() - created) > 1e-3:
                    self.replaced.append(pid)
                    continue
                role = "server" if proc is self.server else "supervisor"
                self._track((pid, created), role, self._cpu(proc))
                for child in proc.children(recursive=True):
                    try:
                        self._track((child.pid, child.create_time()), "workers" if role == "server" else "supervisor",
                                    self._cpu(child))
                    except ps.Error:
                        continue
            except ps.Error:
                self.replaced.append(pid)

    def start(self) -> None:
        self.sample()
        self._base = dict(self._last)
        self._started = True

    def deltas(self) -> dict:
        out = {"server": 0.0, "workers": 0.0, "supervisor": 0.0}
        for key, last in self._last.items():
            out[self._role[key]] += max(0.0, last - self._base[key])
        return out

    def cpu_now(self) -> float:
        self.sample()
        return sum(self._last.values()) - sum(self._base.values())


def _pct(cpu_secs: float, wall_secs: float) -> float:
    return round(100.0 * cpu_secs / wall_secs, 3) if wall_secs > 0 else 0.0


def measure_window(
    ledger: CpuLedger, seconds: float, sample_secs: float, clock: Callable[[], float] = time.monotonic
) -> float:
    """Sample `ledger` every `sample_secs` for `seconds`; the window's wall seconds."""
    ledger.start()
    began = clock()
    while True:
        left = seconds - (clock() - began)
        if left <= 0:
            break
        time.sleep(min(sample_secs, left))
        ledger.sample()
    ledger.sample()
    return clock() - began


def settle(ledger: CpuLedger, *, min_secs: float, max_secs: float, stable_secs: float, sample_secs: float) -> tuple:
    """Wait until the tree's CPU rate holds steady across two windows; `(seconds waited, how)`.

    `how` is `stable` or `timeout`. Discovery work (records read per tick) shows as a falling or rising
    rate, so a rate that holds for two `stable_secs` windows after `min_secs` is the settled one.
    """
    began = time.monotonic()
    ledger.sample()
    rates: list = []
    mark_t, mark_cpu = time.monotonic(), ledger.cpu_now()
    while time.monotonic() - began < max_secs:
        time.sleep(sample_secs)
        now = time.monotonic()
        if now - mark_t >= stable_secs:
            cpu = ledger.cpu_now()
            rates.append((cpu - mark_cpu) / (now - mark_t))
            mark_t, mark_cpu = now, cpu
            if now - began >= min_secs and len(rates) >= 2:
                a, b = rates[-2], rates[-1]
                if abs(a - b) <= SETTLE_REL_TOLERANCE * max(a, b, 1e-9):
                    return now - began, "stable"
    return time.monotonic() - began, "timeout"


class RealPair:
    """A private server and supervisor under a stamped copy of an engine tree."""

    def __init__(self, work: Path, home: Path, source_root: Path, repos: list, log: Path) -> None:
        self.work, self.home, self.source_root, self.repos, self.log = work, home, source_root, repos, log
        self.root = work / "engine"
        self.server_pid = 0
        self.supervisor_pid: Optional[int] = None
        self._requests_at_start = 0

    def boot(self) -> None:
        from coordinator_core.benchmarks import warm_pair_boot_process_time as boot
        from coordinator_core.warm import client, skew, supervisor
        from coordinator_core.warm.telemetry import SPAWN_EPOCH_ENV

        boot.build_engine_root(self.root, self.source_root)
        if not skew.read_engine_source_head_bytes(self.root):
            skew.replace_engine_source_head_bytes(self.root, b"sha:warm-idle-cpu-measure\n")
        self._token = skew.compute_client_token(self.root)
        if not client.spawn_detached(
            str(self.root), client.SERVER_ENTRY_SCRIPT, env_extra={SPAWN_EPOCH_ENV: repr(time.time())}
        ):
            raise RuntimeError("the private server did not spawn")
        crumb = boot._wait_for_crumb(self.root, time.monotonic() + boot.MILESTONE_TIMEOUT_SECS)
        if crumb is None:
            raise RuntimeError("the private server never named itself in the breadcrumb")
        self.server_pid, self._pipe = crumb["pid"], crumb["pipe"]
        os.environ.pop(_LISTENER_AUTOSTART_ENV, None)
        supervisor.ensure_listener(self.root)
        deadline = time.monotonic() + 60.0
        while time.monotonic() < deadline and self.supervisor_pid is None:
            record = supervisor.read_discovery(self.root)
            if record and supervisor.discovery_is_live(record) and isinstance(record.get("pid"), int):
                self.supervisor_pid = record["pid"]
            else:
                time.sleep(0.5)

    def serve(self, repo: Path) -> None:
        from coordinator_core.warm import client

        frame = (json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "ping", "params": {},
            "_engine_token": self._token, "_origin_worktree": str(repo),
        }) + "\n").encode("utf-8")
        fh = client._open_pipe(self._pipe)
        try:
            fh.write(frame)
            fh.flush()
            if not fh.readline():
                raise RuntimeError(f"empty reply serving {repo}")
        finally:
            fh.close()

    def request_count(self) -> int:
        from coordinator_core.warm import telemetry

        try:
            with open(telemetry.request_telemetry_path(self.root), "rb") as fh:
                return sum(1 for _ in fh)
        except OSError:
            return 0

    def stop(self) -> None:
        """Stop the pair. The pair processes are this process's children: a stopped one stays a zombie, which
        `pair_stop` reads as still alive, until this process reaps it, so a thread reaps them while it waits."""
        from coordinator_core.benchmarks import warm_pair_boot_process_time as boot

        finished = threading.Event()
        pids = [pid for pid in (self.server_pid, self.supervisor_pid) if pid] if hasattr(os, "WNOHANG") else []

        def reap() -> None:
            while not finished.is_set():
                for pid in pids:
                    try:
                        os.waitpid(pid, os.WNOHANG)
                    except (ChildProcessError, OSError):
                        pass
                finished.wait(0.2)

        reaper = threading.Thread(target=reap, daemon=True)
        reaper.start()
        try:
            boot.stop_engine_root(self.root)
        finally:
            finished.set()
            reaper.join(timeout=2.0)


def run_default(args: argparse.Namespace, pair_factory: Callable[..., Any], out: Callable[[str], None]) -> int:
    """Boot the pair, serve each repo, settle, measure `--seconds` of no requests, report, stop."""
    work, home, repos, log = args._work, args._home, args._repos, args._log
    pair = pair_factory(work=work, home=home, source_root=args._engine_tree, repos=repos, log=log)
    try:
        pair.boot()
        for repo in repos:
            pair.serve(repo)
        ledger = CpuLedger(pair.server_pid, pair.supervisor_pid)
        settle_secs, how = settle(
            ledger, min_secs=args.settle_min, max_secs=args.settle_max,
            stable_secs=args.settle_stable, sample_secs=args.sample_secs,
        )
        out(f"settled after {settle_secs:.0f}s ({how}); the settling time is not part of the window")
        time.sleep(args.flush_wait)
        requests_before = pair.request_count()
        wall = measure_window(ledger, args.seconds, args.sample_secs)
        time.sleep(args.flush_wait)
        requests = pair.request_count() - requests_before
        deltas = ledger.deltas()
        total = sum(deltas.values())
        report = {
            "seconds": round(wall, 1),
            "requests": requests,
            "server_pct": _pct(deltas["server"], wall),
            "workers_pct": _pct(deltas["workers"], wall),
            "supervisor_pct": _pct(deltas["supervisor"], wall),
            "total_pct": _pct(total, wall),
            "budget_pct": BUDGET_PCT,
            "settle_secs": round(settle_secs, 1),
            "settled_by": how,
            "replaced": sorted(set(ledger.replaced)),
            "blocked_spawns": blocked_spawns(log),
            "repos": len(repos),
        }
        out(json.dumps(report))
        if requests != 0 or report["replaced"]:
            return EXIT_INVALID
        return EXIT_OVER_BUDGET if report["total_pct"] >= BUDGET_PCT else EXIT_OK
    finally:
        pair.stop()


class _Audit:
    """Opens and listings the tick thread makes, attributed to the leg it is inside."""

    def __init__(self) -> None:
        self.local = threading.local()
        self.counts: dict = {}
        self.active = False

    def hook(self, event: str, args: tuple) -> None:
        if not self.active or event not in ("open", "os.listdir", "os.scandir"):
            return
        leg = getattr(self.local, "leg", None)
        if leg is None:
            return
        row = self.counts.setdefault(leg, {"opens": 0, "listings": 0})
        row["opens" if event == "open" else "listings"] += 1

    def reset(self) -> None:
        self.counts = {}


def _resolve(path: str) -> Any:
    import importlib

    if ":" in path:
        module, _, cls = path.partition(":")
        return getattr(importlib.import_module(module), cls)
    return importlib.import_module(path)


def run_legs(args: argparse.Namespace, out: Callable[[str], None]) -> int:
    """Run `_idle_tick` pass after pass over the copies; print one JSON line per leg per pass."""
    import importlib

    from coordinator_core.warm import idle, lifecycle, server

    audit = _Audit()
    sys.addaudithook(audit.hook)
    timings: dict = {}

    def wrap(owner: Any, attr: str, name: str) -> None:
        orig = getattr(owner, attr)

        def wrapper(*a: Any, **k: Any) -> Any:
            previous = getattr(audit.local, "leg", None)
            audit.local.leg = name
            began = time.thread_time()
            try:
                return orig(*a, **k)
            finally:
                timings[name] = timings.get(name, 0.0) + time.thread_time() - began
                audit.local.leg = previous

        setattr(owner, attr, wrapper)

    for name, path, attr in LEGS:
        wrap(_resolve(path), attr, name)
    push_cadence = server._push_cadence()
    wrap(push_cadence, "on_idle_tick", "push_cadence")
    lifecycle.reset_shutdown_guard_for_test()
    idle.reset_idle_clock_for_test()
    idle.should_demote = lambda **kwargs: False  # type: ignore[assignment]
    idle.demote_if_idle = lambda **kwargs: None  # type: ignore[assignment]

    class _Version:
        server_sha = "measure"

        def is_skewed(self, token: str) -> bool:
            return False

        def is_token_skewed(self, token: str) -> bool:
            return False

    ctx = server._ServerContext(
        name="measure", sid="measure", version_state=_Version(), engine_root=args._work / "engine"
    )
    for repo in args._repos:
        ctx._served_repos[Path(repo)] = None
    real_time, real_monotonic = time.time, time.monotonic
    offset = [0.0]
    time.time = lambda: real_time() + offset[0]  # type: ignore[assignment]
    time.monotonic = lambda: real_monotonic() + offset[0]  # type: ignore[assignment]
    previous: Optional[tuple] = None
    stable = 0
    index = 0
    started = real_monotonic()
    rows: list = []
    try:
        while True:
            index += 1
            offset[0] += args.tick_advance
            threads_before = set(threading.enumerate())
            timings.clear()
            audit.reset()
            audit.active = True
            proc_before, thread_before = time.process_time(), time.thread_time()
            audit.local.leg = "_tick_other"
            began_tick = time.thread_time()
            ctx._idle_tick()
            audit.local.leg = None
            tick_cpu = time.thread_time() - began_tick
            audit.active = False
            for thread in set(threading.enumerate()) - threads_before:
                thread.join(timeout=2.0)
            process_cpu = time.process_time() - proc_before
            legs_cpu = sum(timings.values())
            rows = []
            for name in [n for n, _p, _a in LEGS] + ["push_cadence"]:
                c = audit.counts.get(name, {})
                rows.append((name, timings.get(name, 0.0), c.get("opens", 0), c.get("listings", 0)))
            c = audit.counts.get("_tick_other", {})
            rows.append(("_tick_other", max(0.0, tick_cpu - legs_cpu), c.get("opens", 0), c.get("listings", 0)))
            rows.append(("_other_threads", max(0.0, process_cpu - (time.thread_time() - thread_before)), 0, 0))
            signature = tuple((n, o, li) for n, _cpu, o, li in rows if n != "_other_threads")
            stable = stable + 1 if signature == previous else 1
            previous = signature
            done = stable >= args.settle_passes or index >= args.max_passes
            if done or args.every_pass:
                for name, cpu, opens, listings in rows:
                    out(json.dumps({"pass": index, "leg": name, "cpu_ms": round(cpu * 1000.0, 3),
                                    "opens": opens, "listings": listings}))
            if done:
                break
    finally:
        time.time, time.monotonic = real_time, real_monotonic  # type: ignore[assignment]
        importlib.invalidate_caches()
    out(json.dumps({
        "summary": True, "passes": index, "settled": stable >= args.settle_passes,
        "wall_secs": round(real_monotonic() - started, 1), "repos": len(args._repos),
        "blocked_spawns": blocked_spawns(args._log),
    }))
    return EXIT_OK


def _default_sources() -> list:
    """Registered repos holding at least one record folder."""
    from coordinator_core.warm import recovery_roots

    found = []
    for root in sorted(recovery_roots.registered_roots()):
        if any((root / rel).is_dir() for rel in REPO_RECORD_DIRS) and (root / ".git").exists():
            found.append(root)
    return found


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="warm-idle-cpu-measure", description=__doc__.split("\n\n")[0])
    p.add_argument("--seconds", type=float, default=DEFAULT_SECONDS, help="window with no requests (default 600)")
    p.add_argument("--engine-root", help="measure this engine tree (a directory holding coordinator_core/)")
    p.add_argument("--legs", action="store_true", help="per-leg cpu_ms, opens and listings per pass")
    p.add_argument("--repo", action="append", default=[], help="source repo to copy (repeatable; default: registered repos)")
    p.add_argument("--work-dir", help="private work directory (default: a mirror kept in the managed temp root between runs)")
    p.add_argument("--sample-secs", type=float, default=SAMPLE_SECS)
    p.add_argument("--settle-min", type=float, default=SETTLE_MIN_SECS)
    p.add_argument("--settle-max", type=float, default=SETTLE_MAX_SECS)
    p.add_argument("--settle-stable", type=float, default=SETTLE_STABLE_SECS)
    p.add_argument("--flush-wait", type=float, default=FLUSH_WAIT_SECS, help="seconds for the request ring to flush")
    p.add_argument("--tick-advance", type=float, default=60.0, help="--legs: clock seconds added per pass")
    p.add_argument("--settle-passes", type=int, default=12, help="--legs: identical passes that count as settled")
    p.add_argument("--max-passes", type=int, default=400, help="--legs: stop after this many passes")
    p.add_argument("--every-pass", action="store_true", help="--legs: print every pass, not only the last")
    return p


def main(argv: Optional[list] = None, *, pair_factory: Optional[Callable[..., Any]] = None,
         out: Callable[[str], None] = lambda s: print(s, flush=True)) -> int:
    args = _parser().parse_args(argv)
    tree = _bootstrap(args.engine_root)
    args._engine_tree = tree
    from coordinator_core import _settings_home

    try:
        real_home: Optional[Path] = Path(_settings_home.settings_home())
    except Exception:  # noqa: BLE001 -- no real settings home: copy no session or ceremony records
        real_home = None
    sources = [Path(r).resolve() for r in args.repo] or _default_sources()
    if not sources:
        out(json.dumps({"error": "no source repo holds record folders; pass --repo"}))
        return EXIT_INVALID
    minutes = max(IDLE_MINUTES_FLOOR, int((args.settle_max + args.seconds) / 60) + 30)
    src_waits = {src: _stage_wait_dir(src) for src in sources}
    with _work_dir(args.work_dir, sources) as work:
        home = work / "settings"
        with private_env(home, work, stub=True) as log:
            fixture = build_fixture(
                sources, src_waits, work, real_home, idle_minutes=minutes,
                out=lambda s: print(s, file=sys.stderr, flush=True),
            )
            args._work, args._home, args._repos, args._log = work, home, fixture["repos"], log
            if args.legs:
                _install_spawn_stub()
                return run_legs(args, out)
            return run_default(args, pair_factory or RealPair, out)


if __name__ == "__main__":
    sys.exit(main())
