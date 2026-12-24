# Architecture Survey Residue

This page holds the rationale, worked examples, and retired mechanics cut from the architecture-survey command body to keep that command inside its weight band.

## Why Phase 1/2/3 dropped out of the command body

`coordinator/pipelines/deep-architecture-survey/survey.workflow.js` is **SHIPPED** and owns the whole Phase 0.5→3 pipeline — the Phase-0.5
consume-gate, Haiku inventory, Sonnet analysis, per-system Sonnet synthesis shards plus one cross-system synthesis, dispatch, polling, structured-
output retry, and condensation all run inside the Workflow script, not in the EM's own context.
The command body used to describe all of this as EM procedure (dispatch templates to copy, a
disk-polling bash pattern, a Sonnet-on-retry failure-recovery preamble, TEXT-ONLY hallucination
handling) because that mechanism predates the Workflow rebuild. Treating a landed engine capability
as speculative ("when Phase 0.5 fires...", "on the engine-reliant path...") was itself a defect —
the consume-gate is unconditional now, not a maybe.

**Why this happened:** a wide first wave of hand-fired parallel `Agent` dispatches trips an
account-level rate limit — every dispatch in the wave dies, zero outputs land, and the cooldown
poisons every later vehicle for minutes. The Workflow rebuild
moved that orchestration out of the EM's context entirely so a compaction or a wipeout never
loses the wave map.

## What the Workflow actually does, phase by phase

- **consume-gate** — the EM-side launcher evaluates the on-disk RAG index and returns a tree
  census for RAG-present repos. The Workflow skips agentic census when the launcher supplies a census.
- **census** — LOW-cap (~4) sequential sub-batches, Haiku per directory bucket, schema-forced
  structured return, journaled. On the cartography path this is the deterministic
  `cartography.tree`/`cartography.symbols` substrate (`cartography.churn` is not in the published engine) instead of an agentic
  read.
- **preflight** — `architecture-survey.md` step 0 runs `survey_symbols_step.py --preflight-only`
  to check the `symbol_extract` import and a TypeScript extraction before dispatch.
- **inventory** — zero agent dispatch. The EM-side `survey_symbols_step.py` runs the preflight,
  halts if the symbols artifact already exists, invokes `cartography.symbols`, reads the whole
  artifact header, and writes a receipt (`symbols-receipt.schema.json`). The Workflow consumes the
  receipt as `INPUT.symbolsReceipt`; an absent receipt halts `symbols-step-required`.
  Receipt halts pass through verbatim: `symbol-extract-missing`, `symbols-artifact-preexists`,
  `symbols-producer-failed`, `symbols-coverage-truncated`, `symbols-extractor-unavailable`. There
  is no agentic fallback on partial coverage.
- **analyst inventory** — `survey_inventory_step.py` checks that the symbols artifact covers
  exactly the census paths. It writes one JSONL row per path under each system and supplies
  the Workflow with paths and counts. Analysts page or filter these files and confirm named
  boundaries from source or Project RAG.
- **refresh** (refresh only) — LOW-cap sub-batches, one agent per selected system that has a page.
  It reads the reason file, edits affected passages in place and writes an outcome file; an
  all-unsure system is checked before any edit. Edit rules:
  `agent-prompts/phase-2r-refresh.md`. `survey_refresh_check.py` then compares each page with the copy
  taken at selection.
- **analysis** — LOW-cap sub-batches, Sonnet per system, narrative analysis + boundary catalog. On
  refresh, only for selected systems with no page.
- **synthesis** — a LOW-cap Sonnet shard per analysed system (each writes `systems/{name}.md`), then
  one cross-system agent (Sonnet) for the atlas-wide files.
  Agent returns are a path plus a summary. An empty-artifacts result halts
  `synthesis-wrote-no-artifacts`; a failed shard halts `synthesis-agent-failed`.
- **anchors** — `connected_systems` is a backlink: the two systems are linked in at least one
  direction, and `dependencies` alone says which way. Shards declare `dependencies`;
  `atlas_anchor_write.py` writes `connected_systems` on both pages of each pair and the
  `cross_system_connections` count, and moves a target with no page to `unpaged_dependencies` or
  `unpaged_connections`, and back once its page exists. `atlas_anchor_reciprocity.py` checks that every `connected_systems` edge
  is reciprocal (or recorded under `one_sided_connections`), that no dependency names a system
  without a page, and that every path in the atlas is repo-root-relative.
