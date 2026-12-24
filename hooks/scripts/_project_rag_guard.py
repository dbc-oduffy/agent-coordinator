"""Project-rag guard texts, the code-question agent set, the tier contract and the call-count nag.

Stdlib-only leaf beside `_project_rag_nudge`, which keeps the always-emitted nudge and hint. Everything
here is emitted only on a deny, nag, degraded Grep or code-question SubagentStart push; it carries its own
byte ceiling in `tests/baselines/always-loaded-surface-bytes.json`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from _project_rag_nudge import _BRIEF, _GIT, _GREP, _OUTLINE, _SYM, nudge_text, rag_present, select_string
from _ue_repo_kind import is_ue_repo

CODE_QUESTION_AGENTS = frozenset({
    "sizing-scout", "prior-art-checker", "premise-checker", "plan-author", "enricher",
    "repo-specialist", "research-specialist", "code-reviewer", "staff-eng",
    "research-scout", "research-synthesizer", "structured-synthesizer",
})


def is_code_question_agent(agent_type: Any) -> bool:
    """True for a CODE_QUESTION_AGENTS member or any `*-reviewer`, with or without a `coordinator:` prefix."""
    if not isinstance(agent_type, str):
        return False
    name = agent_type.strip().rsplit(":", 1)[-1]
    return name in CODE_QUESTION_AGENTS or (name.endswith("-reviewer") and len(name) > len("-reviewer"))


_AGY_LOADER = (
    'Read <appDataDir>/mcp/project-rag/<tool>.json and use '
    'call_mcp_tool(ServerName="project-rag", ToolName="<tool>", Arguments={...})'
)


def is_agy_session(payload: Any = None) -> bool:
    if os.environ.get("ANTIGRAVITY_CONVERSATION_ID"):
        return True
    return isinstance(payload, dict) and bool(payload.get("conversationId"))


def agy_loader(payload: Any = None) -> str:
    return _AGY_LOADER if is_agy_session(payload) else ""


def deny_text(symbol: str, cwd: Any = None, payload: Any = None) -> str:
    """The Grep refusal for `symbol`: names the MCP loader route and the lookup tools to call first."""
    loader = agy_loader(payload) or f'ToolSearch("{select_string(cwd)}")'
    return (
        f"[guard] RAG-FIRST-GUARD: `{str(symbol)[:60]}` is a code symbol; make one project-rag call before Grep. "
        f'{loader}, then {_BRIEF}(symbol_name="X", lsp=true) or {_SYM}(symbol_name="X"). '
        f"One attempted call, even a failed one, lifts this refusal. {_GREP}"
    )


def degraded_text() -> str:
    """The loud warning carried by a Grep allowed because the recorded project-rag outcome is a failure."""
    return (
        "DEGRADED: project-rag is down; Grep is allowed. Say in your report the answer rests on grep."
    )


NAG_EVERY = 5
_NAG_MAX_KEYS = 500
_CODE_INTEL_HINTS = (
    "serena", "lsp", "scip", "tree-sitter", "treesitter", "ctags", "sourcegraph",
    "ast-grep", "code-index", "codebase", "code-graph", "repomix",
)


def _home() -> Path:
    return Path.home()


def _mcp_names(doc: Any) -> list[str]:
    servers = doc.get("mcpServers") if isinstance(doc, dict) else None
    return [k for k in servers if isinstance(k, str)] if isinstance(servers, dict) else []


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _install_names(cwd: Any = None) -> list[str]:
    """Every MCP server and enabled-plugin name this install exposes to `cwd`; [] on any failure."""
    try:
        home = _home()
        names: list[str] = []
        root = Path(cwd) if isinstance(cwd, (str, Path)) and str(cwd) else None
        if root is not None:
            for d in (root, *root.parents):
                if (d / ".mcp.json").is_file():
                    names += _mcp_names(_read_json(d / ".mcp.json"))
                if (d / _GIT).exists():
                    break
        user = _read_json(home / ".claude.json")
        names += _mcp_names(user)
        projects = user.get("projects") if isinstance(user, dict) else None
        if root is not None and isinstance(projects, dict):
            for key, val in projects.items():
                if isinstance(key, str) and Path(key) in (root, *root.parents):
                    names += _mcp_names(val)
        plugins = (_read_json(home / ".claude" / "settings.json") or {}).get("enabledPlugins")
        if isinstance(plugins, dict):
            names += [k.split("@")[0] for k, v in plugins.items() if v and isinstance(k, str)]
        gemini_cfg = home / ".gemini" / "config"
        names += _mcp_names(_read_json(gemini_cfg / "mcp_config.json"))
        agy_plugins = gemini_cfg / "plugins"
        if agy_plugins.is_dir():
            for p in sorted(agy_plugins.iterdir()):
                if p.is_dir() and not p.name.startswith("."):
                    names.append(p.name)
                    names += _mcp_names(_read_json(p / "mcp_config.json"))
        return names
    except Exception:
        return []


def installed_code_intel_tools(cwd: Any = None) -> list[str]:
    """Names of non-project-rag code-intelligence MCP servers and plugins this install enables; [] on any failure.

    Reads the repo `.mcp.json`, `~/.claude.json` (global and per-project servers) and the
    `enabledPlugins` of `~/.claude/settings.json`; a name counts only when it matches a known
    code-intelligence family.
    """
    out: list[str] = []
    for n in _install_names(cwd):
        low = n.lower()
        if "project-rag" in low or "project_rag" in low or n in out:
            continue
        if any(h in low for h in _CODE_INTEL_HINTS):
            out.append(n)
    return out


def contract_path() -> Path:
    """The tier contract the engine also imports."""
    return Path(__file__).resolve().parents[2] / "contract" / "project-rag-gated-roles.json"


def _contract() -> dict:
    doc = _read_json(contract_path())
    return doc if isinstance(doc, dict) else {}


def _provider(cwd: Any = None) -> dict | None:
    """The contract's `ue`-tier provider entry: the first whose `detect` names match an install, else the first."""
    providers = _contract().get("providers")
    if not isinstance(providers, list):
        return None
    ue = [p for p in providers if isinstance(p, dict) and p.get("tier") == "ue"]
    names = [n.lower() for n in _install_names(cwd)]
    for p in ue:
        detect = p.get("detect")
        if isinstance(detect, list) and any(
            isinstance(d, str) and d.lower() in n for d in detect for n in names
        ):
            return p
    return ue[0] if ue else None


