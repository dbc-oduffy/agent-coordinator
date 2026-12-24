"""Deterministic driver for the mechanical /distill phases; no agent is ever spawned.

  prepare  --repo-root R --input-file F [--nuggets N.json] [--verdicts V.json]
           [--run-id ID] [--out-dir D] [--store PATH] [--pointer-index INDEX.jsonl]
      Loads the distill.scope manifest and its batch / slug shards, validates the declared
      counts, lifts Work Completed / Architectural Decisions / Systems Affected bullets of every
      batch file into tagged nuggets, runs the Phase 2.5 judgment precheck (prepared.judgmentPrecheck:
      sidecars_seen, distinct_eligible_plans, existing_judgment_entries, dispatch), groups nuggets into clusters by topic key, hashes each cluster's sources, and
      runs the candidates batch. Writes <out-dir>/prepared.json (the Workflow's inline input).
      Without --nuggets the load half still runs and clusters stay empty. Also writes
      <out-dir>/synth-batch-NN.json (per topic: curated nuggets, page heading outline and gotcha
      one-liners, packed up to SYNTH_BATCH_BYTES, at most MAX_SYNTH_CALLS of them) and <out-dir>/topics/<slug>.json
      (one topic's context) for single-turn schema synth calls (SYNTH_SCHEMA). prepared.synth.payloads holds
      the batches inline; topics past the last batch are prepared.synth.deferred_topics.
      A launch over the cap is sharded (prepared-NN.json, shards.json); a scope sharding cannot fit is cut
      by files into sibling child runs <run-id>-b1, -b2, ..., listed in <out-dir>/launch-batches.json.

  collect  --repo-root R --run-id ID --leg {1,2} --transcript-dir D [--transcript-dir D2 ...]
           [--prepared F] [--out-dir D]
      Writes workflow-result.json and finalize-manifest.json from the Workflow journal; prints paths and counts.
      prepare also takes --cross-repo-dispositions FILE (repeatable), stored as prepared.crossRepoDispositions.

  finalize --repo-root R --manifest M.json [--manifest M2.json ...] [--run-id ID] [--out-dir D] [--store PATH]
           [--dry-run] [--no-archive] [--no-scratch] [--invoke-bin PATH]
      manifest: {"run_id", "files": [{"staged", "target", "topic_key", "homed"?}],
      "hashes": {topic_key: sha256}, "deletions": [{"artifact_path", "citation_target"}],
      "archive": [{"src", "dst"}], "synth_results"?: [synth JSON objects or paths], "prepared"?: path}.
      A sharded prepare takes one --manifest per shard (each carries its `shard` marker); they merge into
      <out-dir>/merged-manifest.json against <out-dir>/shards.json and splice against the shard files.
      Runs, in order: synth splice into staged pages (cite-checked; a returned decision_records item is
      rejected as decision-records-not-accepted), the decision-target refusal (a files row under docs/decisions
      or coordinator/docs/decisions halts the run as decision-target-refused before promote), promote collision check, promote, the leg-2 inputs
      (<out-dir>/promoted.json and splice-report.json, named under report.leg2),
      verify-citations, archive moves, the fleet.scratch_hygiene scratch drop, and
      DIRECTORY_GUIDE index regen. Each newly minted page also gets its entry in the covering _index.md (where the
      wiki dir has one) and, under coordinator/docs/wiki/ in a repo with the doctrine rule-class register, an
      unclassified register row, as does each index file it creates there (report.needs_classification, for the
      EM to classify); a failure in either step halts as page-registration-failed (report.failures), a refused
      file as its refusal code. commit_paths lists every file so changed. Writes <out-dir>/finalize-report.json.

Promote and verify-citations run the engine-authored coordinator/bin scripts by subprocess.
prepare, collect and finalize check every data path they are given or read before the first write (path_bounds;
--invoke-bin names a program and is run as given);
a path outside the repo and the run folder halts as path-escapes-repo, except that --transcript-dir may name this
repo's own project folder under the Claude config folder. Three refusals are known only later: the
guard op's manifest and an _index.md part link, both read after pages are promoted, and a cut beside an outside
--out-dir.

  rebase-prepared --repo-root R --input-file F --sha256 H
      Copies a prepared file from another machine's run into this repo's run folder, its paths rewritten.
      --input-file may lie outside the repo, but never in a repo on the refusal list. Halts as refused-sender
      when it or a sidecar names a document from a repo this machine leaves out.

  check-allowed --repo-root R
      Run before anything reads the repo: halts when the repo is on distill.refused_repos, and prints how
      many repos, senders and words are left out, and which run folders are links.

  memos --repo-root R --list-file F
      Reads memo paths, one per line (F "-" is stdin), and prints {memos, left_out}: the ones a cross-repo
      specialist may be given, and the ones from a repo this machine leaves out.

  check-run --repo-root R --run-id ID --input-file F --transcript-dir D [--transcript-dir D2] [--out-dir O]
      After a run: halts as run-check-failed when an agent opened a file the run did not give it, or a transcript,
      run file or committed page names a repo this machine leaves out. Prints places, never text (run_check).

Exit 0 ok, 1 a phase halted (report names it), 2 unusable input. The prepare and finalize reports carry
agent_spawns: 0 and per-phase wall seconds; an error line carries only status, halted and detail.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import sys
import types
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Dict, List, Optional, Tuple, Union

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, however this file is loaded

import claim_check  # noqa: E402
import disposal_rows  # noqa: E402
import mechanical_disposition  # noqa: E402
import path_bounds  # noqa: E402
import run_check  # noqa: E402
import workflow_collect  # noqa: E402

BIN_DIR = Path(__file__).resolve().parents[2] / "bin"
PROMOTE_SCRIPT = "distill-promote-staged.py"
CANDIDATES_SCRIPT = "distill-candidates-batch.py"
DEFAULT_STORE = "state/distillation-source-hashes.json"
# external-constraint: engine-gap run 8b3057 shared scratch-and-build helper not shipped; swap this literal root for it, no local resolver.
SCRATCH_ROOT = "state/scratch/artifact-distillation"
INVOKE_NAME = "coordinator-invoke"
# The Workflow runner's launch cap; the same figure as dispatch_emit/emit.py _WORKFLOW_SCRIPT_BYTE_CAP.
# Kept local: this pipeline never imports the engine.
LAUNCH_CAP_BYTES = 524288
LAUNCH_MARGIN_BYTES = 32768  # headroom a launch keeps under the cap for launch_args and growth
_RUN_ID_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]*$")
_GUIDE_ROW = re.compile(r"^\|\s*\[([^\]\n]*)\]\(([^)\n]+\.md)\)\s*\|")
_GUIDE_SEP = re.compile(r"^\|\s*:?-{3,}:?\s*\|")
_H1 = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)


class DriverError(Exception):
    """A phase cannot proceed; `code` is the halt name carried into the report."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def slugify(text: str) -> str:
    """Same canonical slug as the Workflow's slugifyTopic."""
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d-%Hh%M")


def check_run_id(run_id: str) -> str:
    if not _RUN_ID_RE.match(run_id or ""):
        raise DriverError("bad-run-id", f"run id {run_id!r} must be a plain token")
    return run_id


def inside(repo: Path, rel: str) -> Path:
    """`repo / rel`, refusing absolute paths, parent escapes and links that leave `repo`."""
    norm = str(rel).replace("\\", "/")
    parts = norm.split("/")
    if not norm or norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or ".." in parts:
        raise DriverError(path_bounds.ESCAPES, f"{rel!r} is not a repo-relative path")
    if not path_bounds.contained(repo, repo / norm):
        raise DriverError(path_bounds.ESCAPES, f"{rel!r} resolves outside {str(repo)!r}")
    if path_bounds.refusals().holding((repo / norm).resolve()) is not None:
        raise DriverError(path_bounds.ESCAPES, f"{rel!r} is in a repo on {path_bounds.REFUSAL_KEY}")
    return repo / norm


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DriverError("unusable-input", f"{path}: {exc}") from exc


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_cmd(argv: List[str], cwd: Path, timeout: int = 600) -> subprocess.CompletedProcess:
    return path_bounds.run_program(argv, cwd, timeout=timeout)


# --------------------------------------------------------------------------- load

def load_input(manifest_path: Path) -> dict:
    """Merge a distill.scope manifest with its shards, enforcing the declared counts."""
    manifest = read_json(manifest_path)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("batchFiles"), list) \
            or not isinstance(manifest.get("slugShardFiles"), list):
        sibling = manifest_path.parent / "workflow-input.json"
        where = sibling.as_posix() if sibling != manifest_path and sibling.is_file() else "workflow-input.json"
        raise DriverError("not-a-manifest",
                          f"{manifest_path} needs batchFiles and slugShardFiles; pass {where}")
    base = manifest_path.parent
    batches: List[dict] = []
    for rel in manifest["batchFiles"]:
        b = read_json(inside(base, rel))
        files = b.get("files") if isinstance(b, dict) else None
        if not isinstance(files, list) or b.get("file_count") != len(files):
            raise DriverError("input-count-mismatch", f"batch file {rel!r} file_count differs from its files")
        batches.append({k: v for k, v in b.items() if k != "file_count"})
    wiki_slugs: Dict[str, str] = {}
    for rel in manifest["slugShardFiles"]:
        s = read_json(inside(base, rel))
        entries = s.get("entries") if isinstance(s, dict) else None
        if not isinstance(entries, dict) or s.get("slug_count") != len(entries):
            raise DriverError("wiki-slugs-dropped", f"slug shard {rel!r} slug_count differs from its entries")
        wiki_slugs.update(entries)
    if not batches:
        raise DriverError("empty-input-batches", "input has empty or missing batches")
    total = sum(len(b["files"]) for b in batches)
    if manifest.get("batch_count") is not None and manifest["batch_count"] != len(batches):
        raise DriverError("input-count-mismatch", f"batch_count {manifest['batch_count']} != {len(batches)} loaded")
    if manifest.get("total_file_count") is not None and manifest["total_file_count"] != total:
        raise DriverError("input-count-mismatch", f"total_file_count {manifest['total_file_count']} != {total} loaded")
    if manifest.get("wikiSlugCount") is not None and manifest["wikiSlugCount"] != len(wiki_slugs):
        raise DriverError("wiki-slugs-dropped", f"wikiSlugCount {manifest['wikiSlugCount']} != {len(wiki_slugs)} loaded")
    rest = {k: v for k, v in manifest.items() if k not in ("batchFiles", "slugShardFiles")}
    return {**rest, "batches": batches, "wikiSlugs": wiki_slugs,
            "batch_count": len(batches), "total_file_count": total, "wikiSlugCount": len(wiki_slugs)}


# --------------------------------------------------------------------------- clustering

def _verdict_map(verdicts: object) -> Optional[Dict[str, dict]]:
    """Accept the curate op's {verdicts: [...]}, a bare list, or a {tag: verdict} map."""
    if verdicts is None:
        return None
    if isinstance(verdicts, dict) and isinstance(verdicts.get("verdicts"), list):
        verdicts = verdicts["verdicts"]
    if isinstance(verdicts, list):
        out = {}
        for v in verdicts:
            if isinstance(v, dict) and v.get("tag") is not None:
                out[str(v["tag"])] = v
        return out
    if isinstance(verdicts, dict):
        return {str(k): (v if isinstance(v, dict) else {"verdict": v}) for k, v in verdicts.items()}
    raise DriverError("bad-verdicts", "verdicts must be a list or a tag map")


def _resolve_tag(tag: str, vmap: Optional[Dict[str, dict]]) -> Optional[str]:
    """Destination key for a tag, or None when curation dropped it. Unknown shapes stop the run."""
    if vmap is None:
        return tag
    v = vmap.get(tag)
    if v is None:
        raise DriverError("curated-tag-missing", f"tag {tag!r} has no curation verdict")
    kind = v.get("verdict")
    if kind == "keep":
        return v.get("canonical_slug") or tag
    if kind == "normalize":
        if not v.get("canonical_slug"):
            raise DriverError("curated-normalize-no-slug", f"tag {tag!r} normalizes without canonical_slug")
        return v["canonical_slug"]
    if kind == "merge":
        if not v.get("merge_target"):
            raise DriverError("curated-merge-no-target", f"tag {tag!r} merges without merge_target")
        return v["merge_target"]
    if kind == "drop":
        return None
    raise DriverError("curated-unknown-verdict", f"tag {tag!r} has verdict {kind!r}")


MERGE_JACCARD = 0.5
MERGE_MIN_SHARED = 2


def _variant_score(a: List[str], b: List[str]) -> float:
    """Similarity of two slug token lists; 0 means distinct topics.

    A token-prefix of at least MERGE_MIN_SHARED tokens (the shorter slug heads the longer)
    scores above 1; otherwise two slugs
    must share MERGE_MIN_SHARED tokens at Jaccard >= MERGE_JACCARD.
    """
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    jac = len(set(a) & set(b)) / len(set(a) | set(b))
    if len(short) >= MERGE_MIN_SHARED and long_[:len(short)] == short:
        return 1 + jac
    if len(set(a) & set(b)) >= MERGE_MIN_SHARED and jac >= MERGE_JACCARD:
        return jac
    return 0.0


def _merge_topic_variants(groups: Dict[str, dict], wiki_slugs: Dict[str, str]) -> Dict[str, List[str]]:
    """Anchor slug -> slugs it owns (itself included), so each topic has one owning wiki page.

    Homed slugs that resolve to one path collapse onto the lowest slug; distinct homed paths
    never join. Anchors are visited homed first, then by nugget count, shortest slug, slug; each
    remaining slug joins its best-scoring anchor or becomes one. Sorted input makes it order-free.
    """
    by_path: Dict[str, List[str]] = {}
    for slug in groups:
        if slug in wiki_slugs:
            by_path.setdefault(wiki_slugs[slug], []).append(slug)
    owned: Dict[str, List[str]] = {}
    absorbed = set()
    for slugs in by_path.values():
        head = min(slugs)
        owned[head] = sorted(slugs)
        absorbed.update(s for s in slugs if s != head)

    def weight(s: str) -> int:
        return sum(len(groups[m]["nuggets"]) for m in owned.get(s, [s]))

    rest = sorted((s for s in groups if s not in absorbed and s not in owned),
                  key=lambda s: (-weight(s), len(s), s))
    anchors = sorted(owned)
    for slug in rest:
        toks = slug.split("-")
        best, best_score = None, 0.0
        for a in anchors:
            score = _variant_score(toks, a.split("-"))
            if score > best_score:
                best, best_score = a, score
        if best is None:
            owned[slug] = [slug]
            anchors.append(slug)
        else:
            owned[best].append(slug)
    return {s: sorted(owned[s]) for s in sorted(owned)}


def _home_variants(groups: Dict[str, dict], wiki_slugs: Dict[str, str]) -> Dict[str, List[str]]:
    """Fold each unhomed slug that is a variant of an existing wiki page's slug into that page's group.

    A page's slug need not itself be a nugget tag: variants of it still belong to that page, not
    to a new one. Same _variant_score thresholds as the topic merge; ties go to the lowest page
    slug. Mutates groups; returns page slug -> the tag slugs folded into it.
    """
    index: Dict[str, List[str]] = {}
    for w in sorted(wiki_slugs):
        for tok in set(w.split("-")):
            index.setdefault(tok, []).append(w)
    folded: Dict[str, List[str]] = {}
    for slug in sorted(s for s in groups if s not in wiki_slugs):
        toks = slug.split("-")
        best, best_score = None, 0.0
        for w in sorted({w for t in set(toks) for w in index.get(t, ())}):
            score = _variant_score(toks, w.split("-"))
            if score > best_score:
                best, best_score = w, score
        if best is None:
            continue
        src = groups.pop(slug)
        groups.setdefault(best, {"topicKey": best, "nuggets": []})["nuggets"].extend(src["nuggets"])
        folded.setdefault(best, []).append(slug)
    return folded


NON_CONTENT_TAG_SOURCES = frozenset({"path", "leading", "file-stem", "fallback"})
UNCATEGORIZED = "uncategorized"


def _non_content_tag(nugget: dict, slug: str) -> bool:
    """True when the nugget's tag came from a path, leading words, a file stem or the fallback, not its content.

    A nugget with no tag_source carries a scan agent's own tag and counts as content-derived.
    """
    return slug == UNCATEGORIZED or nugget.get("tag_source") in NON_CONTENT_TAG_SOURCES


def _per_nugget_cluster(nugget: dict, primary: str, taken: set) -> dict:
    """A one-nugget topic keyed by the nugget's id; its page is minted only from synth's page_title.

    A DECISION nugget's key is `decision-<id>`, not `nugget-<id>`: a `nugget-` key is judge-only and
    cannot splice the wiki op the nugget owes.
    """
    slug = base = slugify(f"{'decision' if nugget.get('type') == 'DECISION' else 'nugget'}-{nugget.get('id')}")
    k = 1
    while slug in taken:
        k += 1
        slug = f"{base}-{k}"
    taken.add(slug)
    return {"topicKey": slug, "slug": slug, "homed": False, "per_nugget": True,
            "wikiPath": f"{primary}/{slug}.md", "nuggets": [nugget]}


def _resolve_content_homes(groups: Dict[str, dict], wiki_slugs: Dict[str, str]) -> None:
    """Move each unhomed group whose nuggets mostly name one existing wiki page into that page's group.

    A nugget names a page when _wiki_tag finds its slug in the content; a strict majority of the
    group's nuggets must name the same page path (the lowest slug of that path receives the group).
    Homes come only from wiki_slugs. Mutates groups.
    """
    for slug in sorted(s for s in groups if s not in wiki_slugs):
        ns = groups[slug]["nuggets"]
        votes: Dict[str, List[str]] = {}
        for n in ns:
            named = _wiki_tag(str(n.get("content") or ""), wiki_slugs)
            if named:
                votes.setdefault(wiki_slugs[named], []).append(named)
        if not votes:
            continue
        _, named = max(sorted(votes.items()), key=lambda kv: len(kv[1]))
        if len(named) * 2 <= len(ns):
            continue
        groups.pop(slug)
        home = min(named)
        groups.setdefault(home, {"topicKey": home, "nuggets": []})["nuggets"].extend(ns)


def _detach_singletons(groups: Dict[str, dict], wiki_slugs: Dict[str, str], owned: Dict[str, List[str]]) -> List[dict]:
    """Remove each unhomed topic left with one nugget after the variant merge; returns those nuggets.

    `owned` is _merge_topic_variants' anchor -> members map. A one-nugget topic is a guess, not a
    topic, so it becomes a per-nugget topic rather than a page named after its tag. Mutates groups and owned.
    """
    loose: List[dict] = []
    for anchor in sorted(owned):
        if len(owned[anchor]) != 1 or anchor in wiki_slugs or len(groups[anchor]["nuggets"]) != 1:
            continue
        loose.extend(groups.pop(anchor)["nuggets"])
        owned.pop(anchor)
    return loose


def cluster_nuggets(nuggets: List[dict], wiki_slugs: Dict[str, str], wiki_dirs: List[str],
                    verdicts: object = None) -> Tuple[List[dict], List[dict]]:
    """Group nuggets by topic key into clusters; returns (clusters, dropped nuggets).

    Pure and order-independent: nuggets sort by (source, id), clusters by slug. Tags that
    curation normalizes to one slug share a group. A nugget whose tag is not content-derived
    (tag_source path, leading, file-stem or fallback, or the literal "uncategorized") homes first
    by the wiki page its own content names (_wiki_tag), else on its tag only when that tag is
    exactly a wiki slug; otherwise it is loose. A group of content-tagged nuggets that mostly
    name one wiki page joins that page (_resolve_content_homes). Tag variants across files merge
    into one cluster (_merge_topic_variants); a merged cluster lists its absorbed slugs under
    "variants". Variants of a wiki page's slug fold into that page even when no nugget carries
    the page slug itself (_home_variants). A cluster whose slug resolves in wiki_slugs is homed
    (merges into that guide); every other tag-slug cluster is new at wiki_dirs[0]. Loose nuggets
    and every unhomed topic still holding one nugget after the variant merge become per-nugget
    clusters (per_nugget true, one nugget each, slug nugget-<id>), never a cluster named for a
    path, branch, DR id or source file. No two clusters share a wikiPath.
    Count conservation (in == clustered + dropped) is asserted.
    """
    vmap = _verdict_map(verdicts)
    groups: Dict[str, dict] = {}
    dropped: List[dict] = []
    loose: List[dict] = []
    for n in nuggets:
        raw = n.get("topicKey") or n.get("topic_key") or n.get("tag") or n.get("system_tag")
        if not raw:
            raise DriverError("nugget-no-topic", f"nugget {n.get('id')!r} carries no topicKey or tag")
        key = _resolve_tag(str(raw), vmap)
        if key is None:
            dropped.append(n)
            continue
        slug = slugify(key)
        if not slug:
            raise DriverError("nugget-bad-topic", f"topic {key!r} slugifies to nothing")
        if _non_content_tag(n, slug):
            named = _wiki_tag(str(n.get("content") or ""), wiki_slugs)
            if named:
                slug = key = named
            elif slug == UNCATEGORIZED or slug not in wiki_slugs:
                loose.append(n)
                continue
        g = groups.setdefault(slug, {"topicKey": key, "nuggets": []})
        g["topicKey"] = min(g["topicKey"], key)
        g["nuggets"].append(n)
    _resolve_content_homes(groups, wiki_slugs)
    folded = _home_variants(groups, wiki_slugs)
    owned = _merge_topic_variants(groups, wiki_slugs)
    loose += _detach_singletons(groups, wiki_slugs, owned)
    primary = wiki_dirs[0] if wiki_dirs else "docs/wiki"
    clusters = []
    for slug, members in owned.items():
        g = groups[slug]
        homed_path = wiki_slugs.get(slug)
        merged = [n for m in members for n in groups[m]["nuggets"]]
        members = members + [f for m in members for f in folded.get(m, [])]
        cluster = {
            "topicKey": g["topicKey"],
            "slug": slug,
            "homed": homed_path is not None,
            "wikiPath": homed_path or f"{primary}/{slug}.md",
            "nuggets": sorted(merged, key=lambda x: (str(x.get("source", "")), str(x.get("id", "")))),
        }
        if len(members) > 1:
            cluster["variants"] = sorted(m for m in members if m != slug)
        clusters.append(cluster)
    taken = {c["slug"] for c in clusters}
    clusters += [_per_nugget_cluster(n, primary, taken)
                 for n in sorted(loose, key=lambda x: (str(x.get("source", "")), str(x.get("id", ""))))]
    clusters.sort(key=lambda c: c["slug"])
    if sum(len(c["nuggets"]) for c in clusters) + len(dropped) != len(nuggets):
        raise DriverError("count-conservation", "clustered plus dropped nuggets differ from nuggets in")
    return clusters, dropped


# --------------------------------------------------------------------------- script phases

def script_json(script: str, argv_tail: List[str], repo: Path) -> Tuple[int, object, str]:
    proc = run_cmd([sys.executable, str(BIN_DIR / script), *argv_tail], repo)
    try:
        payload = json.loads(proc.stdout) if proc.stdout.strip() else None
    except ValueError:
        payload = None
    return proc.returncode, payload, proc.stderr.strip()[:300]


def source_hashes(clusters: List[dict], repo: Path, out_dir: Path, store: str) -> Dict[str, dict]:
    spec = [{"topic_key": c["topicKey"],
             "sources": sorted({n["source"] for n in c["nuggets"] if n.get("source")})} for c in clusters]
    if not spec:
        return {}
    spec_file = out_dir / "source-hash-spec.json"
    write_json(spec_file, spec)
    rc, payload, err = script_json(PROMOTE_SCRIPT, ["check", str(spec_file), "--store", store], repo)
    if rc != 0 or not isinstance(payload, dict):
        raise DriverError("source-hash-failed", f"exit {rc}: {err}")
    return payload


# Per-nugget records share the source-hash store. ':' never occurs in a topic slug, so no entry reads as a page.
NUGGET_KEY_PREFIX = "nugget:"
LISTED_WORD_PAGE = "listed-word-in-page-path"  # an op for a page named after a word on distill.refused_words
OUTCOMES = ("held", "landed", "judged", "uncited")  # precedence order; uncited is sent but not settled
SETTLED_FIELD = "settled_nuggets"  # cluster key: ids of the nuggets an earlier run held, landed or judged


def _source_state(repo: Path, sources: List[str]) -> Optional[str]:
    """sha256 over each source path and its bytes, as distill-promote-staged.py hashes; None if any is unreadable."""
    h = hashlib.sha256()
    for src in sorted(set(sources)):
        try:
            data = (repo / src.replace("\\", "/")).read_bytes()  # the spelling Bounds checked
        except OSError:
            return None
        h.update(src.replace("\\", "/").encode("utf-8") + b"\0")
        h.update(data + b"\0")
    return h.hexdigest()


def _nugget_key(nugget: dict, states: Dict[str, Optional[str]], repo: Path) -> Optional[Tuple[str, str]]:
    """(content hash, source state) of a nugget, never its id; None when it has no readable source."""
    src = str(nugget.get("source") or "")
    if not src:
        return None
    if src not in states:
        states[src] = _source_state(repo, [src])
    state = states[src]
    if state is None:
        return None
    content = str(nugget.get("content") or "")
    return hashlib.sha256(f"{state}\0{content}".encode("utf-8")).hexdigest(), state


