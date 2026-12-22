"""Codex context adapter over the existing EM manifest and Unreal notice sources.

The engine classifies the audience and verifies any runtime MCP route. This body
does not register sessions, launch services, mutate roles or infer tool readiness.
Its one write is the plugin-root breadcrumb.
"""
from __future__ import annotations
from types import ModuleType

import importlib.util
import re
from pathlib import Path

_HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)

_SCRIPTS = Path(__file__).resolve().parent
_PLUGIN = _SCRIPTS.parents[1]
_CODEX_HARDCODED_MARKERS = (
    'caller: "codex-em"',
    "caller: 'codex-em'",
    'backend: "codex"',
    "backend: 'codex'",
)
_NON_CODEX_EM_CONTEXT_WARNING = (
    "[em-context warning] Suppressed Codex-hardcoded .claude/em-context.md draft for non-Codex host; "
    "submit via .coordinator-local/em-submit.json (omitting caller and backend) with "
    "coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json."
)


def _load(name, path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _consumer(payload) -> Path | None:
    raw = payload.get("cwd")
    if not isinstance(raw, str) or not Path(raw).is_absolute():
        return None
    start = Path(raw)
    return next((p for p in (start, *start.parents) if (p / ".git").exists()), start)


def is_unreal(payload) -> bool:
    consumer = _consumer(payload)
    if consumer is None:
        return False
    return _load("codex_ue_repo_kind", _SCRIPTS / "_ue_repo_kind.py").is_ue_repo(consumer)


def _read(path, *, report_invalid_utf8: bool = True) -> str:
    try:
        return _HTML_COMMENT.sub("", path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return f"Coordinator could not load {path}. Save the file as UTF-8." if report_invalid_utf8 else ""
    except OSError:
        return ""


def _role_snippet(manifest, repo, *, codex_host=True) -> str:
    if manifest._is_general_work_root(repo):
        return manifest._GENERAL_WORK_ROLE_SNIPPET
    return "agent-role-em-codex.md" if codex_host else "agent-role-em-headless.md"


def _em_role_path(payload, *, codex_host: bool = True) -> Path:
    manifest = _load("codex_em_manifest", _SCRIPTS / "assert-em-role.py")
    return _PLUGIN / "snippets" / _role_snippet(manifest, _consumer(payload), codex_host=codex_host)


def managed_em_role(payload, *, codex_host: bool = True) -> str | None:
    """Return the exact rendered EM role segment for callers that verify audience and provenance."""
    text = _read(_em_role_path(payload, codex_host=codex_host), report_invalid_utf8=False)
    return text if text.strip() else None


def without_static_role(text: str, payload, *, codex_host: bool = True) -> str:
    """Return `text` minus the EM role segment a host seed already delivers; the repo slot and operator line stay."""
    role_text = managed_em_role(payload, codex_host=codex_host)
    if not role_text or role_text not in text:
        return text
    return text.replace(role_text, "", 1).strip("\n")


def _em_context(payload, *, codex_host: bool = True) -> str:
    # The established manifest owns ordering and the optional repo-only slot.
    manifest = _load("codex_em_manifest", _SCRIPTS / "assert-em-role.py")
    repo = _consumer(payload)
    chunks = []
    for root, relative in manifest._EM_SNIPPET_MANIFEST:
        if root == manifest._ROOT_PLUGIN:
            if relative == "agent-role-em.md":
                relative = _role_snippet(manifest, repo, codex_host=codex_host)
            text = _read(_PLUGIN / "snippets" / relative)
            if not text:
                text = f"Coordinator EM context unavailable: snippets/{relative}."
        elif repo is not None:
            text = _read(repo / relative)
            if (
                not codex_host
                and relative == ".claude/em-context.md"
                and any(marker in text for marker in _CODEX_HARDCODED_MARKERS)
            ):
                text = _NON_CODEX_EM_CONTEXT_WARNING
        else:
            text = ""
        if text:
            chunks.append(text)
    operator = manifest._operator_line().strip()
    if operator:
        chunks.append(operator)
    return "\n\n".join(chunks)


def _refresh_plugin_root_breadcrumb() -> None:
    """Point the plugin-root breadcrumb at the installed plugin; never raises or prints."""
    try:
        writer = _load("codex_breadcrumb_writer", _SCRIPTS / "session-start-write-plugin-root-breadcrumb.py")
        target = writer._breadcrumb_path()
        if target is not None:
            writer.write_breadcrumb(target)
    except Exception:
        pass


def render_context(payload, role, ue_route=None, *, codex_host=True) -> str:
    """Return audience-specific doctrine; `ue_route` must be live engine proof.

    Side effect: refreshes the plugin-root breadcrumb.
    """
    _refresh_plugin_root_breadcrumb()
    if role == "em":
        chunks = [_em_context(payload, codex_host=codex_host)]
    elif role in ("worker", "workflow-agent", "reviewer"):
        chunks = [_read(_PLUGIN / "snippets" / "agent-role-worker.md")]
    else:
        chunks = ["Coordinator role is unknown. Follow the assigned task; do not infer EM or top-level workflow authority."]
    chunks.append(f"Coordinator audience: {role}. Use live-peers for exact live identities and route/ACK evidence.")
    if not is_unreal(payload):
        return "\n\n".join(filter(None, chunks))
    shared = _load("codex_unreal_launch_notice", _SCRIPTS / "_unreal_launch_notice.py")
    solution = shared.solution_text(shared.EM_SOLUTION_FILE if role == "em" else shared.AGENT_SOLUTION_FILE)
    if solution:
        chunks.append(solution)
    else:
        chunks.append(shared.UNRELIABLE_LINE)
        chunks.append("UE APIs are arcane: training recall is not evidence. Record the project-rag MCP query, returned source/version, installed-source corroboration and an actually working LSP before UE decisions.")
    if isinstance(ue_route, dict) and ue_route.get("ready") is True and ue_route.get("addon") == "project-rag-ue-addon":
        chunks.append("SOLUTION: project-rag-ue-addon is serving through the configured project-rag MCP route. Use project_rag_instructions and engine_domain_status, then the matching engine/project tools. This confirms the route, not the current project's LSP or every indexed fact.")
    else:
        chunks.append("UE retrieval route not verified for this launch. Report the unavailable route to the operator and project-rag/UE owners; do not substitute training recall, restart shared services or duplicate repair.")
    return "\n\n".join(filter(None, chunks))


def event_advisory(payload, role) -> str:
    """Per-event advisory; UserPromptSubmit is empty because the SessionStart coordinator_managed_context render already delivered the role."""
    event = payload.get("hook_event_name")
    if event == "PostToolUse":
        checker = _load("codex_project_rag_abort_banner", _SCRIPTS / "project_rag_abort_banner.py")
        # The shared checker suppresses a second Claude banner by reading Claude
        # hook registrations. Those registrations do not prove a native Codex
        # hook exists, so keep this independently loaded checker active here.
        checker.example_game_repo_banner_registered = lambda cwd: False
        normalized = dict(payload)
        response = normalized.get("tool_response")
        if isinstance(response, dict) and response.get("isError") is True:
            normalized.pop("tool_response", None)
            normalized["error"] = response
        return checker.banner_for(normalized)
    return ""
