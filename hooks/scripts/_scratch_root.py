"""Resolve the throwaway-scratch directory for a writer: `paths.scratch_root` when it names an existing directory, else `<repo>/scratch`.

Only throwaway, TEMP-class output belongs here; anything read back stays in the repo.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import sys
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _win_portability import no_console_spawn_kwargs  # noqa: E402

SCRATCH_ROOT_KEY = "paths.scratch_root"
OWNER_MARK = ".owner.json"
_CREATE_ATTEMPTS = 3  # the owner sweep may rmdir the empty tool dir between mkdir steps

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_ERROR_ACCESS_DENIED = 5
_ERROR_INVALID_PARAMETER = 87

_KERNEL: ModuleType | None = None


def _settings_home() -> Path:
    env = os.environ.get("COORDINATOR_SETTINGS_HOME")
    if env:
        return Path(env)
    return Path(os.environ.get("CLAUDE_HOME") or Path.home()) / ".agent-coordinator-settings"


def _kernel() -> ModuleType:
    """The machine-local kernel, loaded once from the settings-home install, else this plugin's template copy.

    Trap: never spawn the machine-local CLI here; each spawn costs a process per scratch write.
    """
    global _KERNEL
    if _KERNEL is not None:
        return _KERNEL
    candidates = (
        _settings_home() / "bin" / "_machine_local.py",
        Path(__file__).resolve().parents[2] / "templates" / "bin" / "_machine_local.py",
    )
    for impl in candidates:
        if not impl.is_file():
            continue
        spec = importlib.util.spec_from_file_location("_machine_local_kernel_scratch_root", impl)
        if spec is None or spec.loader is None:
            continue
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _KERNEL = mod
        return mod
    raise RuntimeError("machine-local kernel not found")


def registry_value(key: str) -> str | None:
    """A machine-local registry value; None when unset, blank or unreadable."""
    try:
        kernel = _kernel()
        layers = kernel._build_resolution_layers(kernel._registry_dir())
        rc, value = kernel.resolve_one(key, layers)
        return (value or "").strip() or None if rc == kernel.EXIT_OK else None
    except (Exception, SystemExit):
        return None


def box_folders_line() -> str:
    """The session-start line naming this box's scratch, build and kept roots, newline-terminated.

    Each is the configured value or `not set`; the tools root appears only when set. Nothing is checked on disk, created or defaulted.
    """
    scratch, build, kept = (
        registry_value(key) or "not set" for key in (SCRATCH_ROOT_KEY, "paths.build_root", "paths.durable_root")
    )
    tools = registry_value("paths.tools_root")
    tools_part = f"; tools {tools}" if tools else ""
    return f"Folders: scratch {scratch} and any repo's scratch/ (can vanish at any moment: keep no needed file there); build {build}; kept {kept}{tools_part}\n"


def _root_from_registry() -> Path | None:
    """The configured scratch root when set and an existing directory; None on any miss or read error."""
    value = registry_value(SCRATCH_ROOT_KEY)
    try:
        root = Path(value).expanduser() if value else None
        return root if root and root.is_dir() else None
    except (OSError, RuntimeError, ValueError):
        return None


def _probe_windows(pid: int) -> tuple[bool | None, int | None]:
    """(exists, creation FILETIME) for a pid via OpenProcess; (None, None) when it cannot be established."""
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        err = ctypes.get_last_error()
        if err == _ERROR_INVALID_PARAMETER:
            return False, None
        if err == _ERROR_ACCESS_DENIED:
            return True, None
        return None, None
    try:
        code = wintypes.DWORD()
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None, None
        if code.value != _STILL_ACTIVE:
            return False, None
        created, ignored1, ignored2, ignored3 = (wintypes.FILETIME() for _ in range(4))
        if not k32.GetProcessTimes(
            handle, ctypes.byref(created), ctypes.byref(ignored1), ctypes.byref(ignored2), ctypes.byref(ignored3)
        ):
            return True, None
        return True, (created.dwHighDateTime << 32) | created.dwLowDateTime
    finally:
        k32.CloseHandle(handle)


def _posix_start(pid: int) -> int | str | None:
    """The process creation stamp: /proc starttime ticks on Linux, `ps lstart` elsewhere; None when unreadable."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return int(stat.rsplit(")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        pass
    try:
        import subprocess

        out = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart="],
            capture_output=True,
            text=True,
            timeout=5,
            **no_console_spawn_kwargs(),
        )
        return out.stdout.strip() or None
    except Exception:
        return None


