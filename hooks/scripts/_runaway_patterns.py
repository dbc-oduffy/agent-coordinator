"""Stat-bounded search classification and shared spawn-pattern detection."""

from __future__ import annotations

import ast
import ntpath
import os
from pathlib import Path
import re
import tomllib

from _engine_root import _flatten_registry, _settings_home_registry_dir

THREAD_CAP_ENV_KEYS = (
    "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS",
)
GIT_THREAD_KEYS = ("pack.threads", "index.threads", "grep.threads")
_LARGE_TREES = {
    "corpus", "node_modules", ".venv", "venv", "intermediate",
    "deriveddatacache", "saved", "binaries",
}


def _norm(path: str) -> str:
    value = path.replace("\\", "/")
    if os.name == "nt":
        match = re.match(r"^/([A-Za-z])(/.*)?$", value)
        if match:
            value = f"{match[1].upper()}:{match[2] or '/'}"
    return value


def _holds_git(path: str | Path) -> bool:
    return (Path(path) / ".git").exists()


def _resolve_holds_git(path: str, cwd: str | None) -> bool:
    try:
        if not os.path.isabs(path):
            if not cwd:
                return False
            path = os.path.join(_norm(str(cwd)), path)
        return _holds_git(path)
    except (OSError, ValueError):
        return False


def _root_target(target: str, cwd: str | None) -> bool:
    """Compatibility predicate for the incumbent recursive-grep guard."""
    if not target:
        return False
    if (re.match(r"^(?:\.{1,2}[\\/]+)*\.{1,2}[\\/]*$", target)
            or re.match(r"^(?:[A-Za-z]:)?[\\/]*$|^/[A-Za-z]/?$", target)):
        return True
    if target in ("~", "$HOME", "${HOME}", "$PWD", "${PWD}") or "--show-toplevel" in target:
        return True
    if "$" in target or "`" in target:
        return False
    path = _norm(target)
    if path == "~" or path.startswith("~/"):
        path = os.path.expanduser(path)
    base = path.rsplit("/", 1)[-1]
    if base in ("*", ".*"):
        parent = path[:len(path) - len(base)].rstrip("/") or ("/" if path.startswith("/") else ".")
        if parent == ".":
            return _resolve_holds_git(".", cwd)
        return _root_target(parent, cwd)
    return _resolve_holds_git(path, cwd)


def _large_name(target: str) -> bool:
    if "$" in target or "`" in target:
        return False
    return _norm(target).rstrip("/").rsplit("/", 1)[-1].lower() in _LARGE_TREES


def _dir_target(target: str, cwd: str | None) -> bool:
    if not target or "$" in target or "`" in target or any(char in target for char in "*?["):
        return False
    try:
        path = os.path.expanduser(_norm(target))
        if not os.path.isabs(path):
            if not cwd:
                return False
            path = os.path.join(_norm(str(cwd)), path)
        return os.path.isdir(path)
    except (OSError, ValueError):
        return False


def classify_search_target(target: str, cwd: str | None) -> str:
    """Return repo_root, ancestor, drive_root, large or scoped without walking trees.

    Ancestors are identified relative to cwd's enclosing repo; unrelated sibling
    repositories are never enumerated. A .git file also identifies a worktree root.
    """
    if not target:
        return "scoped"
    normalized = target.replace("\\", "/")
    drive, tail = ntpath.splitdrive(target)
    if (normalized == "/" or re.fullmatch(r"/[A-Za-z]/?", normalized)
            or (drive and not tail.strip("/\\"))):
        return "drive_root"
    if target in ("~", "$HOME", "${HOME}"):
        return "large"
    if target in ("$PWD", "${PWD}") or "--show-toplevel" in target:
        target = "."
    elif "$" in target or "`" in target:
        return "scoped"
    normalized = _norm(os.path.expanduser(target))
    normalized = normalized.rstrip("/")
    if normalized.rsplit("/", 1)[-1] in ("*", ".*"):
        normalized = normalized.rsplit("/", 1)[0] if "/" in normalized else "."
    if normalized.rsplit("/", 1)[-1].lower() in _LARGE_TREES:
        return "large"
    try:
        path = Path(normalized or "/")
        if not path.is_absolute():
            if not cwd:
                return "scoped"
            path = Path(_norm(str(cwd))) / path
        path = path.resolve()
        if path == Path.home().resolve():
            return "large"
        if _holds_git(path):
            return "repo_root"
        if cwd:
            current = Path(_norm(str(cwd))).resolve()
            for root in (current, *current.parents):
                if _holds_git(root):
                    if path in root.parents:
                        return "ancestor"
                    break
    except (OSError, ValueError, RuntimeError):
        pass
    return "scoped"


def thread_cap() -> int:
    """Read coordinator.resource.thread_cap; default to max(2, cpu_count // 4).

    Local registry overrides baseline, and the machine-local env override wins.
    Invalid or non-positive values use the host default; valid values have floor 2.
    """
    default = max(2, (os.cpu_count() or 1) // 4)
    raw = os.environ.get("MACHINE_LOCAL_COORDINATOR_RESOURCE_THREAD_CAP")
    if raw is None:
        registry = _settings_home_registry_dir()
        for name in ("registry.local.toml", "registry.toml"):
            try:
                with (registry / name).open("rb") as handle:
                    data = _flatten_registry(tomllib.load(handle))
            except (OSError, tomllib.TOMLDecodeError):
                continue
            if "coordinator.resource.thread_cap" in data:
                raw = data["coordinator.resource.thread_cap"]
                break
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(2, value) if value > 0 else default


def find_uncapped_pool(src: str) -> list[int]:
    """Return lines of default/None or cpu_count-sized Pool/executor calls.

    Explicit sizes pass unchanged. Unparseable source returns no findings; this
    detector never executes source or follows imports.
    """
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return []
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                aliases[alias.asname or alias.name] = alias.name
    cpu_names: set[str] = set()

    def name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return aliases.get(node.id, node.id)
        return node.attr if isinstance(node, ast.Attribute) else ""

    def cpu_sized(node: ast.AST) -> bool:
        return any(
            (isinstance(child, ast.Call) and name(child.func) == "cpu_count")
            or (isinstance(child, ast.Name) and child.id in cpu_names)
            for child in ast.walk(node)
        )

    findings = set()
    for node in sorted(ast.walk(tree), key=lambda item: getattr(item, "lineno", 0)):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    if cpu_sized(node.value):
                        cpu_names.add(target.id)
                    else:
                        cpu_names.discard(target.id)
        if not isinstance(node, ast.Call) or name(node.func) not in {"Pool", "ProcessPoolExecutor"}:
            continue
        key = "processes" if name(node.func) == "Pool" else "max_workers"
        size = next((kw.value for kw in node.keywords if kw.arg == key), None)
        if size is None and node.args:
            size = node.args[0]
        if (size is None or (isinstance(size, ast.Constant) and size.value is None)
                or cpu_sized(size)):
            findings.add(node.lineno)
    return sorted(findings)


def detached_spawn(tokens: list[str]) -> bool:
    """Identify detached shell launch forms; ownership validation is the caller's job."""
    wrappers = {"env", "command", "exec", "sudo", "time", "nice", "&"}
    for index, token in enumerate(tokens):
        command = token.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if command.endswith(".exe"):
            command = command[:-4]
        if command in wrappers or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token):
            continue
        if command in {"nohup", "setsid", "disown", "start-process"}:
            return True
        return command == "start" and any(part.lower() == "/b" for part in tokens[index + 1:])
    return False
