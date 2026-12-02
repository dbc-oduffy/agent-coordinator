"""Decision-record authority: scope, evaluation and deny text shared by the write guard
(`guard-decision-record-authority.py`) and the corpus lint (`coordinator/scripts/decision_record_authority.py`).

A record passes only with all three: a frontmatter `deciders:` entry that is `PM` or ends `(PM)`;
a `## PM verbatim` section holding a non-empty `>` quote; an ISO date inside that section. The
check enforces quote, speaker and date. It cannot judge that the quote backs the decision.

Stdlib-only; every I/O failure resolves to "no verdict" so a guard built on it fails open.
"""
from __future__ import annotations

import datetime
import os
import re
import subprocess
import sys
from typing import List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _git_root_walk import git_root_walk  # noqa: E402
from _win_portability import no_console_creationflags  # noqa: E402

DECISION_PREFIXES = ("docs/decisions/", "coordinator/docs/decisions/")
BASELINE_RELPATH = "coordinator/tests/baselines/decision-record-names.txt"
MISSING_LABELS = {
    "deciders": "a `deciders:` entry that is `PM` or ends `(PM)`",
    "quote": "a `>` quote of the PM's own words under `## PM verbatim`",
    "date": "an ISO date inside the `## PM verbatim` section",
}

DENY_TEXT = (
    "{rel} is a decision record, and only the PM makes one. Missing: {missing}. Record only what "
    "the PM's quoted words state outright; if anything is ambiguous, ask the PM before writing. "
    "Not a record: a spec or requirement goes to a wiki page, a process rule becomes a doctrine, "
    "guard or engine change, a gap goes to a memo or a lesson; if it is unclear which, ask the PM."
)

_FENCE_RE = re.compile(r"^\s{0,3}```")
_H2_RE = re.compile(r"^##\s+(.*?)\s*$")
_VERBATIM_HEADING_RE = re.compile(r"^pm verbatim$", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_GIT_TIMEOUT_S = 10


def deny_reason(rel: str, missing: List[str]) -> str:
    """The deny text for record `rel` lacking the `missing` keys of `evaluate`."""
    return DENY_TEXT.format(rel=rel, missing="; ".join(MISSING_LABELS[k] for k in missing))


def _frontmatter(lines: List[str]) -> List[str]:
    if not lines or lines[0].strip() != "---":
        return []
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i]
    return []


def _deciders(front: List[str]) -> List[str]:
    for i, line in enumerate(front):
        m = re.match(r"^deciders\s*:\s*(.*)$", line)
        if not m:
            continue
        rest = m.group(1).strip()
        if rest.startswith("["):
            rest = rest.strip("[]")
            return [_unquote(p) for p in rest.split(",") if p.strip()]
        if rest:
            return [_unquote(rest)]
        out = []
        for follow in front[i + 1:]:
            item = re.match(r"^\s+-\s*(.*)$", follow)
            if not item:
                break
            out.append(_unquote(item.group(1)))
        return out
    return []


def _unquote(value: str) -> str:
    return value.strip().strip("\"'").strip()


def _verbatim_section(lines: List[str]) -> List[str]:
    section: Optional[List[str]] = None
    fenced = False
    for line in lines:
        if _FENCE_RE.match(line):
            fenced = not fenced
        heading = None if fenced else _H2_RE.match(line)
        if heading:
            if section is not None:
                break
            if _VERBATIM_HEADING_RE.match(heading.group(1)):
                section = []
            continue
        if section is not None:
            section.append(line)
    return section or []


def _valid_date(section: List[str]) -> bool:
    for line in section:
        for y, mo, d in _ISO_DATE_RE.findall(line):
            try:
                datetime.date(int(y), int(mo), int(d))
                return True
            except ValueError:
                continue
    return False


def _has_quote(section: List[str]) -> bool:
    fenced = False
    for line in section:
        if _FENCE_RE.match(line):
            fenced = not fenced
            continue
        if not fenced and line.lstrip().startswith(">") and line.lstrip().lstrip(">").strip():
            return True
    return False


