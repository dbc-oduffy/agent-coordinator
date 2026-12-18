---
title: Writing Plans
description: Long-form doctrine for writing implementation plans — scope modes, definition of ready, file structure, executor hard constraints. Linked from coordinator:plan SKILL.md branches.
created: 2026-05-06
updated: 2026-05-06
authoritative_source: previously skills/writing-plans/SKILL.md (deleted in clean-break migration 2026-05-06)
---

# Writing Plans

## Overview

Write implementation plans assuming the engineer has zero context for our codebase and questionable taste. Document what they need: files to touch per task, code, tests, docs to check. Give them the whole plan as bite-sized tasks. DRY. YAGNI. TDD. Frequent commits.

Assume a skilled developer who knows little of our toolset, domain, or good test design.

Use the plan allocator's returned path for authoring, references, and commits. New plans normally land under `docs/plans/YYYY-MM/YYYY-MM-DD-<feature-name>.md`. The allocator can return an existing flat plan path, which remains valid.

## Scope Check

A spec covering multiple independent subsystems should have been split during brainstorming. If it wasn't, suggest one plan per subsystem, each producing working, testable software on its own.

## Sub-plan delegation under a master plan

**Master + N sub-plans: EM holds the problem space.** When a plan crosses ≥3 workstreams that would each normally spin off to their own session, but integration is tight enough that a spinoff would lose context, use one master plan with N sub-plans dispatched in sequence by the same EM. The master plan owns the problem space (cross-workstream invariants, sequencing, integration checks); each sub-plan owns one workstream's body.

**Distinct from spinoffs and monolithic plans.** Spinoffs fork to new sessions, for genuinely independent workstreams. Monolithic plans walk every workstream in one document and become unwieldy at ≥3. Master+sub-plan sits between: shared EM context, no unwieldy document.

**Use when all three hold:**

- (a) Sub-workstreams share invariants that no single sub-plan should re-derive independently.
- (b) The same EM has corpus and tool access to execute them in-session without context loss.
- (c) Spinoff overhead (session boundary, handoff, pickup ceremony) would exceed the per-sub-plan size.

**Shape:** The master plan body is a ≤40-line orchestration brief (cross-workstream invariants, integration checks, sequencing rationale) plus links to the N sub-plans. Each sub-plan is a normal plan body. Dispatch order is declared in the master plan, not decided at execution time.

## Scope Mode (required header field)

Every plan declares one scope mode, picked before drafting tasks. It shapes review depth, acceptable tradeoffs, and what counts as "done."

| Mode | Use when | Rules | Evidence bar |
|------|----------|-------|--------------|
| **prototype** | Learning, demo, throwaway | Mark shortcuts; prefer reversible changes; no broad refactors unless forced | Demo path + known-limitations list |
| **production-patch** | Small safe fix, bug | Minimal diff; no opportunistic refactors; preserve existing behavior unless explicitly changed | Targeted tests + reviewer + low blast radius |
| **feature** | User-visible work | Acceptance criteria required; demo path required; product-risk review required | Acceptance criteria satisfied or explicitly waived |
| **architecture** | Structural/cross-cutting change | Alternatives considered; migration + rollback plan; blast-radius analysis; staff-session likely | Tests + architectural review + risk ledger |
| **spike** | Discovery, "is this feasible?" | Throwaway code allowed; answer the learning question; do not polish unless asked | Findings + recommendation + next step |

If you can't pick confidently, the scope is under-specified — push back to the PM (see "Definition of Ready" below) before drafting tasks.

## the VP-Product Reviewer Pre-Flight (anticipate the stress test)

The VP-Product Reviewer reviews shape, not just correctness — *"why this many threads?", "why single-threaded when parallel is 30 lines?", "is this YAGNI legitimate or laziness in a costume?", "have you considered a different shape?"* The PM (Head of Product) applies the VP-of-Product lens at merge directly — the VP-Product Reviewer does NOT auto-dispatch on plans, on per-merge gates, or on multi-patch areas. The VP-Product Reviewer joins as a teammate in `/staff-session` planning when the PM includes the `vp-product` slug. See `agents/vp-product.md` for the full lens.

**The plan is where the wrong shape gets baked in.** A plan that picks single-threaded execution, naive polling loops, synchronous calls where async would be more natural, or ad-hoc state where a state machine wants to live — that plan will produce code that walks into a the VP-Product Reviewer finding. Fix it at the plan stage, not at merge.

While drafting, walk the VP-Product Reviewer questions against your own plan **before** you save it:

- Is the *shape* of the solution right? (data flow, concurrency model, sync/async, declarative vs. imperative, abstraction altitude)
- For any choice that defaults to single-threaded / single-process / serial / synchronous: is that defensible, or is it the path of least drafting effort?
- For any "we'll add X later" — is that legitimate YAGNI, or is the system silently degrading without X (slow, lossy, fragile)?
- For any patch in an area with prior patches: would a refactor be cheaper in the long run? With AI execution this is hours, not weeks.
- What 1–3 alternative shapes did you consider before picking this one? Name them in a `## Alternatives Considered` section.

**The point is not to write a the VP-Product Reviewer simulation in every plan.** The point is to internalize the questions so the *spectre* of the review keeps the planner honest — exactly the way the spectre of the Staff Engineer's review keeps engineers writing better code in the first pass. The PM applies the VP-of-Product lens at merge time directly; the planner's job is to make the choices defensible before they reach the PM.

If a the VP-Product Reviewer question doesn't have a confident answer at plan time, that's a signal — name the open question in the plan rather than ship the unexamined choice.

## Problem-set as external oracle

A plan documents a PM-owned PRD half (the problem, what "solved" means) and an EM-owned SDD half (architecture, fix-locus, sequencing). When the problem was converged via the `/shape` ceremony (`coordinator:shape`), the PRD half lives in its own ratified file at `docs/problems/YYYY-MM-DD-<slug>.md`, and the plan links it via the `problem_set:` frontmatter key.

That file is the plan's **external coverage oracle.** Because it is authored *before* and *outside* the plan, `plan-coverage-checker` can verify the fix slate covers every ratified problem without the plan grading its own homework — the self-referential trap that an in-plan audit table cannot escape. For feature/PRD-shaped plans (which carry no internal audit table and otherwise get a silent `SCOPE-MISMATCH` skip), a ratified problem-set is the *only* thing that gives the coverage check a target.

- **Integrity marker:** `status: ratified` + a `> Ratified by PM <name> <date>` blockquote. Unratified = `status: draft` = not an oracle.
- **Linkage values:** `problem_set: <path>` (external file), `problem_set: inline (§ ...)` (a ratified block inside the plan — validated by the same blockquote marker), or `problem_set: none`.
- **No problem-set on a feature/architecture/spike plan?** The coverage check emits an advisory nudge (not a verdict-gate) — confirm problem understanding with the PM before dispatch.

Authoring the problem-set is `/shape`'s job, not the plan's. If you arrived at `coordinator:plan` without one and the work is non-trivial, that is the Branch B doubt-check's cue (see `coordinator/skills/plan/SKILL.md`).

## Definition of Ready (pre-drafting gate)

Before writing tasks, confirm each item or explicitly waive it. If multiple are missing, recommend brainstorming or a spike instead of a plan.

