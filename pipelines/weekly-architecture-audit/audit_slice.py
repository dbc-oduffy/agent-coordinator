"""Name the bounded slice of a system that one architecture audit run covers.

Prints one `audit-slice/1` JSON object: verdict "whole" when the system's tracked files number at
most SIZE_BOUND, else verdict "slice" with one slice {name, paths, file_count} plus slices_total
and slices_audited. Files come from --root, else the root in the system's row of
docs/architecture/systems-index.md, else the system's `path -> system` lines in
docs/architecture/file-index.md. Exit 0 with JSON; 2 naming the cause (never a fallback to "whole").
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import posixpath
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deep-architecture-survey"))
from survey_select_step import _frontmatter, default_system_dirs  # noqa: E402

SCHEMA = "audit-slice/1"
SIZE_BOUND = 120  # four analysis agents at 30 files each, plus one reviewer
CHURN_WINDOW = "90.days.ago"
HISTORY_ROOTS_MAX = 100  # Windows caps argv length
INDEX_REL = "docs/architecture/systems-index.md"
FILE_INDEX_REL = "docs/architecture/file-index.md"
RECORDS_REL = "docs/architecture/audit-records"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_BRACES = re.compile(r"\{([^{}]*)\}")
_MAPPING = re.compile(r"(\S.*?) -> (\S+)\s*")


class SliceError(Exception):
    """No slice can be named; the message is the cause."""


@dataclass(frozen=True)
class Unit:
    """Files that stay together: a subtree, or one numbered part of a directory's own files."""

    directory: str
    files: tuple[str, ...]
    part: Optional[int] = None


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(repo), "-c", "core.quotepath=false", *args],
        capture_output=True,
        creationflags=_NO_WINDOW,
    )
    if proc.returncode != 0:
        raise SliceError(f"git {args[0]} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout.decode("utf-8", "surrogateescape")


def expand_braces(pattern: str) -> list[str]:
    """`a/{b,c}` -> ["a/b", "a/c"]; several and nested brace lists expand fully."""
    match = _BRACES.search(pattern)
    if match is None:
        return [pattern]
    head, tail = pattern[: match.start()], pattern[match.end() :]
    return [p for option in match.group(1).split(",") for p in expand_braces(head + option.strip() + tail)]


def mapped_files(repo: Path, system: str) -> frozenset[str]:
    """Paths the file index maps to `system`; empty when there is no index or no such line."""
    index = repo / FILE_INDEX_REL
    if not index.is_file():
        return frozenset()
    lines = index.read_text(encoding="utf-8", errors="replace").splitlines()
    matches = (_MAPPING.fullmatch(line) for line in lines)
    return frozenset(m.group(1) for m in matches if m and m.group(2) == system)


def system_roots(repo: Path, system: str, overrides: Sequence[str]) -> list[str]:
    """Repo-relative posix roots, none nested inside another."""
    patterns = list(overrides) or default_system_dirs(repo).get(system, [])
    if not patterns:
        index = repo / INDEX_REL
        if not index.is_file():
            raise SliceError(f"no {INDEX_REL} and no --root")
        if f"[{system}](" not in index.read_text(encoding="utf-8", errors="replace"):
            raise SliceError(f"unknown system {system!r}: no row in {INDEX_REL}")
        raise SliceError(
            f"no roots for system {system!r}: no backticked root in {INDEX_REL}, "
            f"no mapping in {FILE_INDEX_REL}; pass --root"
        )
    expanded = [r.replace("\\", "/") for p in patterns for r in expand_braces(p)]
    for root in expanded:
        if posixpath.isabs(root) or re.match(r"[A-Za-z]:", root):
            raise SliceError(f"root {root!r} must be repo-relative")
    roots = sorted({posixpath.normpath(r).strip("/") for r in expanded})
    return [r for r in roots if not any(o != r and (o == "." or r.startswith(o + "/")) for o in roots)]


def live_files(repo: Path, roots: Sequence[str], only: frozenset[str] = frozenset()) -> list[str]:
    """Tracked files under `roots` that exist in the working tree, limited to `only` when given."""
    listed = _git(repo, "ls-files", "-z", "--", *roots).split("\0")
    return sorted({p for p in listed if p and (not only or p in only) and os.path.lexists(repo / p)})


def _pack(items: Sequence["Unit | list[list[Unit]]"]) -> list[list[Unit]]:
    """Greedily join neighbouring units up to SIZE_BOUND; an already split child ends a run."""
    slices: list[list[Unit]] = []
    run: list[Unit] = []
    size = 0
    for item in items:
        if isinstance(item, Unit):
            if run and size + len(item.files) > SIZE_BOUND:
                slices.append(run)
                run, size = [], 0
            run.append(item)
            size += len(item.files)
            continue
        if run:
            slices.append(run)
            run, size = [], 0
        slices.extend(item)
    if run:
        slices.append(run)
    return slices


def _node(directory: str, files: Sequence[str]) -> "Unit | list[list[Unit]]":
    """One unit when the subtree fits, else the slices of its children and its own direct files."""
    if len(files) <= SIZE_BOUND:
        return Unit(directory, tuple(files))
    prefix = "" if directory == "." else directory + "/"
    direct: list[str] = []
    children: dict[str, list[str]] = {}
    for path in files:
        head, separator, _rest = path[len(prefix) :].partition("/")
        if separator:
            children.setdefault(prefix + head, []).append(path)
        else:
            direct.append(path)
    items: list[tuple[str, int, "Unit | list[list[Unit]]"]] = []
    numbered = len(direct) > SIZE_BOUND
    for number, start in enumerate(range(0, len(direct), SIZE_BOUND), 1):
        part = Unit(directory, tuple(direct[start : start + SIZE_BOUND]), number if numbered else None)
        items.append((directory, number, part))
    items.extend((child, 0, _node(child, members)) for child, members in children.items())
    items.sort(key=lambda t: ("" if t[0] == directory else t[0], t[1]))
    return _pack([item for _path, _number, item in items])


def partition(roots: Sequence[str], files: Sequence[str]) -> list[list[Unit]]:
    """Slices covering every file exactly once; roots pack together only when they share a parent."""
    slices: list[list[Unit]] = []
    for _parent, group in itertools.groupby(sorted(roots, key=lambda r: (posixpath.dirname(r), r)), posixpath.dirname):
        items = []
        for root in group:
            members = [f for f in files if root == "." or f == root or f.startswith(root + "/")]
            if members:
                items.append(_node(root, members))
        slices.extend(_pack(items))
    return slices


def _dashed(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", text)


def slice_names(system: str, slices: Sequence[Sequence[Unit]]) -> list[str]:
    """`<system>--<first unit's directory>[-NN]`, hash-suffixed where two slices would share a name."""
    stem = _dashed(system).lstrip("-")
    names = []
    for units in slices:
        first = units[0]
        name = f"{stem}--{'root' if first.directory == '.' else _dashed(first.directory)}"
        names.append(name if first.part is None else f"{name}-{first.part:02d}")
    shared = Counter(names)
    return [
        name
        if shared[name] == 1
        else f"{name}-{hashlib.sha256(units[0].directory.encode('utf-8', 'surrogateescape')).hexdigest()[:6]}"
        for name, units in zip(names, slices)
    ]


def audit_dates(repo: Path) -> dict[str, str]:
    """Record `system:` -> latest `created:` over the audit records."""
    dates: dict[str, str] = {}
    for record in sorted((repo / RECORDS_REL).glob("*.md")):
        meta = _frontmatter(record.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n"))
        system = meta.get("system")
        if isinstance(system, str):
            dates[system] = max(dates.get(system, ""), str(meta.get("created", "")))
    return dates


def history_roots(files: Sequence[str]) -> list[str]:
    """Few directories covering `files`, so a mapped system never reads the whole repository's history."""
    for depth in (3, 2, 1):
        found = sorted({"/".join(p.split("/")[:depth]) for p in files})
        if len(found) <= HISTORY_ROOTS_MAX:
            return [r for r in found if not any(r.startswith(o + "/") for o in found)]
    return ["."]


def churn(repo: Path, roots: Sequence[str], paths: Sequence[Sequence[str]]) -> list[int]:
    """Per slice, the commits in the churn window that touched any of its files."""
    owner = {path: index for index, members in enumerate(paths) for path in members}
    log = _git(repo, "log", f"--since={CHURN_WINDOW}", "--no-renames", "--name-only", "--format=%x00", "--", *roots)
    counts = [0] * len(paths)
    for block in log.split("\0"):
        for index in {owner[line] for line in block.splitlines() if line in owner}:
            counts[index] += 1
    return counts


def select(repo: Path, system: str, overrides: Sequence[str] = ()) -> dict:
    """The `audit-slice/1` payload for `system`; raises SliceError when none can be named."""
    mapped = frozenset() if overrides or default_system_dirs(repo).get(system) else mapped_files(repo, system)
    # A mapped system is filtered here, never passed to git path by path: Windows caps argv length.
    roots = ["."] if mapped else system_roots(repo, system, overrides)
    files = live_files(repo, roots, mapped)
    if not files:
        raise SliceError(f"zero live files under {FILE_INDEX_REL if mapped else ', '.join(roots)}")
    payload = {"schema": SCHEMA, "system": system, "live_files": len(files), "bound": SIZE_BOUND}
    if len(files) <= SIZE_BOUND:
        return {**payload, "verdict": "whole"}
    slices = partition(roots, files)
    names = slice_names(system, slices)
    paths = [sorted(f for unit in units for f in unit.files) for units in slices]
    dates = audit_dates(repo)
    fresh = [i for i, name in enumerate(names) if name not in dates]
    if fresh:
        commits = churn(repo, history_roots(files) if mapped else roots, paths)
        pick = min(fresh, key=lambda i: (-commits[i], names[i]))
    else:
        pick = min(range(len(names)), key=lambda i: (dates[names[i]], names[i]))
    return {
        **payload,
        "verdict": "slice",
        "slice": {"name": names[pick], "paths": paths[pick], "file_count": len(paths[pick])},
        "slices_total": len(slices),
        "slices_audited": len(names) - len(fresh),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry: print the payload and return 0, or name the cause on stderr and return 2."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--system", required=True)
    ap.add_argument("--root", action="append", nargs="+", default=[], help="replaces the index-derived files")
    ap.add_argument("--repo", default=".")
    args = ap.parse_args(argv)
    try:
        repo = Path(_git(Path(args.repo), "rev-parse", "--show-toplevel").strip())
        payload = select(repo, args.system, [r for group in args.root for r in group])
    except (SliceError, OSError) as exc:
        print(f"audit_slice: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
