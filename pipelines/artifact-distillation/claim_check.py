"""Do the files and symbols a distilled finding names still exist?

Only existence is checked. A verdict never says a behavioural claim is true. Imports nothing from
distill_mechanical, which imports this module.
"""

from __future__ import annotations

import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set

_HOOK_SCRIPTS = str(Path(__file__).resolve().parents[2] / "hooks" / "scripts")
if _HOOK_SCRIPTS not in sys.path:
    sys.path.append(_HOOK_SCRIPTS)

from _coordinator_temp import coordinator_temp_root  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, however this file is loaded

import path_bounds  # noqa: E402

_CODE_PATH = re.compile(r"`([A-Za-z_.][\w.\-]*(?:/[\w.\-]+)+\.[A-Za-z0-9]{1,5})(?::\d+(?:-\d+)?)?`")
_SPAN = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
_CALL = re.compile(r"^(?P<name>[A-Za-z_][\w.]*)\([^()]*\)$")
_IDENT = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$")
_ASSIGNED = re.compile(r"^([A-Za-z_]\w*)=\S*$")
_HUMPS = re.compile(r"^[A-Za-z][a-z0-9]*(?:[A-Z][a-z0-9]+)+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_RECORD_ID = re.compile(r"\bDR-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")

# A dotted name ending in one of these is a bare file name, not a symbol.
_FILE_SUFFIXES = frozenset(
    "py js ts md json jsonl yaml yml toml sh ps1 cmd txt log lock cfg ini cpp h".split())
_FILE_NAME = re.compile(rf"`([\w.][\w.\-]*\.(?:{'|'.join(sorted(_FILE_SUFFIXES))}))(?::\d+(?:-\d+)?)?`")
_SKIP_PATH_ROOTS = ("docs/plans/", "state/", "archive/", "tasks/", "scratch/")
_SYMBOL_PATHSPEC = ["."] + [f":(exclude,glob)**/{d}/**" for d in ("docs", "state", "archive", "tasks", "scratch")]


def run_git(argv: List[str], repo: Path) -> subprocess.CompletedProcess:
    """Run one git argv in `repo`; the only route to git in this module."""
    return path_bounds.run_program(argv, repo, timeout=120, errors="replace")


def _git(argv: List[str], repo: Path, ok: Sequence[int] = (0,)) -> Optional[str]:
    """Stdout of a git call, or None when it did not exit with a code in `ok`."""
    try:
        proc = run_git(["git", "-c", "core.quotepath=off", *argv], repo)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode in ok else None


def _paths(text: str) -> Set[str]:
    """Backticked file names as written: repo paths, partial paths and bare names."""
    found = set(_FILE_NAME.findall(text))
    for raw in _CODE_PATH.findall(text):
        path = posixpath.normpath(raw)
        if not path.startswith(_SKIP_PATH_ROOTS) and not path.startswith(".."):
            found.add(path)
    return found


def _tracked(argv: List[str], repo: Path) -> Optional[Set[str]]:
    """The files a git listing prints, record trees and listed folders left out; None on failure."""
    out = _git(argv, repo)
    if out is None:
        return None
    files = {p for p in out.splitlines() if not p.startswith(_SKIP_PATH_ROOTS)}
    listed = [folder.casefold() for folder in path_bounds.listed_under(repo)]
    if not listed:
        return files
    inside = tuple(f"{folder}/" for folder in listed)
    return {p for p in files if p.casefold() not in listed and not p.casefold().startswith(inside)}


def _named(names: Set[str], files: Set[str]) -> Set[str]:
    """The names that some file in `files` answers to, in full or as the tail of its path."""
    by_base: Dict[str, List[str]] = {}
    for path in files:
        by_base.setdefault(posixpath.basename(path), []).append(path)
    return {n for n in names
            if any(p == n or p.endswith("/" + n) for p in by_base.get(posixpath.basename(n), ()))}


def _symbols(text: str) -> Dict[str, str]:
    """Written name -> the word to look up, for each backticked span that looks like code."""
    found: Dict[str, str] = {}
    for span in _SPAN.findall(text):
        call = _CALL.match(span)
        assigned = _ASSIGNED.match(span)
        name = call.group("name") if call else assigned.group(1) if assigned else span
        if not _IDENT.match(name):
            continue
        parts = name.split(".")
        last = parts[-1]
        if len(parts) > 1:
            if last in _FILE_SUFFIXES:
                continue
        elif not (call or ("_" in name.strip("_")) or _HUMPS.match(name)
                  or (name.startswith("_") and name.strip("_"))):
            continue
        found[name] = last
    return found


def _grep(words: Set[str], repo: Path, commit: Optional[str]) -> Optional[Set[str]]:
    """The words present in tracked non-record files, at `commit` or in the working tree; None on failure."""
    if not words:
        return set()
    handle, pattern_file = tempfile.mkstemp(suffix=".names", dir=coordinator_temp_root(repo.name))
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write("".join(f"{w}\n" for w in sorted(words)))
        argv = ["grep", "--no-line-number", "--no-column", "--no-color", "-I", "-w", "-F", "-h", "-o",
                "-f", pattern_file]
        if commit:
            argv.append(commit)
        # literal: `[` or `*` in a folder name is no pattern; icase: covers a case-respelled list entry.
        listed = [f":(exclude,icase,literal){folder}" for folder in path_bounds.listed_under(repo)]
        stdout = _git([*argv, "--", *_SYMBOL_PATHSPEC, *listed], repo, ok=(0, 1))
    finally:
        os.unlink(pattern_file)
    return None if stdout is None else words & set(stdout.splitlines())


def _commit_at(date: str, repo: Path) -> Optional[str]:
    out = _git(["rev-list", "-1", f"--before={date}T23:59:59", "HEAD"], repo)
    return (out or "").strip() or None


def _changed_after(date: str, names: Set[str], repo: Path) -> Set[str]:
    """The names some file answers to that a commit after `date` changed; none on a git failure."""
    if not names:
        return set()
    specs = [f":(glob){form}" for n in sorted(names) for form in (n, f"**/{n}")]
    out = _git(["log", f"--since={date}T23:59:59", "--name-only", "--format=", "--", *specs], repo)
    return _named(names, set((out or "").splitlines()))


def _dates(item: dict) -> List[str]:
    found = set()
    for nugget in item.get("nuggets") or []:
        match = _DATE.match(str(nugget.get("date") or ""))
        if match:
            found.add(match.group(0))
    return sorted(found)


def _no_record(text: str, records: Set[str]) -> List[str]:
    """The decision ids in `text` that no record file name starts with, as written."""
    return sorted({cited for cited in _RECORD_ID.findall(text)
                   if not any(f"{stem}-".startswith(f"{cited.casefold()}-") for stem in records)})


def _inside(paths: Set[str], repo: Path) -> Set[str]:
    """The paths that stay in `repo` with links resolved; the rest are never looked up."""
    if not paths:
        return paths
    bounds = path_bounds.Bounds(repo)
    kept = set()
    for path in paths:
        try:
            bounds.check(path, "named path")
        except path_bounds.PathRefusal:
            continue
        kept.add(path)
    return kept


def check_claims(items: List[dict], repo: Path, also: Sequence[Path] = ()) -> List[dict]:
    """One result per item, in order: {verdict, gone, checked, date, changed}.

    An item is {text, nuggets: [{content, date}]}. verdict is `held` (a named path or symbol is absent
    now and was present at a source's date), `exists` (a name was found and none is gone) or `unchecked`.
    A name absent here but present in a checkout in `also` (the engine) is present.
    A path leading outside the repo is not looked up and counts for nothing.
    A repo path is judged as itself; a bare name or partial path is gone only when no file answers to it.
    `gone` and `checked` are sorted names as written; `date` is the oldest cited date or None;
    `changed` are the present files a commit after that date changed; `no_record` are the decision ids
    the item's own text cites that have no file in docs/decisions. A git
    failure leaves the names it covered unchecked. In a repo whose old commits may not be searched, nothing is `held`, and an
    item with a name absent now is `unchecked`.
    """
    repo = Path(repo)
    parsed = []
    for item in items:
        texts = [str(item.get("text") or "")]
        texts += [str(n.get("content") or "") for n in item.get("nuggets") or []]
        paths: Set[str] = set()
        symbols: Dict[str, str] = {}
        for text in texts:
            paths |= _paths(text)
            symbols.update(_symbols(text))
        parsed.append((paths, symbols, _dates(item)))

    all_paths = _inside({p for paths, _, _ in parsed for p in paths}, repo)
    parsed = [(paths & all_paths, symbols, dates) for paths, symbols, dates in parsed]
    all_words = {w for _, symbols, _ in parsed for w in symbols.values()}
    paths_now = {p for p in all_paths if (repo / p).exists()}
    unplaced = all_paths - paths_now
    files_now = _tracked(["ls-files"], repo) if unplaced else set()
    if files_now:
        # The index still lists a file deleted but not yet committed.
        files_now -= _tracked(["ls-files", "-d"], repo) or set()
    tail_now = _named(unplaced, files_now or set())
    words_now = _grep(all_words, repo, None)
    for root in map(Path, also):
        lost = all_paths - paths_now - tail_now
        if lost:
            files = _tracked(["ls-files"], root) or set()
            paths_now |= lost & files
            tail_now |= _named({p for p in lost if p not in files}, files)
        if words_now is not None:
            words_now |= _grep(all_words - words_now, root, None) or set()
    absent_words = set() if words_now is None else all_words - words_now

    history = path_bounds.may_search_old_commits(repo)
    wanted: Dict[str, tuple] = {}
    for paths, symbols, dates in parsed:
        lost_paths = paths - paths_now
        lost_words = set(symbols.values()) & absent_words
        if not history or not (lost_paths or lost_words):
            continue
        for date in dates:
            at_paths, at_words = wanted.setdefault(date, (set(), set()))
            at_paths |= lost_paths
            at_words |= lost_words

    paths_then: Dict[str, Set[str]] = {}
    words_then: Dict[str, Set[str]] = {}
    for date, (paths, words) in sorted(wanted.items()):
        commit = _commit_at(date, repo)
        if commit is None:
            continue
        if paths and files_now is not None:
            listed = _tracked(["ls-tree", "-r", "--name-only", commit], repo) or set()
            whole = {p for p in paths if "/" in p and p in listed}
            paths_then[date] = whole | (_named(paths, listed) - tail_now)
        words_then[date] = _grep(words, repo, commit) or set()

    dated: Dict[str, Set[str]] = {}
    for paths, _, dates in parsed:
        if dates:
            dated.setdefault(dates[0], set()).update(p for p in paths if p in paths_now or p in tail_now)
    changed_since = {date: _changed_after(date, names, repo) for date, names in dated.items()}

    records = {p.stem.casefold() for p in (repo / "docs" / "decisions").glob("*.md")}
    results = []
    for item, (paths, symbols, dates) in zip(items, parsed):
        had_paths = set().union(*(paths_then.get(d, set()) for d in dates))
        had_words = set().union(*(words_then.get(d, set()) for d in dates))
        gone = {p for p in paths if p not in paths_now and p in had_paths}
        present = {p for p in paths if p in paths_now or p in tail_now} - gone
        present |= {n for n, w in symbols.items() if words_now is not None and w in words_now}
        gone |= {n for n, w in symbols.items() if w in absent_words and w in had_words}
        if not history and (paths - present or any(w in absent_words for w in symbols.values())):
            present = set()  # a name missing today cannot be told from one that never existed
        verdict = "held" if gone else "exists" if present else "unchecked"
        results.append({"verdict": verdict, "gone": sorted(gone), "checked": sorted(present | gone),
                        "date": dates[0] if dates else None,
                        "changed": sorted(present & paths & changed_since.get(dates[0], set())) if dates else [],
                        "no_record": _no_record(str(item.get("text") or ""), records)})
    return results


def marker(result: dict) -> str:
    """The date line for a landed finding; empty for a held one, which does not land."""
    if result["verdict"] == "held":
        return ""
    date = result.get("date")
    parts = [f"Source dated {date}" if date else "Source date unknown"]
    if result.get("changed"):
        parts.append(f"changed since, so check it: {', '.join(f'`{p}`' for p in result['changed'])}")
    elif result["verdict"] == "exists":
        parts.append("only its names were checked against current code")
    else:
        parts.append("not checked against current code")
    if result.get("no_record"):
        parts.append(f"no decision record here for {', '.join(result['no_record'])}")
    return f"_{'; '.join(parts)}._"