- [ ] **Product objective** is one clear sentence.
- [ ] **User/stakeholder** is identified (who benefits, who's affected).
- [ ] **Acceptance criteria** are testable.
- [ ] **Non-goals** are explicit (what this *won't* do, to head off scope creep).
- [ ] **Scope mode** is selected (see table above).
- [ ] **Open product decisions** are resolved or intentionally deferred — not hidden inside an implementation request.
- [ ] **Verification method** is known (tests? manual demo? both?).

If two or more checkboxes can't be filled honestly, the plan isn't ready. Surface to the PM with a specific ask, not a draft full of TBDs.

**Census rows take the engine's allowed form; a live check is execution-time evidence.** Each `census:` command takes `coordinator_core.roadmap.census.ALLOWED_FORM` (read-only pipeline; no `python -c`, `$( )`, loops). A live check that cannot (`node`, `npx`, `gh`, `claude`) is appended with `plan.tasks.mutate` `evidence-append`. Form and rule: [mise-prepped-authoring-bar](../lesson-triage/mise-prepped-authoring-bar.md).

**Plans default to decisions, not questions.** Reviewer-facing questions in the plan body indicate undelegated decisions the author had context to make. Decide; surface only the genuine tradeoffs.

**`UNCERTAIN`-as-status is hedging — rectify before any PM gate.** A plan, stub, or AC row that carries `UNCERTAIN` / `TBD` / `unclear` in a status field is an undelegated decision wearing a status label, not a legitimate state. Resolve it (decide, or grep the substrate) before the plan reaches a PM gate or review — a PM gate is not the place to discover the author never made a call.

**A "name your biggest uncertainty" plan-time data-flow question is resolvable NOW — do not make the fix conditional on a trace deferred to execution.** When a plan names its biggest uncertainty as a data-flow question ("do these three lanes serve raw content or covered?") and hedges the fix as conditional on it ("fix C1 *if* found to serve raw"), the call-graph trace that answers the question is almost always tractable at plan-review time — cheaper than deferring it into an execution-time branch the executor has to re-derive. Trace it across the producing / serializing / consuming files during review and make the fix unconditional. A fix gated on a deferred trace is an undelegated decision wearing a conditional; it composes with the `UNCERTAIN`-as-status rule above. (Empirically, a plan-review trace across four files resolved a "biggest uncertainty" the plan had made C1 conditional on.)

**Plan over brainstorm when the PM has set the architectural axiom.** Once the axiom is PM-set, remaining ambiguity is classification-with-rationale work that belongs in plan Decision blocks for PM ratification — not open-ended brainstorm dialogue. Heuristic: if (a) axiom is set, (b) scouts have produced an evidence base, and (c) ambiguous calls are classification-shaped (not architecture-shaped), skip directly to plan. The review pipeline (prior-art-checker → named reviewer, who applies its own findings) catches real substrate failures and scope refinements that brainstorming wouldn't surface any faster.

**Handoff prose is a sketch; an acceptance criterion is a contract — re-derive an inherited phrase against disk before promoting it into an AC.** A handoff, memo, or prior plan is written at speed by a session under context pressure, describing a DIRECTION — its phrasing is evocative, not tested. When the next session lifts that phrasing near-verbatim into an AC, the phrase silently changes status from a gesture at what is wanted to a checkable contract an executor will optimize against, and nobody re-reads the artifact the phrase governs — especially when that artifact is good and draws no attention. Two concrete failure shapes: an inherited prohibition can be unsatisfiable for the very artifact it governs (a rule saying "no fail-open ladder" can outlaw a degrade path that exists precisely because the thing it fails open for may be unreachable), and a negatively-phrased rule invites an executor to delete whatever isn't on an explicit permit list, where a positively-phrased rule ("the artifact MAY contain…") does not. Practice: before promoting an inherited phrase into an AC, write a line-by-line conformance walkthrough of the artifact it will govern; if the shipped, already-reviewed artifact cannot be shown to conform, the *phrase* is wrong, not the artifact — and the walkthrough at authoring time is how you find that out before ratification instead of after. State rules positively where possible, and place a corrective doctrine edit in the surface its actual audience reads, not merely a surface that mentions the topic.

**A correction recorded only where you found it is not propagated — fix it in the artifact that carries the error, not only in the brief that inherits the fix.** When a wrong fact (a class name, a field, a citation) is discovered while reading artifact A in service of task B, recording the correction in B's brief and leaving A unedited means the next reader who arrives at A has no knowledge that B, or the correction, ever existed. A row can end up self-contradicting — the wrong value in its open-state body, the right value in a closure note appended later — because finding-and-recording felt like fixing but wasn't. Fix the source artifact at the moment the error is found, not only the artifact you were working toward.

## Pre-dispatch confidence checklist

Before dispatching a build-task agent or entering plan mode for a non-trivial feature, walk through these seven gates. Any "no" demands more investigation, not bigger agent dispatch. NOT a numeric score — the checklist is the gate.

1. **No duplicate.** Have I greped for an existing implementation under nearby paths? **(See `Negative-Search Before Drafting` below for the formal greppable procedure.)**
2. **Architecture-compatible.** Does the proposed approach use existing project conventions (tech stack from CLAUDE.md, patterns from atlas)? If introducing a new dependency, is the rationale in the plan? **(See `Codebase Research (before file mapping)` above for the survey discipline.)**
3. **Official docs read.** For any external API the plan calls into, have I read the actual signature — not relied on training memory?
4. **Reference impl seen.** For any nontrivial pattern, can I point to a working implementation (OSS or in our codebase) that demonstrates it? **(See `Codebase Research (before file mapping)` above.)**
5. **Root cause known (bugs only).** For bug fixes, do I have evidence the diagnosis is correct, not just plausible?
6. **No-fabrication.** For any plan asserting on a frontmatter key, env var, config field, or schema column, have I greped for the literal field name? (See § Negative-Search Before Drafting.)
7. **Fix-locus discrimination.** For each proposed patch, have I identified the upper-layer registry/dispatch/extension site by `file::function` (or `file:line`) and named a concrete reason patching the upper layer is wrong? (See § Fix-locus discrimination.)

All seven green → dispatch. Any red → loop back to investigation tier 1-3 or escalate to PM.

**Validation floors derive from emission shape, not author intuition.** Setting `≥N items emitted` as a gate when N is chosen by feel produces false-negatives (gate passes on a near-empty output) and false-positives (gate blocks a legitimately sparse but correct result). Before writing a count gate, trace the emission path: identify the producer loop or query and derive the minimum expected output from the logic, not from a gut estimate.

**Default to EXTEND when an extension point already has detection helpers wired.** When a plan proposes new behavior that an existing hook, validator, or skill could carry — and that surface already has the detection/parsing/dispatch helpers the new behavior needs — extend it; do not fork a sibling. Forking doubles blast radius and creates a drift surface between two near-identical detectors. This is the plan-time twin of the "refactor over patch" engineering default and the location-challenge in § Negative-Search Before Drafting (point 5): the cheapest locus is usually the surface that already detects the class.

**Sibling-team archive memos collapse cross-repo coordination cost.** When sizing cross-repo work, READ sibling-team `archive/*proposal*` / `*coordination*` / `*authority*` memos before estimating bump cost. Tri-repo ratification is often over-cost for unilateral-authority shapes already established in a peer's archive — the authority decision may already be made and the bump is unilateral. Skipping the archive read produces inflated complexity estimates and unnecessary PM escalations.

## Domain Language

Read `CONTEXT.md` if present at the project root; if absent, proceed silently — do not flag, suggest, or scaffold. Use canonical terms throughout the plan — and for any term on the `_Avoid_:` lists, substitute the canonical term silently. If the plan introduces a new domain term that will recur across sessions, append it to `CONTEXT.md` as part of the plan-writing pass.

## Codebase Research (before file mapping)

<!-- BEGIN project-rag-preamble (synced from snippets/project-rag-preamble.md) -->

**Code lookup: project-rag first.** Whenever project-rag's CLI, MCP tools or registry entry is present it is the primary path: engine facts and symbol questions (definitions, callers, members) go to its tools before Grep/Glob; Grep is for literal text. Grep/Read stays available (never a prohibition); a project-rag shortfall is reported to project-rag as a gap, not silently routed around.

First action, when `mcp__project-rag__*` tools are present (they arrive deferred): `ToolSearch("select:mcp__project-rag__project_staleness_check,mcp__project-rag__project_symbol_brief,mcp__project_rag__project_lsp_definition,mcp__project-rag__project_lsp_hover,mcp__project-rag__project_code_outline,mcp__project-rag__project_symbol,mcp__project-rag__project_rag_instructions")`; on Agy (no `ToolSearch`), when `# project-rag` appears under `<mcp_servers>`, read `<appDataDir>/mcp/project-rag/<tool>.json` and invoke via `call_mcp_tool(ServerName="project-rag", ToolName="<tool>", Arguments={...})`.
Then `project_staleness_check(repo=<repos.* key>)`.
Pass `repo=<repos.* key>` on every project-rag call; its key is a `repos.` row of `machine-local keys`. An answer from the wrong repo is a miss.
Shape -> tool: symbol `project_symbol_brief(symbol_name=X, lsp=true)` first; type/location `project_lsp_definition`/`project_lsp_hover(file=, line=, name=)`; a file's symbols `project_code_outline(file=)`; exact-name identity `project_symbol(symbol_name=X)`; else `project_rag_instructions`.
Bodies and members: load `project_symbol_source` by name; a `project_symbol` stub is not "corpus can't answer".
**Enumeration is not a lookup.** "What exists?" (target list, file set, coverage count, "is X covered?") is answered by walking the filesystem, never by an index; use project-rag to understand what the walk found.
If a project-rag call errors, retry it once; retry a substring timeout by exact name.
A miss after the retry never ends your task: the failed call counts as an attempt; use Grep/Read scoped to named paths, carry on, and report the call, its output and the fallback to project-rag as a gap. The engine alone aborts a run. No project-rag CLI, MCP or registry entry at all: Grep/Read.
Executors only: an executor working from a plan's cited facts needs no fresh lookup; a new fact it needs and cannot get stops that row only.
**Every grep is scoped**: `git grep` or the Grep tool on named paths in your own repo; never search recursively from a repo root, `..`, a sibling checkout or a drive (`A-RECURSIVE-GREP-FROM-A-REPO-ROOT-STALLS-THE-BOX`). A search constraint in your brief or `em_context` binds you, even when project-rag is down.
Friction: memo `project-rag-em` / `gh issue create -R dbc-oduffy/project-rag`.
<!-- END project-rag-preamble -->

Before defining the file structure, check what's already been documented about the relevant systems. Read these:

1. `docs/architecture/systems-index.md` → relevant system pages in `docs/architecture/systems/`
2. `docs/wiki/DIRECTORY_GUIDE.md` → relevant wiki guides in `docs/wiki/`
3. `.claude/repomap.md` (or task-scoped variant)

**Two tiers.** Below L, all three reads are soft: read what exists and skip silently what doesn't. At L and above (`estimate.tshirt` on the sizing object the plan's `sizing_object:` frontmatter cites), item 1 is a discharged consult, recorded in the plan's `atlas_consult` object: `pages` (each page's `path` and `last_attested`) and a `finding` stating what the consult changed about the plan, including "nothing, because …". When no page matches, record `pages: []` plus a finding. The consult is advisory. A page whose `last_attested` is more than 30 days old is STALE and is named in the finding. roadmap-planning records the same consult under `### Atlas consult` in `OVERVIEW.md`. Items 2 and 3 stay soft at every size.

This gives you the structural context to make informed file-mapping decisions without redundant grep discovery. Use Glob/Grep after this to fill specific gaps — exact line numbers, recent additions not yet in the atlas, etc.

**Substrate-verification at plan time.** Verify substrate facts (file paths, framework names, helper APIs, line numbers) via `ls`/`grep` while authoring — not at completion. Two minutes of disk verification prevents the substrate-fact errors reviewers will catch on R1.

**Reviewer pre-resolved substrate values need executor `ls` confirmation.** A reviewer citing a `@import` path as authority for a manifest `functional_probe.path` field is hypothesis based on indirect evidence — the `@import` is the local-install path; the manifest's path field is schema-defined as repo-source path. Reviewer pre-resolution is never authoritative on schema-distinct fields. Pre-resolution of any path-typed field requires an executor `ls` confirmation step in the plan.

**A reviewer-named architectural seam is substrate to verify, not a literal mechanism to execute.** When a reviewer names a seam ("route through the `run_consumers()` gate", "this belongs on the host envelope") the plan author treats it as a *pointer to substrate to grep*, not a verbatim API to wire. The reviewer named the seam from their reading, not from disk; the actual symbol, signature, or registration shape at that seam must be confirmed by grep before the plan body cites it. Transcribing a reviewer's seam-name as if it were the literal callable is the same fabrication class as citing an unverified field.

**Periodic baselines drift — instruct read-current-and-increment, not match-spec.** When a stub names a count, version, or baseline ("bump from 55 to 56"), absolute values rot between enrichment and execution. Phrase as "read current value and increment" so the math survives the gap.