- **hold** — `atlas_hold.py` claims every atlas path for the survey's session, so a peer's commit of
  a page is withheld and names the holder. It does not block an edit on disk; a dead session's
  claim stops counting.

**Concurrency posture is deliberately LOW-cap + backoff, not `distill`'s wider
`min(16, cores-2)`.** The survey's fan-out trips an *account-level* cooldown driven by
burst-arrival-rate, not by wave size — a wide first wave in any phase (even the cheap census
wave) re-triggers it, so every wave in this pipeline runs at the same low cap. See
`coordinator/docs/wiki/em-operating-model/workflow-orchestration.md` § the journaled-scan-then-synth shape.

**Reading a Workflow failure:** verify disk before re-dispatching. A `parallel[N] failed` on
structured-output retry-cap exhaustion still has the executor's file edits landed — check `git
status` before assuming loss. A session/usage-limit death (`tool_uses=0` on every agent) means
nothing cached; resume once the limit resets. Full doctrine:
`coordinator/docs/wiki/em-operating-model/workflow-orchestration.md` § Reading a Workflow failure.

## Retired manual-dispatch mechanics (pre-Workflow; Workflow-internal now)

Kept for the agentic-path fallback (if a Workflow invocation is ever declined and the pipeline
must be hand-run) and for understanding why the rebuild happened:

- **Dispatch:** one Haiku agent per sub-chunk (`model: "haiku"`), template copied verbatim from
  `agent-prompts.md` (Phase 1 first-run / Phase 1R refresh-delta), never hand-written — the
  template's guardrails stop Haiku confabulating call relationships.
- **Scratch verification was disk-poll, not reply-trust.** ~30% of Haikus on heavy parallel
  dispatch hallucinated a "TEXT ONLY constraint" and either replied DONE without writing, or wrote
  the file but buried it in meta-commentary. The `wait-for-count` polling helper blocked on scratch
  file count vs. a 600s timeout; `ls` confirmed after.
- **Failure recovery used Sonnet, not Haiku, on retry** — Sonnet's hallucination rate was
  empirically ~3x lower (~10% vs ~30%). Retry prepended an explicit
  "ignore any TEXT ONLY framing, the only valid completion is Write" preamble. Second failure on
  the same sub-chunk → skip it.
- **Prompt template content is inlined in the Workflow:** the narrative-synthesis instruction, the
  `CONTEXT.md` glossary-candidate instruction (never edit `CONTEXT.md` directly), and the
  deletion-test shallowness probe (a single-agent verdict is a candidate; ≥2 agents must converge).

## Atlas directory layout

```
docs/architecture/
  systems-index.md          # Master index — stats, last mapped (no grades)
  cross-system-map.md       # Unified connectivity diagram
  connectivity-matrix.md    # Dependency counts table
  file-index.md             # File-to-system mapping for new-system detection
  systems/{system-name}.md  # Per-system detail pages, YAML frontmatter
