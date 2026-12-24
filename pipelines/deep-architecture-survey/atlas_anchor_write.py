"""Write reciprocal `connected_systems` anchors into the atlas system pages.

Merges every page's `dependencies` and `connected_systems` into one edge list and
writes both ends of each pair plus the `cross_system_connections` count. A target
with no page moves to `unpaged_dependencies` / `unpaged_connections`, and moves back
once its page exists. Only those
frontmatter keys (and satisfied `one_sided_connections` entries) change.

Prints JSON {pages_written, pairs_added, pairs_removed, unpaged}. Exit 0 done;
1 with --check when a page would change; 2 when a page cannot be read safely
(nothing is written).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from atlas_anchor_reciprocity import QUOTED_ITEM, item_text, parse_frontmatter  # noqa: E402

_KEY = re.compile(r"^([A-Za-z0-9_.-]+):\s*(.*)$")
_ITEM = re.compile(r"^(\s*)-\s+(\S.*)$")
_PLAIN = re.compile(r"^[A-Za-z0-9_./-]+$")

_LIST_KEYS = (
    "dependencies",
    "connected_systems",
    "external_dependencies",
    "one_sided_connections",
    "unpaged_dependencies",
    "unpaged_connections",
)
_COUNT_KEY = "cross_system_connections"


class Unreadable(Exception):
    pass


class Page:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError as exc:
            raise Unreadable(f"{path.name}: not utf-8 ({exc.reason})") from exc
        self.bom = "\ufeff" if text.startswith("\ufeff") else ""
        self.lines = text[len(self.bom):].splitlines(keepends=True)
        self.end = self._closing_line()
        self.fm = parse_frontmatter("".join(self.lines)) if self.end else {}
        self.name = str(self.fm.get("system") or path.stem)
        self.blocks = self._key_blocks() if self.end else {}

    def _closing_line(self) -> int:
        if not self.lines or self.lines[0].strip() != "---":
            return 0
        for i in range(1, len(self.lines)):
            if self.lines[i].strip() == "---":
                return i
        raise Unreadable(f"{self.path.name}: frontmatter is never closed")

    def _key_blocks(self) -> dict[str, tuple[int, int]]:
        """Key -> [start, stop) line span, trailing blank and comment lines excluded."""
        blocks: dict[str, tuple[int, int]] = {}
        starts = [i for i in range(1, self.end) if _KEY.match(self.lines[i].rstrip("\r\n"))]
        for pos, start in enumerate(starts):
            stop = starts[pos + 1] if pos + 1 < len(starts) else self.end
            while stop > start + 1 and self._is_filler(self.lines[stop - 1]):
                stop -= 1
            key = _KEY.match(self.lines[start].rstrip("\r\n")).group(1)
            if key in blocks and key in (*_LIST_KEYS, _COUNT_KEY):
                raise Unreadable(f"{self.path.name}: {key}: key appears twice")
            blocks[key] = (start, stop)
        return blocks

    @staticmethod
    def _is_filler(line: str) -> bool:
        return not line.strip() or line.lstrip().startswith("#")

    def read_list(self, key: str) -> list[str]:
        if key not in self.blocks:
            return []
        start, stop = self.blocks[key]
        value = self.fm.get(key)
        inline = _KEY.match(self.lines[start].rstrip("\r\n")).group(2).split(" #")[0].strip()
        rest = [ln.rstrip("\r\n") for ln in self.lines[start + 1:stop] if not self._is_filler(ln)]
        if inline.startswith("#"):
            inline = ""
        bad = isinstance(value, str) or (inline and rest)
        for line in rest:
            item = _ITEM.match(line)
            if (
                not item
                or item.group(2).startswith(("[", "{"))
                or (": " in item_text(item.group(2)) and not QUOTED_ITEM.match(item.group(2)))
            ):
                bad = True
        if bad:
            raise Unreadable(f"{self.path.name}: {key}: not a list this script can read")
        return list(dict.fromkeys(v.strip() for v in value or [] if v.strip()))

    def count_is_list(self) -> bool:
        value = self.fm.get(_COUNT_KEY)
        if isinstance(value, str) and value.isdigit():
            return False
        return _COUNT_KEY in self.blocks and (value is not None or self._has_rest(_COUNT_KEY))

    def _has_rest(self, key: str) -> bool:
        start, stop = self.blocks[key]
        return any(not self._is_filler(ln) for ln in self.lines[start + 1:stop])

    def render(self, updates: dict[str, list[str] | int | None]) -> str:
        """Page text with `updates` applied; None removes a key."""
        newline = "\r\n" if self.lines[0].endswith("\r\n") else "\n"
        spans = sorted(
            ((self.blocks[k], k) for k in updates if k in self.blocks), reverse=True
        )
        lines = list(self.lines)
        appended = [
            self._format(key, value, None, newline)
            for key, value in updates.items()
            if key not in self.blocks and value is not None
        ]
        lines[self.end:self.end] = appended
        for (start, stop), key in spans:
            indent = None
            for line in lines[start + 1:stop]:
                item = _ITEM.match(line.rstrip("\r\n"))
                if item:
                    indent = item.group(1)
                    break
            value = updates[key]
            lines[start:stop] = [] if value is None else [self._format(key, value, indent, newline)]
        return self.bom + "".join(lines)

    @staticmethod
    def _format(key: str, value, indent: str | None, newline: str) -> str:
        if isinstance(value, int):
            return f"{key}: {value}{newline}"
        items = [v if _PLAIN.match(v) else json.dumps(v, ensure_ascii=False) for v in value]
        if indent is None or not items:
            return f"{key}: [{', '.join(items)}]{newline}"
        return f"{key}:{newline}" + "".join(f"{indent}- {v}{newline}" for v in items)


def _with_paged(listed: list[str], unpaged: list[str], by_name: dict[str, Page]) -> list[str]:
    return list(dict.fromkeys(listed + [t for t in unpaged if t in by_name]))


def _unpaged(targets: list[str], by_name: dict[str, Page]) -> list[str]:
    return list(dict.fromkeys(t for t in targets if t not in by_name))


def plan_writes(pages: list[Page], changed: set[str]) -> tuple[dict[Page, str], dict]:
    """Compute every page's new text before anything is written."""
    by_name: dict[str, Page] = {}
    for page in pages:
        if page.name in by_name:
            raise Unreadable(f"{page.path.name}: system name {page.name!r} is used by two pages")
        by_name[page.name] = page

    deps: dict[str, list[str]] = {}
    conns: dict[str, list[str]] = {}
    lists: dict[str, dict[str, list[str]]] = {}
    for page in pages:
        lists[page.name] = {key: page.read_list(key) for key in _LIST_KEYS}
        own = lists[page.name]["connected_systems"]
        if page.count_is_list():
            own = list(dict.fromkeys(own + page.read_list(_COUNT_KEY)))
        conns[page.name] = own
    for name, own_lists in lists.items():
        # trap: an entry left here once its page exists would hide a real edge from the stale rule below.
        deps[name] = _with_paged(own_lists["dependencies"], own_lists["unpaged_dependencies"], by_name)
        conns[name] = _with_paged(conns[name], own_lists["unpaged_connections"], by_name)

    def paged(a: str, b: str) -> bool:
        return b in by_name and a != b

    pairs: set[frozenset[str]] = set()
    for a in by_name:
        for b in deps[a]:
            if paged(a, b):
                pairs.add(frozenset((a, b)))
        for b in conns[a]:
            if not paged(a, b):
                continue
            # A listing left over from a page that did not change does not keep
            # an edge the changed page no longer declares.
            stale = b in changed and a not in changed and a not in conns[b] and a not in deps[b]
            if not stale:
                pairs.add(frozenset((a, b)))

    before = {frozenset((a, b)) for a in by_name for b in conns[a] if paged(a, b)}
    before_both = {p for p in before if all(next(iter(p - {a})) in conns[a] for a in p)}

    writes: dict[Page, str] = {}
    unpaged: list[list[str]] = []
    for page in pages:
        name = page.name
        partners = {next(iter(p - {name})) for p in pairs if name in p}
        connected = [c for c in conns[name] if c in partners]
        connected += sorted(partners - set(connected))
        gone_deps = [d for d in deps[name] if d not in by_name]
        gone_conns = [c for c in conns[name] if c not in by_name and c not in gone_deps]
        unpaged += [[name, t] for t in gone_deps + gone_conns]
        if not page.end:
            if partners:
                raise Unreadable(f"{page.path.name}: connected page has no frontmatter")
            continue

        current = lists[name]
        updates: dict[str, list[str] | int | None] = {}
        if "connected_systems" not in page.blocks or connected != current["connected_systems"]:
            updates["connected_systems"] = connected
        count = len(connected) + len(current["external_dependencies"])
        if str(page.fm.get(_COUNT_KEY)) != str(count) or page.count_is_list():
            updates[_COUNT_KEY] = count
        for key, value in (
            ("dependencies", [d for d in deps[name] if d in by_name]),
            ("unpaged_dependencies", _unpaged(current["unpaged_dependencies"] + gone_deps, by_name)),
            ("unpaged_connections", _unpaged(current["unpaged_connections"] + gone_conns, by_name)),
        ):
            if value != current[key]:
                updates[key] = value
        one_sided = current["one_sided_connections"]
        kept = [o for o in one_sided if o not in partners]
        if kept != one_sided:
            updates["one_sided_connections"] = kept or None
        if updates:
            text = page.render(updates)
            if text.encode("utf-8") != page.path.read_bytes():
                writes[page] = text

    report = {
        "pages_written": sorted(p.name for p in writes),
        "pairs_added": sorted(sorted(p) for p in pairs - before_both),
        "pairs_removed": sorted(sorted(p) for p in before - pairs),
        "unpaged": sorted(unpaged),
    }
    return writes, report


def _replace(path: Path, text: str) -> None:
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".anchor-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(text.encode("utf-8"))
        shutil.copymode(path, temp)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo-root", type=Path, default=Path.cwd())
    ap.add_argument("--atlas-dir", default="docs/architecture")
    ap.add_argument("--changed", default="", help="comma-separated systems rewritten this run")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if a page would change")
    args = ap.parse_args(argv)
    atlas = args.repo_root / args.atlas_dir
    if not (atlas / "systems").is_dir():
        print(f"no systems/ directory under {atlas}", file=sys.stderr)
        return 2
    changed = {c.strip() for c in args.changed.split(",") if c.strip()}
    try:
        pages = [Page(p) for p in sorted((atlas / "systems").glob("*.md"))]
        for name in sorted(changed - {p.name for p in pages}):
            print(f"--changed names no page: {name}", file=sys.stderr)
        writes, report = plan_writes(pages, changed)
    except Unreadable as exc:
        print(f"cannot read, nothing written: {exc}", file=sys.stderr)
        return 2
    if not args.check:
        for page, text in writes.items():
            _replace(page.path, text)
    print(json.dumps(report))
    return 1 if args.check and writes else 0


if __name__ == "__main__":
    sys.exit(main())
