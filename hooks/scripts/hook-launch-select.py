"""SessionStart: keep hooks.json on direct ``hook-run`` launches only while the installed engine supports them.

An installed plugin's hooks.json is swapped for hooks.python.json (and back) in place. A file git
tracks is never rewritten unless ``--apply`` is passed; the user is told what is not running instead.
Checks that are not running in this session are also told to the model: a headless run shows no
``systemMessage``.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import _hook_notice  # noqa: E402
from _win_portability import no_console_spawn_kwargs  # noqa: E402

HOOKS_DIR = _SCRIPTS_DIR.parent
HOOKS_JSON = HOOKS_DIR / "hooks.json"
FALLBACK = HOOKS_DIR / "hooks.python.json"
SAVED_DIRECT = HOOKS_DIR / "hooks.direct.json"

_DISPATCH_OP = "hooks.dispatch_event"
_FILTER_LABEL = "the --when-applies filtered checks"
_PROBE_LEG = "coordinator-capability-probe"
_MARKER = "when-applies-supported"
_TIMEOUT_S = 3  # invariant: two probes and one git call stay under the leg's 10 s
# external-constraint: an exec-form hook row cannot start a .cmd, so only the .exe counts on Windows.
_DOOR = "hook-run.exe" if os.name == "nt" else "hook-run"
_CACHE_NAME = "hook-launch-select.json"


def direct_ops(doc: dict) -> tuple[bool, list[str]]:
    """Whether ``doc`` registers ``hook-run`` directly, and the ``hooks.<op>`` names it registers."""
    direct, ops = False, set()
    for groups in doc.get("hooks", {}).values():
        for group in groups:
            for hook in group.get("hooks", []):
                if Path(hook.get("command", "")).stem != "hook-run":
                    continue
                direct = True
                ops.update(a for a in hook.get("args", []) if a.startswith("hooks."))
    return direct, sorted(ops)


def _run(argv: list[str], stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run(argv, input=stdin, capture_output=True, text=True, errors="replace",
                          timeout=_TIMEOUT_S, **no_console_spawn_kwargs())


def probe_door(door: str, ops: list[str]) -> list[str] | None:
    """What ``door`` cannot run: missing op names and the filter label. ``None``: could not tell."""
    try:
        listed = _run([door, "--check-all"], "".join(op + "\n" for op in ops))
    except OSError:
        return [*ops, _FILTER_LABEL]
    missing = [ln for ln in listed.stdout.splitlines() if ln in ops] if listed.returncode == 2 else []
    filtered = _run([door, "--when-applies=" + _PROBE_LEG, "--",
                     sys.executable, "-c", "print(%r)" % _MARKER], "{}")
    if filtered.returncode != 0 or _MARKER not in filtered.stdout:
        if listed.returncode not in (0, 2):
            return [*ops, _FILTER_LABEL]
        missing.append(_FILTER_LABEL)
    if not missing and listed.returncode != 0:
        return None
    return missing


def _engine_sha() -> str:
    try:
        from _engine_floor import _read_head_sha
        from _engine_root import resolve_agent_klabauter_root

        with contextlib.redirect_stderr(io.StringIO()):
            root = resolve_agent_klabauter_root()
        return _read_head_sha(Path(root)) if root else ""
    except Exception:  # an unreadable engine sha leaves the door's size and mtime as the key
        return ""


def _missing_cached(door: str, ops: list[str]) -> list[str] | None:
    stat = os.stat(door)
    key = "%s:%d:%d:%s:%s" % (door, stat.st_size, stat.st_mtime_ns, _engine_sha(), ",".join(ops))
    cache = _hook_notice.settings_home() / _CACHE_NAME
    try:
        held = json.loads(cache.read_text(encoding="utf-8"))
        if held["key"] == key and held["missing"] == []:
            return []
    except (OSError, ValueError, KeyError, TypeError):
        pass
    missing = probe_door(door, ops)
    if missing == []:  # a refused spawn can pass; a kept failure would outlive it
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write(cache, json.dumps({"key": key, "missing": missing}).encode("utf-8"))
        except OSError:
            pass
    return missing


def _atomic_write(target: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if target.exists():
            shutil.copymode(target, tmp)
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _is_tracked_checkout() -> bool:
    """Whether git tracks hooks.json; an unanswerable git counts as tracked."""
    if not any((p / ".git").exists() for p in (HOOKS_DIR, *HOOKS_DIR.parents)):
        return False
    try:
        # trap: an ancestor repo (a versioned ~/.claude) may hold an installed plugin untracked.
        done = _run(["git", "-C", str(HOOKS_DIR), "ls-files", "--error-unmatch", HOOKS_JSON.name], "")
    except (OSError, subprocess.SubprocessError):
        return True
    return done.returncode != 1


def _door_off_path() -> str:
    """Why a bare ``hook-run`` cannot start here, and the remedy.

    trap: a door found only under the settings home is not a working one; the rows name it bare."""
    door = _hook_notice.settings_home() / "bin" / _DOOR
    if door.is_file() and not os.access(door, os.X_OK):
        return "%s is not executable. Run /coordinator:setup to restore it." % door
    if door.is_file():
        return ("hook-run is installed at %s, but that folder is not on this session's PATH. Add it to "
                "PATH where the session is started, then start again." % door)
    return "hook-run is not installed at %s. Run /coordinator:setup to restore it." % door


def _model_note(missing: list[str], why: str) -> str:
    """What the model reads while checks are not running."""
    if _DISPATCH_OP not in missing:
        return ("WARNING: these coordinator checks are NOT running in this session: %s. %s Tell the user."
                % (", ".join(missing), why))
    return ("WARNING: the coordinator's tool checks are NOT running in this session, the guards on shell "
            "commands, file edits, agents and deletes included. %s Nothing will stop a forbidden or "
            "destructive command. Tell the user this first. Until it is repaired, do not delete, overwrite, "
            "push or start agents unless the user confirms that step knowing the checks are off." % why)


def select(apply: bool = False) -> tuple[str, str]:
    """Bring hooks.json in line with the engine; returns the texts for the user and the model."""
    current, fallback = HOOKS_JSON.read_bytes(), FALLBACK.read_bytes()
    swapped = SAVED_DIRECT.is_file() and not direct_ops(json.loads(current.decode("utf-8")))[0]
    direct_bytes = SAVED_DIRECT.read_bytes() if swapped else current
    direct, ops = direct_ops(json.loads(direct_bytes.decode("utf-8")))
    if not direct:
        return "", ""
    door = shutil.which(_DOOR)
    if door is None:
        missing, why = [*ops, _FILTER_LABEL], _door_off_path()
    else:
        try:
            missing = _missing_cached(door, ops)
        except subprocess.TimeoutExpired:
            if os.environ.get("COORDINATOR_PYTHON_HOOKS") == "1":
                return "", ""
            # a busy box can cause this, so nothing is swapped for it
            why = "%s did not answer within %d s." % (door, _TIMEOUT_S)
            return ("Coordinator checks may not be running in this session. %s If this message returns in a "
                    "new session, run /coordinator:setup." % why), _model_note([_DISPATCH_OP], why)
        why = "%s cannot start." % door if missing == [*ops, _FILTER_LABEL] else (
            "The installed engine cannot run: %s." % ", ".join(missing or []))
    # trap: the session may have loaded another copy of the plugin than the one beside this script, so
    # only the fallback's own SessionStart flag proves that the Python hooks are running.
    on_python = os.environ.get("COORDINATOR_PYTHON_HOOKS") == "1"
    if swapped and missing and current != fallback:
        with contextlib.suppress(OSError):  # our own copy, from an older version of the fallback
            _atomic_write(HOOKS_JSON, fallback)
    if missing is None or (on_python if missing else not swapped):
        return "", ""

    command = 'python3 "%s" --apply' % Path(__file__).resolve()
    may_write = apply or not _is_tracked_checkout()
    if missing:
        off = "Coordinator checks are not running in this session. %s" % why
        note = _model_note(missing, why)
        if swapped:
            return ("%s The Python fallback is in place at %s, but this session did not load it. Run "
                    "/reload-plugins; if this message returns, only the remedy above helps."
                    % (off, HOOKS_JSON)), note
        if not may_write:
            return "%s To apply the Python fallback, run: %s then /reload-plugins." % (off, command), note
        try:
            _atomic_write(SAVED_DIRECT, current)
            _atomic_write(HOOKS_JSON, fallback)
        except OSError as exc:  # a read-only plugin folder must not swallow the warning
            if apply:
                raise
            return "%s The Python fallback could not be applied: %s." % (off, exc), note
        return "%s Switched to the Python hooks; run /reload-plugins." % off, note
    if may_write:
        _atomic_write(HOOKS_JSON, direct_bytes)
        SAVED_DIRECT.unlink()
        return ("Coordinator hooks: the engine supports direct launches again; restored them. "
                "Run /reload-plugins.", "")
    return ("Coordinator hooks: the engine supports direct launches again. To restore them, "
            "run: %s then /reload-plugins." % command, "")


def main(argv: list[str] | None = None) -> int:
    apply = "--apply" in (sys.argv[1:] if argv is None else argv)
    try:
        message, note = select(apply)
    except Exception as exc:  # any error leaves hooks.json alone
        sys.stderr.write("hook-launch-select: %s: %s -- hooks.json left as is\n" % (type(exc).__name__, exc))
        return 1 if apply else 0
    if message:
        out: dict = {"systemMessage": message}
        if note:
            out["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": note}
        print(message if apply else json.dumps(out))
    elif apply:
        print("Nothing to change: hooks.json fits the hook-run this shell finds. A session that still warns "
              "was started with another PATH.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
