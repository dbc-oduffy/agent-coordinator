"""Stdlib-only audit helpers for hooks.json exec-form registrations and cross-OS python3 resolution."""
from __future__ import annotations

import json
import os
import re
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


_DISPATCHER_PATH = "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/" + fail_open_launcher.DISPATCHER_SCRIPT


def _check_dispatcher_args(event: str, args, loader: str) -> None:
    if not isinstance(args, list) or len(args) != 5:
        raise AssertionError(f"{event}: expected 5-element args, got {args!r}")
    if args[0] != "-c":
        raise AssertionError(f"{event}: expected args[0] == '-c', got {args[0]!r}")
    if args[1] != loader:
        raise AssertionError(f"{event}: args[1] does not match expected fail_open_launcher loader")
    if args[2] != _DISPATCHER_PATH:
        raise AssertionError(f"{event}: unexpected args[2]={args[2]!r}")
    if args[3] != event:
        raise AssertionError(f"{event}: expected args[3]=={event!r}, got {args[3]!r}")
    if args[-1] != fail_open_launcher.BOOTSTRAP_PATH:
        raise AssertionError(f"{event}: unexpected args[-1]={args[-1]!r}")


def _check_when_applies(event: str, legs: list, args: list) -> None:
    expected = ["-c", fail_open_launcher.LOADER, _DISPATCHER_PATH, event, "--only",
                ",".join(leg + ".py" for leg in legs), fail_open_launcher.BOOTSTRAP_PATH]
    # beside dispatch_event, which rewrites the command itself, a filtered leg may only deny
    if args != expected and args != [*expected[:-1], "--no-rewrite", expected[-1]]:
        raise AssertionError(f"{event}: filtered registration must run the dispatcher --only its own legs, got {args!r}")


def _single_hook(event: str, group: dict) -> dict:
    hook_list = group.get("hooks")
    if not isinstance(hook_list, list) or len(hook_list) != 1:
        raise AssertionError(f"{event}: expected 1 hook entry, got {hook_list!r}")
    hook = hook_list[0]
    if hook.get("type") != "command":
        raise AssertionError(f"{event}: expected type 'command', got {hook.get('type')!r}")
    if hook.get("shell"):
        raise AssertionError(f"{event}: exec-form hook must not set 'shell'")
    return hook


def _check_python_tools_are_mapped(event: str, matchers: list, hooks_json_path: Path) -> None:
    """Beside direct registrations, a full-dispatcher matcher names only tools the launch map keeps on Python."""
    path = hooks_json_path.parent / "direct-launch-map.json"
    entries = json.loads(path.read_text(encoding="utf-8")).get("entries", []) if path.is_file() else []
    kept = [e.get("matcher") or ".*" for e in entries if e.get("event") == event and e.get("route") == "python"]
    unmapped = [t for m in matchers for t in m.split("|") if not any(re.fullmatch(k, t) for k in kept)]
    if unmapped:
        raise AssertionError(f"{event}: Python registration covers tools the launch map does not keep on Python: {unmapped}")


_SPLIT_EVENTS = ("PreToolUse", "PostToolUse")


def _check_event(event: str, entries: list, hooks_json_path: Path) -> None:
    """One full-dispatcher registration per event; the tool events may use direct and filtered ones."""
    if not isinstance(entries, list) or not entries or (event not in _SPLIT_EVENTS and len(entries) != 1):
        raise AssertionError(f"{event}: expected 1 matcher block, got {len(entries) if isinstance(entries, list) else type(entries)}")
    python_matchers, direct, workflow_covered = [], 0, False
    filtered, event_tools = [], set()
    for group in entries:
        hook = _single_hook(event, group)
        matcher = group.get("matcher") or ""
        shape = fail_open_launcher.direct_shape(hook)
        if shape and event in _SPLIT_EVENTS and (matcher or event == "PostToolUse"):
            direct += 1
            if shape[0] == "when-applies":
                _check_when_applies(event, shape[1], shape[2])
                filtered.append((matcher, "--no-rewrite" in shape[2]))
            elif shape[1] == "hooks.dispatch_event":
                event_tools.update(matcher.split("|"))
            continue
        if hook.get("command") != "python3":
            raise AssertionError(f"{event}: expected command 'python3', got {hook.get('command')!r}")
        workflow = event == "PreToolUse" and (not matcher or re.fullmatch(matcher, "Workflow") is not None)
        workflow_covered = workflow_covered or workflow
        _check_dispatcher_args(event, hook.get("args"),
                               fail_open_launcher.WORKFLOW_LOADER if workflow else fail_open_launcher.LOADER)
        python_matchers.append(matcher)
    if event == "PreToolUse" and not workflow_covered:
        raise AssertionError(f"{event}: no dispatcher registration covers Workflow with WORKFLOW_LOADER")
    for matcher, deny_only in filtered:
        if event == "PreToolUse" and not deny_only and event_tools & {"Bash", "PowerShell"} & set(matcher.split("|")):
            raise AssertionError(f"{event}: filtered {matcher} registration beside dispatch_event needs --no-rewrite")
    if direct:
        _check_python_tools_are_mapped(event, python_matchers, hooks_json_path)


def verify_hooks_json_entries(hooks_json_path: str | Path) -> dict:
    """Assert ``hooks.json`` registers only the accepted launch shapes for all 12 events."""
    doc = json.loads(Path(hooks_json_path).read_text(encoding="utf-8"))
    hooks_map = doc.get("hooks")
    if not isinstance(hooks_map, dict):
        raise AssertionError("hooks.json missing top-level 'hooks' mapping")

    missing = [ev for ev in EXPECTED_HOOK_EVENTS if ev not in hooks_map]
    extra = [ev for ev in hooks_map if ev not in EXPECTED_HOOK_EVENTS]
    if missing or extra:
        raise AssertionError(f"hooks.json event mismatch: missing={missing}, extra={extra}")

    for event in EXPECTED_HOOK_EVENTS:
        _check_event(event, hooks_map[event], Path(hooks_json_path))

    return {"ok": True, "events": list(EXPECTED_HOOK_EVENTS), "count": len(EXPECTED_HOOK_EVENTS)}
