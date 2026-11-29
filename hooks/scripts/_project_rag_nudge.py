"""Tier-1 project-rag nudge text, Grep/Glob hint text, and the `.project-rag` presence gate.

Stdlib-only leaf imported by the SessionStart/SubagentStart nudge and the Grep|Glob hint shim.
Every output is silent-by-construction when the repo carries no `.project-rag` directory.
The ToolSearch select string also names every tool an applicable research-rules layer declares; no
layer, or any failure reading one, leaves it at the tier-1 set.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any

NUDGE_BYTE_BUDGET = 600
HINT_BYTE_BUDGET = 300

_RAG_INDEX_DIR = ".project-rag"
_GIT = ".git"
_GREP = "Grep is for prose/literal strings that are not identifiers."
_BRIEF, _DEF, _HOVER, _OUTLINE, _SYM = _TIER1_TOOLS = (
    "project_symbol_brief",
    "project_lsp_definition",
    "project_lsp_hover",
    "project_code_outline",
    "project_symbol",
)

_TIER1_NAMES = ["mcp__project-rag__" + t for t in _TIER1_TOOLS]


def _select(names: list[str]) -> str:
    return "select:" + ",".join(names)


TIER1_SELECT = _select(_TIER1_NAMES)


def _layer_tools(cwd: Any) -> list[str]:
    """Tools the installed research-rules layers declare for the repo holding `cwd`; [] on any failure."""
    try:
        root = Path(cwd)
        for d in (root, *root.parents):
            if (d / _GIT).exists():
                root = d
                break
        src = Path(__file__).resolve().parents[2] / "pipelines/deep-research/research_rules_layer.py"
        spec = importlib.util.spec_from_file_location(src.stem, src)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return [t for t in mod.required_tools(root) if isinstance(t, str)]
    except Exception:
        return []


def select_string(cwd: Any = None) -> str:
    """The ToolSearch select string: the tier-1 tools plus every tool the applicable layer declares."""
    names = list(_TIER1_NAMES)
    names += [t for t in _layer_tools(cwd or Path.cwd()) if t not in names]
    return _select(names)


def nudge_text(cwd: Any = None) -> str:
    """One short tag-free paragraph naming the tier-1 tools.

    At most NUDGE_BYTE_BUDGET bytes when no layer applies; a layer's declared tool names are added
    verbatim, never truncated.
    """
    return (
        f'Use project-rag before Grep/Glob for symbols. ToolSearch("{select_string(cwd)}"). '
        f'{_BRIEF}(symbol_name="X", lsp=true) first; {_DEF}(file=, line=, name=) or {_HOVER}; '
        f'{_OUTLINE}(file=); {_SYM}(symbol_name="X"). {_GREP}'
    )


def hint_text(symbol: str) -> str:
    """The Grep/Glob redirect hint for `symbol`; at most HINT_BYTE_BUDGET bytes."""
    return f"`{str(symbol)[:60]}`: {_BRIEF} or {_SYM} beats Grep; {_OUTLINE}(file=) for a file. {_GREP}"


def rag_present(cwd: Any) -> bool:
    """True only when a `.project-rag` directory sits at or above cwd, stopping at the git root or home.

    Any failure returns False so callers stay silent when project-rag is absent.
    """
    if not isinstance(cwd, (str, os.PathLike)) or not str(cwd):
        return False
    try:
        here = Path(cwd)
        home = Path.home()
        for d in (here, *here.parents):
            if d == home:
                return False
            if (d / _RAG_INDEX_DIR).is_dir():
                return True
            if (d / _GIT).exists():
                return False
    except Exception:
        return False
    return False
