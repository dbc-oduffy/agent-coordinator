"""EM-side selector for the deep architecture survey's refresh mode.

Picks the systems whose atlas-page-described content changed, from one git diff, and the plans
behind them; writes a bounded preview of each plan under
``state/scratch/deep-architecture-survey/<run-id>/`` and, per changed system with a page, its full
reason list (``reasons/<n>.json``) and a byte copy of the page (``pages/<n>.md``); prints one
``survey-selection/1`` JSON object on stdout. The base is the later of the --since date base and the
index's ``mapped_commit``. The commit mapped goes to ``capture.json`` (``survey-capture/1``);
``--capture-only`` writes only that, for a bootstrap. Exit 0 with JSON, 2 on a usage error, a non-git
root, a failed git read, an atlas that names no system or a run dir that already holds outcomes. No
model call.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Protocol, Sequence

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_page_facts  # noqa: E402

# Script first: a model reads a bounded preview of a plan, never the whole backlog.
PREVIEW_CAP_CHARS = 10000
MAX_PLANS_PER_SYSTEM = 5
MAX_REASONS_PER_SYSTEM = 20
PLAN_BATCH_SIZE = 512
# Windows caps a command line near 32k characters.
PATHSPEC_CAP_CHARS = 20000
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
SCHEMA = "survey-selection/1"
CAPTURE_SCHEMA = "survey-capture/1"
CAPTURE_NAME = "capture.json"
# A full SHA-1 or SHA-256 commit id.
COMMIT_ID_RE = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})")
PLAN_ROOTS = ("docs/plans", "archive")
# Paths the survey does not map; equals the excluded_dirs list in commands/architecture-survey.md.
EXCLUDED_DIRS = ("state/", "cross-repo/")
ATLAS_DIR = "docs/architecture"
TSHIRT_RANK = {"XL": 5, "L": 4, "M": 3, "S": 2, "XS": 1}
UNRANKED = 0
SPINE_RE = re.compile(r"```yaml plan-tasks[^\n]*\n(.*?)\n```", re.S)
RUN_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SIZING_REF_RE = re.compile(r"""^sizing_object:[ \t]*["']?([^\s"'#]+)""", re.M)
_TSHIRT_RE = re.compile(
    r"""^estimate:[ \t]*(?:#.*)?\n(?P<i>[ \t]+)(?:.*\n(?:(?P=i).*\n|\n)*?(?P=i))??tshirt:[ \t]*["']?(?P<t>[A-Za-z]+)""",
    re.M,
)
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@ ?(.*)$")
_DEFINITION_RE = re.compile(
    r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def|class|function)\s*\*?\s+([A-Za-z_$][\w$]*)"
)
_TEST_DIRS = frozenset({"test", "tests", "__tests__"})
_TEST_FILE_RE = re.compile(r"^(test_.*|conftest\.py|.*_test\.\w+|.*\.(test|spec)\.\w+)$")
_DESCRIBED = "described"
_UNSURE = "unsure"
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _no_console() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_dir(repo_root: Path, run_id: str) -> Path:
    """The run dir survey.workflow.js reads back across step processes; deliberately in-repo, not under paths.scratch_root."""
    # external-constraint: engine-gap run 8b3057 shared scratch-and-build helper not shipped; swap this in-repo root for it, no local resolver.
    return repo_root / "state" / "scratch" / "deep-architecture-survey" / run_id


class GitError(Exception):
    """A git argv exited non-zero."""


class GitReader(Protocol):
    def __call__(self, argv: Sequence[str], *, stdin: bytes | None = None) -> bytes: ...


def subprocess_git_reader(repo_root: Path) -> GitReader:
    """Production reader: runs git against `repo_root` with an argument list, no shell."""

    def read(argv: Sequence[str], *, stdin: bytes | None = None) -> bytes:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), *argv],
            input=stdin,
            capture_output=True,
            creationflags=_no_console(),
        )
        if proc.returncode != 0:
            raise GitError(proc.stderr.decode("utf-8", "replace").strip())
        return proc.stdout

    return read


def _try(git: GitReader, *argv: str) -> str | None:
    try:
        return git(argv).decode("utf-8", "replace")
    except GitError:
        return None


def _frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    try:
        data = yaml.load(text[3:end], Loader=_YAML_LOADER)
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _index_value(atlas_dir: Path, key: str) -> str | None:
    index = atlas_dir / "systems-index.md"
    if not index.is_file():
        return None
    value = _frontmatter(index.read_text(encoding="utf-8-sig")).get(key)
    return str(value) if value else None


def default_since(atlas_dir: Path) -> str | None:
    return _index_value(atlas_dir, "last_mapped")


def default_system_dirs(repo_root: Path) -> dict:
    """System name to dirs, read from the atlas index's system table (name link, backticked root)."""
    index = repo_root / "docs" / "architecture" / "systems-index.md"
    dirs: dict = {}
    if index.is_file():
        for line in index.read_text(encoding="utf-8").splitlines():
            m = atlas_page_facts.INDEX_ROW_RE.match(line)
            if m:
                dirs[m.group(1)] = [m.group(2)]
    return dirs


