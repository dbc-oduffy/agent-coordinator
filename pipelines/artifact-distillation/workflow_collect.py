"""Collect a distill-harvest Workflow's agent returns from the runtime journal into run-directory files."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, however this file is loaded

import path_bounds  # noqa: E402

_SYNTH_LABEL = re.compile(r"synth-(\d+)")
_REENTRY_LABEL = re.compile(r"reentry-r(\d+)-synth-(\d+)")


_TERMINAL_TYPES = ("EPHEMERAL", "ALREADY_CAPTURED", "PRESERVE")
_MALFORMED_TAG = re.compile(r"[,;|]|^\s|\s$")


class CollectRefusal(Exception):
    """The journal cannot give a complete result; `code` is the halt name. Nothing has been written."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _journal_rows(path: Path) -> List[dict]:
    try:
        lines = path.read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeDecodeError) as exc:
        raise CollectRefusal("journal-unreadable", f"{path}: {exc}") from exc
    rows = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("not an object")
        except ValueError as exc:
            # No newline after it: the writer was cut off mid-line.
            if number == len(lines):
                break
            raise CollectRefusal("journal-malformed", f"{path} line {number}: {exc}") from exc
        rows.append(row)
    return rows


def _agent_results(transcript_dirs: Sequence[Union[str, Path]]) -> Dict[str, object]:
    """Label -> result over the journals in the order given; the last result for a label wins. A later journal
    may replay a result whose `started` row only an earlier one holds, so the label map is shared."""
    labels: Dict[str, str] = {}
    results: Dict[str, object] = {}
    for directory in transcript_dirs:
        for row in _journal_rows(Path(directory) / "journal.jsonl"):
            agent = row.get("agentId")
            if not isinstance(agent, str):
                continue
            if row.get("type") == "started" and isinstance(row.get("label"), str):
                labels[agent] = row["label"]
            elif row.get("type") == "result" and agent in labels:
                results[labels[agent]] = row.get("result")
    return results


def _load_prepared(repo: Path, prepared: Union[dict, str, Path]) -> dict:
    if isinstance(prepared, dict):
        return prepared
    spec = importlib.util.spec_from_file_location("_distill_driver_for_collect",
                                                  Path(__file__).with_name("distill_mechanical.py"))
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver.read_prepared(repo / prepared)


def _scan_nuggets(prepared: dict, agents: Dict[str, object]) -> List[dict]:
    """The carry-forward nuggets of a scan-only run, each tagged with its cluster key, under the harvest
    script's accept, source-repair and tag-census rules. A batch's last passing attempt is the one read."""
    batches = prepared.get("batches") or []
    by_base: Dict[str, Optional[str]] = {}
    for batch in batches:
        for path in batch.get("files") or []:
            base = path.split("/")[-1]
            by_base[base] = None if base in by_base else path
    out: List[dict] = []
    for batch in batches:
        files = set(batch.get("files") or [])
        label = re.compile(re.escape(str(batch.get("batchId"))) + r"(-r\d+)?")
        for key in sorted((k for k in agents if label.fullmatch(k)), key=lambda k: (len(k), k), reverse=True):
            found = agents[key].get("nuggets") if isinstance(agents[key], dict) else None
            if not isinstance(found, list):
                continue
            rows = [n for n in found if isinstance(n, dict)]
            sources = [n.get("source") if n.get("source") in files
                       else by_base.get(str(n.get("source") or "").split("/")[-1]) for n in rows]
            incomplete = sum(1 for n in rows if not all(str(n.get(f) or "").strip()
                                                        for f in ("id", "type", "source", "content")))
            if incomplete > len(rows) / 2 or sum(1 for s in sources if s not in files) > len(rows) / 2:
                continue
            for n in rows:
                if n.get("type") in _TERMINAL_TYPES or not str(n.get("content") or "").strip():
                    continue
                if n.get("system_tag") and _MALFORMED_TAG.search(n["system_tag"]):
                    continue
                source = n.get("source")
                if source and source not in files:
                    source = by_base.get(source.split("/")[-1]) or source
                out.append({**n, "source": source,
                            "tag": n.get("system_tag") or n.get("topic") or "uncategorized"})
            break
    return out


