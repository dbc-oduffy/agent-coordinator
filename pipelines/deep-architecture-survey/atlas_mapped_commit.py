"""Record the commit a passing architecture survey mapped, as ``mapped_commit`` in the atlas index.

``atlas_mapped_commit.py --repo-root <repo> --run-id <id> --manifest <file>`` reads the run's
``capture.json`` and the workflow's saved manifest, runs the atlas checks itself, and writes the
one frontmatter line only when all pass. Prints JSON {recorded, mapped_commit, reasons}. Exit 0
recorded or already that value; 1 refused, index untouched; 2 usage error, or an index that is
unreadable or has no frontmatter.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import atlas_anchor_reciprocity  # noqa: E402
import atlas_anchor_write  # noqa: E402
import atlas_hold  # noqa: E402
import atlas_page_facts  # noqa: E402
import survey_refresh_check  # noqa: E402
from survey_select_step import (  # noqa: E402
    ATLAS_DIR, CAPTURE_NAME, CAPTURE_SCHEMA, COMMIT_ID_RE, RUN_ID_RE, _excluded, run_dir,
)

_INDEX = f"{ATLAS_DIR}/systems-index.md"
_ATTESTATION = "check-survey-attestation"
_BOM = b"\xef\xbb\xbf"
_LINK_RE = re.compile(r"\]\(\s*<?(?:\./)?([^)\s>#]+)")


def _read_object(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _valid_capture(capture: dict) -> bool:
    changed = capture.get("changed")
    if capture.get("mode") == "refresh":
        shaped = isinstance(changed, list) and all(
            isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("paged"), bool)
            for c in changed
        )
    else:
        shaped = capture.get("mode") == "first-run" and changed is None
    head = capture.get("head_sha")
    return (
        shaped
        and capture.get("schema") == CAPTURE_SCHEMA
        and isinstance(head, str) and bool(COMMIT_ID_RE.fullmatch(head))
        and isinstance(capture.get("index_path"), str)
        and isinstance(capture.get("index_sha256"), (str, type(None)))
        and _strings(capture.get("systems")) and bool(capture["systems"])
        and _strings(capture.get("narrowed"))
    )


def _capture_reasons(capture: dict) -> list[str]:
    reasons = [f"the selection was narrowed: {why}" for why in capture["narrowed"]]
    if capture["index_path"] != _INDEX:
        reasons.append(f"the capture read {capture['index_path']}, not {_INDEX}")
    return reasons


def _manifest_reasons(manifest: dict, run_id: str, capture: dict) -> list[str]:
    reasons = []
    if manifest.get("run_id") != run_id:
        reasons.append(f"the manifest is for run {manifest.get('run_id')!r}, not {run_id!r}")
    if manifest.get("mode") != capture["mode"]:
        reasons.append(f"the manifest mode is {manifest.get('mode')!r}, the capture's {capture['mode']!r}")
    if manifest.get("halted"):
        reasons.append(f"the workflow halted: {manifest['halted']}")
    for key in ("failed_census_buckets", "failed_analysis_systems"):
        if manifest.get(key):
            reasons.append(f"the manifest lists {key}: {manifest[key]}")
    unchanged = manifest.get("no_changes") is True and capture["changed"] == []
    if manifest.get("done") is not True and not unchanged:
        reasons.append("the workflow did not finish: neither done nor a no-change result over no changed system")
    if capture["mode"] == "refresh":
        named = manifest.get("changed_systems")
        expected = sorted(c["name"] for c in capture["changed"])
        if not _strings(named) or sorted(named) != expected:
            reasons.append(f"the manifest's changed_systems {named!r} differ from the capture's {expected}")
    return reasons


def _coverage_reasons(atlas: Path, index_text: str, capture: dict) -> list[str]:
    """Every captured system has a linked page, and every surveyable page was captured."""
    pages = atlas_page_facts.load_pages(atlas)
    system_dirs = atlas_page_facts.load_system_dirs(atlas)
    systems = set(capture["systems"])
    changed = None if capture["changed"] is None else {c["name"] for c in capture["changed"]}
    linked = set(_LINK_RE.findall(index_text))
    reasons = []
    for name in sorted(systems):
        page = pages.get(name)
        if page is None:
            if changed is None or name in changed:
                reasons.append(f"system {name} has no page")
        elif f"systems/{page.page_path.name}" not in linked:
            reasons.append(f"the index does not link the page of {name}")
    for name in sorted(set(pages) - systems):
        dirs = system_dirs.get(name, [])
        if not pages[name].retired and not (dirs and all(_excluded(d) for d in dirs)):
            reasons.append(f"page {name} is not among the captured systems")
    return reasons


def _rewrite_reasons(index: bytes, manifest: dict, capture: dict) -> list[str]:
    if manifest.get("done") is not True or hashlib.sha256(index).hexdigest() != capture["index_sha256"]:
        return []
    synthesis = manifest.get("synthesis")
    written = synthesis.get("artifacts_written") if isinstance(synthesis, dict) else None
    if isinstance(written, list) and any(
        isinstance(p, str) and p.replace("\\", "/").endswith(_INDEX) for p in written
    ):
        return []
    return [f"{_INDEX} is unchanged since capture and synthesis does not name it"]


def _refresh_reasons(repo_root: Path, run_id: str, capture: dict) -> list[str]:
    paged = {c["name"] for c in capture["changed"] or [] if c["paged"]}
    if not paged:
        return []
    report = survey_refresh_check.check_run(repo_root, run_id)
    if report is None:
        return ["the refresh check found no reason files"]
    reasons = [f"refresh check: {problem}" for problem in report["problems"]]
    covered = set(report["still_true"]) | {e["system"] for e in report["edited"]}
    if not reasons and (covered != paged or report["checked"] != len(paged)):
        reasons.append(f"the refresh check covered {sorted(covered)}, not the paged changed systems {sorted(paged)}")
    return reasons


def _atlas_reasons(atlas: Path) -> list[str]:
    reasons = [f"atlas check: {problem}" for problem in atlas_anchor_reciprocity.check_atlas(atlas)]
    for page in sorted((atlas / "systems").glob("*.md")):
        try:
            atlas_anchor_write.Page(page)
        except (atlas_anchor_write.Unreadable, OSError) as exc:
            reasons.append(f"page does not load: {exc}")
    return reasons


def _attestation_reasons(repo_root: Path, run) -> list[str]:
    argv = [atlas_hold._launcher(_ATTESTATION), "--repo-root", str(repo_root)]
    try:
        done = run(argv, cwd=str(repo_root))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"{_ATTESTATION} did not run: {exc}"]
    if done.returncode != 0:
        said = (done.stdout or "").strip() or (done.stderr or "").strip()
        return [f"{_ATTESTATION} exit {done.returncode}: {said}"]
    return []


def _refusals(repo_root: Path, run_id: str, manifest_path: Path, index: bytes, run) -> tuple[str | None, list[str]]:
    """(captured head, every reason not to record it)."""
    atlas = repo_root / ATLAS_DIR
    reasons = []
    capture = _read_object(run_dir(repo_root, run_id) / CAPTURE_NAME)
    if capture is None or not _valid_capture(capture):
        reasons.append("no valid capture.json for this run; a targeted run never records")
        capture = None
    manifest = _read_object(manifest_path)
    if manifest is None:
        reasons.append(f"the manifest {manifest_path} is missing or not a JSON object")
    checks = [lambda: _atlas_reasons(atlas)]
    if capture is not None:
        reasons += _capture_reasons(capture)
        checks += [
            lambda: _coverage_reasons(atlas, index.decode("utf-8", "replace"), capture),
            lambda: _refresh_reasons(repo_root, run_id, capture),
        ]
        if manifest is not None:
            reasons += _manifest_reasons(manifest, run_id, capture)
            reasons += _rewrite_reasons(index, manifest, capture)
    for check in checks:
        try:
            reasons += check()
        except (OSError, ValueError) as exc:
            reasons.append(f"an atlas check could not run: {exc}")
    reasons += _attestation_reasons(repo_root, run)
    return (capture["head_sha"] if capture else None), reasons


def _closing_line(lines: list[bytes]) -> int:
    """Index of the frontmatter's closing line; 0 when there is no frontmatter."""
    if not lines or lines[0].removeprefix(_BOM).strip() != b"---":
        return 0
    return next((i for i in range(1, len(lines)) if lines[i].strip() == b"---"), 0)


