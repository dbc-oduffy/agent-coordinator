"""Check what a refresh's page agents did to the atlas pages they were given.

Reads each `reasons/<n>.json` in the run directory, then compares the page with the
copy taken at selection and with the agent's outcome file. A section runs from one
`## ` heading outside a code fence to the next; text before the first is
`(preamble)`. Sections compare as bytes, frontmatter key by key.

Prints JSON {checked, still_true, edited: [{system, sections_changed}], problems}.
Exit 0 clean; 1 problems; 2 a usage error or no reason files.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from atlas_anchor_reciprocity import parse_frontmatter  # noqa: E402
from atlas_anchor_write import _COUNT_KEY, _LIST_KEYS  # noqa: E402
from survey_select_step import RUN_ID_RE, run_dir  # noqa: E402

# external_dependencies is read by the anchor writer and never written by it.
_WRITTEN_KEYS = frozenset((*_LIST_KEYS, _COUNT_KEY)) - {"dependencies", "external_dependencies"}
_PREAMBLE = "(preamble)"
_COMMENTS = "(frontmatter comments)"
_KEY = re.compile(rb"^([A-Za-z0-9_.-]+):")
_FENCE = re.compile(rb"^ {0,3}(`{3,}|~{3,})(.*)$", re.DOTALL)
_BOM = b"\xef\xbb\xbf"


def _split_page(data: bytes) -> tuple[list[bytes], list[bytes]]:
    """(frontmatter lines, body lines); the frontmatter is empty when the page has none."""
    lines = data.splitlines(keepends=True)
    if lines and lines[0].removeprefix(_BOM).strip() == b"---":
        for i in range(1, len(lines)):
            if lines[i].strip() == b"---":
                return lines[: i + 1], lines[i + 1 :]
    return [], lines


def _sections(body: list[bytes]) -> dict[str, list[bytes]]:
    """Section name -> the bytes of every section carrying that name, in page order."""
    chunks: list[tuple[str, list[bytes]]] = [(_PREAMBLE, [])]
    fence = b""
    for line in body:
        mark = _FENCE.match(line)
        if fence:
            if mark and mark.group(1).startswith(fence) and not mark.group(2).strip():
                fence = b""
        elif mark:
            fence = mark.group(1)
        elif line.startswith(b"## "):
            chunks.append((_heading(line.decode("utf-8", "replace")), []))
        chunks[-1][1].append(line)
    found: dict[str, list[bytes]] = {}
    for name, lines in chunks:
        if lines:
            found.setdefault(name, []).append(b"".join(lines))
    return found


def _heading(text: str) -> str:
    return text.strip().removeprefix("## ").strip()


def _key_blocks(front: list[bytes]) -> dict[str, bytes]:
    """Top-level key -> its raw lines; delimiters and comments between keys have their own entries."""
    if not front:
        return {}
    blocks: dict[str, list[bytes]] = {"(frontmatter delimiters)": [front[0], front[-1]]}
    key = ""
    pending: list[bytes] = []
    for line in front[1:-1]:
        match = _KEY.match(line)
        if match is None and (not line.strip() or line.lstrip().startswith(b"#")):
            pending.append(line)
            continue
        if match:
            key = match.group(1).decode("ascii")
            blocks.setdefault(_COMMENTS, []).extend(pending)
        else:
            blocks.setdefault(key, []).extend(pending)
        pending = []
        blocks.setdefault(key, []).append(line)
    blocks.setdefault(_COMMENTS, []).extend(pending)
    return {name: b"".join(lines) for name, lines in blocks.items() if lines}


def _values(front: list[bytes], key: str) -> list[str]:
    value = parse_frontmatter(b"".join(front).removeprefix(_BOM).decode("utf-8", "replace")).get(key)
    return [v.strip() for v in value if v.strip()] if isinstance(value, list) else []


def _paged_names(systems_dir: Path) -> set[str]:
    names = set()
    for page in systems_dir.glob("*.md"):
        fm = parse_frontmatter(page.read_text(encoding="utf-8-sig", errors="replace"))
        names.add(str(fm.get("system") or page.stem))
    return names


def _only_paging_moved(before: list[bytes], after: list[bytes], systems_dir: Path) -> bool:
    """Whether `dependencies` changed only as the anchor writer changes it: a system with no page
    moved out to `unpaged_dependencies`, one whose page now exists moved back in at the end."""
    old = _values(before, "dependencies")
    new = _values(after, "dependencies")
    out, back = set(old) - set(new), [d for d in new if d not in old]
    paged = _paged_names(systems_dir)
    return (
        bool(out or back)
        and new == list(dict.fromkeys([d for d in old if d not in out] + back))
        and out <= set(_values(after, "unpaged_dependencies"))
        and not out & paged
        and set(back) <= set(_values(before, "unpaged_dependencies")) & paged
        and not set(back) & set(_values(after, "unpaged_dependencies"))
    )


def _answer_problems(reasons: list, outcome: dict) -> list[str]:
    answers = outcome.get("answers")
    if not isinstance(answers, list):
        return ["outcome file has no answers list"]
    problems = []
    seen: set[int] = set()
    for answer in answers:
        index = answer.get("index") if isinstance(answer, dict) else None
        if type(index) is not int or not 0 <= index < len(reasons):
            problems.append(f"answer index out of range: {index!r}")
            continue
        if index in seen:
            problems.append(f"reason {index} is answered twice")
        seen.add(index)
        if answer.get("verdict") not in ("still-true", "page-changed"):
            problems.append(f"reason {index} has no still-true or page-changed verdict")
        evidence = answer.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            problems.append(f"reason {index} has no evidence")
    missing = [str(i) for i in range(len(reasons)) if i not in seen]
    if missing:
        problems.append(f"no answer for reason(s) {', '.join(missing)}")
    return problems


def check_page(repo_root: Path, entry: dict) -> tuple[str | None, list[str], list[str]]:
    """(outcome, changed section names, problems) for one reason file's content."""
    paths = {}
    for key in ("page_before_path", "page_path", "outcome_path"):
        if not isinstance(entry.get(key), str) or not entry[key]:
            return None, [], [f"reason file has no {key}"]
        paths[key] = repo_root / entry[key]
    if not isinstance(entry.get("reasons"), list):
        return None, [], ["reason file has no reasons list"]
    try:
        before = paths["page_before_path"].read_bytes()
        after = paths["page_path"].read_bytes()
    except OSError as exc:
        return None, [], [f"cannot read the page or its copy: {exc}"]

    old_front, old_body = _split_page(before)
    new_front, new_body = _split_page(after)
    old_sections, new_sections = _sections(old_body), _sections(new_body)
    changed = [
        name
        for name in dict.fromkeys([*old_sections, *new_sections])
        if old_sections.get(name) != new_sections.get(name)
    ]
    old_keys, new_keys = _key_blocks(old_front), _key_blocks(new_front)
    changed_keys = sorted(k for k in {*old_keys, *new_keys} if old_keys.get(k) != new_keys.get(k))

    problems = []
    if "last_attested" in changed_keys:
        problems.append("last_attested changed")
    kept_old = [name for name in old_sections if name in new_sections]
    kept_new = [name for name in new_sections if name in old_sections]
    if kept_old != kept_new or (not changed and b"".join(old_body) != b"".join(new_body)):
        problems.append("sections were reordered")

    try:
        outcome = json.loads(paths["outcome_path"].read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return None, changed, problems + [f"outcome file is missing or unreadable: {exc}"]
    if not isinstance(outcome, dict) or outcome.get("outcome") not in ("edited", "still-true"):
        return None, changed, problems + ["outcome file does not say edited or still-true"]
    kind = outcome["outcome"]
    problems += _answer_problems(entry["reasons"], outcome)

    named = outcome.get("sections_edited")
    named = {_heading(n) for n in named if isinstance(n, str)} if isinstance(named, list) else set()

    if kind == "still-true":
        problems += [f"still-true but section changed: {name}" for name in changed]
        for key in changed_keys:
            if key in _WRITTEN_KEYS or key == "last_attested":
                continue
            if key == "dependencies" and _only_paging_moved(old_front, new_front, paths["page_path"].parent):
                continue
            problems.append(f"still-true but frontmatter changed: {key}")
        answers = outcome.get("answers")
        if isinstance(answers, list) and any(
            isinstance(a, dict) and a.get("verdict") == "page-changed" for a in answers
        ):
            problems.append("outcome is still-true but an answer says page-changed")
    else:
        problems += [
            f"section changed but not named in sections_edited: {name}"
            for name in changed
            if name not in named
        ]
        if before == after:
            problems.append("outcome is edited but the page did not change")
    return kind, changed, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo-root", type=Path, default=Path.cwd())
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args(argv)
    if not RUN_ID_RE.fullmatch(args.run_id):
        print(f"--run-id must match {RUN_ID_RE.pattern}: {args.run_id!r}", file=sys.stderr)
        return 2
    repo_root = args.repo_root.resolve()
    report = check_run(repo_root, args.run_id)
    if report is None:
        print(f"no reason files under {run_dir(repo_root, args.run_id) / 'reasons'}", file=sys.stderr)
        return 2
    print(json.dumps(report))
    return 1 if report["problems"] else 0


def check_run(repo_root: Path, run_id: str) -> dict | None:
    """The {checked, still_true, edited, problems} report over a run; None when it has no reason files."""
    files = sorted((run_dir(repo_root, run_id) / "reasons").glob("*.json"))
    if not files:
        return None

    report: dict = {"checked": 0, "still_true": [], "edited": [], "problems": []}
    for path in files:
        try:
            entry = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            report["problems"].append(f"{path.name}: unreadable reason file: {exc}")
            continue
        if not isinstance(entry, dict):
            report["problems"].append(f"{path.name}: reason file is not an object")
            continue
        system = str(entry.get("system") or path.name)
        kind, changed, problems = check_page(repo_root, entry)
        report["checked"] += 1
        if kind == "still-true":
            report["still_true"].append(system)
        elif kind == "edited":
            report["edited"].append({"system": system, "sections_changed": changed})
        report["problems"] += [f"{system}: {problem}" for problem in problems]
    return report


if __name__ == "__main__":
    sys.exit(main())