def _slug(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def _harvested_hashes(prepared: dict, returns: List[object]) -> Dict[str, str]:
    """Source hash per topic that produced a page: the harvest script's deriveSynthResults +
    buildPromoteManifest rule before any splice report exists."""
    ops: Dict[str, List[dict]] = {}
    for ret in returns:
        for topic in (ret.get("topics") if isinstance(ret, dict) else None) or []:
            if isinstance(topic, dict) and isinstance(topic.get("topic_key"), str):
                ops.setdefault(_slug(topic["topic_key"]), []).extend(topic.get("ops") or [])
    units: Dict[str, set] = {}
    for payload in (prepared.get("synth") or {}).get("payloads") or []:
        for topic in (payload or {}).get("topics") or []:
            if topic and topic.get("topic_key"):
                ids = units.setdefault(_slug(topic["topic_key"]), set())
                ids.update(n["id"] for n in topic.get("nuggets") or [] if n and n.get("id"))
                ids.update(topic.get("cite_ids") or [])
    sources = prepared.get("sourceHashes") or {}
    shard = prepared.get("launchShard")
    skip_unchanged = not (shard and shard.get("index", 0) >= 1)
    out: Dict[str, str] = {}
    for cluster in prepared.get("clusters") or []:
        key = cluster["topicKey"]
        source = sources.get(key) or {}
        if not source.get("sha256") or (skip_unchanged and source.get("unchanged") is True):
            continue
        slug = _slug(key)
        ids = {n["id"] for n in cluster.get("nuggets") or [] if n and n.get("id")}
        carried = [u for u, held in units.items() if u == slug or ids & held] if units else [slug]
        cited = any(ids & set((op or {}).get("cites") or []) for u in carried for op in ops.get(u, []))
        own_page = not slug.startswith("nugget-") and slug in carried and bool(ops.get(slug))
        if cited or own_page:
            out[key] = source["sha256"]
    return out


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def collect(repo: Union[str, Path], run_id: str, transcript_dirs: Sequence[Union[str, Path]],
            prepared: Union[dict, str, Path], out_dir: Union[str, Path], leg: int) -> dict:
    """Write workflow-result.json, finalize-manifest.json and, when re-entry ran, reentry-manifest.json under
    `out_dir`; return {status, result_path, manifest_path, counts} (plus reentry_manifest_path, and nuggets_path,
    the input of `prepare --nuggets`, when a leg-1 prepared carries no clusters), no agent text.

    `prepared` is the dict `distill_mechanical.read_prepared` returns, or a prepared file's path. `leg` is 1 or
    2, never inferred from the number of directories: a resumed leg-1 run also has two. A sharded prepared
    suffixes every file name -NN. Raises CollectRefusal."""
    if leg not in (1, 2):
        raise CollectRefusal("unusable-input", f"leg must be 1 or 2, got {leg!r}")
    if not transcript_dirs:
        raise CollectRefusal("unusable-input", "no transcript directory given")
    repo = Path(repo)
    try:
        bounds = path_bounds.Bounds(repo, out_dir)
        # A relative transcript folder is read against the current folder, not the repo.
        transcripts = [bounds.transcript(Path(d).absolute()) for d in transcript_dirs]
        if not isinstance(prepared, dict):
            prepared = bounds.check(prepared, "--prepared")
        prepared = _load_prepared(repo, prepared)
        bounds.repo_root(prepared.get("repoRoot"))
    except path_bounds.PathRefusal as refusal:
        raise CollectRefusal(refusal.code, refusal.detail) from refusal
    agents = _agent_results(transcripts)
    shard = prepared.get("launchShard")
    wiki_dirs = prepared.get("wikiDirs") or ["docs/wiki"]
    manifest: dict = {"run_id": run_id, "files": [], "hashes": {}, "wikiDirs": wiki_dirs}
    if shard:
        manifest["shard"] = shard
    if leg == 2:
        manifest["leg"] = 2
    else:
        count = len((prepared.get("synth") or {}).get("payloads") or [])
        labels = [f"synth-{i + 1}" for i in range(count)]
        missing = [label for label in labels if not agents.get(label)]
        if missing:
            raise CollectRefusal("synth-result-missing", f"no journaled result for {', '.join(missing)}")
        manifest["synth_results"] = [agents[label] for label in labels]
        manifest["hashes"] = _harvested_hashes(prepared, manifest["synth_results"])

    reentry_labels = sorted((int(m.group(1)), int(m.group(2)), label) for label, m in
                            ((label, _REENTRY_LABEL.fullmatch(label)) for label in agents) if m and agents[label])
    reentry = [agents[label] for _, _, label in reentry_labels]

    suffix = f"-{shard['index']:02d}" if shard else ""
    out = repo / out_dir
    result_path = out / f"workflow-result{suffix}.json"
    manifest_path = out / f"finalize-manifest{suffix}.json"
    _write_json(result_path, {"run_id": run_id, "agents": agents, "promote_manifest": manifest})
    _write_json(manifest_path, manifest)
    reply = {
        "status": "ok",
        "result_path": result_path.as_posix(),
        "manifest_path": manifest_path.as_posix(),
        "counts": {
            "agents": len(agents),
            "synth_results": sum(1 for label in agents if _SYNTH_LABEL.fullmatch(label) and agents[label]),
            "reentry_synth_results": len(reentry),
            "hashes": len(manifest["hashes"]),
        },
    }
    if reentry:
        reentry_path = out / f"reentry-manifest{suffix}.json"
        # leg 2: finalize must keep leg 1's splice report and apply the unresolved-contradiction blocks.
        _write_json(reentry_path, {"run_id": run_id, "files": [], "synth_results": reentry, "hashes": {},
                                   "wikiDirs": wiki_dirs, "leg": 2})
        reply["reentry_manifest_path"] = reentry_path.as_posix()
    nuggets = _scan_nuggets(prepared, agents) if leg == 1 and not prepared.get("clusters") else []
    if nuggets:
        nuggets_path = out / f"scan-nuggets{suffix}.json"
        _write_json(nuggets_path, {"nuggets": nuggets})
        reply["nuggets_path"] = nuggets_path.as_posix()
        reply["counts"]["scan_nuggets"] = len(nuggets)
    return reply
