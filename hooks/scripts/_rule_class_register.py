"""Storage for the doctrine rule-class register: a directory of per-surface shards.

`_register.yaml` holds the comment header and metadata; each `rows-<surface>.yaml` holds
`rows:` then a `counts:` block covering that shard only. Importing this module uses the
stdlib only; PyYAML is imported inside the functions that parse.

Command line: `check`, `recount`, `split <single-file register>`, `verify <single-file register>`.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Iterable

REPO = Path(__file__).resolve().parents[3]
REGISTER_REL = "state/audits/2026-09-06-doctrine-rule-class-register"
HEADER_NAME = "_register.yaml"
# Mirrors the engine's STATE_BLOB_MAX_BYTES: a state/ file of this size or more is refused at commit.
MAX_SHARD_BYTES = 262144

SPLIT_RATE_KEY = "split_case_rate_of_rule_rows"
COUNT_KEYS = (
    "rows_total",
    "rule_rows",
    "binds",
    "premise_false_but_binds",
    "genuinely_inapplicable",
    "cannot_name_a_party",
    "no_environment_scoped_premise",
    "not_rule_bearing",
    "owned_by_cloudem_06",
    "engine_plane",
    "excluded",
)
_NON_RULE_DISPOSITIONS = frozenset({"no-environment-scoped-premise", "not-rule-bearing", "excluded"})
_NAMED_FILES = (
    "global-doctrine/AGENTS.md",
    "AGENTS.md",
    "coordinator/snippets/em-operating-doctrine.md",
)
_WIKI = "coordinator/docs/wiki/"
_TRIPWIRES = _WIKI + "coordinator-tripwires/"
_DIR_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_ROW_START = re.compile(r"(?m)^- id: rcr-[0-9a-f]+[ \t]*\r?$")
_COUNTS_LINE = re.compile(r"(?m)^counts:")
_ROWS_LINE = re.compile(r"(?m)^rows:[ \t]*\r?$")
_RATE_LINE = re.compile(r"(?m)^[ \t]+" + SPLIT_RATE_KEY + r":[ \t]*(\S.*?)[ \t]*\r?$")
_OLD_HEADER_WORDING = "This file IS the omission ledger's data. "
_NEW_HEADER_WORDING = (
    "The rows live in the sibling rows-*.yaml shards; after a hand edit run `recount` then `check`.{nl}"
    "# Together they ARE the omission ledger's data. "
)


def _rule_bearing() -> frozenset:
    """The ledger's rule-bearing disposition set, imported on use so importing this module stays light."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    from _environment_story_omission_ledger import RULE_BEARING_DISPOSITIONS

    return RULE_BEARING_DISPOSITIONS


