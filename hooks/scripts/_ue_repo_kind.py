"""Whether the repo holding a cwd is an Unreal Engine repo; stdlib-only, spawn-free, no tree walk, fails open to False.

Order: (1) the repo-root `coordinator.local.md` decides when it declares `project_type` or `project_subtypes`:
`unreal`/`unreal-engine` in either is UE, any other declaration is not; (2) with no declaration, a `.uproject`
at the repo root decides.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

_DECLARED = frozenset({"unreal", "unreal-engine"})
_LOCAL_MD = ("coordinator.local.md",)
_KEY = re.compile(r"^(project_type|project_subtypes)\s*:\s*(.*)$")


def _scalar(raw: str) -> str:
    val = raw.strip()
    if val[:1] in ("'", '"'):
        end = val.find(val[0], 1)
        return val[1:end] if end > 0 else val[1:]
    return val.split(" #", 1)[0].strip()


def _declared_values(path: Path) -> list[str] | None:
    """The `project_type` and `project_subtypes` values of `path`'s frontmatter; None when it declares neither."""
    if not path.is_file():
        return None
    lines: list[str] = []
    marks = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line == "---":
            marks += 1
            if marks == 2:
                break
        elif marks == 1:
            lines.append(line)
    values: list[str] = []
    found = False
    i = 0
    while i < len(lines):
        m = _KEY.match(lines[i])
        i += 1
        if not m:
            continue
        found = True
        key, rest = m.group(1), m.group(2).strip()
        if rest.startswith("["):
            inner = rest.split("#", 1)[0].strip()[1:].rsplit("]", 1)[0]
            values += [s for s in (_scalar(p) for p in inner.split(",")) if s]
        elif rest and not rest.startswith("#"):
            values.append(_scalar(rest))
        elif key == "project_subtypes":
            while i < len(lines) and lines[i].strip().startswith("-"):
                values.append(_scalar(lines[i].strip()[1:]))
                i += 1
    return values if found and any(values) else None


def declared_ue(root: Path) -> bool | None:
    """True/False from the root local-md file when it carries a declaration; None when it does not."""
    for rel in _LOCAL_MD:
        try:
            values = _declared_values(root / rel)
        except OSError:
            continue
        if values is not None:
            return any(v in _DECLARED for v in values)
    return None


def _root_uproject(root: Path) -> bool:
    try:
        with os.scandir(root) as it:
            return any(e.name.endswith(".uproject") and e.is_file() for e in it)
    except OSError:
        return False


def repo_root(cwd: Any) -> Path | None:
    """The nearest ancestor of `cwd` (itself included) holding `.git` or `.project-rag`; `cwd` when none does."""
    if not isinstance(cwd, (str, os.PathLike)) or not str(cwd):
        return None
    here = Path(cwd)
    for d in (here, *here.parents):
        if (d / ".git").exists() or (d / ".project-rag").is_dir():
            return d
    return here


def is_ue_repo(cwd: Any) -> bool:
    """UE when the repo declares Unreal; a declared non-Unreal kind is not UE; with no declaration, a root `.uproject` decides. False on any failure."""
    try:
        root = repo_root(cwd)
        if root is None:
            return False
        declared = declared_ue(root)
        if declared is not None:
            return declared
        return _root_uproject(root)
    except Exception:
        return False
