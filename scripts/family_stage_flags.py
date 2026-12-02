"""Prints the lean launch flags a non-Claude family stage passes its vendor CLI, one argument per line.

Starting context is trimmed per source (skills text, apps, plugins, MCP servers, subagents, memory,
web tools) only through a control the installed CLI documents; a family with no control prints
nothing. project-rag is always kept. Sandbox, approval and hook flags are never printed. Stdlib only.

    family_stage_flags.py --family {codex,grok,agy,mistral,muse} --stage <stage> [--keep <name>]...

--keep names: an MCP server, or one of skills, plugins, apps, web, subagents, memory.
Exit 2: unknown family or stage, or a flag the installed CLI's --help lacks (the flag is named).
Output uses LF on every OS.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FAMILIES = ("codex", "grok", "agy", "mistral", "muse")
SCHEMA = Path(__file__).resolve().parent.parent / "schemas" / "family-stage-result.schema.json"
RESERVED_KEEP = frozenset({"skills", "plugins", "apps", "web", "subagents", "memory"})
ALWAYS_KEPT = "project-rag"
WEB_STAGES = frozenset({"scout", "research"})
HELP_ARGV = {
    "codex": ["codex", "exec", "--help"],
    "grok": ["grok", "--help"],
    "agy": ["agy", "--help"],
    "mistral": ["vibe", "--help"],
    "muse": ["muse", "exec", "--help"],
}


class FlagError(Exception):
    """A flag the script would print is absent from the installed CLI, or a precondition failed."""


def stages() -> tuple[str, ...]:
    """The stage enum of family-stage-result.schema.json."""
    try:
        enum = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]["stage"]["enum"]
    except (OSError, ValueError, KeyError) as exc:
        raise FlagError(f"cannot read the stage enum from {SCHEMA}: {exc}") from exc
    return tuple(enum)


def run_cli(argv: list[str]) -> str | None:
    """Stdout of argv, or None when the executable is not installed. Tests replace this."""
    exe = shutil.which(argv[0])
    if exe is None:
        return None
    try:
        done = subprocess.run(
            [exe, *argv[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return done.stdout or done.stderr


def codex_home() -> Path:
    """CODEX_HOME when set, else ~/.codex."""
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def _user_level_guard_hook() -> bool:
    try:
        hooks = json.loads((codex_home() / "hooks.json").read_text(encoding="utf-8")).get("hooks", {})
    except (OSError, ValueError, AttributeError):
        return False
    return bool(hooks.get("PreToolUse"))


def _codex_features() -> set[str] | None:
    text = run_cli(["codex", "features", "list"])
    if text is None:
        return None
    return {line.split()[0] for line in text.splitlines() if line.strip()}


def _codex_servers() -> list[str]:
    text = run_cli(["codex", "mcp", "list", "--disable", "plugins", "--json"])
    if text is None:
        return []
    try:
        listing = json.loads(text)
    except ValueError as exc:
        raise FlagError(f"`codex mcp list --disable plugins --json` is not JSON: {exc}") from exc
    return [s["name"] for s in listing if s.get("enabled") and s.get("name")]


def codex_flags(stage: str, keep: set[str]) -> list[str]:
    """Codex: skills text, apps, plugins and each enabled non-plugin MCP server not kept."""
    out: list[str] = []
    features = _codex_features()
    servers = _codex_servers()
    plugin_supplied_keep = any(k not in RESERVED_KEEP and k != ALWAYS_KEPT and k not in servers for k in keep)
    if "skills" not in keep:
        out += ["-c", "skills.include_instructions=false"]
    if "apps" not in keep:
        if features is not None and "apps" not in features:
            raise FlagError("--disable apps: `apps` is not in `codex features list`")
        out += ["--disable", "apps"]
    if "plugins" not in keep and not plugin_supplied_keep:
        if features is not None and "plugins" not in features:
            raise FlagError("--disable plugins: `plugins` is not in `codex features list`")
        if features is None or _user_level_guard_hook():
            out += ["--disable", "plugins"]
        else:
            print("family_stage_flags: no user-level PreToolUse guard in hooks.json; plugins left on", file=sys.stderr)
    for name in servers:
        if name != ALWAYS_KEPT and name not in keep:
            key = name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else json.dumps(name)
            out += ["-c", f"mcp_servers.{key}.enabled=false"]
    return out


def grok_flags(stage: str, keep: set[str]) -> list[str]:
    """Grok: subagents, cross-session memory, web tools outside scout and research."""
    out: list[str] = []
    if "subagents" not in keep:
        out.append("--no-subagents")
    if "memory" not in keep:
        out.append("--no-memory")
    if "web" not in keep and stage not in WEB_STAGES:
        out.append("--disable-web-search")
    return out


def muse_flags(stage: str, keep: set[str]) -> list[str]:
    """Muse: request_user_input and web tools outside scout and research.

    external-constraint: --no-foreign-personal-context and --disable-reminders stay unprinted until
    muse documents that hook and guard text still arrives with them.
    """
    out = ["--disable-request-user-input"]
    if "web" not in keep and stage not in WEB_STAGES:
        out.append("--disable-web-tools")
    return out


def agy_flags(stage: str, keep: set[str]) -> list[str]:
    """Agy: nothing; external-constraint: --disable-slash-commands is undocumented for hooks and plain SKILL.md reads."""
    return []


def mistral_flags(stage: str, keep: set[str]) -> list[str]:
    """Vibe documents no context-trimming control beyond the runner's own flags."""
    return []


BUILDERS = {"codex": codex_flags, "grok": grok_flags, "agy": agy_flags, "mistral": mistral_flags, "muse": muse_flags}


def _check_against_help(family: str, args: list[str]) -> None:
    flags = [a for a in args if a.startswith("-")]
    if not flags:
        return
    help_text = run_cli(HELP_ARGV[family])
    if help_text is None:
        return
    for flag in dict.fromkeys(flags):
        if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", help_text):
            raise FlagError(f"`{' '.join(HELP_ARGV[family])}` does not list {flag}")


def flags_for(family: str, stage: str, keep: list[str] | None = None) -> list[str]:
    """The argument list for one family stage; raises FlagError on a flag the CLI lacks."""
    if family not in FAMILIES:
        raise ValueError(f"family must be one of {', '.join(FAMILIES)}; got {family!r}")
    if stage not in stages():
        raise ValueError(f"stage must be one of {', '.join(stages())}; got {stage!r}")
    args = BUILDERS[family](stage, set(keep or ()))
    _check_against_help(family, args)
    return args


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--family", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--keep", action="append", default=[])
    ns = parser.parse_args(argv)
    try:
        args = flags_for(ns.family, ns.stage, ns.keep)
    except (ValueError, FlagError) as exc:
        print(f"family_stage_flags: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write("".join(a + "\n" for a in args).encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
