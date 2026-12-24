"""After a /distill run: did an agent open or name anything from a repo this machine leaves out?

Reads the run's transcripts, its run folder and the pages it committed. Prints places, never the text found there.
Not seen: text from such a repo that carries neither its name nor its path, pasted into a document the run may read;
and a file a program opened without naming it on its command line.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import path_bounds

_PATH_KEYS = ("file_path", "notebook_path", "path", "file", "path_scope")
_TOKEN = re.compile(r"\"([^\"\n]*)\"|'([^'\n]*)'|(?!\d+[<>])((?:\\[<>|;&()]|[^\s\"'`()<>|;&])+)|([|;&\n]+)|(\d*[<>]+(?:&\d*)?)(?!\()")
_WRITTEN_HERE = re.compile(r"\b(?:cat|tee)\b[^\n<]*<<-?[ \t]*(['\"]?)(\w+)\1[^\n]*\n.*?^[ \t]*\2[ \t]*$", re.S | re.M)
_WORKING_FOLDER = re.compile(r"(?:\bcd\s+(?:/d\s+)?|\bSet-Location\s+|\s-C\s+|\s--repo(?:-root)?[ =])"
                             r"(\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|]+)")
_SEARCHERS = ("rg", "ag", "ack", "grep", "egrep", "fgrep")
_WHOLE_FOLDER = re.compile(r"\b(?:rg|ag|ack)\b|\bgit\b.*\s(?:grep|show|diff|log\b.*\s(?:-p|--patch|-u))\b"
                           r"|\b[ef]?grep\b.*\s(?:-[a-zA-Z]*[rR]|--(?:dereference-)?recursive\b)")
_TAKES_VALUE = {"rg": "ABCdEgjmMrtT"}  # one-letter options whose value may be attached, so later letters are no options
_DOCUMENT = re.compile(r"[\w@.~\-/\\:]+\.(?:md|ya?ml|jsonl?|txt|diff|patch)")
LOG_ROOTS = ("archive/daily-summaries", "archive/release-notes")  # distill-harvest.workflow.js resolveLogRoots
_GLOB = re.compile(r"[*?\[{]")
_STREAMS = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr")  # never a document
# Written from the scope before anything was left out, and read by no agent.
_UNFILTERED = re.compile(r"(?:input|workflow-input|launch-args.*|batch-\d+|wikislugs-\d+)\.json|launch[\w-]*\.workflow\..*")


def _calls(line: str) -> Tuple[Optional[str], List[dict]]:
    """The folder the agent stood in and the tool calls on one transcript line."""
    try:
        row = json.loads(line)
    except ValueError:
        return None, []
    message = row.get("message") if isinstance(row, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    calls = [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"] if isinstance(content, list) else []
    return (row.get("cwd") if calls else None), calls


def _before_glob(text: str) -> str:
    """The folder a pattern starts in; the text itself when it holds no wildcard."""
    found = _GLOB.search(text)
    return re.split(r"[^/\\]*$", text[:found.start()])[0] or "." if found else text


def _pattern_option(searcher: str, word: str) -> Optional[Tuple[str, str]]:
    """("e" or "f", the attached value or "") when an option word gives the searcher its pattern or a file of them."""
    if searcher in ("ag", "ack"):
        return None
    long = re.fullmatch(r"--(regexp|file)(?:=(.*))?", word, re.S)
    if long:
        return ("e" if long[1] == "regexp" else "f"), long[2] or ""
    for at, letter in enumerate(word[1:] if word[:2] != "--" else "", 2):
        if letter in "ef":
            return letter, word[at:]
        if not letter.isalpha() or letter in _TAKES_VALUE.get(searcher, "ABCdDm"):
            break
    return None


def _shell_opened(command: str, start: Path, root: Path) -> Set[Path]:
    """What a command names: anything that exists, and any document name even when it does not (it may have moved)."""
    command = _WRITTEN_HERE.sub(" ", command)
    bases = [start]
    for folder in _WORKING_FOLDER.findall(command):
        bases.append(bases[-1] / os.path.expanduser(folder.strip("\"'")))
    bases.reverse()
    found = {b for b in bases[:-1] if not path_bounds.contained(root, b)}
    command = re.sub(r"\$(?:HOME\b|\{HOME\}|env:USERPROFILE\b)", lambda _: str(Path.home()), _WORKING_FOLDER.sub(" ", command))
    # Per command: its words as typed, the places it may name, files it opens that are no search target, reads stdin.
    parts: List[Tuple[List[str], List[str], List[str], List[bool]]] = [([], [], [], [])]
    searcher, pattern_next, value_of, redirect, operands_only, taken = "", False, "", "", False, []
    for double, single, bare, end, arrow in _TOKEN.findall(command):
        typed, places, aside, stdin = parts[-1]
        if end:
            if typed or end.strip():
                parts.append(([], [], [], [True] if end.strip() in ("|", "|&") else []))
            searcher, pattern_next, value_of, redirect, operands_only, taken = "", False, "", "", False, []
            continue
        if arrow:
            redirect = "" if arrow[-1].isdigit() else arrow
            stdin += [True] if "<" in arrow else []
            continue
        word = double or single or bare
        name = "" if double or single else re.split(r"[/\\]", word)[-1].removesuffix(".exe")
        if "<" in redirect and word == "/dev/null":
            stdin.clear()  # nothing to read there, so a searcher goes through the folder
        into, redirect, value, value_of = (aside if redirect else places), "", value_of, ""
        if into is places:
            typed.append(word)
            option = word.startswith("-") and not operands_only
            given = _pattern_option(searcher, word) if searcher and option else None
            if value == "e":
                continue
            if searcher and option and word == "--":
                operands_only = True
                continue
            if value == "f":
                into = aside
            elif given:
                pattern_next = False
                places += taken  # an option gives the pattern, so the first bare word was a place after all
                taken = []
                if not given[1]:
                    value_of = given[0]
                    continue
                if given[0] == "e":
                    continue
                into, word = aside, given[1]
            elif name in _SEARCHERS:
                searcher, pattern_next = name, True
                continue
            elif pattern_next and not option:
                pattern_next, taken = False, [word]  # what it looks for, not where
                continue
        if not single and re.search(r"[/\\][^/\\]*\$", word):
            word = re.split(r"[^/\\]*\$", word)[0]  # the folder an unexpanded name lies in
        into += [word, *_DOCUMENT.findall(word)] if double or single else [_before_glob(word)]
    programs = os.environ.get("PATH", "").split(os.pathsep)
    for word in [w for _, places, aside, _ in parts for w in places + aside]:
        if not word or word in _STREAMS or word.startswith("-") and "=" not in word or "\0" in word or len(word) > 1000:
            continue
        choices = [os.path.expanduser(c) for c in (
            word, *([word.split("=", 1)[1]] if "=" in word else []), *([word.split(":", 1)[1]] if ":" in word[2:] else [])) if c]
        there = next((b / c for c in choices for b in bases if os.path.lexists(b / c)), None)
        if there is None and choices and _DOCUMENT.fullmatch(choices[-1]):
            there = bases[0] / choices[-1]
        if there is not None and str(there.parent) not in programs:
            found.add(there)
    for typed, places, _, stdin in parts:
        if stdin and typed and re.split(r"[/\\]", typed[0])[-1].removesuffix(".exe") in _SEARCHERS[:3] and "--files" not in typed:
            continue  # it searched what it was piped
        operands = [w for w in places if not w.startswith("-") and any(os.path.lexists(b / os.path.expanduser(w)) for b in bases)]
        if not operands and _WHOLE_FOLDER.search(" ".join(typed)) and not any(":" in w[2:] for w in places):
            found.add(bases[0])
    return found


def _opened(call: dict, start: Path, root: Path) -> Set[Path]:
    given = call.get("input") if isinstance(call.get("input"), dict) else {}
    name = str(call.get("name") or "")
    found = {start / _before_glob(os.path.expanduser(str(given[k]))) for k in _PATH_KEYS if given.get(k)}
    if name == "Glob" and given.get("pattern"):
        base = start / str(given.get("path") or ".")
        found = {base / _before_glob(str(given["pattern"]))}
    elif not found and (name == "Grep" or name.startswith("mcp__project-rag__")):
        found = {start}  # no path: it searched everything there
    if given.get("command"):
        found |= _shell_opened(str(given["command"]), start, root)
    return {Path(os.path.realpath(p)) for p in found}


# The harness opens every agent's transcript with the repo's git status and last commit titles. Matches lower-cased text
# inside one JSON string, from the harness's own heading to the last commit line; the length limit keeps it fast.
_GIT_STATUS = re.compile(r'(?:"gitstatus": ?"|# gitstatus\\n)this is the git status (?:[^"\\]|\\.){0,6000}?recent commits:(?:\\n[0-9a-f]{7,40} (?:[^"\\]|\\[^n])*)+')


def _name_hits(files: Iterable[Path], names: Sequence[str]) -> List[dict]:
    wanted = re.compile("|".join(f"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])" for n in names))
    hits = []
    for file in files:
        text = file.read_text(encoding="utf-8", errors="replace").lower()
        if file.suffix == ".jsonl":
            text = _GIT_STATUS.sub("", text)
        for number, line in enumerate(text.split("\n"), 1):
            for name in sorted(set(wanted.findall(line))):
                hits.append({"file": file.as_posix(), "line": number, "name": name})
    return hits


def check(repo: Path, run_id: str, run_dir: Path, transcripts: Sequence[Path], scope_files: Sequence[str],
          prepared: Sequence[dict], log_roots: Sequence[str], unfiltered: Iterable[Path]) -> Dict[str, object]:
    """`log_roots` are the folders plan triage is told to read; `unfiltered` are scope files outside the run folder's
    usual names: written before anything was left out, so they may name such a document."""
    names = sorted(path_bounds.senders_for(repo))
    given = {str(f) for p in prepared for b in p.get("batches") or [] for f in b["files"]}
    ordered = {str(f) for p in prepared for f in (p.get("judgmentPrecheck") or {}).get("eligible_sidecars") or []}
    ordered |= {str(f) for p in prepared for files in (p.get("citing") or {}).values() for f in files}
    allowed = {Path(os.path.realpath(repo / f)) for f in given | ordered}

    def real(folders: Iterable) -> List[Path]:
        return [Path(os.path.realpath(d)) for d in folders]

    folders = real([run_dir, Path(__file__).parent, path_bounds.settings_home() / "bin", os.devnull,
                    *(repo / d for p in prepared for d in p.get("wikiDirs") or ["docs/wiki"])])
    logs_read = real(repo / d for d in log_roots)
    root = Path(os.path.realpath(repo))

    def fine(path: Path) -> bool:
        if path in allowed or any(path == d or d in path.parents for d in folders):
            return True
        if path.name.startswith(f"{run_id}-") and path.name.endswith("-extraction.md"):
            return True  # the scan agent's own notes, in its scratch folder
        return any(path == d or d in path.parents for d in logs_read) and not path_bounds.from_refused_sender(
            root, path.relative_to(root).as_posix())

    logs = sorted(f for d in transcripts for f in d.rglob("*.jsonl"))
    outside = []
    for log in logs:
        for number, line in enumerate(log.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
            stood, calls = _calls(line)
            for call in calls:
                for path in sorted(_opened(call, Path(stood or repo), root)):
                    if not fine(path):
                        outside.append({"file": log.as_posix(), "line": number, "tool": call.get("name"),
                                        "opened": path.as_posix()})
    skip = {Path(os.path.realpath(p)) for p in unfiltered}
    written = [f for f in sorted(run_dir.rglob("*")) if f.is_file() and Path(os.path.realpath(f)) not in skip
               and not (f.parent == run_dir and _UNFILTERED.fullmatch(f.name))]
    report = run_dir / "finalize-report.json"
    if report.is_file():
        pages = json.loads(report.read_text(encoding="utf-8")).get("commit_paths") or []
        written += [repo / p for p in pages if (repo / p).is_file()]
    return {
        "names": names,
        "transcripts": len(logs),
        "left_out": sorted(f for f in scope_files if path_bounds.from_refused_sender(repo, f)),
        "still_given": sorted(f for f in given | ordered if path_bounds.from_refused_sender(repo, f)),
        "opened_outside_list": outside,
        "name_hits": _name_hits([*logs, *written], names) if names else [],
    }