**Plunge vs. plan split by substrate certainty, not appetite.** Verified-on-disk parts of a workstream may plunge directly to execution. Parts that depend on foreign-repo substrate (paths, APIs, schema fields in a sibling repo you haven't grepped) require a plan with an explicit verification step before execution dispatch. Certainty is the gate, not effort estimate.

**Satisfy schema constraints by construction before relaxing.** When a closed-enum schema gate appears to block a new entity type, ask "can the producer satisfy the constraint?" before "should we relax the constraint?" Relaxation carries cross-consumer blast radius; satisfaction by construction is local and reversible. Document the construction path in the plan before entertaining schema changes.

- Scaffolded config files (templates the plan instructs an executor to write) must self-disclose which fields they actually support — silent ignoring of unrecognized fields breeds downstream debugging cost. Plans citing config templates should require the template carry a `# Supported fields:` comment listing the keys.
- Plans extending an existing pipeline (e.g. adding a new wave to /distill, a new phase to /update-docs) MUST grep the pipeline's existing scratch-path conventions before declaring output paths — silent collision with sibling waves' scratch namespaces breaks parallel safety.

**Doctrine constants claiming an empirical basis MUST cite the dated incident — un-cited "observed threshold" numbers are folklore.** When a plan (or a doctrine/wiki rule the plan introduces) states a numeric constant as if measured — a concurrency cap, a timeout, an RSS ceiling, a "we've seen N crash" threshold — it must carry the dated incident that produced the number. An un-cited "observed threshold" reads as empirical to every downstream EM and makes them over-comply with a number nobody actually measured. The 2026-05-30 case: a 6–8 concurrent-executor cap circulated as an observed crash threshold with no recorded crash behind it. Rule: every doctrine constant is either (a) cited to a dated incident/measurement, or (b) flagged explicitly as a heuristic default ("heuristic, not measured") — never bare.

**TEMPLATE blocks with substrate-divergent specifics are worse than no TEMPLATE.** Concrete assertions in TEMPLATE blocks (file paths, version strings, flag names, count thresholds) must be substrate-checked at plan-time, or stripped to truly skeletal pseudocode. A TEMPLATE that carries specific values not verified on disk becomes a fabrication vector — executors treat TEMPLATE content as authoritative. Pre-review audit: walk every concrete value in a TEMPLATE block and confirm it against `ls`/grep, or replace with a `<placeholder>` that forces the executor to resolve it.

**OS-primitive constraints are brief-altitude substrate, not executor-time discovery.** Any executor brief whose action verb depends on an OS primitive (kernel cap, signal, ioctl, syscall, Win32 Job Object limit) must cite the primitive's authoritative behavior — a one-line doc quote + URL or man-page section — *before* the action step. Pushing that confirmation down to executor-time spreads architecture decisions across executor sessions where they don't belong, and the brief-bloat that hides the bad assumption is itself a violation of the small-remit-and-many HARD RULE: if the brief crosses 5–10 minutes or 3 step-changes of altitude, split before dispatch. The 2026-06-09 case: a brief told an executor to enforce a 2.5 GiB RSS cap via Windows `JOB_OBJECT_LIMIT_PROCESS_MEMORY` — but that primitive enforces on commit-VA only by design (`BasicLimitInformation.ProcessMemoryLimit` is checked against `PrivateUsage`; `JOB_OBJECT_LIMIT_WORKINGSET` is a trim hint, not a kill primitive). The executor discovered the constraint empirically and self-rearchitected to a layered design — the right answer, produced by executor-altitude problem-solving instead of brief-altitude design.

**CI-step-shape borrowing requires an asymmetry audit before copying the step.** When a plan borrows a CI step shape from a reference implementation (another repo, a peer plan, an existing workflow), first audit whether the reference's "missing resource" is symmetric in failure-mode load-bearing with your target. A CI step that is *optional infra* in the reference (the build still passes if the resource is missing; the step is a best-effort enrichment) is NOT the same shape as a step that is *load-bearing substrate* in your target (a missing resource means the produced artifact is wrong or absent). Copying the optional-infra step shape into a load-bearing-substrate context ships a CI step that passes green while the substrate is silently broken. Before borrowing a step shape, answer: "if the resource this step depends on is absent, does the reference build pass? Does MY build need to pass in that case?" If the answers diverge, the shapes are not symmetric — write the step to fail-loud on absence rather than borrowing the reference's silent-skip.

**Protocol-tier semantics are contracts, not defaults — look for the recommendation/nag pattern instead.** Before approving a plan that "changes the default" on a stringly-typed dispatch slot, grep the resolver to see whether it has multi-tier resolution (exact-match + umbrella/glob/group). If yes, the proposed "default change" is almost certainly a protocol-tier reshape disguised as a refactor: consumers depend on protocol-tier resolution being stable across versions, and flipping what an umbrella token resolves to is a breaking contract change. The cleaner fix is usually to keep the protocol meaning intact and *recommend* the canonical narrow form at the call site — moving the consumer's call site (their problem, with a clear migration path) rather than the protocol meaning (everyone's problem, silently). Grep the codebase for an existing accept-with-nag analog before approving the default flip. Case: a plan proposed defaulting `source="unreal"` to one band, with explicit opt-in for the umbrella fan-out; the resolver (`_resolve_band_for_source`) was a documented protocol contract resolving `"unreal"` to every band whose `applicable_kinds` contained `"unreal"`, and a sibling resolver (`_resolve_engine_token`) already shipped the accept-with-nag pattern the cleaner fix re-used.

## Negative-Search Before Drafting

Relocated to `plan-deviation-reconciliation.md` § Negative-Search Before Drafting (no-fabrication branch, the five-step prohibition search, reversal-verb hint, and the plan-write grep rules).

## Fix-locus discrimination

Relocated to `plan-deviation-reconciliation.md` § Fix-locus discrimination (green/red locus test, worked example, protocol-tier and mirror-X rules).

## File Structure

Before defining tasks, map out which files will be created or modified and what each is responsible for:

- Design units with clear boundaries and well-defined interfaces
- Prefer smaller, focused files over large ones doing too much
- Files that change together should live together — split by responsibility, not technical layer
- In existing codebases, follow established patterns; include splits for unwieldy files when reasonable

This structure informs task decomposition — each task should produce self-contained changes.

**Factor shared interfaces into their own chunk.** (A *chunk* here = one executor-sized unit of work — see § Bite-Sized Task Granularity below.) When several chunks will consume a *new* shared surface — a helper, a kwarg, a schema field, an envelope extension — do NOT bundle that surface into one consumer chunk alongside its other work. Welding the shared API to one consumer makes the parallelism invisible: every *other* consumer now appears to depend on the whole fat chunk, when it actually depends only on the interface. Draw the shared surface as its own minimal chunk (`C0`) and pin its interface. The consumers then fan out against it — concurrently by default (the producer runs in the same wave; verification concentrates at merge), or after `C0` lands as a predecessor wave when the interface can't be confidently pinned. See `dispatching-parallel-agents.md` § Dispatch-Gate Taxonomy (Author vs. verify) for the default/fallback call.

This is the **plan-time twin** of the dispatch-time "promote shared-API to a predecessor wave" rule (`dispatching-parallel-agents.md` § Shared-API Gap). That promotion is only *drawable* if the plan didn't already bury the interface inside a consumer — by dispatch time, the fat chunk has already collapsed the fan-out. Catch it here, at chunk-drawing time.

**Test:** if extracting one chunk's shared-surface work would unblock *two or more* other chunks to run concurrently, that surface belongs in its own chunk. Empirically (self): `C1` was drawn as "extract `host_probes` + rewire one consumer + add the kwarg + land the regression net" — the shared interface (`host_probes` + kwarg) welded to one consumer (the rewire). Every other consumer then read as "depends on C1" wholesale; the trivial `C0`-then-fan-out shape was never surfaced.

**A chunk's `writes:` list is a concurrency declaration, not bookkeeping.** The wave-builder derives write-overlap serialization directly from each chunk's declared `writes:` — an undercounted list is a latent concurrency hazard, not a tidiness gap. A chunk whose `writes:` omitted a file it actually had to edit to satisfy its own acceptance criteria is understating its own write surface, and the wave-builder has no way to know the surface is wider than declared; the miss is caught only when a companion test happens to enumerate the real surface, so declare the full write set at authoring time whenever such a test exists. Treat an executor's discovered need to touch an undeclared file as a spine defect to report back to the EM, not a scope call the executor makes quietly and folds in — a silent expansion is exactly the case the wave-builder cannot see.

## Bite-Sized Task Granularity

**Each step is one action (2-5 minutes):**

- "Write the failing test" - step
- "Run it to make sure it fails" - step
- "Implement the minimal code to make the test pass" - step
- "Run the tests and make sure they pass" - step
- "Commit" - step

**Additive-before-destructive ordering.** When chunks are file-independent and one is purely additive while another removes existing code, land the additive chunk first. The destructive chunk's regression window shrinks because the additive piece is already in the codebase — reviewers and tests can verify behavior before removal, not after.

- Order chunks additive-before-destructive — scaffolding/new-symbol chunks land before delete-old-symbol chunks. A destructive chunk that lands before its replacement is staged risks a broken intermediate state on rollback.

**14-minute single-executor run signals under-decomposition.** When an executor's observed wall-clock time approaches or exceeds 14 minutes, that is a structural signal — the chunk spans multiple distinct surfaces or concerns and should have been split further. The target per-executor budget is ~5–10 minutes on ONE coherent surface (15-minute hard ceiling). If a plan chunk would exceed this in practice: split before dispatch, not after the executor stalls. A same-rule deterministic transform over N files is the exception: it is one row sized by its script, not split for wall-clock (`A-SAME-RULE-TRANSFORM-OVER-N-FILES-IS-ONE-ROW`). Empirical: a 14-min run welding indexing + fixture authoring + CLI wiring into one chunk cut down to an 8-minute longest executor once each surface was split out separately. Companion to `coordinator/docs/wiki/dispatching-parallel-agents.md` § Sonnet Chunk-Sizing Is a Correctness Constraint, Not Just an Efficiency One ("small-remit-and-many beats large-remit-and-one, every time" — "~5–10 min on one coherent surface, 15 min ceiling"; "never hand a single agent a multi-change remit that will hit compaction mid-work and grind").

**Sizing from inside an investigation under-counts execution scope 2-3x.** Scope numbers derived from inside a spike systematically under-count the executor's cost. Apply 2× to any spike-derived scope estimate, or dispatch a scope-scout before writing the plan.

**Scaffolded config files must self-disclose their supported subset.** A scaffolded config in a familiar format (`.gitignore`-shaped, JSON-schema-like, INI) must declare which subset of the format is actually honored in a header comment — OR the plan must instruct the executor to implement the full format. Catch at plan-time by walking the proposed default body through the matcher implementation. (Surfaced by `/percolate`'s `.percolate-ignore` shipping `**/scratch/` as dead code — the bash `[[ ]]` matcher didn't handle `**/`.)

## Test Surface

**A chunk's named test surface must be Tier T — path-scoped to the files/dirs that chunk itself authors or touches.** The tier ladder (Tier T / Tier F / Tier U) is canon in `coordinator/skills/validate/SKILL.md` § "Tier classification is by shape, not by config key" — this section cites that ladder, it does not restate it. Naming the repo's fast tier (Tier F) or full suite (Tier U) as a chunk's test surface is malformed **at plan-write time**, for the identical reason `coordinator/skills/execute-plan/SKILL.md` (line ~209) calls a dispatch brief naming either "malformed, full stop": authoring it into the plan body doesn't avoid that deny, it just defers it to dispatch — after the plan has already cleared `coordinator:review` and been PM-ratified on the strength of a test-surface row that was never enforceable as written.