def _probe_posix(pid: int) -> tuple[bool | None, int | str | None]:
    """(exists, creation stamp) for a pid via os.kill(pid, 0)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False, None
    except PermissionError:
        return True, _posix_start(pid)
    except OSError:
        return None, None
    return True, _posix_start(pid)


def _probe(pid: int) -> tuple[bool | None, int | str | None]:
    """Cross-OS liveness probe. Trap: never route Windows through os.kill, which terminates the target there."""
    if os.name == "nt":
        return _probe_windows(pid)
    return _probe_posix(pid)


def read_owner(path: Path) -> dict | None:
    """The owner mark of a scratch leaf (or of the mark file itself); None when absent or unreadable."""
    path = Path(path)
    mark = path if path.name == OWNER_MARK else path / OWNER_MARK
    try:
        data = json.loads(mark.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def owner_alive(mark: dict | None) -> bool | None:
    """May this dir still be in use? True: owner live. False: owner dead on this host, safe to delete.

    None: cannot establish (no/garbled mark, other host, unreadable creation time); callers treat None as alive.
    A live pid whose creation time differs from `proc_start` is a recycled pid, so the owner is dead.
    """
    if not isinstance(mark, dict):
        return None
    pid = mark.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    if mark.get("host") != socket.gethostname():
        return None
    exists, start = _probe(pid)
    if exists is not True:
        return exists
    recorded = mark.get("proc_start")
    if recorded is None:
        return True
    if start is None:
        return None
    return start == recorded


def _write_owner_mark(leaf: Path, tool: str, run_id: str, owner_pid: int) -> None:
    mark = leaf / OWNER_MARK
    if mark.exists() and owner_alive(read_owner(leaf)) is not False:
        return
    payload = {
        "pid": owner_pid,
        "proc_start": _probe(owner_pid)[1],
        "host": socket.gethostname(),
        "session_id": os.environ.get("CLAUDE_SESSION_ID") or None,
        "tool": tool,
        "run_id": run_id,
        "created": datetime.now(timezone.utc).isoformat(),
    }
    tmp = leaf / f"{OWNER_MARK}.{os.getpid()}.tmp"
    try:
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, mark)
    finally:
        tmp.unlink(missing_ok=True)


def scratch_dir(repo: Path, tool: str, run_id: str, owner_pid: int | None = None) -> Path:
    """Create and return the scratch leaf for one run, owner-marked.

    `<paths.scratch_root>/<repo dir name>/<tool>/<run_id>` when the key names an existing
    directory, else `<repo>/scratch/<tool>/<run_id>`. The root itself is never created.
    The leaf holds `.owner.json` (pid, proc_start, host, session_id, tool, run_id, created), written
    once while its owner lives: a second caller reusing the run_id never rewrites a live or unknowable owner,
    but takes over a provably dead one so the sweep never deletes a leaf a new run is using. `owner_pid` defaults to this
    process; a multi-process run passes its long-lived driver pid.
    """
    for part in (tool, run_id):
        if not part or part.startswith(".") or "/" in part or "\\" in part:
            raise ValueError(f"scratch path segment must be a plain name: {part!r}")
    repo = Path(repo)
    root = _root_from_registry()
    base = root / repo.resolve().name if root is not None else repo / "scratch"
    leaf = base / tool / run_id
    for attempt in range(_CREATE_ATTEMPTS):
        try:
            leaf.mkdir(parents=True, exist_ok=True)
            _write_owner_mark(leaf, tool, run_id, os.getpid() if owner_pid is None else owner_pid)
            return leaf
        except FileNotFoundError:
            if attempt == _CREATE_ATTEMPTS - 1:
                raise
    raise AssertionError("unreachable")


@contextmanager
def scratch_run(repo: Path, tool: str, run_id: str, owner_pid: int | None = None) -> Generator[Path]:
    """`scratch_dir` whose leaf the maker deletes on exit, success or exception. Links are never followed."""
    leaf = scratch_dir(repo, tool, run_id, owner_pid)
    try:
        yield leaf
    finally:
        if leaf.is_symlink():
            leaf.unlink(missing_ok=True)
        else:
            shutil.rmtree(leaf, ignore_errors=True)
