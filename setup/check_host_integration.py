#!/usr/bin/env python3
"""Read-only check that a box registered the coordinator with Muse Code, Mistral Vibe or Agy.

Run `python setup/check_host_integration.py --host muse|mistral|agy [--home DIR]` from the package root
after `coordinator-install --host <host>`. Each check prints PRESENT or MISSING; exit 1 on any MISSING.
Checks: skills, hooks, hooks_portable (no registered hook command bakes an absolute settings home),
AGENTS.md / GEMINI.md (managed coordinator doctrine block) and status line.

--home replaces the user's home as the root of every host path and makes the host env overrides
(VIBE_HOME, XDG_CONFIG_HOME, ANTIGRAVITY_APP_DATA_DIR, COORDINATOR_SETTINGS_HOME) inert, so a scratch home is checked in isolation.
Muse 1.4.25 has no native status-line surface: its status line is PRESENT only when the installer's
`muse-coordinator.py` wrapper is on disk. Stdlib only; it never writes.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Mapping, NamedTuple

try:
    import tomllib
except ImportError:
    tomllib = None

HOSTS = ("muse", "mistral", "agy")
CORE_SKILLS = ("pickup", "sizing")
MANAGED_SUFFIX = ".coordinator-managed"
DOCTRINE_BEGIN = "<!-- BEGIN coordinator-doctrine"
DOCTRINE_END = "<!-- END coordinator-doctrine -->"
MUSE_DRAIN = "unimatrix-muse-hook-drain.py"
MUSE_EVENTS = ("SessionStart", "UserPromptSubmit")
VIBE_PLUGIN = "unimatrix-receive"
VIBE_SESSIONSTART = "unimatrix-vibe-hook-sessionstart.py"
VIBE_DRAIN = "unimatrix-vibe-hook-preagent-drain.py"
VIBE_ROWS = {"unimatrix-receive": ("pre_agent", VIBE_DRAIN),
             "unimatrix-session-start": ("session_start", VIBE_SESSIONSTART)}
VIBE_STATUS_ROW = "unimatrix-status"
MUSE_WRAPPER = "muse-coordinator.py"
AGY_SESSIONSTART = "unimatrix-agy-hook-sessionstart.py"
AGY_PRETOOL = "unimatrix-agy-hook-pretool.py"
AGY_STATUS_LAUNCH = "unimatrix-tui-status-launch.py"
AGY_STATUS_MOD = "coordinator_core.tui_status"
_SETTINGS_DIRS = r"\.(?:agent-coordinator|" + "coordinator" + "-" + "claude" + r")-settings"
_LEGACY_DIR = r"\." + "coordinator" + "-" + "claude" + r"-settings"
BAKED_SETTINGS_HOME = re.compile(
    r"""(?<![\w$%~}>!)\]])(?:[A-Za-z]:)?[\\/](?:[^\s"'$%`<>]*[\\/])?""" + _SETTINGS_DIRS + "|" + _LEGACY_DIR)


class Check(NamedTuple):
    name: str
    present: bool
    detail: str


def _settings_home(home: Path, env: Mapping[str, str] = os.environ) -> Path:
    if env.get("COORDINATOR_SETTINGS_HOME"):
        return Path(env["COORDINATOR_SETTINGS_HOME"])
    base = Path(env["CLAUDE_HOME"]) if env.get("CLAUDE_HOME") else home
    return base / ".agent-coordinator-settings"


def host_layout(host: str, home: Path, env: Mapping[str, str]) -> dict:
    """The host's own paths: profile dir, user skills dirs, user AGENTS.md, hooks files, settings home."""
    settings_home = _settings_home(home, env)
    if host == "muse":
        profile = (Path(env["XDG_CONFIG_HOME"]) if env.get("XDG_CONFIG_HOME") else home / ".config") / "muse"
        return {"profile": profile, "settings_home": settings_home,
                "skills_dirs": [home / ".agents" / "skills", profile / "skills"],
                "agents_md": profile / "AGENTS.md", "hooks_file": profile / "settings.json"}
    if host == "agy":
        gemini = home / ".gemini"
        profile = Path(env["ANTIGRAVITY_APP_DATA_DIR"]) if env.get("ANTIGRAVITY_APP_DATA_DIR") \
            else gemini / "antigravity-cli"
        config_dir = gemini / "config"
        return {"profile": profile, "settings_home": settings_home,
                "skills_dirs": [config_dir / "plugins" / "coordinator" / "skills",
                                settings_home / "unimatrix" / "agy-plugin" / "skills",
                                home / ".agents" / "skills"],
                "agents_md": gemini / "GEMINI.md",
                "hooks_file": config_dir / "hooks.json",
                "settings_file": profile / "settings.json"}
    profile = Path(env["VIBE_HOME"]) if env.get("VIBE_HOME") else home / ".vibe"
    return {"profile": profile, "settings_home": settings_home,
            "skills_dirs": [profile / "skills", home / ".agents" / "skills"],
            "agents_md": profile / "AGENTS.md",
            "hooks_file": profile / "plugins" / VIBE_PLUGIN / "ai.mistral.vibe" / "hooks.toml",
            "config_file": profile / "config.toml"}


def _norm(command: str) -> str:
    return command.replace("\\", "/").casefold()


def _references(command: object, script: str) -> bool:
    return isinstance(command, str) and script.casefold() in _norm(command)


def check_skills(layout: dict) -> Check:
    best, best_dir = None, None
    for directory in layout["skills_dirs"]:
        found = [name for name in CORE_SKILLS if (directory / name / "SKILL.md").is_file()]
        if best is None or len(found) > len(best):
            best, best_dir = found, directory
    missing = [name for name in CORE_SKILLS if name not in best]
    managed = sum(1 for _ in best_dir.glob("*" + MANAGED_SUFFIX)) if best_dir.is_dir() else 0
    if missing:
        searched = ", ".join(str(d) for d in layout["skills_dirs"])
        return Check("skills", False, f"no SKILL.md for {', '.join(missing)} under {searched}")
    return Check("skills", True, f"{', '.join(CORE_SKILLS)} in {best_dir} ({managed} managed entries)")


def _muse_hook_rows(layout: dict) -> tuple[set, str]:
    path = layout["hooks_file"]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        return set(), f"{path} absent"
    except ValueError as error:
        return set(), f"{path} unreadable: {error}"
    hooks = data.get("hooks") if isinstance(data, dict) else None
    registered = set()
    for event in MUSE_EVENTS:
        groups = hooks.get(event) if isinstance(hooks, dict) else None
        for group in groups if isinstance(groups, list) else ():
            for handler in (group.get("hooks") if isinstance(group, dict) else None) or ():
                if isinstance(handler, dict) and _references(handler.get("command"), MUSE_DRAIN):
                    registered.add(event)
    return registered, str(path)


def _vibe_rows(layout: dict) -> tuple[dict, str]:
    """name -> (type, command) for each [[hooks]] row of the receive plugin, else of config.toml."""
    if tomllib is None:
        return {}, "Python 3.11+ is required to read Vibe TOML"
    for key in ("hooks_file", "config_file"):
        path = layout[key]
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        except tomllib.TOMLDecodeError as error:
            return {}, f"{path} unreadable: {error}"
        rows = {row.get("name"): (row.get("type"), row.get("command"))
                for row in data.get("hooks") or [] if isinstance(row, dict)}
        if any(_references(command, VIBE_SESSIONSTART) or _references(command, VIBE_DRAIN)
               for _, command in rows.values()):
            return rows, str(path)
    return {}, f"no unimatrix hook rows in {layout['hooks_file']} or {layout['config_file']}"


def _agy_hook_events(layout: dict) -> tuple[set, str]:
    path = layout["hooks_file"]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        return set(), f"{path} absent"
    except ValueError as error:
        return set(), f"{path} unreadable: {error}"
    if not isinstance(data, dict):
        return set(), f"{path} is not a JSON object"
    found = set()
    for spec in data.values():
        if not isinstance(spec, dict) or spec.get("enabled") is False:
            continue
        for handler in spec.get("SessionStart") or ():
            if isinstance(handler, dict) and _references(handler.get("command"), AGY_SESSIONSTART):
                found.add("SessionStart")
        for handler in spec.get("PreInvocation") or ():
            if isinstance(handler, dict) and _references(handler.get("command"), AGY_PRETOOL):
                found.add("PreInvocation")
        for group in spec.get("PreToolUse") or ():
            for handler in (group.get("hooks") if isinstance(group, dict) else None) or ():
                if isinstance(handler, dict) and _references(handler.get("command"), AGY_PRETOOL):
                    found.add("PreToolUse")
    return found, str(path)


def check_hooks(host: str, layout: dict) -> Check:
    if host == "muse":
        registered, where = _muse_hook_rows(layout)
        missing = [event for event in MUSE_EVENTS if event not in registered]
        if missing:
            return Check("hooks", False, f"{where}: no {MUSE_DRAIN} handler for {', '.join(missing)}")
        return Check("hooks", True, f"{MUSE_DRAIN} on {', '.join(MUSE_EVENTS)} in {where}")
    if host == "agy":
        required = ("SessionStart", "PreToolUse", "PreInvocation")
        registered, where = _agy_hook_events(layout)
        missing = [event for event in required if event not in registered]
        if missing:
            return Check("hooks", False, f"{where}: missing agy unimatrix handler for {', '.join(missing)}")
        return Check("hooks", True, f"agy unimatrix handlers on {', '.join(required)} in {where}")
    rows, where = _vibe_rows(layout)
    missing = [name for name, (kind, script) in VIBE_ROWS.items()
               if name not in rows or rows[name][0] != kind or not _references(rows[name][1], script)]
    if missing:
        return Check("hooks", False, f"{where}: missing or wrong hook row {', '.join(missing)}")
    return Check("hooks", True, f"{', '.join(VIBE_ROWS)} in {where}")


def _registered_commands(host: str, layout: dict) -> list:
    """Every command string of the host's registered unimatrix hook handlers."""
    commands: list = []
    if host == "muse":
        try:
            data = json.loads(layout["hooks_file"].read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return commands
        hooks = data.get("hooks") if isinstance(data, dict) else None
        for groups in hooks.values() if isinstance(hooks, dict) else ():
            for group in groups if isinstance(groups, list) else ():
                for handler in (group.get("hooks") if isinstance(group, dict) else None) or ():
                    if isinstance(handler, dict) and _references(handler.get("command"), MUSE_DRAIN):
                        commands.append(handler["command"])
    elif host == "agy":
        try:
            data = json.loads(layout["hooks_file"].read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return commands
        for spec in data.values() if isinstance(data, dict) else ():
            if not isinstance(spec, dict) or spec.get("enabled") is False:
                continue
            for handlers in spec.values():
                for item in handlers if isinstance(handlers, list) else ():
                    nested = item.get("hooks") if isinstance(item, dict) else None
                    for handler in nested if isinstance(nested, list) else [item]:
                        if isinstance(handler, dict) and any(
                                _references(handler.get("command"), s) for s in (AGY_SESSIONSTART, AGY_PRETOOL)):
                            commands.append(handler["command"])
    else:
        rows, _ = _vibe_rows(layout)
        commands = [command for _, command in rows.values()
                    if _references(command, VIBE_SESSIONSTART) or _references(command, VIBE_DRAIN)]
    return commands


def check_hooks_portable(host: str, layout: dict) -> Check:
    """PRESENT when the host has registered handlers and none bakes an absolute settings home."""
    commands = _registered_commands(host, layout)
    if not commands:
        return Check("hooks_portable", False, f"no registered unimatrix hook command in {layout['hooks_file']}")
    baked = [command for command in commands if BAKED_SETTINGS_HOME.search(command)]
    if baked:
        return Check("hooks_portable", False,
                     f"{len(baked)} of {len(commands)} hook commands bake an absolute settings home "
                     f"(resolve COORDINATOR_SETTINGS_HOME at run time): {baked[0]}")
    return Check("hooks_portable", True, f"{len(commands)} hook commands resolve the settings home at run time")


def check_agents_md(layout: dict) -> Check:
    path = layout["agents_md"]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return Check("agents_md", False, f"{path} absent")
    begin = text.find(DOCTRINE_BEGIN)
    if begin < 0 or text.find(DOCTRINE_END, begin) < 0:
        return Check("agents_md", False, f"{path} has no managed coordinator-doctrine block")
    return Check("agents_md", True, f"managed coordinator-doctrine block in {path}")


def _matches_agy_status_command(command: object) -> bool:
    if not isinstance(command, str) or any(char in command for char in ("\0", "\r", "\n", "$(", "`")):
        return False
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    if re.search(r"[A-Za-z]:\\|\\\\", command):
        lexer.escape = ""
    try:
        argv = list(lexer)
    except ValueError:
        return False
    if not argv or not all(argv) or argv[-1] != "agy":
        return False

    executable = argv[0].replace("\\", "/").rsplit("/", 1)[-1]
    if len(argv) == 2:
        return executable == "statusline" or executable.casefold() == "statusline.exe"
    if len(argv) != 4 or not re.fullmatch(r"python(?:\d+(?:\.\d+)?)?(?:\.exe)?", executable, re.IGNORECASE):
        return False
    if argv[1] == "-m":
        return argv[2] == AGY_STATUS_MOD
    launcher = argv[1].replace("\\", "/").rsplit("/", 1)[-1]
    return launcher == AGY_STATUS_LAUNCH and bool(argv[2].strip(lexer.punctuation_chars))


def check_status_line(host: str, layout: dict) -> Check:
    if host == "muse":
        for directory in (layout["settings_home"] / "unimatrix", layout["settings_home"] / "bin"):
            if (directory / MUSE_WRAPPER).is_file():
                return Check("status_line", True, f"installer wrapper {directory / MUSE_WRAPPER}")
        return Check("status_line", False,
                     f"{MUSE_WRAPPER} wrapper not installed under {layout['settings_home']}; "
                     "Muse 1.4.25 has no native status-line surface (recorded gap)")
    if host == "agy":
        path = layout["settings_file"]
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except OSError:
            return Check("status_line", False, f"{path} absent")
        except ValueError as error:
            return Check("status_line", False, f"{path} unreadable: {error}")
        sl = data.get("statusLine") if isinstance(data, dict) else None
        if (
            isinstance(sl, dict)
            and sl.get("enabled") is not False
            and sl.get("type", "") in ("", "command")
            and _matches_agy_status_command(sl.get("command"))
        ):
            return Check("status_line", True, f"statusLine command in {path}")
        return Check("status_line", False, f"{path}: no coordinator statusLine command")
    rows, where = _vibe_rows(layout)
    row = rows.get(VIBE_STATUS_ROW)
    if row and row[0] == "pre_agent" and _references(row[1], VIBE_SESSIONSTART) and "--status" in row[1]:
        return Check("status_line", True, f"{VIBE_STATUS_ROW} pre_agent row in {where}")
    return Check("status_line", False, f"{where}: no {VIBE_STATUS_ROW} pre_agent row running {VIBE_SESSIONSTART} --status")


def run_checks(host: str, home: Path, env: Mapping[str, str]) -> list[Check]:
    """Every check for `host` under `home`; reads only."""
    layout = host_layout(host, home, env)
    return [check_skills(layout), check_hooks(host, layout), check_hooks_portable(host, layout),
            check_agents_md(layout),
            check_status_line(host, layout)]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", required=True, choices=HOSTS)
    parser.add_argument("--home", type=Path, default=None,
                        help="root of every host path (default: the user's home; host env overrides apply only then)")
    args = parser.parse_args(argv)
    home = args.home if args.home is not None else Path.home()
    env = os.environ if args.home is None else {}
    checks = run_checks(args.host, home, env)
    for check in checks:
        print(f"{'PRESENT' if check.present else 'MISSING'} {args.host} {check.name}: {check.detail}")
    return 0 if all(check.present for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