Global or cadence-scoped verification (Tier F/Tier U) still has a legitimate home — it is just never a chunk's test surface and never a plan deliverable. It is **EM-owned, at the wave boundary or the cadence gate**: `execute-plan/SKILL.md` (line ~209) specifies that mechanism (the EM runs the global/registry check itself, once, after a wave's chunks land Tier-T-green, under a live test-invocation grant). A plan should rely on that mechanism existing, not re-author it into a chunk brief.

**The rule holds at every altitude a plan states a criterion, not only at the chunk's test-surface row.** `coordinator/templates/plans/plan.md.tmpl` § `## Exit criteria — verification` is the scaffold SSOT for this rule's full enumerated text — read it there rather than here; this page states only the plan-altitude framing above and does not restate the enumeration, to keep one home for the rule's prose.
<!-- Review: overengineering-reviewer (Finding 4) — a full-prose restatement here duplicates plan.md.tmpl's enumerated list and drifts from it. This page cites the template instead; plan.md.tmpl is the sole full-text home. -->

**Worked example.** One plan's chunk row named, among its deliverables, "run full suite green" — a Tier-U instruction baked into the chunk brief itself. That's the anti-pattern this section exists to catch: it reads fine at plan-review time and only surfaces as malformed once execute-plan tries to dispatch it. A corrected row would instead name the chunk's own scoped test file — the file the chunk itself writes, run at Tier T — as the test surface, with the full-suite run dropped from the chunk entirely; if a global check is warranted it belongs to the EM's wave-boundary verification, not the chunk's write-files or deliverables list. That plan's dispatch-ledger row went uncorrected on disk for a time — a live specimen of the anti-pattern this section exists to catch.

**What is mechanically enforced, and what is not.** `hooks/scripts/nudge-plan-test-surface-tier.py` advises at plan-write time, but only on suite-shaped **commands** in imperative position — it delegates to the shared engine-plane suite-invocation classifier, which reads commands, not English. The worked example above (`run full suite green`) yields zero classifier hits: it is prose, so the hook stays silent on the very row that motivated this section. That is a deliberate coverage boundary, not a defect to route around by bolting prose-matching onto the hook — matching English in a corpus this dense with quoted commands and negated examples buys false positives faster than it buys catches. The prose form is caught by plan review. **The hook's silence is not evidence the rule is satisfied.**

## Substrate-drift mid-execution = Branch D plan amendment, NOT executor-scope expansion

When mid-execution drift blocks an executor (the substrate on disk differs from plan assumptions), the right path is Branch D plan amendment — not telling the executor to work around it. Scope-expanding the executor bypasses the doctrinal lenses (the Staff Engineer review, prior-art-checker, coverage-checker). Apply: when an executor surfaces `BLOCKED: substrate-drift`, stop the executor, invoke Branch D of `coordinator:plan` with the drift description, and re-plan before re-dispatching.

## Heading-Anchor Discipline

**Use ASCII (`:`/single `-`) in headings intended to be linked — Unicode dashes (em-dash `—`, en-dash `–`) in heading text cause silent slug-rot in cross-doc links.** Markdown parsers strip or percent-encode Unicode punctuation when generating fragment IDs; a link authored against the raw heading text silently resolves to nothing after the first renderer normalizes the slug. Apply: before writing a heading you expect to cross-link, check that it contains only ASCII characters in the fragment-forming region. If an em-dash is desirable in prose, rewrite the heading to use a colon or a plain hyphen instead (e.g. `## Schema Bump — Backstop Rule` → `## Schema-Bump Backstop Rule`).

**Chunk-index sidecar contract, not yet wired to an emitter.** A downstream renderer needing to
jump to a chunk by id has a contract to build against: a sidecar `docs/plans/<slug>.chunk-index.json`
mapping `{chunk_id: {heading, line_start, line_end}}` per `### C<n> — <title>` heading, in document
order. Its emission point is `scaffold-plan`'s write-time commit, in the control-plane, and has not
landed. Until it does, do not hand-roll the sidecar — treat chunk-id jump-to as heading-anchor-only
and cite this paragraph when the emitter work is picked up.

## Plan Document Header

**Every plan MUST start with this header:**

```markdown
---
prime_exit_criterion:
  statement: >-
    One falsifiable sentence naming what is true of the TREE when this plan has
    delivered — outcome-shaped, never a paraphrase of the task list.
  derived_from: state/sizings/<file>.yaml (or <goal_id>#kr-N) — a LINK, not a self-declaration
  falsifier:
    how: The probe run against baseline_ref, and re-run against HEAD at close-out.
    baseline_ref: <full 40-char commit SHA> — the commit the baseline run was taken at, never a branch name or "HEAD"
    baseline_output: What the probe returned at baseline_ref — MUST be red (§ Prime Exit Criterion below).
    expected_when_true: What the probe returns once the criterion is TRUE.
---

# [Feature Name] Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use /execute-plan to implement this plan task-by-task.

**Status:** Pending review

**Scope mode:** [prototype | production-patch | feature | architecture | spike]

**Architecture:** [2-3 sentences about approach]

**Tech Stack:** [Key technologies/libraries]

## Prime Exit Criterion

[One falsifiable sentence naming what is true of the tree when this plan has delivered.]

## Wiring table (frontmatter key)

DELIVERY-MEANS-IT-RAN-END-TO-END: a plan with a runtime seam declares `wiring:`, a flat list of parts: `id`, `status`
(wired, not_built, blocked or off_route), and when wired `built_path` and `runs_evidence`
(`{path, sha, dirty}` at the delivered commit on a clean tree). `blocked_on`, `off_route_reason` (required when off_route),
`consumes`, `consumes_external` and `produces` are optional keys; every `produces` names its consumer and every `consumes` is fed by a `produces`.
The delivering row's `acceptance:` carries the LIVE-PATH RUN: the command through the live entry point, on the installed build; a plan without a consumer or that command is refused.

## Non-Goals

- [Explicitly out of scope — heads off mid-stream scope creep]

---
```

**Why these fields are required:**

- **Scope mode** routes review depth and the evidence bar. Reviewers and `/merging-to-main` read it.
- **Acceptance criteria** are what reviewers check against and what the ship verdict scores. Without them, "done" reduces to "the agent says it implemented it." A criterion that must be discharged is a spine row (see § Machine-Parseable Task Spine below); everything else is carried by the prime exit criterion and its falsifier (see § Prime Exit Criterion below).
- **Non-goals** are the most-skipped field and the single highest source of scope drift. Spend 30 seconds on them.
- **Prime exit criterion** is the one thing this replaces "AC-by-AC discharge" as evidence for: see § Prime Exit Criterion below.

The `Status:` field is **EM-owned** and is part of the write-ahead protocol — it gets updated at every phase transition (review, enrichment, execution) so that crashed sessions leave unambiguous state. This is unchanged.

**A plan is authored `draft` and never hand-advanced past it.** The author writes `status: draft` once, at scaffold, and stops — every later rung (`reviewed`, `approved`, `executing`, `landed`, `implemented`) is produced by a ceremony-fired op, never a plan-writing step. See `docs/wiki/coordinator-tripwires/plan-status-ladder.md` for the full rung table and producers; do not add a status-advancing step to a plan or skill on the strength of this section.

**Per-chunk executor in-flight state** lives in a dedicated sidecar at `tasks/<plan-slug>/flight/<chunk-id>.md`, not in the plan body. The EM creates the sidecar at dispatch time; the executor updates it. The plan body is mechanically immutable to executors — a PreToolUse tripwire fires closed on any subagent Edit/Write to `docs/plans/**/*.md`. Do NOT stamp `**Status:**` into a plan section; write to the sidecar instead.

**Disambiguation:** "Plan-body `**Status:**` is EM-owned phase state. Sidecar frontmatter `status:` is executor-owned lifecycle state. These are distinct fields; do not cross-reference."

**Cross-references:** `agents/executor.md § Flight-Recorder Sidecar`, `ARCHITECTURE.md § The Write-Ahead Status Protocol`.

**Do not author a `## Deviations` audit table.** Forecast-vs-shipped reconciliation happens entirely via `(was: <plan-forecast>)` ALLOWLIST annotations in the Decisions Made / API Contracts sections (the load-bearing surface for `/distill` Phase 1 `[SUPERSEDED]` classification). `/workstream-complete`'s `plan-vs-reality-reconcile` judgment point corrects ALLOWLIST sections in place. A plan carrying a `## Deviations` table is handled by `/distill`, which drops it as `[EPHEMERAL]`.

**A revised plan chunk body is a palimpsest: status markers govern, position does not.** A chunk body that has accumulated several stratified, honestly-labelled revisions can end up with its live decision sitting in the middle of the block rather than at the end — an executor reading top-to-bottom picked a block explicitly marked `SUPERSEDED` and produced competent reasoning from a refuted premise, which then had to be discarded and re-run. Status markers (`SUPERSEDED`, `CURRENT`, etc.) are local claims about one block; recency is a global fact about the document, and reading position is the only ordering signal a plain document actually gives — it lies the moment a revision is inserted anywhere but the end. **Once a chunk body has been revised more than twice, hoist the live decision to the top and demote every retained block below an explicit boundary** (e.g. a `--- superseded below ---` marker), rather than trusting a reader to weigh markers correctly against position.

## Prime Exit Criterion

Every plan states, in `prime_exit_criterion.statement`, the one falsifiable claim about the TREE
that the plan exists to make true — not a description of the work, an outcome the tree will
exhibit once the work has landed.

- **It is a falsifiable claim about the TREE, using the goal plane's own outcome/output test.**
  `statement` passes `goal.schema.json`'s `key_results[].kind` test verbatim — `outcome` (a
  measurable change in behaviour or state) vs `output` (a deliverable/artifact produced) — never a
  parallel phrasing invented for this field.
- **Provenance is a LINK, not a self-declaration.** `derived_from` points at the sizing object this
  plan was routed from (`state/sizings/<id>.yaml`) or a key result it serves, as
  `<goal_id>#kr-<kr-id>` (goal `id` + `key_results[].id`, never an array index) — something a
  reader can open and compare against `statement`. **The link must RESOLVE — a `derived_from`
  naming a sizing object or KR that does not exist is a refusal, not a formatting slip.** The
  schema constrains the string's shape only; a dangling link is indistinguishable from a good one
  at parse time, and its failure mode is a false green. A missing link obliges one PM confirmation
  question, never concocted provenance. Linking is a pointer, not a merge: never mandatory (most
  plans serve no KR), never a falsifier retrofit onto the KR, and one KR may span several plans.
  **`derived_from` takes the bare path or reference and nothing else** — its pattern is anchored, so
  a trailing parenthetical saying which size the review finalised, or why the scout's file was not
  used, fails the write outright. That rationale is worth recording; record it as a YAML comment on
  the line above, where the field's own grammar cannot reject it.
