---
name: roadmap-planning
disable-model-invocation: true
description: "PM-GATED. Shape research into ratified roadmap batons."
engine-role: none
allowed-tools: ["Read", "Write", "Edit", "Bash", "Grep", "Glob", "Agent", "Skill"]
argument-hint: "<input-corpus-path|problem-set-path|roadmap-seed-stub-path> [--run-id <slug>]"
---

# Roadmap Planning — From Inputs to Sequenced Spinoff Stubs

Turns a corpus of inputs into sequenced `kind: roadmap-baton` stubs. Use when 5+
candidate items need sequencing into gated waves (one feature → `coordinator:plan`; architecture
call → `coordinator:staff-session`; bug batch → `coordinator:bug-blitz`). **Exception:** a `kind: roadmap-seed` pickup (Entry Point B) is exempt from the 5+ floor.
Detail (contact points, research-depth criteria): `coordinator/docs/wiki/skills-corpus/roadmap-planning-residue.md`.

## Entry points

Read before Phase 1 on B/C/D: `residue/entry-points-b-c-d.md`.

- **A** — direct invocation (`<input-corpus-path>` is the corpus dir). **B** — a `kind: roadmap-seed` pickup. **C** — chain from `/shape` (`estimated_horizon: week`).
- **D** — conform intake from a sizing-object (`xl_exit: roadmap`) → `§ Entry Point D`. Receive-and-use-if-present: absent a sizing-object this skill runs exactly as today; the sizing lobby never gates or refuses a `roadmap-planning` invocation.

Batched: `plan-blitz → mise-prep → the run`; **each exit is the next entry, read off disk, never retyped** (`A-HANDOFF-AN-EM-RETYPES-IS-NOT-A-SEAM`).

---

## Phase 1 — Synthesize: input corpus → verdict-grid

1. Inventory every input file (title + summary) → `state/roadmap/<run-id>/inventory.md`. Also read
   `docs/architecture/systems-index.md` and the system pages the corpus touches, noting each
   `last_attested` — sizing-object or not. The inventory row also MARKS each input that
   is a live plan under `docs/plans/` — the only step that walks the corpus (`residue/source-plan-supersession.md`).
2. Cluster into coverage units (20–60/roadmap); a sub-floor cluster folds into a
   sibling → `clusters.md`. Every cluster carries `loe:` (`roadmap.blitz_stage` refuses one missing it).
   **A cluster is a unit of coverage accounting, never of dispatch** (2.1.6 sets the baton count).
3. Verdict each cluster exactly once — MERGE / DEFER / KEEP / DROP / MOVE — into
   `state/roadmap/<run-id>/reconciliation.md`; verdict count equals cluster count.
4. Conflicts → `state/roadmap/<run-id>/COORDINATOR-RESOLUTIONS.md` (`## Resolution N`: Conflict / Resolution / Rationale), authoritative over any stub.

**Exit:** inventory + verdicts balanced; resolutions doc if conflicts; every sub-floor cluster folded.

---

## Phase 1.5 — Substantiate: research + OVERVIEW + peer-team asks (PM-gated, double-approved)

**UE-cluster precondition:** a UE-internal-API cluster proceeds only if `mcp__project-rag__project_semantic_search(query="UClass",
source="unreal", limit=1)` hits; else STOP those clusters (never substitute web scouts), tell the PM; others proceed.

1.5.0. Assess research depth (EM call; criteria in the detail page) before scouts; a hit → recommend `/research` to the PM.
1.5.1. One scout per KEEP/MERGE-target cluster (cap 8 concurrent), brief =
   `${CLAUDE_PLUGIN_ROOT}/snippets/internet-research-scout.md` + cluster scope → `research-corpus/<topic-slug>.md`, ≥2KB. **Do not ask whether to dispatch** — invoking this skill IS the request.
1.5.2. `OVERVIEW.md`: one section per KEEP cluster, headed by NAME never number, citing its research-corpus file with `### Contested` (required, even
   empty), plus `### Atlas consult` (pages read, `last_attested`, changes).
1.5.3. `peer-team-asks.md` — present, empty as `- None identified at authoring time.`
   (`residue/peer-team-ask-format.md`); answer the consumer-render probe for any cross-repo contract.
1.5.4. PM round 1 (shape approval) before reviewers run; on approval `status: shape-approved`.
1.5.5. Parallel review wave — the Staff Engineer, or the Director of Engineering cross-repo; domain reviewer by flavor.
1.5.6. PM round 2 (final approval), with a diff vs. shape-approved → `status: final-approved`. **Phase 2 MUST NOT start without it** — unless the PM
   pre-waived round 2 at round 1 with a recorded verbatim "execute and adjust" ruling.
   **In `pm` or `ceo` mode, `coordinator:apm` rules rounds 1 and 2**: record the PM's standing words and the APM's ruling path beside each status; only an APM `escalate` reaches the PM.

**Exit:** research-depth recorded; each KEEP cluster has a research-corpus file; OVERVIEW cites + `### Contested`; peer-team-asks present; `final-approved`.

---

## Phase 2 — Plan: stubs + STUB-INDEX + constraint graph + PM-gates + reviews

