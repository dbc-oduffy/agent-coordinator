"""Local doc-link check: validates internal markdown links and anchors, never external URLs.

Replaces the doc-link-checker agent dispatch at /update-docs step 12. Scope rule: `plugins/`
under the repo root when present, else the repo's own doc surface (the repo root). Files checked
are the git-tracked `{agents,commands}/*.md` and `skills/*/SKILL.md` set under the scope unless `--filter` globs override it.
Findings are reported as actions; a broken link is a finding, not a failure (exit 0). Emits the
`doc_bookkeeping_contract` JSON report on stdout.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))

from doc_bookkeeping_contract import Report, resolve_repo_root, run_step  # noqa: E402

STEP = "doc-link-check"
DEFAULT_DIRS = ("skills", "agents", "commands")
DEFAULT_MIN_LINKS_PER_FILE = 1.0
INCLUDE_FENCED = "<!-- doc-link-check: include-fenced -->"
# scratch/ holds untracked copies of whole trees; walking it multiplies the corpus by its clones.
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "scratch"}

_FENCE = re.compile(r"^\s{0,3}(```+|~~~+)")
_INLINE = re.compile(r"(?<!!)\[(?P<text>[^\]]*)\]\((?P<url>[^)\s]*)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\)")
_REF_DEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(?P<url>\S+)")
_CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(?P<title>.*?)\s*#*\s*$")
_HTML_ANCHOR = re.compile(r"""<a\s+[^>]*?(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def github_slug(title: str) -> str:
    """GitHub heading slug: inline markup stripped, lowercased, punctuation dropped, spaces to hyphens."""
    title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", title)
    title = title.replace("`", "")
    title = re.sub(r"[*~]", "", title)
    slug = re.sub(r"[^\w\- ]", "", title.lower(), flags=re.UNICODE)
    return slug.strip().replace(" ", "-")


def anchors_of(path: Path, cache: dict[Path, set[str]]) -> set[str]:
    """All anchors a markdown file exposes: heading slugs (duplicates suffixed -1, -2) and html ids."""
    if path in cache:
        return cache[path]
    found: set[str] = set()
    seen: dict[str, int] = {}
    in_fence = False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING.match(line)
        if m:
            slug = github_slug(m.group("title"))
            n = seen.get(slug, 0)
            seen[slug] = n + 1
            found.add(slug if n == 0 else f"{slug}-{n}")
        found.update(_HTML_ANCHOR.findall(line))
    cache[path] = found
    return found


def extract_links(text: str) -> list[tuple[int, str]]:
    """(line number, raw target) for every `[t](url)` and `[ref]: url`, skipping fenced blocks
    (unless opted in) and inline code spans."""
    include_fenced = INCLUDE_FENCED in text
    links: list[tuple[int, str]] = []
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence and not include_fenced:
            continue
        ref = _REF_DEF.match(line)
        if ref:
            links.append((lineno, ref.group("url").strip("<>")))
            continue
        scrubbed = _CODE_SPAN.sub(lambda m: " " * len(m.group(0)), line)
        for m in _INLINE.finditer(scrubbed):
            links.append((lineno, m.group("url").strip("<>")))
    return links


def classify(source: Path, target: str, cache: dict[Path, set[str]]) -> tuple[str, str]:
    """(status, note) for one link target. External and non-file schemes are `not-checked`."""
    if not target:
        return "ok", ""
    if target.startswith("//") or _SCHEME.match(target):
        return "not-checked", "external or non-file scheme; liveness is never requested"
    path_part, _, anchor = unquote(target).partition("#")
    base = (source.parent / path_part.split("?")[0]).resolve() if path_part else source
    if path_part and not base.exists():
        return "broken", f"Target file does not exist at resolved path: {base}"
    if anchor and base.is_file() and base.suffix.lower() == ".md":
        if anchor.lower() not in {a.lower() for a in anchors_of(base, cache)}:
            return "anchor-missing", f"Anchor #{anchor} not found in {base.name}"
    return "ok", ""


def resolve_scope(repo: Path, scope: str | None) -> Path:
    if scope:
        return (repo / scope).resolve()
    plugins = repo / "plugins"
    return plugins if plugins.is_dir() else repo


def discover(scope: Path, filters: list[str] | None) -> list[Path]:
    if filters:
        files = {p for pat in filters for p in scope.glob(pat) if p.is_file()}
    else:
        files = {p for p in _candidate_md(scope) if _is_default_doc(p)}
    return sorted(files)


def _is_default_doc(p: Path) -> bool:
    # A skill's doc is skills/<name>/SKILL.md, so its parent is the skill name, not `skills`.
    return p.parent.name in DEFAULT_DIRS or (p.name == "SKILL.md" and p.parent.parent.name == "skills")


def _candidate_md(scope: Path) -> list[Path]:
    """Tracked markdown under scope; untracked trees (clones, caches) are not the doc surface.
    Outside a git checkout, falls back to a walk that skips _SKIP_DIRS."""
    try:
        out = subprocess.run(
            ["git", "-C", str(scope), "ls-files", "-z", "--", "*.md"],
            capture_output=True, check=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        return [scope / rel for rel in out.decode("utf-8").split(chr(0)) if rel]
    except (OSError, subprocess.SubprocessError):
        return [p for p in scope.rglob("*.md") if not (_SKIP_DIRS & set(p.relative_to(scope).parts))]


def check(report: Report, repo: Path, scope: Path, files: list[Path], min_links: float) -> dict[str, int]:
    cache: dict[Path, set[str]] = {}
    per_file = {f: extract_links(f.read_text(encoding="utf-8", errors="replace")) for f in files}
    total = sum(len(v) for v in per_file.values())
    counts: dict[str, int] = {}
    if not files or total / len(files) < min_links:
        report.action(
            "skipped-low-link-density",
            files_scanned=len(files),
            links_found=total,
            min_links_per_file=min_links,
        )
        return counts
    for f in files:
        rel = f.relative_to(repo).as_posix() if f.is_relative_to(repo) else f.as_posix()
        for lineno, target in per_file[f]:
            status, note = classify(f, target, cache)
            counts[status] = counts.get(status, 0) + 1
            if status not in ("ok", "not-checked"):
                report.action("link", f"{rel}:{lineno}", target=target, status=status, note=note)
    report.action(
        "summary",
        scope=scope.relative_to(repo).as_posix() if scope.is_relative_to(repo) else scope.as_posix(),
        files_scanned=len(files),
        links_checked=total,
        counts=counts,
        broken=counts.get("broken", 0) + counts.get("anchor-missing", 0),
    )
    return counts


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", help="repo root (default: nearest ancestor of this script with a marker)")
    p.add_argument("--scope", help="directory under the repo to scan (default: plugins/ if present, else repo root)")
    p.add_argument("--filter", action="append", dest="filters", help="glob under the scope; repeatable")
    p.add_argument("--min-links-per-file", type=float, default=DEFAULT_MIN_LINKS_PER_FILE)
    args = p.parse_args(argv)

    def body(report: Report) -> None:
        repo = resolve_repo_root(args.repo)
        scope = resolve_scope(repo, args.scope)
        if not scope.is_dir():
            report.fail(f"scope directory not found: {scope}")
            return
        check(report, repo, scope, discover(scope, args.filters), args.min_links_per_file)

    return run_step(STEP, body)


if __name__ == "__main__":
    sys.exit(main())