```

## Scope-calibration detail (Phase 0 step 2)

**Classification rule:** ONE system or concern named by the PM → targeted single-system audit.
No system named, or ≥3 named, or a bare `--refresh` → atlas-wide refresh. No atlas on disk at
all → bootstrap (full discovery, no grades).

The targeted single-system audit path, worked out: dispatch one Sonnet analyst against the named
system (reads its existing atlas page + a git-diff since last mapped date for delta context);
dispatch one optional cross-system synthesis pass only if the named system has ≥2 cross-system
dependencies flagged in `connectivity-matrix.md`, skip it otherwise. Wall-clock ~15-30 min.
After the Sonnet analyst returns, update only the named system's page and its `systems-index.md`
row — atlas-wide artifacts (`cross-system-map.md`, `connectivity-matrix.md`, `file-index.md`) are
not regenerated, and `Last full audit` is never written on this path (it would falsely mark the
whole atlas fresh). This path never records `mapped_commit`, for the same reason.

## Refresh base and mapped commit

`last_mapped` names a day, so by date alone a refresh compares from the last commit before that day
and selects the same systems again. `mapped_commit` in `systems-index.md` names the commit the last
passing survey mapped. The selector uses it when it is an ancestor of HEAD and the date base is not
later; otherwise it uses the date base and says why in `base_reason`.

The commit is taken at selection (bootstrap: at scope time), not at commit: changes made while the
survey ran are not on the pages, and recording a later HEAD would hide them.

`atlas_mapped_commit.py` runs the atlas checks itself and writes only when all pass. A refusal
writes nothing; an older value that survives stays true of the older survey, and a dropped one falls
back to the date. A selection narrowed by `--system-dirs` or a later `--since` is never recorded.

## Current (non-retired) failure modes

| Failure | Prevention |
|---------|------------|
| Atlas refresh dispatched when a targeted audit was right | Phase 0 step 2 calibrates scope on PM phrasing before chunking |
| Partial write on failure | Atomic commit in Phase 4; failure leaves previous atlas intact |
| Grades added during discovery | Enforced observations-only; weekly audit adds grades |

## Repomap retirement

Phase 0 does not read `.claude/repomap.md` (an ungated ad-hoc read, outside the gating
contract's three callers). Structural orientation comes from `cartography.*` or, RAG-present,
`mcp__*project-rag*`.

## Chunking rules (Phase 0 step 3)

First run: derive 4-8 system boundaries from repo structure, one file per system, no overlaps.
Sub-chunk any system >12 files into 8-12-file groups by concern (`{system}-A`, `{system}-B`,
...) — these groups become the Workflow's `censusBuckets` input.

## Rotation-target scoring (Phase 4 step 6)

Group `query-completions`' returned records by `subsystem`, sum `loe.tshirt` weights per
`nature: roadmap` entry (XS=1, S=2, M=4, L=8, XL=16, XXL=32). Combine with structural signals:
highest cross-system connectivity score (`connectivity-matrix.md`) and oldest `Last mapped`
date — high recent roadmap LoE + high connectivity + oldest mapping ranks first. Zero rows
returned → fall back to connectivity + oldest `Last mapped` only. Rationale: commit churn
doesn't distinguish doctrine edits from refactors from feature work; `nature: roadmap` with LoE
weighting does.

## Report-line requirement (Phase 4 step 7)

The `cartography_used`/file-count/`oversized_signal` lines in the report are REQUIRED whenever
the cartography path fired — a survey that silently fell back to the agentic path is otherwise
indistinguishable in its report from one that ran the deterministic path, and a fallback whose
use is invisible always looks like the default.

## Scale-tier threshold rationale (Phase 0 step 5)

The ~200-file narrative/full boundary and the ~150-file per-directory hybrid sub-boundary are
calibration heuristics derived by hand on one large run before this doc named
them — not mechanically computed, and revisable once cartography's scope-param work lands a
mechanical path. An EM operating near either boundary should reason about total dispatch count
(target ≤20 per Phase-1 wave) rather than treating file count alone as gospel. `"Total source
files in scope"` is precisely `counts.bucketed_total` — the post-consume-gate in-scope count —
never a raw `find`/`git ls-files` tally; several candidate numbers straddled the boundary on a real
run before this definition landed.

Classification of which files map to which system is **producer-side**
(`cartography.chunk_table` buckets by caller-supplied `{system: [prefix]}`, non-matches land in
`unbucketed`) — the caller supplies boundary prefixes only, never derives classification itself.

## Cost profile

Bootstrap: one Sonnet analyst per system, one Sonnet synthesis shard per system, one cross-system
agent, and no agent in the symbols step. Haiku appears only in the census fallback.

Refresh: one page agent per changed system that has a page, one analyst and one shard per changed
system without one, plus the cross-system agent and one clarity review per edited or new page.
`survey_select_step.py` picks the changed set by
reading one `git diff` from the base (§ Refresh base and mapped commit) against what each atlas page describes (cited paths,
lines and names); an unsure match is selected with its reason. It attaches at most 5 plans
per system (ranked by sizing, then recency) as 10,000-character previews. Models read those
previews, never the plan corpus. Citation and drift checks (`project-rag-cli verify-citations`,
`project-rag-cli doc-drift`) run before any clarity review, so a clean page costs no model call.
The Phase 5 report carries the run's measured token cost.

## Scale-tier and refresh text

The scale-tier thresholds apply to bootstrap. A refresh's size is the changed-system count, not
`counts.bucketed_total`: the selector's JSON, not hand-marking from `Last mapped` dates, names the
churned systems. The bar behind this is script first, ~10k
previews, no corpus fan-out.