- **The baseline falsifier is run BEFORE the task spine is authored, and MUST come out red.** A
  baseline that passes is itself a stop: the prime exit criterion is mis-stated, the work is
  already done, or the falsifier does not measure the criterion. All three are worth catching at
  plan time, never discovered at close-out.
- **Spine-row discharge is evidence about clauses, never about the prime exit criterion.** A
  criterion that must be discharged is a task-spine row (§ Machine-Parseable Task Spine above) and
  verifies one operative claim; only the falsifier's re-run against `HEAD` at close-out speaks to
  whether the plan did the thing it was named for.
- **The falsifier states its own pass condition; close-out judges against it, not against
  `baseline_output`.** `falsifier.expected_when_true` names what `how` yields when the criterion is
  TRUE. `exit_criterion_met.falsifier_verdict` (`pass`/`fail`) records whether the re-run matches
  it, and the gate refuses the stamp unless it does. A changed-but-not-matching output is still
  false, differently — mere non-inertness cannot prove the criterion; an unchanged output already
  fails the same check, so it needs no rule of its own.

**Preflight asks a sufficiency question too, not just a shape one.** Even a well-formed prime exit
criterion with a red baseline can be sized wrong: a spine every chunk of which executes perfectly
may still not close the distance from baseline to target. Plan preflight's Check 4 estimates that
distance in the falsifier's own units and returns `sufficient` / `insufficient` / `cannot-tell` —
`insufficient` and `cannot-tell` route the plan back through `plan⇄sizing` rather than passing as a
noted finding. This is distinct from divergence (a spine that executes cleanly but never moves the
falsifier at all); sufficiency is the right-direction-wrong-size failure, divergence is the
right-size-wrong-direction one. Expect the question at preflight, not just at close-out.

**What this replaces.** The falsifier IS the plan's primary acceptance criterion: an EM who writes
a prime exit criterion and accepts a falsifier's red baseline has *done* the acceptance-criteria
work, in a form that cannot be vacuously true, instead of writing prose criteria and discovering at
close-out that they were satisfiable by inert code. A criterion that must be discharged is a
task-spine row and inherits the spine's five-value `disposition` vocabulary and the close-out gate;
everything else the plan asserts is carried by the prime exit criterion and its falsifier delta —
there is no third row family for either to fall back on.

**`falsifier.how` is legitimately multi-leg.** A plan can hold several acceptance facts under one
prime exit criterion; `falsifier.how` is not restricted to a single probe. Give each fact its own
leg in the same script and let `expected_when_true` state the combined pass condition. Worked
specimen: this section's own retirement plan ran a three-leg falsifier — leg 1 probed a fresh
scaffold's output for the retired heading, leg 2 grepped this file for the retired teaching, leg 3
grepped the plan-route corpus for the retired teaching — as one `falsifier.how`, not three plans or
a checklist. Every acceptance fact a plan holds must be a leg of that single falsifier or a spine
row with a real disposition; a fact that is neither is a fact the plan is not actually asserting.
This is the axis on which the retired AC table was not useless — an author with several acceptance
facts reaches for the falsifier's multiple legs, not a new checklist.

**A plan whose `derived_from` names a KR emits a KR-suggestion at close-out, into the existing
plane — not a new one.** When `exit_criterion_met.asserted` is set on a plan whose
`prime_exit_criterion.derived_from` is a `<goal_id>#kr-<kr-id>` reference, the EM writes one
`state/kr-suggestions/<date>-<slug>.yaml` record (`kr-suggestion.schema.json`) rather than editing
the goal artifact directly — that write stays the confirming human's, per the
never-auto-apply invariant. Use the schema's own fields, nothing invented: `provenance`
(`producing_system`, `source_ref` = the close-out sha, `recorded_at`) carries the plan's own
promoted-test path in `source_ref`; `rationale` is prose for the confirming human, never raw
falsifier output; `expected_current_status` records the KR status the EM believed live, so a stale
suggestion is detectable; `from_repo` names the originating repo when the plan is here but the KR
lives in a sibling. No plan is required to serve a KR, and this never gates close-out.

**What the instrument may observe — the measured failure tells behind the rule.** The plan-route
corpus states the rules (`coordinator/skills/plan/residue/plan-corpus.md`, Branch C): the
falsifier observes artifact state, never process residue; a criterion not observable in artifact
state is the wrong criterion and never earns a chunk to make it observable; a ratified absence is
observed as an absence. The evidence, measured 2026-09-02 on one plan:

- **Process residue scores the bookkeeping as the work.** A falsifier grepping commit subjects
  needed a five-entry denylist of bookkeeping subjects — without it every item read RESOLVED off
  the triage pass's own status-flip commits, the instrument scoring the act of recording as the
  act of doing.
- **A commit-subject criterion is often unsatisfiable as authored.** One chunk discharging four
  memos cannot fit four sixty-five-character basenames in a commit subject, so the criterion
  imposed a commit convention on nineteen chunks just to stay measurable.
- **An unobservable criterion recruits a chunk.** The same plan carried a spine row whose own body
  said its job was to give the disposition check something to find — the instrument authoring the
  work rather than measuring it, and it reads as diligence on every surface.
- **A presence assertion over a ratified absence never goes green.** Where the plan rules an
  artifact out of scope, a falsifier asserting presence reports that criterion unmet forever,
  correctly by its own logic and wrongly against the plan, and the pressure it creates is to build
  the thing to satisfy the instrument.

**What the silence cost.** Two Opus reviewers ruled oppositely on that instrument and neither was
wrong — one said sound in kind, broken in detail, fix and keep; the other said the instrument is
the defect, delete it and read the spine dispositions. The doctrine did not say, so both readings
were available and the plan paid a full review cycle plus a re-authoring pass.

**Reviewer altitude is binary: named Opus persona, or no review.** Plan review is an Opus-persona
judgment task (the Staff Engineer / the Game Dev Reviewer / the Director of Engineering / the Data Science Reviewer / the Front-End Reviewer / the UX Reviewer). `code-reviewer` is not one — it is the
Sonnet **diff** reviewer, scoped to weak tests, dead code, unclear naming, and
correctness/security on a frozen diff. The fork: plan merits review → named persona; it does not →
skip review, implement, let `code-reviewer` catch the diff. The M rung still gets a named-persona
review. The light terminal is an instance of "no review", not a third reviewer tier — the fork
stays two-valued.

### Register claims (register-bearing sizings)

A plan whose sizing, or whose seed's ancestor sizing, carries `requirement_register` declares
`register_claims: {sizing: <root register sizing>, rows: [...]}`, naming the sizing that holds
the root register. A row the plan cannot deliver is left unclaimed or ruled deferred on the
sizing — never silently omitted. The terminal commit refuses `implemented` while any row is
unclaimed, or any row this plan claims is not met and wired from its named surface.

## Gated Exit Criteria (Fleet Brightlines)

`gated_exit_criteria` is a top-level frontmatter list, sibling to `prime_exit_criterion`, that
discharges the fleet brightlines — `work-proportionate-to-question`, `multi-os-first-class`
(macOS/Windows/Linux), `no-single-machine-assumptions` (no hardcoded paths),
`work-vs-question-ratio`, and `right-not-merely-working` — as a machine-readable field on
the plan artifact the executor holds, not prose remembered from a doctrine page (the brightline
rule's prior sole home: `CLAUDE.md` and the global `~/.claude/CLAUDE.md` — not the similarly-named
review-partition brightline in `coordinator/skills/workstream-complete/SKILL.md`, an unrelated
rule that happens to share the word). Every plan scaffolds all five rows from
`coordinator/templates/plans/plan.md.tmpl`; do not delete a row because it seems inapplicable —
narrow its `statement` instead. `plan.schema.json` requires all five slugs to be present when
`gated_exit_criteria` is set, so this is schema-gated, not convention-only.

`work-vs-question-ratio` is narrower than `work-proportionate-to-question` by design: discharge it
by naming, per function, corpus-scale value, or durable artifact introduced, the bounded question
it answers. The two rows are per-unit versus whole: `work-proportionate-to-question` weighs the
delivered work as a whole against the size of the question, `work-vs-question-ratio` interrogates
each introduced unit on its own. One sentence discharging both is one row doing no work.

A doc-only plan has no vacuous exit here. "This plan adds zero executable code, so there is nothing
to justify" is not a discharge — the unit a documentation plan introduces is the *artifact*, and
artifact-count-to-question is precisely the imbalance this repo's plans are prone to. Enumerate the
sizing object, the plan, the decision record, the wiki page, the discharge marker, and answer each.
See `coordinator/docs/wiki/coordinator-tripwires/waste-is-gated-at-authoring-not-caught-at-review.md`.

**An evidence command is plan-scoped by construction.** Write it over the plan's own commits
(`git diff --stat <first>..<last> -- <paths>`), never over the worktree: a bare
`git diff --stat -- <paths>` run while a sibling plan is in flight reports that sibling's changes
and reads as a brightline violation the plan did not commit. The author cannot know which siblings
a concurrent wave will be running, so the scope belongs in the command.

`right-not-merely-working` gates code quality, never test-suite outcome. Discharge it by naming,
per surface delivered, the simpler or cheaper shape considered and rejected and why the delivered
one is right — not merely working. Portability stays `multi-os-first-class`'s row, never this
one's.

Each row is `{brightline, statement, met}`, plus an optional `evidence`:

- **`brightline`** is one of the fixed slugs scaffolded in the template — do not rename or add
  slugs ad hoc; a sixth brightline (or a reviewer-facing variant) gets its own plan chunk, not a
  freehand row here.
- **`statement`** is authored at plan-write time: what evidence at close-out would show this
  brightline held for THIS plan's delivered work — the same falsifiable-sentence discipline as
  `prime_exit_criterion.statement`, scoped to one brightline instead of the whole plan.
- **`met`** starts `false` and is flipped only by the session writing `exit_criterion_met`.
  Refusing the stamp on an unmet row is the house shape already: every `GOAL_REFUSAL_*` arm in
  the engine repo's `close_out_and_stamp` (`_evaluate_goal_falsifier_gate`,
  `_read_status_override`) refuses with a single escape — a *current*
  `status_override_by`/`_reason`/`_at` attestation bound to the plan-body hash. The doctrine repo's forward
  election for a per-brightline escape is that same trio, not a bespoke exemption key: the arm
  family already has one precedent for a per-criterion exemption
  (`prime_exit_criterion.falsifier_exemption`, honoured ahead of the override), and this repo is
  declining to extend it to `gated_exit_criteria`. **That arm is not built yet** —
  `close_out_and_stamp` contains no reference to `gated_exit_criteria` today, so an unmet row does
  not currently block the stamp; which sizes/created-dates a future arm covers is
  `close_out_and_stamp`'s to settle, not this doctrine's. Tracked via this plan's relay memo to
  the engine's EM and a `state/improvement-*/` entry, closed the day the arm ships.
