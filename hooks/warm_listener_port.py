"""coordinator.hooks.warm_listener_port -- read the warm listener's published loopback port.

Stdlib only. Returns the port from the engine's published discovery record (`warm-http.json`),
or a typed `PortAbsent` naming why there is none and where it looked. Never a port literal, never
a raise: a caller (the hooks renderer) treats absence as "stay on the command seam".
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union

RECORD_FILENAME = "warm-http.json"
RUNTIME_BASE_ENV = "COORDINATOR_WARM_RUNTIME_BASE"
RUNTIME_BASE_KEY_FILE = ".coordinator-warm-runtime-base"
ENGINE_ROOT_KEY = "engine_root"

REASON_NO_ENGINE_ROOT = "no_engine_root"
REASON_NO_SETTINGS_HOME = "no_settings_home"
REASON_RECORD_ABSENT = "record_absent"
REASON_RECORD_UNREADABLE = "record_unreadable"
REASON_RECORD_MALFORMED = "record_malformed"
REASON_PUBLISHER_GONE = "publisher_pid_gone"


@dataclass(frozen=True)
class PortAbsent:
    """No usable published port. `reason` is one of the REASON_* constants; `location` names the
    record path (or the missing key) that was consulted."""

    reason: str
    location: str


def _settings_home() -> Path:
    explicit = os.environ.get("COORDINATOR_SETTINGS_HOME", "").strip()
    if explicit:
        return Path(explicit)
    base = os.environ.get("CLAUDE_HOME", "").strip() or str(Path.home())
    return Path(base) / ".agent-coordinator-settings"


def _runtime_base() -> Path:
    override = os.environ.get(RUNTIME_BASE_ENV, "").strip()
    if override:
        return Path(override)
    try:
        text = (_settings_home() / "machine-local" / RUNTIME_BASE_KEY_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    if text and Path(text).is_absolute():
        return Path(text)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local)
    return Path.home() / ".cache"


def record_path(engine_root: Union[str, os.PathLike]) -> Path:
    """The published record's path for `engine_root` (keyed by a hash of the resolved root)."""
    key = hashlib.sha1(str(Path(engine_root).resolve()).encode("utf-8")).hexdigest()[:16]
    return _runtime_base() / "coordinator" / "warm" / key / RECORD_FILENAME


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def read_published_port(
    engine_root: Optional[Union[str, os.PathLike]] = None,
) -> Union[int, PortAbsent]:
    """The warm listener's published port, or a `PortAbsent` (never raises).

    `engine_root` is the stamped engine build the listener runs from; None is a typed refusal
    naming the `engine_root` key. A record whose publisher pid is gone is stale, not a port.
    """
    if engine_root is None:
        return PortAbsent(REASON_NO_ENGINE_ROOT, ENGINE_ROOT_KEY)
    try:
        path = record_path(engine_root)
    except (OSError, ValueError, RuntimeError) as exc:
        return PortAbsent(REASON_NO_SETTINGS_HOME, "{0}: {1}".format(ENGINE_ROOT_KEY, exc))
    location = str(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return PortAbsent(REASON_RECORD_ABSENT, location)
    except OSError:
        return PortAbsent(REASON_RECORD_UNREADABLE, location)
    try:
        record = json.loads(text)
    except ValueError:
        return PortAbsent(REASON_RECORD_MALFORMED, location)
    if not isinstance(record, dict):
        return PortAbsent(REASON_RECORD_MALFORMED, location)
    port = record.get("port")
    pid = record.get("pid")
    if (
        isinstance(port, bool)
        or not isinstance(port, int)
        or not 0 < port < 65536
        or isinstance(pid, bool)
        or not isinstance(pid, int)
    ):
        return PortAbsent(REASON_RECORD_MALFORMED, location)
    if not _pid_alive(pid):
        return PortAbsent(REASON_PUBLISHER_GONE, location)
    return port
