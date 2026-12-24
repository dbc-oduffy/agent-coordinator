"""Agy context adapter: the peer-doctrine block only where the install-time seed is absent, plus the project-rag gap banner.

`~/.gemini/GEMINI.md` carries the managed peer-doctrine block when `unimatrix-install`
has run, so `render_context` never repeats it.
"""
from __future__ import annotations
from types import ModuleType

import importlib.util
import json
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
_SEED_MARKER = "BEGIN unimatrix-peer-doctrine"
_SOLO = "Do small, quick work you are confident of yourself. "
_ENGINE = "For anything else the engine is the best method: submit it through engine-ask."
AGY_ROUTE = (
    "On Agy the engine is the default for small work too: submit each new PM ask before reading code or editing. "
    "Work by hand only when the PM says so or a halt is confirmed terminal."
)


def _load(name, path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _codex() -> ModuleType:
    return _load("agy_codex_adapter", _SCRIPTS / "codex-session-context.py")


def normalize(payload) -> dict:
    """Map Agy's camelCase payload onto the `cwd` key the shared helpers read."""
    out = dict(payload)
    if not isinstance(out.get("cwd"), str):
        paths = out.get("workspacePaths")
        if isinstance(paths, list) and paths and isinstance(paths[0], str):
            out["cwd"] = paths[0]
    return out


def seed_delivers_block() -> bool:
    """True when Agy's global memory file already holds the managed peer-doctrine block."""
    try:
        return _SEED_MARKER in (Path.home() / ".gemini" / "GEMINI.md").read_text(encoding="utf-8")
    except OSError:
        return False


def _engine_first(text) -> str:
    """Swap the shared small-work-by-hand rule for Agy's engine-first one."""
    return text.replace(_SOLO, "").replace(_ENGINE, AGY_ROUTE)


def render_context(payload, role, ue_route=None) -> str:
    """Return the doctrine block for any role only when the seed is missing; a seeded EM keeps its repo slot and audience line."""
    if not seed_delivers_block():
        return _engine_first(_codex().render_context(normalize(payload), role, ue_route, codex_host=False))
    if role == "em":
        codex = _codex()
        norm = normalize(payload)
        return codex.without_static_role(codex.render_context(norm, role, ue_route, codex_host=False), norm, codex_host=False)
    if role not in ("em", "worker", "workflow-agent", "reviewer"):
        return "Coordinator role is unknown. Follow the assigned task; do not infer EM or top-level workflow authority."
    return f"Coordinator audience: {role}. Use live-peers for exact live identities and route/ACK evidence."


def _normalize_post_tool_use(payload) -> dict:
    normalized = normalize(payload)
    call = normalized.get("toolCall")
    call = call if isinstance(call, dict) else {}
    tool_name = normalized.get("tool_name")
    if not isinstance(tool_name, str) or not tool_name:
        tool_name = call.get("name")
    args = normalized.get("tool_input")
    if not isinstance(args, dict):
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
    if tool_name == "call_mcp_tool":
        server = args.get("ServerName") or args.get("serverName") or args.get("server_name")
        mcp_tool = args.get("ToolName") or args.get("toolName") or args.get("tool_name")
        if server in ("project-rag", "project_rag") and isinstance(mcp_tool, str) and mcp_tool:
            tool_name = mcp_tool if mcp_tool.startswith("mcp__") else f"mcp__project-rag__{mcp_tool}"
            inner = args.get("Arguments") if "Arguments" in args else args.get("arguments")
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    inner = parsed if isinstance(parsed, dict) else None
                except ValueError:
                    inner = None
            if isinstance(inner, dict):
                args = inner
            else:
                args = {
                    k: v
                    for k, v in args.items()
                    if k not in ("ServerName", "serverName", "server_name", "ToolName", "toolName", "tool_name", "Arguments", "arguments")
                }
    if isinstance(tool_name, str) and tool_name:
        normalized["tool_name"] = tool_name
    if isinstance(args, dict):
        normalized["tool_input"] = args
    has_response = False
    response = None
    for src in (normalized, call):
        for key in ("tool_response", "result", "toolResult"):
            if key in src:
                response = src[key]
                has_response = True
                break
        if has_response:
            break
    if (isinstance(response, dict) and response.get("isError") is True) or normalized.get("isError") is True:
        normalized.pop("tool_response", None)
        normalized["error"] = response if has_response else normalized.get("error", "")
    elif has_response and "error" not in normalized:
        normalized["tool_response"] = response
    return normalized


def event_advisory(payload, role) -> str:
    """Return the PostToolUse project-rag gap banner.

    Agy's payload carries no event name; the host wrapper must set `hook_event_name` before calling.
    """
    if payload.get("hook_event_name") != "PostToolUse":
        return ""
    checker = _load("agy_project_rag_abort_banner", _SCRIPTS / "project_rag_abort_banner.py")
    # invariant: Claude settings registrations do not run in Agy, so never stand down here.
    checker.example_game_repo_banner_registered = lambda cwd: False
    return checker.banner_for(_normalize_post_tool_use(payload))