def _read_store(path: Path) -> Optional[dict]:
    """The store, {} when absent, None when it exists but cannot be read as an object."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def recorded_nuggets(clusters: List[dict], repo: Path, store_path: Path) -> Tuple[set, set]:
    """(settled ids, sent-but-uncited ids) among `clusters`' nuggets, per the store's per-nugget records."""
    store = _read_store(store_path) or {}
    states: Dict[str, Optional[str]] = {}
    settled: set = set()
    uncited: set = set()
    for c in clusters:
        for n in c["nuggets"]:
            key = _nugget_key(n, states, repo)
            if key is None:
                continue
            for outcome in OUTCOMES:
                if f"{NUGGET_KEY_PREFIX}{key[0]}:{outcome}" in store:
                    (uncited if outcome == "uncited" else settled).add(n.get("id"))
                    break
    return settled, uncited


def _sent_ids(prepared: dict) -> set:
    return {i for p in (prepared.get("synth") or {}).get("payloads") or [] for t in p.get("topics") or []
            for i in [*(n.get("id") for n in t.get("nuggets") or []), *(t.get("cite_ids") or [])]}


def nugget_outcomes(prepared: dict, report: dict, repo: Path) -> Dict[Tuple[str, str], str]:
    """(content hash, source state) -> outcome for every nugget this run sent to synth.

    A topic whose sources changed since prepare records nothing: synth saw the older text.
    """
    changed = set()
    by_id = _nuggets_by_id(prepared.get("clusters"))
    for c in prepared.get("clusters") or []:
        sha = ((prepared.get("sourceHashes") or {}).get(c["topicKey"]) or {}).get("sha256")
        sources = [n["source"] for n in c["nuggets"] if n.get("source")]
        if sha and _source_state(repo, sources) != sha:
            changed.add(c["topicKey"])
    sent = _sent_ids(prepared)
    states: Dict[str, Optional[str]] = {}
    out: Dict[Tuple[str, str], str] = {}
    for row in report["dispositions"]:
        nid, disposition = row["nugget_id"], row["disposition"]
        if nid not in sent or nid not in by_id or row["topic_key"] in changed:
            continue
        key = _nugget_key(by_id[nid], states, repo)
        if key is None:
            continue
        outcome = ("held" if row.get("held") else "uncited" if disposition == DISPOSITION_UNCITED
                   else "judged" if disposition.startswith(DISPOSITION_JUDGED) else "landed")
        if key not in out or OUTCOMES.index(outcome) < OUTCOMES.index(out[key]):
            out[key] = outcome
    return out


def record_outcomes(outcomes: Dict[Tuple[str, str], str], store_path: Path, run_id: str) -> dict:
    """Merge `outcomes` into the store atomically; an unreadable store is left untouched."""
    store = _read_store(store_path)
    if store is None:
        return {"status": "store-unreadable", "recorded": 0}
    for (digest, state), outcome in outcomes.items():
        keys = [f"{NUGGET_KEY_PREFIX}{digest}:{o}" for o in OUTCOMES]
        prior = next((o for o, k in zip(OUTCOMES, keys) if k in store), None)
        if prior and OUTCOMES.index(prior) < OUTCOMES.index(outcome):
            continue
        for k in keys:
            store.pop(k, None)
        store[f"{NUGGET_KEY_PREFIX}{digest}:{outcome}"] = {"run_id": run_id, "source_sha256": state}
    if outcomes:
        store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = store_path.with_name(f".{store_path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(store, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, store_path)
    return {"status": "ok", "recorded": len(outcomes)}


def candidates(clusters: List[dict], repo: Path, out_dir: Path) -> Tuple[List[dict], str]:
    """Candidate restatements per cluster; a missing engine CLI degrades to [] with a status."""
    entries = []
    for c in clusters:
        text_file = out_dir / f"candidates-{c['slug']}.txt"
        text_file.write_text("\n\n".join(n.get("content", "") for n in c["nuggets"] if n.get("content")),
                             encoding="utf-8")
        entries.append({"topic_key": c["topicKey"], "wiki_path": c["wikiPath"],
                        "text_file": (text_file.relative_to(repo) if text_file.is_relative_to(repo)
                                      else text_file).as_posix()})
    if not entries:
        return [], "no-clusters"
    spec_file = out_dir / "candidates-spec.json"
    write_json(spec_file, entries)
    rc, payload, err = script_json(CANDIDATES_SCRIPT, [str(spec_file)], repo)
    if rc == 2 or not isinstance(payload, dict):
        return [], f"unavailable: {err or 'no output'}"
    out = []
    for key in sorted(payload):
        rec = payload[key]
        if isinstance(rec, dict) and rec.get("status") == "ok":
            out.append({"topic_key": key, "wiki_path": rec.get("wiki_path"),
                        "candidate_restatements": rec.get("candidate_restatements", [])})
    return out, "ok" if rc == 0 else "partial"


# --------------------------------------------------------------------------- section lift

LIFT_SECTIONS = (("work completed", "KNOWLEDGE"), ("architectural decisions", "DECISION"),
                 ("systems affected", "KNOWLEDGE"), ("design", "KNOWLEDGE"), ("decision", "DECISION"),
                 ("what i learned", "KNOWLEDGE"), ("lessons learned", "KNOWLEDGE"))
_SUBBULLET_SECTIONS = {"design", "decision", "what i learned", "lessons learned"}  # an indented bullet is its own nugget
_SPINE_TITLES = {"tasks", "task spine"}
_SPINE_FENCE = re.compile(r"\s*```+\s*ya?ml\s+plan-tasks\b")
_HISTORICAL_TITLES = ("problem", "background")
# Whole H2 titles of a plan source that hold no durable knowledge; never matched by prefix or substring.
# invariant: no anti-scope here; plans state durable rules and their reasons in it.
BOILERPLATE_TITLES = frozenset({
    "pm brief", "file scope", "acceptance criteria", "out of scope", "width rationale",
    "exit criteria", "exit criterion", "exit criteria — verification", "prime exit criterion", "test surface",
    "tests touched", "cross-plan coordination", "dispatch ledger", "dispatch order"})
_PLAN_SOURCE_DIRS = ("docs/plans/", "archive/specs/")
LIFT_CONTENT_BYTES = 16000  # a lifted nugget rides whole; only a body past this is cut, at a sentence end
LIFT_TAG_BYTES = 48
_EPHEMERAL_DIRS = {"scratch", "handoffs", "stand-downs", "inbox", "dispatch-reports", "run-reports"}
_TRIAGE_ONLY_DIRS = {"daily-summaries", "week-changelogs", "week-changelog"}
_RETIRED_STATUS = {"superseded", "retired", "abandoned", "rejected", "obsolete"}
_GENERIC_DIRS = {"coordinator", "pipelines", "docs", "doc", "state", "archive", "src", "scratch"}
_NOT_A_SYSTEM = {"and", "or", "vs", "the", "an"}
_DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-?")
_PATH_REF = re.compile(r"(?<![\w/.:\-])\.?[A-Za-z_][\w.\-]*(?:/[\w.\-]+)+")
_PATH_LIKE = re.compile(r"(?<![\w/.:\-])\.?[A-Za-z_][\w.\-]*(?:/[\w.\-]*)+")  # _PATH_REF plus a bare `dir/`
_FRONTMATTER = re.compile(r"---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", re.S)


def _cap(text: str, limit: int) -> str:
    """Cut text until its JSON-escaped length fits limit bytes."""
    while text and len(json.dumps(text)) - 2 > limit:
        text = text[:max(0, len(text) - max(1, (len(json.dumps(text)) - 2 - limit) // 6))]
    return text


_SENTENCE_END = re.compile(r"[.!?:;](?=\s|$)|\n")


def _cap_sentence(text: str, limit: int) -> str:
    """Text cut to fit limit JSON bytes, ending at the last sentence end in its back half, else the last word."""
    cut = _cap(text, limit)
    if cut == text:
        return text
    ends = [m.end() for m in _SENTENCE_END.finditer(cut)]
    if ends and ends[-1] >= len(cut) // 2:
        return cut[:ends[-1]].rstrip()
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut).rstrip()


def _split_frontmatter(text: str) -> Tuple[Dict[str, str], str]:
    fm: Dict[str, str] = {}
    m = _FRONTMATTER.match(text) if text.startswith("---") else None
    if not m:
        return fm, text
    for line in m.group(1).splitlines():
        kv = re.match(r"([A-Za-z_][\w-]*):\s*(.*)$", line)
        if kv:
            val = re.sub(r"\s+#.*$", "", kv.group(2)).strip().strip("\"'")
            if val not in ("null", "~"):
                fm[kv.group(1).lower()] = val
    return fm, text[m.end():]


def lift_section_bullets(body: str, plan: bool = False) -> List[dict]:
    """Bullets and table rows under the LIFT_SECTIONS headings, outside code fences.

    Each item is {"section", "type", "text", "kind"}: kind "b" (text a string, continuation lines
    joined) or "r" (text a list of cells; the header row is dropped by its separator line). Under a
    Design, Decision or What-I-Learned heading an indented bullet is its own item. A Tasks / Task
    spine heading and its subsections lift nothing; with `plan`, neither does a BOILERPLATE_TITLES H2.
    """
    out: List[dict] = []
    sec: Optional[Tuple[str, str]] = None
    level = 0
    spine_level = 0
    cur: Optional[dict] = None
    fence = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        head = re.match(r"(#{1,6})\s+(.*)", line)
        if head:
            n = len(head.group(1))
            if spine_level and n <= spine_level:
                spine_level = 0
            if not spine_level and (_is_spine_title(head.group(2))
                                    or (plan and n == 2 and _is_boilerplate_title(head.group(2)))):
                spine_level = n
            if sec is not None and n <= level:
                sec = None
            if sec is None and not spine_level:
                title = re.sub(r"[^a-z ]", "", head.group(2).lower()).strip()
                for key, kind in LIFT_SECTIONS:
                    if title.startswith(key):
                        sec, level = (key, kind), n
                        break
            cur = None
            continue
        if sec is None or spine_level:
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if re.fullmatch(r"[\s|:\-]+", line) and "-" in line:
                if out and out[-1]["kind"] == "r":
                    out.pop()
            elif any(cells):
                out.append({"section": sec[0], "type": sec[1], "text": cells, "kind": "r"})
            cur = None
            continue
        bullet = re.match(r"(?:[-*]|\d+\.)\s+(.*)", line.lstrip() if sec[0] in _SUBBULLET_SECTIONS else line)
        if bullet:
            cur = {"section": sec[0], "type": sec[1], "text": bullet.group(1), "kind": "b"}
            out.append(cur)
        elif cur is not None and line[:1] in (" ", "\t") and line.strip():
            cur["text"] += " " + re.sub(r"^[-*]\s+", "", line.strip())
        elif line.strip():
            cur = None
    return out


def _clean(text: str) -> str:
    """Drop the trailing commit list and markup, collapse whitespace."""
    text = re.split(r"\s+\|\s+commits:", text)[0]
    return re.sub(r"\s+", " ", re.sub(r"[*`]", "", text)).strip()


def _path_tag(text: str) -> str:
    """Slug from the first repo-style path in text: its first two non-generic directories."""
    for m in _PATH_REF.finditer(text):
        parts = [p for p in m.group(0).rstrip(".,;:").split("/") if p]
        if len(parts) < 2 or len(parts[0]) < 2 or parts[0].lower() in _NOT_A_SYSTEM:
            continue
        dirs = parts[:-1] if "." in parts[-1] else parts
        keep = [slugify(p) for p in dirs if slugify(p) and slugify(p) not in _GENERIC_DIRS
                and not re.search(r"\d{4}", p)] or [slugify(p) for p in dirs if slugify(p)]
        if keep:
            return "-".join(keep[:2])
    return ""


def _wiki_tag(text: str, wiki_slugs: Dict[str, str]) -> str:
    """A wiki slug named in text: longest 2-6 word run first, then a backticked file stem.

    The word-run pass skips repo paths, so a cited path's tokens never name a page; only prose does.
    """
    if not wiki_slugs:
        return ""
    tokens = re.findall(r"[a-z0-9]+", _PATH_LIKE.sub(" ", text).lower())
    for n in range(6, 1, -1):
        for k in range(len(tokens) - n + 1):
            gram = "-".join(tokens[k:k + n])
            if gram in wiki_slugs:
                return gram
    for m in re.findall(r"`([^`]+)`", text):
        gram = slugify(re.sub(r"\.md$", "", m.split("/")[-1]))
        if gram in wiki_slugs:
            return gram
    return ""


def _leading_tag(text: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", text.lower())[:4])


def _file_tag(fm: Dict[str, str], core: str, title: str, headings: List[str],
              wiki_slugs: Dict[str, str]) -> Tuple[str, str]:
    """(tag, tag_source) of a whole file: frontmatter, wiki (title/headings name a page), file-stem or fallback."""
    for key in ("topic", "system", "area"):
        val = fm.get(key, "")
        if val and not re.search(r"[,;|]", val) and slugify(val):
            return slugify(val), "frontmatter"
    prose = set(re.findall(r"[a-z0-9]+", (title + " " + " ".join(headings[:6])).lower()))
    words = prose | set(core.split("-"))
    fits = [s for s in wiki_slugs if all(w in words for w in s.split("-"))
            and (len(s.split("-")) > 1 or s in core.split("-"))]
    if fits:
        best = min(fits, key=lambda s: (-len(s.split("-")), s))
        return best, "wiki" if all(w in prose for w in best.split("-")) else "file-stem"
    stem = "-".join(core.split("-")[:5])
    return (stem, "file-stem") if stem else (UNCATEGORIZED, "fallback")


def _file_fate(rel: str, fate: str, why: str) -> dict:
    """The one recorded outcome of a file that yields no nugget (the workflow's file_fates shape)."""
    base = rel.rsplit("/", 1)[-1]
    return {"path": rel, "fate": fate,
            "fate_prose": f"{base} was classified by script in prepare as {fate}: {why}; no scan agent read it."}


def _is_spine_title(title: str) -> bool:
    """True for a plan's work-list heading (Tasks, Task spine): a section the lifter never takes."""
    return re.sub(r"[^a-z ]", "", title.lower()).strip() in _SPINE_TITLES


def _is_historical_title(title: str) -> bool:
    """True for a Problem / Background heading: the state before a shipped plan landed."""
    return re.sub(r"[^a-z ]", "", title.lower()).strip().startswith(_HISTORICAL_TITLES)


def _is_boilerplate_title(title: str) -> bool:
    return " ".join(title.lower().split()) in BOILERPLATE_TITLES


def _is_plan_source(rel: str) -> bool:
    return rel.replace("\\", "/").startswith(_PLAN_SOURCE_DIRS)


def _h2_sections(body: str, plan: bool = False) -> List[Tuple[str, str]]:
    """(title, text) of each H2 section outside code fences (the whole body when it has no H2).

    A Tasks / Task spine section and every ```yaml plan-tasks fenced block are dropped; with `plan`,
    so is every section whose whole title is in BOILERPLATE_TITLES.
    """
    sections: List[Tuple[str, List[str]]] = [("", [])]
    fence = False
    spine_fence = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            if spine_fence:
                spine_fence = False
                continue
            if not fence and _SPINE_FENCE.match(line):
                spine_fence = True
                continue
            fence = not fence
        elif spine_fence:
            continue
        head = None if fence else re.match(r"##\s+(.*)", line)
        if head and not line.startswith("###"):
            sections.append((head.group(1).strip(), []))
        else:
            sections[-1][1].append(re.sub(r"^#{1,6}\s+", "", line))
    if len(sections) > 1:
        sections = sections[1:]
    return [(title, " ".join(lines)) for title, lines in sections
            if any(ln.strip() for ln in lines) and not _is_spine_title(title)
            and not (plan and _is_boilerplate_title(title))]


def is_triage_only(rel: str) -> bool:
    """True for a daily-summary or week-changelog file: read-only intake that is admitted, never harvested."""
    return bool(_TRIAGE_ONLY_DIRS & set(rel.replace("\\", "/").split("/")[:-1]))


_RUN_RECORD = re.compile(r"^state/warp/[^/]+/(?:run-outcome|halted|run)\.json$")
#: Keys whose text the engine writes: next steps and commands, the same in every record.
_RUN_RECORD_ENGINE_KEYS = frozenset({"next_action", "resume_command", "em_rule", "call"})
_RUN_RECORD_ENGINE_TEXT = ("never dispatched:", "owner exited with no terminal record")
_RUN_RECORD_MIN_WORDS = 8


def run_record_prose(text: str) -> Optional[List[str]]:
    """The sentences of an engine run record that state a durable fact, each once, in file order.

    Names, paths, statuses and engine-written text are left out. None when `text` is not a JSON object.
    """
    try:
        record = json.loads(text)
    except ValueError:
        return None
    if not isinstance(record, dict):
        return None
    found: Dict[str, None] = {}

    def walk(value: object) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if key not in _RUN_RECORD_ENGINE_KEYS:
                    walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)
        elif (isinstance(value, str) and len(value.split()) >= _RUN_RECORD_MIN_WORDS
              and not value.startswith(_RUN_RECORD_ENGINE_TEXT) and mechanical_disposition.is_durable(value)):
            found.setdefault(" ".join(value.split()))

    walk(record)
    return list(found)


def lift_file(rel: str, text: str, wiki_slugs: Dict[str, str], batch_id: str, index: int,
              fates: Optional[List[dict]] = None, dropped: Optional[List[dict]] = None,
              landed: Optional[set] = None) -> List[dict]:
    """Nuggets lifted from one file; every file yields nuggets or exactly one entry appended to `fates`.

    A triage-only file (`is_triage_only`) is the exception: it lifts nothing and records no fate.

    Section bullets lift first. A file with none lifts whole: one nugget per H2 section (the whole
    body when it has none) under the file's tag. Empty, retired, ephemeral-path and already-captured
    files, and files whose content cleans to nothing, lift nothing and record a fate. Tag order for
    bullets: wiki slug in the content, else path tag, else (a Systems Affected row or a box-named
    rollup) leading words, else the file's own tag. Each nugget's tag_source (frontmatter, wiki, path,
    leading, file-stem, fallback) says where its tag came from; cluster_nuggets homes the last four
    by content or per nugget. A whole-file nugget from a Problem or Background H2 of a shipped file
    (its deliverable_id is in `landed`, else its status says so) carries historical true. A Tasks section lifts nothing; a file whose only
    content is one records an EPHEMERAL fate. A plan source's BOILERPLATE_TITLES sections lift nothing
    and are appended to `dropped` as {source, title, text}. An engine run record lifts only its
    run_record_prose.
    """
    def fate(kind: str, why: str) -> List[dict]:
        if fates is not None:
            fates.append(_file_fate(rel, kind, why))
        return []

    if is_triage_only(rel):
        return []
    fm, body = _split_frontmatter(text)
    parts = rel.split("/")
    stem = os.path.basename(rel)
    stem = stem[:-3] if stem.endswith(".md") else stem
    core = slugify(_DATE_PREFIX.sub("", stem))
    if not body.strip():
        return fate("EPHEMERAL", "the file has no body")
    if _RUN_RECORD.match(rel):
        prose = run_record_prose(text)
        if prose == []:
            return fate("EPHEMERAL", "the run record holds engine status only")
        if prose:
            body = "\n\n".join(prose)
    if fm.get("superseded_by") or fm.get("status", "").lower() in _RETIRED_STATUS:
        return fate("EPHEMERAL", "the file is retired or superseded")
    if _EPHEMERAL_DIRS & set(parts[:-1]):
        return fate("EPHEMERAL", "the file sits in a working-state directory")
    headings = [re.sub(r"^#+\s*", "", ln).strip() for ln in body.splitlines() if re.match(r"#{1,3}\s", ln)]
    title = fm.get("title") or (headings[0] if headings else "") or core.replace("-", " ")
    ftype = "DECISION" if (fm.get("kind") or fm.get("type") or fm.get("category") or "").lower() == "decision" \
        or "decisions" in parts or core.startswith("dr-") else "KNOWLEDGE"
    if ftype == "KNOWLEDGE" and core in wiki_slugs and wiki_slugs[core] != rel:
        return fate("ALREADY_CAPTURED", "a wiki page with the same slug already holds it")
    plan = _is_plan_source(rel)
    if plan and dropped is not None:
        dropped.extend({"source": rel, "title": t, "text": x}
                       for t, x in _h2_sections(body) if _is_boilerplate_title(t))
    items = lift_section_bullets(body, plan)
    ftag, ftag_src = _file_tag(fm, core, title, headings, wiki_slugs)
    ftag = _cap(ftag, LIFT_TAG_BYTES)
    dm_ = _DATE_PREFIX.match(stem)
    date = (fm.get("date") or (dm_.group(1) if dm_ else ""))[:10]
    if not items:
        whole: List[dict] = []
        shipped = fm.get("deliverable_id") in (landed or ()) or fm.get("status", "").lower() in _SHIPPED_STATUS
        for sec_title, section in _h2_sections(body, plan):
            content = _clean((f"{sec_title}: " if sec_title else "") + section)
            if not content:
                continue
            nugget = {"id": f"{batch_id}-{index + 1:03d}-{len(whole) + 1:02d}", "type": ftype, "source": rel,
                      "content": _cap_sentence(content, LIFT_CONTENT_BYTES) or core or "file",
                      "system_tag": ftag or UNCATEGORIZED, "tag_source": ftag_src if ftag else "fallback"}
            if date:
                nugget["date"] = date
            if shipped and _is_historical_title(sec_title):
                nugget["historical"] = True
            whole.append(nugget)
        return whole or fate("EPHEMERAL", "the file has no content to lift")
    box = slugify(fm.get("machine") or fm.get("box") or fm.get("host") or "")
    rollup = "rollup_schema" in fm or "grain" in fm or (box != "" and core == box)
    rollup_untagged = rollup and ftag == "-".join(core.split("-")[:5])

    def systems_text(it: dict) -> str:
        return it["text"][0] if it["kind"] == "r" else it["text"]

    def item_tag(text: str, clean: str) -> Tuple[str, str]:
        found = _wiki_tag(text, wiki_slugs)
        if found:
            return found, "wiki"
        found = _path_tag(text)
        return (found, "path") if found else (_leading_tag(clean), "leading")

    system_tags = [item_tag(systems_text(it), _clean(systems_text(it)))
                   for it in items if it["section"] == "systems affected"]
    nuggets: List[dict] = []
    for it in items:
        is_sys = it["section"] == "systems affected"
        if it["kind"] == "r":
            cells = it["text"]
            raw = cells[0] if is_sys else " ".join(cells)
            content = _clean(cells[0] + (" - " + cells[-1] if len(cells) > 1 else "")) if is_sys \
                else _clean(" | ".join(cells))
        else:
            raw = content = it["text"]
            content = _clean(raw)
        if not content:
            continue
        words = set(re.findall(r"[a-z0-9]+", raw.lower()))
        tag, src = _wiki_tag(raw, wiki_slugs), "wiki"
        if not tag:
            tag, src = _path_tag(raw), "path"
        if not tag and not is_sys:
            tag, src = next(((s, o) for s, o in system_tags if s and any(len(w) > 3 and w in words for w in s.split("-"))),
                            ("", ""))
        if not tag:
            tag, src = (_leading_tag(content), "leading") if is_sys or rollup_untagged else (ftag, ftag_src)
        nugget = {"id": f"{batch_id}-{index + 1:03d}-{len(nuggets) + 1:02d}",
                  "type": "DECISION" if it["type"] == "DECISION" or ftype == "DECISION" else "KNOWLEDGE",
                  "source": rel, "content": _cap_sentence(content, LIFT_CONTENT_BYTES) or core or "file",
                  "system_tag": _cap(tag, LIFT_TAG_BYTES) or UNCATEGORIZED,
                  "tag_source": src if _cap(tag, LIFT_TAG_BYTES) else "fallback"}
        if date:
            nugget["date"] = date
        nuggets.append(nugget)
    return nuggets or fate("EPHEMERAL", "the file has no content to lift")


