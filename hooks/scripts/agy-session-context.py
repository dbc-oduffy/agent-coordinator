"""Agy context adapter: the peer-doctrine block only where the install-time seed is absent, plus a hand-edit routing line.

`~/.gemini/GEMINI.md` carries the managed peer-doctrine block when `unimatrix-install`
has run, so `render_context` never repeats it. The engine owns the session sizing and
the nag counter; `event_advisory` returns only a pointer line and never the engine's text.
"""
from __future__ import annotations
from types import ModuleType

import importlib.util
import json
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
_SEED_MARKER = "BEGIN unimatrix-peer-doctrine"
_EDIT_TOOLS = (
    "edit_file",
    "write_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "sed_file",
    "notebook_edit",
)
_PATH_KEYS = ("path", "targetfile", "absolutepath", "filepath", "file_path")
_TEXT_KEYS = ("replacement", "replacementcontent", "content", "codecontent")
_XS_CHANGED_LINES = 30
_NON_CODE_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv"}
_ROUTE_LINE = (
    "[em-code-dispatch nudge] Hand edit beyond the XS lane. Route it as an engine ask: "
    "write ask, ask_source: pm, and session_id to .coordinator-local/em-submit.json (omitting caller and backend) "
    "and run coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json, "
    "then workflow.revise for changes. See tripwire A-DENIED-XS-EDIT-RE-SIZES-NEVER-HANDS-OFF."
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


def render_context(payload, role, ue_route=None) -> str:
    """Return the doctrine block for any role only when the seed is missing; a seeded EM keeps its repo slot and audience line."""
    if not seed_delivers_block():
        return _codex().render_context(normalize(payload), role, ue_route, codex_host=False)
    if role == "em":
        codex = _codex()
        norm = normalize(payload)
        return codex.without_static_role(codex.render_context(norm, role, ue_route, codex_host=False), norm, codex_host=False)
    if role not in ("em", "worker", "workflow-agent", "reviewer"):
        return "Coordinator role is unknown. Follow the assigned task; do not infer EM or top-level workflow authority."
    return f"Coordinator audience: {role}. Use live-peers for exact live identities and route/ACK evidence."


def _extract_path(args) -> str:
    lowered = {str(k).lower(): v for k, v in args.items()}
    for key in _PATH_KEYS:
        val = lowered.get(key)
        if isinstance(val, str) and val:
            return val
    return ""


def _changed_lines(args) -> int:
    # edit_file carries Replacement or Edits[{Replacement}], write_file/write_to_file carry Content,
    # replace_file_content carries ReplacementContent, multi_replace carries ReplacementChunks.
    lowered = {str(k).lower(): v for k, v in args.items()}
    edits = lowered.get("edits")
    if isinstance(edits, list):
        total = 0
        for edit in edits:
            if isinstance(edit, dict):
                txt = edit.get("Replacement") if "Replacement" in edit else edit.get("replacement")
                if isinstance(txt, str) and txt:
                    total += txt.count("\n") + 1
        return total
    chunks = lowered.get("replacementchunks")
    if isinstance(chunks, list):
        total = 0
        for chunk in chunks:
            if isinstance(chunk, dict):
                txt = chunk.get("ReplacementContent") or chunk.get("replacementContent")
                if isinstance(txt, str) and txt:
                    total += txt.count("\n") + 1
        return total
    for key in _TEXT_KEYS:
        text = lowered.get(key)
        if isinstance(text, str) and text:
            return text.count("\n") + 1
    return 0


def _is_product_code(path) -> bool:
    if not isinstance(path, str) or not path:
        return False
    parts = {p.lower() for p in Path(path.replace("\\", "/")).parts}
    return Path(path.replace("\\", "/")).suffix.lower() not in _NON_CODE_SUFFIXES and not parts & {"scratch", "tmp"}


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
    """Return the PreToolUse EM XS routing line or the PostToolUse project-rag gap banner.

    Agy's payload carries no event name; the host wrapper must set `hook_event_name` before calling.
    """
    event = payload.get("hook_event_name")
    if event == "PostToolUse":
        checker = _load("agy_project_rag_abort_banner", _SCRIPTS / "project_rag_abort_banner.py")
        # invariant: Claude settings registrations do not run in Agy, so never stand down here.
        checker.example_game_repo_banner_registered = lambda cwd: False
        return checker.banner_for(_normalize_post_tool_use(payload))
    if role != "em" or event != "PreToolUse":
        return ""
    call = payload.get("toolCall")
    if not isinstance(call, dict) or call.get("name") not in _EDIT_TOOLS:
        return ""
    args = call.get("args")
    if not isinstance(args, dict) or not _is_product_code(_extract_path(args)):
        return ""
    return _ROUTE_LINE if _changed_lines(args) > _XS_CHANGED_LINES else ""
