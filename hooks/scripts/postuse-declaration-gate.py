"""PostToolUse hook: name each new or changed Python function that declares no return.

After a Write/Edit/MultiEdit of a non-test `.py` file, scans for undeclared returns against
the file's own git repo. Bounded findings return as `hookSpecificOutput.additionalContext`.

An edit of `hooks/hooks.json` instead returns `hook_door_lint.findings` for unlisted and pending-port
non-door registrations.

Contract: stdin PostToolUse JSON; stdout empty or one JSON envelope; exit 0 on every path. Any
internal error is a one-line stderr note, never a failed tool call. Advisory only; never edits.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Optional

GATE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "declaration_gate.py"
DOOR_LINT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "hook_door_lint.py"
MIRROR_PREFIXES = ("coordinator/bin/", "coordinator/lib/")
MIRROR_NOTE = "agent-klabauter-authored mirror: declare the return in agent-klabauter, not here"
MAX_FINDINGS = 5
MAX_CONTEXT_BYTES = 2048
DECLARATION_HEADING = "DECLARATION-GATE (A-NEW-PYTHON-FUNCTION-DECLARES-ITS-RETURN):"
OMITTED_FINDINGS = "Additional declaration findings omitted."


def _load_gate() -> Optional[ModuleType]:
    if not GATE_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_declaration_gate", GATE_PATH)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # @dataclass resolves its own module through sys.modules
    spec.loader.exec_module(module)
    return module


def _load_door_lint() -> Optional[ModuleType]:
    if not DOOR_LINT_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_hook_door_lint", DOOR_LINT_PATH)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _is_hooks_json(path: Path) -> bool:
    return path.name == "hooks.json" and path.parent.name == "hooks"


def _check_hooks_json(path: Path) -> Optional[str]:
    """Unlisted and pending-port non-door registrations of the edited hooks.json, or None."""
    if not path.is_file():
        return None
    lint = _load_door_lint()
    if lint is None:
        return None
    lines = []
    for f in lint.findings(hooks_json=path):
        where = f"{f['event']} [{f['matcher']}] {f['script']}"
        if f["status"] == "unlisted":
            lines.append(f"UNLISTED non-door registration (route it through the warm-engine door or allowlist it with a reason): {where}")
        elif f["status"] == "pending-port":
            lines.append(f"pending-port (not on the warm engine yet): {where}")
    if not lines:
        return None
    return "WARM-DOOR-DEFAULT (A-HOOK-REGISTRATION-DEFAULTS-TO-THE-WARM-ENGINE-DOOR):\n" + "\n".join(lines)


def _anchor_dir(file_path: Path, cwd: Optional[str]) -> Path:
    """The file's own directory when it exists (the file's repo is the one that matters), else cwd."""
    if file_path.parent.is_dir():
        return file_path.parent
    return Path(cwd) if cwd else file_path.parent


def check(file_path: str, cwd: Optional[str] = None) -> Optional[str]:
    """The advisory text for `file_path`, or None when it is clean, out of scope or unreadable."""
    path = Path(file_path)
    if _is_hooks_json(path):
        return _check_hooks_json(path)
    if path.suffix != ".py":
        return None
    gate = _load_gate()
    if gate is None:
        return None
    repo_root = gate._repo_root(_anchor_dir(path, cwd))
    if repo_root is None:
        return None
    abs_path = path if path.is_absolute() else repo_root / path
    if not abs_path.is_file():
        return None
    try:
        if not gate._is_scannable(gate._relative(repo_root, abs_path)):
            return None
    except ValueError:
        return None
    findings, _errors = gate.scan(repo_root, [abs_path], "HEAD")
    if not findings:
        return None
    lines = [DECLARATION_HEADING]
    remaining_bytes = MAX_CONTEXT_BYTES - len(f"{DECLARATION_HEADING}\n{OMITTED_FINDINGS}".encode("utf-8"))
    for f in findings[:MAX_FINDINGS]:
        line = gate._render(f)
        if f["path"].startswith(MIRROR_PREFIXES):
            line += f" [{MIRROR_NOTE}]"
        line_bytes = 1 + len(line.encode("utf-8"))
        if line_bytes > remaining_bytes:
            break
        lines.append(line)
        remaining_bytes -= line_bytes
    if len(lines) - 1 < len(findings):
        lines.append(OMITTED_FINDINGS)
    return "\n".join(lines)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
        tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
        file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
        cwd = payload.get("cwd") if isinstance(payload, dict) else None
        if isinstance(file_path, str) and file_path:
            text = check(file_path, cwd if isinstance(cwd, str) else None)
            if text:
                envelope = {
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": text,
                    }
                }
                sys.stdout.write(json.dumps(envelope))
    except Exception as exc:  # fail open: an advisory gate must never fail a tool call
        print(f"declaration-gate: skipped ({type(exc).__name__}: {exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
