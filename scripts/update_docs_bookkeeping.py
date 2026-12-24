"""Script-run /update-docs phases 1-2b, 3, 4, 7, 8 and the 8b prune inventory.

One subcommand per phase (`detect`, `indexes`, `readme`, `plans`, `memory`, `claude-md`,
`handoffs`, `prune`, or `all`), each emitting the shared report on stdout (see
doc_bookkeeping_contract). The script only reads: it never writes, archives, `git rm`s or
commits, so every move stays an EM-scope step. `actions` hold deterministic findings; the
`judgment_needed` rows are the cases the rules cannot settle. Stdlib only.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from doc_bookkeeping_contract import Report, resolve_repo_root, run_step  # noqa: E402
from output_tree_layout import iter_tree_entries  # noqa: E402

STDOUT_CAP_CHARS = 16_000  # past this the report spills to a file behind a truncation envelope
PLAN_PRUNE_AGE_DAYS = 14
ARCHIVE_MEMO_AGE_DAYS = 90
ARCHIVED_HANDOFFS_KEPT = 10
MEMORY_INDEX_LINE_CAP = 200
SAMPLE_CAP = 25

_ABANDONED = {"superseded", "closed", "abandoned", "cancelled"}
_TERMINAL_DONE = {"implemented", "shipped", "complete", "completed", "done"}
_IN_FLIGHT = {"draft", "in-progress", "in_progress", "reviewed", "executing"}
_BODY_STATUSES = _IN_FLIGHT - {"executing"}  # the only plans whose checkboxes any phase tests
_PLAN_HEAD_BYTES = 16384
# Cutting at or past the line that ends the parse gives the whole file's frontmatter; the line
# ending must be inside the head, else `---` may be the start of a longer line.
_CLOSING_LINE = re.compile(rb"\n---[ \t]*[\r\n]")
_WALK_WORKERS = min(8, os.cpu_count() or 1)
_WALK_BATCH = 256
_ROADMAP_KINDS = {"roadmap-baton", "spinoff-roadmap"}
_SOURCE_DIRS = ("src", "Source", "lib", "app", "packages")
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "Intermediate", "Binaries"}
_MANIFESTS = {
    "package.json", "pyproject.toml", "Cargo.toml", "go.mod", "Makefile", "CMakeLists.txt",
    "requirements.txt", "build.gradle", "pom.xml",
}
_KEY = re.compile(r"^([A-Za-z_][\w-]*):\s*(.*)$")
_MD_NAME = re.compile(r"[\w][\w.\-]*\.md")
_BACKTICK = re.compile(r"`([^`\s]+)`")
# A path claim is a relative multi-segment path or a trailing-slash directory; routes (`/health`),
# decorators, calls and bare basenames (locatable anywhere) are not claims.
_PATH_CLAIM = re.compile(r"^[\w.\-]+(?:/[\w.\-]+)+$")
_LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_TERMINAL_DEPLOYMENT = frozenset({"shipped", "continued", "closed"})
_CONTINUING = re.compile(r"Continuing from\s*\[?([\w][\w.\-]*\.md)")
_CHECKED = re.compile(r"^\s*[-*]\s+\[[xX]\]", re.M)
_UNCHECKED = re.compile(r"^\s*[-*]\s+\[ \]", re.M)
_COMPLETION_KEYS = ("completed", "completed_at", "implemented", "implemented_at", "closed", "shipped")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _rel(repo: Path, path: Path) -> str:
    return path.relative_to(repo).as_posix()


def parse_frontmatter(text: str) -> dict[str, str]:
    """Top-level frontmatter keys to raw values; continuation and list lines fold into the key."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, list[str]] = {}
    parts: list[str] | None = None
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        match = _KEY.match(line)  # anchored on a letter or `_`, so an indented line never matches
        if match:
            parts = out[match.group(1)] = [match.group(2).strip()]
        elif parts is not None:
            parts.append(stripped)
    return {key: " ".join(values) for key, values in out.items()}


def scalar(value: str | None) -> str:
    """A frontmatter scalar without quotes or a trailing comment."""
    if not value:
        return ""
    value = value.strip()
    if value[:1] in "'\"":
        return value.strip("'\"")
    return re.sub(r"\s+#.*$", "", value).strip()


def _git(repo: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def _age_days(path: Path) -> float:
    return (time.time() - path.stat().st_mtime) / 86400


def _plan_files(repo: Path) -> list[Path]:
    root = repo / "docs" / "plans"
    if not root.is_dir():
        return []
    # A name carrying a second ".md." is a sidecar (x.md.<kind>.md), never a plan.
    return sorted(p for p in root.rglob("*.md") if ".md." not in p.name)


def _live_handoffs(repo: Path) -> list[Path]:
    return iter_tree_entries(repo, "state/handoffs", "*.md")


def _memory_dir(repo: Path, override: str | None) -> Path:
    if override:
        return Path(override)
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(repo)) / "memory"


