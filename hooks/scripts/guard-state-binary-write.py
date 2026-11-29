# guard-not-a-hook-entrypoint -- invoked via the in-process guard runner's
# REAL_GUARD_REGISTRY (coordinator/hooks/scripts/_guard_runner.py), which
# preuse-write-dispatch.py calls in-process. Never referenced literally in hooks.json.
"""PreToolUse guard: deny a write under `<repo>/state/` whose content holds a NUL or exceeds the size floor."""

from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
from _sentinel_write_guard import extract_target_path  # noqa: E402

_GUARDED_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
_FLOOR_ENV = "COORDINATOR_STATE_BINARY_FLOOR_BYTES"
_DEFAULT_FLOOR = 1024 * 1024

_DENY_REASON = (
    "state/ holds small text artifacts only; this write {why}. Binaries and large outputs "
    "(builds, bakes, extracts, captures) belong under the machine-local paths.scratch_root or "
    "paths.build_root, never in the repo's state/. The size floor is {floor} bytes "
    "(override: {env})."
)


def _floor() -> int:
    try:
        value = int(os.environ.get(_FLOOR_ENV, ""))
        return value if value > 0 else _DEFAULT_FLOOR
    except ValueError:
        return _DEFAULT_FLOOR


def _repo_relative(target: str) -> "str | None":
    """Posix path of `target` relative to its nearest `.git`-holding ancestor, else None."""
    path = os.path.abspath(target)
    probe = os.path.dirname(path)
    while True:
        if os.path.exists(os.path.join(probe, ".git")):
            return os.path.relpath(path, probe).replace("\\", "/")
        parent = os.path.dirname(probe)
        if parent == probe:
            return None
        probe = parent


def is_in_scope(target: str) -> bool:
    rel = _repo_relative(target)
    return rel is not None and rel.casefold().split("/", 1)[0] == "state" and "/" in rel


def _current_bytes(target: str) -> bytes:
    try:
        with open(target, "rb") as handle:
            return handle.read()
    except OSError:
        return b""


def _edit_pairs(tool_name: str, tool_input: dict) -> list:
    if tool_name == "MultiEdit":
        return [e for e in tool_input.get("edits") or [] if isinstance(e, dict)]
    return [tool_input]


def _violation(tool_name: str, target: str, tool_input: dict) -> "str | None":
    """Why the resulting content is refused, or None."""
    floor = _floor()
    if tool_name == "Write":
        content = tool_input.get("content")
        if not isinstance(content, str):
            return None
        if "\x00" in content:
            return "carries a NUL byte"
        if len(content.encode("utf-8", "replace")) > floor:
            return "exceeds the size floor"
        return None
    if tool_name == "NotebookEdit":
        source = tool_input.get("new_source")
        if not isinstance(source, str):
            return None
        if "\x00" in source:
            return "carries a NUL byte"
        if len(source.encode("utf-8", "replace")) > floor:
            return "exceeds the size floor"
        return None
    data = _current_bytes(target)
    floor = max(floor, len(data))
    for edit in _edit_pairs(tool_name, tool_input):
        old = edit.get("old_string")
        new = edit.get("new_string")
        if not isinstance(new, str):
            continue
        if "\x00" in new:
            return "carries a NUL byte"
        if not isinstance(old, str):
            continue
        count = -1 if edit.get("replace_all") else 1
        data = data.replace(old.encode("utf-8", "replace"), new.encode("utf-8", "replace"), count) if old else data
        if len(data) > floor:
            return "exceeds the size floor"
    return None


def denial_for(tool_name: str, tool_input: dict) -> "dict | None":
    target = extract_target_path(tool_input)
    if not target or not is_in_scope(target):
        return None
    why = _violation(tool_name, target, tool_input)
    if why is None:
        return None
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": _DENY_REASON.format(why=why, floor=_floor(), env=_FLOOR_ENV),
        }
    }


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict) or payload.get("tool_name") not in _GUARDED_TOOLS:
            return 0
        result = denial_for(payload["tool_name"], payload.get("tool_input") or {})
    except Exception:
        return 0
    if result:
        sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
