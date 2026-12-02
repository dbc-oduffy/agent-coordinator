"""guard-corpus-first.py -- PreToolUse guidance: a repo that declares a corpus is pointed at its
declared corpus before the web, and its corpus searches are pointed at a declared band.

Tripwire token: CORPUS-FIRST-GUARD. Registered once in hooks.json on
`WebSearch|WebFetch|Workflow|mcp__project-rag__.*|mcp__project_rag__.*`; the Agent leg rides
`preuse-agent-dispatch.py`'s roster. Contract: coordinator/contract/corpus-first-declaration.md.

Legs, each judged only on a topic the repo's declaration claims (`_corpus_first.is_declared_topic`):
  - WEB: WebSearch query; WebFetch url + prompt; a `*research` Workflow whose args carry a web
    target; an Agent of type lean-web or research-scout whose prompt is on topic. Guided with the
    declaration's entry point unless this session recorded an empty declared-band query sharing a
    content token with the lookup.
  - CORPUS: project_semantic_search, project_rag_blended_query, project_band_search naming no
    declared band is guided with the declaration's own remedy text.

Guidance only: every match emits PreToolUse `additionalContext` and one friction-log line, and the
call proceeds. Silent unless `load_declaration(payload cwd)` returns a declaration: no declaration,
an undeclared topic, another tool, or any exception emits nothing (an exception adds one stderr line).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Optional

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import _corpus_first as _cf  # noqa: E402

GUARD_ID = "guard-corpus-first"
WEB_AGENT_TYPES = frozenset({"lean-web", "research-scout"})
QUERY_KEYS = ("query", "question", "q", "text")
CLIP = 120
_WIKI_ANCHOR = "coordinator/docs/wiki/coordinator-tripwires/tripwire-registry/corpus-first-guard.md"
_WEB_TARGET_RE = re.compile(r"\bweb\b|WebSearch|WebFetch|https?://", re.IGNORECASE)


def _clip(text: Any) -> str:
    text = text if isinstance(text, str) else ""
    text = " ".join(text.split())
    return text if len(text) <= CLIP else text[: CLIP - 3] + "..."


def _strings(value: Any, depth: int = 0) -> list[str]:
    if depth > 4:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v, depth + 1)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v, depth + 1)]
    return []


def _corpus_tool(tool_name: str) -> bool:
    parts = tool_name.split("__")
    return (
        len(parts) >= 3
        and parts[0] == "mcp"
        and parts[-1] in _cf.CORPUS_TOOLS
        and any("project-rag" in p or "project_rag" in p for p in parts[1:-1])
    )


def _web_text(payload: dict, tool_name: str, tool_input: dict) -> Optional[str]:
    """The text a web-bound call looks up, or None when this call is not web retrieval."""
    if tool_name == "WebSearch":
        return " ".join(_strings(tool_input.get("query")))
    if tool_name == "WebFetch":
        return " ".join(_strings([tool_input.get("url"), tool_input.get("prompt")]))
    if tool_name == "Agent":
        agent = tool_input.get("subagent_type")
        if isinstance(agent, str) and agent.strip().split(":")[-1] in WEB_AGENT_TYPES:
            return " ".join(_strings(tool_input.get("prompt")))
        return None
    if tool_name == "Workflow":
        name = tool_input.get("name") or tool_input.get("workflow") or ""
        if not isinstance(name, str) or not name.lower().endswith("research"):
            return None
        text = " ".join(_strings(tool_input.get("args")))
        return text if _WEB_TARGET_RE.search(text) else None
    return None


def _decide(payload: Any) -> Optional[str]:
    """The guidance text for this call, or None when the call needs none."""
    if not isinstance(payload, dict):
        return None
    tool_name = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
        return None
    corpus = _corpus_tool(tool_name)
    if not corpus and tool_name not in ("WebSearch", "WebFetch", "Agent", "Workflow"):
        return None
    cf = _cf

    decl = cf.load_declaration(payload.get("cwd"))
    if decl is None:
        return None
    if corpus:
        text = next((tool_input[k] for k in QUERY_KEYS if isinstance(tool_input.get(k), str)), "")
        if not cf.is_declared_topic(decl, text) or cf.names_declared_band(decl, tool_input):
            return None
        return "CORPUS-FIRST: " + _clip(decl.get("remedy"))
    text = _web_text(payload, tool_name, tool_input)
    if not text or not cf.is_declared_topic(decl, text):
        return None
    if cf.empty_declared_query_for(payload.get("session_id"), text):
        return None
    return (
        "CORPUS-FIRST: search "
        + _clip(decl.get("entry_point"))
        + " first; an empty result on this topic ends this guidance."
    )


def main() -> int:
    try:
        text = _decide(json.loads(sys.stdin.read() or "{}"))
        if not text:
            return 0
        from _message_envelope import CHANNEL_ADDITIONAL_CONTEXT, compose, emit
        from _protected_act import advise_and_record

        advise_and_record(GUARD_ID, text, "PreToolUse")
        emit(compose(text, anchor=_WIKI_ANCHOR), CHANNEL_ADDITIONAL_CONTEXT)
    except Exception as exc:
        sys.stderr.write(f"guard-corpus-first fail-open: {type(exc).__name__}: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