def lift_batches(repo: Path, batches: List[dict], wiki_slugs: Dict[str, str],
                 read: Optional[List[str]] = None, fates: Optional[List[dict]] = None,
                 dropped: Optional[List[dict]] = None,
                 positions: Optional[Dict[Tuple[str, str], int]] = None) -> List[dict]:
    """Lifted nuggets for every readable batch file, in batch then file order.

    `positions`, when given, maps (batchId, path) to the file's index in its uncut batch, which numbers
    its nugget ids in place of its index here.

    `read`, when given, collects each readable file's path (the files prepare classified); `fates`
    collects the file fate of each readable file that lifted no nugget; `dropped` collects the
    boilerplate sections (see lift_file). A triage-only file is skipped
    unread: it joins neither `read` nor `fates`. Plan sources' landing commits (landing_commits) are
    looked up once for the whole run.
    """
    files: List[Tuple[str, str, str, int]] = []
    for batch in batches:
        for index, rel in enumerate(batch["files"]):
            if is_triage_only(str(rel)):
                continue
            try:
                text = inside(repo, rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if read is not None:
                read.append(str(rel).replace("\\", "/"))
            key = (str(batch.get("batchId", "")), str(rel).replace("\\", "/"))
            files.append((key[1], text, key[0], (positions or {}).get(key, index)))
    idents = {_split_frontmatter(text)[0].get("deliverable_id") for rel, text, _, _ in files if _is_plan_source(rel)}
    landed = set(landing_commits(repo, {i for i in idents if i}))
    out: List[dict] = []
    for rel, text, batch_id, index in files:
        out.extend(lift_file(rel, text, wiki_slugs, batch_id, index, fates, dropped, landed))
    return out


# --------------------------------------------------------------------------- synth leg

SYNTH_AGENT_TYPE = "coordinator:distill-synth"
DISTILL_WRITER_TYPE = "coordinator:distill-writer"
LEAN_SHELL_TYPE = "coordinator:lean-shell"
SYNTH_BATCH_BYTES = 200000  # ~50K tokens at estimate_tokens' 4 bytes per token
MAX_SYNTH_CALLS = 3
SYNTH_OUTLINE_CHARS = 2000
SYNTH_TOPIC_TOKENS = 10000
DECISION_RECORDS_REJECTED = "decision-records-not-accepted"
NO_OPS_REASONS = ("nothing-new-vs-page", "all-nuggets-duplicate", "insufficient-substance", "stale-code-state")
PAGE_ONLY_REASON = "nothing-new-vs-page"  # a verdict against a page; refused for a topic that was shown none
NO_OPS_DROPPED = "dropped"  # a sent topic the synth never named
NO_OPS_UNREASONED = "unreasoned"  # a named topic with nothing landing and no valid no_ops_reason
DISPOSITION_UNCITED = "uncited"  # no landed op or record cites the nugget and no reason covers it
DISPOSITION_JUDGED = "JUDGED:"  # prefix; the synth gave the nugget a NO_OPS_REASONS reason instead of a cite
_NO_ITEMS = {"maxItems": 0}
HOME_KINDS = ("durable-contract", "root-cause")
_DEFECT_PHRASES = re.compile(  # markdown claiming something is broken or missing; closed on purpose
    r"\b(?:is|are|still)\s+(?:broken|missing)\b|\b(?:does not|doesn't) work\b|\bnot (?:yet )?implemented\b|"
    r"\bstill fails?\b", re.I)
_PLANNED_PHRASES = re.compile(  # markdown promising work; refused over a plan that shipped
    r"\bplanned (?:fix|change)\b|\bfix (?:is )?planned\b|\bis planned\b|"
    r"\bwill be (?:fixed|added|implemented|built)\b", re.I)
_CONDITIONAL = re.compile(r"\b(?:if|when|whenever|unless|until|once|whether|in case)\b[^,;:.!?]*$", re.I)
_SHIPPED_STATUS = {"implemented", "landed"}
PLAN_COMMITS_SHOWN = 3
_RECORD_DIRS = ("docs/plans/", "docs/delivery/", "state/", "archive/", "tasks/")  # a commit touching only these lands nothing
_NUGGET_ID_BATCH = re.compile(r"^(.+)-\d{3}-\d{2}$")


def judge_topic_key(nugget_id: object) -> str:
    """The judge-only topic key of a per-nugget nugget: nugget-<scan batch id>, the id minus its file and nugget segments.

    An id not shaped `<batch>-<file:03d>-<nugget:02d>` keeps its own key, nugget-<full id>.
    """
    text = str(nugget_id)
    m = _NUGGET_ID_BATCH.match(text)
    return slugify(f"nugget-{m.group(1) if m else text}")


def record_nuggets(cluster: dict) -> List[dict]:
    """A per_nugget cluster's DECISION nuggets that ride a non-judge-only topic under the cluster's own key.

    The harvest workflow forces any `nugget-` key judge-only, so only other keys carry them;
    every other nugget of a per_nugget cluster is judged under its batch key.
    """
    if cluster["topicKey"].startswith("nugget-"):
        return []
    return [n for n in cluster["nuggets"] if n.get("type") == "DECISION"]


def _valid_home_suggestion(hs: object) -> bool:
    """A home_suggestion is actionable with a repo-relative wiki_path and a kind in HOME_KINDS; its other
    fields are checked when it is acted on."""
    if not (isinstance(hs, dict) and hs.get("kind") in HOME_KINDS and isinstance(hs.get("wiki_path"), str)):
        return False
    norm = hs["wiki_path"].strip().replace("\\", "/")
    return bool(norm) and not norm.startswith("/") and not re.match(r"^[A-Za-z]:", norm) and ".." not in norm.split("/")


def _deferred_ids(prepared: dict) -> set:
    """Ids of the nuggets no synth call was sent."""
    return set((prepared.get("synth") or {}).get("deferred_nugget_ids") or [])


def _is_cited(disposition: str) -> bool:
    """True for ADD_SECTION; false for an uncited or JUDGED nugget."""
    return disposition != DISPOSITION_UNCITED and not disposition.startswith(DISPOSITION_JUDGED)


def _synth_topic_schema(key: Optional[str] = None, ids: Optional[List[str]] = None) -> dict:
    """One topic entry's schema; with key and ids, topic_key is a const and every cite an enum of ids.

    An entry with no ops must carry no_ops_reason (if/then). The optional
    nugget_reasons gives each nugget the entry leaves uncited a reason of its own; page_title names the
    page a per-nugget topic would mint.
    """
    cite = {"enum": list(ids)} if ids else {"type": "string"}

    def with_defect(required: List[str], properties: dict) -> dict:
        """An object that carries states_defect, and defect_checks when it is true."""
        check = {"type": "object", "required": ["path", "text", "expect"],
                 "properties": {"path": {"type": "string"}, "text": {"type": "string"},
                                "expect": {"enum": ["present", "absent"]}}}
        return {"type": "object", "required": required + ["states_defect"],
                "properties": {**properties, "states_defect": {"type": "boolean"},
                               "defect_checks": {"type": "array", "minItems": 1, "items": check}},
                "if": {"properties": {"states_defect": {"const": True}}, "required": ["states_defect"]},
                "then": {"required": ["defect_checks"]}}

    text = {"type": "string"}
    return {
        "type": "object", "required": ["topic_key", "ops"],
        "properties": {
            "topic_key": {"const": key} if key is not None else {"type": "string"},
            "no_ops_reason": {"enum": list(NO_OPS_REASONS)},
            "page_title": {"type": "string"},
            "nugget_reasons": {"type": "array", "items": {
                "type": "object", "required": ["nugget_id", "reason"],
                "properties": {"nugget_id": cite, "reason": {"enum": list(NO_OPS_REASONS)},
                               "home_suggestion": with_defect(
                                   ["wiki_path", "kind", "title", "section_heading", "markdown"],
                                   {"wiki_path": text, "kind": {"enum": list(HOME_KINDS)}, "title": text,
                                    "section_heading": text, "markdown": text})}}},
            "ops": {"type": "array", "items": with_defect(
                ["section_heading", "action", "markdown", "cites"],
                {"section_heading": text, "action": {"enum": ["append", "new_section"]}, "markdown": text,
                 "wiki_path": text, "cites": {"type": "array", "minItems": 1, "items": cite}})}},
        "if": {"properties": {"ops": _NO_ITEMS}, "required": ["ops"]},
        "then": {"required": ["no_ops_reason"]},
    }


def _shows_page(topic: dict) -> bool:
    """True when a sent topic puts page content in the prompt: candidate pages, or a non-empty outline."""
    outline = topic.get("outline") or {}
    return bool(topic.get("pages") or outline.get("headings") or outline.get("gotchas"))


def payload_schema(payload: dict) -> dict:
    """Schema for one synth call: topic_key enum over the payload's keys, each key's cites enum over its cite_ids.

    Parts of one topic split across inputs share a key, so their ids merge under it.
    """
    ids_by_key: Dict[str, List[str]] = {}
    judge_only: Dict[str, bool] = {}
    shown: set = set()
    needs_title: set = set()
    pages: Dict[str, set] = {}
    homed_ids: Dict[str, List[str]] = {}
    for t in payload.get("topics", []):
        key = t["topic_key"]
        have = ids_by_key.setdefault(key, [])
        have += [i for i in t.get("cite_ids", []) if i not in have]
        judge_only[key] = judge_only.get(key, True) and bool(t.get("judge_only"))
        if t.get("needs_page_title"):
            needs_title.add(key)
        if _shows_page(t):
            shown.add(key)
        pages.setdefault(key, set()).update(t.get("pages") or {})
        homed = homed_ids.setdefault(key, [])
        homed += [n["id"] for n in t.get("nuggets") or [] if n.get("candidates") and n["id"] not in homed]
    shared = _synth_topic_schema()
    shared["properties"]["topic_key"] = {"enum": list(ids_by_key)}
    shared["anyOf"] = [
        _topic_cite_variant(k, v, judge_only[k], k in needs_title, sorted(pages[k]), homed_ids[k], k in shown)
        for k, v in ids_by_key.items()
    ]
    return {"type": "object", "required": ["topics"],
            "properties": {"topics": {"type": "array", "items": shared}}}


def _topic_cite_variant(key: str, ids: List[str], judge_only: bool = False, needs_title: bool = False,
                        pages: Optional[List[str]] = None, homed_ids: Optional[List[str]] = None,
                        shown: bool = False) -> dict:
    """The per-topic constraint alone: topic_key const and cite enums; the op shape lives once in the shared items schema.

    A judge-only topic has no page to splice onto, so its ops stay empty. A topic with candidate
    `pages` requires each op's wiki_path to be one of them and to cite only `homed_ids`, the nuggets
    that have a candidate. A topic not `shown` a page cannot answer PAGE_ONLY_REASON.
    """
    cite = {"enum": list(ids)} if ids else {"type": "string"}
    op = {"properties": {"cites": {"items": cite}}}
    if pages:
        op = {"required": ["wiki_path"], "properties": {
            "wiki_path": {"enum": list(pages)},
            "cites": {"items": {"enum": list(homed_ids)} if homed_ids else cite}}}
    variant = {"properties": {
        "topic_key": {"const": key},
        "ops": _NO_ITEMS if judge_only else {"items": op},
        "nugget_reasons": {"items": {"properties": {"nugget_id": cite}}}}}
    if not shown:
        readable = {"enum": [r for r in NO_OPS_REASONS if r != PAGE_ONLY_REASON]}
        variant["properties"]["no_ops_reason"] = readable
        variant["properties"]["nugget_reasons"]["items"]["properties"]["reason"] = readable
    if needs_title and not judge_only:
        variant["if"] = {"properties": {"ops": {"minItems": 1}}, "required": ["ops"]}
        variant["then"] = {"required": ["page_title"], "properties": {"page_title": {"minLength": 1}}}
    return variant


SYNTH_SCHEMA = {"type": "object", "required": ["topics"],
                "properties": {"topics": {"type": "array", "items": _synth_topic_schema()}}}
_GOTCHA = re.compile(r"^\s*[-*]\s+\**(gotcha|trap|pitfall)\b", re.I)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_CODE_PATH = re.compile(r"`([A-Za-z_.][\w.\-]*(?:/[\w.\-]+)+\.[A-Za-z0-9]{1,5})`")


def estimate_tokens(payload: object) -> int:
    """Tokens of a JSON payload at 4 bytes each, rounded up."""
    return -(-len(json.dumps(payload, sort_keys=True)) // 4)


def page_outline(text: str, limit: int = SYNTH_OUTLINE_CHARS) -> dict:
    """Heading outline and gotcha one-liners of a page, frontmatter and code fences skipped, within limit chars."""
    _, body = _split_frontmatter(text)
    headings: List[str] = []
    gotchas: List[str] = []
    used = 0
    fence = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        m = _HEADING.match(line)
        item = line.strip() if m else (line.strip()[:120] if _GOTCHA.match(line) else "")
        if not item:
            continue
        if used + len(item) > limit:
            break
        used += len(item)
        (headings if m else gotchas).append(item)
    return {"headings": headings, "gotchas": gotchas}


def _cited_code_paths(nugget: dict) -> List[str]:
    return list(dict.fromkeys(_CODE_PATH.findall(nugget.get("content") or "")))


def last_commit_dates(repo: Path, wanted: set, since: str) -> Dict[str, str]:
    """Path -> last commit date (YYYY-MM-DD) for the wanted paths, from ONE `git log` over commits since `since`.

    A wanted path last committed before `since` is absent, as is one in a listed folder; a git failure yields
    an empty map.
    """
    listed = tuple(f"{folder.casefold()}/" for folder in path_bounds.listed_under(repo))
    wanted = {p for p in wanted if not p.casefold().startswith(listed)}
    if not wanted:
        return {}
    try:
        proc = run_cmd(["git", "-c", "core.quotepath=off", "log", "--name-only", "--no-renames",
                        "--format=%x01%cs", f"--since={since}"], repo, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0:
        return {}
    dates: Dict[str, str] = {}
    day = ""
    for line in proc.stdout.splitlines():
        if line.startswith("\x01"):
            day = line[1:].strip()
        elif line.strip() and line.strip() in wanted and line.strip() not in dates:
            dates[line.strip()] = day
    return dates


def _is_repo_file(repo: Path, rel: str) -> bool:
    """is_file for a path quoted in prose: one that leaves the repo is never probed."""
    try:
        return inside(repo, rel).is_file()
    except DriverError:
        return False


def stale_code_stamps(clusters: List[dict], repo: Path) -> Dict[str, bool]:
    """Nugget id -> whether any code path its text cites was committed after the nugget's date.

    One git invocation covers the run. A nugget with no date, no cited path, or no cited path that
    resolves (in git history since the earliest nugget date, or on disk) gets no entry.
    """
    dated = [n for c in clusters for n in c["nuggets"] if n.get("date") and n.get("id") is not None]
    wanted = {p for n in dated for p in _cited_code_paths(n)}
    dates = last_commit_dates(repo, wanted, min(n["date"] for n in dated)) if wanted else {}
    stamps: Dict[str, bool] = {}
    for n in dated:
        paths = [p for p in _cited_code_paths(n) if p in dates or _is_repo_file(repo, p)]
        if paths:
            stamps[n["id"]] = any(dates.get(p, "") > n["date"] for p in paths)
    return stamps


def landing_commits(repo: Path, deliverable_ids: set) -> Dict[str, List[str]]:
    """Deliverable id -> short shas of the commits that landed it, newest first, from ONE `git log`.

    A commit lands a deliverable when it carries its Deliverable-Id trailer, carries no Holds trailer
    (records only) and touches a path outside the record directories; a git failure yields an empty map.
    """
    if not deliverable_ids:
        return {}
    fmt = "%x01%h%x02%(trailers:key=Deliverable-Id,valueonly,separator=%x2C)%x02" \
          "%(trailers:key=Holds,valueonly,separator=%x2C)"
    try:
        proc = run_cmd(["git", "-c", "core.quotepath=off", "log", "--name-only", "--no-renames", f"--format={fmt}",
                        "-F", *[f"--grep={i}" for i in sorted(deliverable_ids)]], repo, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0:
        return {}
    found: Dict[str, List[str]] = {}
    for record in proc.stdout.split("\x01")[1:]:
        head, _, files = record.partition("\n")
        sha, _, rest = head.partition("\x02")
        ids, _, holds = rest.partition("\x02")
        if holds.strip() or not any(f and not f.startswith(_RECORD_DIRS) for f in files.splitlines()):
            continue
        for ident in ids.split(","):
            if ident.strip() in deliverable_ids:
                found.setdefault(ident.strip(), []).append(sha)
    return found


def plan_states(clusters: List[dict], repo: Path) -> Dict[str, dict]:
    """Plan source path -> {status, shipped, commits}.

    Landing commits decide `shipped` over the status; with none found, the status decides.
    """
    plans: Dict[str, Dict[str, str]] = {}
    for c in clusters:
        for n in c["nuggets"]:
            rel = str(n.get("source") or "")
            if rel in plans or not _is_plan_source(rel):
                continue
            try:
                plans[rel] = _split_frontmatter(inside(repo, rel).read_text(encoding="utf-8", errors="replace"))[0]
            except (OSError, DriverError):
                continue
    commits = landing_commits(repo, {fm["deliverable_id"] for fm in plans.values() if fm.get("deliverable_id")})
    states: Dict[str, dict] = {}
    for rel, fm in plans.items():
        status = fm.get("status", "").lower()
        landed = commits.get(fm.get("deliverable_id", ""), [])
        states[rel] = {"status": status, "shipped": bool(landed) or status in _SHIPPED_STATUS,
                       "commits": landed[:PLAN_COMMITS_SHOWN]}
    return states


def synth_entry(n: dict) -> dict:
    """The synth payload's view of a cluster nugget; pack_synth_payloads drops whatever this re-derives."""
    return {"id": n.get("id"), "text": n.get("content", ""), "cite": n.get("source", ""),
            **{k: n[k] for k in ("type", "date", "historical") if n.get(k) is not None}}


CANDIDATE_MAX = 3
CANDIDATE_MIN_SCORE = 12.0  # BM25 floor below which a page is not offered
CANDIDATE_MIN_SHARED = 2
CANDIDATE_OUTLINE_CHARS = 800
_BM25_K1, _BM25_B = 1.2, 0.75
_STOPWORDS = frozenset(
    "a about after all also an and any are as at be because been before being but by can cannot could did do does "
    "each either every for from had has have how if in into is it its may more most must no nor not now of off on "
    "once one only or other our out over own same should so some such than that the their them then there these "
    "they this those through to too two under until up use used uses using was we were what when where which "
    "while who why will with without would you your md".split())


def _terms(text: str) -> List[str]:
    """Lowercased words of text, stopwords, short words and numbers removed, a plural s dropped."""
    out = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if len(word) < 3 or word.isdigit() or word in _STOPWORDS:
            continue
        out.append(word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word)
    return out


def candidate_pages(nuggets: List[dict], wiki_slugs: Dict[str, str], repo: Path) -> Dict[str, List[str]]:
    """Nugget id -> at most CANDIDATE_MAX existing wiki pages that could hold it, best first.

    BM25 over each page's slug, directory, title and headings, one index per call. A page qualifies only
    with CANDIDATE_MIN_SHARED distinct terms in common and a score of at least CANDIDATE_MIN_SCORE. A
    decision-directory page or a DIRECTORY_GUIDE.md is never offered. A nugget with no match gets no entry.
    """
    docs: List[Tuple[str, Dict[str, int], int]] = []
    for path in sorted(set(wiki_slugs.values())):
        if posixpath.basename(path) == "DIRECTORY_GUIDE.md" or decision_targets([{"target": path}]):
            continue
        try:
            text = inside(repo, path).read_text(encoding="utf-8", errors="replace")
        except (OSError, DriverError):
            continue
        fm, _ = _split_frontmatter(text)
        stem = path[:-3] if path.endswith(".md") else path
        words = _terms(" ".join([stem, fm.get("title", ""),
                                 *page_outline(text, limit=len(text))["headings"]]))
        counts: Dict[str, int] = {}
        for word in words:
            counts[word] = counts.get(word, 0) + 1
        docs.append((path, counts, len(words)))
    if not docs:
        return {}
    average = sum(length for _, _, length in docs) / len(docs) or 1.0
    frequency: Dict[str, int] = {}
    for _, counts, _ in docs:
        for word in counts:
            frequency[word] = frequency.get(word, 0) + 1
    idf = {w: math.log(1 + (len(docs) - n + 0.5) / (n + 0.5)) for w, n in frequency.items()}
    found: Dict[str, List[str]] = {}
    for nugget in nuggets:
        query = sorted(set(_terms(str(nugget.get("content") or ""))))
        scored = []
        for path, counts, length in docs:
            shared = [w for w in query if w in counts]
            if len(shared) < CANDIDATE_MIN_SHARED:
                continue
            norm = _BM25_K1 * (1 - _BM25_B + _BM25_B * length / average)
            score = sum(idf[w] * counts[w] * (_BM25_K1 + 1) / (counts[w] + norm) for w in shared)
            if score >= CANDIDATE_MIN_SCORE:
                scored.append((-score, path))
        if scored:
            found[nugget.get("id")] = [path for _, path in sorted(scored)[:CANDIDATE_MAX]]
    return found


def synth_inputs(clusters: List[dict], repo: Path, wiki_slugs: Optional[Dict[str, str]] = None) -> List[dict]:
    """Per-topic synth input: curated nuggets plus the target page's outline; no source or page text.

    A topic whose nuggets exceed SYNTH_TOPIC_TOKENS is split into several inputs sharing one topic_key;
    a lone nugget still over the bar is cut at a sentence end to fit. Each nugget with a resolvable
    cited code path carries stale_code_state (see stale_code_stamps), and each nugget from a plan carries
    `plan` (see plan_states). A per_nugget topic with a nugget
    that has candidate_pages carries `pages` (path -> outline) and each such nugget `candidates`; a
    part of it with no candidate is judge_only.
    """
    stamps = stale_code_stamps(clusters, repo)
    plans = plan_states(clusters, repo)
    loose = [n for c in clusters if c.get("per_nugget") for n in c["nuggets"]]
    matches = candidate_pages(loose, wiki_slugs, repo) if wiki_slugs and loose else {}
    outlines = {p: page_outline(inside(repo, p).read_text(encoding="utf-8", errors="replace"),
                                CANDIDATE_OUTLINE_CHARS)
                for p in sorted({p for found in matches.values() for p in found})}
    out: List[dict] = []

    def split_into(head: dict, nuggets: List[dict], homing: bool = False) -> None:
        part: List[dict] = []

        def shaped(entries: List[dict]) -> dict:
            topic = {**head, "nuggets": entries, "cite_ids": [n["id"] for n in entries]}
            if homing:
                wanted = sorted({p for e in entries for p in e.get("candidates", [])})
                if wanted:
                    topic["pages"] = {p: outlines[p] for p in wanted}
                else:
                    topic["judge_only"] = True
            return topic

        def flush() -> None:
            if part:
                out.append(shaped(list(part)))
                part.clear()

        for n in nuggets:
            entry = synth_entry(n)
            if homing and n.get("id") in matches:
                entry["candidates"] = matches[n["id"]]
            if n.get("id") in stamps:
                entry["stale_code_state"] = stamps[n["id"]]
            if str(n.get("source") or "") in plans:
                entry["plan"] = plans[str(n["source"])]
            if estimate_tokens(shaped(part + [entry])) > SYNTH_TOPIC_TOKENS:
                flush()
            while estimate_tokens(shaped([entry])) > SYNTH_TOPIC_TOKENS and entry["text"]:
                entry["text"] = _cap_sentence(entry["text"], int((len(json.dumps(entry["text"])) - 2) * 0.8))
            part.append(entry)
        flush()

    batches: Dict[str, List[dict]] = {}
    for c in clusters:
        nuggets = c["nuggets"]
        if c.get("per_nugget"):
            records = record_nuggets(c)
            record_ids = {n.get("id") for n in records}
            for n in nuggets:
                if n.get("id") not in record_ids:
                    batches.setdefault(judge_topic_key(n.get("id")), []).append(n)
            nuggets = records
            if not nuggets:
                continue
            if any(n.get("id") in matches for n in nuggets):
                split_into({"topic_key": c["topicKey"]}, nuggets, homing=True)
                continue
        page = inside(repo, c["wikiPath"])
        outline = page_outline(page.read_text(encoding="utf-8", errors="replace")) \
            if c.get("homed") and page.is_file() else {"headings": [], "gotchas": []}
        head = {"topic_key": c["topicKey"], "wiki_path": c["wikiPath"], "new_page": not page.is_file(),
                "outline": outline}
        if c.get("per_nugget"):
            head["needs_page_title"] = True
        split_into(head, nuggets)
    for key in sorted(batches):
        if any(n.get("id") in matches for n in batches[key]):
            # Nuggets sharing a top page sit together so their part carries its outline once.
            ordered = sorted(batches[key], key=lambda n: (n.get("id") not in matches,
                                                          matches.get(n.get("id"), [""])[0]))
            split_into({"topic_key": key}, ordered, homing=True)
        else:
            split_into({"topic_key": key, "judge_only": True}, batches[key])
    return out


def pack_synth_batches(inputs: List[dict], cap: Optional[int] = None,
                       weight: Optional[Dict[str, int]] = None, late: frozenset = frozenset()) -> List[List[dict]]:
    """Greedy batches of topics in slug order, each within cap (default SYNTH_BATCH_BYTES) JSON bytes; an oversize topic rides alone.

    `weight` adds bytes per topic_key on top of the input's own: the clusters a payload's launch shard
    must carry, which the input bytes do not show and which alone can push one payload past the launch cap.
    Inputs whose id() is in `late` pack after all the others."""
    cap = SYNTH_BATCH_BYTES if cap is None else cap
    batches: List[List[dict]] = []
    size = 0
    for item in sorted(inputs, key=lambda i: (id(i) in late, slugify(i["topic_key"]))):
        n = len(json.dumps(item)) + (weight or {}).get(item["topic_key"], 0)
        if not batches or size + n > cap:
            batches.append([])
            size = 0
        batches[-1].append(item)
        size += n
    return batches


def pack_wiki_slugs(slugs: Dict[str, str]) -> Dict[str, List[str]]:
    """The slug->path index grouped by parent directory: `slug` when the file is `<slug>.md`, else
    `slug=<basename>`. prepared.json rides inline in the Workflow launch under its 524,288-byte cap,
    and the flat map's repeated path prefixes were most of it. Inverse: unpack_wiki_slugs; the
    harvest workflow's loader unpacks the same shape."""
    packed: Dict[str, List[str]] = {}
    for slug, path in sorted(slugs.items()):
        parent, _, base = path.rpartition("/")
        packed.setdefault(parent, []).append(slug if base == f"{slug}.md" else f"{slug}={base}")
    return packed


def unpack_wiki_slugs(packed: Dict[str, List[str]]) -> Dict[str, str]:
    slugs: Dict[str, str] = {}
    for parent, entries in packed.items():
        for entry in entries:
            slug, _, base = entry.partition("=")
            base = base or f"{slug}.md"
            slugs[slug] = f"{parent}/{base}" if parent else base
    return slugs


_ABSENT = object()


def _nuggets_by_id(clusters: object) -> Dict[str, dict]:
    by_id: Dict[str, dict] = {}
    for c in clusters if isinstance(clusters, list) else []:
        for n in c.get("nuggets") or []:
            if n.get("id") is not None:
                by_id.setdefault(n["id"], n)
    return by_id


def pack_synth_payloads(payloads: List[dict], clusters: object) -> List[dict]:
    """Payload nuggets without what `synth_entry` re-derives from the same prepared's clusters: a clustered
    nugget's content rode in both, and prepared.json rides inline under the Workflow script cap.
    A packed entry is `{id, <keys that differ from the derivation>}`; a key the derivation holds and the
    entry lacks is packed as null (so an explicit None value does not round-trip). `cite_ids` is dropped
    when it equals the nuggets' ids. Inverse: unpack_synth_payloads; the harvest workflow's loader
    (restorePrepared) mirrors it."""
    by_id = _nuggets_by_id(clusters)

    def entry(e: dict) -> dict:
        n = by_id.get(e.get("id"))
        if n is None:
            return e
        base = synth_entry(n)
        return {"id": e["id"], **{k: v for k, v in e.items() if k != "id" and base.get(k, _ABSENT) != v},
                **{k: None for k in base if k not in e}}

    def topic(t: dict) -> dict:
        nuggets = t.get("nuggets")
        if not isinstance(nuggets, list):
            return t
        packed = {**t, "nuggets": [entry(e) for e in nuggets]}
        if t.get("cite_ids") == [e.get("id") for e in nuggets]:
            del packed["cite_ids"]
        return packed

    return [{**p, "topics": [topic(t) for t in p.get("topics") or []]} for p in payloads]


def unpack_synth_payloads(payloads: List[dict], clusters: object) -> List[dict]:
    by_id = _nuggets_by_id(clusters)

    def entry(e: dict) -> dict:
        n = by_id.get(e.get("id"))
        if n is None:
            return e
        out = synth_entry(n)
        for k, v in e.items():
            if v is None:
                out.pop(k, None)
            else:
                out[k] = v
        return out

    def topic(t: dict) -> dict:
        nuggets = t.get("nuggets")
        if not isinstance(nuggets, list):
            return t
        full = [entry(e) for e in nuggets]
        return {**t, "nuggets": full, **({} if "cite_ids" in t else {"cite_ids": [e.get("id") for e in full]})}

    return [{**p, "topics": [topic(t) for t in p.get("topics") or []]} for p in payloads]


UNREAD_NUGGET_KEYS = ("system_tag", "tag_source")


def _cluster_derivations(cluster: dict, wiki_slugs: Dict[str, str], wiki_dirs: object) -> dict:
    """What cluster_nuggets would write for the keys a slug fixes: topicKey, homed, wikiPath and per_nugget."""
    slug = cluster["slug"]
    path = wiki_slugs.get(slug)
    primary = wiki_dirs[0] if isinstance(wiki_dirs, list) and wiki_dirs else "docs/wiki"
    return {"topicKey": slug, "homed": path is not None, "wikiPath": path or f"{primary}/{slug}.md",
            "per_nugget": slug.startswith("nugget-")}


def pack_clusters(clusters: List[dict], wiki_slugs: Dict[str, str], wiki_dirs: object) -> List[dict]:
    """Clusters without what their slug re-derives (topicKey, homed, wikiPath, per_nugget, each dropped only
    where it equals the derivation) and without the nugget keys nothing reads after prepare (system_tag,
    tag_source: the workflow's scan path reads them, a prepared cluster's nuggets never). prepared.json rides
    inline under the Workflow launch cap. A cluster carrying no str slug is kept whole. Inverse:
    unpack_clusters; the harvest workflow's loader (restoreClusters) mirrors it."""
    def one(c: dict) -> dict:
        if not isinstance(c.get("slug"), str):
            return c
        derived = _cluster_derivations(c, wiki_slugs, wiki_dirs)
        out = {k: v for k, v in c.items() if k not in derived or c[k] != derived[k]}
        if derived["per_nugget"] and "per_nugget" not in c:
            out["per_nugget"] = False
        out["nuggets"] = [{k: v for k, v in n.items() if k not in UNREAD_NUGGET_KEYS} for n in c.get("nuggets") or []]
        return out

    return [one(c) if isinstance(c, dict) else c for c in clusters]


def unpack_clusters(clusters: List[dict], wiki_slugs: Dict[str, str], wiki_dirs: object) -> List[dict]:
    """Restores the keys pack_clusters derived; the nugget keys it dropped stay dropped."""
    def one(c: dict) -> dict:
        if not isinstance(c.get("slug"), str):
            return c
        derived = _cluster_derivations(c, wiki_slugs, wiki_dirs)
        out = {**{k: v for k, v in derived.items() if k != "per_nugget"}, **c}
        if "per_nugget" not in c and derived["per_nugget"]:
            out["per_nugget"] = True
        return out

    return [one(c) if isinstance(c, dict) else c for c in clusters]


def prepared_text(prepared: dict) -> str:
    """The exact text write_prepared lands: the packed compact JSON, one trailing newline."""
    out = dict(prepared)
    wiki_slugs = out.get("wikiSlugs") or {}
    if "wikiSlugs" in out:
        out["wikiSlugsPacked"] = pack_wiki_slugs(out.pop("wikiSlugs") or {})
    synth = out.get("synth")
    if isinstance(synth, dict) and isinstance(synth.get("payloads"), list) and not synth.get("payloadsPacked"):
        out["synth"] = {**synth, "payloads": pack_synth_payloads(synth["payloads"], out.get("clusters")),
                        "payloadsPacked": True}
    synth = out.get("synth")
    if isinstance(synth, dict) and isinstance(synth.get("schemas"), list) and not synth.get("schemasDerived"):
        full = synth["payloads"]
        if synth.get("payloadsPacked"):
            full = unpack_synth_payloads(full, out.get("clusters"))
        if synth["schemas"] == [payload_schema(p) for p in full]:
            out["synth"] = {**{k: v for k, v in synth.items() if k != "schemas"}, "schemasDerived": True}
    clusters = out.get("clusters")
    if (isinstance(clusters, list) and clusters and not out.get("clustersPacked")
            and all(isinstance(c, dict) and isinstance(c.get("slug"), str) and isinstance(c.get("nuggets"), list)
                    and all(k in c for k in ("topicKey", "homed", "wikiPath")) for c in clusters)):
        out["clusters"] = pack_clusters(clusters, wiki_slugs, out.get("wikiDirs"))
        out["clustersPacked"] = True
    # Compact, not write_json's indent=2: whitespace counts against the launch cap too.
    return json.dumps(out, separators=(",", ":"), sort_keys=True) + "\n"


def write_prepared(path: Path, prepared: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": the file's byte count is the launch's byte count on every OS.
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(prepared_text(prepared))


SHARD_KEY = "launchShard"
SHARDS_INDEX = "shards.json"
_SHARD_LOAD_KEYS = ("runId", "repoRoot", "wikiDirs", "wikiSlugs", "wikiSlugCount", "requiredAgentTypes")


def _payload_keys(payload: dict) -> List[str]:
    return [t["topic_key"] for t in payload.get("topics", []) if isinstance(t, dict) and "topic_key" in t]


def _payload_clusters(prepared: dict) -> List[set]:
    """Per payload, the topicKeys of the clusters it draws on: a homed topic by its key, a per_nugget cluster
    (batched under a judge-only key) by its nugget ids."""
    clusters = prepared.get("clusters") or []
    owner = {n.get("id"): c["topicKey"] for c in clusters for n in c.get("nuggets") or []}
    known = {c["topicKey"] for c in clusters}
    out = []
    for payload in prepared["synth"]["payloads"]:
        keys = set()
        for topic in payload.get("topics", []):
            if topic.get("topic_key") in known:
                keys.add(topic["topic_key"])
            keys |= {owner[n.get("id")] for n in topic.get("nuggets") or [] if n.get("id") in owner}
        out.append(keys)
    return out


def _payload_units(owned: List[set]) -> List[List[int]]:
    """Payload indices grouped so no cluster spans two groups; a shard never splits a cluster."""
    units: List[Tuple[List[int], set]] = []
    for i, keys in enumerate(owned):
        idx, held = [i], set(keys)
        for unit in [u for u in units if u[1] & held]:
            units.remove(unit)
            idx, held = unit[0] + idx, held | unit[1]
        units.append((sorted(idx), held))
    return sorted((u[0] for u in units))


def _shard_slice(prepared: dict, idx: List[int], primary: bool, owned: List[set], count: int) -> dict:
    synth = prepared["synth"]
    payloads = [synth["payloads"][i] for i in idx]
    topic_keys = {k for p in payloads for k in _payload_keys(p)}
    all_topic_keys = {k for p in synth["payloads"] for k in _payload_keys(p)}
    mine = set().union(*(owned[i] for i in idx))
    claimed = set().union(*owned)
    deferred = list(synth.get("deferred_topics") or []) if primary else []
    # Shard 0 also holds every entry no payload draws on (unchanged, deferred, pointer-covered topics).
    keep = (lambda k: k in mine or k not in claimed) if primary else (lambda k: k in mine)
    keep_file = (lambda k: k in topic_keys or k not in all_topic_keys) if primary else (lambda k: k in topic_keys)
    block = {**synth, "payloads": payloads, "deferred_topics": deferred,
             "deferred_nugget_ids": list(synth.get("deferred_nugget_ids") or []) if primary else []}
    for name in ("schemas", "batches"):
        if isinstance(synth.get(name), list) and len(synth[name]) == len(synth["payloads"]):
            block[name] = [synth[name][i] for i in idx]
    if isinstance(synth.get("topic_files"), dict):
        block["topic_files"] = {k: v for k, v in synth["topic_files"].items() if keep_file(k)}
    block["topics"] = len(topic_keys | set(deferred))
    base = ({k: v for k, v in prepared.items() if k not in ("clusters", "candidates", "sourceHashes", "synth")}
            if primary else {k: prepared[k] for k in _SHARD_LOAD_KEYS if k in prepared})
    if not primary:
        base.update({k: 0 for k in ("batch_count", "total_file_count") if k in prepared})
    return {**base, "synth": block,
            "clusters": [c for c in prepared.get("clusters") or [] if keep(c["topicKey"])],
            "candidates": [c for c in prepared.get("candidates") or [] if keep(c.get("topic_key"))],
            "sourceHashes": {k: v for k, v in (prepared.get("sourceHashes") or {}).items() if keep(k)},
            SHARD_KEY: {"index": 0, "count": count, "run_id": prepared.get("runId")}}


def shard_prepared(prepared: dict, budget: int) -> List[dict]:
    """Split one prepared dict into launches, each write_prepared file's _launch_size within `budget`.

    The partition unit is the synth payload: a shard holds a set of `synth.payloads` in payload order (at most
    MAX_SYNTH_CALLS; payloads sharing a cluster stay together, so the set can skip an index) plus exactly the `clusters`, `candidates` and `sourceHashes` entries of those payloads'
    topics. Greedy fill; a single payload that alone overflows raises DriverError launch-over-cap naming it.
    One launch fitting returns `[prepared]` unchanged, no SHARD_KEY. Otherwise each returned dict is a prepared
    dict in write_prepared's input form and carries `SHARD_KEY: {"index": i, "count": n, "run_id": runId}`.
    Shard 0 is primary: it alone carries the run context the non-synth phases read (batches, declared counts,
    file_fates, judgmentPrecheck, curated, classified residue). Shards 1..n-1 carry the keys the
    workflow load phase asserts (runId, repoRoot, wikiDirs, wikiSlugs, requiredAgentTypes) and run synth only,
    with declared counts recomputed per shard. Each topic rides exactly one shard."""
    def size(shard: dict) -> int:
        return _launch_size(prepared_text(shard))

    if size(prepared) <= budget:
        return [prepared]
    payloads = (prepared.get("synth") or {}).get("payloads") or []
    if not payloads:
        raise DriverError("launch-over-cap", f"the harvest launch is {size(prepared)} bytes over the {budget}-byte "
                                             "budget and holds no synth payload to split across launches")
    owned = _payload_clusters(prepared)
    groups: List[List[int]] = []
    current: List[int] = []
    for unit in _payload_units(owned):
        for attempt in (0, 1):
            trial = sorted(current + unit)
            primary = not groups
            # count=99 keeps the marker's width above any real shard count while the partition is unsettled.
            fits = (len(trial) <= MAX_SYNTH_CALLS
                    and size(_shard_slice(prepared, trial, primary, owned, 99)) <= budget)
            if fits:
                current = trial
                break
            if primary and not current and not attempt:
                # Shard 0 alone carries the run context; a payload that cannot share it rides shard 1,
                # leaving the primary payload-free.
                groups.append([])
                continue
            if not current or attempt:
                lone = size(_shard_slice(prepared, unit, primary, owned, 99))
                raise DriverError("launch-over-cap",
                                  f"synth payload {unit[0]} (topics {', '.join(_payload_keys(payloads[unit[0]]))}) alone "
                                  f"makes a {lone}-byte launch, over the {budget}-byte budget; it cannot be split")
            groups.append(current)
            current = []
    groups.append(current)
    shards = []
    for i, idx in enumerate(groups):
        shard = _shard_slice(prepared, idx, i == 0, owned, len(groups))
        shard[SHARD_KEY]["index"] = i
        shards.append(shard)
    return shards


def merge_shard_manifests(manifests: List[dict], shards_index: dict) -> dict:
    """One promote manifest from the per-shard manifests of a sharded run.

    `shards_index` is the SHARDS_INDEX content: `{run_id, budget, shards: [{path, index,
    launch_bytes, payloads, topics}]}`; each manifest carries its shard marker as `shard` (`{index, count,
    run_id}`). Requires every index in `shards_index` exactly once, else DriverError shard-index-missing or
    shard-index-duplicate. Returns `{run_id, files, synth_results, hashes}`: `files` and `synth_results`
    concatenated in shard index order, `hashes` unioned; two shards hashing one topic_key differently raise
    DriverError shard-merge-conflict, as do two shards staging one target. Shard 0's other keys (deletions, archive, wikiDirs) ride through; a
    manifest whose run_id differs from the index's, or whose index the index does not list, raises
    shard-merge-conflict."""
    run_id = shards_index.get("run_id")
    wanted = {s["index"] for s in shards_index.get("shards") or []}
    by_index: Dict[int, dict] = {}
    for m in manifests:
        marker = m.get("shard")
        if not isinstance(marker, dict) or not isinstance(marker.get("index"), int):
            raise DriverError("shard-index-missing", "a shard manifest carries no `shard` marker with an integer index")
        i = marker["index"]
        if i in by_index:
            raise DriverError("shard-index-duplicate", f"shard index {i} appears in more than one manifest")
        if i not in wanted:
            raise DriverError("shard-merge-conflict", f"shard index {i} is not in the shards index {sorted(wanted)}")
        if m.get("run_id", run_id) != run_id:
            raise DriverError("shard-merge-conflict", f"shard {i} manifest run_id {m.get('run_id')!r} is not {run_id!r}")
        by_index[i] = m
    absent = sorted(wanted - set(by_index))
    if absent:
        raise DriverError("shard-index-missing", f"no manifest for shard index {absent} of {sorted(wanted)}")
    merged: dict = {k: v for k, v in by_index[min(wanted)].items()
                    if k not in ("shard", "prepared", "files", "synth_results", "hashes", "run_id")}
    merged.update({"run_id": run_id, "files": [], "synth_results": [], "hashes": {}})
    staged_targets: set = set()
    for i in sorted(by_index):
        m = by_index[i]
        for row in m.get("files") or []:
            target = row.get("target")
            if target is not None and target in staged_targets:
                raise DriverError("shard-merge-conflict", f"shard {i} stages target {target!r} that an earlier shard already stages")
            staged_targets.add(target)
            merged["files"].append(row)
        merged["synth_results"] += list(m.get("synth_results") or [])
        for key, value in (m.get("hashes") or {}).items():
            if key in merged["hashes"] and merged["hashes"][key] != value:
                raise DriverError("shard-merge-conflict", f"topic {key!r} has different hashes across shards")
            merged["hashes"][key] = value
    return merged


def read_sharded_prepared(shards_index: dict, base: Path) -> dict:
    """The shards' prepared files read back (each unpacked against its own clusters) and joined into one
    dict: every shard's clusters and synth payloads, shard 0's run context. Relative shard paths resolve
    against `base`."""
    parts = []
    for entry in sorted(shards_index.get("shards") or [], key=lambda s: s["index"]):
        path = Path(entry["path"])
        parts.append(read_prepared(path if path.is_absolute() else base / path))
    if not parts:
        raise DriverError("unusable-input", "the shards index lists no shard")
    synth = {**(parts[0].get("synth") or {}),
             "payloads": [p for part in parts for p in (part.get("synth") or {}).get("payloads") or []]}
    hashes = {k: v for part in parts for k, v in (part.get("sourceHashes") or {}).items()}
    return {**parts[0], "clusters": [c for part in parts for c in part.get("clusters") or []], "synth": synth,
            "sourceHashes": hashes}


def _launch_size(text: str) -> int:
    """Upper bound on the launcher distill.launch_args writes for a prepared.json of this text: the text as a
    JSON string literal, plus its `batches` table as one, which the op carries a second time."""
    batches = json.dumps(json.loads(text).get("batches") or [], separators=(",", ":"), sort_keys=True)
    return sum(len(json.dumps(part, ensure_ascii=False).encode("utf-8")) for part in (text, batches))


def launch_bytes(prepared_path: Path) -> int:
    """Upper bound, in bytes, on the launch of one prepared file (see _launch_size)."""
    return _launch_size(Path(prepared_path).read_text(encoding="utf-8"))


def read_prepared(path: Path) -> dict:
    prepared = read_json(path)
    if "wikiSlugsPacked" in prepared:
        prepared["wikiSlugs"] = unpack_wiki_slugs(prepared.pop("wikiSlugsPacked"))
    if prepared.pop("clustersPacked", False):
        prepared["clusters"] = unpack_clusters(prepared["clusters"], prepared.get("wikiSlugs") or {},
                                               prepared.get("wikiDirs"))
    synth = prepared.get("synth")
    if isinstance(synth, dict) and synth.pop("payloadsPacked", False):
        synth["payloads"] = unpack_synth_payloads(synth["payloads"], prepared.get("clusters"))
    if isinstance(synth, dict) and synth.pop("schemasDerived", False):
        synth["schemas"] = [payload_schema(p) for p in synth.get("payloads") or []]
    return prepared


POINTER_TAG_NAMES = frozenset({"root cause", "decision", "ruling", "reversed prior", "DR citation", "contract",
                               "trap", "finding", "defect", "rule", "rationale", "persistence", "fleet"})
POINTER_TAG_FALLBACK = "durable"
# Lone-only tags: `durable` (pointed, no named kind) and `section` (a span no marker flagged —
# the pointer pass indexes every section). Trap: mechanical_disposition._TAG_CODES must stay a
# subset of POINTER_TAG_NAMES | POINTER_LONE_TAGS, or prepare refuses the index the pass writes.
POINTER_LONE_TAGS = frozenset({POINTER_TAG_FALLBACK, "section"})
POINTER_MAX_TAGS = 3
_POINTER_KEYS = frozenset({"path", "heading", "start_line", "end_line", "tag"})


def _posix_rel(path: object) -> str:
    text = str(path).replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _pointer_entry_defect(entry: object) -> Optional[str]:
    if not isinstance(entry, dict):
        return "not a JSON object"
    if set(entry) != _POINTER_KEYS:
        missing, extra = sorted(_POINTER_KEYS - set(entry)), sorted(set(entry) - _POINTER_KEYS)
        return f"keys must be exactly {sorted(_POINTER_KEYS)} (missing {missing}, unexpected {extra})"
    for key in ("path", "heading"):
        if not isinstance(entry[key], str) or not entry[key].strip():
            return f"{key} must be a non-empty string"
    start, end = entry["start_line"], entry["end_line"]
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end)):
        return "start_line and end_line must be integers"
    if not 1 <= start <= end:
        return f"line span must satisfy 1 <= start_line <= end_line, got {start}..{end}"
    tag = entry["tag"]
    if not isinstance(tag, str) or not tag:
        return "tag must be a non-empty string"
    names = tag.split("+")
    if len(names) == 1 and names[0] in POINTER_LONE_TAGS:
        return None
    if len(names) > POINTER_MAX_TAGS or any(n not in POINTER_TAG_NAMES for n in names):
        return (f"tag {tag!r} must be one of {sorted(POINTER_LONE_TAGS)} alone or up to {POINTER_MAX_TAGS} names from "
                f"{sorted(POINTER_TAG_NAMES)} joined by '+'")
    return None


def load_pointer_index(path: Path) -> List[dict]:
    """The pointer index's entries: JSONL, one {path, heading, start_line, end_line, tag} object per line.

    Raises DriverError(unusable-input) naming the file and line of the first malformed entry; an index
    with no entries is refused too, since it would silently route every nugget to judgment.
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise DriverError("unusable-input", f"pointer index {path}: {exc}") from exc
    entries: List[dict] = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError as exc:
            raise DriverError("unusable-input", f"pointer index {path}:{number}: not JSON: {exc}") from exc
        defect = _pointer_entry_defect(entry)
        if defect:
            raise DriverError("unusable-input", f"pointer index {path}:{number}: {defect}")
        entries.append(entry)
    if not entries:
        raise DriverError("unusable-input", f"pointer index {path}: no entries")
    return entries


POINTER_COVERED_FIELD = "pointer_covered"  # cluster key: ids of the nuggets pointer coverage withheld from synth


def pointer_covered_ids(clusters: List[dict], entries: List[dict]) -> Dict[str, List[object]]:
    """topicKey -> ids of the nuggets the pointer index covers, so synth never sees them.

    Nuggets carry a source file, not a section, so coverage is judged per path: a path is pointer-covered
    only when every entry of it is an unmarked `section` span. The pass indexes every section of every
    file, so any marked entry (durable, decision, ...) means the file holds material synth must read.
    A DECISION nugget is never covered: it owes a wiki op or a PIPELINE.md SKIP reason.
    """
    indexed = {_posix_rel(e["path"]) for e in entries}
    marked = {_posix_rel(e["path"]) for e in entries if e["tag"] != "section"}
    covered = indexed - marked
    out: Dict[str, List[object]] = {}
    for c in clusters:
        ids = [n.get("id") for n in c["nuggets"]
               if n.get("type") != "DECISION" and _posix_rel(n.get("source", "")) in covered]
        if ids:
            out[c["topicKey"]] = ids
    return out


def split_by_pointer(clusters: List[dict], entries: List[dict]) -> Tuple[List[dict], int]:
    """Clusters reduced to the nuggets pointer_covered_ids leaves, each made per-nugget, and the covered count."""
    gone = pointer_covered_ids(clusters, entries)
    rest: List[dict] = []
    skipped = 0
    for c in clusters:
        out = set(gone.get(c["topicKey"], ()))
        keep = [n for n in c["nuggets"] if n.get("id") not in out]
        skipped += len(c["nuggets"]) - len(keep)
        if keep:
            rest.append({**c, "per_nugget": True, "nuggets": keep})
    return rest, skipped


def write_synth_batches(clusters: List[dict], repo: Path, out_dir: Path, pointer: Optional[dict] = None,
                        wiki_slugs: Optional[Dict[str, str]] = None, retry: frozenset = frozenset()) -> dict:
    """Write synth inputs and return the synth block of prepared.json.

    "payloads" are the batch dicts inline (at most MAX_SYNTH_CALLS), the only input a synth call sees;
    "batches" are their files, kept for audit. Topics past the last batch land in "deferred_topics".
    A `pointer` dict rides in every payload and in the block as "pointer_index".
    Nuggets whose id is in `retry` (sent before, left uncited) pack after all the others.
    """
    def only(wanted: bool) -> List[dict]:
        cut = [{**c, "nuggets": [n for n in c["nuggets"] if (n.get("id") in retry) is wanted]} for c in clusters]
        return synth_inputs([c for c in cut if c["nuggets"]], repo, wiki_slugs)

    inputs = only(False) if retry else synth_inputs(clusters, repo, wiki_slugs)
    again = only(True) if retry else []
    inputs = inputs + again
    topic_files: Dict[str, str] = {}
    seen: Dict[str, int] = {}
    for item in inputs:
        key = item["topic_key"]
        seen[key] = seen.get(key, 0) + 1
        suffix = "" if seen[key] == 1 else f".part{seen[key]}"
        path = out_dir / "topics" / f"{slugify(key)}{suffix}.json"
        write_json(path, item)
        topic_files.setdefault(key, path.as_posix())
    cluster_bytes = {c["topicKey"]: len(json.dumps(c)) for c in clusters}
    owner = {n.get("id"): c["topicKey"] for c in clusters for n in c.get("nuggets") or []}
    weight: Dict[str, int] = {}
    for item in inputs:
        # A judge-only key (per_nugget batch) names no cluster; it draws on its nuggets' owners.
        owners = {item["topic_key"]} | {owner[n] for n in item.get("cite_ids", []) if n in owner}
        weight[item["topic_key"]] = max(weight.get(item["topic_key"], 0), sum(cluster_bytes.get(k, 0) for k in owners))
    order = {"late": frozenset(id(i) for i in again)} if again else {}
    packed = pack_synth_batches(inputs, weight=weight, **order)
    kept, rest = packed[:MAX_SYNTH_CALLS], packed[MAX_SYNTH_CALLS:]
    payloads = [{"topics": batch, **({"pointer_index": pointer} if pointer else {})} for batch in kept]
    files = []
    for i, payload in enumerate(payloads, 1):
        path = out_dir / f"synth-batch-{i:02d}.json"
        write_json(path, payload)
        files.append(path.as_posix())
    sent = {i["topic_key"] for batch in kept for i in batch}
    deferred = sorted({i["topic_key"] for batch in rest for i in batch} - sent)
    # Judge keys (nugget-<batch>) name no cluster, so the coverage gate exempts deferred work by nugget id.
    deferred_ids = sorted({str(n) for batch in rest for i in batch for n in i.get("cite_ids", [])})
    block = {"batches": files, "payloads": payloads, "deferred_topics": deferred,
             "deferred_nugget_ids": deferred_ids, "topic_files": topic_files,
             "topics": len({i["topic_key"] for i in inputs}), "schema": SYNTH_SCHEMA,
             "schemas": [payload_schema(p) for p in payloads],
             "max_topic_tokens": max((estimate_tokens(i) for i in inputs), default=0)}
    if pointer:
        block["pointer_index"] = pointer
    return block


def _page_headings(lines: List[str]) -> List[Tuple[int, int, str]]:
    """(line index, level, text) of each heading; a `#` line inside a code fence is a comment, not a heading."""
    out, fence = [], ""
    for i, line in enumerate(lines):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if fence:
            if mark and mark.group(1).startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        elif mark:
            fence = mark.group(1)
        else:
            m = _HEADING.match(line)
            if m:
                out.append((i, len(m.group(1)), m.group(2).strip()))
    return out


def _section_span(lines: List[str], heading: str) -> Optional[Tuple[int, int]]:
    """[start, end) of the section whose heading text matches, case-insensitively; end is the next heading of equal or higher level."""
    want = heading.strip().lstrip("#").strip().lower()
    headings = _page_headings(lines)
    for at, (i, level, text) in enumerate(headings):
        if text.lower() == want:
            return i, next((j for j, below, _ in headings[at + 1:] if below <= level), len(lines))
    return None


def _provenance(cites: List[str], sources: Dict[str, str], run_id: str) -> str:
    """The comment closing a spliced block. The run id and source paths outlive the run's scratch files; the
    nugget ids alone do not."""
    parts = [", ".join(cites)]
    if run_id:
        parts.append(f"run: {run_id}")
    paths = list(dict.fromkeys(sources[c] for c in cites if sources.get(c)))
    if paths:
        parts.append(f"from: {', '.join(paths)}")
    return f"<!-- distilled: {'; '.join(parts)} -->"


_FENCE_START, _FENCE_END = "<!-- coordinator:fleet-only:start -->", "<!-- coordinator:fleet-only:end -->"
# external-constraint: the marker forms publish.py strips; a page that only names a marker opens no block.
_FENCE_MARK = re.compile(r"<!--\s*coordinator:fleet-only:(start|end)\s*-->")
_NAV_FOOTER = "[Directory guide](./DIRECTORY_GUIDE.md)"


def _open_fence(lines: List[str], at: int) -> Optional[int]:
    """Index of the line opening the fleet-only block that a line inserted at `at` would fall in, else None."""
    text = "".join(line if line.endswith("\n") else line + "\n" for line in lines[:at])
    last = None
    for last in _FENCE_MARK.finditer(text):
        pass
    return text.count("\n", 0, last.start()) if last and last.group(1) == "start" else None


def splice_ops(base: str, ops: List[dict], title: str, sources: Optional[Dict[str, str]] = None,
               run_id: str = "", published: bool = False, guide: bool = False) -> str:
    """Insert ops into a page: append to a named section, or create it; existing text is never removed.

    A missing page (empty base) starts from a scaffold H1, and ends with the nav line only when `guide` says
    a DIRECTORY_GUIDE.md sits beside it; an existing page's nav line is kept. An op's `marker` (its source
    date line) follows its markdown. Each op's cites land in a provenance comment after that; `sources`
    maps a nugget id to its source path. On a `published` page the comment is fenced fleet-only, since its
    paths and run id mean nothing to a public reader; publish refuses a nested fence.
    """
    minted = not base.strip()
    if minted:
        base = f"# {title}\n"
    lines = base.rstrip().split("\n")
    footer = guide if minted else lines[-1].strip() == _NAV_FOOTER
    if footer and not minted:
        lines = "\n".join(lines[:-1]).rstrip().split("\n")
    for op in ops:
        note = _provenance(op["cites"], sources or {}, run_id)
        span = _section_span(lines, op["section_heading"])
        end = len(lines) if span is None else _section_end(lines, span)
        if published and _open_fence(lines, end) is None:
            note = f"{_FENCE_START}{note}{_FENCE_END}"
        block = _without_own_heading(op) + (["", op["marker"]] if op.get("marker") else []) + [note]
        if span is None:
            lines += ["", f"## {op['section_heading'].strip().lstrip('#').strip()}", ""] + block
            continue
        lines[end:end] = [""] + block
        after = end + 1 + len(block)
        if after < len(lines) and lines[after].strip():
            lines.insert(after, "")
    if footer:
        lines += ["", _NAV_FOOTER]
    return "\n".join(lines) + "\n"


def _section_end(lines: List[str], span: Tuple[int, int]) -> int:
    """Where text appended to a section goes: past its last line, and before a fleet-only block that opens in the
    section and closes beyond it, since publish would strip the new text with that block."""
    end = span[1]
    fence = _open_fence(lines, end)
    if fence is not None and fence > span[0]:
        end = fence
    while end > span[0] + 1 and not lines[end - 1].strip():
        end -= 1
    return end


_MARKER_PREFIX = "_Source d"  # claim_check.marker lines; never a page summary


def _claim_item(heading: object, markdown: str, cites: List[str], nuggets: Dict[str, dict]) -> dict:
    """The check_claims item for one finding: its own words plus the nuggets it cites."""
    return {"text": f"{heading or ''}\n{markdown}",
            "nuggets": [{"content": nuggets.get(c, {}).get("content"), "date": nuggets.get(c, {}).get("date")}
                        for c in cites]}


def _without_own_heading(op: dict) -> List[str]:
    """The op's markdown lines, minus a leading heading that repeats its section_heading."""
    block = op["markdown"].strip("\n").split("\n")
    if block[0].lstrip().startswith("#") and block[1:] \
            and _plain(block[0].strip().lstrip("#")).lower() == _plain(op["section_heading"].strip().lstrip("#")).lower():
        return "\n".join(block[1:]).strip("\n").split("\n")
    return block


def _reject_reason(op: object, nugget_ids: set, repo: Path) -> Optional[str]:
    """Mechanical citation check: why an op is refused, or None. Stands in for model reads of HEAD."""
    if not isinstance(op, dict) or not all(isinstance(op.get(k), str) and op[k].strip()
                                           for k in ("section_heading", "markdown")) \
            or op.get("action") not in ("append", "new_section"):
        return "malformed-op"
    cites = op.get("cites")
    if not isinstance(cites, list) or not cites or not all(isinstance(c, str) for c in cites):
        return "no-cite"
    unknown = [c for c in cites if c not in nugget_ids]
    if unknown:
        return f"unknown-cite: {unknown[0]}"
    for ref in _CODE_PATH.findall(op["markdown"]):
        try:
            if not inside(repo, ref).exists():
                return f"stale-path: {ref}"
        except DriverError:
            return f"stale-path: {ref}"
    return None


def _plain(text: str) -> str:
    """Text without backticks and asterisks, whitespace collapsed, as lifted nugget text reads."""
    return re.sub(r"\s+", " ", re.sub(r"[*`]", "", text)).strip()


def _asserts(phrases: "re.Pattern[str]", plain: str) -> bool:
    """True when a phrase stands as a statement; one inside an if/when clause ("when the key is missing, ...")
    states a condition."""
    return any(not _CONDITIONAL.search(plain[:m.start()]) for m in phrases.finditer(plain))


def _defect_reason(item: dict, cites: List[str], nuggets: Dict[str, dict], entries: Dict[str, dict],
                   repo: Path) -> Optional[str]:
    """Why an op or home_suggestion's defect claim is refused, or None.

    Over a nugget from a shipped plan, wording that calls something planned or broken is refused
    outright. Otherwise exempt: a dated worked case, where every cited nugget is historical or stale_code_state in the
    payload (`entries`) and the markdown carries one of their dates.
    """
    markdown = item["markdown"]
    shown = [entries.get(c, {}) for c in cites]
    plain = _plain(markdown)
    if any((e.get("plan") or {}).get("shipped") for e in shown) \
            and (_asserts(_PLANNED_PHRASES, plain) or _asserts(_DEFECT_PHRASES, plain)):
        return "shipped-plan-claim"
    if all(e.get("historical") or e.get("stale_code_state") for e in shown) \
            and any(str(e["date"]) in markdown for e in shown if e.get("date")):
        return None
    if item.get("states_defect") is not True:
        return "unchecked-defect-claim" if _asserts(_DEFECT_PHRASES, plain) else None
    checks = item.get("defect_checks")
    if not isinstance(checks, list) or not checks:
        return "unchecked-defect-claim"
    cited = [_plain(str(nuggets.get(c, {}).get("content") or "")) for c in cites]
    for check in checks:
        if not (isinstance(check, dict) and isinstance(check.get("path"), str) and isinstance(check.get("text"), str)
                and check.get("expect") in ("present", "absent")):
            return "unchecked-defect-claim"
        path, text = _plain(check["path"]), _plain(check["text"])
        if not path or not text or not any(path in c and text in c for c in cited):
            return "unchecked-defect-claim"
        try:
            found = text in _plain(inside(repo, path).read_text(encoding="utf-8", errors="replace"))
        except (OSError, DriverError):
            return "unchecked-defect-claim"
        if found != (check["expect"] == "present"):
            return "defect-claim-no-longer-holds"
    return None


_DR_LED_SLUG = re.compile(r"dr-[0-9a-z]+(-|$)")


def _minted_page(title: str, placeholder: str, wiki_slugs: Dict[str, str], repo: Path) -> Optional[dict]:
    """The page a per-nugget topic lands on, named only by synth's page_title; None when no content title names one.

    A title whose slug is an existing wiki page lands there (homed). A title holding a path separator
    or led by a DR id, or one that slugifies to nothing, names no page.
    """
    slug = slugify(title)
    if not slug or re.search(r"[\\/]", title) or _DR_LED_SLUG.match(slug):
        return None
    if slug in wiki_slugs:
        return {"target": wiki_slugs[slug], "slug": slug, "homed": True, "title": title}
    target = f"{placeholder.rsplit('/', 1)[0]}/{slug}.md"
    return {"target": target, "slug": slug, "homed": inside(repo, target).is_file(), "title": title}


def _disk_spelling(repo: Path, rel: str) -> str:
    """`rel` with each part spelled as on disk where one entry matches it ignoring case, so one page has one
    path whether or not the filesystem is case-sensitive."""
    here, out = repo, []
    for part in rel.split("/"):
        try:
            names = os.listdir(here)
        except OSError:
            names = []
        if part not in names:
            same = [n for n in names if n.casefold() == part.casefold()]
            part = same[0] if len(same) == 1 else part
        out.append(part)
        here = here / part
    return "/".join(out)


def _suggested_page(hs: dict, wiki_slugs: Dict[str, str], wiki_dirs: List[str], minted: Dict[str, dict],
                    repo: Path) -> Tuple[Optional[dict], str]:
    """(page, "spliced" | "minted") for a home_suggestion, or (None, why it is refused).

    An existing wiki page is spliced. A missing path under `wiki_dirs` mints a page named by the
    title, never by the path; `minted` maps a title slug and a suggested path to the page already
    minted for it, so suggestions sharing either share one page.
    """
    given = posixpath.normpath(hs["wiki_path"].strip().replace("\\", "/"))
    if not path_bounds.contained(repo, repo / given):  # before any folder is listed
        return None, "outside-wiki-dirs"
    norm = _disk_spelling(repo, given)
    if decision_targets([{"target": norm}]):
        return None, "decision-directory"
    if posixpath.basename(norm).casefold() == "directory_guide.md":
        return None, "directory-guide"
    under = any(norm.startswith(d.rstrip("/") + "/") for d in wiki_dirs)
    if not path_bounds.contained(repo, repo / norm):  # a case-respelled part may be a link out
        return None, "outside-wiki-dirs"
    try:
        exists = inside(repo, norm).is_file()
    except DriverError:
        return None, "outside-wiki-dirs"
    if exists and norm.endswith(".md") and (under or norm in wiki_slugs.values()):
        slug = slugify(posixpath.basename(norm)[:-3])
        return {"target": norm, "slug": slug, "homed": True, "title": slug.replace("-", " ").title()}, "spliced"
    if exists or not under:
        return None, "outside-wiki-dirs"
    title = hs.get("title")
    page = _minted_page(title.strip(), norm, wiki_slugs, repo) if isinstance(title, str) else None
    if page is None:
        return None, "no-content-title"
    page = minted.get(norm.casefold()) or minted.setdefault(page["slug"], page)
    minted[norm.casefold()] = page
    if decision_targets([page]):
        return None, "decision-directory"
    return page, "minted"


def apply_synth(results: List[object], prepared: dict, repo: Path, out_dir: Path) -> Tuple[List[dict], dict]:
    """Splice synth output into staged page copies; returns (manifest rows, report).

    Ops with a missing or unknown cite, or a backticked repo path absent at HEAD, are
    rejected and listed; the rest land. Each item of a returned `decision_records` is listed rejected as
    decision-records-not-accepted and writes nothing; its nuggets stay uncited unless an op cites them. A topic
    with no landed op is reported under
    "unsynthesized"; the ones the synth named with nothing landing are also "no_ops_topics". Topic keys
    join by slug. "no_ops_reasons" maps each sent topic with nothing landing to its no_ops_reason, or
    "dropped" (never named) / "unreasoned"; "coverage" counts sent-topic nuggets cited ("covered"), judged and
    assigned. "dispositions" gives each nugget ADD_SECTION when a landed op cites it; else JUDGED:<reason> when a
    valid nugget_reasons entry, or its topic's no_ops_reason when nothing landed there, names it; else uncited.
    An invalid nugget_reasons entry is listed under "nugget_reasons_rejected".

    In a topic the payload sent with candidate `pages`, an op lands on its wiki_path, which every cited
    nugget must list as a candidate (else op-page-not-a-candidate). A judge-only topic (nugget-<scan batch
    id>, covering that batch's per_nugget nuggets) without `pages` splices nothing. Any other per_nugget
    topic splices only onto the page its page_title names (_minted_page), never its topic key; without a
    usable title its ops are rejected as per-nugget-no-content-title. Ops and suggestions whose defect
    claim fails _defect_reason are rejected and their nuggets read uncited.

    Each valid home_suggestion {wiki_path, kind, title, section_heading, markdown} is listed under
    "home_suggestions" and gets one "home_actions" row {nugget_id, wiki_path, action, reason}, action
    "spliced", "minted" or "rejected". "spliced" and coverage count cluster keys, not batch topics.
    """
    topics = {c["topicKey"]: c for c in prepared.get("clusters", [])}
    settled = {i for c in topics.values() for i in c.get(SETTLED_FIELD) or []}
    members: Dict[str, List[str]] = {}
    for k, c in topics.items():
        if c.get("per_nugget"):
            record_ids = {n.get("id") for n in record_nuggets(c)}
            for n in c["nuggets"]:
                if n.get("id") not in record_ids and n.get("id") not in settled:
                    members.setdefault(judge_topic_key(n.get("id")), []).append(k)
    judge_keys = {k for k in members if k not in topics}
    by_slug = {slugify(k): k for k in reversed(list(topics))}
    for k in sorted(judge_keys):
        by_slug.setdefault(slugify(k), k)
    ops_by_topic: Dict[str, List[dict]] = {}
    rejected: List[dict] = []
    named: set = set()
    claimed: Dict[str, str] = {}
    judged: Dict[str, str] = {}
    homes: Dict[str, dict] = {}
    titles: Dict[str, str] = {}
    bad_nugget_reasons: List[dict] = []
    nuggets = {n.get("id"): n for c in topics.values() for n in c["nuggets"]}
    owner = {n.get("id"): k for k, c in topics.items() for n in c["nuggets"]}
    payloads = (prepared.get("synth") or {}).get("payloads")
    sent_topics = [t for p in payloads or [] for t in p.get("topics", [])]
    entries = {n.get("id"): n for t in sent_topics for n in t.get("nuggets") or []}
    paged = {by_slug.get(slugify(t["topic_key"])) for t in sent_topics if t.get("pages")}
    sent_keys = {by_slug.get(slugify(t["topic_key"])) for t in sent_topics}
    shown = {by_slug.get(slugify(t["topic_key"])) for t in sent_topics if _shows_page(t)}
    page_ops: List[Tuple[str, dict]] = []
    unproven: set = set()
    for res in results:
        for t in (res.get("topics") if isinstance(res, dict) else None) or []:
            echoed = t.get("topic_key") if isinstance(t, dict) else None
            key = by_slug.get(slugify(echoed)) if isinstance(echoed, str) else None
            if key is None:
                rejected.append({"topic_key": echoed, "reason": "unknown-topic"})
                continue
            judge = key in judge_keys
            scope = list(dict.fromkeys(members[key])) if judge else [key]
            named.update(scope)
            allowed = NO_OPS_REASONS
            if (key in sent_keys and key not in shown) or (judge and key not in paged):
                allowed = tuple(r for r in NO_OPS_REASONS if r != PAGE_ONLY_REASON)
            if t.get("no_ops_reason") in allowed:
                for k in scope:
                    claimed.setdefault(k, t["no_ops_reason"])
            ids = {n.get("id") for k in scope for n in topics[k]["nuggets"]} - settled
            if judge:
                ids -= {n.get("id") for k in scope for n in record_nuggets(topics[k])}
            if isinstance(t.get("page_title"), str) and not judge:
                titles.setdefault(key, t["page_title"].strip())
            for nr in t.get("nugget_reasons") or []:
                if not (isinstance(nr, dict) and nr.get("nugget_id") in ids and nr.get("reason") in NO_OPS_REASONS
                        and ("home_suggestion" not in nr or _valid_home_suggestion(nr["home_suggestion"]))):
                    bad_nugget_reasons.append({"topic_key": key, "entry": nr})
                elif "home_suggestion" in nr:
                    homes.setdefault(nr["nugget_id"], nr["home_suggestion"])
                elif nr["reason"] not in allowed:
                    bad_nugget_reasons.append({"topic_key": key, "entry": nr})
                else:
                    judged.setdefault(nr["nugget_id"], nr["reason"])
            for op in t.get("ops") or []:
                homing = key in paged
                why = "judge-only-topic-has-ops" if judge and not homing else _reject_reason(op, ids, repo)
                if not why and homing:
                    target = op.get("wiki_path")
                    target = posixpath.normpath(target) if isinstance(target, str) else None
                    if not all(target in (entries.get(c, {}).get("candidates") or []) for c in op["cites"]):
                        why = "op-page-not-a-candidate"
                if not why:
                    why = _defect_reason(op, op["cites"], nuggets, entries, repo)
                    if why:
                        unproven.update(op["cites"])
                if why:
                    rejected.append({"topic_key": key, "reason": why})
                elif homing:
                    page_ops.append((target, op))
                else:
                    ops_by_topic.setdefault(key, []).append(op)
            for _ in t.get("decision_records") or []:
                rejected.append({"topic_key": key, "reason": DECISION_RECORDS_REJECTED, "decision_record": True})
    covered: Dict[str, str] = {}
    pages: Dict[str, dict] = {}
    minted: Dict[str, dict] = {}
    landed: set = set()
    wiki_slugs = prepared.get("wikiSlugs") or {}

    def land(page: dict, key: str, op: dict) -> None:
        pages.setdefault(page["target"], {**page, "topic_key": key, "ops": []})["ops"].append(op)
        for c in op["cites"]:
            covered.setdefault(c, "ADD_SECTION")
            landed.add(owner[c])

    queued: List[Tuple[dict, str, dict]] = []  # (page, topic key, op) that passed the mechanical checks
    for key in sorted(ops_by_topic):
        c = topics[key]
        if c.get("per_nugget"):
            page = _minted_page(titles.get(key, ""), c["wikiPath"], wiki_slugs, repo)
            if page is None:
                rejected.append({"topic_key": key, "reason": "per-nugget-no-content-title"})
                continue
            minted.setdefault(page["slug"], page)
        else:
            page = {"target": c["wikiPath"], "slug": c["slug"], "homed": bool(c.get("homed")),
                    "title": key.replace("-", " ").title()}
        queued.extend((page, key, op) for op in ops_by_topic[key])
    for target, op in page_ops:
        slug = slugify(posixpath.basename(target)[:-3])
        queued.append(({"target": target, "slug": slug, "homed": True, "title": slug.replace("-", " ").title()},
                       owner[op["cites"][0]], op))
    for page, key, _ in queued:
        if path_bounds.has_listed_word(repo, page["target"]):
            rejected.append({"topic_key": key, "reason": LISTED_WORD_PAGE})
    queued = [q for q in queued if not path_bounds.has_listed_word(repo, q[0]["target"])]
    queued_cites = {c for _, _, op in queued for c in op["cites"]}
    ordered_homes = [nid for k in sorted(topics) for nid in (n.get("id") for n in topics[k]["nuggets"])
                     if nid in homes]
    prepared_homes: Dict[str, Tuple[Optional[dict], str, Optional[dict], Optional[str]]] = {}
    for nid in ordered_homes:
        if nid in queued_cites:
            continue
        hs = homes[nid]
        page, verdict = _suggested_page(hs, wiki_slugs, prepared.get("wikiDirs") or ["docs/wiki"], minted, repo)
        op, why = None, verdict if page is None else None
        if page is not None and path_bounds.has_listed_word(repo, page["target"]):
            why = LISTED_WORD_PAGE
        elif page is not None:
            op = {"section_heading": hs.get("section_heading"), "action": "append",
                  "markdown": hs.get("markdown"), "cites": [nid]}
            why = _reject_reason(op, {nid}, repo)
            if not why:
                why = _defect_reason({**hs, "markdown": op["markdown"]}, [nid], nuggets, entries, repo)
        prepared_homes[nid] = (page, verdict, op, why)
    checked_homes = [nid for nid, (_, _, _, why) in prepared_homes.items() if not why]
    finding_ops = [op for _, _, op in queued] + [prepared_homes[n][2] for n in checked_homes]
    verdicts = claim_check.check_claims(
        [_claim_item(op["section_heading"], op["markdown"], op["cites"], nuggets) for op in finding_ops], repo,
        also=_engine_roots())
    held: List[dict] = []
    held_ids: set = set()

    def hold(key: str, ids: List[str], result: dict) -> str:
        held.append({"topic_key": key, "nugget_ids": list(ids), "gone": result["gone"], "date": result["date"]})
        held_ids.update(ids)
        return f"held-stale-name: {', '.join(result['gone'])}"

    for (page, key, op), result in zip(queued, verdicts):
        if result["verdict"] == "held":
            rejected.append({"topic_key": key, "reason": hold(key, op["cites"], result)})
        else:
            land(page, key, {**op, "marker": claim_check.marker(result)})
    home_results = dict(zip(checked_homes, verdicts[len(queued):]))
    home_actions: List[dict] = []
    suggestions: List[dict] = []
    cited_by_op = set(covered)
    for nid in ordered_homes:
        hs = homes[nid]
        wiki_path = hs["wiki_path"].strip()
        suggestions.append({"nugget_id": nid, "wiki_path": wiki_path, "kind": hs["kind"]})
        action, why = "rejected", "already-landed"
        if nid not in cited_by_op and nid in prepared_homes:
            page, verdict, op, why = prepared_homes[nid]
            if not why:
                result = home_results[nid]
                if result["verdict"] == "held":
                    why = hold(owner[nid], [nid], result)
                else:
                    land(page, owner[nid], {**op, "marker": claim_check.marker(result)})
                    action, wiki_path = verdict, page["target"]
        elif nid not in cited_by_op:
            why = "held-stale-name"
        if why and why != "already-landed" and not why.startswith("held-stale-name"):
            unproven.add(nid)
        home_actions.append({"nugget_id": nid, "wiki_path": wiki_path, "action": action, "reason": why})
    rows = []
    sources = {nid: str(n["source"]) for nid, n in nuggets.items() if n.get("source")}
    staged_names: set = set()
    for entry in pages.values():
        target = inside(repo, entry["target"])
        base = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
        name, n_same = entry["slug"], 1
        while name in staged_names:
            n_same += 1
            name = f"{entry['slug']}-{n_same}"
        staged_names.add(name)
        staged = out_dir / "staged" / f"{name}.md"
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_text(splice_ops(base, entry["ops"], entry["title"], sources,
                                     str(prepared.get("runId") or ""),
                                     published=entry["target"].startswith("coordinator/"),
                                     guide=(target.parent / "DIRECTORY_GUIDE.md").is_file()), encoding="utf-8")
        staged_path = staged.relative_to(repo) if staged.is_relative_to(repo) else staged
        rows.append({"staged": staged_path.as_posix(), "target": entry["target"],
                     "topic_key": entry["topic_key"], "homed": entry["homed"]})
    dispositions = []
    deferred = _deferred_ids(prepared)
    for key in sorted(topics):
        for n in topics[key]["nuggets"]:
            nid = n.get("id")
            if nid in settled:
                continue
            row = {"topic_key": key, "nugget_id": nid, "disposition": covered.get(nid, DISPOSITION_UNCITED)}
            if row["disposition"] == DISPOSITION_UNCITED and nid not in unproven:
                why = judged.get(nid) or (claimed.get(key) if key in named and key not in landed
                                          and nid not in deferred else None)
                if why:
                    row["disposition"] = f"{DISPOSITION_JUDGED}{why}"
                    row["reason"] = why
            if nid in held_ids:
                row["held"] = True
                if row["disposition"] != "ADD_SECTION":
                    row["disposition"], row["reason"] = f"{DISPOSITION_JUDGED}stale-code-state", "stale-code-state"
            dispositions.append(row)
    sent = {m for t in sent_topics if slugify(t["topic_key"]) in by_slug
            for m in (members[by_slug[slugify(t["topic_key"])]] if by_slug[slugify(t["topic_key"])] in judge_keys
                      else [by_slug[slugify(t["topic_key"])]])} if payloads else set(topics)
    no_ops_reasons = {k: claimed.get(k, NO_OPS_UNREASONED) if k in named else NO_OPS_DROPPED
                      for k in sorted(sent - landed)}
    assigned = [d for d in dispositions if d["topic_key"] in sent]
    return rows, {"spliced": sorted(landed), "rejected": rejected, "held": held,
                  "unsynthesized": sorted(k for k in set(topics) - landed
                                          if not topics[k]["nuggets"]
                                          or any(n.get("id") not in settled for n in topics[k]["nuggets"])),
                  "no_ops_topics": sorted(named - landed),
                  "no_ops_reasons": no_ops_reasons,
                  "coverage": {"covered": sum(_is_cited(d["disposition"]) for d in assigned),
                               "judged": sum(d["disposition"].startswith(DISPOSITION_JUDGED) for d in assigned),
                               "assigned": len(assigned)},
                  "nugget_reasons_rejected": bad_nugget_reasons,
                  "home_suggestions": suggestions,
                  "home_actions": home_actions,
                  "dispositions": dispositions}


DECISION_HOMES = ("docs/decisions", "coordinator/docs/decisions")


def decision_targets(rows: List[dict]) -> List[str]:
    """Manifest row targets under a decision-record directory, normalised, sorted and unique."""
    out = set()
    for r in rows:
        norm = posixpath.normpath(str(r.get("target", "")).replace("\\", "/"))
        padded = "/" + norm.casefold().strip("/") + "/"
        if any("/" + d + "/" in padded for d in DECISION_HOMES):
            out.add(norm)
    return sorted(out)


# --------------------------------------------------------------------------- judgment precheck

DEFAULT_MIN_CONVERGENCE = 3
SIDECAR_ROOTS = (".coordinator-local/subagent-share", ".coordinator-local/plan-sidecars", "docs/plans", "archive/specs")
JUDGMENT_DIR = "docs/wiki/codebase-judgment"
INELIGIBLE_STATUSES = {"em-rejected", "suspended"}
_SIDECAR_HEAD_CHARS = 16000
_LEDGER_FENCE = re.compile(r"^##\s+Findings Ledger\s*$.*?^```json[ \t]*\r?\n(.*?)^```", re.S | re.M)


def _plan_stem(ref: str) -> str:
    return Path(str(ref).replace("\\", "/")).stem


def _ledger_has_eligible_row(text: str) -> bool:
    """True unless the sidecar's ledger parses to rows that are all rejected or suspended (or empty).
    An absent or unparseable ledger stays eligible: only the dispatched agent can read past it."""
    m = _LEDGER_FENCE.search(text)
    if not m:
        return True
    try:
        rows = json.loads(m.group(1))
    except ValueError:
        return True
    if not isinstance(rows, list):
        return True
    return any(not (isinstance(r, dict) and r.get("status") in INELIGIBLE_STATUSES) for r in rows)


def judgment_precheck(repo: Path, batches: List[dict], min_convergence: object = None) -> dict:
    """Mechanical Phase 2.5 gate. Counts the distinct batch-named plans that a `findings_ledger:`
    sidecar joins (via `target_plan:`/`plan:` filename stem) with at least one non-rejected,
    non-suspended ledger row, and lists the existing judgment entries. `dispatch` is True when that
    count reaches the threshold, or when an existing entry has at least one eligible plan to
    increment it. `eligible_sidecars` is the whole list the scout may open, without documents from a
    refused sender. The result is an upper bound: claim-topic grouping and mechanical-finding
    exclusion stay with the agents it admits."""
    threshold = min_convergence if isinstance(min_convergence, int) and not isinstance(min_convergence, bool) \
        and min_convergence > 0 else DEFAULT_MIN_CONVERGENCE
    batch_stems = {_plan_stem(f) for b in batches or [] if isinstance(b, dict)
                   for f in b.get("files") or [] if isinstance(f, str)}
    sidecars_seen = 0
    eligible: set = set()
    joined: List[str] = []
    for root in SIDECAR_ROOTS:
        base = repo / root
        if not base.is_dir():
            continue
        for dirpath, _dirs, names in os.walk(base):
            for name in names:
                if not name.endswith(".md"):
                    continue
                path = Path(dirpath) / name
                try:
                    with path.open("r", encoding="utf-8", errors="replace") as fh:
                        head = fh.read(_SIDECAR_HEAD_CHARS)
                    fm, _ = _split_frontmatter(head)
                    if "findings_ledger" not in fm and not re.search(r"^findings_ledger:", head, re.M):
                        continue
                    sidecars_seen += 1
                    ref = fm.get("target_plan") or fm.get("plan")
                    if not ref or _plan_stem(ref) not in batch_stems:
                        continue
                    rel = path.relative_to(repo).as_posix()
                    if _ledger_has_eligible_row(path.read_text(encoding="utf-8", errors="replace")) \
                            and not path_bounds.from_refused_sender(repo, rel):
                        eligible.add(_plan_stem(ref))
                        joined.append(rel)
                except OSError:
                    continue
    jdir = repo / JUDGMENT_DIR
    entries = sorted(p.relative_to(repo).as_posix() for p in jdir.glob("*.md")) if jdir.is_dir() else []
    distinct = len(eligible)
    return {"sidecars_seen": sidecars_seen, "distinct_eligible_plans": distinct,
            "eligible_plans": sorted(eligible), "eligible_sidecars": sorted(joined), "existing_judgment_entries": entries,
            "min_convergence": threshold,
            "dispatch": distinct >= threshold or (bool(entries) and distinct >= 1)}


CITING_ROOTS = ("docs", "tasks", "archive", "state/handoffs")


def citing_files(repo: Path, artifacts: Iterable[str]) -> Dict[str, List[str]]:
    """Which files under CITING_ROOTS hold each artifact's path: the only ones the citation-repoint agents may open.

    An artifact also cited from a refused sender's document is left out, so it stays blocked and is kept. A listed
    subfolder is not searched. Empty when git cannot answer."""
    wanted = sorted(set(artifacts))
    roots = [r for r in CITING_ROOTS if (repo / r).is_dir()]
    if not wanted or not roots:
        return {}
    try:
        done = path_bounds.run_program(["git", "-C", str(repo), "grep", "--untracked", "-I", "-o", "-F", "-z", "-f", "-", "--",
                                        *roots, *(f":(exclude,icase,literal){f}" for f in path_bounds.listed_under(repo))],
                                       repo, input="\n".join(wanted) + "\n", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return {}
    found: Dict[str, set] = {}
    for line in done.stdout.split("\n") if done.returncode == 0 else []:
        file, _, artifact = line.partition("\0")
        if artifact and file != artifact:
            found.setdefault(artifact, set()).add(file)
    judged = {f: path_bounds.from_refused_sender(repo, f) for f in set().union(*found.values())}
    return {a: sorted(files) for a, files in sorted(found.items()) if not any(judged[f] for f in files)}


# --------------------------------------------------------------------------- path preflight

def _list_of(obj: object, key: str) -> list:
    value = obj.get(key) if isinstance(obj, dict) else None
    return value if isinstance(value, list) else []


def _check_each(bounds: path_bounds.Bounds, values: object, what: str) -> None:
    """bounds.check every non-empty path among `values`; other shapes are left to the reader of them."""
    for value in values:
        if isinstance(value, (str, Path)) and str(value):
            bounds.check(value, what)


def _preflight_input_shards(bounds: path_bounds.Bounds, input_file: Path) -> None:
    """The scope's batch and slug shard files and its input.json, before load_input opens them."""
    manifest = read_json(input_file)
    for key in ("batchFiles", "slugShardFiles"):
        for rel in _list_of(manifest, key):
            if isinstance(rel, str):
                bounds.check(input_file.parent / rel, key)
    bounds.check(input_file.parent / "input.json", "input.json")


def _preflight_scope(bounds: path_bounds.Bounds, repo: Path, out_dir: Path, run_id: str, loaded: dict,
                     nuggets: list) -> None:
    bounds.repo_root(loaded.get("repoRoot"))
    _check_each(bounds, (str(f) for b in loaded["batches"] for f in b["files"]), "batch file")
    _check_each(bounds, loaded["wikiSlugs"].values(), "wikiSlugs page")
    for folder in loaded.get("wikiDirs") or ["docs/wiki"]:  # a cluster can name a page wikiSlugs does not list
        bounds.tree(folder, "wikiDirs")
    _check_each(bounds, (n.get("source") for n in nuggets if isinstance(n, dict)), "nugget source")
    bounds.tree(out_dir, "run folder")
    for root in (*SIDECAR_ROOTS, JUDGMENT_DIR):
        bounds.tree(root, root)
    if path_bounds.contained(repo, out_dir) and out_dir.parent.is_dir():
        for sibling in out_dir.parent.iterdir():
            if sibling.name.startswith(f"{run_id}-b"):
                bounds.tree(sibling, "batch run folder")


def _preflight_prepared(bounds: path_bounds.Bounds, prepared: dict) -> None:
    bounds.repo_root(prepared.get("repoRoot"))
    for batch in _list_of(prepared, "batches"):
        _check_each(bounds, _list_of(batch, "files"), "prepared batch file")
    for cluster in _list_of(prepared, "clusters"):
        _check_each(bounds, [cluster.get("wikiPath")], "prepared wikiPath")
        _check_each(bounds, (n.get("source") for n in _list_of(cluster, "nuggets")), "prepared nugget source")
    _check_each(bounds, (r.get("artifact_path") for r in _list_of(prepared, "crossRepoDispositions")),
                "prepared cross-repo memo_path")
    _check_each(bounds, (prepared.get("wikiSlugs") or {}).values(), "prepared wikiSlugs page")
    for wiki_dir in _list_of(prepared, "wikiDirs"):
        if isinstance(wiki_dir, str) and wiki_dir:
            bounds.tree(wiki_dir, "prepared wikiDirs")


def _preflight_finalize(bounds: path_bounds.Bounds, manifests: List[dict], repo: Path, out_dir: Path, run_id: str,
                        sharded: bool) -> None:
    """Every path the manifests and the prepared files they lead to name, before finalize writes anything."""
    wiki_dirs: List[str] = []
    for m in manifests:
        for row in _list_of(m, "files"):
            if isinstance(row, dict):
                _check_each(bounds, [row.get("staged")], "files[].staged")
                if not decision_targets([row]):  # that row halts the run before its target is opened
                    _check_each(bounds, [row.get("target")], "files[].target")
        _check_each(bounds, _list_of(m, "synth_results"), "synth_results")
        _check_each(bounds, [m.get("prepared")], "prepared")
        for key, fields in (("deletions", ("artifact_path", "citation_target")), ("archive", ("src", "dst"))):
            for row in _list_of(m, key):
                if isinstance(row, dict):
                    for field in fields:
                        _check_each(bounds, [row.get(field)], f"{key}[].{field}")
        wiki_dirs += [d for d in _list_of(m, "wikiDirs") if isinstance(d, str) and d]
    _check_each(bounds, wiki_dirs, "wikiDirs")
    register = _register_module().REGISTER_REL
    for folder in (out_dir, repo / SCRATCH_ROOT / run_id, "docs/wiki", "docs/decisions", "state/handoffs", register,
                   *wiki_dirs):
        bounds.tree(folder, str(folder))
    if path_bounds.contained(repo, out_dir) and out_dir.parent.is_dir():
        for sibling in out_dir.parent.iterdir():
            if sibling.name != run_id and run_id.startswith(sibling.name):
                bounds.check(sibling / BATCHES_INDEX, "parent batches index")

    leg2 = manifests[0].get("leg") == 2
    synth = any(m.get("synth_results") for m in manifests)
    index_file = out_dir / SHARDS_INDEX
    prepared_files: List[Path] = []
    if (sharded or leg2) and index_file.is_file():
        for entry in _list_of(read_json(index_file), "shards"):
            path = entry.get("path") if isinstance(entry, dict) else None
            if isinstance(path, str):
                prepared_files.append(bounds.check(out_dir / path, "shard index path"))
    elif leg2:
        prepared_files.append(out_dir / "prepared.json")
    if synth and not sharded:
        given = manifests[0].get("prepared")
        prepared_files.append(repo / given if given else out_dir / "prepared.json")
    for path in prepared_files:
        if path.is_file():  # a missing one keeps its own error where it is read
            _preflight_prepared(bounds, read_prepared(path))
    splice = out_dir / "splice-report.json"
    if leg2 and splice.is_file():
        read_json(splice)


# --------------------------------------------------------------------------- prepare

def _any_topic_can_write(payloads: List[dict], repo: Path, loaded: dict) -> bool:
    """True when a sent topic carries a page, or a judge-only home_suggestion has a wiki to land in: the scope
    indexes a wiki page or a wiki directory exists."""
    if any(not t.get("judge_only") for p in payloads for t in p["topics"]):
        return True
    return bool(loaded["wikiSlugs"]) or any((repo / d).is_dir() for d in loaded.get("wikiDirs") or ["docs/wiki"])


def _drop_left_out_digests(repo: Path, bounds: path_bounds.Bounds, folder: Path, batches: List[dict]) -> None:
    """Delete distill.scope's own copies of the documents left out here: agents may look in the run folder."""
    if path_bounds._is_link(str(folder)):
        return
    digests = [d for b in batches for f, d in (b.get("digests") or {}).items()
               if path_bounds.from_refused_sender(repo, str(f))]
    for digest in [bounds.check(d, "digest") for d in digests]:
        if digest.is_file() and path_bounds.contained(folder, digest):
            digest.unlink()


def _without_refused_senders(repo: Path, loaded: dict, nuggets: list) -> Tuple[dict, list, List[str]]:
    """The scope and nuggets without the documents left out by sender or listed word, and their paths."""
    out = {str(f) for b in loaded["batches"] for f in b["files"]}
    out |= {str(n["source"]) for n in nuggets if isinstance(n, dict) and n.get("source")}
    out = {f for f in out if path_bounds.from_refused_sender(repo, f)}
    if not out:
        return loaded, nuggets, []
    batches = []
    for batch in loaded["batches"]:
        kept = {**batch, "files": [f for f in batch["files"] if str(f) not in out]}
        if isinstance(batch.get("digests"), dict):
            kept["digests"] = {f: d for f, d in batch["digests"].items() if f not in out}
        if kept["files"]:
            batches.append(kept)
    if not batches:
        raise DriverError("empty-input-batches", f"every file in this scope is left out by {path_bounds.SENDERS_KEY}, "
                                                 f"{path_bounds.WORDS_KEY} or {path_bounds.REFUSAL_KEY}")
    return ({**loaded, "batches": batches, "batch_count": len(batches),
             "total_file_count": sum(len(b["files"]) for b in batches)},
            [n for n in nuggets if not (isinstance(n, dict) and str(n.get("source")) in out)], sorted(out))


def prepare(repo: Path, input_file: Path, nuggets_file: Optional[Path], verdicts_file: Optional[Path],
            run_id: Optional[str], out_dir: Optional[Path], store: str,
            pointer_index: Optional[Path] = None, cross_repo: Optional[List[Path]] = None) -> dict:
    timings: Dict[str, float] = {}
    refused = path_bounds.read_refusals()
    bounds = path_bounds.Bounds(repo, out_dir, refused)
    for path, what in ((input_file, "--input-file"), (nuggets_file, "--nuggets"), (verdicts_file, "--verdicts"),
                       (pointer_index, "--pointer-index"), (store, "--store")):
        if path is not None:
            bounds.check(path, what)
    try:
        cross_rows = disposal_rows.cross_repo_rows_from(cross_repo or [], bounds)
    except (OSError, ValueError) as exc:
        raise DriverError("unusable-input", str(exc)) from exc
    pointer_entries = load_pointer_index(pointer_index) if pointer_index else None
    _check_each(bounds, (e["path"] for e in pointer_entries or []), "pointer index path")
    t = time.perf_counter()
    _preflight_input_shards(bounds, input_file)
    loaded = load_input(input_file)
    timings["load"] = time.perf_counter() - t
    run_id = check_run_id(run_id or loaded.get("runId") or new_run_id())
    if out_dir is None:  # the default run folder is no --out-dir: a link may not take it out of the repo
        bounds.check(repo / SCRATCH_ROOT / run_id, "run folder")
    out_dir = out_dir or repo / SCRATCH_ROOT / run_id
    bounds = path_bounds.Bounds(repo, out_dir, refused)

    nuggets: List[dict] = []
    if nuggets_file:
        raw = read_json(nuggets_file)
        nuggets = raw.get("nuggets") if isinstance(raw, dict) else raw
        if not isinstance(nuggets, list):
            raise DriverError("unusable-input", "nuggets file must hold a list or {nuggets: [...]}")
    verdicts = read_json(verdicts_file) if verdicts_file else None
    _preflight_scope(bounds, repo, out_dir, run_id, loaded, nuggets)
    _drop_left_out_digests(repo, bounds, Path(input_file).parent / "digest", loaded["batches"])
    loaded, nuggets, left_out = _without_refused_senders(repo, loaded, nuggets)
    out_dir.mkdir(parents=True, exist_ok=True)
    _clear_batches(out_dir, run_id, repo)
    if cross_rows:
        loaded = {**loaded, "crossRepoDispositions": cross_rows}
    run = functools.partial(_prepare_run, repo, verdicts=verdicts, store=store, pointer_entries=pointer_entries,
                            pointer_index=pointer_index)
    listed = {"refused_repos_listed": len(refused), "refused_senders_listed": len(path_bounds.senders()),
              "refused_words_listed": len(path_bounds.path_words()), "left_out_by_sender": left_out}
    try:
        return {**run(loaded, nuggets=nuggets, run_id=run_id, out_dir=out_dir, timings=timings), **listed}
    except DriverError as exc:
        if exc.code != "launch-over-cap":
            raise
        if not path_bounds.contained(repo, out_dir.parent):
            child = out_dir.parent / f"{run_id}-b1"
            raise path_bounds.PathRefusal(path_bounds.ESCAPES, f"this scope needs cutting into batch folders beside "
                                          f"--out-dir, such as {str(child)!r}, outside the repo and the run folder")
        return {**_prepare_batches(run, input_file, loaded, nuggets, run_id, out_dir, exc), **listed}


def _prepare_run(repo: Path, loaded: dict, *, nuggets: List[dict], verdicts: object, run_id: str, out_dir: Path,
                 store: str, pointer_entries: Optional[List[dict]], pointer_index: Optional[Path],
                 timings: Dict[str, float], child: bool = False,
                 positions: Optional[Dict[Tuple[str, str], int]] = None) -> dict:
    """Prepare one launchable run dir from a loaded scope. A launch that cannot fit raises DriverError
    launch-over-cap, leaving no prepared file, with `launch_bytes`, `budget` and `unhomed_sources` set on it.
    A `child` run is one batch of a cut scope; `positions` keeps its nugget ids those of the uncut scope."""
    curated = verdicts if (isinstance(verdicts, dict) and isinstance(verdicts.get("verdicts"), list)
                           and isinstance(verdicts.get("counts"), dict)) else None

    t = time.perf_counter()
    read_files: List[str] = []
    file_fates: List[dict] = []
    boilerplate: List[dict] = []
    lifted = lift_batches(repo, loaded["batches"], loaded["wikiSlugs"], read_files, file_fates, boilerplate, positions)
    write_json(out_dir / "dropped-boilerplate.json", boilerplate)
    boilerplate_counts: Dict[str, int] = {}
    for section in boilerplate:
        title = " ".join(section["title"].lower().split())
        boilerplate_counts[title] = boilerplate_counts.get(title, 0) + 1
    nuggets = nuggets + lifted
    vmap = _verdict_map(verdicts)
    if vmap is not None:
        for n in lifted:
            vmap.setdefault(n["system_tag"], {"verdict": "keep"})
        verdicts = vmap
    timings["lift"] = time.perf_counter() - t

    t = time.perf_counter()
    clusters, dropped = cluster_nuggets(nuggets, loaded["wikiSlugs"], loaded.get("wikiDirs") or ["docs/wiki"], verdicts)
    timings["cluster"] = time.perf_counter() - t

    t = time.perf_counter()
    hashes = source_hashes(clusters, repo, out_dir, store)
    timings["source-hash"] = time.perf_counter() - t
    unchanged = sorted(k for k, v in hashes.items() if v.get("unchanged") is True)

    t = time.perf_counter()
    cands, cand_status = candidates([c for c in clusters if c["topicKey"] not in unchanged], repo, out_dir)
    timings["candidates"] = time.perf_counter() - t

    t = time.perf_counter()
    synth_clusters = [c for c in clusters if c["topicKey"] not in unchanged]
    settled, retry = recorded_nuggets(synth_clusters, repo, repo / store)
    if settled:
        clusters = [{**c, **({SETTLED_FIELD: held} if (held := [n.get("id") for n in c["nuggets"]
                                                              if n.get("id") in settled]) else {})}
                    for c in clusters]
        synth_clusters = [{**c, "nuggets": [n for n in c["nuggets"] if n.get("id") not in settled]}
                          for c in synth_clusters]
        synth_clusters = [c for c in synth_clusters if c["nuggets"]]
    pointer = None
    if pointer_entries is not None:
        withheld = pointer_covered_ids(synth_clusters, pointer_entries)
        synth_clusters, skipped = split_by_pointer(synth_clusters, pointer_entries)
        judged = {c["topicKey"] for c in synth_clusters}
        clusters = [{**c, **({"per_nugget": True} if c["topicKey"] in judged else {}),
                     **({POINTER_COVERED_FIELD: withheld[c["topicKey"]]} if c["topicKey"] in withheld else {})}
                    for c in clusters]
        try:
            shown = pointer_index.resolve().relative_to(repo).as_posix()
        except ValueError:
            shown = pointer_index.resolve().as_posix()
        pointer = {"path": shown, "entries": len(pointer_entries), "covered_nuggets": skipped,
                   "instruction": f"The sections of the pointer index at {shown} are covered by pointer and are not in "
                                  "this payload. Write a short synthesis that links to the index; never restate its entries."}
    synth = write_synth_batches(synth_clusters, repo, out_dir, pointer, loaded["wikiSlugs"], frozenset(retry))
    if not child and synth["payloads"] and not _any_topic_can_write(synth["payloads"], repo, loaded):
        for stale in [*out_dir.glob("prepared*.json"), out_dir / SHARDS_INDEX]:
            stale.unlink(missing_ok=True)
        raise DriverError("no-writable-topic", "no synth topic carries a page and the repo has no wiki page or "
                                               "wiki directory for a home_suggestion to land in; not launching")
    timings["synth-inputs"] = time.perf_counter() - t

    t = time.perf_counter()
    precheck = judgment_precheck(repo, loaded["batches"], loaded.get("minConvergence"))
    timings["judgment-precheck"] = time.perf_counter() - t

    prepared = {
        **loaded,
        "judgmentPrecheck": precheck,
        "citing": citing_files(repo, (str(f) for b in loaded["batches"] for f in b["files"])),
        "synth": synth,
        "runId": run_id,
        "repoRoot": str(repo),
        "clusters": clusters,
        "dropped_nuggets": [n.get("id") for n in dropped],
        "lifted_nuggets": len(lifted),
        "dropped_boilerplate": boilerplate_counts,
        "sourceHashes": hashes,
        "unchangedTopics": unchanged,
        "candidates": cands,
        "candidates_status": cand_status,
        "classifiedFiles": list(dict.fromkeys(read_files)),
        "file_fates": file_fates,
        "requiredAgentTypes": sorted({DISTILL_WRITER_TYPE, LEAN_SHELL_TYPE, *([SYNTH_AGENT_TYPE] if synth["payloads"] else [])}),
        "agent_spawns": 0,
        "timings": {k: round(v, 4) for k, v in timings.items()},
    }
    if curated is not None:
        # Leg 2 checks each curated list against a count beside it; the op's return carries none.
        curated = {**curated, **{f"{k[:-1]}Count": len(curated[k])
                                 for k in ("judgmentClusters", "contradictionClusters")
                                 if isinstance(curated.get(k), list)}}
        prepared["curated"] = curated
    for stale in [*out_dir.glob("prepared-[0-9][0-9].json"), out_dir / SHARDS_INDEX]:
        stale.unlink(missing_ok=True)
    write_prepared(out_dir / "prepared.json", prepared)
    launch = launch_bytes(out_dir / "prepared.json")
    budget = LAUNCH_CAP_BYTES - LAUNCH_MARGIN_BYTES
    report = {"status": "ok", "run_id": run_id,
              "clusters": len(clusters), "unchanged": len(unchanged), "agent_spawns": 0,
              "judgmentPrecheck": precheck,
              "timings": prepared["timings"]}
    if launch <= budget:
        return {**report, "prepared": (out_dir / "prepared.json").as_posix()}
    entries = []
    try:
        for shard in shard_prepared(prepared, budget):
            path = out_dir / f"prepared-{shard[SHARD_KEY]['index']:02d}.json"
            write_prepared(path, shard)
            entries.append({"path": path.as_posix(), "index": shard[SHARD_KEY]["index"],
                            "launch_bytes": launch_bytes(path),
                            "payloads": len(shard["synth"]["payloads"]),
                            "topics": sorted({k for p in shard["synth"]["payloads"] for k in _payload_keys(p)})})
        over = [e for e in entries if e["launch_bytes"] > budget]
        if over:
            raise DriverError("launch-over-cap", f"shard {over[0]['path']} is {over[0]['launch_bytes']} bytes, over the "
                                                 f"{budget}-byte budget ({LAUNCH_CAP_BYTES} cap less a "
                                                 f"{LAUNCH_MARGIN_BYTES}-byte margin); the Workflow tool refuses the launch")
    except DriverError as exc:
        for stale in [out_dir / "prepared.json", *(Path(e["path"]) for e in entries)]:
            stale.unlink(missing_ok=True)
        exc.launch_bytes, exc.budget = launch, budget
        exc.unhomed_sources = [{str(n.get("source", "")).replace("\\", "/") for n in c["nuggets"]}
                               for c in clusters if not c.get("homed")]
        raise
    (out_dir / "prepared.json").unlink()
    write_json(out_dir / SHARDS_INDEX, {"run_id": run_id, "budget": budget, "shards": entries})
    return {**report, "shards": entries, "shards_index": (out_dir / SHARDS_INDEX).as_posix()}


BATCHES_INDEX = "launch-batches.json"


def _drop_prepared(run_dir: Path) -> None:
    for stale in [run_dir / "prepared.json", *run_dir.glob("prepared-[0-9][0-9].json"), run_dir / SHARDS_INDEX]:
        stale.unlink(missing_ok=True)


def _clear_batches(out_dir: Path, run_id: str, repo: Path) -> None:
    """Remove the prepared files of the batches an earlier prepare of this run named, and its index."""
    index = out_dir / BATCHES_INDEX
    if not index.is_file():
        return
    old = read_json(index)
    siblings = path_bounds.contained(repo, out_dir)  # beside an outside run folder nothing is looked at
    for entry in (old.get("batches") or []) if siblings and isinstance(old, dict) else []:
        name = str(entry.get("run_id", "")) if isinstance(entry, dict) else ""
        if name.startswith(f"{run_id}-b") and _RUN_ID_RE.match(name):
            _drop_prepared(out_dir.parent / name)
    index.unlink()


def _split_point(files: List[Tuple[int, str]], unhomed_sources: List[set]) -> int:
    """Where to halve `files`: within the middle half, the cut separating the fewest files that feed one
    un-homed cluster, then the one nearest the middle."""
    n = len(files)
    at = {rel.replace("\\", "/"): i for i, (_, rel) in enumerate(files)}
    spans = [(min(held), max(held)) for held in ([at[s] for s in src if s in at] for src in unhomed_sources) if held]
    low = max(1, n // 4)
    return min(range(low, n - low + 1),
               key=lambda p: (sum(1 for first, last in spans if first < p <= last), abs(p - n / 2)))


def _write_child_dir(child_dir: Path, input_file: Path, manifest: dict, loaded: dict, run_id: str) -> None:
    """Write the scope files of one batch: workflow-input.json, its batch and slug shard files, and input.json
    when the parent has one (distill.launch_args reads the run's args from it)."""
    child_dir.mkdir(parents=True, exist_ok=True)
    held = {str(f) for b in loaded["batches"] for f in b["files"]}
    names = []
    for rel in manifest["batchFiles"]:
        source = read_json(inside(input_file.parent, rel))
        files = [f for f in source["files"] if str(f) in held]
        if not files:
            continue
        body = {**source, "files": files, "file_count": len(files)}
        if isinstance(source.get("digests"), dict):
            body["digests"] = {k: v for k, v in source["digests"].items() if k in held}
        write_json(inside(child_dir, rel), body)
        names.append(rel)
    for rel in manifest["slugShardFiles"]:
        target = inside(child_dir, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(inside(input_file.parent, rel), target)
    write_json(child_dir / "workflow-input.json", {
        **manifest, "runId": run_id, "batchFiles": names,
        "batch_count": len(loaded["batches"]), "total_file_count": loaded["total_file_count"]})
    scope = input_file.parent / "input.json"
    if scope.is_file():
        parent = read_json(scope)
        batches = [[f for f in b if str(f) in held] for b in parent.get("batches") or []]
        write_json(child_dir / "input.json", {**parent, "run_id": run_id, "batches": [b for b in batches if b]})


def _prepare_batches(run: functools.partial, input_file: Path, loaded: dict, nuggets: List[dict], run_id: str,
                     out_dir: Path, over: DriverError) -> dict:
    """Cut a scope whose launch cannot fit into child runs that each do, and index them in BATCHES_INDEX.

    Children are sibling run dirs `<run-id>-b1`, `-b2`, then `-b1b1`, listed in file order. A single file
    that cannot fit raises launch-over-cap naming it, leaving no index and no child."""
    manifest = read_json(input_file)
    positions = {(str(b.get("batchId", "")), str(rel).replace("\\", "/")): i
                 for b in loaded["batches"] for i, rel in enumerate(b["files"])}
    made: List[Path] = []
    done: List[dict] = []

    def cut(files: List[Tuple[int, str]], rows: List[dict], parent_id: str, error: DriverError) -> None:
        if len(files) < 2:
            if not files:
                raise error
            raise DriverError("launch-over-cap",
                              f"{files[0][1]} alone makes a {error.launch_bytes}-byte launch, over the "
                              f"{error.budget}-byte budget; a single file cannot be cut further ({error.detail})")
        at = _split_point(files, error.unhomed_sources)
        halves = [files[:at], files[at:]]
        held = [{rel.replace("\\", "/") for _, rel in half} for half in halves]
        second = [r for r in rows if str(r.get("source", "")).replace("\\", "/") in held[1] - held[0]]
        first = [r for r in rows if r not in second]
        mark = "-b" if parent_id == run_id else "b"
        for k, (half, child_rows) in enumerate(zip(halves, (first, second)), start=1):
            child_id = check_run_id(f"{parent_id}{mark}{k}")
            child_dir = out_dir.parent / child_id
            batches = []
            for i, batch in enumerate(loaded["batches"]):
                kept = [rel for at_batch, rel in half if at_batch == i]
                if not kept:
                    continue
                entry = {**batch, "files": kept}
                if isinstance(batch.get("digests"), dict):
                    entry["digests"] = {f: d for f, d in batch["digests"].items() if f in kept}
                batches.append(entry)
            scope = {**loaded, "runId": child_id, "batches": batches, "batch_count": len(batches),
                     "total_file_count": len(half)}
            made.append(child_dir)
            _write_child_dir(child_dir, input_file, manifest, scope, child_id)
            _drop_prepared(child_dir)
            try:
                result = run(scope, nuggets=child_rows, run_id=child_id, out_dir=child_dir, timings={},
                             child=True, positions=positions)
            except DriverError as exc:
                if exc.code != "launch-over-cap":
                    raise
                shutil.rmtree(child_dir)
                cut(half, child_rows, child_id, exc)
                continue
            entry = {"run_id": child_id, "input_file": (child_dir / "workflow-input.json").as_posix(),
                     "files": [rel for _, rel in half]}
            if "shards" in result:
                entry.update({"shards": result["shards"],
                              "launch_bytes": max(s["launch_bytes"] for s in result["shards"])})
            else:
                entry.update({"prepared": result["prepared"],
                              "launch_bytes": launch_bytes(Path(result["prepared"]))})
            done.append(entry)

    files = [(i, rel) for i, batch in enumerate(loaded["batches"]) for rel in batch["files"]]
    try:
        cut(files, nuggets, run_id, over)
    except DriverError:
        for child_dir in made:
            shutil.rmtree(child_dir, ignore_errors=True)
        raise
    _drop_prepared(out_dir)
    write_json(out_dir / BATCHES_INDEX,
               {"run_id": run_id, "budget": LAUNCH_CAP_BYTES - LAUNCH_MARGIN_BYTES, "batches": done})
    return {"status": "ok", "run_id": run_id, "agent_spawns": 0, "batches": done,
            "batches_index": (out_dir / BATCHES_INDEX).as_posix()}


# --------------------------------------------------------------------------- finalize

def _h1(text: str) -> str:
    m = _H1.search(text)
    return m.group(1).strip().lower() if m else ""


def _batch_parent(run_id: str, out_dir: Path, repo: Path) -> Optional[Tuple[Path, dict, int]]:
    """(index path, index, position) when `run_id` is a batch a prefix-named sibling run dir's index lists.

    A run folder outside the repo has no siblings to look at."""
    if not path_bounds.contained(repo, out_dir):
        return None
    for sibling in sorted(out_dir.parent.iterdir()):
        path = sibling / BATCHES_INDEX
        if sibling.name == run_id or not run_id.startswith(sibling.name) or not path.is_file():
            continue
        index = read_json(path)
        for at, entry in enumerate((index.get("batches") or []) if isinstance(index, dict) else []):
            if isinstance(entry, dict) and entry.get("run_id") == run_id:
                return path, index, at
    return None


def collision_check(rows: List[dict], repo: Path, store_path: Path, own: frozenset = frozenset()) -> List[dict]:
    """Targets a promote would clobber: a page that exists but this pipeline never wrote.

    A homed row (merge into an existing guide) may replace it only while the H1 survives; a
    non-homed row never may. `own` holds targets an earlier batch of this run promoted, which count
    as homed. Defends A-DISTILL-HARVEST-CAN-OVERWRITE-A-LIVE-CONTRACT-PAGE.
    """
    try:
        store = json.loads(store_path.read_text(encoding="utf-8")) if store_path.is_file() else {}
    except (OSError, ValueError):
        store = {}
    found = []
    for row in rows:
        target = inside(repo, row["target"])
        if not target.is_file():
            continue
        slug = slugify(row.get("topic_key", ""))
        homed = row.get("homed")
        if homed is None:
            homed = slug in store
        if not homed and row["target"] not in own:
            found.append({"target": row["target"], "reason": "exists-and-not-homed"})
            continue
        staged = Path(row["staged"])
        staged = staged if staged.is_absolute() else repo / staged
        old = _h1(target.read_text(encoding="utf-8", errors="replace"))
        new = _h1(staged.read_text(encoding="utf-8", errors="replace")) if staged.is_file() else ""
        if old and old != new:
            found.append({"target": row["target"], "reason": "h1-changed"})
    return found


def archive_moves(rows: List[dict], repo: Path, dry_run: bool) -> List[dict]:
    """Plain renames into archive/; each row reports moved, skipped-missing or skipped-exists."""
    out = []
    for row in rows:
        src, dst = inside(repo, row["src"]), inside(repo, row["dst"])
        if not str(row["dst"]).replace("\\", "/").startswith("archive/"):
            raise DriverError("archive-dst-outside-archive", f"{row['dst']!r} is not under archive/")
        if not src.is_file():
            out.append({**row, "action": "skipped-missing"})
        elif dst.exists():
            out.append({**row, "action": "skipped-exists"})
        elif dry_run:
            out.append({**row, "action": "would-move"})
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
            out.append({**row, "action": "moved"})
    return out


def _resolve_bin(bin_name: str, override: Optional[str]) -> Optional[List[str]]:
    """argv for a settings-home CLI: the override, else PATH, else <settings-home>/bin; None when absent."""
    if override:
        return [sys.executable, override] if override.endswith(".py") else [override]
    found = path_bounds.find_program(bin_name)
    if found:
        return [found]
    home = os.environ.get("COORDINATOR_SETTINGS_HOME") or str(Path.home() / ".agent-coordinator-settings")
    for name in (bin_name, bin_name + ".exe", bin_name + ".cmd"):
        cand = Path(home) / "bin" / name
        if cand.is_file():
            return [str(cand)]
    return None


def resolve_invoke(override: Optional[str]) -> Optional[List[str]]:
    return _resolve_bin(INVOKE_NAME, override)


def _jsonl(stdout: str) -> List[dict]:
    """Rows of a coordinator-invoke reply: result.records of a JSON-RPC envelope, else one JSON object per line."""
    try:
        whole = json.loads(stdout)
    except ValueError:
        whole = None
    if isinstance(whole, dict):
        result = whole.get("result")
        records = result.get("records") if isinstance(result, dict) else whole.get("records")
        if isinstance(records, list):
            return [r for r in records if isinstance(r, dict)]
        return [whole]
    rows = []
    for line in stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _envelope_status(stdout: str) -> Tuple[int, str]:
    """(result.exit_code, result.error) of a JSON-RPC envelope reply; (0, "") when the reply is not one."""
    try:
        whole = json.loads(stdout)
    except ValueError:
        return 0, ""
    result = whole.get("result") if isinstance(whole, dict) else None
    if not isinstance(result, dict):
        return 0, ""
    code = result.get("exit_code")
    return (code if isinstance(code, int) and not isinstance(code, bool) else 0), str(result.get("error") or "")


_TRACKED_CHECK_CHUNK = 100


def _planned_deletions(rows: List[dict]) -> List[str]:
    """Paths the dry run plans to delete: every non-summary row naming a path whose action is absent or a delete."""
    return [r["path"] for r in rows
            if not r.get("summary") and isinstance(r.get("path"), str) and r["path"]
            and "delete" in str(r.get("action", "delete"))]


def _tracked_among(repo: Path, paths: List[str]) -> List[str]:
    """Git-tracked files under the given paths (a directory path yields its tracked files); raises on any git failure."""
    tracked: List[str] = []
    for i in range(0, len(paths), _TRACKED_CHECK_CHUNK):
        chunk = paths[i:i + _TRACKED_CHECK_CHUNK]
        proc = run_cmd(["git", "--literal-pathspecs", "ls-files", "-z", "--", *chunk], repo)
        if proc.returncode != 0:
            raise OSError(f"git ls-files exited {proc.returncode}: {proc.stderr.strip()[:200]}")
        tracked.extend(p for p in proc.stdout.split("\0") if p)
    return sorted(set(tracked))


def _holds_no_listed_repo(bounds: path_bounds.Bounds, repo: Path, planned: List[str]) -> None:
    """PathRefusal when a planned folder holds a listed repo or a worktree of one; a link is deleted, not followed."""
    if not len(path_bounds.refusals()):
        return
    for rel in planned:
        for folder, names, _ in os.walk(repo / rel):
            names[:] = [n for n in names if not os.path.islink(os.path.join(folder, n))]
            for name in names:
                bounds.not_listed(Path(folder, name), f"planned scratch deletion {rel!r}")


def scratch_drop(repo: Path, invoke: Optional[List[str]], dry_run: bool) -> dict:
    """fleet.scratch_hygiene cadence distill: dry run first, apply only with hold_pending_marker and only when
    every planned deletion is inside the repo, neither in nor around a listed repo, and not git-tracked; an
    unanswerable check refuses the apply too."""
    if invoke is None:
        return {"status": "unavailable", "detail": "coordinator-invoke not found"}

    def call(apply: bool) -> Tuple[int, List[dict], str]:
        params = json.dumps({"repo_root": str(repo), "cadence": "distill", "apply": apply})
        try:
            proc = run_cmd([*invoke, "fleet.scratch_hygiene", params], repo)
        except (subprocess.SubprocessError, OSError) as exc:
            return 1, [], f"{type(exc).__name__}: {exc}"[:300]
        # The op fails in-band: process exit 0 with result.exit_code != 0 and result.error set.
        in_band_rc, in_band_err = _envelope_status(proc.stdout)
        return (proc.returncode or in_band_rc, _jsonl(proc.stdout),
                (in_band_err or proc.stderr.strip())[:300])

    rc, rows, err = call(False)
    summary = next((r for r in rows if r.get("summary")), None)
    if summary is None:
        return {"status": "error", "exit": rc, "detail": err or "no summary row"}
    caps = summary.get("capabilities") or []
    if dry_run or "hold_pending_marker" not in caps:
        return {"status": "planned", "applied": False, "summary": summary,
                "reason": "dry-run" if dry_run else "hold_pending_marker absent"}
    planned = _planned_deletions(rows)
    if planned:
        try:
            bounds = path_bounds.Bounds(repo)
            _check_each(bounds, planned, "planned scratch deletion")
            _holds_no_listed_repo(bounds, repo, planned)
        except path_bounds.PathRefusal as exc:
            return {"status": "refused", "applied": False, "summary": summary, "reason": exc.code,
                    "detail": exc.detail}
        try:
            tracked = _tracked_among(repo, planned)
        except (subprocess.SubprocessError, OSError) as exc:
            return {"status": "refused", "applied": False, "summary": summary, "reason": "tracked-check-failed",
                    "detail": f"{type(exc).__name__}: {exc}"[:300]}
        if tracked:
            return {"status": "refused", "applied": False, "summary": summary, "reason": "tracked-planned-deletion",
                    "tracked": tracked, "detail": f"{len(tracked)} git-tracked file(s) in the planned deletions"}
    rc, rows, err = call(True)
    summary = next((r for r in rows if r.get("summary")), summary)
    if rc != 0:
        return {"status": "error", "applied": False, "exit": rc, "summary": summary,
                "detail": err or "apply exited non-zero"}
    return {"status": "applied", "applied": True, "exit": rc, "summary": summary}


_LIST_ITEM = re.compile(r"(?:[-*+]|\d+[.)])\s")


def _covers(text: str) -> str:
    """What to say of a page that is all lists: its first section headings, or nothing."""
    heads = [_nav_plain(h.strip()) for h in re.findall(r"^## +(.+)$", text, flags=re.M)][:3]
    return f"Covers: {'; '.join(heads)}." if heads else ""


def _summary_line(staged_text: str) -> str:
    # Provenance frontmatter precedes the body on every harvested page; its keys are not a summary.
    lines = staged_text.splitlines()
    if lines and lines[0].strip() == "---":
        end = next((i for i, l in enumerate(lines[1:], 1) if l.strip() == "---"), None)
        lines = lines[end + 1:] if end is not None else lines
    for line in lines:
        s = line.strip()
        if s and not s.startswith(("#", "---", "<!--", "|", "```", _MARKER_PREFIX)) and not _LIST_ITEM.match(s):
            return s[:160].replace("|", "/")
    return _covers(staged_text)[:160].replace("|", "/") or "(no summary)"


def index_regen(new_targets: List[Tuple[str, str]], repo: Path, wiki_dirs: List[str], dry_run: bool) -> List[dict]:
    """Add a DIRECTORY_GUIDE row for each newly minted guide; present rows are never rewritten."""
    out = []
    for target_rel, text in new_targets:
        wiki_dir = next((d for d in wiki_dirs if target_rel.startswith(d.rstrip("/") + "/")), None)
        if wiki_dir is None:
            out.append({"target": target_rel, "action": "skipped-not-in-wiki"})
            continue
        guide = repo / wiki_dir / "DIRECTORY_GUIDE.md"
        if not guide.is_file():
            out.append({"target": target_rel, "action": "skipped-no-guide"})
            continue
        rel = target_rel[len(wiki_dir.rstrip("/")) + 1:]
        raw = guide.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in raw else "\n"
        lines = raw.splitlines(keepends=True)
        rows = [(i, m) for i, l in enumerate(lines) if (m := _GUIDE_ROW.match(l))]
        stem = Path(rel).stem
        if any(Path(m.group(2).replace("./", "", 1)).as_posix() == rel for _, m in rows):
            out.append({"target": target_rel, "action": "present"})
            continue
        new_row = f"| [{stem}](./{rel}) | {stem} | {_summary_line(text)} |{nl}"
        before = next((i for i, m in rows if Path(m.group(2)).stem.lower() > stem.lower()), None)
        # A header-only table (fresh guide) has no rows to anchor on; insert under its separator.
        seps = [i + 1 for i, l in enumerate(lines) if _GUIDE_SEP.match(l)]
        at = before if before is not None else (rows[-1][0] + 1 if rows else next(iter(seps), None))
        if at is None:
            out.append({"target": target_rel, "action": "skipped-no-table"})
            continue
        # invariant: publish strips fleet-only blocks, so a row inside one would vanish from the shipped guide.
        # A block opened above the table holds the whole table, so the row stays with it.
        sep = max((s for s in seps if s <= at), default=0)
        fence = _open_fence(lines, at)
        if fence is not None and fence >= sep:
            at = fence
        if not dry_run:
            if at and not lines[at - 1].endswith("\n"):
                lines[at - 1] += nl
            lines.insert(at, new_row)
            guide.write_bytes("".join(lines).encode("utf-8"))
        out.append({"target": target_rel, "action": "would-add" if dry_run else "added"})
    return out


# ------------------------------------------------------- register row and _index.md entry

REGISTER_UNIVERSE = "coordinator/docs/wiki/"
REGISTER_REASON = "Added by distill finalize without judging the page; not yet classified."
_REGISTER_MODULE = Path(__file__).resolve().parents[2] / "hooks" / "scripts" / "_rule_class_register.py"
# The rules below mirror project-rag's build_wiki_navigation; its comparison test pins them.
_NAV_MAX_BYTES = 100_000
_NAV_PACK_FRACTION = 0.9
_NAV_SUMMARY_CHARS = 120
_NAV_SPLIT_LINE = "This index is split into "
_NAV_PART = re.compile(r"^_index\.part-\d+\.md$")
_NAV_LINK = re.compile(r"\]\((<[^>]*>|[^)\s]*)\)")


def _register_module() -> types.ModuleType:
    import importlib.util
    spec = importlib.util.spec_from_file_location("_distill_rule_class_register", _REGISTER_MODULE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def register_rows(targets: List[str], repo: Path, dry_run: bool,
                  bounds: Optional[path_bounds.Bounds] = None) -> List[dict]:
    """One unclassified register row per newly created wiki file; each entry reports its action. A file
    `bounds` refuses gives a `failed` entry carrying `refused: <code>`."""
    if not targets:
        return []
    bounds = bounds or path_bounds.Bounds(repo)
    rcr = _register_module()
    root = repo / rcr.REGISTER_REL
    header = root / rcr.HEADER_NAME
    out: List[dict] = []
    pending: Dict[Path, str] = {}
    for target in targets:
        if not header.is_file():
            out.append({"target": target, "action": "skipped-no-register"})
            continue
        if not target.startswith(REGISTER_UNIVERSE):
            out.append({"target": target, "action": "skipped-outside-universe"})
            continue
        try:
            shard = root / rcr.shard_name(target)
            bounds.check(header, "register header")
            bounds.check(shard, "register shard")
            if shard in pending:
                text = pending[shard]
            elif shard.is_file():
                text = shard.read_bytes().decode("utf-8")
            else:
                text = rcr.empty_shard("\r\n" if b"\r\n" in header.read_bytes() else "\n")
            entry = {"target": target, "shard": shard.relative_to(repo).as_posix()}
            if re.search(rf"(?m)^  file: {re.escape(target)}[ \t]*\r?$", text):
                out.append({**entry, "action": "present"})
                continue
            new = rcr.append_page_row(text, target, REGISTER_REASON, "title-only")
            if new is None:
                raise ValueError(f"{shard.name} has no usable counts block")
            data = new.encode("utf-8")
            if len(data) >= rcr.MAX_SHARD_BYTES:
                raise ValueError(f"{shard.name} would reach the {rcr.MAX_SHARD_BYTES}-byte limit")
            if not dry_run:
                shard.write_bytes(data)
            pending[shard] = new
            out.append({**entry, "id": rcr.derive_id(target, None),
                        "action": "would-add" if dry_run else "added"})
        except (OSError, ValueError) as exc:
            out.append({"target": target, "action": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]})
        except path_bounds.PathRefusal as exc:
            out.append({"target": target, "action": "failed", "error": exc.detail[:300], "refused": exc.code})
    return out


def _nav_plain(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)


def _nav_title_summary(text: str, stem: str) -> Tuple[str, str]:
    """(title, first sentence) of a page; one with no prose is described by its section headings."""
    lines = text.replace("\r\n", "\n").split("\n")
    idx = 0
    if lines[0].strip() == "---":
        idx = 1
        while idx < len(lines) and lines[idx].strip() != "---":
            idx += 1
        idx += 1
    else:
        while idx < len(lines) and lines[idx].strip().startswith("<!--"):
            idx += 1
    title, start = "", idx
    for j in range(idx, len(lines)):
        if lines[j].strip().startswith("# "):
            title, start = _nav_plain(lines[j].strip()[2:].strip()), j + 1
            break
    para = ""
    for block in "\n".join(lines[start:]).split("\n\n"):
        block = block.strip()
        if block and not block.startswith(("#", "<!--", "```", "|", _MARKER_PREFIX)) and not _LIST_ITEM.match(block):
            para = block
            break
    if not para:
        return title or stem, _covers(text)
    para = _nav_plain(re.sub(r"^\s*>\s?", "", para, flags=re.MULTILINE))
    para = re.sub(r"(\*\*|__|\*|`)(?=\S)(.+?)(?<=\S)\1", lambda m: m.group(2), " ".join(para.split()))
    found = re.match(r"^(.*?[.!?])(\s|$)", para)
    summary = found.group(1) if found else para
    if len(summary) > _NAV_SUMMARY_CHARS:
        summary = summary[: _NAV_SUMMARY_CHARS - 1].rsplit(" ", 1)[0].rstrip(",;:-\u2014") + "\u2026"
    return title or stem, summary


def _nav_link(from_dir: str, to: str) -> str:
    rel = posixpath.relpath(to, from_dir)
    return f"<{rel}>" if re.search(r"[ ()]", rel) else rel


def _nav_shard(content: str) -> Dict[str, str]:
    """{filename: content} for one rendered index, split into parts when over the size cap."""
    if len(content.encode("utf-8")) <= _NAV_MAX_BYTES:
        return {"_index.md": content}
    lines = content.rstrip("\n").split("\n")
    first = next((i for i, l in enumerate(lines) if l.startswith("- ")), len(lines))
    header = lines[:first]
    while header and header[-1] == "":
        header.pop()
    title = next((l[2:] for l in header if l.startswith("# ")), "index")
    preamble = f"# {title} (part 999)\n\n[Back to index](_index.md)\n\n"
    budget = int(_NAV_MAX_BYTES * _NAV_PACK_FRACTION) - len(preamble.encode("utf-8")) - 1
    shards: List[List[str]] = []
    cur: List[str] = []
    size = 0
    for line in lines[first:]:
        cost = len(line.encode("utf-8")) + 1
        if cost - 1 > budget:
            raise ValueError("an index entry is too large for one index part")
        if cur and size + cost > budget:
            shards.append(cur)
            cur, size = [], 0
        if not cur and line == "":
            continue
        cur.append(line)
        size += cost
    if cur:
        shards.append(cur)
    out: Dict[str, str] = {}
    links: List[str] = []
    for n, shard in enumerate(shards, 1):
        while shard and shard[-1] == "":
            shard.pop()
        name = f"_index.part-{n:02d}.md"
        out[name] = f"# {title} (part {n:02d})\n\n[Back to index](_index.md)\n\n" + "\n".join(shard) + "\n"
        links.append(f"- [{name}]({name}) -- part {n:02d} of {len(shards):02d}")
    out["_index.md"] = "\n".join(header + ["", f"{_NAV_SPLIT_LINE}{len(shards)} parts:", ""] + links) + "\n"
    return out


class _WikiNav:
    """Edits to one wiki tree's `_index.md` files that add minted pages, leaving other entries untouched.

    `changes` holds uncommitted file texts (None deletes); `commit` writes them.
    """

    def __init__(self, repo: Path, wiki_dir: str, texts: Dict[str, str], dry_run: bool,
                 bounds: path_bounds.Bounds) -> None:
        self.repo, self.root, self.texts, self.dry_run = repo, wiki_dir, texts, dry_run
        self.bounds = bounds
        self.pending: Dict[str, Optional[str]] = {}
        self.changes: Dict[str, Optional[str]] = {}
        self.written: List[str] = []
        raw = self._file(f"{wiki_dir}/_index.md").read_bytes()
        self.nl = "\r\n" if b"\r\n" in raw else "\n"

    def _file(self, rel: str) -> Path:
        """`repo / rel`, checked; every open and write goes through here."""
        self.bounds.check(self.repo / rel, "wiki index file")
        return self.repo / rel

    def _read(self, rel: str) -> Optional[str]:
        for store in (self.changes, self.pending):
            if rel in store:
                return store[rel]
        path = self._file(rel)
        return path.read_bytes().decode("utf-8") if path.is_file() else None

    def _page(self, rel: str) -> Optional[Tuple[str, str]]:
        text = self.texts.get(rel)
        if text is None:
            path = self._file(f"{self.root}/{rel}")
            if not path.is_file():
                return None
            text = path.read_bytes().decode("utf-8")
        return _nav_title_summary(text, PurePosixPath(rel).stem)

    def _dir(self, d: str) -> str:
        return f"{self.root}/{d}" if d else self.root

    def _header(self, d: str) -> List[str]:
        nav, parts = self._dir(d), d.split("/")
        root_name = posixpath.basename(self.root)
        crumbs = [f"[{root_name}]({_nav_link(nav, self.root + '/_index.md')})"]
        for i, label in enumerate(parts, 1):
            target = f"{self.root}/{'/'.join(parts[:i])}/_index.md"
            crumbs.append(label if i == len(parts) else f"[{label}]({_nav_link(nav, target)})")
        parent = self._page(d + ".md")
        lines = [" > ".join(crumbs), "", f"# {parent[0] if parent else parts[-1]}"]
        if parent:
            link = _nav_link(nav, f"{self.root}/{d}.md")
            lines += ["", f"Parent page: [{parent[0]}]({link})" + (f" -- {parent[1]}" if parent[1] else "")]
        return lines

    def _load(self, d: str) -> Tuple[List[str], List[str]]:
        """(header lines, entry lines) of a directory's index, its parts joined."""
        base = self._dir(d)
        text = self._read(f"{base}/_index.md") or ""
        lines = text.replace("\r\n", "\n").split("\n")
        split = next((i for i, l in enumerate(lines) if l.startswith(_NAV_SPLIT_LINE)), None)
        if split is not None:
            header = lines[:split]
            body: List[str] = []
            for line in lines[split + 1:]:
                found = _NAV_LINK.search(line)
                if not line.startswith("- ") or not found:
                    continue
                self._file(f"{base}/{found.group(1)}")  # an escaping link halts, part name or not
                part = self._read(f"{base}/{found.group(1)}") if _NAV_PART.match(found.group(1)) else None
                if part is None:
                    raise ValueError(f"{base}/_index.md links an unreadable part {found.group(1)}")
                rows = part.replace("\r\n", "\n").split("\n")
                first = next((i for i, l in enumerate(rows) if l.startswith("- ")), len(rows))
                body += rows[first:]
        else:
            first = next((i for i, l in enumerate(lines) if l.startswith("- ")), len(lines))
            header, body = lines[:first], lines[first:]
        while header and header[-1] == "":
            header.pop()
        if any(l and not l.startswith("- ") for l in body):
            raise ValueError(f"{base}/_index.md has text between its entries")
        return header, [l for l in body if l]

    def _save(self, d: str, header: List[str], entries: List[str]) -> None:
        base = self._dir(d)
        subdirs = [l for l in entries if self._key(l)[0]]
        pages = [l for l in entries if not self._key(l)[0]]
        body = subdirs + ([""] if subdirs and pages else []) + pages
        content = "\n".join(header + [""] + body).rstrip("\n") + "\n"
        outputs = _nav_shard(content)
        old = self._read(f"{base}/_index.md")
        nl = self.nl if old is None else ("\r\n" if "\r\n" in old else "\n")
        stale = []
        if old and _NAV_SPLIT_LINE in old:
            stale = [m for m in _NAV_LINK.findall(old) if _NAV_PART.match(m) and m not in outputs]
        for name, text in outputs.items():
            rel = f"{base}/{name}"
            new = text.replace("\n", nl)
            if self._read(rel) != new:
                self.changes[rel] = new
        for name in stale:
            self.changes[f"{base}/{name}"] = None

    @staticmethod
    def _key(line: str) -> Tuple[bool, str]:
        """(is a subdirectory entry, the name it sorts by)."""
        found = _NAV_LINK.search(line)
        link = found.group(1).strip("<>") if found else ""
        if link.endswith("/_index.md"):
            return True, link[: -len("/_index.md")]
        return False, link

    def _put(self, d: str, line: str, replace: bool, drop_page: str = "") -> None:
        header, entries = self._load(d)
        key = self._key(line)
        if drop_page:
            entries = [l for l in entries if self._key(l) != (False, drop_page)]
        at = next((i for i, l in enumerate(entries) if self._key(l) == key), None)
        if at is not None:
            if replace:
                entries[at] = line
        else:
            at = next((i for i, l in enumerate(entries)
                       if self._key(l)[0] == key[0] and self._key(l)[1] > key[1]), None)
            entries.insert(len(entries) if at is None else at, line)
        self._save(d, header, entries)

    def _subdir_line(self, d: str) -> str:
        parent, name = posixpath.dirname(d), posixpath.basename(d)
        link = _nav_link(self._dir(parent), f"{self.root}/{d}/_index.md")
        page = self._page(d + ".md")
        if not page:
            return f"- [{name}/]({link})"
        return f"- [{page[0]}/]({link})" + (f" -- {page[1]}" if page[1] else "")

    def add(self, rel: str) -> None:
        """Stage the entry for the page `rel` (relative to the wiki dir), creating any missing directory index."""
        directory = posixpath.dirname(rel)
        parts = directory.split("/") if directory else []
        for i in range(1, len(parts) + 1):
            d = "/".join(parts[:i])
            if self._read(f"{self._dir(d)}/_index.md") is None:
                self._save(d, self._header(d), [])
            self._put(posixpath.dirname(d), self._subdir_line(d), False, drop_page=posixpath.basename(d) + ".md")
        own = rel[: -len(".md")]
        if self._read(f"{self._dir(own)}/_index.md") is not None:
            _, entries = self._load(own)
            self._save(own, self._header(own), entries)
            self._put(directory, self._subdir_line(own), True, drop_page=posixpath.basename(rel))
            return
        title, summary = self._page(rel) or (PurePosixPath(rel).stem, "")
        link = _nav_link(self._dir(directory), f"{self.root}/{rel}")
        self._put(directory, f"- [{title}]({link})" + (f" -- {summary}" if summary else ""), False)

    def commit(self) -> Tuple[List[str], List[str]]:
        """Write (or, on a dry run, keep) the staged changes; returns (changed paths, those newly created)."""
        paths = sorted(self.changes)
        for rel in paths:  # all before the first write
            self._file(rel)
        created = [rel for rel in paths if self.changes[rel] is not None and rel not in self.pending
                   and not (self.repo / rel).is_file()]
        if not self.dry_run:
            for rel in paths:
                path, text = self.repo / rel, self.changes[rel]
                if text is None:
                    path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(text.encode("utf-8"))
                self.written.append(rel)
        self.pending.update(self.changes)
        self.changes = {}
        return paths, created


def wiki_index_entries(new_targets: List[Tuple[str, str]], repo: Path, wiki_dirs: List[str], dry_run: bool,
                       bounds: Optional[path_bounds.Bounds] = None) -> Tuple[List[dict], List[str]]:
    """Add each newly minted page to the `_index.md` files covering it; returns (entries, files written).

    A wiki dir without a root `_index.md` gets none. A file `bounds` refuses gives a `failed` entry carrying
    `refused: <code>`.
    """
    bounds = bounds or path_bounds.Bounds(repo)
    out: List[dict] = []
    navs: Dict[str, _WikiNav] = {}
    for target, _ in new_targets:
        wiki_dir = next((d.rstrip("/") for d in wiki_dirs if target.startswith(d.rstrip("/") + "/")), None)
        name = posixpath.basename(target)
        if wiki_dir is None or not name.endswith(".md") or name == "_index.md" or _NAV_PART.match(name):
            out.append({"target": target, "action": "skipped-not-in-wiki"})
            continue
        if not (repo / wiki_dir / "_index.md").is_file():
            out.append({"target": target, "action": "skipped-no-index"})
            continue
        try:
            nav = navs.get(wiki_dir)
            if nav is None:
                texts = {t[len(wiki_dir) + 1:]: text for t, text in new_targets
                         if dry_run and t.startswith(wiki_dir + "/")}
                nav = navs[wiki_dir] = _WikiNav(repo, wiki_dir, texts, dry_run, bounds)
            nav.changes = {}
            nav.add(target[len(wiki_dir) + 1:])
            paths, created = nav.commit()
            action = "present" if not paths else ("would-add" if dry_run else "added")
            out.append({"target": target, "action": action, "indexes": paths, "created": created})
        except (OSError, ValueError) as exc:
            out.append({"target": target, "action": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]})
        except path_bounds.PathRefusal as exc:
            out.append({"target": target, "action": "failed", "error": exc.detail[:300], "refused": exc.code})
    return out, sorted({p for nav in navs.values() for p in nav.written})


def write_leg2_inputs(repo: Path, out_dir: Path, promoted: object, splice_report: object) -> dict:
    """Write promoted.json and splice-report.json beside the run's other scratch for the leg-2 launch op.

    Returns their paths, repo-relative when out_dir is inside the repo. The launch args file itself is the engine op's.
    """
    paths = {}
    for key, name, payload in (("promoted_path", "promoted.json", promoted),
                               ("splice_report_path", "splice-report.json", splice_report)):
        write_json(out_dir / name, payload)
        try:
            paths[key] = (out_dir / name).resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            paths[key] = (out_dir / name).resolve().as_posix()
    return paths


WATERMARK_KIND = "distill"
_ENGINE_ROOT_MODULE = Path(__file__).resolve().parents[2] / "hooks" / "scripts" / "_engine_root.py"


def _engine_seam() -> types.ModuleType:
    import importlib.util
    spec = importlib.util.spec_from_file_location("_distill_engine_root", _ENGINE_ROOT_MODULE)
    seam = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seam)
    return seam


def _engine_roots() -> List[Path]:
    """The published engine checkout, where much of the code a finding names lives; empty when none answers or
    the machine-local refusal list holds it."""
    try:
        root = _engine_seam().resolve_agent_klabauter_root()
    except Exception:  # noqa: BLE001 -- an unresolvable engine only narrows the name check
        return []
    if not root or path_bounds.refusals().holding(Path(root).resolve()) is not None:
        return []
    return [Path(root)]


def _load_run_watermark() -> types.ModuleType:
    """The engine's coordinator_core.run_watermark, imported through the resolved engine root.

    Raises DriverError("engine-unresolved") when no engine root answers; never vendors the module.
    """
    import importlib
    seam = _engine_seam()
    root = seam.resolve_agent_klabauter_root()
    if not root:
        raise DriverError("engine-unresolved", "no stamped engine root answers; fetch agent-klabauter")
    seam.place_engine_root_on_path(root)
    return importlib.import_module("coordinator_core.run_watermark")


def promote_watermark(repo: Path, run_id: str) -> dict:
    """Advance the distill run watermark staged under the run dir; the outcome is data, never a raise."""
    try:
        wm = _load_run_watermark()
        promoted = wm.promote(repo, repo / SCRATCH_ROOT / run_id, WATERMARK_KIND)
    except DriverError as exc:
        return {"status": "unresolved", "code": exc.code, "detail": exc.detail}
    except Exception as exc:  # noqa: BLE001 -- any engine import or promote failure is reported, not fatal
        return {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]}
    if promoted is None:
        return {"status": "no-pending"}
    return {"status": "promoted", "path": Path(promoted).as_posix()}


def _harvested_hashes(hashes: Dict[str, str], prepared: dict, report: dict) -> Dict[str, str]:
    """The source hashes to store: a cluster with nothing landed, or with a nugget deferred past the last
    synth call or sent and left uncited, loses its hash (so it is synthesized again), and one landed through a
    home_suggestion gains the prepared one."""
    landed = set(report["spliced"])
    unlanded = {c["topicKey"] for c in prepared.get("clusters", [])} - landed
    out = {k: v for k, v in hashes.items() if k not in unlanded}
    homed = {a["nugget_id"] for a in report["home_actions"] if a["action"] != "rejected"}
    sources = prepared.get("sourceHashes") or {}
    for row in report["dispositions"]:
        sha = (sources.get(row["topic_key"]) or {}).get("sha256")
        if row["nugget_id"] in homed and sha:
            out[row["topic_key"]] = sha
    deferred = _deferred_ids(prepared)
    sent = _sent_ids(prepared)
    again = {r["topic_key"] for r in report["dispositions"]
             if r["nugget_id"] in deferred
             or (r["nugget_id"] in sent and r.get("disposition") == DISPOSITION_UNCITED)}
    return {k: v for k, v in out.items() if k not in again}


def _disposal_dispositions(prepared: dict, synth_report: dict, repo: Path, store_path: Path) -> List[dict]:
    """One {nugget_id, source, disposition} per prepared nugget; held, pointer-covered and deferred ones carry a
    disposition assemble never counts as harvested. A nugget held by this or an earlier run is `held`."""
    store = _read_store(store_path) or {}
    states: Dict[str, Optional[str]] = {}
    held = {i for h in synth_report.get("held") or [] for i in h.get("nugget_ids") or []}
    landed = {r["nugget_id"]: r["disposition"] for r in synth_report.get("dispositions") or []}
    deferred = _deferred_ids(prepared)
    out: List[dict] = []
    for c in prepared.get("clusters") or []:
        settled = set(c.get(SETTLED_FIELD) or [])
        covered = set(c.get(POINTER_COVERED_FIELD) or [])
        for n in c["nuggets"]:
            nid = n.get("id")
            key = _nugget_key(n, states, repo)
            if nid in held or (key and f"{NUGGET_KEY_PREFIX}{key[0]}:held" in store):
                disposition = "held"
            elif nid in settled:
                disposition = "PRIOR_HARVEST"
            elif landed.get(nid) == "ADD_SECTION":
                disposition = "ADD_SECTION"
            elif nid in covered:
                disposition = "pointer-covered"
            elif nid in deferred:
                disposition = "deferred"
            else:
                disposition = landed.get(nid, DISPOSITION_UNCITED)
            out.append({"nugget_id": nid, "source": n.get("source"), "disposition": disposition})
    return out


def _file_fates(prepared: dict) -> Dict[str, str]:
    """{path: fate line} of every file prepare settled or lifted nuggets from.

    invariant: the lifted wording matches the file_fates distill-harvest.workflow.js builds.
    """
    fates = {f["path"]: f["fate_prose"] for f in prepared.get("file_fates") or [] if f.get("fate_prose")}
    kept: Dict[str, int] = {}
    topics: Dict[str, List[str]] = {}
    for c in prepared.get("clusters") or []:
        for n in c.get("nuggets") or []:
            source = str(n.get("source") or "")
            if source:
                kept[source] = kept.get(source, 0) + 1
                if c["topicKey"] not in topics.setdefault(source, []):
                    topics[source].append(c["topicKey"])
    files_of = {b.get("batchId"): b.get("files") or [] for b in prepared.get("batches") or []}
    for nid in prepared.get("dropped_nuggets") or []:
        m = re.match(r"(.+)-(\d{3})-\d{2}$", str(nid))
        files = files_of.get(m.group(1), []) if m else []
        at = int(m.group(2)) - 1 if m else -1
        if 0 <= at < len(files):
            kept.setdefault(str(files[at]), 0)
    for source, count in kept.items():
        base = posixpath.basename(source)
        fates[source] = (
            f"Lifted {count} nugget(s) from {base} by script into topic(s) {', '.join(topics[source])}; "
            "no scan agent read it." if count else
            f"Every nugget lifted from {base} was dropped by curation as not worth a wiki page; no scan agent read it.")
    return fates


def _assemble_disposal(repo: Path, run_id: str, out_dir: Path, prepared: dict, synth_report: dict, store: str,
                       invoke_bin: Optional[str], unresolved: set) -> Tuple[dict, Path]:
    """Assemble the run's deletion rows and write disposal-rows.json."""
    fates = _file_fates(prepared)
    files = [{"path": str(rel).replace("\\", "/"), "fate": fates.get(str(rel).replace("\\", "/"))}
             for b in prepared.get("batches") or [] for rel in b.get("files") or []]
    result = disposal_rows.assemble(
        repo, run_id, files, _disposal_dispositions(prepared, synth_report, repo, repo / store),
        prepared.get("classifiedFiles") or [], prepared.get("logRoots"),
        prepared.get("crossRepoDispositions") or [], unresolved,
        disposal_rows.engine_op(resolve_invoke(invoke_bin), repo), path_bounds.Bounds(repo, out_dir))
    path = out_dir / "disposal-rows.json"
    write_json(path, {"run_id": run_id, **result})
    return result, path


def _unresolved_sources(out_dir: Path, prepared: dict) -> set:
    """Every nugget source of the topics of a contradiction the collected workflow result leaves unresolved."""
    found = sorted(out_dir.glob("workflow-result*.json"))
    if not found:
        raise DriverError("workflow-result-missing", f"{out_dir} holds no workflow-result.json; run collect first")
    refs: List[dict] = []
    resolutions: List[dict] = []
    for path in found:
        payload = read_json(path)
        agents = (payload.get("agents") if isinstance(payload, dict) else None) or {}
        for label, ret in agents.items():
            if not isinstance(ret, dict):
                continue
            if label.startswith("3a-"):
                refs += [r for r in ret.get("contradiction_refs") or [] if isinstance(r, dict)]
            elif label == "opus-3esc":
                resolutions += [r for r in ret.get("resolutions") or [] if isinstance(r, dict)]
    resolved = {r.get("claim_id") for r in resolutions
                if r.get("rationale") and not r.get("unresolvable") and (r.get("winner") or r.get("sources"))}
    by_slug: Dict[str, set] = {}
    for c in prepared.get("clusters") or []:
        by_slug.setdefault(slugify(c["topicKey"]), set()).update(
            str(n["source"]) for n in c["nuggets"] if n.get("source"))
    out: set = set()
    for ref in refs:
        if ref.get("claim_id") in resolved:
            continue
        for topic in (ref.get("topic_a"), ref.get("topic_b")):
            sources = by_slug.get(slugify(topic or ""))
            # A topic naming no cluster cannot be traced to files, so every source stays.
            out |= sources if sources is not None else set().union(*by_slug.values())
    return out


def finalize(repo: Path, manifest_file: Union[Path, List[Path]], run_id: Optional[str], out_dir: Optional[Path],
             store: str, dry_run: bool, no_archive: bool, no_scratch: bool, invoke_bin: Optional[str]) -> dict:
    """Promote one run. `manifest_file` is one promote manifest, or one per shard of a sharded prepare: the
    shard manifests merge against <out-dir>/shards.json into <out-dir>/merged-manifest.json, which the run
    then treats as its one manifest. A lone manifest stamped as one shard of several is refused.

    A batch of a cut run (listed in its parent's BATCHES_INDEX) is marked finalized there once its
    pages promote; the parent's watermark is promoted only when every batch is."""
    paths = manifest_file if isinstance(manifest_file, list) else [manifest_file]
    refused_list = path_bounds.read_refusals()
    bounds = path_bounds.Bounds(repo, out_dir, refused_list)
    _check_each(bounds, paths, "--manifest")
    bounds.check(store, "--store")
    loaded = [read_json(p) for p in paths]
    if not all(isinstance(m, dict) for m in loaded):
        raise DriverError("unusable-input", "manifest must be an object")
    for path, m in zip(paths, loaded):
        whole = any(k in m for k in ("promote_manifest", "finalize_manifest", "phase_reached", "done"))
        if whole or not any(k in m for k in ("files", "synth_results", "deletions", "archive")):
            key = next((k for k in ("finalize_manifest", "promote_manifest") if k in m), None)
            hint = f"it holds `{key}`" if key else "it has no manifest to pass"
            raise DriverError("workflow-return-not-manifest",
                              f"{path} is not a manifest; {hint}; run `distill_mechanical.py collect` and pass "
                              "the manifest_path it prints")
    stamp = loaded[0].get("shard")
    stamp_count = stamp.get("count", 1) if isinstance(stamp, dict) else 1
    if isinstance(stamp_count, bool) or not isinstance(stamp_count, int):
        raise DriverError("unusable-input", f"manifest shard count must be an integer, got {stamp_count!r}")
    manifest = loaded[0]
    leg2 = manifest.get("leg") == 2
    sharded = len(loaded) > 1 or (stamp_count > 1 and not leg2)  # leg 2 resumes shard 0 alone
    run_id = check_run_id(run_id or manifest.get("run_id") or new_run_id())
    if out_dir is None:
        bounds.check(repo / SCRATCH_ROOT / run_id, "run folder")
    out_dir = out_dir or repo / SCRATCH_ROOT / run_id
    _preflight_finalize(path_bounds.Bounds(repo, out_dir, refused_list), loaded, repo, out_dir, run_id, sharded)
    out_dir.mkdir(parents=True, exist_ok=True)
    shards_index: Optional[dict] = None
    if sharded:
        shards_index = read_json(out_dir / SHARDS_INDEX)
        if not isinstance(shards_index, dict):
            raise DriverError("unusable-input", f"{out_dir / SHARDS_INDEX} must be an object")
        manifest = merge_shard_manifests(loaded, shards_index)
        write_json(out_dir / "merged-manifest.json", manifest)
    rows = list(manifest.get("files") or [])
    timings: Dict[str, float] = {}
    report: dict = {"run_id": run_id, "agent_spawns": 0, "dry_run": dry_run, "halted": None,
                    "refused_repos_listed": len(refused_list), "phases": {}}
    listed = path_bounds.listed_under(repo)
    if listed:
        report["refused_folders"] = [
            {"path": folder, "code": path_bounds.ESCAPES,
             "detail": f"{folder!r} is on {path_bounds.REFUSAL_KEY}; name checks and quoted paths skip it"}
            for folder in listed]

    def finish() -> dict:
        report["timings"] = {k: round(v, 4) for k, v in timings.items()}
        write_json(out_dir / "finalize-report.json", report)
        return report

    t = time.perf_counter()
    hashes = dict(manifest.get("hashes") or {})
    outcomes: Dict[Tuple[str, str], str] = {}
    if manifest.get("synth_results"):
        results = [p if isinstance(p, dict) else read_json(inside(repo, p) if not Path(p).is_absolute() else Path(p))
                   for p in manifest["synth_results"]]
        prepared_path = manifest.get("prepared")
        prepared = (read_sharded_prepared(shards_index, out_dir) if shards_index is not None
                    else read_prepared(repo / prepared_path if prepared_path else out_dir / "prepared.json"))
        spliced_rows, synth_report = apply_synth(results, prepared, repo, out_dir)
        have = {r["target"] for r in rows}
        rows += [r for r in spliced_rows if r["target"] not in have]
        report["phases"]["synth-splice"] = synth_report
        hashes = _harvested_hashes(hashes, prepared, synth_report)
        outcomes = nugget_outcomes(prepared, synth_report, repo)  # before promote and archive move any source
    else:
        synth_report, prepared = None, None
    timings["synth-splice"] = time.perf_counter() - t

    refused = decision_targets(rows)
    if refused:
        report["phases"]["decision-target-refused"] = {"targets": refused}
        report["halted"] = "decision-target-refused"
        return finish()

    t = time.perf_counter()
    batch = _batch_parent(run_id, out_dir, repo)
    own = frozenset(t for e in batch[1]["batches"][:batch[2]] for t in e.get("promoted") or []) if batch else frozenset()
    collisions = collision_check(rows, repo, repo / store, own)
    timings["collision-check"] = time.perf_counter() - t
    report["phases"]["collision-check"] = {"collisions": collisions}
    if collisions:
        report["halted"] = "promote-collision"
        return finish()

    pre_existing = {r["target"] for r in rows if inside(repo, r["target"]).is_file()}
    texts = {}
    for r in rows:
        sp = Path(r["staged"])
        sp = sp if sp.is_absolute() else repo / sp
        texts[r["target"]] = sp.read_text(encoding="utf-8", errors="replace") if sp.is_file() else ""

    t = time.perf_counter()
    if rows and not dry_run:
        promote_file = out_dir / "promote-manifest.json"
        write_json(promote_file, {"run_id": run_id,
                                  "files": [{"staged": r["staged"], "target": r["target"]} for r in rows],
                                  "hashes": hashes})
        rc, payload, err = script_json(PROMOTE_SCRIPT, ["promote", str(promote_file), "--store", store], repo)
        result = payload if isinstance(payload, dict) else {"status": "error", "promoted": [], "error": err}
    else:
        result = {"status": "ok", "promoted": [], "error": "", "planned": [r["target"] for r in rows]}
    timings["promote"] = time.perf_counter() - t
    report["phases"]["promote"] = result
    if result.get("status") != "ok":
        report["halted"] = "promote-failed"
        return finish()
    if not dry_run:
        report["phases"]["nugget-outcomes"] = record_outcomes(outcomes, repo / store, run_id)
        if report["phases"]["nugget-outcomes"]["status"] != "ok":
            report.setdefault("warnings", []).append(
                {"phase": "nugget-outcomes", "warning": report["phases"]["nugget-outcomes"]["status"]})
    if synth_report is not None:
        t = time.perf_counter()
        try:
            disposal, rows_path = _assemble_disposal(repo, run_id, out_dir, prepared, synth_report, store, invoke_bin,
                                                     set())
        except path_bounds.PathRefusal as exc:  # pages are promoted: the later phases still index them
            synth_report["disposal"] = {"error": exc.detail}
            report["halted"], report["detail"] = exc.code, exc.detail
        else:
            synth_report["disposal"] = {"status": disposal["status"], "rows": disposal["rows"]}
            report["disposal_rows"] = rows_path.as_posix()
        timings["disposal"] = time.perf_counter() - t
    if not dry_run:
        if not leg2:  # leg 2 reads leg 1's splice report; it must survive this call
            report["leg2"] = write_leg2_inputs(repo, out_dir, result.get("promoted") or [],
                                               report["phases"].get("synth-splice") or {})
        watermark_run, remaining = run_id, []
        if batch:
            index_path, index, at = batch
            entry = index["batches"][at]
            entry["finalized"] = True
            entry["promoted"] = sorted({*(entry.get("promoted") or []), *(result.get("promoted") or [])})
            write_json(index_path, index)
            watermark_run = check_run_id(index["run_id"])
            remaining = [e["run_id"] for e in index["batches"] if not e.get("finalized")]
        report["phases"]["watermark"] = ({"status": "batches-pending", "remaining": remaining} if remaining
                                         else promote_watermark(repo, watermark_run))
        wm_path = report["phases"]["watermark"].get("path")
        report["commit_paths"] = sorted({*(result.get("promoted") or []), *([wm_path] if wm_path else [])})
        # The promote script writes the store too, whenever it has rows and hashes.
        store_path = (repo / store).resolve()
        if (report["phases"]["nugget-outcomes"]["recorded"] or (rows and any(hashes.values()))) \
                and store_path.is_relative_to(repo.resolve()):
            report["commit_paths"] = sorted({*report["commit_paths"],
                                             store_path.relative_to(repo.resolve()).as_posix()})

    t = time.perf_counter()
    dels = list(manifest.get("deletions") or [])
    disposal = None
    if leg2:
        if (out_dir / SHARDS_INDEX).is_file():
            index = read_json(out_dir / SHARDS_INDEX)
            leg_prepared = read_sharded_prepared(index, out_dir)
        else:
            leg_prepared = read_prepared(out_dir / "prepared.json")
        splice = read_json(out_dir / "splice-report.json")
        try:
            disposal, rows_path = _assemble_disposal(repo, run_id, out_dir, leg_prepared, splice, store, invoke_bin,
                                                     _unresolved_sources(out_dir, leg_prepared))
        except path_bounds.PathRefusal as exc:
            report["disposal"] = {"error": exc.detail}
            report["halted"], report["detail"] = exc.code, exc.detail
            dels = []
        else:
            report["disposal"] = {"status": disposal["status"], "rows": len(disposal["rows"])}
            report["disposal_rows"] = rows_path.as_posix()
            dels = [{"artifact_path": r["artifact_path"], "citation_target": r["citation_target"]}
                    for r in disposal["rows"] if r["disposition"] == "DELETE"]
    confirmed: Dict[str, bool] = {}
    if dels:
        cite_file = out_dir / "citation-spec.json"
        write_json(cite_file, [{"artifact_path": d["artifact_path"], "citation_target": d["citation_target"]} for d in dels])
        rc, payload, err = script_json(PROMOTE_SCRIPT, ["verify-citations", str(cite_file)], repo)
        confirmed = payload if isinstance(payload, dict) else {}
    timings["verify-citations"] = time.perf_counter() - t
    unconfirmed = sorted(d["artifact_path"] for d in dels if confirmed.get(d["artifact_path"]) is not True)
    report["phases"]["verify-citations"] = {
        "confirmed": sorted(k for k, v in confirmed.items() if v is True),
        "unconfirmed": unconfirmed}
    if unconfirmed:
        report["send_back"] = unconfirmed  # DELETE rows with no on-disk citation: must not be deleted
        if disposal is not None:
            for row in disposal["rows"]:
                if row["artifact_path"] in unconfirmed and row["disposition"] == "DELETE":
                    row["disposition"], row["reason"] = "SEND_BACK", "citation not confirmed on disk"
            write_json(rows_path, {"run_id": run_id, **disposal})

    t = time.perf_counter()
    try:
        report["phases"]["archive"] = [] if no_archive else archive_moves(list(manifest.get("archive") or []), repo, dry_run)
    except DriverError as exc:
        report["phases"]["archive"] = {"error": exc.detail}
        report["halted"] = exc.code
    timings["archive"] = time.perf_counter() - t

    t = time.perf_counter()
    report["phases"]["scratch"] = ({"status": "skipped"} if no_scratch
                                   else scratch_drop(repo, resolve_invoke(invoke_bin), dry_run))
    timings["scratch"] = time.perf_counter() - t
    scratch_phase = report["phases"]["scratch"]
    if scratch_phase.get("status") in ("error", "unavailable", "refused"):
        report.setdefault("warnings", []).append(
            {"phase": "scratch", "warning": "scratch-phase-failed", "status": scratch_phase["status"],
             "exit": scratch_phase.get("exit"), "detail": scratch_phase.get("detail")})

    t = time.perf_counter()
    wiki_dirs = list(manifest.get("wikiDirs") or ["docs/wiki"])
    new_targets = [(r["target"], texts[r["target"]]) for r in rows if r["target"] not in pre_existing]
    report["phases"]["index"] = index_regen(new_targets, repo, wiki_dirs, dry_run)
    checked = path_bounds.Bounds(repo, out_dir, refused_list)
    report["phases"]["wiki-index"], index_files = wiki_index_entries(new_targets, repo, wiki_dirs, dry_run, checked)
    # A created index file is a wiki file too and needs its own row, so the register phase runs second.
    created = [p for e in report["phases"]["wiki-index"] for p in e.get("created", [])]
    report["phases"]["register"] = register_rows([t for t, _ in new_targets] + created, repo, dry_run, checked)
    timings["index"] = time.perf_counter() - t
    unclassified = [e["target"] for e in report["phases"]["register"] if e["action"] in ("added", "would-add")]
    if unclassified:
        report["needs_classification"] = unclassified
    if "commit_paths" in report:
        guides = [next(d for d in wiki_dirs if e["target"].startswith(d.rstrip("/") + "/")).rstrip("/")
                  + "/DIRECTORY_GUIDE.md" for e in report["phases"]["index"] if e["action"] == "added"]
        shards = [e["shard"] for e in report["phases"]["register"] if e["action"] == "added"]
        report["commit_paths"] = sorted({*report["commit_paths"], *guides, *shards, *index_files})
    failures = [{"phase": phase, "target": e["target"], "error": e["error"],
                 **({"refused": e["refused"]} if "refused" in e else {})}
                for phase in ("register", "wiki-index")
                for e in report["phases"][phase] if e["action"] == "failed"]
    if failures:
        report["failures"] = failures
    refusal = next((f for f in failures if "refused" in f), None)
    if refusal and not report["halted"]:
        report["halted"], report["detail"] = refusal["refused"], refusal["error"]
    if unconfirmed and not report["halted"]:
        report["halted"] = "unconfirmed-citation"
    if failures and not report["halted"]:
        report["halted"] = "page-registration-failed"
    return finish()


# --------------------------------------------------------------------------- cli

def sort_memos(repo: Path, list_file: str) -> dict:
    """The listed memos split by path_bounds.from_refused_sender."""
    bounds = path_bounds.Bounds(repo)
    try:
        raw = sys.stdin.read() if list_file == "-" else bounds.check(list_file, "--list-file").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise DriverError("unusable-input", f"--list-file: {exc}") from exc
    memos = [line.strip() for line in raw.splitlines() if line.strip()]
    if not memos:
        raise DriverError("unusable-input", "--list-file names no memo")
    for memo in memos:
        if not bounds.check(memo, "memo").is_file():
            raise DriverError("unusable-input", f"no such memo: {memo}")
    left_out = [m for m in memos if path_bounds.from_refused_sender(repo, m)]
    return {"status": "ok", "refused_senders_listed": len(path_bounds.senders()),
            "refused_words_listed": len(path_bounds.path_words()),
            "memos": [m for m in memos if m not in left_out], "left_out": left_out}


def check_run(repo: Path, run_id: str, input_file: Path, transcripts: List[Path], out_dir: Optional[Path]) -> dict:
    run_dir = out_dir or repo / SCRATCH_ROOT / check_run_id(run_id)
    bounds = path_bounds.Bounds(repo, run_dir)
    bounds.check(input_file, "--input-file")
    for folder in transcripts:
        bounds.transcript(folder)
    bounds.tree(run_dir, "run folder")
    if not path_bounds.senders() and not path_bounds.path_words():
        raise DriverError("no-repos-listed", f"{path_bounds.SENDERS_KEY}, {path_bounds.WORDS_KEY} and "
                                             f"{path_bounds.REFUSAL_KEY} are all unset here, so there is nothing to look for")
    prepared = [read_prepared(p) for p in sorted(run_dir.glob("prepared*.json"))]
    if not prepared:
        raise DriverError("unusable-input", f"no prepared.json in {run_dir}")
    files = [str(f) for b in load_input(input_file)["batches"] for f in b["files"]]
    scope = read_json(input_file)
    unfiltered = [input_file] + [input_file.parent / f for f in scope.get("batchFiles") or []]
    log_roots = [r for r in scope.get("logRoots") or run_check.LOG_ROOTS if path_bounds.contained(repo, repo / r)]
    found = run_check.check(repo, run_id, run_dir, transcripts, files, prepared, log_roots, unfiltered)
    if not found["transcripts"]:
        raise DriverError("unusable-input", "no transcript in the --transcript-dir folders")
    failed = [k for k in ("still_given", "opened_outside_list", "name_hits") if found[k]]
    return {"status": "error" if failed else "ok", "run_id": run_id, **found,
            **({"halted": "run-check-failed", "detail": ", ".join(failed)} if failed else {})}


_WIKI_INDEX_KEYS = ("wikiSlugs", "wikiSlugsPacked")  # the names of existing wiki pages, without their folder


def _halt_on_refused_sender(repo: Path, texts: List[str], wiki_dirs: List[str]) -> None:
    """Wiki pages are not judged: prepare on this machine names the same ones as candidates."""
    named = {m for text in texts for m in re.findall(r"[^\s\"'`()\[\]<>,;|]+\.(?:md|ya?ml)\b", text)}
    hits = sorted(m for m in named if not m.startswith(tuple(d.rstrip("/") + "/" for d in wiki_dirs))
                  and path_bounds.from_refused_sender(repo, m))
    if hits:
        raise DriverError("refused-sender", f"prepared on a machine that does not leave out {hits[0]!r}"
                          f"{f' and {len(hits) - 1} more' if hits[1:] else ''}: run prepare on this machine instead")


def rebase_prepared(repo: Path, input_file: Path, expected_sha256: str) -> dict:
    try:
        bounds = path_bounds.Bounds(repo, refused=path_bounds.refusals())
        bounds.not_listed(input_file.absolute(), "--input-file")  # may lie outside the repo, never in a listed one
        original = input_file.read_bytes()
        source_sha = hashlib.sha256(original).hexdigest()
        if source_sha != expected_sha256.lower():
            raise ValueError("prepared SHA256 differs from the sender receipt")
        prepared = json.loads(original)
        if not isinstance(prepared, dict) or not re.fullmatch(r"prepared(?:-\d+)?\.json", input_file.name):
            raise ValueError("expected a prepared.json or prepared-NN.json object")
        run_id = check_run_id(prepared["runId"])
        source_root = prepared["repoRoot"]
        pure_path = PureWindowsPath if PureWindowsPath(source_root).drive else PurePosixPath
        old_run = pure_path(source_root) / SCRATCH_ROOT / run_id
        new_run = bounds.not_listed(repo / SCRATCH_ROOT / run_id, "run folder")
        if not pure_path(source_root).is_absolute() or not new_run.is_relative_to(repo):
            raise ValueError("source or destination run root is invalid")
        if not bounds.check(new_run / "input.json", "input.json").is_file():
            raise ValueError("destination is missing the transferred scope input.json")

        def rebase(path: str) -> str:
            path_from_source = pure_path(path)
            relative = path_from_source.relative_to(old_run) if path_from_source.is_absolute() else path_from_source
            if not relative.parts or ".." in relative.parts or relative.anchor:
                raise ValueError(f"invalid path in prepared synth input: {path}")
            target = bounds.not_listed(new_run.joinpath(*relative.parts), "prepared synth input")
            if not target.is_relative_to(new_run) or not target.is_file():
                raise ValueError(f"destination synth input missing or outside the run: {relative}")
            return target.as_posix()

        synth = prepared["synth"]
        batches = [rebase(path) for path in synth["batches"]]
        topics = {topic: rebase(path) for topic, path in synth["topic_files"].items()}
        if path_bounds.senders() or path_bounds.path_words():
            _halt_on_refused_sender(repo, [json.dumps({k: v for k, v in prepared.items() if k not in _WIKI_INDEX_KEYS},
                                                      ensure_ascii=False)] + [
                Path(p).read_text(encoding="utf-8") for p in [*batches, *topics.values()]],
                                    prepared.get("wikiDirs") or ["docs/wiki"])
        updated = {**prepared, "repoRoot": repo.as_posix(),
                   "synth": {**synth, "batches": batches, "topic_files": topics}}
        serialized = (json.dumps(updated, indent=2, sort_keys=True) + "\n").encode("utf-8")
        output = new_run / input_file.name
        if output.is_symlink():
            raise ValueError(f"destination prepared file is a symlink: {output}")
        bounds.check(output, "destination prepared file")
        try:
            with output.open("xb") as stream:
                stream.write(serialized)
        except FileExistsError:
            if output.read_bytes() != serialized:
                raise ValueError(f"destination already holds different prepared bytes: {output}") from None
    except (AttributeError, KeyError, TypeError, OSError, ValueError) as exc:
        raise DriverError("unusable-input", str(exc)) from exc
    return {"status": "ok", "run_id": run_id, "agent_spawns": 0, "source_sha256": source_sha,
            "prepared_path": output.relative_to(repo).as_posix(), "args_source_paths": len(batches) + len(topics),
            "prepared_sha256": hashlib.sha256(serialized).hexdigest()}


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="distill_mechanical.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    rebase = sub.add_parser("rebase-prepared")
    rebase.add_argument("--repo-root", required=True)
    rebase.add_argument("--input-file", required=True)
    rebase.add_argument("--sha256", required=True)
    ask = sub.add_parser("check-allowed")
    ask.add_argument("--repo-root", required=True)
    sort = sub.add_parser("memos")
    sort.add_argument("--repo-root", required=True)
    sort.add_argument("--list-file", required=True)
    after = sub.add_parser("check-run")
    after.add_argument("--repo-root", required=True)
    after.add_argument("--run-id", required=True)
    after.add_argument("--input-file", required=True)
    after.add_argument("--transcript-dir", required=True, action="append")
    after.add_argument("--out-dir")
    gather = sub.add_parser("collect")
    gather.add_argument("--repo-root", required=True)
    gather.add_argument("--run-id", required=True)
    gather.add_argument("--leg", required=True, type=int, choices=(1, 2))
    gather.add_argument("--transcript-dir", required=True, action="append")
    gather.add_argument("--prepared")
    gather.add_argument("--out-dir")
    for name in ("prepare", "finalize"):
        p = sub.add_parser(name)
        p.add_argument("--repo-root", required=True)
        p.add_argument("--run-id")
        p.add_argument("--out-dir")
        p.add_argument("--store", default=DEFAULT_STORE)
        if name == "prepare":
            p.add_argument("--input-file", required=True)
            p.add_argument("--nuggets")
            p.add_argument("--verdicts")
            p.add_argument("--pointer-index")
            p.add_argument("--cross-repo-dispositions", action="append")
        else:
            p.add_argument("--manifest", required=True, action="append")
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--no-archive", action="store_true")
            p.add_argument("--no-scratch", action="store_true")
            p.add_argument("--invoke-bin")
    ns = ap.parse_args(argv)
    repo = Path(ns.repo_root).resolve()
    out_dir_arg = getattr(ns, "out_dir", None)
    out_dir = Path(out_dir_arg).resolve() if out_dir_arg else None
    try:
        path_bounds.refuse_local_programs((Path.cwd(), repo))  # first: reading the list runs a program
        path_bounds.read_refusals()
        if ns.cmd == "rebase-prepared":
            result = rebase_prepared(repo, Path(ns.input_file), ns.sha256)
        elif ns.cmd == "check-allowed":
            path_bounds.Bounds(repo)
            result = {"status": "ok", "refused_repos_listed": len(path_bounds.refusals()),
                      "refused_senders_listed": len(path_bounds.senders()),
                      "refused_words_listed": len(path_bounds.path_words()),
                      "searches_old_commits": path_bounds.may_search_old_commits(repo),
                      "linked_run_folders": path_bounds.linked_run_folders(repo)}
        elif ns.cmd == "memos":
            result = sort_memos(repo, ns.list_file)
        elif ns.cmd == "check-run":
            result = check_run(repo, ns.run_id, Path(ns.input_file).resolve(),
                               [Path(d).absolute() for d in ns.transcript_dir], out_dir)
        elif ns.cmd == "collect":
            run_id = check_run_id(ns.run_id)
            run_dir = out_dir or repo / SCRATCH_ROOT / run_id
            prepared_path = repo / ns.prepared if ns.prepared else run_dir / "prepared.json"
            transcripts = [Path(d).absolute() for d in ns.transcript_dir]
            refused = path_bounds.refusals()
            if out_dir is None:  # the default run folder is no --out-dir: a link may not take it out of the repo
                path_bounds.Bounds(repo, refused=refused).check(run_dir, "run folder")
            bounds = path_bounds.Bounds(repo, run_dir, refused)
            for folder in transcripts:
                bounds.transcript(folder)
            bounds.check(prepared_path, "--prepared")
            bounds.tree(run_dir, "run folder")
            prepared = read_prepared(prepared_path)
            bounds.repo_root(prepared.get("repoRoot"))
            try:
                result = workflow_collect.collect(repo, run_id, transcripts, prepared, run_dir, ns.leg)
            except workflow_collect.CollectRefusal as exc:
                raise DriverError(exc.code, exc.detail) from exc
        elif ns.cmd == "prepare":
            result = prepare(repo, Path(ns.input_file).resolve(),
                             Path(ns.nuggets).resolve() if ns.nuggets else None,
                             Path(ns.verdicts).resolve() if ns.verdicts else None,
                             ns.run_id, out_dir, ns.store,
                             Path(ns.pointer_index).resolve() if ns.pointer_index else None,
                             [Path(f).resolve() for f in ns.cross_repo_dispositions or []])
        else:
            manifests = [Path(m).resolve() for m in ns.manifest]
            result = finalize(repo, manifests if len(manifests) > 1 else manifests[0], ns.run_id, out_dir, ns.store,
                              ns.dry_run, ns.no_archive, ns.no_scratch, ns.invoke_bin)
    except DriverError as exc:
        print(json.dumps({"status": "error", "halted": exc.code, "detail": exc.detail}))
        return 2 if exc.code in ("unusable-input", "not-a-manifest", "bad-run-id",
                              "workflow-return-not-manifest") else 1
    except path_bounds.PathRefusal as exc:
        print(json.dumps({"status": "error", "halted": exc.code, "detail": exc.detail}))
        return 1
    for w in result.get("warnings") or []:
        print(f"warning: {w['phase']}: {w['warning']}: {w.get('detail')}", file=sys.stderr)
    print(json.dumps(result))
    return 1 if result.get("halted") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