def _with_mapped_commit(index: bytes, head: str) -> bytes:
    """`index` with its mapped_commit line set, added after last_mapped when absent; other bytes kept."""
    lines = index.splitlines(keepends=True)
    end = _closing_line(lines)
    line = f'mapped_commit: "{head}"'.encode("ascii")

    def ending(i: int) -> bytes:
        return lines[i][len(lines[i].rstrip(b"\r\n")):]

    found = [i for i in range(1, end) if lines[i].startswith(b"mapped_commit:")]
    for i in found:
        lines[i] = line + ending(i)
    if not found:
        after = next((i for i in range(1, end) if lines[i].startswith(b"last_mapped:")), end - 1)
        lines.insert(after + 1, line + ending(after))
    return b"".join(lines)


def main(argv: list[str] | None = None, run=atlas_hold._run) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo-root", type=Path, default=Path.cwd())
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    args = ap.parse_args(argv)
    if not RUN_ID_RE.fullmatch(args.run_id):
        print(f"--run-id must match {RUN_ID_RE.pattern}: {args.run_id!r}", file=sys.stderr)
        return 2
    repo_root = args.repo_root.resolve()
    index_path = repo_root / _INDEX
    try:
        index = index_path.read_bytes()
    except OSError as exc:
        print(f"cannot read {_INDEX}: {exc}", file=sys.stderr)
        return 2
    if not _closing_line(index.splitlines(keepends=True)):
        print(f"{_INDEX} has no frontmatter", file=sys.stderr)
        return 2

    head, reasons = _refusals(repo_root, args.run_id, args.manifest, index, run)
    if not reasons:
        updated = _with_mapped_commit(index, head)
        if updated != index:
            try:
                atlas_anchor_write._replace(index_path, updated.decode("utf-8"))
            except (OSError, UnicodeDecodeError) as exc:
                reasons.append(f"cannot write {_INDEX}: {exc}")
    print(json.dumps({"recorded": not reasons, "mapped_commit": None if reasons else head, "reasons": reasons}))
    return 1 if reasons else 0


if __name__ == "__main__":
    sys.exit(main())
