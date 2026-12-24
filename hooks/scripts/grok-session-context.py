"""Grok context adapter: the peer-doctrine block only where the install-time seed is absent.

`$GROK_HOME/rules/unimatrix-peer-doctrine.md` already carries the block when `unimatrix-install`
has run, so `render_context` never repeats it.
"""
from __future__ import annotations
from types import ModuleType

import importlib.util
import os
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
_SEED_MARKER = "BEGIN unimatrix-peer-doctrine"


def _codex() -> ModuleType:
    spec = importlib.util.spec_from_file_location("grok_codex_adapter", _SCRIPTS / "codex-session-context.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed_delivers_block() -> bool:
    """True when Grok's rules directory already holds the managed peer-doctrine block."""
    home = os.environ.get("GROK_HOME")
    root = Path(home) if home else Path.home() / ".grok"
    try:
        return _SEED_MARKER in (root / "rules" / "unimatrix-peer-doctrine.md").read_text(encoding="utf-8")
    except OSError:
        return False


def render_context(payload, role, ue_route=None) -> str:
    """Return the doctrine block for any role only when the seed is missing; a seeded EM keeps its repo slot and audience line."""
    if not seed_delivers_block():
        return _codex().render_context(payload, role, ue_route, codex_host=False)
    if role == "em":
        codex = _codex()
        return codex.without_static_role(codex.render_context(payload, role, ue_route, codex_host=False), payload, codex_host=False)
    if role not in ("em", "worker", "workflow-agent", "reviewer"):
        return "Coordinator role is unknown. Follow the assigned task; do not infer EM or top-level workflow authority."
    return f"Coordinator audience: {role}. Use live-peers for exact live identities and route/ACK evidence."