# ---- Per-run reads -----------------------------------------------------------------------


def _decode(data: bytes, errors: str = "replace") -> str:
    """Bytes as `_read` returns them: UTF-8 with universal newlines."""
    return data.decode("utf-8", errors).replace("\r\n", "\n").replace("\r", "\n")


class _Corpus:
    """One `main()` call's reads: the plan and handoff lists, and what was read from each file.

    Never keep one past its call: a later call must see changed files.
    """

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self._plan_list: list[Path] | None = None
        self._handoff_list: list[Path] | None = None
        self._plans: dict[Path, tuple[dict[str, str], str | None]] = {}
        self._frontmatter: dict[Path, dict[str, str]] = {}
        self.texts: dict[Path, str] = {}
        self._undecodable: set[Path] = set()

    def plans(self) -> list[Path]:
        if self._plan_list is None:
            self._plan_list = _plan_files(self.repo)
        return self._plan_list

    def handoffs(self) -> list[Path]:
        if self._handoff_list is None:
            self._handoff_list = _live_handoffs(self.repo)
        return self._handoff_list

    def plan(self, path: Path, body: bool = False) -> tuple[dict[str, str], str | None]:
        """A plan's frontmatter, plus its full text when `body` and its status is in _BODY_STATUSES."""
        known = self._plans.get(path)
        if known is not None and not (body and known[1] is None and scalar(known[0].get("status")) in _BODY_STATUSES):
            return known
        text = None
        try:
            with open(path, "rb") as handle:
                data = handle.read(_PLAN_HEAD_BYTES)
                whole = len(data) < _PLAN_HEAD_BYTES
                closing = None if whole else _CLOSING_LINE.search(data)
                if closing is None and not whole:
                    data += handle.read()
                    whole = True
                fm = parse_frontmatter(_decode(data if closing is None else data[: closing.end()]))
                if body and scalar(fm.get("status")) in _BODY_STATUSES:
                    if not whole:
                        data += handle.read()
                    text = _decode(data)
        except OSError:
            fm = {}
        self._plans[path] = (fm, text)
        return fm, text

    def text(self, path: Path) -> str:
        """`_read(path)`, read once."""
        text = self.texts.get(path)
        if text is None:
            try:
                data = path.read_bytes()
            except OSError:
                data = b""
                self._undecodable.add(path)
            try:
                text = _decode(data, "strict")
            except UnicodeDecodeError:
                self._undecodable.add(path)
                text = _decode(data)
            self.texts[path] = text
        return text

    def frontmatter(self, path: Path) -> dict[str, str]:
        fm = self._frontmatter.get(path)
        if fm is None:
            fm = self._frontmatter[path] = parse_frontmatter(self.text(path))
        return fm

    def is_utf8(self, path: Path) -> bool:
        """False when the file could not be read or is not valid UTF-8."""
        self.text(path)
        return path not in self._undecodable


def _corpus(repo: Path, opts: argparse.Namespace | None) -> _Corpus:
    return getattr(opts, "corpus", None) or _Corpus(repo)


# ---- Phase 1: detect current state -------------------------------------------------------


