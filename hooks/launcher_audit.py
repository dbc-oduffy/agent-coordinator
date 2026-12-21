"""Stdlib-only audit helpers for hooks.json exec-form registrations and cross-OS python3 resolution."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

_HOOKS_DIR = Path(__file__).resolve().parent
if str(_HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOKS_DIR))

import fail_open_launcher  # noqa: E402

IO_REPARSE_TAG_APPEXECLINK = 0x8000001B

EXPECTED_HOOK_EVENTS = (
    "SessionStart",
    "Stop",
    "SessionEnd",
    "SubagentStart",
    "SubagentStop",
    "UserPromptExpansion",
    "UserPromptSubmit",
    "PreToolUse",
    "PostToolUse",
    "PreCompact",
    "PostToolUseFailure",
    "CwdChanged",
    "ConfigChange",
)


def is_windowsapps_stub(candidate_path: str | Path, *, stat_fn=os.stat) -> bool:
    """Return True when ``candidate_path`` is a WindowsApps App Execution Alias stub."""
    norm = str(candidate_path).replace("\\", "/").lower()
    if "/microsoft/windowsapps/" in norm or norm.startswith("microsoft/windowsapps/"):
        return True
    try:
        st = stat_fn(candidate_path)
    except OSError:
        return False
    if getattr(st, "st_reparse_tag", 0) == IO_REPARSE_TAG_APPEXECLINK:
        return True
    if getattr(st, "st_size", None) == 0 and "/windowsapps/" in norm:
        return True
    return False


def _join_entry(entry: str, leaf: str, platform_kind: str) -> str:
    if platform_kind == "windows":
        if "\\" in entry and "/" not in entry:
            return entry.rstrip("\\") + "\\" + leaf
        return entry.rstrip("/\\") + "/" + leaf
    return entry.rstrip("/") + "/" + leaf


def resolve_exec_python3(
    path_value: str,
    *,
    platform_kind: str,
    is_file_fn=os.path.isfile,
    is_exec_fn=None,
    stat_fn=os.stat,
) -> dict:
    """Model exact harness exec-form resolution for bare ``command: "python3"``.

    On ``platform_kind == "windows"`` (``CreateProcess``), scans ``;``-separated ``PATH``
    entries for ``python3.exe`` ONLY, ignoring ``.cmd``/``.bat`` decoys that fool
    ``shutil.which``. On ``macos``/``linux`` (``execvp``), scans ``:``-separated ``PATH``
    entries for an executable ``python3`` file.
    """
    if platform_kind not in ("windows", "macos", "linux"):
        raise ValueError(f"unsupported platform_kind: {platform_kind!r}")

    if is_exec_fn is None:
        is_exec_fn = (lambda p: True) if platform_kind == "windows" else (lambda p: shutil.which(str(p)) is not None)

    sep = ";" if platform_kind == "windows" else ":"
    skipped_decoys: list[str] = []

    for raw_entry in path_value.split(sep):
        entry = raw_entry.strip().strip('"')
        if not entry:
            continue
        if platform_kind == "windows":
            for decoy_name in ("python3.cmd", "python3.bat"):
                decoy = _join_entry(entry, decoy_name, platform_kind)
                if is_file_fn(decoy):
                    skipped_decoys.append(decoy)
            candidate = _join_entry(entry, "python3.exe", platform_kind)
            if not is_file_fn(candidate):
                continue
            status = "windowsapps_stub" if is_windowsapps_stub(candidate, stat_fn=stat_fn) else "real"
            return {
                "status": status,
                "path": candidate,
                "platform": platform_kind,
                "skipped_decoys": skipped_decoys,
            }

        candidate = _join_entry(entry, "python3", platform_kind)
        if is_file_fn(candidate) and is_exec_fn(candidate):
            return {
                "status": "real",
                "path": candidate,
                "platform": platform_kind,
                "skipped_decoys": skipped_decoys,
            }

    return {
        "status": "missing",
        "path": None,
        "platform": platform_kind,
        "skipped_decoys": skipped_decoys,
    }


def verify_hooks_json_entries(hooks_json_path: str | Path) -> dict:
    """Assert all 13 event registrations in ``hooks.json`` match ``fail_open_launcher.wrap_command_exec``."""
    doc = json.loads(Path(hooks_json_path).read_text(encoding="utf-8"))
    hooks_map = doc.get("hooks")
    if not isinstance(hooks_map, dict):
        raise AssertionError("hooks.json missing top-level 'hooks' mapping")

    missing = [ev for ev in EXPECTED_HOOK_EVENTS if ev not in hooks_map]
    extra = [ev for ev in hooks_map if ev not in EXPECTED_HOOK_EVENTS]
    if missing or extra:
        raise AssertionError(f"hooks.json event mismatch: missing={missing}, extra={extra}")

    for event in EXPECTED_HOOK_EVENTS:
        entries = hooks_map[event]
        if not isinstance(entries, list) or len(entries) != 1:
            raise AssertionError(f"{event}: expected 1 matcher block, got {len(entries) if isinstance(entries, list) else type(entries)}")
        hook_list = entries[0].get("hooks")
        if not isinstance(hook_list, list) or len(hook_list) != 1:
            raise AssertionError(f"{event}: expected 1 hook entry, got {hook_list!r}")
        hook = hook_list[0]
        if hook.get("type") != "command":
            raise AssertionError(f"{event}: expected type 'command', got {hook.get('type')!r}")
        if hook.get("shell"):
            raise AssertionError(f"{event}: exec-form hook must not set 'shell'")
        if hook.get("command") != "python3":
            raise AssertionError(f"{event}: expected command 'python3', got {hook.get('command')!r}")

        expected_loader = (
            fail_open_launcher.WORKFLOW_LOADER
            if event == "PreToolUse"
            else fail_open_launcher.LOADER
        )
        args = hook.get("args")
        if not isinstance(args, list) or len(args) != 5:
            raise AssertionError(f"{event}: expected 5-element args, got {args!r}")
        if args[0] != "-c":
            raise AssertionError(f"{event}: expected args[0] == '-c', got {args[0]!r}")
        if args[1] != expected_loader:
            raise AssertionError(f"{event}: args[1] does not match expected fail_open_launcher loader")
        if args[2] != "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/hook-dispatch.py":
            raise AssertionError(f"{event}: unexpected args[2]={args[2]!r}")
        if args[3] != event:
            raise AssertionError(f"{event}: expected args[3]=={event!r}, got {args[3]!r}")
        if args[-1] != fail_open_launcher.BOOTSTRAP_PATH:
            raise AssertionError(f"{event}: unexpected args[-1]={args[-1]!r}")

    return {"ok": True, "events": list(EXPECTED_HOOK_EVENTS), "count": len(EXPECTED_HOOK_EVENTS)}
