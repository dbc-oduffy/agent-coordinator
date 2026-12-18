"""Scan decision records for amendment, revision and superseded tails.

A decision record states the current rule whole; a withdrawn rule left in a title or
head, with the correction buried below, keeps being obeyed by agents that skim.
`scan_dir` reports every record carrying a tail; `similar_title_clusters` reports
titles that name the same rule twice (report only).

CLI: dr-hygiene-scan.py [--root DIR ...] [--similar-titles]
Exit 1 with hits printed when any record carries a tail; --similar-titles exits 0;
exit 2 when no decision root exists (could not check).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOTS = (
    REPO_ROOT / "docs" / "decisions",
    REPO_ROOT / "coordinator" / "docs" / "decisions",
)
HEAD_WINDOW = 10000

EXEMPT: dict[str, str] = {
    "DR-000-retirement-framing-exemption-example.md": (
        "retirement framing is the operative rule"
    ),
}

_TAIL_WORDS = (
    r"amend|addendum|errat|retract|supersed|revised|revision|correction"
    r"|update[sd]?\s*[:—–-]"
)
# Heading or bold label whose leading words name a tail.
_LEADING_TAIL = re.compile(
    r"^(?:#+\s+|\*\*)\W*(?:\d+[.)]?\s*)?(?:" + _TAIL_WORDS + ")", re.IGNORECASE
)
# Heading or bold label naming a withdrawal anywhere in the line.
_ANYWHERE_TAIL = re.compile(
    r"^(?:#+\s+|\*\*).*(?:superseded (?:in part|same day|by)|corrections? to"
    r"|framing is superseded|\bamend)",
    re.IGNORECASE,
)
# Plain paragraph opening with a withdrawal notice (no heading or bold label).
_PLAIN_TAIL = re.compile(
    r"^(?:superseded (?:by|in part|same day|\d{4})|amendment\s+\d{4}|amended\s+\d{4})",
    re.IGNORECASE,
)
_TITLE_TAIL = re.compile(
    r"\bamend|addendum|errat|revisited|retract|correction to"
    r"|superseded (?:in part|same day)|PM says|never ever"
    r"|DR-\d+\W.{0,40}?\b(?:retired|supersedes|amends|revises)\b",
    re.IGNORECASE,
)
_OWN_ID = re.compile(r"^(?:# |title:\s*[\"']?)DR-\d+:\s*")
_STATUS_SUPERSEDED = re.compile(r"^status:\s*['\"]?superseded\b", re.IGNORECASE)
_PARTIAL_KEY = re.compile(r"^partially_superseded\s*:", re.IGNORECASE)
_FENCE = re.compile(r"^\s*(```|~~~)")


def _frontmatter_end(lines: list[str]) -> int:
    """Index one past the closing `---` of a leading frontmatter block, else 0."""
    if not lines or lines[0].strip() != "---":
        return 0
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return i + 1
    return 0


def _title_tail(line: str) -> bool:
    """True when a title line names a tail; its own leading `DR-NNN:` id is not another DR."""
    return bool(_TITLE_TAIL.search(_OWN_ID.sub("", line)))


def scan_text(text: str) -> list[tuple[int, str, str]]:
    """Return `(line, reason, text)` for every tail in one record's text."""
    lines = text.splitlines()
    fm_end = _frontmatter_end(lines)
    hits: list[tuple[int, str, str]] = []
    window_end = 0
    consumed = 0
    for i, line in enumerate(lines):
        consumed += len(line) + 1
        if consumed <= HEAD_WINDOW:
            window_end = i + 1
    in_fence = False
    for i, line in enumerate(lines):
        number = i + 1
        in_frontmatter = i < fm_end
        if in_frontmatter:
            if _STATUS_SUPERSEDED.match(line):
                hits.append((number, "status superseded", line.strip()))
            elif _PARTIAL_KEY.match(line):
                hits.append((number, "partially_superseded key", line.strip()))
            elif i < window_end and line.startswith("title:") and _title_tail(line):
                hits.append((number, "title names a tail", line.strip()))
            continue
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if _LEADING_TAIL.match(line) or _ANYWHERE_TAIL.match(line) or _PLAIN_TAIL.match(line):
            hits.append((number, "heading or label names a tail", line.strip()))
        elif i < window_end and line.startswith("# ") and _title_tail(line):
            hits.append((number, "head title names a tail", line.strip()))
    return hits


def scan_dir(decisions_dir: Path) -> list[str]:
    """Return `name:line: reason: text` for every tail in `decisions_dir/*.md`."""
    out = []
    for path in sorted(decisions_dir.glob("*.md")):
        if path.name in EXEMPT:
            continue
        text = path.read_text(encoding="utf-8")
        for number, reason, line in scan_text(text):
            out.append(f"{path.name}:{number}: {reason}: {line}")
    return out


_STOPWORDS = frozenset(
    "a an the of to in on for and or is are not never as by with at from it its this that "
    "be via per vs into over under no".split()
)
_TITLE_LINE = re.compile(r"^title:\s*(.+)$", re.MULTILINE)


def _title_words(text: str, fallback: str) -> frozenset[str]:
    match = _TITLE_LINE.search(text[:HEAD_WINDOW])
    title = match.group(1).strip().strip("\"'") if match else fallback
    words = re.findall(r"[a-z0-9]+", title.lower())
    return frozenset(w for w in words if w not in _STOPWORDS)


def similar_title_clusters(decisions_dir: Path, threshold: float = 0.6) -> list[list[str]]:
    """Cluster filenames whose title word sets overlap at Jaccard >= `threshold`."""
    names = []
    sets = []
    for path in sorted(decisions_dir.glob("*.md")):
        words = _title_words(path.read_text(encoding="utf-8"), path.stem)
        if words:
            names.append(path.name)
            sets.append(words)
    parent = list(range(len(names)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            union = len(sets[i] | sets[j])
            if union and len(sets[i] & sets[j]) / union >= threshold:
                parent[find(j)] = find(i)
    groups: dict[int, list[str]] = {}
    for i, name in enumerate(names):
        groups.setdefault(find(i), []).append(name)
    return [g for g in groups.values() if len(g) > 1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", action="append", type=Path, help="decision directory (repeatable)")
    parser.add_argument("--similar-titles", action="store_true", help="print title clusters, exit 0")
    args = parser.parse_args(argv)
    roots = args.root or [r for r in DEFAULT_ROOTS if r.is_dir()]
    if not roots:
        print("dr-hygiene-scan: no decision root found; could not check", file=sys.stderr)
        return 2
    if args.similar_titles:
        for root in roots:
            for cluster in similar_title_clusters(root):
                print(f"{root}: " + " | ".join(cluster))
        return 0
    hits = []
    for root in roots:
        label = root.resolve().relative_to(REPO_ROOT).as_posix() if root.resolve().is_relative_to(REPO_ROOT) else str(root)
        hits.extend(f"{label}/{h}" for h in scan_dir(root))
    for hit in hits:
        print(hit)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