def _day_start(since: str) -> str:
    """`since` at 00:00: git reads a bare date as that date at the current time of day."""
    return f"{since}T00:00:00"


def base_sha(git: GitReader, since: str) -> str:
    """The date base: the last commit before `since` began, or the empty tree.

    `since` names a day, not an hour, so that whole day is compared again. It is the base only when
    resolve_base finds no mapped commit that comes at or after it.
    """
    sha = (_try(git, "rev-list", "-1", f"--before={_day_start(since)}", "HEAD") or "").strip()
    return sha or EMPTY_TREE_SHA


def _is_ancestor(git: GitReader, older: str, newer: str) -> bool:
    """False also when either commit is unknown here."""
    return _try(git, "merge-base", "--is-ancestor", older, newer) is not None


def _usable_mapped(git: GitReader, mapped: str | None) -> str | None:
    """`mapped` lowercased when it is a full commit id that is an ancestor of HEAD, else None."""
    if not mapped or not COMMIT_ID_RE.fullmatch(mapped):
        return None
    mapped = mapped.lower()
    return mapped if _is_ancestor(git, mapped, "HEAD") else None


def resolve_base(git: GitReader, since: str, mapped: str | None,
                 ignore_mapped: bool = False) -> tuple[str, str, str, str]:
    """(base, base_source, base_reason, date base): which commit a refresh compares from.

    `mapped` is used only when ancestry shows the date base is not later; when unsure, the date wins.
    """
    dated = base_sha(git, since)

    def by_date(why: str) -> tuple[str, str, str, str]:
        return dated, "since", f"The base is the date base for {since} ({dated}) because {why}.", dated

    if ignore_mapped:
        return by_date("--ignore-mapped-commit was given")
    if not mapped:
        return by_date("the index records no mapped_commit")
    if not COMMIT_ID_RE.fullmatch(mapped):
        return by_date(f"the recorded mapped_commit {mapped!r} is not a full commit id")
    usable = _usable_mapped(git, mapped)
    if usable is None:
        return by_date(f"the recorded mapped_commit {mapped} is not an ancestor of HEAD or is unknown here")
    if dated in (EMPTY_TREE_SHA, usable) or _is_ancestor(git, dated, usable):
        reason = f"The base is the recorded mapped_commit {usable}, which the date base for {since} is not later than."
        return usable, "mapped_commit", reason, dated
    return by_date(f"the recorded mapped_commit {usable} does not come after it; "
                   "rerun with an earlier --since to compare from mapped_commit")


def _narrowed(git: GitReader, atlas_dir: Path, base: str, mapped: str | None,
              since_explicit: bool, system_dirs_explicit: bool) -> list[str]:
    """Why this selection may have skipped changes; empty when it covers the whole atlas."""
    reasons = ["--system-dirs was given"] if system_dirs_explicit else []
    if not since_explicit or base == EMPTY_TREE_SHA:
        return reasons
    since = default_since(atlas_dir)
    if since:
        limit = resolve_base(git, since, mapped)[0]
    else:
        limit = _usable_mapped(git, mapped)
    if limit is None or (base != limit and not _is_ancestor(git, base, limit)):
        reasons.append("--since gave a base later than the default one")
    return reasons


def tree_files(git: GitReader, rev: str) -> set[str]:
    out = git(("ls-tree", "-r", "-z", "--name-only", rev)).decode("utf-8", "replace")
    return {p for p in out.split("\x00") if p}


def _ancestors(path: str) -> Iterator[str]:
    parent = posixpath.dirname(path)
    while parent:
        yield parent
        parent = posixpath.dirname(parent)


def resolution_candidates(files: set[str], pages: dict) -> set[str]:
    """The part of `files` that bare-name resolution can answer from, which scans it per cited token.

    Keeps every file whose name a page cites, plus one file per directory so directories stay known.
    """
    cited = {posixpath.basename(t) for page in pages.values() for t in (*page.paths, *page.directories)}
    modules = {name for page in pages.values() for name in page.modules}
    one_per_dir = {posixpath.dirname(p): p for p in files}
    named = {p for p in files if posixpath.basename(p) in cited or atlas_page_facts.module_stem(p) in modules}
    return named | set(one_per_dir.values())


@dataclass
class FileDiff:
    """One changed file: status letter, old-side hunk ranges, hunk headers plus changed lines."""

    status: str
    content_differs: bool = True
    binary: bool = False
    hunks: list[tuple[int, int]] = field(default_factory=list)
    text: list[str] = field(default_factory=list)
    defined: dict[str, set[str]] = field(default_factory=lambda: {"+": set(), "-": set()})

    def definitions_changed(self) -> list[str]:
        """Top-level functions and classes added or removed; an edited signature is neither."""
        return sorted(self.defined["+"] ^ self.defined["-"])


def _unquote(path: str) -> str:
    if not (path.startswith('"') and path.endswith('"')):
        return path
    raw = path[1:-1].encode("utf-8").decode("unicode_escape")
    return raw.encode("latin-1").decode("utf-8", "replace")


