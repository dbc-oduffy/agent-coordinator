"""Native-door launcher: runs the settings-home ``hook-run`` door with stdin mode ``hook``, no shell.

argv: ``[--quiet] [--pass-2] <hook-run args...>``. ``--quiet`` drops the door's stderr; ``--pass-2``
maps its exit 2 to 0 (an advisory door never blocks). A missing or unstartable door is a loud exit 0
-- fail OPEN, never exit 2, never a deny -- with a stderr banner and, once per session per cause, a
plain ``systemMessage`` on stdout (``_hook_notice``; ``--quiet`` does not hide it). Any other exit code propagates. On POSIX without
``--pass-2`` the door replaces this process (``execve``), so a fire is one process, not two; Windows
has no exec and ``--pass-2`` needs the exit code, so both keep the child.
"""
import os
import subprocess
import sys
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _win_portability import no_console_spawn_kwargs  # noqa: E402

try:
    from _hook_notice import notify_once
except ImportError:  # trap: a mirror lacking _hook_notice must still fail open, silently

    def notify_once(cause: str, detail: str) -> None:
        """No-op stand-in when the notice module is absent."""


_FLAGS = ("--quiet", "--pass-2")


def _settings_home() -> Path:
    """The settings home. ``COORDINATOR_SETTINGS_HOME`` wins unless it is exactly the legacy
    ``<CLAUDE_HOME or ~>/.coordinator-claude-settings``; that override and the default resolve to
    ``.agent-coordinator-settings`` when it exists, else to the legacy name."""
    env = os.environ.get("COORDINATOR_SETTINGS_HOME")
    base = Path(os.environ.get("CLAUDE_HOME") or Path.home())
    legacy, new = base / ".coordinator-claude-settings", base / ".agent-coordinator-settings"
    if env and os.path.normpath(env) != os.path.normpath(str(legacy)):
        return Path(env)
    return new if new.is_dir() else legacy


def door_path() -> Path:
    """The door binary under the settings home: ``hook-run.exe`` on Windows, ``hook-run`` elsewhere."""
    return _settings_home() / "bin" / ("hook-run.exe" if os.name == "nt" else "hook-run")


def _fd(stream) -> int:
    """The stream's OS handle, passed explicitly: a CREATE_NO_WINDOW child that is handed no
    std handles gets a fresh console's, not this process's pipes."""
    try:
        return stream.fileno()
    except (AttributeError, OSError, ValueError):
        return subprocess.DEVNULL


def _fail_open_unrunnable(door: Path, exc: OSError) -> int:
    """Banner and notice for a door that exists but cannot be started; the fail-open exit code."""
    detail = "%s (%s)" % (door, exc)
    sys.stderr.write("COORDINATOR DOOR: hook-run not runnable, fails OPEN: %s\n" % detail)
    notify_once("door-not-runnable", detail)
    return 0


def main(argv: list[str]) -> int:
    """Run the door for ``argv``; returns the process exit code (see module docstring)."""
    quiet = pass_2 = False
    rest = list(argv)
    while rest and rest[0] in _FLAGS:
        flag = rest.pop(0)
        quiet = quiet or flag == "--quiet"
        pass_2 = pass_2 or flag == "--pass-2"
    door = door_path()
    if not door.is_file():
        sys.stderr.write("COORDINATOR DOOR: hook-run missing, fails OPEN: %s\n" % door)
        notify_once("door-missing", str(door))
        return 0
    env = dict(os.environ, COORDINATOR_DOOR_STDIN_MODE="hook")
    if os.name != "nt" and not pass_2:
        saved_stderr = None
        try:
            sys.stdout.flush()
            if quiet:
                saved_stderr = os.dup(2)
                devnull = os.open(os.devnull, os.O_WRONLY)
                os.dup2(devnull, 2)
            # guard-allow: POSIX-EXECVE os.name != "nt" here; execve replaces this process, so no console window exists to suppress
            os.execve(str(door), [str(door), *rest], env)
        except OSError as exc:
            if saved_stderr is not None:
                os.dup2(saved_stderr, 2)
            return _fail_open_unrunnable(door, exc)
    try:
        res = subprocess.run(
            [str(door), *rest],
            env=env,
            stdin=_fd(sys.stdin),
            stdout=_fd(sys.stdout),
            stderr=subprocess.DEVNULL if quiet else _fd(sys.stderr),
            **no_console_spawn_kwargs(),
        )
    except OSError as exc:
        return _fail_open_unrunnable(door, exc)
    return 0 if pass_2 and res.returncode == 2 else res.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
