"""Muse context adapter: the shared EM payload always, the peer-doctrine block only where the install-time seed is absent.

A library the agent-klabauter Muse host legs call. The seed is `<muse home>/AGENTS.md`, where
`unimatrix-install` writes it; the muse home is `$XDG_CONFIG_HOME/muse`, else `~/.config/muse`.
"""
from __future__ import annotations
from types import ModuleType

import importlib.util
import os
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
_SEED_MARKER = "BEGIN unimatrix-peer-doctrine"


def _codex() -> ModuleType:
    spec = importlib.util.spec_from_file_location("muse_codex_adapter", _SCRIPTS / "codex-session-context.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _muse_home() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    return Path(base) / "muse" if base else Path.home() / ".config" / "muse"


def seed_delivers_block() -> bool:
    """True when Muse's managed AGENTS.md already holds the peer-doctrine block."""
    try:
        return _SEED_MARKER in (_muse_home() / "AGENTS.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def render_context(payload, role, ue_route=None) -> str:
    """Return the doctrine block for any role only when the seed is missing; a seeded EM keeps its repo slot and audience line."""
    if not seed_delivers_block():
        return _codex().render_context(payload, role, ue_route, codex_host=False)
    if role == "em":
        codex = _codex()
        return codex.without_static_role(codex.render_context(payload, role, ue_route, codex_host=False), payload, codex_host=False)
    if role not in ("worker", "workflow-agent", "reviewer"):
        return "Coordinator role is unknown. Follow the assigned task; do not infer EM or top-level workflow authority."
    worker = _codex()._read(_codex()._PLUGIN / "snippets" / "agent-role-worker.md")
    return f"{worker}\n\nCoordinator audience: {role}. Use live-peers for exact live identities and route/ACK evidence."


def event_advisory(payload, role) -> str:
    """Per-event advisory for Muse's proven events (UserPromptSubmit, Stop): mirror the codex adapter."""
    return _codex().event_advisory(payload, role)