def _yaml_load(text: str) -> object:
    import yaml

    return yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def _read(path: Path) -> str:
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def _write(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def _nl(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def default_root() -> Path:
    """The repo's register directory."""
    return REPO / REGISTER_REL


def derive_id(file: str, rule: str | None) -> str:
    """The register's id rule: rcr- plus the first 8 hex of sha1(file NUL rule)."""
    digest = hashlib.sha1(f"{file}\0{rule or ''}".encode("utf-8")).hexdigest()
    return f"rcr-{digest[:8]}"


def shard_name(file: str) -> str:
    """The shard file name that holds a doctrine file's rows; ValueError for a path no surface covers."""
    if file.startswith(_TRIPWIRES):
        bucket = hashlib.sha1(file.encode("utf-8")).hexdigest()[0]
        return f"rows-wiki-coordinator-tripwires-{bucket}.yaml"
    if file.startswith(_WIKI):
        rest = file[len(_WIKI):]
        if "/" not in rest:
            return "rows-wiki.yaml"
        directory = rest.split("/", 1)[0].lower()
        if not _DIR_RE.match(directory):
            raise ValueError(f"wiki directory {directory!r} cannot name a shard: {file}")
        return f"rows-wiki-{directory}.yaml"
    parts = file.split("/")
    if len(parts) == 4 and parts[0] == "coordinator" and parts[1] == "skills" and parts[2] and parts[3] == "SKILL.md":
        return "rows-skills.yaml"
    if file in _NAMED_FILES:
        return "rows-named-files.yaml"
    raise ValueError(f"no register shard covers {file!r}")


def shard_paths(root) -> list[Path]:
    """Sorted `rows-*.yaml` paths under root; FileNotFoundError when the directory or every shard is missing."""
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"register directory not found: {root}")
    paths = sorted(p for p in root.glob("rows-*.yaml") if p.is_file())
    if not paths:
        raise FileNotFoundError(f"no rows-*.yaml shard under {root}")
    return paths


def _count_values(rows: Iterable[dict]) -> dict:
    rows = list(rows)
    rule_bearing = _rule_bearing()
    counts = {key: 0 for key in COUNT_KEYS}
    counts["rows_total"] = len(rows)
    for row in rows:
        disposition = row.get("disposition")
        if disposition in rule_bearing:
            counts["rule_rows"] += 1
        if isinstance(disposition, str):
            key = disposition.replace("-", "_")
            if key in counts and key not in ("rows_total", "rule_rows"):
                counts[key] += 1
    return counts


def render_counts(rows: Iterable[dict], nl: str = "\n") -> str:
    """The `counts:` block for these rows: all eleven keys, in contract order."""
    counts = _count_values(rows)
    return "counts:" + nl + "".join(f"  {key}: {counts[key]}{nl}" for key in COUNT_KEYS)


def empty_shard(nl: str = "\n") -> str:
    """A shard with no rows: a bare `rows:` line, never `rows: []`, so a row can be appended as text."""
    return "rows:" + nl + render_counts([], nl)


def append_page_row(text: str, file: str, reason: str, predicate: str) -> str | None:
    """Shard `text` with one file-level `no-environment-scoped-premise` row for `file`, counts bumped.

    None when the shard has no `counts:` block or already carries a row for the file. Text-level:
    a yaml round-trip would rewrite every row. `reason` and `predicate` must be plain yaml scalars.
    """
    nl = _nl(text)
    marks = list(re.finditer(r"^counts:[ \t]*\r?$", text, re.M))
    if not marks or f"file: {file}{nl}" in text:
        return None
    at = marks[-1].start()
    row = nl.join([
        f"- id: {derive_id(file, None)}", f"  file: {file}", "  line: null", "  rule: null",
        "  stated_party: null", "  harmed_party: null", "  disposition: no-environment-scoped-premise",
        f"  reason: {reason}", f"  predicate: {predicate}", ""])
    head, tail = text[:at], text[at:]
    if head and not head.endswith(nl):
        head += nl
    for key in ("rows_total", "no_environment_scoped_premise"):
        tail, n = re.subn(rf"^(  {key}: )(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 1}", tail,
                          count=1, flags=re.M)
        if not n:
            return None
    return head + row + tail


def _shard_doc(text: str) -> tuple[list[dict], object]:
    doc = _yaml_load(text) or {}
    if not isinstance(doc, dict):
        raise ValueError("shard is not a mapping")
    rows = doc.get("rows")
    return (rows or []), doc.get("counts")


def load(root) -> dict:
    """Header metadata, `rows` from all shards in shard order, and `counts` summed from stored shard counts."""
    root = Path(root)
    paths = shard_paths(root)
    header_path = root / HEADER_NAME
    if not header_path.is_file():
        raise FileNotFoundError(f"register header not found: {header_path}")
    doc = dict(_yaml_load(_read(header_path)) or {})
    rows: list[dict] = []
    totals = {key: 0 for key in COUNT_KEYS}
    for path in paths:
        shard_rows, counts = _shard_doc(_read(path))
        rows.extend(shard_rows)
        for key, value in (counts or {}).items():
            if key in totals and isinstance(value, int):
                totals[key] += value
    doc["rows"] = rows
    doc["counts"] = totals
    return doc


def _row_blocks(text: str) -> list[str]:
    """Raw row blocks: from a `- id: rcr-<hex>` line to the next one or the top-level `counts:` line."""
    starts = [m.start() for m in _ROW_START.finditer(text)]
    if not starts:
        return []
    counts_at = _COUNTS_LINE.search(text, starts[0])
    end = counts_at.start() if counts_at else len(text)
    bounds = starts + [end]
    nl = _nl(text)
    blocks = []
    for lo, hi in zip(bounds, bounds[1:]):
        block = text[lo:hi]
        blocks.append(block if block.endswith("\n") else block + nl)
    return blocks


def _block_row(block: str) -> dict:
    rows = _yaml_load(block)
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError(f"row block is not a single mapping: {block[:60]!r}")
    return rows[0]


def _scan(root: Path) -> tuple[list[str], dict]:
    violations: list[str] = []
    stats = {"shards": 0, "rows": 0, "files": 0, "largest": 0}
    try:
        paths = shard_paths(root)
    except FileNotFoundError as exc:
        return [str(exc)], stats
    header_path = root / HEADER_NAME
    sized = list(paths)
    if header_path.is_file():
        sized.append(header_path)
        try:
            header = _yaml_load(_read(header_path)) or {}
        except Exception as exc:
            violations.append(f"{HEADER_NAME}: does not parse: {exc}")
        else:
            for key in ("rows", "counts"):
                if isinstance(header, dict) and key in header:
                    violations.append(f"{HEADER_NAME}: carries `{key}`; the header holds metadata only")
    else:
        violations.append(f"{HEADER_NAME}: missing")
    for path in sized:
        size = path.stat().st_size
        stats["largest"] = max(stats["largest"], size)
        if size >= MAX_SHARD_BYTES:
            violations.append(f"{path.name}: {size} bytes, at or above the {MAX_SHARD_BYTES}-byte limit")

    known = _rule_bearing() | _NON_RULE_DISPOSITIONS
    seen_ids: dict[str, str] = {}
    files: set[str] = set()
    for path in paths:
        stats["shards"] += 1
        try:
            rows, counts = _shard_doc(_read(path))
        except Exception as exc:
            violations.append(f"{path.name}: does not parse: {exc}")
            continue
        stats["rows"] += len(rows)
        for index, row in enumerate(rows):
            file = row.get("file") if isinstance(row, dict) else None
            where = f"{path.name}: row {index}"
            if not isinstance(file, str):
                violations.append(f"{where}: no string `file`")
                continue
            files.add(file)
            try:
                want_shard = shard_name(file)
            except ValueError as exc:
                violations.append(f"{where}: {exc}")
            else:
                if want_shard != path.name:
                    violations.append(f"{where} ({file}): belongs in {want_shard}")
            row_id = row.get("id")
            if row_id != derive_id(file, row.get("rule")):
                violations.append(f"{where} ({file}): id {row_id!r} is not derived from file and rule")
            if row_id in seen_ids:
                violations.append(f"{where}: duplicate id {row_id} (first in {seen_ids[row_id]})")
            else:
                seen_ids[row_id] = path.name
            if row.get("disposition") not in known:
                violations.append(f"{where} ({file}): unknown disposition {row.get('disposition')!r}")
        want = _count_values(rows)
        if not isinstance(counts, dict):
            violations.append(f"{path.name}: no `counts:` block")
        elif list(counts.items()) != list(want.items()):
            violations.append(f"{path.name}: counts disagree with rows (run `recount`)")
    stats["files"] = len(files)
    return violations, stats


def check(root) -> list[str]:
    """One line per violation: size, wrong shard, duplicate or underivable id, unknown disposition, counts."""
    return _scan(Path(root))[0]


def recount(root) -> list[Path]:
    """Rewrite every shard's `counts:` block from its rows; returns the shards that changed."""
    changed = []
    for path in shard_paths(root):
        text = _read(path)
        nl = _nl(text)
        rows, _ = _shard_doc(text)
        match = _COUNTS_LINE.search(text)
        head = text[: match.start()] if match else text
        if head and not head.endswith("\n"):
            head += nl
        new = head + render_counts(rows, nl)
        if new != text:
            _write(path, new)
            changed.append(path)
    return changed


def split(single, root) -> list[Path]:
    """Write the shard directory from a single-file register; refuses when shards already exist."""
    root = Path(root)
    if root.is_dir() and any(root.glob("rows-*.yaml")):
        raise FileExistsError(f"shards already exist under {root}")
    text = _read(Path(single))
    nl = _nl(text)
    rows_at = _ROWS_LINE.search(text)
    if not rows_at:
        raise ValueError(f"{single}: no top-level `rows:` line")
    head = text[: rows_at.start()]
    counts_at = _COUNTS_LINE.search(text, rows_at.end())
    rate = _RATE_LINE.search(text, counts_at.start()) if counts_at else None
    head = head.replace(_OLD_HEADER_WORDING, _NEW_HEADER_WORDING.format(nl=nl), 1)
    if not head.endswith("\n"):
        head += nl
    if rate:
        head += f"{SPLIT_RATE_KEY}: {rate.group(1)}{nl}"
    grouped: dict[str, list[str]] = {}
    for block in _row_blocks(text[rows_at.end():]):
        grouped.setdefault(shard_name(_block_row(block)["file"]), []).append(block)
    root.mkdir(parents=True, exist_ok=True)
    written = [root / HEADER_NAME]
    _write(written[0], head)
    for name in sorted(grouped):
        blocks = grouped[name]
        body = "rows:" + nl + "".join(blocks) + render_counts([_block_row(b) for b in blocks], nl)
        _write(root / name, body)
        written.append(root / name)
    return written


def verify(single, root) -> tuple[list[str], list[str]]:
    """(ids of single-file rows absent byte-for-byte from the shards, ids found only in the shards)."""
    single_blocks = _row_blocks(_read(Path(single)))
    shard_blocks: set[str] = set()
    for path in shard_paths(root):
        shard_blocks.update(_row_blocks(_read(path)))
    missing = [_block_id(b) for b in single_blocks if b not in shard_blocks]
    single_set = set(single_blocks)
    extra = [_block_id(b) for b in sorted(shard_blocks) if b not in single_set]
    return missing, extra


def _block_id(block: str) -> str:
    return block.split("\n", 1)[0].split(":", 1)[1].strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=None, help="register directory (default: the repo's)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    sub.add_parser("recount")
    for name in ("split", "verify"):
        sub.add_parser(name).add_argument("single", help="single-file register")
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else default_root()

    if args.command == "check":
        violations, stats = _scan(root)
        if violations:
            print("\n".join(violations))
            return 1
        print(
            f"ok: {stats['shards']} shards, {stats['rows']} rows, {stats['files']} files, "
            f"largest {stats['largest']} bytes"
        )
        return 0
    if args.command == "recount":
        changed = recount(root)
        print(f"recounted {len(changed)} shard(s)")
        return 0
    if args.command == "split":
        try:
            written = split(args.single, root)
        except FileExistsError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"wrote {len(written)} files under {root}")
        return 0
    missing, extra = verify(args.single, root)
    for row_id in extra:
        print(f"only in shards: {row_id}")
    for row_id in missing:
        print(f"missing from shards: {row_id}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