def tier(cwd: Any = None) -> str:
    """"none" without project-rag, "ue" when the repo is an Unreal Engine repo, else "rag"."""
    if not rag_present(cwd):
        return "none"
    return "ue" if is_ue_repo(cwd) else "rag"


def nag_every(cwd: Any = None) -> int:
    """The Grep|Glob nag period for the tier of `cwd`: the contract's `nag_every[tier]` when a positive int, else NAG_EVERY."""
    table = _contract().get("nag_every")
    n = table.get(tier(cwd)) if isinstance(table, dict) else None
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else NAG_EVERY


_RAG_DUTY = (
    "ZERO PROJECT-RAG CALL ATTEMPTS IS FLAGGED AGAINST YOU IN THE RUN'S VERDICT; A FAILED CALL STILL COUNTS, SO REPORT IT AS A GAP AND CONTINUE."
)


def _provider_duty(p: dict) -> str:
    """The provider's own duty text with its `ue_cadence` numbers filled in; "" when absent or malformed."""
    cad = p.get("ue_cadence")
    text = p.get("duty_text")
    if not (isinstance(text, str) and isinstance(cad, dict)):
        return ""
    w, m = cad.get("window_tool_calls"), cad.get("min_rag_calls")
    if not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (w, m)):
        return ""
    return text.replace("{window_tool_calls}", str(w)).replace("{min_rag_calls}", str(m))


def duty_text(cwd: Any = None) -> str:
    """The ALL-CAPS tier duty block stating the run's project-rag use rule up front; "" at tier none.

    Tier rag is generic; tier ue is the contract's ue provider text, numbers read from the contract.
    """
    t = tier(cwd)
    if t == "none":
        return ""
    if t == "ue":
        return _provider_duty(_provider(cwd) or {}) or _RAG_DUTY
    return _RAG_DUTY


def push_text(cwd: Any, agent_type: Any = None, payload: Any = None, include_nudge: bool = True) -> str:
    """The SubagentStart code-intelligence push; "" when nothing applies.

    project-rag installed: its nudge, led for a code-question agent by an ALL-CAPS MUST and the tier's
    use rule. Not installed: a code-question agent is pointed at the detected code-intelligence tools,
    or told nothing. `include_nudge=False` drops the nudge line (the engine's catering delivers it), so
    a non-code agent on a project-rag repo gets "" and a code agent the MUST line plus the duty.
    """
    code_agent = is_code_question_agent(agent_type)
    if rag_present(cwd):
        if not code_agent:
            return nudge_text(cwd, payload) if include_nudge else ""
        lead = (
            "CODE INTELLIGENCE FIRST: YOU MUST CALL PROJECT-RAG BEFORE ANY GREP, GLOB OR FILE READ FOR A CODE QUESTION. "
            + duty_text(cwd)
        )
        return lead + " " + nudge_text(cwd, payload) if include_nudge else lead
    if not code_agent:
        return ""
    tools = installed_code_intel_tools(cwd)
    if not tools:
        return ""
    return (
        "CODE INTELLIGENCE FIRST: YOU MUST USE THESE TOOLS BEFORE ANY GREP, GLOB OR FILE READ FOR CODE: "
        f"{', '.join(tools)}. "
        "GREP IS FOR LITERAL TEXT ONLY."
    )


def nag_text(symbol: str) -> str:
    """The periodic reminder carried by a Grep|Glob from an agent that already called project-rag."""
    return (
        f"CODE INTELLIGENCE FIRST: `{str(symbol)[:60]}` IS A CODE SYMBOL; USE PROJECT-RAG "
        f"({_BRIEF}, {_SYM}, {_OUTLINE}), NOT GREP. {_GREP}"
    )


def bump_search_count(session_id: str, agent_id: Any, path: Path | None = None) -> int:
    """Increment and return the symbol-search count for (session_id, agent_id); 0 on any failure.

    The counter lives beside the call ledger, in the same machine-local settings home.
    """
    try:
        if path is None:
            import _rag_call_ledger

            path = _rag_call_ledger.ledger_path().with_name("rag-search-counts.json")
        counts = _read_json(path)
        counts = counts if isinstance(counts, dict) else {}
        key = f"{session_id}|{agent_id}"
        n = int(counts.pop(key, 0)) + 1
        counts[key] = n
        while len(counts) > _NAG_MAX_KEYS:
            counts.pop(next(iter(counts)))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(counts), encoding="utf-8")
        os.replace(tmp, path)
        return n
    except Exception:
        return 0
