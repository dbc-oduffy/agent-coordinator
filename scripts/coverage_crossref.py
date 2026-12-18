"""Deterministic claim-id cross-reference for the deep-research coverage stage.

Purpose: classify each specialist/worker claim as `present-with-pointer` or `absent` against the final
synthesis, write the `coverage-audit.md` sidecar, and print the stage's return record
`{sidecarPath, absentClaims, deepeningRecommended}` as one JSON line on stdout.

Rule: a claim is present when its `id` appears as a whole token in the synthesis outside lines marked
`[SWEEP ADDITION]`; the location is the nearest preceding heading and the 1-based paragraph within it.
Claims with a null or empty `id` are skipped, and a repeated `id` is counted once. A claims file is JSON, or a structured `*-findings.md` whose `Schema Field Table` rows are the claims. A claim never gets a third status.

Negative spec: never edits the report or any claims file; writes only `--out`. Makes no editorial
judgment, so the sidecar's Completeness Map lists absent clusters by source and id range and leaves the
"why go deeper" sentence to a reader. A missing or malformed input exits 2 naming the file.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

SWEEP_MARK = "[SWEEP ADDITION]"


class InputError(Exception):
    """A named input is missing or unusable."""


def _read(path: Path, what: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputError(f"{what} not readable: {path} ({exc.strerror or exc})") from exc


def _findings_rows(text: str) -> list[dict]:
    """The first-column field paths of every `Schema Field Table` row in a structured `*-findings.md`, as claim objects."""
    rows: list[dict] = []
    in_table = False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("## "):
            in_table = stripped.lower().startswith("## schema field table")
            continue
        if in_table and stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if cells and cells[0] and cells[0].lower() != "field" and not set(cells[0]) <= set("-: "):
                rows.append({"id": cells[0].strip("`"), "claim_text": cells[1] if len(cells) > 1 else ""})
    return rows


def load_claims(path: Path) -> list[dict]:
    """Return the claim objects of one claims file: a JSON array, an object holding a `claims` array, or (for a `.md` file) the field rows of a structured findings table."""
    if path.suffix == ".md":
        return _findings_rows(_read(path, "findings file"))
    try:
        data = json.loads(_read(path, "claims file"))
    except json.JSONDecodeError as exc:
        raise InputError(f"claims file is not valid JSON: {path} ({exc})") from exc
    if isinstance(data, dict) and isinstance(data.get("claims"), list):
        data = data["claims"]
    if not isinstance(data, list):
        raise InputError(f"claims file is not a JSON array of claim objects: {path}")
    return [c for c in data if isinstance(c, dict)]


def _locations(report: str) -> list[tuple[str, int, str]]:
    """Every non-sweep paragraph as (heading, paragraph-number-within-heading, text)."""
    out: list[tuple[str, int, str]] = []
    heading, count = "(preamble)", 0
    for block in re.split(r"\n\s*\n", report):
        pending: list[str] = []

        def flush() -> None:
            nonlocal count
            text = "\n".join(ln for ln in pending if SWEEP_MARK not in ln).strip()
            pending.clear()
            if text:
                count += 1
                out.append((heading, count, text))

        for line in block.strip("\n").split("\n"):
            if line.lstrip().startswith("#"):
                flush()
                heading, count = line.lstrip("# ").strip() or heading, 0
            else:
                pending.append(line)
        flush()
    return out


def locate(claim_id: str, paragraphs: list[tuple[str, int, str]]) -> str | None:
    """The first `§ heading, ¶N` whose paragraph holds `claim_id` as a whole token, or None."""
    pattern = re.compile(rf"(?<![A-Za-z0-9_])(?<![A-Za-z0-9_][.\-]){re.escape(claim_id)}(?![A-Za-z0-9_])(?![.\-][A-Za-z0-9_])")
    for heading, number, text in paragraphs:
        if pattern.search(text):
            return f"§ {heading}, ¶{number}"
    return None


def gap_report_flag(path: Path | None) -> bool:
    """`deepening_recommended` carried forward from the gap report; false when no report is named."""
    if path is None:
        return False
    match = re.search(r"^\s*deepening_recommended:\s*(true|false)\b", _read(path, "gap report"), re.I | re.M)
    return bool(match and match.group(1).lower() == "true")


def _summary(text: str) -> str:
    return " ".join(str(text or "").replace("|", "/").split()[:12]) or "-"


def build_audit(claims_paths: list[Path], report_path: Path | list[Path], pipeline: str, today: str) -> tuple[str, int, int]:
    """Return (sidecar markdown, present count, absent count)."""
    report_paths = report_path if isinstance(report_path, list) else [report_path]
    paragraphs = _locations("\n\n".join(_read(p, "report") for p in report_paths))
    rows: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    absent_by_source: dict[str, list[str]] = {}
    for path in claims_paths:
        for claim in load_claims(path):
            claim_id = claim.get("id")
            if not isinstance(claim_id, str) or not claim_id.strip():
                continue
            claim_id = claim_id.strip()
            if claim_id in seen:
                continue
            seen.add(claim_id)
            where = locate(claim_id, paragraphs)
            rows.append((claim_id, _summary(claim.get("claim_text")), "present-with-pointer" if where else "absent", where or "—"))
            if not where:
                absent_by_source.setdefault(path.name, []).append(claim_id)
    present = sum(1 for r in rows if r[2] == "present-with-pointer")
    absent = len(rows) - present
    lines = [
        "---",
        f"audited_synthesis: {report_paths[0]}",
        f"pipeline: {pipeline}",
        "claim_records_read: [" + ", ".join(str(p) for p in claims_paths) + "]",
        f"audit_date: {today}",
        f"present_count: {present}",
        f"absent_count: {absent}",
        "degraded: false",
        "---",
        "",
        "# Coverage Audit",
        "",
        f"Claim records audited: {len(rows)} (excluding [SWEEP ADDITION] content) | Present-with-pointer: {present} | Absent: {absent}",
        "",
        "## Coverage Pointers",
        "",
        "| Claim ID | Claim Summary | Status | Synthesis Location |",
        "|----------|---------------|--------|--------------------|",
        *[f"| {cid} | {summ} | {status} | {where} |" for cid, summ, status, where in rows],
        "",
        "## Completeness Map",
        "",
    ]
    if absent_by_source:
        for source, ids in absent_by_source.items():
            lines += [f"### {source}", f"- **Source:** {source} § {ids[0]} through {ids[-1]} ({len(ids)} absent)", f"- **Absent claim ids:** {', '.join(ids)}", ""]
    else:
        lines += ["All specialist/worker claims are present in the synthesis. No completeness gaps identified.", ""]
    return "\n".join(lines), present, absent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-reference claim ids against a synthesis and write coverage-audit.md.")
    parser.add_argument("--claims", required=True, nargs="+", type=Path, help="one or more claims JSON files")
    parser.add_argument("--report", required=True, nargs="+", type=Path, help="the final synthesis to audit (structured: the output file, then synthesis-annotations.md)")
    parser.add_argument("--out", required=True, type=Path, help="the coverage-audit.md sidecar to write")
    parser.add_argument("--pipeline", default="web", choices=["web", "repo", "structured", "notebooklm"])
    parser.add_argument("--gap-report", type=Path, default=None, help="gap report whose deepening_recommended is carried forward")
    args = parser.parse_args(argv)
    try:
        text, _present, absent = build_audit(args.claims, args.report, args.pipeline, datetime.date.today().isoformat())
        flag = gap_report_flag(args.gap_report)
    except InputError as exc:
        print(f"coverage_crossref: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(json.dumps({"sidecarPath": str(args.out), "absentClaims": absent, "deepeningRecommended": flag}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
