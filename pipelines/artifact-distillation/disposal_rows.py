"""What happens to each source file of a /distill run: the deletion rows, with the engine op as guard.

Rules apply in order, first match wins, and anything not listed fails closed. Nothing here deletes.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, however this file is loaded

import path_bounds  # noqa: E402

OP_NAME = "distill.assemble_disposal_manifest"

_TRIAGE_ONLY_DIRS = ("daily-summaries", "week-changelogs", "week-changelog")
_BUILTIN_INTAKE_ROOTS = ("archive/daily-summaries", "archive/week-changelogs", "archive/release-notes")
_DEFAULT_LOG_ROOTS = ("archive/daily-summaries", "archive/release-notes")
_RESEARCH_DIRS = ("research", "notebooklm")
_JOIN_MAX_UNJOINABLE_RATE = 0.10
_COHORT_MIN_SCANNED = 0.5
_CITING_DIRS = ("docs/wiki", "docs/decisions")
_HANDOFF_DIR = "state/handoffs"
_CITED = ("ADD_SECTION", "PRIOR_HARVEST")
_JUDGED = "JUDGED:"
_CLASSIFICATIONS = ("ROUTINE", "COMMITMENT_OPEN", "BOUNDARY_RATIFICATION")
_GUARD_UNAVAILABLE = "guard-unavailable"
_NO_FATE = "FATE-PROSE-MISSING: no fate line returned by scan agent"


def _norm(path: str) -> str:
    return re.sub(r"^(\./)+", "", str(path or "").replace("\\", "/")).rstrip("/").lower()


def resolve_log_roots(raw: object) -> List[str]:
    """`raw` when it is a non-empty list of repo-relative strings, else the defaults."""
    if not isinstance(raw, list) or not raw:
        return list(_DEFAULT_LOG_ROOTS)
    ok = all(isinstance(r, str) and r and not re.match(r"^([A-Za-z]:|[\\/])", r)
             and ".." not in re.split(r"[\\/]", r) for r in raw)
    return list(raw) if ok else list(_DEFAULT_LOG_ROOTS)


def intake_root_of(path: str, log_roots: List[str]) -> str:
    """The log/intake root holding the path, else ''."""
    p = _norm(path)
    for root in [_norm(r) for r in (*_BUILTIN_INTAKE_ROOTS, *log_roots)]:
        if root and (p == root or p.startswith(f"{root}/")):
            return root
    return ""


def artifact_class_of(path: str, log_roots: List[str]) -> str:
    """The one class of an artifact path; equal to artifactClassOf in the harvest script."""
    p = _norm(path)
    if intake_root_of(p, log_roots):
        return "intake"
    if any(d in p.split("/")[:-1] for d in _TRIAGE_ONLY_DIRS):
        return "triage-only"
    if p.startswith("archive/handoffs/"):
        return "handoff"
    if p.startswith("archive/completed/"):
        return "completion"
    if p.startswith(("cross-repo/archive/", "archive/cross-repo/", "state/cross-repo/archive/")):
        return "cross-repo memo"
    if p.startswith(("archive/plans/", "archive/specs/")):
        return "plan"
    if re.search(r"(^|/)(docs/plans|archive/(?:[^/]+/)*(?:plans|specs))/", p):
        return "live-plan"
    return "unrecognised"


def _preserve_reason(path: str, cls: str, log_roots: List[str]) -> Optional[str]:
    if cls == "intake":
        return f"intake-root: {intake_root_of(path, log_roots)} is read-only log/intake, never a delete cohort"
    if cls == "triage-only":
        return "triage-only: a daily-summary or week-changelog is read-only intake, never a delete cohort"
    if cls == "live-plan":
        return ("live-plan: a live or non-top-level plan or spec is triage input, never a delete cohort; only "
                "archive/plans/ and archive/specs/ are delete-eligible")
    if any(d in _norm(path).split("/")[:-1] for d in _RESEARCH_DIRS):
        return "research: research and NotebookLM outputs are always preserved"
    if cls == "unrecognised":
        return "unrecognised-class: not a completion, plan or cross-repo memo source, fails closed"
    return None


def cross_repo_rows_from(files: List[Path], bounds: path_bounds.Bounds) -> List[dict]:
    """Rows from the cross-repo specialist's scratch files.

    ROUTINE gives a DELETE row; every other class, and every dropped memo, gives a BLOCKED row so that
    no other input can delete it. Raises ValueError, naming the file, on anything that does not parse,
    and path_bounds.PathRefusal for a file or memo_path outside `bounds`.
    """
    import yaml

    rows: List[dict] = []
    for file in files:
        def bad(why: str) -> ValueError:
            return ValueError(f"{file}: {why}")

        text = bounds.check(file, "--cross-repo-dispositions").read_text(encoding="utf-8")
        match = re.search(r"^[ \t]*---[ \t]*\n(.*?)^[ \t]*---[ \t]*$", text, re.S | re.M)
        if not match:
            raise bad("no fenced cross_repo_dispositions block")
        try:
            block = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            raise bad(f"unparseable YAML: {exc}") from exc
        if not isinstance(block, dict) or not isinstance(block.get("cross_repo_dispositions"), list):
            raise bad("cross_repo_dispositions is not a list")
        entries = block["cross_repo_dispositions"]
        dropped = block.get("dropped_memos") or []
        if not isinstance(dropped, list):
            raise bad("dropped_memos is not a list")
        if "assigned_count" in block and block["assigned_count"] != len(entries) + len(dropped):
            raise bad("assigned_count does not match the entries")
        for entry, is_dropped in [(e, False) for e in entries] + [(e, True) for e in dropped]:
            if not isinstance(entry, dict) or not isinstance(entry.get("memo_path"), str):
                raise bad(f"entry without memo_path: {entry!r}")
            bounds.check(entry["memo_path"], f"memo_path in {file}")
            if path_bounds.from_refused_sender(bounds.repo, entry["memo_path"]):
                raise bad(f"{entry['memo_path']} is from a repo /distill leaves out")
            kind = "dropped" if is_dropped else entry.get("classification")
            if not is_dropped and kind not in _CLASSIFICATIONS:
                raise bad(f"unknown classification {kind!r} for {entry['memo_path']}")
            reason = str(entry.get("reason") or "")
            rows.append({"artifact_path": entry["memo_path"],
                         "disposition": "DELETE" if kind == "ROUTINE" else "BLOCKED",
                         "reason": reason if kind == "ROUTINE" else f"cross-repo {kind}: {reason}",
                         "source_nugget_ids": []})
    return rows


def engine_op(invoke: Optional[List[str]], repo: Path,
              run: Callable = subprocess.run) -> Optional[Callable[[dict], dict]]:
    """The op callable over a resolved coordinator-invoke argv; None when there is none.

    The callable returns the reply's `result` and raises RuntimeError on any failed call.
    """
    if invoke is None:
        return None

    def call(params: dict) -> dict:
        # Params go on stdin: a long candidate list overflows the Windows command line.
        proc = run([*invoke, OP_NAME, "--params-file", "-"], input=json.dumps(params), cwd=str(repo),
                   capture_output=True, text=True, encoding="utf-8", timeout=600, env=path_bounds.child_env(),
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.returncode != 0:
            raise RuntimeError(f"{OP_NAME} exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        reply = json.loads(proc.stdout)
        result = reply.get("result") if isinstance(reply, dict) else None
        if not isinstance(result, dict) or result.get("error") or result.get("exit_code"):
            raise RuntimeError(f"{OP_NAME} failed: {proc.stdout[:300]}")
        return result

    return call


def _ask_op(op: Optional[Callable], repo: Path, run_id: str, candidates: List[str],
            bounds: path_bounds.Bounds) -> Tuple[Optional[Dict[str, Tuple[bool, str]]], Optional[str], bool]:
    """(normalised path -> (eligible, retention reason), manifest path, mass_throttle); None verdicts when
    the op did not answer in the known shape. A manifest path outside `bounds` raises PathRefusal."""
    failed = (None, None, False)
    if op is None:
        return failed
    try:
        reply = op({"run_id": run_id, "candidates": candidates})
        where, throttle = reply["disposal_manifest_path"], reply["mass_throttle"]
        manifest = json.loads(bounds.check(where, "disposal_manifest_path").read_text(encoding="utf-8"))
        if not isinstance(throttle, bool) or manifest["run_id"] != run_id or not isinstance(manifest["rows"], list):
            return failed
        verdicts: Dict[str, Tuple[bool, str]] = {}
        for row in manifest["rows"]:
            path, eligible = row["path"], row["eligible"]
            if not isinstance(path, str) or not isinstance(eligible, bool):
                return failed
            key = _norm(path)
            if key in verdicts and not verdicts[key][0]:
                continue
            verdicts[key] = (eligible, str(row.get("retention_reason") or ""))
    except path_bounds.PathRefusal:
        raise
    except Exception:  # any failure of the guard means nothing is deleted
        return failed
    return verdicts, where, throttle


def _texts_under(repo: Path, rel: str, pattern: str, bounds: path_bounds.Bounds) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for f in sorted((repo / rel).rglob(pattern)):
        if not f.is_file():
            continue
        name = f.relative_to(repo).as_posix()
        text = bounds.check(f.absolute(), name).read_text(encoding="utf-8", errors="replace")
        out.append((name, text.replace("\\", "/")))
    return out


def _mentions(text: str, needle: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(needle)}(?![\w-])", text) is not None


def _join(files: List[str], dispositions: List[dict]) -> Tuple[Dict[str, List[dict]], bool]:
    """(file -> its nugget rows, whether the join failed); a unique basename repairs a shortened source."""
    by_base: Dict[str, Optional[str]] = {}
    for f in files:
        base = f.rsplit("/", 1)[-1]
        by_base[base] = None if base in by_base else f
    known = set(files)
    nuggets: Dict[str, List[dict]] = {}
    sources, unjoinable = set(), set()
    for row in dispositions:
        source = str(row.get("source") or "").replace("\\", "/")
        if not source:
            continue
        sources.add(source)
        target = source if source in known else by_base.get(source.rsplit("/", 1)[-1])
        if target is None:
            unjoinable.add(source)
        else:
            nuggets.setdefault(target, []).append(row)
    if not sources:
        return nuggets, bool(files)
    return nuggets, len(unjoinable) / len(sources) > _JOIN_MAX_UNJOINABLE_RATE


def assemble(repo: Path, run_id: str, files: List, dispositions: List[dict], scanned, log_roots,
             cross_repo_rows: List[dict], unresolved_sources, op: Optional[Callable[[dict], dict]],
             bounds: path_bounds.Bounds) -> dict:
    """{status, rows, log_rows, op_manifest, mass_throttle} for one run.

    `files`: the scope's repo-relative paths, each a str or {path, fate}. `dispositions`: one
    {nugget_id, source, disposition} per nugget, settled ones included as PRIOR_HARVEST; a held nugget
    adds a row with disposition "held". Only ADD_SECTION, PRIOR_HARVEST and JUDGED:* count as harvested.
    `scanned`: paths a scan read or prepare classified. `op`: see engine_op; it is called even with no
    candidate, so an earlier assembly's file is replaced.

    A row is {artifact_path, disposition, reason, source_nugget_ids, citation_target?, citation_written?}.
    status is `ran`, `suppressed` (join integrity failed) or `guard-unavailable`. Raises
    path_bounds.PathRefusal for a scope file, cross-repo path, read page or op manifest outside `bounds`.
    """
    repo = Path(repo)
    fates: Dict[str, str] = {}
    paths: List[str] = []
    for entry in files:
        path = str(entry["path"] if isinstance(entry, dict) else entry).replace("\\", "/")
        paths.append(path)
        if isinstance(entry, dict) and entry.get("fate"):
            fates[path] = entry["fate"]
    paths = list(dict.fromkeys(paths))
    for path in paths:
        bounds.check(path, "scope file")
    for row in cross_repo_rows:
        bounds.check(row["artifact_path"], "cross-repo memo_path")
    roots = resolve_log_roots(log_roots)
    scanned = {str(p).replace("\\", "/") for p in scanned}
    nuggets, join_failed = _join(paths, dispositions)
    unresolved = {_norm(p) for p in unresolved_sources}

    cross: Dict[str, dict] = {}
    cross_paths: Dict[str, str] = {}
    for row in cross_repo_rows:
        key = _norm(row["artifact_path"])
        if key not in cross or row["disposition"] != "DELETE":
            cross[key] = row
        cross_paths.setdefault(key, str(row["artifact_path"]).replace("\\", "/"))
    in_scope = {_norm(p) for p in paths}
    everything = paths + [p for k, p in cross_paths.items() if k not in in_scope]

    cohorts: Dict[str, List[int]] = {}
    for path in paths:
        counts = cohorts.setdefault(artifact_class_of(path, roots), [0, 0])
        counts[0] += path in scanned
        counts[1] += 1
    thin = {cls for cls, (read, total) in cohorts.items() if read / total < _COHORT_MIN_SCANNED}

    citing = [entry for d in _CITING_DIRS for entry in _texts_under(repo, d, "*.md", bounds)]
    handoffs = _texts_under(repo, _HANDOFF_DIR, "*", bounds)

    rows: List[dict] = []
    log_rows: List[dict] = []
    pending: Dict[str, dict] = {}

    def settle(path: str, disposition: str, reason: str) -> None:
        rows.append({"artifact_path": path, "disposition": disposition, "reason": reason, "source_nugget_ids": []})

    for path in everything:
        if path_bounds.from_refused_sender(repo, path):
            settle(path, "PRESERVE", "left-out: on this machine /distill leaves this document out")
            continue
        own = nuggets.get(path, [])
        states = [str(n.get("disposition")) for n in own]
        cited = any(s in _CITED for s in states)
        unharvested = any(s not in _CITED and not s.startswith(_JUDGED) for s in states)
        if path in paths:
            if path not in scanned:
                fate_kind, cause = "SKIP", "batch-never-scanned"
            elif cited:
                fate_kind, cause = "DISTILLED", None
            elif unharvested:
                fate_kind, cause = "SKIP", "nuggets-not-harvested"
            else:
                fate_kind, cause = "EPHEMERAL", None
            fate = fates.get(path, _NO_FATE)
            if cited:
                # external-constraint: warp.consumed_cleanup holds a DISTILLED run whose fate names no docs/wiki page.
                pages = [name for name, text in citing if name.startswith("docs/wiki/") and _mentions(text, path)]
                fate += f" Wiki: {', '.join(pages)}" if pages else ""
            log_rows.append({"path": path, "disposition": fate_kind, "fate": fate,
                             **({"skip_cause": cause} if cause else {})})

        cls = artifact_class_of(path, roots)
        special = cross.get(_norm(path))
        if cls == "handoff":
            continue
        preserve = _preserve_reason(path, cls, roots)
        if preserve:
            settle(path, "PRESERVE", preserve)
        elif special is not None and special["disposition"] != "DELETE":
            settle(path, "BLOCKED", special["reason"])
        elif join_failed:
            settle(path, "SEND_BACK", "join integrity failed: nugget sources do not match the scope files")
        elif path in paths and cls in thin:
            settle(path, "SEND_BACK", f"under half of the {cls} cohort was scanned")
        elif unharvested or (special is None and path not in scanned):
            if path in paths and path not in scanned:
                settle(path, "SEND_BACK", "batch never scanned")
            else:
                settle(path, "SEND_BACK", "scanned, but not all of its nuggets landed in a wiki op")
        else:
            page = next((name for name, text in citing if _mentions(text, path)), None)
            if page is None:
                settle(path, "SEND_BACK", "no docs/wiki or docs/decisions page cites it")
            elif any(_mentions(text, path) or _mentions(text, path.rsplit("/", 1)[-1]) for _, text in handoffs):
                settle(path, "BLOCKED", "named by a file under state/handoffs/")
            elif _norm(path) in unresolved:
                settle(path, "BLOCKED", "source of an unresolved contradiction")
            else:
                pending[path] = {
                    "artifact_path": path, "disposition": "BLOCKED", "reason": _GUARD_UNAVAILABLE,
                    "source_nugget_ids": [str(n["nugget_id"]) for n in own if n.get("nugget_id")],
                    "citation_target": page, "citation_written": True}
                rows.append(pending[path])

    verdicts, op_manifest, mass_throttle = _ask_op(op, repo, run_id, list(pending), bounds)
    for path, row in pending.items():
        eligible, why = (verdicts or {}).get(_norm(path), (False, None))
        if eligible:
            row["disposition"] = "DELETE"
            row["reason"] = ((cross.get(_norm(path)) or {}).get("reason")
                             or "harvested, cited and eligible under the delete guard")
            continue
        row["reason"] = why or _GUARD_UNAVAILABLE
        row["source_nugget_ids"] = []
        del row["citation_target"], row["citation_written"]

    if verdicts is None:
        status = "guard-unavailable"
    else:
        status = "suppressed" if join_failed else "ran"
    return {"status": status, "rows": rows, "log_rows": log_rows, "op_manifest": op_manifest,
            "mass_throttle": mass_throttle}