- **`evidence`** is optional, written at close-out beside the `met` flip: what was actually
  observed that shows the `statement` held. `statement` is the plan-time question, `evidence` is
  the answer — never put proof text in `statement`, and never strip a recorded observation to get
  past the validator. Bounded at 1024 chars; over the bound means the observation is too wide,
  so narrow it to a count or a filtered line set. A `met: true` row with no `evidence` is valid —
  the flip is the gate, `evidence` is the receipt.

**`exit_criterion_met` takes no `evidence`-class key, and that is a ruling, not a gap.** Its
`falsifier_output` (raw observation), `falsifier_verdict` (its reading), `prose` (the EM's
sentence tying them to the criterion) and `reason` (a `false` assertion's remainder) already are
the close-out record. An invented `met_evidence` / `closeout_evidence` / `close_out_evidence` /
`close_out` key on it retags into those four — raw output to `falsifier_output`, narrative to
`prose`. Nor does any close-out key belong on `prime_exit_criterion`: that object is authored
before the work exists, so evidence written there has landed on the wrong half of a plan-time /
close-out pair. `gated_exit_criteria[].evidence` is not a precedent for either — that row had no
evidence field at all, those two objects have four between them.

**Deliberately NOT one repeated `prime_exit_criterion`-shaped object per brightline.** That forbids an
apparatus per row, never one optional string — which is why `evidence` is admitted and a
per-brightline falsifier object is not. A full
falsifier (`how`/`baseline_output`/`baseline_ref`/`expected_when_true`) per brightline is
per-item git-spawn amplification for a check that is almost always a direct read (grep for a
hardcoded path, check CI ran on three OSes) — `gated_exit_criteria` stays a light row,
`prime_exit_criterion.falsifier` stays the one-per-plan heavy instrument. **Deliberately NOT an
`## Acceptance Criteria` table row either** — that table is optional, reviewer-facing prose, never
mechanically gated (see the comment above the AC table in the template); a brightline that landed
there would be present but not gated, which is the exact failure mode this field exists to close.
See `coordinator/docs/wiki/coordinator-tripwires/brightlines-are-gated-not-remembered.md`.

## Standing rules

A rule every row executor obeys ("never run UBT without the EM's slot") goes in frontmatter
`standing_rules:`, never pasted into row bodies; emit injects each into every executor prompt.

## Machine-Parseable Task Spine

Relocated to `plan-coverage-checker.md` § Machine-Parseable Task Spine (the whole section: parser-locate rule, field table, § Both-Sides Deferral Argument, § Authoring for width, § Grouping Approvals, § Harvest routing, § Malformed-row disposition, § New Decision Records, § App Router Dynamic Segments).

## Full-Coverage Scoping — Default Is the Complete Problem Set

**Default plan scope is the complete problem set the PM named — not the slice that fits
one session.** A plan's job is to cover the problem; a session boundary is a scheduling
constraint on execution, not a scoping input on the plan body. Planning MAY legitimately
span multiple sessions — `/handoff-for-execution` mid-plan is **normal continuity**, not a
scoping failure and not evidence the plan was "too big." A plan that spans three
`/handoff-for-execution` cycles because the problem genuinely has that many chunks is a
correctly-scoped plan; a plan that quietly drops chunks 6-9 to fit inside one session is a
mis-scoped one, even though it "finished" faster.

**The anti-pattern this section names: partial-to-fit-one-session.** The tell is a plan
whose task list stops not because the problem is covered but because the session felt
long enough, or the EM wanted a clean single-session close. This produces the exact
failure `plan-coverage-checker` (C3) and the deferred-harvest CLI (C4a) exist to catch
downstream — but catching it at review/harvest time is strictly worse than not
introducing it at plan-authoring time. Scope the plan to the problem first; let session
boundaries fall out of chunk count, not the other way around.

**Deferral is a PM decision, never an EM self-service scope trim.** If a piece of the
complete problem set genuinely should not ship in this plan, it does not silently vanish
from the task list — it becomes a `disposition: spun_off`/`backlogged` row on the spine (see
§ Authoring the block above), and that cut is only legitimate once the PM has ratified it. On a
legacy plan the mechanized surface for spotting an unratified cut is `plan-coverage-checker`'s
deferral-flag check — a closed-disposition row with `pm_approved` false or absent is flagged.
That checker is **report-only**, on both the legacy and governed paths: it surfaces the gap to a
plan author at review time, it does not itself withhold authorization. On a governed plan the
actual gate is the `defer` grouping's `grouping_approvals` block (§ Grouping Approvals above) —
`status: approved` with a matching `pm_utterance` and a fresh membership digest — enforced by the
engine's frontmatter layer, not by an EM's own judgment that a cut was reasonable. See
`## Branch C — Compose the plan body` in `coordinator/skills/plan/SKILL.md` (the "soon = now" deferral row
and the YAGNI row) for the authoring-time version of this same discipline, and `## Branch A` in
the same skill for the triage-time scoping check this section extends.

**Complete means the brief's problem, not every artifact it could spawn.** ADR, lineage, and
docs chunks are not execution-wave rows — list them under a `## Distill pass` body heading
instead of the spine. An item there is not a spine row and not a cut, so it needs no PM
deferral-approval, but it is still tracked: a non-empty `## Distill pass` must be referenced
from the closing handoff or the `/workstream-complete` step, which is what hands its items to
`/distill`. An empty or absent `## Distill pass` owes nothing.

**Adoption note.** The machine-parseable spine (`## Machine-Parseable Task Spine` above)
is built for the executing EM's ease, not as process overhead bolted on top of planning —
one YAML block per plan, fields you'd be tracking in prose anyway, no new ceremony. Give
it a go on the next plan you write; the case is `## Why the Task Spine Pays Off — the
Design-as-Offers Case` below.

## Why the Task Spine Pays Off — the Design-as-Offers Case

Each row you write once is work you skip doing by hand:

- Several deferrals approve in one command (`plan-tasks-stamp`, `plan-tasks-resolve`; `planning/plan-tasks-mutate-cli.md`).
- The dispatch brief is emitted from your row.
- The orchestration script is generated from the plan, and digression paperwork lands as wiki material (`dispatching-parallel-agents/dispatch-sidecar-three-role-contract.md`).
- Review findings land as precise field edits.

## Task Structure

````markdown
### Task N: [Component Name]

**Files:**
- Create: `exact/path/to/file.py`
- Modify: `exact/path/to/existing.py:123-145`
- Test: `tests/exact/path/to/test.py`

**Step 1: Write the failing test**

```python
def test_specific_behavior():
    result = function(input)
    assert result == expected
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/path/test.py::test_name -v`
Expected: FAIL with "function not defined"

**Step 3: Write minimal implementation**

```python
def function(input):
    return expected
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/path/test.py::test_name -v`
Expected: PASS

**Step 5: Commit**

```bash
git add tests/path/test.py src/path/file.py
git commit -m "feat: add specific feature"
```
````

## Bypass-and-Trace Discipline

> See `coordinator/docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md` for the pre-dispatch confidence checklist.

When a plan targets a gated path (MCP verb, hook, build system, auth flow) and the first fix unblocks one gate but reveals a second, **the correct response is to trace the full path before claiming the fix is complete**, not to ship after clearing gate one.

**Principle:** bypass one gate, trace the full path. Fixes that target a single gate often reveal the next gate immediately downstream — stacked-gate diagnosis is empirically common in UE plugin pipelines, MCP auth flows, and coordinator hook chains.

**In plans:** when a task's acceptance criterion is "passes gate X," include an explicit verification step that walks the full downstream path (not just the gate being targeted). If gate X passes but gate Y blocks, the AC is not met.

**Measurement loop (P4):** if repeated fixes keep hitting the next gate, you're in a stacked-gate scenario. Shift the plan to "enumerate all gates in this path before writing any fixes" — one investigation pass at the start is cheaper than N sequential fix-and-reblock cycles.

## Digression Governance

> See `coordinator/snippets/em-operating-doctrine.md` § How to Plan and Hand Off for the plan-first doctrine this governs.

Digression from a proven path requires EM approval before the executor proceeds.

**Proven path:** a file:line cite or a verb with known input/output contract that the plan specifies as the canonical approach.

**Digression:** an executor chooses a different primitive sequence because the proven path hit an unexpected obstacle, or because the alternative "looks simpler."

**Protocol when a digression arises:**

1. **Name the proven path** — cite it by file:line or by verb + expected input/output signature.
2. **Describe the specific mismatch** — what exact input/output gap makes the proven path inapplicable here?
3. **Name the alternative** — describe the proposed alternative sequence explicitly (not just "a different approach").
4. **Get EM sign-off** before proceeding.

Silent digression — choosing the alternative without surfacing steps 1–3 — is a doctrine violation. The proven path is proven because it was tested; the alternative is unproven even if it looks equivalent.

**In plans:** for any step that relies on a canonical MCP verb or established pattern, include a "No fallback" clause (see § Hard Constraints (e)) so executors cannot silently digress under pressure.

## Spike Pass-Conditions Must Match the Wire Path

> See `coordinator/snippets/em-operating-doctrine.md` § How to Plan and Hand Off for the round-trip framing.

Spike acceptance criteria must target the actual wire path being verified — not a structural proxy that appears to prove the same thing.

**Failure shape:** spike AC is "registration succeeds." The executor verifies that the module is registered (a static lookup passes). But registration ≠ functional initialization — the registered module may still fail to initialize at runtime (missing deps, incorrect boot order, missing env bindings). The spike returns green on registration; the runtime surface returns broken.

**Rule:** for any spike whose goal is "does X work end-to-end," the pass-condition must exercise the runtime wire path, not just the structural registration. Ask: "could this AC pass even if the runtime path is completely broken?" If yes, the AC is measuring the wrong thing. The same question catches a second, filter-shaped instance of it: an AC phrased "only when", "accept a candidate when", or "is rejected unless" states a necessary condition over a candidate already in hand — it never says where candidates come from, so it is satisfiable by inert code that filters a pool the real runtime path never populates.

**Examples of weak ACs replaced with strong ones:**

| Weak (structural proxy) | Strong (wire path) |
|-------------------------|-------------------|
| "Module is registered in the plugin registry" | "Module successfully initializes: boot log shows INIT_OK line for this module" |
| "Build succeeds with the new include" | "Integration test exercises the new include path end-to-end: at least one functional call reaches the new code" |
| "Config key is present in settings.json" | "App reads the config key and applies it: observed behavior change matches the config value" |
| "Resolves a candidate ONLY WHEN its module equals the resolved source module AND its name equals the original imported name" (a predicate over a candidate pool already in hand) | "The candidate pool itself is built by original-imported-name lookup, not by alias-keyed lookup filtered afterward: an aliased import resolves to its true definition end-to-end" |

## Spike Verdicts on Temporal Properties Must State the Observation Window Against the Failure Timescale

**A spike's verdict is only as strong as its observation window — a window shorter than the failure's timescale yields a confidently-wrong "it persists" / "it's stable."** When a spike answers a temporal question (does this leak? does this drift? does the daemon stay up? does the value persist across N cycles?), a too-short window observes only the pre-failure régime and reports the wrong verdict with full confidence — the property "held" only because the spike stopped watching before it broke. At plan-write time, state the observation window AND its size explicitly, and justify it against the suspected failure timescale: a leak that manifests over hours is not disproven by a 5-minute watch; zero observed variance over a window narrower than the period is a false-null tell, not a clean result. Bind the spike's pass-condition to a window provably longer than the failure mode it's ruling out.

## Close-Out Chunks Cite Specs, Don't Re-Exercise Them

A close-out chunk's job is citation, not re-validation: name the spec, name the code paths, mark the AC verified-shipped-by-citation. Minutes of work.

**Anti-pattern:** riding the close-out on a sibling integration run and asserting the binding path fired. Looks rigorous; fragile by construction — hardware and topology drift make the path unreachable on the validation host even when the contract is correct (RAM cap doesn't bind on a CPU-bound host; `delta == 0` between baseline-at-`--jobs auto` and resume-at-`--jobs 1` fails on shard-count drift, not on a resume bug; a lock-reaper exercise needs an orphan-PID class that's its own engineering problem to stage).

**Rule:** if the contract was the Staff Engineer-reviewed (or equivalent) and shipped with tests at the time it landed, cite that. A separate validation run is justified only when the host *and* topology can reproduce the binding path cleanly. Don't bundle "validation that hardening still works" with "documentation that hardening shipped."

**Plan-time canary:** if a reviewer's earliest finding is "integration coverage by happenstance" or "close-outs ride on Chunk N's run as their only test," reshape, don't slice-size-patch. Field-cite (ws2-narrow-activation): the Staff Engineer flagged the shape; the EM patched. At execution: Target 2 hit hardware-ceiling drift; Targets 3+4 hit shard-topology drift. PM authorized consolidated spec-citation close-outs, recovering ~46 min.

## Shared-State Pre-Flight Gate

Before a plan changes the semantics of a shared symbol — a state enum, gameplay tag, public field, or exported function signature — include a reverse-reference scan in the plan: list every consumer found via grep, IDE rename-preview, or equivalent tool. Plans that mutate shared contracts without enumerating consumers are incomplete and risk silent breakage across subsystems with no obvious compile-time signal.

**Checklist:** For each shared symbol the plan mutates, add a subsection that names every file/component that reads or depends on it. If the scan is non-trivial, make it an explicit plan step, not an assumption.

**Rename-sweep enumeration must be case-insensitive.** A shared-symbol rename plan that greps case-sensitively for the old name misses occurrences that appear only capitalized (sentence-start prose, headings, title-cased identifiers, ALL-CAPS constants). Run the occurrence-enumeration grep case-insensitively (`grep -i` / `rg -i`) so capitalized-only references are in scope before the rename wave dispatches.

**Simultaneously-renamed symbols need an explicit cross-reference reconcile pass.** When a plan renames two or more symbols in the same wave and the symbols reference *each other*, the cross-references fall between the per-symbol chunks — chunk A renames symbol-1 but leaves symbol-1's mention of symbol-2 on the old spelling, and chunk B does the mirror. Add an explicit reconcile pass after the per-symbol chunks that greps each new name's occurrences for any sibling-symbol's OLD name. Per-symbol parallelism does not cover the seam between the symbols.

## Data Before Dispatch

Before writing a plan or dispatching agents on a debugging or fix task, identify and run the smallest diagnostic that exposes ground truth — a test runner, curl probe, `git show`, or single inspect call. Target: < 60 seconds. This is the cheapest step in any plan and prevents hours of hypothesis-driven agent rework.

**Framing rule:** Hypothesis-driven dispatch without diagnostic data is a stuck-detection trigger. If you find yourself writing a plan section that says "the cause is probably X," stop and run the diagnostic first. (example-repo T1.2, paired across writing-plans + systematic-debugging)

**Diagnose-then-design sequence.** Don't author architectural plans for unknown root causes. When the symptom is observed but the mechanism is unverified, the first plan is a diagnostic plan — not a mitigation/refactor plan. Architectural plans built on guessed-at root causes optimize the wrong surface and bury the actual fault under structural churn; the structural work then has to be unwound when the real mechanism surfaces. Sequence is diagnostic spike → mechanism identified → design plan. Skipping the diagnostic step because "we already know it's the X layer" is exactly the heuristic that produces wrong-locus mitigations.

## Substrate-Migration Sequencing

Relocated to `plan-coverage-checker.md` § Substrate-Migration Sequencing (layout-creation task before its producer, `depends_on` gate kinds, non-discriminating reviewer rationale, default-RETIRE).

## Cross-Module TU Move — Enumerate the Donor Module's Full Dep Set, Not the Headline Dep

**A translation unit moved across module boundaries carries its code but NOT its old module's link dependencies — audit the donor module's full dependency arrays before dispatch.** When a plan moves a `.cpp`/`.h` (or any TU) from module A to module B — UE `.Build.cs` `PublicDependencyModuleNames`/`PrivateDependencyModuleNames`, a CMake `target_link_libraries`, a Cargo dep table — the destination module does NOT inherit A's link deps. The headline dependency the TU obviously uses is insufficient: transitive *private* deps that A pulled in (and that the moved code relies on implicitly) don't propagate, and the move compiles-then-fails-to-link on a dep the plan never enumerated. At plan-write time, read the donor module's *entire* dependency array (not just the one dep the moved symbol names) and list every dep the destination must add.

## Precedent-Replication Plans Must Name the Novel Delta and Gate Exactly It

**"Replicates a proven precedent" can conceal the one novel seam — identify NOVEL-vs-precedent and gate exactly that delta.** A plan framed as "this is just like the existing X" lulls review into pattern-matching the precedent and waving the whole plan through — but the value (and the risk) is in the *one seam that differs* from the precedent. At plan-write time, split the plan explicitly into the precedent-replicated portion (cite the proven instance) and the NOVEL delta (the seam, contract, or behavior that has no precedent), and concentrate the acceptance gate on the novel delta — the replicated portion rides the precedent's existing coverage. A generalist diff reviewer earns its keep here *after* domain approval: the domain reviewer ratifies the precedent-match, the generalist catches what the precedent framing hid in the novel seam.

## Roadmap and Cross-Repo Plan Hazards

Relocated to `roadmap-numbering.md` § Roadmap and Cross-Repo Plan Hazards (audit-spike folding, cross-repo MOVE residual, stub input contract, copy-from-upstream, cross-plan amendment pointers).

## Deploy and publish rows are EM-owned

A row whose finish is a deploy or publish step that needs a committed SHA is EM-owned: author it with an EM owner, place it after the commit boundary that lands the SHA, and never dispatch it to an executor. Executors do not commit, so they cannot supply the SHA; the executor no-commit rule is unchanged, and the (n) carve-out below covers a row that must create a commit, not a deploy that consumes one. Tripwire: `A-DEPLOY-ROW-NEEDING-A-COMMITTED-SHA-IS-EM-OWNED`.

## Hard Constraints for Executor-Bound Plans

Relocated to `plan-deviation-reconciliation.md` § Hard Constraints for Executor-Bound Plans (sub-rules (a)-(p): file-scope constraints, read-only orchestrators, cross-plan conflict scan, tool resolution, no fallback escape hatches, concurrency-safe design, file-overlap analysis, stale dispatch decisions, baselines, PM redirect, no-TBD thresholds, `CLAUDE_HOME` pinning, frontmatter, seam contract, commit carve-out, verbatim parity, grep-AC).

## Anti-Literal-Tripwire Chunks Must Grep-and-Mark Scoped Docstrings In-Chunk

**A chunk that adds an anti-literal tripwire (a hook or validator that fires on a literal string appearing in a file) must grep every in-scope path for any docstring, comment, or test fixture that uses the literal as a teaching example — and mark each occurrence with a scoped exemption annotation in the SAME chunk, not at validation time.** Anti-literal tripwires fire on docstrings that say "do not write X" or tests that assert the string X appears for negative coverage; by the time the executor reaches the validation step, those false-positive fire sites are already present on disk and the tripwire blocks the merge. Finding and annotating them is the chunk author's obligation, not a follow-up task. At plan-write time, add an explicit sub-step: `grep -rn "<literal>" <scoped-paths> — mark each non-production hit with the tripwire's exemption comment`.

## Self-Modifying Infrastructure

Plans that modify hooks, validators, or other infra that runs against the plan's own artifacts must include a smoke-test step with synthetic input that exercises the modified code path BEFORE the modified hook fires on real session traffic. The plan body MUST cite the synthetic-input file path.

## Lessons Learned

**Default to subagent dispatch over a new RPC verb when *adding* internal operations.** When a plan proposes a new tool/verb/handler/CLI-job, ask first: can a subagent compose this from existing primitives via `execute_python_code` + `inspect` + extant MCP verbs? If yes, the plan should propose the dispatch path, not the new verb. The new verb earns its place only on (a) C++-only capability, (b) transactional state coupling that primitive composition cannot preserve, or (c) cross-call editor-state invisible in tool signatures. **Never default to dispatch over an existing verb without explicit retire-justification** — prior surface is the proven path.

Tag: `[universal]` — applies to any project_type using the coordinator pipeline.

## Doctrinal Contradiction — Surface as Open Question, Don't Pre-Resolve

When plan-body research surfaces a contradiction between two pieces of existing doctrine — the plan cites source A, prior-art-checker surfaces source B that conflicts — do **not** pre-resolve the contradiction inline. Surface it as an explicit §-numbered open question addressed to the reviewer: *"§Q-N: Source A says X; Source B says Y. Which doctrine prevails here?"* The reviewer reads both citations in context and rules; the plan author's job is to expose the tension, not dissolve it before anyone else can see it.

**Pre-resolving looks like:** asserting one doctrine wins without naming the other, or burying the conflict in a footnote the reviewer may skip. Either leaves the reviewer ratifying a choice they didn't see.

## Architecture-Survey Chunk-K Guard — Doc-Heavy Repos

The architecture-survey's chunk-K guard that detects "uncatalogued architecture" by counting recently-changed files overshoots on doc-heavy repos: `tasks/`, `docs/`, and `archive/` churn (lesson captures, plan edits, handoff updates) is not uncatalogued architecture. Before triggering the guard's escalation path, cut the emergent-drift candidate list against catalogued SOURCE directories only — exclude `tasks/`, `docs/`, `archive/`, and similar doc-tree paths. A guard that fires on lesson-capture churn produces false-positive escalations that crowd out real structural drift.

## Architecture-Audit Rotation — Formula Bias and Feature-Shaped Targets

**Rotation formula over-weights freshly-audited systems.** The open-P1 signal in the rotation formula inflates exactly the systems most recently reviewed — a just-audited system with open P1 findings scores high enough to re-target immediately, starving unreviewed systems of audit cycles. Decay the open-P1 weight for systems audited within N days (suggested: linear decay to 0 over 14 days) so the formula drives breadth rather than anchoring on the freshest finding cluster.

**Rotation targets can be feature-shaped, not just atlas-systems.** "Audit system X" is the natural unit, but a cross-cutting feature (authentication flow, error-handling sweep, multi-tenant isolation) that spans several atlas systems is equally valid as a rotation target. When a fresh atlas is available, the reviewer pre-reads it as pre-digestion before the audit session — this collapses the "what IS this system?" ramp-up and concentrates audit time on the architectural questions.

## Defer B.0 Doubt-Check Recommendations on a Peer-Doctrine Axis

The Branch B doubt-check in `coordinator:plan` can surface recommendations that depend on peer-doctrine substrate — a pattern or convention that lives in another repo's CLAUDE.md or wiki, not yet on disk in the current repo. When a B.0 doubt-check recommendation references peer-doctrine that hasn't been mirrored locally yet, **defer it** rather than pre-resolving against the peer's in-flight doctrine. Acting on peer-doctrine recommendations before the substrate is confirmed on disk risks implementing against a stale or mis-remembered version. Flag it explicitly: *"B.0 rec deferred — peer-doctrine substrate not yet confirmed on disk."*

## Plan Review Gate (Mandatory)

After saving the plan, it MUST go through one review cycle before execution. This catches structural problems while they're cheap to fix — before enrichment and execution invest real work.

1. Route the plan through `/review` — the plan document is the artifact
2. **The dispatched reviewer applies its own findings to the plan.** Do not apply findings manually on the reviewer's behalf. Your job after the reviewer's pass:
   - Review the reviewer's escalation list (usually 0 items)
   - Spot-check the diff to verify findings were applied correctly
   - If you disagree with how a finding was applied, change that specific part — don't redo the whole review yourself
   - Only skip applying an item if: (a) requires PM input, or (b) you genuinely disagree (flag to PM with reasoning)
3. Add a review status marker to the plan document header:

```markdown
**Review:** Reviewed by [reviewer name] on [date]. Ready for execution.
```

4. Only after review is complete, proceed to the execution handoff below.

**PM Override:** If the PM explicitly says to skip review (e.g., "ship it", "straight to execution"), skip this gate and note in the header:

```markdown
**Review:** Skipped per PM direction. Proceed to execution.
```

## Execution Handoff

Relocated to `roadmap-numbering.md` § Execution Handoff (default parallel-session handoff, the executor-driven carve-out bounds, and the two-option decision list).

## Porting Patterns Carries Source Tokens

Relocated to `roadmap-numbering.md` § Porting Patterns Carries Source Tokens, with the tail sections that follow it there: § Consumer Enumeration Before Deleting or Retiring a Shared Artifact, § Cross-Repo Port Checklist, § Schema Rules Against Existing Artifacts, § Verify-Before-Prescribe Rules, § Plan-Write Checks Against Reality, § Substrate Reading Discipline, § Re-Export Shim Blast Radius Before Deleting a Vendored Constant, § AC gate degraded to static-analysis, § Asymmetric-defaults framing, § Post-review plan edits need a body sweep, § Durability Assertions Must Cover ALL Writers of a File, § Vocabulary Substitution Must Be Cross-Checked Against Authoritative Glossary.

## Vacuous-True Acceptance Criteria Is Not a Pass

A prime exit criterion, or a spine row's discharge evidence, that turns out vacuously true at close
(the condition is always satisfied regardless of the code's behavior — e.g. "the function returns a
non-None value" when the type annotation already guarantees that) is not a pass — it's a
stub-quality finding. The failure generalises past the AC table this section used to gate: a prime
exit criterion satisfiable BEFORE the work starts is the same defect, caught by the baseline
falsifier's mandatory-red rule (§ Prime Exit Criterion above) rather than discovered at close.
This plan's own first-draft criterion (§ Prime exit criterion) is a worked example — the baseline
falsifier caught it red before any spine row was authored. When a close reveals a criterion is
vacuous, re-anchor it to the moved seam (what is the real behavioral contract?), replace it with one
that would actually fail if the implementation were wrong, or surface it explicitly as a
stub-quality gap for the plan author to resolve. Marking it PASS and moving on hides incomplete
specification.

**A criterion that only tests the field-present case gives false consumer-proof — the negative-spec must cover absent-as-no-distortion.** A criterion that exercises only the populated/literal-field-set path ("consumer reads field X and renders it") proves nothing about the case the consumer hits more often: the field *absent*. A criterion can pass the field-present case and still distort, crash, or mis-default when the field is missing. For any spine row or falsifier leg gating consumer behavior on an optional field, the plan's negative-spec block MUST add an explicit absent-case criterion (field missing ⇒ consumer produces the no-distortion default), not just the present-case one. This is the negative-spec twin of the vacuous-true finding above.

## Threshold-Table Reachability — Test the Floor Before Shipping

Relocated to `roadmap-numbering.md` § Threshold-Table Reachability — Test the Floor Before Shipping, with the sections that follow it there: § Preference-Order Over Co-Equal Framing, § Closure-Gate Circularity, § Retirement Premise-Pass, § Plan-Doc Drift, § Gate on the Discriminating Signal, § Invokable Skill/Command Names Can Collide With Evolving Platform Vocabulary, § pre-plan substrate check must include today-dated plans and recent git log, § regression-net-before-refactor must plan test-env injection mechanism, § Defense-in-Depth Framing, § Couple Two Halves at the Test, § Sizing from inside an investigation under-counts execution scope 2-3x, § AC criteria drift from what executors write, § Load-bearing numeric ceilings, § VERBATIM / Spelling-Lock Blocks, § Cluster decomposition, § Synthesizer discipline.

## Pre-Dispatch Substrate Verification — Extended Rules

Relocated to `plan-execute-session-split.md` § Pre-Dispatch Substrate Verification — Extended Rules (writers-of-the-file, inbound-reference grep, parse-contract masquerade, computed-value consumer sweep, prior-art corpus gaps, lagging gate rows, default-flip and type-widening sweeps, version-bump cascades, dispatch-ledger variants, byte-exact fixtures, closed-enum KIND bumps, migrator parse logic).

## Runtime-Payload Matcher Plans — Chunk 0 Evidence Gate

**Rule:** when a plan's matcher targets runtime data (a jq path, a regex on tool output, a hook-event field), the field path is hypothesis until empirically captured. Add a Chunk 0 EM-owned live-payload capture as a hard gate before C1 dispatches.

**Why:** empirically, a v1 plan authored a PostToolUse-on-Agent hook scanning `tool_response.content`. Review flagged the field path as hypothesis. The EM added Chunk 0 ("EM-owned live-payload capture before executor dispatch"). C0 captured a real payload, revealed `tool_response.content` doesn't exist for async responses, and killed the entire v1 approach before any executor wasted cycles.

**Pattern that works:** temporarily inject capture into an existing hook script (e.g. `agent-completion-log.py`), trigger one Agent dispatch, sanitize the JSON payload, commit as plan sidecar (`*.c0-evidence.json`). Only after the real payload shape is confirmed do C1 executors begin.

This is a mandatory Branch B item for any plan whose implementation requires matching against a runtime tool-output field, event envelope, or jq path that has not been observed from a real invocation. Hypothesis-based field paths produce broken hooks that silently no-op or crash at first use.

## Dormant/Forward-Compat Branches Need Their Test-Injection Seam in the Same Chunk

**Rule:** when a plan authors a dormant or forward-compatible branch that an AC requires to be "live-tested even while dormant" (a gate that always returns false in v1, a synthesis path that needs crafted inputs never produced in normal operation), the SAME chunk must ship an env/fixture injection seam — not just the branch. Without the seam, the AC is unsatisfiable as written: there is no way to reach the dormant code from a test.

**Why:** two chunks in one plan authored dormant logic (a strategic-drift gate; a sentinel-synthesis path) with no way to reach either from a test. The AC requiring "tested while dormant" was unsatisfiable until the EM added an env-var simulation read-path and a fixture-injection point post-hoc — work that belonged in the original chunks. Brief executors explicitly: when the chunk body says "tested while dormant," the injection seam is part of that chunk's deliverable, not a follow-up.

## Store → Route → Client Features Need the Connecting Route as Its Own Named Chunk

**Rule:** a plan that names a store/state layer and a client consumer but not the API route between them ships the feature inert. Naming only the store-layer chunk and the client chunk leaves nothing owning the connecting route — the feature has no live wiring until an unplanned follow-on chunk fills the gap. When a feature's data flow is store → route → client, name the route as its own chunk or explicit sub-scope of an existing chunk, not an implied connector between two named chunks.

## Doctrine-Prose Change AC Pattern

Relocated to `roadmap-numbering.md` § Doctrine-Prose Change AC Pattern (text-invariant ACs, filesystem side-effect ACs, reviewer-judgment ACs).

## Growing an enumerated set means updating the cardinality word

**When an edit adds an item to a set the prose enumerates, grep the count-word across the whole
section — heading, list, and the closing or summary sentence — not just the list.** A doc-editing
executor updated a heading and added the fifth item while leaving "The four surfaces compose" in
the closing paragraph, an internal contradiction that survived to code review.

The list is the surface an editor looks at; the cardinality word hides in the prose around it.
Put the grep in any doc-edit executor brief whose change grows a set.

## Plan skill residue — Branch A/B/D rationale

Relocated to `plan-execute-session-split.md` § Plan skill residue — Branch A/B/D rationale, with the sections that follow it there: § Field rules and § Plan skill residue (including the relocated `plan/SKILL.md` Branch A rows and `plan-corpus.md` notes).
