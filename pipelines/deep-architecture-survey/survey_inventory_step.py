"""Project a verified symbols receipt into small, per-system analyst inputs."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path


SYMBOL_GROUPS = ("classes", "functions", "constants", "other_symbols")


def _load(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def _file_row(entry: dict) -> dict:
    groups = {name: entry.get(name) or [] for name in SYMBOL_GROUPS}
    return {
        "path": entry["path"],
        "status": "unsupported" if entry.get("unsupported") is True else "inventoried",
        "counts": {name: len(members) for name, members in groups.items() if members},
        "examples": [str(symbol["name"])[:120] for name in SYMBOL_GROUPS
                     for symbol in groups[name][:3] if isinstance(symbol, dict) and symbol.get("name")],
    }


def build_inventory(receipt_path: Path) -> dict:
    receipt_path = receipt_path.resolve()
    receipt = _load(receipt_path)
    if not receipt.get("ok") or receipt.get("halt") or receipt.get("unavailable_count") != 0:
        raise ValueError("symbols receipt must show a successful, complete extraction")
    artifact_path, chunk_path = (Path(receipt[key]) for key in ("artifact_path", "chunk_table_path"))
    entries = _load(artifact_path)["files"]
    by_path = {row["path"]: row for row in entries}
    owners = collections.defaultdict(set)
    for chunk in _load(chunk_path):
        owners[chunk["systemName"]].update(chunk["files"])
    expected = set().union(*owners.values())
    if (len(entries) != len(by_path) or expected != by_path.keys()
            or len(expected) != receipt.get("total_files") or len(expected) != receipt.get("requested_files")
            or sum(row.get("unsupported") is True for row in entries) != receipt.get("unsupported_count")
            or any(row.get("unavailable") is True for row in entries)):
        raise ValueError("symbols receipt, artifact and chunk table disagree on file coverage")

    out = receipt_path.parent / "analyst-inventory"
    out.mkdir(exist_ok=True)
    systems = {}
    for owner, paths in sorted(owners.items()):
        basename = hashlib.sha256(owner.encode("utf-8")).hexdigest()[:20]
        rows_path = out / f"{basename}.jsonl"
        counts = collections.Counter()
        suffixes = collections.Counter()
        with rows_path.open("w", encoding="utf-8", newline="\n") as rows:
            for path in sorted(paths):
                row = _file_row(by_path[path])
                counts[row["status"]] += 1
                suffixes[Path(path).suffix or "(none)"] += 1
                rows.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        systems[owner] = {
            "rows_path": rows_path.as_posix(),
            "files": len(paths),
            "inventoried": counts["inventoried"],
            "unsupported": counts["unsupported"],
            "common_extensions": dict(suffixes.most_common(8)),
        }
    manifest = {
        "source_commit": receipt.get("source_commit"),
        "symbols_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        "systems": systems,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols-receipt", type=Path, required=True)
    args = parser.parse_args()
    try:
        manifest = build_inventory(args.symbols_receipt)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(2, f"analyst inventory: {exc}\n")
    print(json.dumps(manifest, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
