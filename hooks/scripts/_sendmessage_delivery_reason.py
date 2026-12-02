"""Typed delivery_reason for a bare SendMessage failure receipt: one local row read, no dial."""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

_RECEIPT_RE = re.compile(r"Failed to send|Not sent|No agent named .* is reachable")
_BIN_DIR = Path(__file__).resolve().parents[2] / "bin"
OFF_BOX_REASON = "unresolved_locally"


def _unimatrix(name: str) -> ModuleType:
    if str(_BIN_DIR) not in sys.path:
        sys.path.insert(0, str(_BIN_DIR))
    return importlib.import_module(f"_unimatrix.{name}")


def _texts(node: Any, out: list) -> list:
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for value in node.values():
            _texts(value, out)
    elif isinstance(node, list):
        for value in node:
            _texts(value, out)
    return out


def _receipt_text(payload: dict) -> str:
    parts: list = []
    for key in ("error", "tool_response", "tool_result"):
        _texts(payload.get(key), parts)
    return "\n".join(parts)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _peer_row(to: str, state: Path, grok_home: Path | None) -> tuple | None:
    """(vendor, target) for the `to` peer, else None."""
    peers = _read_json(state / "peers.json")
    peers = peers.get("peers") if isinstance(peers, dict) else peers
    for row in peers if isinstance(peers, list) else []:
        if isinstance(row, dict) and row.get("name") == to and isinstance(row.get("target"), str) and row["target"]:
            if row.get("vendor") in ("grok", "agy"):
                return row["vendor"], row["target"]
    grok = _unimatrix("adapters.grok")
    rows = _read_json((grok_home or grok.grok_home()) / "active_sessions.json")
    for row in rows if isinstance(rows, list) else []:
        sid, cwd = (row.get("session_id"), row.get("cwd")) if isinstance(row, dict) else (None, None)
        if isinstance(sid, str) and sid and isinstance(cwd, str) and cwd and grok.peer_name(sid, cwd) == to:
            return "grok", sid
    return None


def _grok(target: str, grok_home: Path | None, live: Any) -> tuple | None:
    grok = _unimatrix("adapters.grok")
    home = grok_home or grok.grok_home()
    rows = _read_json(home / "active_sessions.json")
    row = next((r for r in rows if isinstance(r, dict) and r.get("session_id") == target), None) \
        if isinstance(rows, list) else None
    if row is None:
        return None
    if not live(row):
        return "session_gone", f"grok session {target[:8]} pid {row.get('pid')} is gone or replaced"
    root = grok.inbox_root(home, target)
    if root is not None and grok._listener_info(root) is None:
        return "no_leg_listening", f"grok session {target[:8]} is live with no agent-mail listener"
    return None


def _agy(target: str, state: Path, live: Any) -> tuple | None:
    proc = _unimatrix("proc")
    rec = _read_json(state / "agy-legs" / f"{target}.json")
    if not isinstance(rec, dict):
        return None
    agy_pid = rec.get("agy_pid")
    has_agy_pid = isinstance(agy_pid, int) and not isinstance(agy_pid, bool)
    if has_agy_pid:
        probe = {"pid": agy_pid}
        if isinstance(rec.get("agy_proc_start"), str) and rec["agy_proc_start"]:
            probe["procStart"] = rec["agy_proc_start"]
        session_live = live(probe)
    else:
        session_live = proc.agy_presence_held(target)
    leg_pid = rec.get("pid")
    has_leg_pid = isinstance(leg_pid, int) and not isinstance(leg_pid, bool)
    leg_live = live({k: v for k, v in rec.items() if k in ("pid", "procStart")}) if has_leg_pid else False
    if not session_live and not leg_live and (has_leg_pid or has_agy_pid):
        return "session_gone", f"agy conversation {target[:8]} leg and session are gone or replaced"
    if rec.get("mode", "live") != "live" or (has_leg_pid and not leg_live):
        return "no_leg_listening", f"agy conversation {target[:8]} is live with no leg serving it"
    return None


def diagnose(payload: Any, *, sessions_dir: Any = None, pid_alive_fn: Any = None, proc_start_fn: Any = None,
             platform: str | None = None, grok_home_dir: Any = None) -> dict | None:
    """`{"reason", "evidence"}` for a bare SendMessage failure receipt, else None; `sessions_dir` is the Unimatrix state dir."""
    if not isinstance(payload, dict) or payload.get("tool_name") != "SendMessage":
        return None
    text = _receipt_text(payload)
    delivery = _unimatrix("delivery_reason")
    if not _RECEIPT_RE.search(text) or "delivery_reason" in text or any(r in text for r in delivery.REASONS):
        return None
    tool_input = payload.get("tool_input")
    to = tool_input.get("to") if isinstance(tool_input, dict) else None
    if not isinstance(to, str) or not to:
        return None
    proc = _unimatrix("proc")
    start_fn = proc_start_fn or (lambda pid: proc.proc_start(pid, platform))

    def live(row: dict) -> bool:
        return proc.entry_live(row, pid_alive_fn, start_fn)

    state = Path(sessions_dir) if sessions_dir is not None else _unimatrix("paths").state_dir()
    grok_home = Path(grok_home_dir) if grok_home_dir is not None else None
    peer = _peer_row(to, state, grok_home)
    if peer is None:
        return {"reason": OFF_BOX_REASON, "evidence": f"no local leg for {to!r}"}
    vendor, target = peer
    found = _grok(target, grok_home, live) if vendor == "grok" else _agy(target, state, live)
    if found is None:
        return None
    reason, evidence = found
    if reason not in delivery.REASONS:
        return None
    return {"reason": reason, "evidence": evidence}


def advisory(result: dict) -> str:
    """The additionalContext line for a diagnose() result."""
    if result["reason"] == OFF_BOX_REASON:
        return (f"[unimatrix] {result['evidence']}: the target may be on another box or Remote Control is off, "
                "where SendMessage cannot reach it. List live peers with `unimatrix-send --list`, then send with "
                "`unimatrix-send --to <exact listed name> '<message>'`.")
    return f"[delivery_reason] {result['reason']}: {result['evidence']}"
