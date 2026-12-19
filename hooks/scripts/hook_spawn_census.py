"""Per-tool-call hook spawn census: how many hook processes one call of a tool starts, per tool-scoped event.

Output shape: ``{tool: {event: n, ..., "total": n}, "sum": n}``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
HOOKS_DIR = SCRIPTS_DIR.parent
HOOKS_JSON = HOOKS_DIR / "hooks.json"
MANIFEST = HOOKS_DIR / "dispatch-manifest.json"
EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from _inproc_dispatch import matcher_matches  # noqa: E402


def _load(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def count(tool: str, event: str, hooks: dict, manifest: dict) -> int:
    """Processes one ``tool`` call spawns for ``event``: each matching hooks.json command entry, plus
    each matching async manifest script entry (spawned detached by the dispatcher)."""
    n = 0
    for group in hooks.get("hooks", {}).get(event, []):
        if matcher_matches(group.get("matcher"), tool):
            n += sum(1 for h in group.get("hooks", []) if h.get("type", "command") == "command")
    for entry in manifest.get(event, []):
        if entry.get("async") and "script" in entry and matcher_matches(entry.get("matcher"), tool):
            n += 1
    return n


def census(tools: list[str], hooks_path: Path | str = HOOKS_JSON, manifest_path: Path | str = MANIFEST) -> dict:
    """The census for ``tools``: per-event counts, per-tool ``total``, and the grand ``sum``."""
    hooks, manifest = _load(hooks_path), _load(manifest_path)
    out: dict = {}
    grand = 0
    for tool in tools:
        row = {event: count(tool, event, hooks, manifest) for event in EVENTS}
        row["total"] = sum(row.values())
        grand += row["total"]
        out[tool] = row
    out["sum"] = grand
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tools", required=True, help="comma-separated tool names")
    ap.add_argument("--hooks-json", default=str(HOOKS_JSON))
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--json", action="store_true", help="print JSON (default prints a table)")
    args = ap.parse_args(argv)
    tools = [t.strip() for t in args.tools.split(",") if t.strip()]
    result = census(tools, args.hooks_json, args.manifest)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for tool in tools:
            row = result[tool]
            print(tool + "  " + "  ".join(f"{k}={v}" for k, v in row.items()))
        print(f"sum={result['sum']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
