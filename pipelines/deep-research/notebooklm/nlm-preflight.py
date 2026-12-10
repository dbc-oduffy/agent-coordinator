"""NotebookLM preflight: a real `nlm notebook list` call plus the MCP registration at any scope.

Prints one JSON object {ok, remedy, checks} and always exits 0; the calling stage reads `ok`.
Never use `nlm login --check`: it passes on expired auth.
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
from typing import Callable, Mapping

UPSTREAM_REMEDY = (
    "install and register per https://github.com/jacob-bd/gemini-notebook-mcp-cli "
    "(its README: uv, uvx, pipx or pip, no venv required)"
)
LOGIN_REMEDY = "! nlm login --force"
AGY_LOGIN_REMEDY = "nlm login --force"
RENAME_REMEDY = "! nlm setup add claude-code"
RESTART_REMEDY = "restart Claude Code"
AGY_RESTART_REMEDY = "restart agy"
HOSTS = ("claude", "agy")
GOOD_KEY = "gemini-notebook-mcp"
STALE_KEY = "notebooklm-mcp"
AUTH_PATTERN = re.compile(
    r"\b(?:(?:session|token|credentials?|cookies?)\s+(?:has\s+|have\s+)?expired"
    r"|authentication\s+(?:required|failed|error)"
    r"|not\s+(?:logged\s+in|authenticated)"
    r"|please\s+log\s*in"
    r"|unauthori[sz]ed"
    r"|invalid\s+credentials?)\b",
    re.I,
)
TIMEOUT_S = 45
PROBE_TIMEOUT_S = 10
START_REMEDY = (
    "the registered gemini-notebook-mcp command fails to start (its interpreter lost a dependency): "
    "reinstall notebooklm-mcp-cli into an isolated interpreter no other install shares, "
    "per coordinator install step 1d (no venv; never a pyenv or project interpreter), "
    "then re-register it with `! nlm setup add claude-code`"
)

# runner(argv) -> (returncode, combined_output); raises TimeoutError on timeout.
Runner = Callable[[list[str]], tuple[int, str]]
# probe(argv, env_overrides) -> (returncode, combined_output); raises TimeoutError when still running.
Probe = Callable[[list[str], dict[str, str]], tuple[int, str]]


def subprocess_runner(argv: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(str(exc)) from exc
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_user_mcp_keys(config_path: Path) -> set[str] | None:
    """Keys of top-level mcpServers in the host config (user scope); None when unreadable."""
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return set(servers) if isinstance(servers, dict) else set()


def read_user_mcp_servers(config_path: Path) -> dict:
    """Top-level mcpServers entries of the host config (user scope); {} when unreadable."""
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return servers if isinstance(servers, dict) else {}


def read_project_scoped_servers(config_path: Path, project_dir: Path) -> dict:
    """mcpServers registered for `project_dir` or an ancestor: local scope
    (config projects[<dir>].mcpServers) and project scope (<dir>/.mcp.json). Nearest directory
    wins, local beats project within one directory; {} when neither is readable."""
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    projects = data.get("projects") if isinstance(data, dict) else None
    projects = projects if isinstance(projects, dict) else {}
    merged: dict = {}
    for directory in reversed([project_dir, *project_dir.parents]):
        shared = read_user_mcp_servers(directory / ".mcp.json")
        entry = projects.get(str(directory))
        local = entry.get("mcpServers") if isinstance(entry, dict) else None
        merged.update(shared)
        if isinstance(local, dict):
            merged.update(local)
    return merged


def read_scoped_mcp_servers(config_path: Path, project_dir: Path | None) -> dict | None:
    """User, project and local scope entries merged (local > project > user); None when the user
    config is unreadable and no project-scoped entry exists."""
    user = read_user_mcp_keys(config_path)
    scoped = read_project_scoped_servers(config_path, project_dir) if project_dir else {}
    if user is None and not scoped:
        return None
    return {**read_user_mcp_servers(config_path), **scoped}


def subprocess_probe(argv: list[str], env: dict[str, str]) -> tuple[int, str]:
    """Start the registered server with stdin at EOF; a healthy stdio server idles until the
    timeout (TimeoutError) or exits 0, a broken one dies at import with a traceback."""
    try:
        proc = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_S,
            env={**os.environ, **env},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(str(exc)) from exc
    except OSError as exc:
        return 127, f"cannot execute {argv[0]}: {exc}"
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def probe_registered_server(
    entry: dict, which: Callable[[str], str | None], probe: Probe
) -> tuple[bool, str]:
    """(started, detail) for the registered gemini-notebook-mcp command; never reads project-rag."""
    command = entry.get("command") if isinstance(entry, dict) else None
    if not isinstance(command, str) or not command:
        return False, "registration has no command"
    resolved = command if Path(command).is_absolute() else which(command)
    if not resolved:
        return False, f"command not found: {command}"
    args = [str(a) for a in entry.get("args") or []]
    env = {str(k): str(v) for k, v in (entry.get("env") or {}).items()}
    try:
        code, out = probe([resolved, *args], env)
    except TimeoutError:
        return True, "running"
    if code == 0:
        return True, "exited cleanly"
    lines = [ln.strip() for ln in out.strip().splitlines() if ln.strip()]
    return False, f"exit {code}: {lines[-1] if lines else 'no output'}"[:300]


def registered_nlm(entry: dict | None) -> str | None:
    """The nlm installed beside the registered server's absolute command, if any."""
    command = entry.get("command") if isinstance(entry, dict) else None
    if not isinstance(command, str) or not Path(command).is_absolute():
        return None
    for name in ("nlm", "nlm.exe"):
        sibling = Path(command).parent / name
        if sibling.is_file():
            return str(sibling)
    return None