def evaluate(text: str) -> List[str]:
    """Keys (`deciders`, `quote`, `date`) the record text lacks; `[]` means it carries PM authority."""
    lines = (text or "").removeprefix("﻿").splitlines()
    missing = []
    if not any(d == "PM" or d.endswith("(PM)") for d in _deciders(_frontmatter(lines))):
        missing.append("deciders")
    section = _verbatim_section(lines)
    if not _has_quote(section):
        missing.append("quote")
    if not _valid_date(section):
        missing.append("date")
    return missing


def is_record_rel(rel: str) -> bool:
    """True for a repo-relative `.md` path at or below either decision directory (case-folded, posix)."""
    norm = rel.replace("\\", "/").casefold()
    return norm.endswith(".md") and any(norm.startswith(p) for p in DECISION_PREFIXES)


def _nearest_existing(path: str) -> str:
    cur = os.path.dirname(path) if not os.path.isdir(path) else path
    while cur and not os.path.exists(cur):
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return cur or os.getcwd()


def locate(target: str) -> Optional[Tuple[Optional[str], str]]:
    """`(repo_root_or_None, rel)` when `target` is a decision-record path, else None.
    In a git repo the repo-relative prefix decides; outside one the `/docs/decisions/` segment does."""
    if not target:
        return None
    posix = target.replace("\\", "/")
    if not posix.casefold().endswith(".md"):
        return None
    absolute = os.path.abspath(posix).replace("\\", "/")
    try:
        root = git_root_walk(_nearest_existing(absolute))
    except Exception:
        root = None
    if root:
        try:
            rel = os.path.relpath(absolute, root).replace("\\", "/")
        except ValueError:
            return None
        return (root, rel) if is_record_rel(rel) else None
    if "/docs/decisions/" in "/" + absolute.casefold():
        return (None, absolute)
    return None


def _git(root: str, *args: str) -> Optional[int]:
    try:
        proc = subprocess.run(
            ["git", "-C", root, *args], capture_output=True, timeout=_GIT_TIMEOUT_S,
            **no_console_creationflags(),
        )
        return proc.returncode
    except Exception:
        return None


def is_new(target: str, root: Optional[str], rel: str) -> bool:
    """True when `rel` is absent from the HEAD of the repo at `root`; with no repo or no HEAD, when
    `target` is absent on disk."""
    if root:
        if _git(root, "cat-file", "-e", f"HEAD:{rel}") == 0:
            return False
        if _git(root, "rev-parse", "-q", "--verify", "HEAD") == 0:
            return True
    return not os.path.exists(os.path.abspath(target.replace("\\", "/")))


def text_after(tool_name: str, tool_input: dict, target: str) -> Optional[str]:
    """The record text as it stands after Write, Edit or MultiEdit; None when it cannot be derived."""
    if tool_name == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    if tool_name == "Edit":
        edits = [tool_input]
    elif tool_name == "MultiEdit":
        edits = tool_input.get("edits")
        if not isinstance(edits, list):
            return None
    else:
        return None
    path = os.path.abspath(target.replace("\\", "/"))
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = None
    except Exception:
        return None
    for edit in edits:
        old, new = edit.get("old_string"), edit.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str):
            return None
        if text is None:
            if old != "":
                return None
            text = new
        elif old == "" or old not in text:
            return None
        elif edit.get("replace_all") is True:
            text = text.replace(old, new)
        else:
            text = text.replace(old, new, 1)
    return text


def decision_record_files(root: str) -> List[Tuple[str, str]]:
    """`(rel, absolute)` of every `.md` on disk at or below the decision directories of `root`."""
    out = []
    for prefix in DECISION_PREFIXES:
        base = os.path.join(root, *prefix.strip("/").split("/"))
        for dirpath, _dirs, files in os.walk(base):
            for name in files:
                if name.casefold().endswith(".md"):
                    absolute = os.path.join(dirpath, name)
                    rel = os.path.relpath(absolute, root).replace("\\", "/")
                    out.append((rel, absolute))
    return sorted(out)