**Entry:** OVERVIEW `status: final-approved` — else STOP, return to Phase 1.5.
Step 1.1's live-plan marks are CHECKED here, never re-discovered; each marked plan with a KEEP or
MERGE-target cluster owes retirement at Phase 2 close. Bins resolve per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`.

2.1. Scaffold each stub: `coordinator-doc-new --type roadmap-baton --title "<title>" --roadmap-id <run-id> --stub-id <slug>-<N> --out state/handoffs/YYYY-MM/<date>_<HHMMSS>_roadmap-<slug>-<N>.md`;
   then mint the id (`bin/mint-deliverable-id --stub-id "<slug>-<N>"` → `deliverable_id:`), fill the rest
   from 2.1.5's output. **Read `residue/stub-frontmatter-schema-and-field-notes.md` first.**

<!-- engine-gap: field=roadmap_planning.stub_body_section_completeness producer=unknown memo=2026-08-27-agent-klabauter-em-doe-unmarked-obligations-and-four-lost-markers.md -->
2.1a. **Every stub carries its own sizing, never the roadmap's** (`roadmap.blitz_stage` stamps `sizing_object:`).
2.1.5. Number stubs in dependency order before writing any: `roadmap-number-stubs <edges-file>` (one `A <- B` per line, A blocked_by B; `@N` tags sprint N);
   transcribe its `N`/`sprint`/`wave` output verbatim. Covers only DECLARED edges.
2.1.6. **Fold to size — the baton is the parallel wave, not the idea.** Runs on 2.1.5's `wave`
   output; sets how many stubs 2.1 scaffolds. `loe:` is the whole-baton t-shirt read: **mostly M and L**.
   `roadmap.blitz_stage` folds XS/S only along a declared edge, stopping at M (an edge-free XS/S is flagged `unfoldable-small`; XL is flagged, never auto-split; XXL: back to Phase 1). **Split only on a real barrier** (a gate the first half must clear, or a decision its output determines); same-file units never split. Distinct ideas are sections, never batons; each keeps its cluster id in `covers:`.
2.2. Body, per stub, in order: title; why-its-own-session paragraph; `## What this covers`;
   `## Reference materials (read first)` (`OVERVIEW.md § <name>` + research-corpus); `## Specification`; `## Acceptance criteria`; `## Recommended next steps for the
   picking-up EM` (3–7); `## Anti-scope`; `## Soft seams` (`- None identified` allowed); `## Session Ledger` (empty); trailing `<!-- roadmap-baton: <run-id> <stub_id> by roadmap-planning -->`.
2.3. `STUB-INDEX.md` — a query callout, never a table.
2.4. Before any fan-out run `audit-roadmap <run-id>`, then check **what it cannot**: every wave-N
   stub set is file-disjoint per `scope:` (a non-disjoint pair is a fold and re-number).
   **`scope:` names a SUBJECT, not a blast radius** — grep each item's symbols for its real touched
   set. Mark EM-fenced items (`archive/`, permission settings); never send a subagent at the fast/full tier.
2.5. `pm-gates.md` — one row per stub whose `gate_notes`/`gate_dependency` carries a
   product-coupled signal (`PM `-prefix, named stakeholder, decision/policy/scope language).
2.6–2.7. Phase 2 close: `audit-roadmap <run-id>` — exit 1 blocks close. `roadmap_id` must name an on-disk cluster. **No applicable cluster → scaffold the stub `kind: spinoff`**.
2.8. Parallel review wave, as 1.5.5; the domain reviewer is skippable when its 1.5.5 findings are pinned in the stub ACs verbatim; record the skip.
2.9. Retire each marked source plan, in order: migrate its load-bearing prose into the
   inheriting stubs, THEN stamp `status: superseded` + `superseded_by:
   state/roadmap/<run-id>/STUB-INDEX.md`, THEN stand down the owed review. **MUST NOT stamp before
   migrating.** Mechanics: `residue/source-plan-supersession.md`.

**The stub:cluster relation is MANY-TO-ONE.** One stub may name many KEEP clusters in `covers:`;
every cluster is named exactly once across all stubs. A `stub_count == keep_count` check fails a compliant roadmap.

**Exit:** every KEEP cluster in one stub's `covers:`; every stub `loe:` M–XL, validator-clean, `## Soft seams` present; `audit-roadmap <run-id>` exits 0; reviews integrated; owed source plans retired (2.9).

---

## After Phase 2 — the stubs go live

Phase 2 close IS the deliverable; a fresh session picks each stub up via `/pickup`. This skill never invokes `coordinator:plan`, the readiness view (`roadmap-number-stubs --state <run-id>`) or the end-of-roadmap review; `awaiting_gate → ready_to_fire` is *another* session's `/handoff` or `/workstream-complete` — **never pre-mark a sibling's stub ready**. **Roadmap stubs are NEVER handed to `/mise-en-place` directly.**
Gate text is subsystem-named, never file-pathed: baton dependency → `blocked_by`, prose → `gate_notes`.

## Anti-scope

- Auto-deriving `gate_notes:`/`gate_dependency:` from natural language; cross-repo roadmap rollup, `/pickup` gate-meaningfulness triggers, dashboards.
- **Replacing `coordinator:plan` for single-plan work.** A picking-up EM keeps `deployment_state:
  in_flight`, writes `predecessor: none`, cites `roadmap_id/stub_id` in the plan's "Why this plan", no `roadmap_parent:` field.
- **Leaving a re-sliced live plan standing** (Step 2.9).