def _docs_watermark(repo: Path) -> str | None:
    """Full sha of the newest HEAD-reachable commit whose subject starts `docs maintenance`, else None."""
    prefix = "docs maintenance"
    # --grep's `^` also matches body lines, so the subject is re-checked here.
    try:
        proc = subprocess.Popen(
            ["git", "-C", str(repo), "log", f"--grep=^{prefix}", "--format=%H %s"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # an unread stderr pipe can block git
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        return None
    try:
        for line in proc.stdout:
            sha, _, subject = line.rstrip("\n").partition(" ")
            if subject.startswith(prefix):
                return sha
        return None
    finally:
        proc.stdout.close()
        proc.kill()  # no-op once git has exited; stops the history search otherwise
        proc.wait()


def phase_detect(repo: Path, report: Report, opts: argparse.Namespace) -> None:
    corpus = _corpus(repo, opts)
    counts: dict[str, int] = {}
    for plan in corpus.plans():
        fm, text = corpus.plan(plan, body=True)
        status = scalar(fm.get("status")) or "(none)"
        counts[status] = counts.get(status, 0) + 1
        if status in _BODY_STATUSES and text is not None and _CHECKED.search(text) and not _UNCHECKED.search(text):
            report.judge(
                _rel(repo, plan),
                "every checklist item is checked but status is still in-flight: is it done?",
                phase="1",
                status=status,
            )
    report.action("plan-status-counts", "docs/plans", phase="1", counts=counts)
    tasks = repo / "tasks"
    todos = sorted(tasks.glob("*/todo.md")) if tasks.is_dir() else []
    report.action("task-todo-count", "tasks", phase="1", count=len(todos))
    log = _git(repo, "log", "--oneline", "-15")
    if log is not None:
        report.action("recent-commits", phase="1", commits=log.strip().splitlines())
    report.action("docs-watermark", phase="1", commit=_docs_watermark(repo))
    unpushed = _git(repo, "rev-list", "--count", "@{u}..HEAD")
    if unpushed is not None:
        report.action("unpushed-commits", phase="1", count=int(unpushed.strip() or 0))


# ---- Phase 2: source indexes -------------------------------------------------------------


def _undocumented_dirs(repo: Path, source_dirs: list[Path], root_text: str) -> Iterator[Path]:
    """Yield each file-bearing source directory that no index names.

    DIRECTORY.md is a per-directory catalog: a large module is documented by naming its
    directory, not each of its files, so the unit is the directory. A directory counts as named
    when the index carries its repo-relative path, its `name/`, or one of its files; a nested
    DIRECTORY.md at or above it (a module's own sub-index) counts as index text for it.
    """
    for root in source_dirs:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
            if not filenames:
                continue
            here = Path(dirpath)
            nested = [
                _read(a / "DIRECTORY.md")
                for a in (here, *here.parents)
                if a != repo and a.is_relative_to(repo) and (a / "DIRECTORY.md").is_file()
            ]
            text = "\n".join([root_text, *nested])
            rel = _rel(repo, here)
            if rel in text or f"{here.name}/" in text or any(f in text for f in filenames):
                continue
            yield here


def phase_indexes(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    index = next((p for p in (repo / "DIRECTORY.md", repo / "docs" / "DIRECTORY.md") if p.is_file()), None)
    source_dirs = [repo / d for d in _SOURCE_DIRS if (repo / d).is_dir()]
    if index is None:
        if source_dirs:
            report.judge(
                "DIRECTORY.md",
                "no source index exists: scaffold one (per-directory catalog needs one-line purposes)",
                phase="2",
                source_dirs=[d.name for d in source_dirs],
            )
        else:
            report.action("no-source-dirs", phase="2", detail="no DIRECTORY.md and no conventional source dir: skipped")
        return
    text = _read(index)
    missing: set[str] = set()
    for line in text.splitlines():
        # A row names nested dirs relative to dirs it already named (`docs/` ... `plans/` ... `wiki/`
        # ... `marketplace/`), so each token also resolves under every dir resolved earlier in the row.
        bases = [index.parent, repo]
        for token in _BACKTICK.findall(line):
            clean = token.removeprefix("./").rstrip("/")
            is_dir_claim = token.endswith("/") and re.fullmatch(r"[\w.\-]+", clean) is not None
            if not (_PATH_CLAIM.match(clean) or is_dir_claim) or clean.startswith("http") or "YYYY" in clean:
                continue
            hit = next((b / clean for b in bases if (b / clean).exists()), None)
            if hit is None:
                missing.add(token)
            elif hit.is_dir():
                bases.append(hit)
    # A gitignored entry documents a local artifact that is legitimately absent on a fresh box.
    dead = sorted(t for t in missing if _git(repo, "check-ignore", "-q", t.removeprefix("./")) is None)
    undocumented = [_rel(repo, d) for d in _undocumented_dirs(repo, source_dirs, text)]
    report.action(
        "directory-md-drift",
        _rel(repo, index),
        phase="2",
        dead_entries=len(dead),
        undocumented_dirs=len(undocumented),
        dead_sample=dead[:SAMPLE_CAP],
        undocumented_sample=undocumented[:SAMPLE_CAP],
    )
    if dead or undocumented:
        report.judge(
            _rel(repo, index),
            "index has dead entries or undocumented directories: add/remove entries, refresh counts and timestamp",
            phase="2",
        )


# ---- Phase 2b: docs/README.md ------------------------------------------------------------


def phase_readme(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    docs = repo / "docs"
    readme = docs / "README.md"
    if not docs.is_dir():
        report.action("no-docs-dir", phase="2b", detail="no docs/: skipped")
        return
    if not readme.is_file():
        report.judge("docs/README.md", "missing: create it with the Phase 2b sections", phase="2b")
        return
    text = _read(readme)
    wiki = docs / "wiki"
    unindexed = []
    if wiki.is_dir():
        for page in sorted(wiki.rglob("*.md")):
            rel = page.relative_to(docs).as_posix()
            if page.name == "README.md" and page.parent != wiki:
                rel = page.parent.relative_to(docs).as_posix()
                if rel in text or page.parent.name in text:
                    continue
            elif rel in text or page.name in text:
                continue
            unindexed.append(rel)
    dead = [
        link
        for link in sorted(set(_LINK.findall(text)))
        if not link.startswith(("http", "mailto:", "/")) and not (readme.parent / link).exists()
    ]
    footer = re.search(r"Last updated:\s*(\d{4}-\d{2}-\d{2})", text)
    report.action(
        "readme-drift",
        "docs/README.md",
        phase="2b",
        unindexed=len(unindexed),
        dead_links=dead,
        footer=footer.group(1) if footer else None,
        unindexed_sample=unindexed[:SAMPLE_CAP],
    )
    if unindexed:
        report.judge(
            "docs/README.md",
            "wiki pages missing from the index: the Topic column is a hand-written summary per entry",
            phase="2b",
            count=len(unindexed),
        )


# ---- Phase 3: plan-doc status markers ----------------------------------------------------


def phase_plans(repo: Path, report: Report, opts: argparse.Namespace) -> None:
    corpus = _corpus(repo, opts)
    skipped = 0
    undated: list[str] = []
    stale: list[str] = []
    for plan in corpus.plans():
        fm, text = corpus.plan(plan, body=True)
        status = scalar(fm.get("status"))
        rel = _rel(repo, plan)
        if status == "executing":
            skipped += 1
        elif status in _TERMINAL_DONE and not any(scalar(fm.get(k)) for k in _COMPLETION_KEYS):
            undated.append(rel)
        elif status in _IN_FLIGHT and _age_days(plan) > PLAN_PRUNE_AGE_DAYS and not _CHECKED.search(text or ""):
            stale.append(rel)
    report.action("skipped-executing", phase="3", count=skipped)
    for subject, rows, question in (
        ("plans:undated-terminal", undated, "terminal status carries no completion date: stamp one?"),
        ("plans:stale-in-flight", stale, f"in-flight over {PLAN_PRUNE_AGE_DAYS} days with no progress marks: stale or done in code?"),
    ):
        if rows:
            report.judge(subject, question, phase="3", count=len(rows), sample=rows[:SAMPLE_CAP])


# ---- Phase 4: memory pointer index -------------------------------------------------------


def phase_memory(repo: Path, report: Report, opts: argparse.Namespace) -> None:
    mem = _memory_dir(repo, opts.memory_dir)
    index = mem / "MEMORY.md"
    if not index.is_file():
        report.action("no-memory-index", phase="4", detail="no MEMORY.md for this repo: skipped")
        return
    text = _read(index)
    lines = text.splitlines()
    linked = set(re.findall(r"\]\(([^)\s#]+\.md)\)", text))
    dead = sorted(name for name in linked if not (mem / name).is_file())
    unindexed = sorted(
        p.name for p in mem.glob("*.md") if p.name != "MEMORY.md" and p.name not in linked
    )
    long_lines = [i + 1 for i, line in enumerate(lines) if len(line) > 200]
    report.action(
        "memory-index-check",
        phase="4",
        lines=len(lines),
        dead_pointers=dead,
        unindexed_files=unindexed,
        long_lines=long_lines[:SAMPLE_CAP],
    )
    if len(lines) > MEMORY_INDEX_LINE_CAP:
        report.judge(
            "MEMORY.md",
            f"index has {len(lines)} lines, over the {MEMORY_INDEX_LINE_CAP}-line cap: which pointers to drop?",
            phase="4",
        )
    if dead or unindexed:
        report.judge("MEMORY.md", "dead pointers or unindexed memory files: curate the index", phase="4")


# ---- Phase 7: AGENTS.md (CLAUDE.md fallback) ------------------------------------------------------------------


def _top_dirs(repo: Path, ref: str) -> set[str]:
    out = _git(repo, "ls-tree", "-d", "--name-only", ref)
    return {line for line in (out or "").splitlines() if line}


def _is_manifest(path: str) -> bool:
    return Path(path).name in _MANIFESTS or path.endswith(".uproject")


def _changed_manifests(repo: Path, since: str) -> list[str]:
    """Build manifests in `git diff --name-only since..HEAD`, skipping rename detection when it cannot matter."""
    status = _git(repo, "diff", "--no-renames", "--name-status", f"{since}..HEAD") or ""
    rows = [line.split("\t", 1) for line in status.splitlines() if "\t" in line]
    # Rename detection only ever drops a deleted name from the list.
    if any(code.startswith("D") and _is_manifest(path) for code, path in rows):
        changed = (_git(repo, "diff", "--name-only", f"{since}..HEAD") or "").splitlines()
    else:
        changed = [path for _, path in rows]
    return [p for p in changed if _is_manifest(p)]


def phase_claude_md(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    name = next((n for n in ("AGENTS.md", "CLAUDE.md") if (repo / n).is_file()), None)
    if name is None:
        report.action("no-claude-md", phase="7", detail="no AGENTS.md or CLAUDE.md: skipped")
        return
    last = (_git(repo, "log", "-1", "--format=%H", "--", name) or "").strip()
    if not last:
        report.action("claude-md-untracked", phase="7", detail=f"{name} has no commit history: skipped")
        return
    manifests = _changed_manifests(repo, last)
    then, now = _top_dirs(repo, last), _top_dirs(repo, "HEAD")
    added, removed = sorted(now - then), sorted(then - now)
    if not (manifests or added or removed):
        report.action("no-architecture-change", name, phase="7", detail="no architecture change detected")
        return
    report.judge(
        name,
        f"build manifests or top-level directories changed since {name} last changed: does it need an edit?",
        phase="7",
        manifests=manifests[:SAMPLE_CAP],
        dirs_added=added,
        dirs_removed=removed,
    )


# ---- Phase 8: handoff archival -----------------------------------------------------------


def _name_tokens(value: str | None) -> set[str]:
    return set(_MD_NAME.findall(value or ""))


def phase_handoffs(repo: Path, report: Report, opts: argparse.Namespace) -> None:
    corpus = _corpus(repo, opts)
    handoffs = corpus.handoffs()
    if not handoffs:
        report.action("no-handoffs", phase="8", detail="no handoff files: skipped")
    # Handoffs live under month shards (state/handoffs/YYYY-MM/), so a name maps to its real path;
    # a bare `state/handoffs/<name>` names no file.
    live_paths = {p.name: _rel(repo, p) for p in handoffs}
    for succ in handoffs:
        text = corpus.text(succ)
        fm = corpus.frontmatter(succ)
        preds = _name_tokens(fm.get("predecessor")) | _name_tokens(fm.get("additional_predecessors"))
        preds |= set(_CONTINUING.findall(text))
        for pred in sorted(preds & live_paths.keys() - {succ.name}):
            pred_path = live_paths[pred]
            if pred > succ.name:
                report.judge(
                    pred_path,
                    "named predecessor is newer than its successor: adjacency, not ancestry; archive?",
                    phase="8",
                    successor=succ.name,
                )
                continue
            # A terminal predecessor is already dispositioned; sweep-terminal-handoffs moves it.
            # Stamping it shipped would overwrite its real terminal state.
            if corpus.frontmatter(repo / pred_path).get("deployment_state") in _TERMINAL_DEPLOYMENT:
                continue
            report.action(
                "archive-predecessor",
                pred_path,
                phase="8",
                successor=succ.name,
                op="housekeeping.cycle",
                # The op's own shape: the transition leg takes the predecessor; `cycle` derives the
                # exclusion from that target, and close=False/cap=1 keep it to this one succession.
                params={
                    "close": False,
                    "cap": 1,
                    "transition": {
                        "handoff_path": pred_path,
                        "mode": "stamp_shipped",
                        "successor_path": live_paths[succ.name],
                    },
                },
            )
    remaining = []
    for path in handoffs:
        heading = next((ln[2:].strip() for ln in corpus.text(path).splitlines() if ln.startswith("# ")), "")
        remaining.append({"path": _rel(repo, path), "age_days": int(_age_days(path)), "heading": heading})
    if remaining:
        report.action("remaining-handoffs", "state/handoffs", phase="8", count=len(remaining), handoffs=remaining[:SAMPLE_CAP])
    gitignore = {ln.strip() for ln in _read(repo / ".gitignore").splitlines()}
    if gitignore & {"tasks", "tasks/", "/tasks", "/tasks/"}:
        report.action("gitignore-tasks", ".gitignore", phase="8", detail="tasks/ is ignored: active handoffs must be tracked")


# ---- Phase 8b: artifact prune inventory --------------------------------------------------


class _Tally:
    """PRUNE rows are listed; KEEP rows are counted by reason so a large corpus stays one line."""

    def __init__(self, report: Report, klass: str) -> None:
        self.report, self.klass = report, klass
        self.prune = 0
        self.keep: dict[str, int] = {}

    def do_prune(self, path: str, reason: str) -> None:
        self.prune += 1
        self.report.action("prune", path, phase="8b", klass=self.klass, reason=reason)

    def do_keep(self, reason: str) -> None:
        self.keep[reason] = self.keep.get(reason, 0) + 1

    def close(self) -> None:
        self.report.action("prune-summary", phase="8b", klass=self.klass, prune=self.prune, keep=self.keep)


def _reference_blob(corpus: _Corpus, memory: Path) -> str:
    parts = [corpus.text(p) for p in corpus.handoffs()]
    tasks = corpus.repo / "tasks"
    if tasks.is_dir():
        parts += [corpus.text(p) for p in tasks.rglob("*.md")]
    parts.append(corpus.text(memory / "MEMORY.md"))
    return "\n".join(parts)


# The active-reference check's scope (delete-safety guard 3): docs, archive, tasks, plugin
# sources and test trees, cited by basename. `state/` and `scratch/` are runtime records, not
# citers; a dot-dir is tooling.
_REF_SUFFIXES = {".md", ".py", ".js", ".mjs", ".yaml", ".yml", ".json", ".toml", ".txt"}
_REF_SKIP_DIRS = {"state", "scratch", "node_modules"}


class _Names:
    """Which of a set of file basenames a text mentions.

    Compares name lengths only at possible endings, so cost does not grow with the name count.
    """

    def __init__(self, names: set[str]) -> None:
        self.names = names
        self.lengths_by_tail: dict[str, set[int]] = {}
        self.other_names: set[str] = set()
        for name in names:
            if name.endswith(".md") and len(name) > 3:
                self.lengths_by_tail.setdefault(name[-4], set()).add(len(name))
            else:
                self.other_names.add(name)

    def found(self, text: str) -> set[str]:
        hits = {name for name in self.other_names if name in text}
        dot = text.find(".md")
        while dot >= 0:
            end = dot + 3
            if dot:
                for length in self.lengths_by_tail.get(text[dot - 1], ()):
                    if length <= end:
                        base = text[end - length : end]
                        if base in self.names:
                            hits.add(base)
            dot = text.find(".md", end)
        return hits


_TASK_DIR_REF = re.compile(r"tasks/([\w.-]+)")


def _citations(
    corpus: _Corpus, plans: dict[str, Path], handoffs: dict[str, Path]
) -> tuple[set[str], set[str], set[str]]:
    """One walk: the cited plan names, cited handoff names and cited `tasks/<name>` dirs.

    A plan or handoff never cites itself; a task dir is never cited from inside itself. Live
    handoffs cite task dirs although `state/` is not walked.
    """
    repo = corpus.repo
    tasks = repo / "tasks"
    want_tasks = tasks.is_dir()
    plan_hits: set[str] = set()
    handoff_hits: set[str] = set()
    task_hits: set[str] = set()
    if want_tasks:
        task_hits = {m.rstrip(".") for p in corpus.handoffs() for m in _TASK_DIR_REF.findall(corpus.text(p))}
    if not (plans or handoffs or want_tasks):
        return plan_hits, handoff_hits, task_hits
    matcher = _Names(plans.keys() | handoffs.keys())
    own_plans = {path.resolve() for path in plans.values()}
    own_handoffs = {path.resolve() for path in handoffs.values()}
    files: list[tuple[Path, str | None, str]] = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in _REF_SKIP_DIRS]
        base = Path(root)
        own_dir = base.relative_to(tasks).parts[0] if tasks in base.parents else None
        files += [(base, own_dir, name) for name in names if Path(name).suffix in _REF_SUFFIXES]

    def scan(batch: list[tuple[Path, str | None, str]]) -> tuple[set[str], set[str], set[str]]:
        in_plans: set[str] = set()
        in_handoffs: set[str] = set()
        in_tasks: set[str] = set()
        for base, own_dir, name in batch:
            path = base / name
            text = corpus.texts.get(path)
            if text is None:
                try:
                    data = path.read_bytes()
                except OSError:
                    continue
                may_name = bool(matcher.names) and (bool(matcher.other_names) or b".md" in data)
                if not (may_name or (want_tasks and b"tasks/" in data)):
                    continue
                text = _decode(data)
            found = matcher.found(text)
            if found:
                own = path.resolve() if name in found else None
                in_plans.update(n for n in found if n in plans and not (n == name and own in own_plans))
                in_handoffs.update(n for n in found if n in handoffs and not (n == name and own in own_handoffs))
            if want_tasks:
                in_tasks.update({m.rstrip(".") for m in _TASK_DIR_REF.findall(text)} - {own_dir})
        return in_plans, in_handoffs, in_tasks

    batches = [files[i : i + _WALK_BATCH] for i in range(0, len(files), _WALK_BATCH)]
    with ThreadPoolExecutor(max_workers=_WALK_WORKERS) as pool:
        for in_plans, in_handoffs, in_tasks in pool.map(scan, batches):
            plan_hits |= in_plans
            handoff_hits |= in_handoffs
            task_hits |= in_tasks
    return plan_hits, handoff_hits, task_hits


def _select_plans(corpus: _Corpus, report: Report, blob: str) -> tuple[_Tally, dict[str, tuple[Path, str]]]:
    tally = _Tally(report, "plans")
    specs = corpus.repo / "archive" / "specs"
    archived = {p.name for p in specs.rglob("*.md")} if specs.is_dir() else set()
    candidates: dict[str, tuple[Path, str]] = {}
    in_blob = _Names({p.name for p in corpus.plans()}).found(blob)
    for plan in corpus.plans():
        status = scalar(corpus.plan(plan)[0].get("status"))
        counterpart = plan.name in archived
        if status in _TERMINAL_DONE and not counterpart:
            tally.do_keep("ripe-unharvested")
        elif status not in _ABANDONED | _TERMINAL_DONE:
            tally.do_keep("in-flight-or-unrecognised")
        elif _age_days(plan) <= PLAN_PRUNE_AGE_DAYS:
            tally.do_keep("younger-than-floor")
        elif plan.name in in_blob:
            tally.do_keep("referenced")
        else:
            candidates[plan.name] = (plan, "archive-counterpart" if counterpart else f"status-{status}")
    return tally, candidates


def _close_tally(repo: Path, tally: _Tally, candidates: dict[str, tuple[Path, str]], cited: set[str]) -> None:
    for name, (path, reason) in candidates.items():
        if name in cited:
            tally.do_keep("referenced")
        else:
            tally.do_prune(_rel(repo, path), reason)
    tally.close()


def _ancestry_names(corpus: _Corpus) -> set[str]:
    names: set[str] = set()
    for plan in corpus.plans():
        names |= _name_tokens(corpus.plan(plan)[0].get("predecessor_handoff"))
    for path in corpus.handoffs():
        fm = corpus.frontmatter(path)
        for key in ("predecessor", "additional_predecessors", "forked_from", "continued_into"):
            names |= _name_tokens(fm.get(key))
    return names


def _blocked_by_tokens(corpus: _Corpus) -> set[str] | None:
    """Every identifier a live handoff lists in `blocked_by:`; None when a handoff is unreadable."""
    tokens: set[str] = set()
    for path in corpus.handoffs():
        if not corpus.is_utf8(path):
            return None
        tokens |= set(re.findall(r"[\w][\w.\-]*", corpus.frontmatter(path).get("blocked_by", "")))
    return tokens


def _select_archived_handoffs(
    corpus: _Corpus, report: Report, blob: str
) -> tuple[_Tally, dict[str, tuple[Path, str]]]:
    tally = _Tally(report, "archived-handoffs")
    archive = corpus.repo / "archive" / "handoffs"
    files = sorted(archive.glob("*.md")) + sorted(archive.glob("*/*.md")) if archive.is_dir() else []
    files.sort(key=lambda p: p.name, reverse=True)
    basename_counts = Counter(path.name for path in files)
    ancestry = _ancestry_names(corpus)
    blocked = _blocked_by_tokens(corpus)
    in_blob = _Names({p.name for p in files}).found(blob)
    candidates: dict[str, tuple[Path, str]] = {}
    for rank, path in enumerate(files):
        fm = corpus.frontmatter(path)
        ids = {scalar(fm.get(k)) for k in ("stub_id", "id", "handoff_id")} - {""}
        if scalar(fm.get("kind")) in _ROADMAP_KINDS:
            tally.do_keep("roadmap-stub")
        elif rank < ARCHIVED_HANDOFFS_KEPT:
            tally.do_keep("recent")
        elif path.name in ancestry:
            tally.do_keep("lineage-referenced")
        elif blocked is None or not ids:
            tally.do_keep("blocked-by-indeterminate")
        elif ids & blocked:
            tally.do_keep("blocked-by-dependents")
        elif basename_counts[path.name] > 1:
            tally.do_keep("ambiguous-basename")
        elif path.name in in_blob:
            tally.do_keep("referenced")
        else:
            candidates[path.name] = (path, "consumed-unreferenced")
    return tally, candidates


def _merged_state(repo: Path, name: str) -> str:
    """merged | unmerged | unidentified for the branch a task dir is named after."""
    branches = (_git(repo, "branch", "--format=%(refname:short)") or "").split()
    match = [b for b in branches if b == name or b.endswith("/" + name)]
    if not match:
        return "unidentified"
    merged = set((_git(repo, "branch", "--merged", "HEAD", "--format=%(refname:short)") or "").split())
    return "merged" if all(b in merged for b in match) else "unmerged"


def _prune_task_dirs(corpus: _Corpus, report: Report, blob: str, cited: set[str]) -> None:
    repo = corpus.repo
    tally = _Tally(report, "task-dirs")
    ambiguous: list[dict[str, object]] = []
    tasks = repo / "tasks"
    for d in sorted(p for p in tasks.iterdir() if p.is_dir()) if tasks.is_dir() else []:
        rel = _rel(repo, d)
        if _UUID.match(d.name) or d.name == "plans":
            tally.do_keep("managed-namespace")
            continue
        todo = corpus.text(d / "todo.md") if (d / "todo.md").is_file() else None
        lessons = corpus.text(d / "lessons.md") if (d / "lessons.md").is_file() else ""
        if todo is not None and _UNCHECKED.search(todo):
            tally.do_keep("open-items")
        elif todo is not None and _CHECKED.search(todo):
            if _UNCHECKED.search(lessons) or "unmerged" in lessons.lower():
                tally.do_keep("unmerged-lessons")
            elif _merged_state(repo, d.name) == "unmerged":
                tally.do_keep("branch-unmerged")
            elif d.name in cited:
                tally.do_keep("referenced")
            else:
                tally.do_prune(rel, "all-items-checked")
        else:
            tally.do_keep("needs-judgment")
            ambiguous.append({"path": rel, "referenced": d.name in cited or d.name in blob})
    tally.close()
    if ambiguous:
        report.judge(
            "tasks:ambiguous-dirs",
            "no all-checked todo.md: PRUNE only if nothing live references the dir and its owning plan is terminal, else KEEP",
            phase="8b",
            dirs=ambiguous,
        )


def _cross_repo_memos(repo: Path) -> list[Path]:
    archive = repo / "cross-repo" / "archive"
    return sorted(archive.glob("*.md")) if archive.is_dir() else []


def _prune_cross_repo(corpus: _Corpus, report: Report) -> None:
    repo = corpus.repo
    tally = _Tally(report, "cross-repo-archive")
    for memo in _cross_repo_memos(repo):
        status = scalar(corpus.frontmatter(memo).get("status"))
        if status != "actioned":
            tally.do_keep("not-actioned")
        elif _age_days(memo) <= ARCHIVE_MEMO_AGE_DAYS:
            tally.do_keep("within-distill-window")
        else:
            tally.do_prune(_rel(repo, memo), "actioned-over-90d")
    tally.close()


def phase_prune(repo: Path, report: Report, opts: argparse.Namespace) -> None:
    corpus = _corpus(repo, opts)
    blob = _reference_blob(corpus, _memory_dir(repo, opts.memory_dir))
    plan_tally, plans = _select_plans(corpus, report, blob)
    handoff_tally, handoffs = _select_archived_handoffs(corpus, report, blob)
    for memo in _cross_repo_memos(repo):
        corpus.text(memo)  # held, so the walk does not read it again
    cited_plans, cited_handoffs, cited_tasks = _citations(
        corpus,
        {name: path for name, (path, _) in plans.items()},
        {name: path for name, (path, _) in handoffs.items()},
    )
    _close_tally(repo, plan_tally, plans, cited_plans)
    _close_tally(repo, handoff_tally, handoffs, cited_handoffs)
    _prune_task_dirs(corpus, report, blob, cited_tasks)
    _prune_cross_repo(corpus, report)
    total = sum(a.get("prune", 0) for a in report.actions if a["kind"] == "prune-summary")
    report.action("prune-total", phase="8b", prune_count=total)


PHASES: dict[str, Callable[[Path, Report, argparse.Namespace], None]] = {
    "detect": phase_detect,
    "indexes": phase_indexes,
    "readme": phase_readme,
    "plans": phase_plans,
    "memory": phase_memory,
    "claude-md": phase_claude_md,
    "handoffs": phase_handoffs,
    "prune": phase_prune,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("phase", choices=[*PHASES, "all"])
    parser.add_argument("--repo", help="repo root; defaults to the current directory")
    parser.add_argument("--memory-dir", help="auto-memory directory; defaults to the repo's ~/.claude/projects slot")
    args = parser.parse_args(argv)
    repo = resolve_repo_root(args.repo or str(Path.cwd()))
    selected = list(PHASES.values()) if args.phase == "all" else [PHASES[args.phase]]

    def body(report: Report) -> None:
        args.corpus = _Corpus(repo)
        for phase in selected:
            phase(repo, report, args)

    return run_step(f"update-docs-bookkeeping:{args.phase}", body, cap_chars=STDOUT_CAP_CHARS, repo_root=repo)


if __name__ == "__main__":
    sys.exit(main())