def resolve_server_path(
    servers: dict | None,
    which: Callable[[str], str | None],
    nlm: str | None = None,
) -> str | None:
    """Best-known path to `notebooklm-mcp` from registrations, sibling of `nlm`, or PATH."""
    for key in (GOOD_KEY, STALE_KEY):
        entry = (servers or {}).get(key)
        cmd = entry.get("command") if isinstance(entry, dict) else None
        if isinstance(cmd, str) and cmd:
            return cmd if Path(cmd).is_absolute() else (which(cmd) or cmd)
    if nlm and Path(nlm).is_absolute():
        for name in ("notebooklm-mcp", "notebooklm-mcp.exe"):
            sibling = Path(nlm).parent / name
            if sibling.is_file():
                return str(sibling)
    return which("notebooklm-mcp")


def agy_mcp_add_remedy(server_path: str | None = None) -> str:
    target = server_path or "<path>"
    return f"agy mcp add --env NLM_AUTH_STORAGE=file gemini-notebook-mcp {target}"


def resolve_host_and_config(
    host: str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    project_dir: Path | None = None,
) -> tuple[str, Path]:
    """Resolve `(host, config_path)` from `--host`, Agy env vars, or MCP config presence."""
    env = os.environ if env is None else env
    base = Path.home() if home is None else home
    claude_cfg = base / ".claude.json"
    agy_cfg = base / ".gemini" / "config" / "mcp_config.json"
    if host == "claude":
        return "claude", claude_cfg
    if host == "agy":
        return "agy", agy_cfg
    if (env.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip() or (
        env.get("ANTIGRAVITY_APP_DATA_DIR") or ""
    ).strip():
        return "agy", agy_cfg
    claude_keys = read_user_mcp_keys(claude_cfg)
    if project_dir is not None:
        scoped = read_project_scoped_servers(claude_cfg, project_dir)
        claude_keys = {*(claude_keys or ()), *scoped} if (claude_keys is not None or scoped) else None
    agy_keys = read_user_mcp_keys(agy_cfg)
    if (claude_keys is None or GOOD_KEY not in claude_keys) and (
        agy_keys is not None and GOOD_KEY in agy_keys
    ):
        return "agy", agy_cfg
    return "claude", claude_cfg


def classify(
    runner: Runner,
    which: Callable[[str], str | None],
    mcp_keys: set[str] | None,
    servers: dict | None = None,
    probe: Probe | None = None,
    host: str = "claude",
    *,
    hint_servers: dict | None = None,
) -> dict:
    remedy: list[str] = []
    checks: dict = {"host": host}
    is_agy = host == "agy"
    merged_servers = {**(hint_servers or {}), **(servers or {})}

    # invariant: prefer the registered server's own nlm over PATH so a stale pyenv nlm cannot shadow a healthy install.
    own_nlm = registered_nlm((servers or {}).get(GOOD_KEY)) or (
        registered_nlm(merged_servers.get(GOOD_KEY)) if is_agy else None
    )
    nlm = own_nlm or which("nlm")
    if is_agy:
        login_remedy = f"{own_nlm} login --force" if own_nlm else AGY_LOGIN_REMEDY
        add_remedy = agy_mcp_add_remedy(resolve_server_path(merged_servers, which, nlm))
        restart_remedy = AGY_RESTART_REMEDY
        start_remedy = (
            "the registered gemini-notebook-mcp command fails to start (its interpreter lost a dependency): "
            "reinstall notebooklm-mcp-cli into an isolated interpreter no other install shares, "
            "per coordinator install step 1d (no venv; never a pyenv or project interpreter), "
            f"then re-register it with `{add_remedy}`"
        )
    else:
        login_remedy = f"! {own_nlm} login --force" if own_nlm else LOGIN_REMEDY
        add_remedy = RENAME_REMEDY
        restart_remedy = RESTART_REMEDY
        start_remedy = START_REMEDY

    checks["nlm_installed"] = nlm is not None
    if nlm is None:
        remedy.append(UPSTREAM_REMEDY)
    else:
        try:
            code, out = runner([nlm, "notebook", "list"])
            checks["notebook_list_exit"] = code
            authed = code == 0 and not AUTH_PATTERN.search(out)
        except TimeoutError:
            checks["notebook_list_exit"] = "timeout"
            authed = False
        checks["nlm_authed"] = authed
        if not authed:
            remedy.append(login_remedy)

    if mcp_keys is None:
        checks["mcp_registration"] = "unreadable"
        if not is_agy and UPSTREAM_REMEDY not in remedy:
            remedy.append(UPSTREAM_REMEDY)
        if is_agy:
            remedy.append(add_remedy)
        remedy.append(restart_remedy)
    elif GOOD_KEY in mcp_keys:
        checks["mcp_registration"] = GOOD_KEY
        entry = (servers or {}).get(GOOD_KEY)
        if probe is not None and entry is not None:
            started, detail = probe_registered_server(entry, which, probe)
            checks["mcp_server_start"] = "ok" if started else f"failed: {detail}"
            if not started:
                remedy.append(start_remedy)
                remedy.append(restart_remedy)
    else:
        checks["mcp_registration"] = STALE_KEY if STALE_KEY in mcp_keys else "absent"
        if is_agy:
            remedy.append(add_remedy)
        elif STALE_KEY in mcp_keys:
            remedy.append(RENAME_REMEDY)
        elif UPSTREAM_REMEDY not in remedy:
            remedy.append(UPSTREAM_REMEDY)
        remedy.append(restart_remedy)

    return {"ok": not remedy, "remedy": remedy, "checks": checks}


def main(
    argv: list[str] | None = None,
    *,
    runner: Runner = subprocess_runner,
    which: Callable[[str], str | None] = shutil.which,
    probe: Probe | None = subprocess_probe,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    project_dir: Path | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="NotebookLM MCP preflight")
    parser.add_argument("--host", choices=HOSTS, default=None)
    args = parser.parse_args(argv)
    resolved_home = Path.home() if home is None else home
    project = Path.cwd() if project_dir is None else project_dir
    host, config = resolve_host_and_config(
        args.host, env=env, home=resolved_home, project_dir=project
    )
    # agy's CLI has no project scope: only the claude host reads local and project registrations.
    if host == "claude":
        servers = read_scoped_mcp_servers(config, project)
        keys = None if servers is None else set(servers)
        servers = servers or {}
    else:
        keys = read_user_mcp_keys(config)
        servers = read_user_mcp_servers(config)
    hint = read_user_mcp_servers(resolved_home / ".claude.json") if host == "agy" else None
    print(
        json.dumps(
            classify(runner, which, keys, servers, probe, host=host, hint_servers=hint)
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