def _header_path(rest: str) -> str:
    """The path of a `diff --git a/X b/X` header; both sides name one path without renames."""
    if rest.startswith('"'):
        return _unquote(rest[: (len(rest) - 1) // 2])[2:]
    return rest[2:2 + (len(rest) - 5) // 2]


def parse_diff(text: str) -> dict[str, FileDiff]:
    """Parse `git diff --raw [--patch -U0]` output into path -> FileDiff."""
    files: dict[str, FileDiff] = {}
    current: FileDiff | None = None
    in_hunk = False
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            path = _header_path(line[len("diff --git "):])
            current = files.setdefault(path, FileDiff(status="M"))
            in_hunk = False
        elif current is None:
            if line.startswith(":"):
                meta, _, path = line.partition("\t")
                _, _, old, new, status = meta.split()[:5]
                files[_unquote(path)] = FileDiff(status=status[:1], content_differs=old != new)
        elif line.startswith("@@ "):
            m = _HUNK_RE.match(line)
            if m:
                in_hunk = True
                current.hunks.append((int(m.group(1)), int(m.group(2) or 1)))
                current.text.append(m.group(3))
        elif in_hunk:
            if line.startswith(("+", "-")):
                current.text.append(line[1:])
                m = _DEFINITION_RE.match(line[1:])
                if m:
                    current.defined[line[0]].add(m.group(1))
        elif line.startswith(("Binary files ", "GIT binary patch")):
            current.binary = True
    return files


def pathspec(prefixes: set[str]) -> list[str]:
    """The smallest set of directory prefixes covering `prefixes`, collapsed when too long."""
    if not prefixes or "." in prefixes:
        return ["."]
    cover = sorted(p for p in prefixes if not any(a in prefixes for a in _ancestors(p)))
    if len(" ".join(cover)) > PATHSPEC_CAP_CHARS:
        cover = sorted({p.split("/", 1)[0] for p in cover})
    return cover


def _literal_prefix(directory: str) -> str:
    parts: list[str] = []
    for part in directory.split("/"):
        if any(ch in part for ch in "*?["):
            break
        parts.append(part)
    return "/".join(parts) or "."


def read_diff(git: GitReader, base: str, prefixes: set[str]) -> dict[str, FileDiff]:
    """The one diff covering all systems. No patch against the empty tree. Raises GitError."""
    argv = ["-c", "core.quotepath=false", "diff", "--raw"]
    if base != EMPTY_TREE_SHA:
        argv += ["--patch", "-U0", "--inter-hunk-context=0", "--src-prefix=a/", "--dst-prefix=b/"]
    argv += ["--no-renames", "--no-ext-diff", "--no-textconv", "--no-color", base, "HEAD", "--"]
    argv += pathspec(prefixes)
    argv += [f":(exclude){d.rstrip('/')}" for d in (*EXCLUDED_DIRS, ATLAS_DIR)]
    return parse_diff(git(argv).decode("utf-8", "replace"))


def _is_test(path: str) -> bool:
    *dirs, name = path.split("/")
    return bool(_TEST_DIRS.intersection(dirs)) or bool(_TEST_FILE_RE.match(name))


def _glob_re(glob: str) -> re.Pattern:
    out = []
    for token in re.split(r"(\*\*/|\*\*|\*|\?|\[[^\]]*\])", glob):
        if token == "**/":
            out.append("(?:.*/)?")
        elif token == "**":
            out.append(".*")
        elif token == "*":
            out.append("[^/]*")
        elif token == "?":
            out.append("[^/]")
        elif token.startswith("[") and token.endswith("]"):
            out.append("[" + re.sub(r"^!", "^", token[1:-1]).replace("\\", "\\\\") + "]")
        else:
            out.append(re.escape(token))
    return re.compile("".join(out))


def _overlaps(hunks: list[tuple[int, int]], cited: set[int]) -> int | None:
    for start, count in hunks:
        # A pure insertion sits between `start` and `start + 1`.
        span = range(start, start + count) if count else (start, start + 1)
        hit = next((n for n in span if n in cited), None)
        if hit is not None:
            return hit
    return None


def _reason(kind: str, certainty: str, path: str, detail: str) -> dict:
    return {"kind": kind, "certainty": certainty, "path": path, "detail": detail}


_HASH_COMMENT_RE = re.compile(r"""(?:^|\s)#(?![^"']*["']).*$""")
_SLASH_COMMENT_RE = re.compile(r"""(?:^\s*(?://|/\*|\*\s)|\s//\s(?![^"'`]*["'`])).*$""")
_COMMENT_RES = {**dict.fromkeys((".py", ".sh", ".bash", ".ps1", ".yaml", ".yml", ".toml"), _HASH_COMMENT_RE),
                **dict.fromkeys((".js", ".mjs", ".cjs", ".ts", ".tsx", ".c", ".h", ".cpp", ".rs"), _SLASH_COMMENT_RE)}
_FROM_RE = re.compile(r"^\s*from\s+[\w.]+\s+import\b")
_IMPORT_RE = re.compile(r"^(\s*import\s+)(?:\w+\.)+(?=\w)")


def matchable_text(path: str, lines: list[str]) -> str:
    """The changed lines a described name can match: a comment, or the package path of a Python import,
    mentions a name without changing it. The imported name itself still counts."""
    ext = posixpath.splitext(path)[1].lower()
    comment = _COMMENT_RES.get(ext)
    out = [comment.sub("", line) if comment else line for line in lines]
    if ext == ".py":
        out = [_IMPORT_RE.sub(r"\1", _FROM_RE.sub("import", line)) for line in out]
    return "\n".join(out)


def _word_in_code(name: str, text: str) -> bool:
    """Whether a plain lowercase word is used as code (defined, called, assigned, an attribute, a key), not as prose."""
    word = re.escape(name)
    return bool(re.search(rf"(?:\b(?:def|class|import|function)\s+|\w\.){word}(?!\w)"
                          rf"|(?<!\w){word}(?:\(|\[|\.\w|\s*=)|[\"']{word}[\"']", text))


def cited_file_reasons(
    facts: atlas_page_facts.PageFacts, path: str, diff: FileDiff, own: bool = True
) -> list[dict]:
    """Why a change to one cited file touches the page; `own` is False for another system's file."""
    if diff.status in ("A", "D"):
        detail = "cited file added since base" if diff.status == "A" else "cited file deleted"
        return [_reason("described-path-removed", _DESCRIBED, path, detail)]
    if diff.binary or (diff.content_differs and not diff.hunks and diff.status == "M"):
        return [_reason("diff-unreadable", _UNSURE, path, "binary or unparsable diff of a cited file")]
    out = []
    names = facts.names_by_path.get(path, set())
    if names:
        text = matchable_text(path, diff.text)
        hit = sorted(n for n in names if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text))
        sure = [n for n in hit if not re.fullmatch(r"[a-z]+", n) or _word_in_code(n, text)]
        if sure:
            out.append(_reason("described-name-changed", _DESCRIBED, path, ", ".join(sure[:5])))
        elif hit:
            detail = "a common word that may only be prose: " + ", ".join(hit[:5])
            out.append(_reason("described-name-changed", _UNSURE, path, detail))
        elif own and diff.definitions_changed():
            detail = "top-level definitions added or removed: " + ", ".join(diff.definitions_changed()[:5])
            out.append(_reason("definitions-changed", _UNSURE, path, detail))
    elif own:
        out.append(_reason("file-described-whole", _UNSURE, path, "the page ties no name to this file"))
    line = _overlaps(diff.hunks, set(facts.paths.get(path, [])))
    if line is not None:
        out.append(_reason("described-line-changed", _DESCRIBED, path, f"cited line {line}"))
    return out


def system_reasons(
    facts: atlas_page_facts.PageFacts, dirs: list, diffs: dict[str, FileDiff], dirs_at_base: set[str]
) -> tuple[list[dict], list[str], list[str]]:
    """(reasons, changed files under the system, cited files that changed and matched no rule).

    A page that names another system's file or directory describes the link, not its contents, so
    there only a removal, a tied name or a cited line counts.
    """
    under = [p for p in diffs if any(_within(p, d) for d in dirs)]
    reasons, passed = [], []
    for path in sorted(facts.paths):
        if path in diffs:
            own = not dirs or any(_within(path, d) for d in dirs)
            found = cited_file_reasons(facts, path, diffs[path], own)
            reasons.extend(found)
            if not found:
                passed.append(path)
    plain = {d for d in facts.directories if not any(ch in d for ch in "*?[")}
    globs = [_glob_re(d) for d in facts.directories - plain]
    moved = [p for p, d in diffs.items() if d.status in ("A", "D") and not _is_test(p)]
    owned = moved if not dirs else [p for p in moved if any(_within(p, d) for d in dirs)]
    for path in sorted(owned):
        if posixpath.dirname(path) in plain or any(g.fullmatch(path) for g in globs):
            verb = "added to" if diffs[path].status == "A" else "deleted from"
            reasons.append(_reason("directory-contents-changed", _UNSURE, path, f"{verb} a cited directory"))
        parent = posixpath.dirname(path)
        if diffs[path].status == "A" and dirs and parent and parent not in dirs_at_base:
            reasons.append(_reason("new-directory", _UNSURE, path, f"{parent} held no file at base"))
    if not facts.paths and not facts.directories and (under or not dirs):
        detail = "files changed in its directories" if dirs else "its directories are unknown"
        reasons.append(_reason("page-describes-no-path", _UNSURE, "", detail))
    return reasons, under, passed


def plan_events(git: GitReader, since: str) -> list:
    """Latest event per plan path since `since`, newest first: (path, status, commit, recency)."""
    out = _try(git, "log", f"--since={_day_start(since)}", "--no-renames", "--name-status",
               "--format=%x00%H", "--", *PLAN_ROOTS) or ""
    seen, events = set(), []
    for block in out.split("\x00"):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        commit = lines[0].strip()
        for ln in lines[1:]:
            status, _, path = ln.partition("\t")
            if not path.endswith(".md") or path in seen:
                continue
            seen.add(path)
            events.append((path, status[:1], commit, len(events)))
    return events


def _read_git_objects(git: GitReader, refs: list[str]) -> list[tuple[str, bytes] | None]:
    request = "".join(f"{ref}\n" for ref in refs).encode("utf-8")
    response = git(("cat-file", "--batch"), stdin=request)
    results = []
    offset = 0
    for _ in refs:
        end = response.index(b"\n", offset)
        header = response[offset:end]
        offset = end + 1
        if header.endswith(b" missing"):
            results.append(None)
            continue
        oid, _, size = header.split()
        end = offset + int(size)
        results.append((oid.decode("ascii"), response[offset:end]))
        offset = end + 1
    return results


def read_plans(git: GitReader, events: list) -> Iterator[tuple]:
    for offset in range(0, len(events), PLAN_BATCH_SIZE):
        batch = events[offset:offset + PLAN_BATCH_SIZE]
        revisions = [f"{commit}^" if status == "D" else commit for _, status, commit, _ in batch]
        refs = [f"{rev}:{path}" for rev, (path, _, _, _) in zip(revisions, batch)]
        parents = list(dict.fromkeys(rev for rev in revisions if rev.endswith("^")))
        objects = _read_git_objects(git, refs + parents)
        parent_shas = {rev: obj[0] for rev, obj in zip(parents, objects[len(refs):]) if obj is not None}
        for event, rev, obj in zip(batch, revisions, objects[:len(refs)]):
            if obj is not None:
                yield event, parent_shas.get(rev, rev), obj[1].decode("utf-8", "replace")


def dir_mention_re(dirs: set[str]) -> re.Pattern:
    """Matches spine text naming one of `dirs`, a path under it, or a parent of it."""
    names = {d.strip("/") for d in dirs}
    parents = {a for d in names for a in _ancestors(d)} - names
    alternatives = [rf"(?:{'|'.join(map(re.escape, sorted(names)))})(?![\w-])"]
    if parents:
        alternatives.append(rf"(?:{'|'.join(map(re.escape, sorted(parents)))})/?(?![\w./*-])")
    return re.compile(rf"(?<![\w./-])(?:{'|'.join(alternatives)})")


def spine_writes(raw: str) -> list | None:
    """Writes and writes_under paths across one plan spine's YAML; None when it is not a row list."""
    try:
        rows = yaml.load(raw, Loader=_YAML_LOADER)
    except yaml.YAMLError:
        return None
    if not isinstance(rows, list):
        return None
    paths = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key in ("writes", "writes_under"):
            value = row.get(key) or []
            paths.extend([value] if isinstance(value, str) else [str(v) for v in value])
    return paths


def sizing_rank(repo_root: Path, text: str, cache: dict[str, int]) -> int:
    """The plan's sizing T-shirt rank; read by line match, since a full YAML parse per plan is too slow."""
    end = text.find("\n---", 3) if text.startswith("---") else -1
    ref = _SIZING_REF_RE.search(text, 0, end) if end >= 0 else None
    if ref is None:
        return UNRANKED
    path = ref.group(1)
    if path not in cache:
        try:
            found = _TSHIRT_RE.search((repo_root / path).read_text(encoding="utf-8").replace("\r\n", "\n"))
        except (OSError, UnicodeDecodeError):
            found = None
        cache[path] = TSHIRT_RANK.get(found.group("t").upper(), UNRANKED) if found else UNRANKED
    return cache[path]


def _within(path: str, directory: str) -> bool:
    d = directory.strip("/")
    p = path.strip("/")
    return p == d or p.startswith(d + "/")


def _excluded(path: str) -> bool:
    return any(_within(path, d) for d in EXCLUDED_DIRS)


def _mapped(path: str) -> bool:
    """A cited path git can take: inside the repo and not under an excluded directory."""
    return not _excluded(path) and not {".", ".."}.intersection(path.split("/"))


def touches(writes: list, dirs: list) -> bool:
    return any(_within(w, d) or _within(d, w) for w in writes for d in dirs)


def collect_plans(git: GitReader, since: str, dirs: set[str]) -> tuple[list, int]:
    """Plans whose unparsed spine mentions one of `dirs`, and the count of plans with no spine block."""
    plans, without_spine = [], 0
    mention = dir_mention_re(dirs)
    for (path, status, _, recency), sha, text in read_plans(git, plan_events(git, since)):
        m = SPINE_RE.search(text)
        if not m:
            without_spine += 1
        elif mention.search(m.group(1)):
            plans.append({
                "path": path, "sha": sha, "spine": m.group(1), "recency": recency, "n": recency + 1,
                "text": text, "recovered_from_git": status == "D",
            })
    return plans, without_spine


def match_plans(plans: list, dirs_by_system: dict) -> tuple[dict, int]:
    """Per system, the first MAX_PLANS_PER_SYSTEM of the ranked `plans` that write in its directories.

    A spine is parsed only while a system that it mentions still has room, so the returned count of
    unreadable spines covers the parsed ones.
    """
    matched: dict = {name: [] for name in dirs_by_system}
    open_names = [name for name, dirs in dirs_by_system.items() if dirs]
    mention, unreadable = None, 0
    for plan in plans:
        if not open_names:
            break
        if mention is None:
            mention = dir_mention_re({d for n in open_names for d in dirs_by_system[n]})
        if not mention.search(plan["spine"]):
            continue
        writes = spine_writes(plan["spine"])
        if writes is None:
            unreadable += 1
            continue
        for name in list(open_names):
            if touches(writes, dirs_by_system[name]):
                matched[name].append(plan)
                if len(matched[name]) == MAX_PLANS_PER_SYSTEM:
                    open_names.remove(name)
                    mention = None
    return matched, unreadable


def write_previews(sdir: Path, chosen: list) -> None:
    pdir = sdir / "previews"
    pdir.mkdir(parents=True, exist_ok=True)
    for plan in chosen:
        if "preview_path" in plan:
            continue
        preview = plan["text"][:PREVIEW_CAP_CHARS]
        target = pdir / f"{plan['n']}.md"
        target.write_text(preview, encoding="utf-8", newline="")
        plan["preview_path"] = target.relative_to(sdir.parents[3]).as_posix()
        plan["preview_chars"] = len(preview)


def attach_plans(git: GitReader, repo_root: Path, run_id: str, since: str,
                 changed: list, dirs_by_name: dict) -> int:
    """Fill each changed system's `plans` and write their previews; returns plans_without_spine."""
    wanted = {d for s in changed for d in dirs_by_name[s["name"]]}
    plans, without_spine = collect_plans(git, since, wanted) if wanted else ([], 0)
    ranks: dict[str, int] = {}
    for plan in plans:
        plan["rank"] = sizing_rank(repo_root, plan["text"], ranks)
    plans.sort(key=lambda p: (-p["rank"], p["recency"]))
    matched, unreadable = match_plans(plans, {s["name"]: dirs_by_name[s["name"]] for s in changed})
    for system in changed:
        system["plans"] = matched[system["name"]]
    unique = {p["path"]: p for s in changed for p in s["plans"]}
    write_previews(run_dir(repo_root, run_id), list(unique.values()))
    for system in changed:
        system["plans"] = [
            {"path": p["path"], "sha": p["sha"], "preview_path": p["preview_path"],
             "preview_chars": p["preview_chars"], "recovered_from_git": p["recovered_from_git"]}
            for p in system["plans"]
        ]
    return without_spine + unreadable


def all_unsure(reasons: list[dict]) -> bool:
    """Whether no reason ties a change to described content; pass the uncapped list."""
    return all(r["certainty"] == _UNSURE for r in reasons)


def named_files(reasons: list[dict], under: list[str], head_files: set[str]) -> tuple[list[str], list[str]]:
    """(files the reasons name that exist at HEAD, named files that do not), each sorted and unique.

    `page-describes-no-path` and `no-base` name no file, so either one adds every changed file in `under`.
    """
    named = {r["path"] for r in reasons if r["path"]}
    if any(r["kind"] in ("page-describes-no-path", "no-base") for r in reasons):
        named.update(under)
    return sorted(named & head_files), sorted(named - head_files)


def _page_path(page: Path, repo_root: Path) -> str:
    resolved = page.resolve()
    try:
        return resolved.relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def write_page_files(repo_root: Path, run_id: str, pending: list, base: str, head: str) -> None:
    """Write each paged entry's reason file and page copy and fill its path and count fields.

    `pending` holds (n, entry, page file, all reasons, offered files, removed files).
    """
    sdir = run_dir(repo_root, run_id)
    # A rerun may select fewer systems; a leftover reason file would be checked as one of this run's.
    for sub in ("reasons", "pages"):
        shutil.rmtree(sdir / sub, ignore_errors=True)
    for n, entry, page, reasons, offered, removed in pending:
        targets = {
            "reasons_path": sdir / "reasons" / f"{n}.json",
            "page_before_path": sdir / "pages" / f"{n}.md",
            "outcome_path": sdir / "outcomes" / f"{n}.json",
        }
        for target in targets.values():
            target.parent.mkdir(parents=True, exist_ok=True)
        paths = {key: target.relative_to(repo_root).as_posix() for key, target in targets.items()}
        page_path = _page_path(page, repo_root)
        targets["page_before_path"].write_bytes(page.read_bytes())
        record = {
            "system": entry["name"], "page_path": page_path,
            "page_before_path": paths["page_before_path"], "outcome_path": paths["outcome_path"],
            "base_sha": base, "head_sha": head,
            "reasons": reasons, "offered_files": offered, "removed_files": removed,
        }
        targets["reasons_path"].write_bytes(json.dumps(record, indent=2).encode("utf-8"))
        entry.update(paths, page_path=page_path, offered_files=len(offered), removed_files=len(removed))


def write_capture(repo_root: Path, run_id: str, atlas_dir: Path, *, mode: str, head: str,
                  systems: list[str], changed: list | None, narrowed: list[str]) -> dict:
    """Write and return the run's capture, which atlas_mapped_commit.py records from.

    A rerun under one run id keeps the first head_sha: an earlier commit only causes extra checking.
    """
    target = run_dir(repo_root, run_id) / CAPTURE_NAME
    try:
        first = json.loads(target.read_text(encoding="utf-8")).get("head_sha")
    except (OSError, ValueError, AttributeError):
        first = None
    if isinstance(first, str) and COMMIT_ID_RE.fullmatch(first):
        head = first
    index = atlas_dir / "systems-index.md"
    capture = {
        "schema": CAPTURE_SCHEMA, "mode": mode, "head_sha": head,
        "index_path": _page_path(index, repo_root),
        "index_sha256": hashlib.sha256(index.read_bytes()).hexdigest() if index.is_file() else None,
        "systems": systems, "changed": changed, "narrowed": narrowed,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(json.dumps(capture, indent=2).encode("utf-8"))
    return capture


def select(git: GitReader, repo_root: Path, run_id: str, since: str,
           system_dirs: dict | None = None, atlas_dir: Path | None = None, *,
           ignore_mapped: bool = False, since_explicit: bool = False,
           system_dirs_explicit: bool = False) -> dict:
    """The survey-selection/1 object. Raises GitError on a failed read, ValueError on no system or
    on a run dir whose outcomes/ already holds a file (nothing is written then)."""
    outcomes = run_dir(repo_root, run_id) / "outcomes"
    if outcomes.is_dir() and any(outcomes.iterdir()):
        raise ValueError(f"run {run_id!r} already holds outcomes; use a new run id")
    atlas_dir = atlas_dir or repo_root / ATLAS_DIR
    if system_dirs is None:
        system_dirs = atlas_page_facts.load_system_dirs(atlas_dir)
    pages = atlas_page_facts.load_pages(atlas_dir)
    names = sorted(set(system_dirs) | set(pages))
    if not names:
        raise ValueError(f"no system resolves: no page under {atlas_dir} and no system directories")

    mapped = _index_value(atlas_dir, "mapped_commit")
    base, base_source, base_reason, since_base = resolve_base(git, since, mapped, ignore_mapped)
    narrowed = _narrowed(git, atlas_dir, base, mapped, since_explicit, system_dirs_explicit)
    base_files = tree_files(git, base)
    head_files = tree_files(git, "HEAD")
    head = git(("rev-parse", "HEAD")).decode("utf-8", "replace").strip()
    candidates = resolution_candidates(base_files | head_files, pages)
    known = atlas_page_facts.index_known_paths(candidates)
    dirs_at_base = {a for p in base_files for a in _ancestors(p)}

    excluded, retired, live, dirs_by_name, facts_by_name = [], [], [], {}, {}
    prefixes: set[str] = set()
    for name in names:
        declared = system_dirs.get(name, [])
        dirs = [d for d in declared if not _excluded(d)]
        page = pages.get(name)
        if page is not None and page.retired:
            retired.append(name)
            continue
        if declared and not dirs:
            excluded.append(name)
            continue
        live.append(name)
        dirs_by_name[name] = dirs
        prefixes.update(d.strip("/") for d in dirs)
        if page is None:
            continue
        facts = atlas_page_facts.resolve_bare_names(page, system_dirs, known)
        facts.paths = {p: v for p, v in facts.paths.items() if _mapped(p)}
        facts.directories = {d for d in facts.directories if _mapped(d)}
        facts_by_name[name] = facts
        prefixes.update(facts.paths)
        prefixes.update(_literal_prefix(d) for d in facts.directories)

    diffs = read_diff(git, base, prefixes)
    changed, stable, pending = [], [], []
    undescribed, passed_over = {}, {}
    for name in live:
        dirs, facts = dirs_by_name[name], facts_by_name.get(name)
        reasons, passed = [], []
        under = [p for p in diffs if any(_within(p, d) for d in dirs)]
        if facts is None and (under or not dirs):
            reasons.append(_reason("no-page", _UNSURE, "", "the system has no page"))
        if base == EMPTY_TREE_SHA:
            reasons.append(_reason("no-base", _UNSURE, "", f"no commit is older than {since}"))
        elif facts is not None:
            reasons, under, passed = system_reasons(facts, dirs, diffs, dirs_at_base)
        if not reasons:
            stable.append(name)
            undescribed[name] = len(set(under) - set(passed))
            if passed:
                passed_over[name] = passed
            continue
        reasons.sort(key=lambda r: (r["certainty"] != _DESCRIBED, r["path"], r["kind"]))
        counted = set(under) | {r["path"] for r in reasons if r["path"] in diffs}
        entry = {
            "name": name, "changed_files": len(counted),
            "reasons": reasons[:MAX_REASONS_PER_SYSTEM], "reasons_total": len(reasons),
            "paged": facts is not None, "all_unsure": all_unsure(reasons),
            "system_files": sum(
                1 for p in head_files if not _excluded(p) and any(_within(p, d) for d in dirs)
            ),
            "offered_files": None, "removed_files": None, "page_path": None,
            "reasons_path": None, "page_before_path": None, "outcome_path": None,
        }
        changed.append(entry)
        if facts is not None:
            offered, removed = named_files(reasons, under, head_files)
            pending.append((len(changed), entry, pages[name].page_path, reasons, offered, removed))

    without_spine = attach_plans(git, repo_root, run_id, since, changed, dirs_by_name)
    write_page_files(repo_root, run_id, pending, base, head)
    write_capture(
        repo_root, run_id, atlas_dir, mode="refresh", head=head, systems=live,
        changed=[{"name": e["name"], "paged": e["paged"]} for e in changed], narrowed=narrowed,
    )
    # since_base_sha and mapped_commit: for a person checking base_reason; no program reads them.
    return {
        "schema": SCHEMA, "since": since, "base_sha": base, "head_sha": head,
        "base_source": base_source, "base_reason": base_reason,
        "since_base_sha": since_base, "mapped_commit": mapped,
        "preview_cap_chars": PREVIEW_CAP_CHARS,
        "changed_systems": changed, "stable_systems": stable, "excluded_systems": excluded,
        "retired_systems": retired,
        "unpaged_systems": atlas_page_facts.unpaged_systems(pages, system_dirs),
        "undescribed_changes": undescribed, "described_files_passed_over": passed_over,
        "plans_without_spine": without_spine,
    }


def clean_run_dir(repo_root: Path, run_id: str) -> bool:
    """Delete the run dir (the maker's close-out); True when a dir was removed. Never follows a link."""
    target = run_dir(repo_root, run_id)
    if target.is_symlink():
        target.unlink()
        return True
    if not target.is_dir():
        return False
    shutil.rmtree(target)
    return True


def main(argv: list | None = None, git: GitReader | None = None) -> int:
    """CLI entry; `git` injects the git reader (default: subprocess against --repo-root)."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo-root", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--since")
    ap.add_argument("--system-dirs")
    ap.add_argument("--atlas-dir", help=f"atlas pages to select from (default {ATLAS_DIR} under --repo-root)")
    ap.add_argument("--clean", action="store_true", help="delete this run's dir and exit")
    ap.add_argument("--ignore-mapped-commit", action="store_true", help="compare from the date base alone")
    ap.add_argument("--capture-only", action="store_true", help="bootstrap: write only capture.json")
    ap.add_argument("--system", action="append", default=[], help="with --capture-only: a system to map")
    ap.add_argument("--census-commit", help="with --capture-only: the commit the census is pinned to")
    args = ap.parse_args(argv)
    if not args.capture_only and (args.system or args.census_commit):
        sys.stderr.write("--system and --census-commit need --capture-only\n")
        return 2
    if args.capture_only and not args.system:
        sys.stderr.write("--capture-only needs at least one --system\n")
        return 2
    if not RUN_ID_RE.fullmatch(args.run_id):
        sys.stderr.write(f"--run-id must match {RUN_ID_RE.pattern}: {args.run_id!r}\n")
        return 2
    repo_root = Path(args.repo_root)
    if args.clean:
        print(json.dumps({"cleaned": clean_run_dir(repo_root, args.run_id)}))
        return 0
    git = git or subprocess_git_reader(repo_root)
    if _try(git, "rev-parse", "--git-dir") is None:
        sys.stderr.write(f"not a git repository: {repo_root}\n")
        return 2
    atlas_dir = Path(args.atlas_dir) if args.atlas_dir else repo_root / ATLAS_DIR
    if args.capture_only:
        rev = f"{args.census_commit}^{{commit}}" if args.census_commit else "HEAD"
        try:
            head = git(("rev-parse", "--verify", rev)).decode("utf-8", "replace").strip()
            capture = write_capture(
                repo_root, args.run_id, atlas_dir, mode="first-run", head=head,
                systems=sorted(set(args.system)), changed=None, narrowed=[],
            )
        except (GitError, OSError) as exc:
            sys.stderr.write(f"survey capture failed: {exc}\n")
            return 2
        print(json.dumps(capture, indent=2))
        return 0
    since = args.since or default_since(atlas_dir)
    if not since:
        sys.stderr.write("--since not given and systems-index.md carries no last_mapped\n")
        return 2
    try:
        system_dirs = atlas_page_facts.load_system_dirs(atlas_dir, args.system_dirs)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"system dirs input error: {exc}\n")
        return 2
    try:
        result = select(
            git, repo_root, args.run_id, since, system_dirs, atlas_dir,
            ignore_mapped=args.ignore_mapped_commit, since_explicit=bool(args.since),
            system_dirs_explicit=bool(args.system_dirs),
        )
    except (GitError, OSError, ValueError) as exc:
        sys.stderr.write(f"survey selection failed: {exc}\n")
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
