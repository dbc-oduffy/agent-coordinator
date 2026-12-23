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
    out: dict[str, str] = {}
    key: str | None = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = _KEY.match(line)
        if match and not line[0].isspace():
            key = match.group(1)
            out[key] = match.group(2).strip()
        elif key is not None:
            out[key] += " " + line.strip()
    return out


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


# ---- Phase 1: detect current state -------------------------------------------------------


def _docs_watermark(repo: Path) -> str | None:
    """Full sha of the newest HEAD-reachable commit whose subject starts `docs maintenance`, else None."""
    prefix = "docs maintenance"
    # --grep's `^` also matches body lines, so the subject is re-checked here.
    log = _git(repo, "log", f"--grep=^{prefix}", "--format=%H %s")
    for line in (log or "").splitlines():
        sha, _, subject = line.partition(" ")
        if subject.startswith(prefix):
            return sha
    return None


def phase_detect(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    counts: dict[str, int] = {}
    for plan in _plan_files(repo):
        text = _read(plan)
        status = scalar(parse_frontmatter(text).get("status")) or "(none)"
        counts[status] = counts.get(status, 0) + 1
        if status in _IN_FLIGHT - {"executing"} and _CHECKED.search(text) and not _UNCHECKED.search(text):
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


def phase_plans(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    skipped = 0
    undated: list[str] = []
    stale: list[str] = []
    for plan in _plan_files(repo):
        text = _read(plan)
        fm = parse_frontmatter(text)
        status = scalar(fm.get("status"))
        rel = _rel(repo, plan)
        if status == "executing":
            skipped += 1
        elif status in _TERMINAL_DONE and not any(scalar(fm.get(k)) for k in _COMPLETION_KEYS):
            undated.append(rel)
        elif status in _IN_FLIGHT and _age_days(plan) > PLAN_PRUNE_AGE_DAYS and not _CHECKED.search(text):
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


def phase_claude_md(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    name = next((n for n in ("AGENTS.md", "CLAUDE.md") if (repo / n).is_file()), None)
    if name is None:
        report.action("no-claude-md", phase="7", detail="no AGENTS.md or CLAUDE.md: skipped")
        return
    last = (_git(repo, "log", "-1", "--format=%H", "--", name) or "").strip()
    if not last:
        report.action("claude-md-untracked", phase="7", detail=f"{name} has no commit history: skipped")
        return
    changed = (_git(repo, "diff", "--name-only", f"{last}..HEAD") or "").splitlines()
    manifests = [p for p in changed if Path(p).name in _MANIFESTS or p.endswith(".uproject")]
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


def phase_handoffs(repo: Path, report: Report, _opts: argparse.Namespace) -> None:
    handoffs = _live_handoffs(repo)
    if not handoffs:
        report.action("no-handoffs", phase="8", detail="no handoff files: skipped")
    # Handoffs live under month shards (state/handoffs/YYYY-MM/), so a name maps to its real path;
    # a bare `state/handoffs/<name>` names no file.
    live_paths = {p.name: _rel(repo, p) for p in handoffs}
    for succ in handoffs:
        text = _read(succ)
        fm = parse_frontmatter(text)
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
            if parse_frontmatter(_read(repo / pred_path)).get("deployment_state") in _TERMINAL_DEPLOYMENT:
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
        heading = next((ln[2:].strip() for ln in _read(path).splitlines() if ln.startswith("# ")), "")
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


def _reference_blob(repo: Path, memory: Path) -> str:
    parts = [_read(p) for p in _live_handoffs(repo)]
    tasks = repo / "tasks"
    if tasks.is_dir():
        parts += [_read(p) for p in tasks.rglob("*.md")]
    parts.append(_read(memory / "MEMORY.md"))
    return "\n".join(parts)


# The active-reference check's scope (delete-safety guard 3): docs, archive, tasks, plugin
# sources and test trees, cited by basename. `state/` and `scratch/` are runtime records, not
# citers; a dot-dir is tooling.
_REF_SUFFIXES = {".md", ".py", ".js", ".mjs", ".yaml", ".yml", ".json", ".toml", ".txt"}
_REF_SKIP_DIRS = {"state", "scratch", "node_modules"}


def _cited_elsewhere(repo: Path, candidates: dict[str, Path]) -> set[str]:
    """Basenames in `candidates` that some file other than the candidate itself names.

    Scan each file once and compare candidate lengths only at possible endings.
    """
    hits: set[str] = set()
    if not candidates:
        return hits
    own = {path.resolve() for path in candidates.values()}
    lengths_by_tail: dict[str, set[int]] = {}
    other_names: set[str] = set()
    for name in candidates:
        if name.endswith(".md") and len(name) > 3:
            lengths_by_tail.setdefault(name[-4], set()).add(len(name))
        else:
            other_names.add(name)
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in _REF_SKIP_DIRS]
        for name in files:
            path = Path(root) / name
            if path.suffix not in _REF_SUFFIXES:
                continue
            own_name = name if name in candidates and path.resolve() in own else None
            text = _read(path)
            hits.update(base for base in other_names - hits if base != own_name and base in text)
            dot = text.find(".md")
            while dot >= 0:
                end = dot + 3
                if dot:
                    for length in lengths_by_tail.get(text[dot - 1], ()):
                        if length <= end:
                            base = text[end - length : end]
                            if base != own_name and base in candidates:
                                hits.add(base)
                dot = text.find(".md", end)
            if len(hits) == len(candidates):
                return hits
    return hits


_TASK_DIR_REF = re.compile(r"tasks/([\w.-]+)")


def _cited_task_dirs(repo: Path) -> set[str]:
    """Names of `tasks/<name>` dirs cited by a live handoff or by a file outside that dir."""
    cited = {m.rstrip(".") for p in _live_handoffs(repo) for m in _TASK_DIR_REF.findall(_read(p))}
    tasks = repo / "tasks"
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in _REF_SKIP_DIRS]
        base = Path(root)
        own = base.relative_to(tasks).parts[0] if tasks in base.parents else None
        for name in files:
            if Path(name).suffix in _REF_SUFFIXES:
                found = {m.rstrip(".") for m in _TASK_DIR_REF.findall(_read(base / name))}
                cited |= found - {own}
    return cited


def _prune_plans(repo: Path, report: Report, blob: str) -> None:
    tally = _Tally(report, "plans")
    specs = repo / "archive" / "specs"
    archived = {p.name for p in specs.rglob("*.md")} if specs.is_dir() else set()
    candidates: dict[str, tuple[Path, str]] = {}
    for plan in _plan_files(repo):
        status = scalar(parse_frontmatter(_read(plan)).get("status"))
        counterpart = plan.name in archived
        if status in _TERMINAL_DONE and not counterpart:
            tally.do_keep("ripe-unharvested")
        elif status not in _ABANDONED | _TERMINAL_DONE:
            tally.do_keep("in-flight-or-unrecognised")
        elif _age_days(plan) <= PLAN_PRUNE_AGE_DAYS:
            tally.do_keep("younger-than-floor")
        elif plan.name in blob:
            tally.do_keep("referenced")
        else:
            candidates[plan.name] = (plan, "archive-counterpart" if counterpart else f"status-{status}")
    cited = _cited_elsewhere(repo, {name: plan for name, (plan, _) in candidates.items()})
    for name, (plan, reason) in candidates.items():
        if name in cited:
            tally.do_keep("referenced")
        else:
            tally.do_prune(_rel(repo, plan), reason)
    tally.close()


def _ancestry_names(repo: Path) -> set[str]:
    names: set[str] = set()
    for plan in _plan_files(repo):
        names |= _name_tokens(parse_frontmatter(_read(plan)).get("predecessor_handoff"))
    for path in _live_handoffs(repo):
        fm = parse_frontmatter(_read(path))
        for key in ("predecessor", "additional_predecessors", "forked_from", "continued_into"):
            names |= _name_tokens(fm.get(key))
    return names


def _blocked_by_tokens(repo: Path) -> set[str] | None:
    """Every identifier a live handoff lists in `blocked_by:`; None when a handoff is unreadable."""
    tokens: set[str] = set()
    for path in _live_handoffs(repo):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        tokens |= set(re.findall(r"[\w][\w.\-]*", parse_frontmatter(text).get("blocked_by", "")))
    return tokens


def _prune_archived_handoffs(repo: Path, report: Report, blob: str) -> None:
    tally = _Tally(report, "archived-handoffs")
    archive = repo / "archive" / "handoffs"
    files = sorted(archive.glob("*.md")) + sorted(archive.glob("*/*.md")) if archive.is_dir() else []
    files.sort(key=lambda p: p.name, reverse=True)
    basename_counts = Counter(path.name for path in files)
    ancestry = _ancestry_names(repo)
    blocked = _blocked_by_tokens(repo)
    candidates: dict[str, Path] = {}
    for rank, path in enumerate(files):
        fm = parse_frontmatter(_read(path))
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
        elif path.name in blob:
            tally.do_keep("referenced")
        else:
            candidates[path.name] = path
    cited = _cited_elsewhere(repo, candidates)
    for name, path in candidates.items():
        if name in cited:
            tally.do_keep("referenced")
        else:
            tally.do_prune(_rel(repo, path), "consumed-unreferenced")
    tally.close()


def _merged_state(repo: Path, name: str) -> str:
    """merged | unmerged | unidentified for the branch a task dir is named after."""
    branches = (_git(repo, "branch", "--format=%(refname:short)") or "").split()
    match = [b for b in branches if b == name or b.endswith("/" + name)]
    if not match:
        return "unidentified"
    merged = set((_git(repo, "branch", "--merged", "HEAD", "--format=%(refname:short)") or "").split())
    return "merged" if all(b in merged for b in match) else "unmerged"


def _prune_task_dirs(repo: Path, report: Report, blob: str) -> None:
    tally = _Tally(report, "task-dirs")
    ambiguous: list[dict[str, object]] = []
    tasks = repo / "tasks"
    cited = _cited_task_dirs(repo) if tasks.is_dir() else set()
    for d in sorted(p for p in tasks.iterdir() if p.is_dir()) if tasks.is_dir() else []:
        rel = _rel(repo, d)
        if _UUID.match(d.name) or d.name == "plans":
            tally.do_keep("managed-namespace")
            continue
        todo = _read(d / "todo.md") if (d / "todo.md").is_file() else None
        lessons = _read(d / "lessons.md") if (d / "lessons.md").is_file() else ""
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


def _prune_cross_repo(repo: Path, report: Report) -> None:
    tally = _Tally(report, "cross-repo-archive")
    archive = repo / "cross-repo" / "archive"
    for memo in sorted(archive.glob("*.md")) if archive.is_dir() else []:
        status = scalar(parse_frontmatter(_read(memo)).get("status"))
        if status != "actioned":
            tally.do_keep("not-actioned")
        elif _age_days(memo) <= ARCHIVE_MEMO_AGE_DAYS:
            tally.do_keep("within-distill-window")
        else:
            tally.do_prune(_rel(repo, memo), "actioned-over-90d")
    tally.close()


def phase_prune(repo: Path, report: Report, opts: argparse.Namespace) -> None:
    blob = _reference_blob(repo, _memory_dir(repo, opts.memory_dir))
    _prune_plans(repo, report, blob)
    _prune_archived_handoffs(repo, report, blob)
    _prune_task_dirs(repo, report, blob)
    _prune_cross_repo(repo, report)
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
        for phase in selected:
            phase(repo, report, args)

    return run_step(f"update-docs-bookkeeping:{args.phase}", body, cap_chars=STDOUT_CAP_CHARS, repo_root=repo)


if __name__ == "__main__":
    sys.exit(main())
