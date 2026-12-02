"""PreToolUse(Write|Edit|MultiEdit) guard: refuse an absolute repo or drive path written into registry
and local config files, and name the key to use instead.

In scope: any `*.local.toml`, and any `*.toml` under the machine-local registry dir or the settings
home. Only lines the call newly introduces are checked. A line is refused when it spells a Windows
drive path, a UNC path, a POSIX home-directory path, or a path under a root that a `repos.*`
registry key already names. `repos.*` root definitions are exempt (the one place a root is spelled),
as is a line carrying `abs-path-ok: <reason>` or `foreign-path-ok: <reason>` with a non-blank reason.

Contract: stdin PreToolUse JSON; stdout empty or one deny envelope; exit 0 on every path. Any
internal error fails open.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

_MARKER = re.compile(r"(?:abs-path-ok|foreign-path-ok):[ \t]*\S")
_DRIVE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")
_UNC = re.compile(r"(?<![\w\\])\\\\[\w.$-]+\\")
_HOME = re.compile(r"(?<![\w.~-])/(?:Users|home)/[^/\\\s'\"]+/")
_REPOS_KEY = re.compile(r"""^\s*["']?repos\.""")
_TABLE = re.compile(r"^\s*\[+\s*([^\]]+?)\s*\]+")
_ROOT_EDGE = re.compile(r"[\w.-]")


def _settings_home() -> Path:
    override = os.environ.get("COORDINATOR_SETTINGS_HOME")
    if override:
        return Path(override)
    return Path(os.environ.get("CLAUDE_HOME") or Path.home()) / ".coordinator-claude-settings"


def _registry_dir() -> Path:
    override = os.environ.get("MACHINE_LOCAL_REGISTRY_DIR")
    return Path(override) if override else _settings_home() / "machine-local"


def _norm(text: str) -> str:
    return text.replace("\\", "/").casefold()


def _within(path: Path, root: Path) -> bool:
    try:
        return _norm(str(path.resolve())).startswith(_norm(str(root.resolve())).rstrip("/") + "/")
    except OSError:
        return False


def in_scope(target: str) -> bool:
    """True when `target` is a registry or local config file this guard protects."""
    path = Path(target)
    name = path.name.casefold()
    if name.endswith(".local.toml"):
        return True
    if not name.endswith(".toml"):
        return False
    return _within(path, _registry_dir()) or _within(path, _settings_home())


def known_roots(registry_dir: Path) -> dict[str, str]:
    """Map each normalised `repos.*` root (more than a bare drive) to its key name."""
    roots: dict[str, str] = {}
    for name in ("registry.toml", "registry.local.toml"):
        try:
            data = tomllib.loads((registry_dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        entries = dict(data.get("repos") or {}) if isinstance(data.get("repos"), dict) else {}
        entries.update({k[6:]: v for k, v in data.items() if k.startswith("repos.")})
        for slug, value in entries.items():
            if not isinstance(value, str):
                continue
            root = _norm(value).rstrip("/")
            if root.count("/") >= 1 and not re.fullmatch(r"[a-z]:", root):
                roots[root] = f"repos.{slug}"
    return roots


def _root_key(line: str, roots: dict[str, str]) -> str | None:
    text = _norm(line)
    for root, key in sorted(roots.items(), key=lambda item: -len(item[0])):
        start = text.find(root)
        while start != -1:
            before = text[start - 1] if start else ""
            after = text[start + len(root)] if start + len(root) < len(text) else ""
            if not (before and _ROOT_EDGE.match(before)) and not (after and _ROOT_EDGE.match(after)):
                return key
            start = text.find(root, start + 1)
    return None


def new_lines(before: str, after: str) -> list[tuple[int, str, str]]:
    """(1-based line number, line, enclosing table) for each line `after` adds over `before`."""
    fresh = Counter(after.splitlines()) - Counter(before.splitlines())
    found: list[tuple[int, str, str]] = []
    table = ""
    for number, line in enumerate(after.splitlines(), 1):
        header = _TABLE.match(line)
        if header:
            table = header.group(1)
        elif fresh[line] > 0:
            fresh[line] -= 1
            found.append((number, line, table))
    return found


def violations(before: str, after: str, roots: dict[str, str]) -> list[str]:
    reasons = []
    for number, line, table in new_lines(before, after):
        if _MARKER.search(line) or _REPOS_KEY.match(line) or table.casefold() == "repos":
            continue
        key = _root_key(line, roots)
        if key:
            reasons.append(
                f"line {number} spells a path under {key}: store the {key} key reference plus the "
                f"relative tail (resolve with `machine-local get {key}`), not the literal"
            )
        elif _DRIVE.search(line) or _UNC.search(line) or _HOME.search(line):
            reasons.append(
                f"line {number} spells an absolute drive, UNC or home path no repos.* key names: "
                "reference an existing root key (`machine-local keys | grep '^repos\\.'`), or add the "
                "root as a repos.<slug> key and reference that"
            )
    return reasons


def _after_text(tool: str, tool_input: dict, before: str) -> str | None:
    if tool == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    text = before
    for edit in edits if isinstance(edits, list) else []:
        old, new = edit.get("old_string"), edit.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or old not in text:
            return None
        text = text.replace(old, new) if edit.get("replace_all") else text.replace(old, new, 1)
    return text


def denial_for(payload: dict) -> dict | None:
    tool = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if tool not in ("Write", "Edit", "MultiEdit") or not isinstance(tool_input, dict):
        return None
    target = tool_input.get("file_path")
    if not isinstance(target, str) or not target or not in_scope(target):
        return None
    try:
        before = Path(target).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        before = ""
    after = _after_text(tool, tool_input, before)
    if after is None:
        return None
    reasons = violations(before, after, known_roots(_registry_dir()))
    if not reasons:
        return None
    reason = (
        f"{Path(target).name} is registry or local config: an absolute repo or drive path breaks when a "
        "box moves a drive. " + "; ".join(reasons) + ". A line quoting a literal as incident evidence "
        "may carry `abs-path-ok: <reason>`."
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
        verdict = None
        if isinstance(payload, dict):
            verdict = denial_for(payload)
        if verdict:
            from _protected_act import advise_and_record, protected_act_for

            if protected_act_for("pretooluse-config-abs-path-guard") is None:
                reason = verdict["hookSpecificOutput"]["permissionDecisionReason"]
                advise_and_record("pretooluse-config-abs-path-guard", reason, "PreToolUse")
                return 0
            sys.stdout.write(json.dumps(verdict))
    except Exception as exc:  # fail open: a config guard must never fail an unrelated tool call
        print(f"config-abs-path-guard: skipped ({type(exc).__name__}: {exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
