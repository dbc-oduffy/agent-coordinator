---
title: plan-coverage-checker pre-review doctrine
created: 2026-05-18
type: doctrine
related:
  - plugins/agent-coordinator/coordinator/agents/plan-coverage-checker.md
  - plugins/agent-coordinator/coordinator/snippets/plan-coverage-check-consumption.md
  - plugins/agent-coordinator/coordinator/docs/wiki/reviewer-pipeline.md
  - plugins/agent-coordinator/coordinator/docs/wiki/reviewer-pipeline/docs-checker-pre-review.md
  - plugins/agent-coordinator/coordinator/docs/wiki/reviewer-pipeline/prior-art-checker.md
  - plugins/agent-coordinator/coordinator/docs/wiki/reviewer-pipeline/external-pattern-checker.md
  - plugins/agent-coordinator/coordinator/docs/wiki/ceremony-calibration.md
  - state/lessons/
  - the plan-coverage-checker plan under docs/plans/
  - the full-coverage-and-deferred-harvest plan under docs/plans/
---

# plan-coverage-checker Pre-Review Doctrine

<!-- distilled: run 2026-07-19-synth; sources: 2026-05-24-acceptance-oracle-with-teeth.md, 2026-05-27-cqcs-cluster2-review-pipeline-calibration.md -->

## What is plan-coverage-checker?

plan-coverage-checker is belt-and-suspenders against the EM's own pull toward small, unambitious scoping — a Sonnet-tier agent that verifies a plan artifact's internal consistency before the artifact reaches an Opus reviewer. It answers questions none of the other pre-flights answer: **does the plan's own fix slate cover the plan's own audit list, with no appetite-based hedges and no substrate citations that drift from disk — and, on the `## Tasks` task-spine, has the PM actually ratified every scope cut, or is an EM preference wearing a `deferred:` flag?**

The agent runs four mechanical lenses — coverage (slate-vs-oracle cross-reference), hedge detection (appetite-based deferral patterns), task-spine deferral-ratification and malformed-row detection, and substrate drift (in-repo path/symbol/constant verification) — and writes a sidecar at the plan-derivable `.coordinator-local/plan-sidecars/<plan-stem>.plan-coverage-check.md` home (D0) with six finding buckets: Missed, Ambiguous, Weak-OOS, Hedges, Unratified-Deferrals-and-Malformed-Rows, and Substrate-drift.

The output is REPORT-ONLY. The agent makes no decisions, applies no fixes, and auto-blocks nothing; it surfaces un-considered work and un-ratified scope cuts for the EM (and, where PM ratification is the open question, the PM) to disposition before the named Opus reviewer is dispatched. This is the agent's un-skippable secret sauce: it exists precisely for the plans an EM feels most confident about, because that confidence is exactly the state in which coverage gaps and quiet re-scoping go unnoticed.

## Empirical motivation — the 36/9/4 case

A different EM session produced a "comprehensive fix slate" plan against an audited list of issues. Post-hoc sanity-check by a Sonnet cross-referencer found:

- **36 items** present in the audit but absent from the fix slate (coverage gap)
- **9 items** asserted against substrate that had drifted on disk (paths/symbols/constants failed to match)
- **4 items** hedged with "follow-up" / "future work" framing where doctrine requires OOS to be architectural

The critical observation: the EM was confident the plan was comprehensive. The 36 misses were not the result of a distracted EM — they were the result of a structural gap in the pipeline. No agent upstream of the Opus reviewer checked whether the slate covered the oracle. The Opus reviewer can catch coverage gaps, but at >10× the token cost of a Sonnet cross-ref, and reviewers tend to assess the slate as-given rather than derive what is missing from a separate audit table.

The 36/9/4 split is the standing empirical motivation for this agent and for the design decision to make its trigger skill-internal (see § Trigger heuristic below).

## The four lenses

The agent runs four checks in sequence. Each produces findings in a distinct bucket. The final verdict is the worst case across all four.

### Lens 1 — Coverage (oracle-vs-slate cross-reference)

Parses the plan for an **oracle table** (audit/findings/issues list) and a **slate table** (fix/chunks/tasks list), then cross-references every oracle item against the slate using signal-confirmed matching (shared file path, shared symbol, shared distinctive noun phrase — in that priority order).

Three classification buckets: **MATCHED** (signal confirmed), **AMBIGUOUS** (signal-partial — stopword-only overlap or uncited consolidation), **MISSED** (no signal, no OOS justification). AMBIGUOUS items are informational only and do NOT gate the INCOMPLETE verdict.

M:N semantics apply: a slate chunk that consolidates multiple oracle items must enumerate them explicitly. Oracle members not explicitly cited in a consolidating chunk → AMBIGUOUS (not MISSED).

**Highest-priority oracle — the ratified problem-set (external).** Before the in-plan heuristics, the agent checks the plan frontmatter for a `problem_set:` key. A `problem_set: <path>` pointing at a `status: ratified` file (or `problem_set: inline (§ ...)` validated by a `> Ratified by PM <name> <date>` blockquote) becomes the **primary** oracle, with any in-plan audit table demoted to secondary. This is the only oracle source for feature/PRD-shaped plans, which otherwise carry no audit table. Because the problem-set is authored *before* and *outside* the plan (via `coordinator:shape`), it is a genuine external check — the plan cannot grade its own homework. See `docs/wiki/planning/writing-plans.md § Problem-set as external oracle`.

When no oracle is found — no ratified problem-set AND no in-plan audit table — the agent emits `SCOPE-MISMATCH` and stops. This is the correct silent skip for greenfield design plans. **For `feature` / `architecture` / `spike` plans lacking a ratified problem-set, the agent first writes an advisory nudge line** (*"no PM-ratified problem-set found; EM, confirm problem understanding with the PM before dispatch."*) into the SCOPE-MISMATCH sidecar — an advisory line, not a verdict change, and silent for `production-patch`/audit plans.

**Known false-positive: `## Acceptance Criteria` misdetected as an oracle table.** Phase 1's oracle-detection heuristic #3 (an "ID column" signal — a leading column of short row-identifiers) collides with the shape of a well-formed `## Acceptance Criteria` table (AC-1, AC-2, … rows), which is a *slate-verification* artifact, not an *audit-oracle* artifact. Phase 1 excludes `## Acceptance Criteria` from oracle-table detection by construction — the heuristic never fires on that heading. This is why the trigger table above lists "has `## Acceptance Criteria` but no oracle" as its own `SCOPE-MISMATCH` row rather than a MATCHED/MISSED cross-reference against itself.
<!-- src: plan11-018 -->

For full matching rubric, bucket definitions, and OOS sub-classification (OOS-ARCHITECTURAL vs. OOS-WEAK), see the agent body: `agents/plan-coverage-checker.md § Phase 2`.

### Lens 2 — Hedge / defer detection

Greps the plan body for appetite-based deferral language (follow-up, future work, TBD, if time permits, defer to, etc.) and classifies each hit using a two-stage classifier.

**Stage 1 — section-context (runs first, always):** If the token sits under a `Considered Alternatives / Rejected / Risks / Out of Scope` heading, or inside a markdown blockquote, classify as FALSE-POSITIVE immediately — Stage 2 does NOT run.

**Stage 2 — prose-context (only if Stage 1 did NOT fire):** Reads ±5 lines of context and classifies as HEDGE, OOS-JUSTIFIED, or FALSE-POSITIVE.

Only HEDGE findings produce sidecar entries. Doctrine basis: `coordinator/docs/wiki/doctrine-authoring/implementation-standards-by-domain.md` — "OOS framing must be architectural, not appetite-based."

For the complete token list, stage-1 heading regex, and stage-2 classification rules, see the agent body: `agents/plan-coverage-checker.md § Phase 3`.

### Lens 2b — Task-spine closure-approval and malformed-row detection

Parses the plan's `## Tasks` task-spine — the pinned, parser-locate `yaml plan-tasks` fenced block that all downstream tooling (this checker, the harvest tool, `coordinator-doc-new`) binds to. See `agents/plan-coverage-checker.md § Phase 3.5` and the schema SSOT at `2026-07-09-plan-full-coverage-and-deferred-harvest.md § The task-spine schema (Item A — pinned interface)` under `docs/plans/`.

**Report-only, not the enforcement surface for closure authorization** — that lives in the engine repo's frontmatter-schema layer and its write guards. This lens buys earlier visibility: the harvest tool WARN-AND-SKIPs a malformed row, so this checker is the first place a malformed row or a fabricated approval surfaces before it ships silently. It makes a bad approval *falsifiable*, not *impossible*.

A plan is GOVERNED iff its frontmatter carries a `grouping_approvals` key — bare presence is the whole discriminator, checked before anything else in this lens. Each spine row's grouping (do / defer / ruled_out) is derived from its `disposition` (open+coded / spun_off+backlogged / wont_do respectively) and is never stored on the row itself; `do` rows are live or shipped work and are never gated by this lens.

- **On a GOVERNED plan:** for any row whose grouping is closed (defer or ruled_out), check whether that grouping's `grouping_approvals` block reads `status: approved`, carries a non-empty `digest`, and an on-topic non-empty `pm_utterance`. **This lens cannot verify digest correctness** — only the field's presence and shape; recomputing against current row membership is the engine repo's write-time guard's job, not this checker's. A malformed or absent block on a grouping with closed rows is its own finding — never a fallback to the legacy per-row bool below.
- **On a LEGACY plan** (no `grouping_approvals` key at all): the pre-existing bare-bool lens applies unchanged — see checks 1 and 2 below.

1. **Malformed rows** (applies on both governed and legacy plans). Any row that fails to parse (bad YAML) or is missing a required field (`id`, `title`, `change_kind`, `surface`; on a LEGACY plan only, `pm_approved` as a *key* — presence only, any boolean value — when `deferred: true`) is flagged — quoted verbatim, with the specific missing field named. The *value* being literal `true` is checked separately, below. Enum membership (`change_kind`, `disposition`, `queue_scope`) is NOT this lens's job: it is enforced at write time by the frontmatter-schema write guard, which validates each spine row against `coordinator/schemas/plan-tasks.schema.json`.

   **The write-time guard's coverage is not the whole safety net it looks like.** `coordinator-harvest-deferrals` only reads `change_kind` for rows it actually harvests — `deferred: true` rows — so a malformed `change_kind` on a non-deferred row has no downstream consumer to trip over it and can ship uncaught by anything. One plan spine carried four values outside the closed 11-value enum (`test-add`, `config-edit`, `doc-add`, `script-add`); only the one deferred row surfaced a behavioural symptom (the harvester warned and silently dropped it, exit 0), and this checker itself returned COMPLETE on the same plan. Treat "the write-time guard covers enum membership" as true only for the subset of rows something downstream actually reads.
2. **Unratified deferrals — legacy plans only.** On a plan with no `grouping_approvals` block, any row with `deferred: true` but `pm_approved` absent, `false`, or non-`true` gets: **"deferral pending PM ratification — scope is a PM decision, EM preference is not a scope decision."** Fires regardless of how reasonable the deferral looks — the check is for the ratification signal, not the deferral's merit. On a GOVERNED plan this bool carries no authorization weight; the grouping-approval check above gates closure there.

3. **Missing or vacuous `case_against` on a candidate scope cut** (GOVERNED plans). A scope cut must reach the PM as an argument, not a conclusion — the row carries the case FOR in `disposition_detail` and the case AGAINST in `case_against` (`docs/wiki/planning/writing-plans.md` § Both-Sides Deferral Argument). Any **candidate scope-cut row** (defined below) whose `case_against` is absent, empty, or vacuous gets a finding, quoting the field.

   **`case_against` is authored at SLATE time, not at closure time.** It is written when the row is first drafted `open` carrying its both-sides argument, and merely *survives* the later flip to `backlogged`/`wont_do`. A checker that expected it to appear at closure would be asking for it after the decision it exists to inform.

   **Specificity sub-check.** Phrase as a question to the EM, never an assertion: does `case_against` name a concrete consequence tied to this row's own surface, or is it a restated negation of `disposition_detail`? Anti-strawman is not fully mechanizable — this narrows the gap, it does not close it (honest-limit clause, `writing-plans.md`).

4. **The LEGACY equivalent.** On a plan with no `grouping_approvals` key, the same lens reaches legacy `deferred: true` rows through the **existing D8 legacy-equivalence rule** (`deferred: true` reads as `disposition: backlogged`) — check 3 applies to them unchanged. This is read-tolerance for the pre-existing corpus only. **Do not treat it as a new authoring surface**: the legacy shape gets no `case_against` authoring path of its own, because the fleet is retiring that vocabulary, not extending it.

**`deferred: true` means harvest-candidate, not sequenced-later.** The field encodes a scope
decision — "not by this plan, and the PM agreed" — never a scheduling annotation for "later" or
"elsewhere" within the same plan. It is wired directly to `coordinator-harvest-deferrals`, which
treats every `deferred: true` row as eligible to leave the plan and reappear as a detached
improvement-queue entry. A row that is genuinely still this plan's work, merely sequenced behind
another wave or routed to a sibling repo, stays `deferred: false` and states the sequencing in its
own title/body prose (e.g. `[Wave 2 — routed to X]`, `BLOCKED until Y ships`). Mislabeling
sequencing as deferral is silent and one-directional: the row validates, the harvest behaves
exactly as designed, and the plan reads complete while real work has quietly emigrated to the
queue — visible only to someone who remembers the plan had more rows than it now shows.

**The candidate scope-cut row — the trigger definition both new checks share.** A row is a *candidate* scope cut if ANY of:

- its `disposition` is `backlogged` or `wont_do` (an already-closed cut); **or**
- its `disposition` is `open` **and** it carries a non-empty `case_against` (a cut drafted and argued, awaiting the PM's ruling); **or**
- it is named in the plan's own deferral-slate section.

The `open`-plus-`case_against` limb is the load-bearing one. Scoping these lenses to *closed* rows alone would mean they never fire before ratification — every candidate cut is still `open` at the review Exit gate, because the write-time guard refuses to close a row until the PM has ruled. The lens would then run only *after* the decision it exists to inform, which is no lens at all. `spun_off` is never a candidate *for this lens*: a spun-off row's work continues in a named successor, so there is no cut to argue against. It is not ungoverned — on a governed plan its assent is recorded in the `spun_off` grouping of the plan's `grouping_approvals` block, checked by `check_plan_tasks_grouping_approval`. Assent and argument are scoped differently on purpose: approving a move and arguing against a drop are different asks.

**Plan-level lens — deferral count.** A plan carrying **more than 4** candidate scope-cut rows gets **one** finding, phrased as a **prompt, not a verdict**: *"these N cuts span M distinct surfaces — do they form one shape?"* **Not punitive** — a long deferral slate is a scope-misalignment signal, not a failure; one finding per plan, never one per row. Threshold of 4 is provisional (`writing-plans.md`).

**FAIL-LOUD, not skip-quiet, when the spine itself is broken.** A `## Tasks` heading with zero or more than one `yaml plan-tasks` block is the parser-locate rule's defined error case — the checker cannot enforce without exactly one spine. Emits `DEGRADED`, stops this lens only (others still run). Differs from "no `## Tasks` heading at all," which is legitimate no-signal.

`## Anti-scope` items are never spine rows and are out of scope for this lens by construction.

### Lens 3 — In-repo substrate drift

Extracts all in-repo path citations and `file:line` / `file:symbol` references from the plan body, then verifies each against the current disk state using `ls`, `Read`, and `Grep`.

**Line-drift tolerance is mandatory:** same file, same symbol, line number shifted = FALSE-POSITIVE. The agent only emits a finding when the symbol/identifier is absent from the file, or the file itself is missing. This tolerates the legitimate line drift produced by concurrent-EM workstream branches. The tolerance window is **±50 lines** (widened from ±10 in the initial implementation) — neighbor sections inserted between plan-write and check-time can push a cited symbol further than ±10 lines without invalidating the citation, so the narrow window produced false substrate-drift findings on sound plans. **Anchor-heading citations are drift-immune:** when a plan cites by `§ Heading` or a distinctive heading line rather than a bare line number, the agent matches on the heading's presence on disk and ignores the line number entirely — prefer anchor-heading citations in plans for this reason.

Scope boundary: Lens 3 checks in-repo paths and symbols only. External API signatures are docs-checker's job.

**Existence-checked, not behaviour-checked — a second, unchecked substrate-claim kind.** A plan
makes two different kinds of substrate claim, and this lens verifies only one of them. "File F
contains symbol S" is what the lens above checks. "Symbol S currently behaves as A, which is
wrong" is not verified by anything: the lens confirms the symbol exists and stops, it does not
open the symbol and compare its behaviour to the claim. This matters more than an ordinary gap,
because a defect-shaped claim carries authority a design decision would not — a chunk framed as
"fixing broken behaviour" reads as mechanical and gets skimmed rather than argued with. A plan
claimed a model resolver fell back to a small context window and specced inverting the default;
the resolver's terminal tier already returned the large window, two regression tests already
asserted it, and the only narrow case was a prior PM-ratified asymmetry documented in the
surrounding comments — none of which this lens, or anything else in the pipeline, checked. Any
plan asserting current in-repo behaviour (wrong, broken, fails, silently, unsafely) should cite
`file:line` for the asserted *behaviour*, not merely for the file being touched, and state what
the surrounding tests/comments currently claim — so a contradiction is visible before dispatch
rather than after. A future extension to this lens: open the cited symbol and diff its behaviour
against the plan's description whenever the plan uses defect vocabulary.

For extraction heuristics, verification procedure, and scope boundary, see the agent body: `agents/plan-coverage-checker.md § Phase 4`.

### Lens 4 — Anti-scope vehicle-naming

Reads `## Anti-scope` as prose (its items are never spine rows — Lens 2b, above) — the one lens
here inspecting prose, not a table. An item naming an execution mechanism ("no fan-out",
"EM-sequenced") rather than a what-changes boundary is a finding citing tripwire
`A-PLAN-DOES-NOT-PICK-THE-EXECUTION-VEHICLE`, carrying its own correction (depends_on edge, or a
named carve-out per `workflow-orchestration.md` § What qualifies as a carve-out) — never applied.

### Lens 5 — Hook registration liveness

Checks each cited `hooks/scripts/*.py` path against `hooks.json`'s registered set (there is no
literal `registered` key — it's `effective-delivery.json`'s `x-effective-delivery.carriers.*.guards[].script`, plus the
top-level `hooks.*[].hooks[].args` for directly-registered scripts), not disk presence alone.
Both storage shapes drop the plan-citation's leading `hooks/` segment, so the checker normalizes
before comparing. Absent → finding, citing `hook-registration-roster.json`'s `deregistered`
reason where one exists. Motivated by a real incident: two pre-flights confirmed hook files
existed without checking `hooks.json`, on a corpus that had just deregistered nine of them.

## Trigger heuristic — skill-internal, not EM-judged

**The EM does not decide whether the agent runs.** The skill (`skills/review/SKILL.md` Phase 2.7d) runs the agent unconditionally on any plan with an oracle table OR a `## Acceptance Criteria` section. There is no EM opt-out in v1.

| Plan shape | plan-coverage-checker? |
|---|---|
| Plan has a `problem_set:` frontmatter key → ratified external file (or inline ratified block) | **Run** — the problem-set is the primary oracle (highest priority). |
| Plan contains an audit/findings/issues table (any size) | **Run.** |
| Plan contains a `## Acceptance Criteria` section but NO oracle | `SCOPE-MISMATCH` — no oracle to check. |
| Plan is greenfield design with no found-facts oracle | Skip silently — agent emits `SCOPE-MISMATCH` (+ advisory nudge for feature/architecture/spike). |
| Plan is single-file mechanical fix (no design content) | Skip silently. |
| Plan is doc redesign / wiki rewrite | Skip silently. |
| Plan has a `## Tasks` heading with exactly one `yaml plan-tasks` block | **Run Lens 2b** (task-spine ratification/malformed-row check) alongside any other applicable lenses. |
| Plan has a `## Tasks` heading with zero or >1 `yaml plan-tasks` blocks | FAIL-LOUD for Lens 2b — verdict `DEGRADED`, "no spine to enforce." |
| Plan has no `## Tasks` heading at all | Lens 2b does not run — legitimate no-signal, not an error. |

**Why no EM opt-out?** The 36/9/4 incident established that EM confidence is exactly the failure mode this agent exists to prevent. An EM who believes their plan is comprehensive is in the highest-risk state for a coverage gap — not the lowest. Making the trigger EM-judged would re-instantiate the failure mode every time the EM felt confident.

**Revisit criterion (pre-committed, not discretionary):** After 10 plan dispatches through this agent, the EM tallies findings. If the ratio of AMBIGUOUS-or-false-MISSED to true-MISSED is ≥2:1 (mostly noise, not signal), the next iteration adds a `skip_plan_coverage: <architectural-reason>` frontmatter skip-class. This pre-commitment prevents "when to add the opt-out" from becoming the same EM-confidence call the agent exists to prevent.

## Sidecar format

Sidecar path: the plan-derivable `.coordinator-local/plan-sidecars/<plan-stem>.plan-coverage-check.md` home (D0).

Six finding sections:

- **Missed audit items** — oracle items with no slate entry and no architectural OOS, with the three valid resolution options stated per item (add-to-slate / architectural-OOS / oracle-was-wrong)
- **Ambiguous audit items** — signal-partial matches, informational only, do not gate INCOMPLETE
- **Weak OOS / hedges** — appetite-based deferrals with doctrine citation
- **Task-spine: unratified closures and malformed rows** — on a GOVERNED plan, closed (defer/ruled_out) rows whose grouping lacks an `approved` block with a current membership digest and an on-topic `pm_utterance`; on a LEGACY plan, `deferred:true` rows lacking `pm_approved:true`; plus, on either plan shape, rows that fail to parse or are missing a required field
- **Substrate drift** — in-repo path/symbol/constant mismatches
- **Deferral arguments** — candidate scope-cut rows whose `case_against` is absent, empty, or vacuous (one per row, quoting the field), plus at most one plan-level prompt when the plan carries more than 4 candidate cuts. See Lens 2b checks 3–4.

Five verdicts:

- **COMPLETE** — zero MISSED, zero weak-OOS, zero substrate-drift, zero unratified-deferrals, zero malformed-rows, zero deferral-argument findings. AMBIGUOUS does not gate.
- **INCOMPLETE** — one or more gating findings. EM folds before reviewer dispatch. When the verdict is INCOMPLETE, the sidecar's verdict line gains a per-lens sub-label: `INCOMPLETE — Mechanical: N, Judgment: M` where Mechanical = Substrate-drift + Malformed-rows bucket counts (Lens 3 + Lens 2b malformed half — typically auto-foldable) and Judgment = Missed + Weak-OOS + Hedges + Unratified-deferrals + Deferral-arguments bucket counts (Lens 1 + Lens 2 + Lens 2b ratification half + Lens 2b checks 3–4 — needs EM/PM decision; a missing `case_against` is Judgment, never Mechanical, because writing one is an argument the EM has to actually make). The sub-label is a cost estimate: Mechanical findings are usually a rewrite away; Judgment findings require an EM/PM decision (add-to-slate / architectural-OOS / oracle-was-wrong / promote-OOS-to-slate / PM ratifies / EM un-defers). Verdict enum values are unchanged — back-compat preserved.
- **BLOCKED-SURFACE-TO-PM** — ≥20% of oracle items MISSED (MISSED count alone, not MISSED+AMBIGUOUS), OR ≥3 substrate-drift findings.
- **SCOPE-MISMATCH** — no oracle table found. Agent writes a sidecar carrying the SCOPE-MISMATCH verdict; for feature/architecture/spike plans lacking a ratified problem-set, the sidecar also carries the advisory nudge. Review proceeds normally — no lens ran. Orthogonal to the task-spine lens, which has its own no-signal/DEGRADED handling.
- **DEGRADED** — agent ran with incomplete coverage, OR the `## Tasks` heading is present but the spine is missing/ambiguous (zero or >1 `yaml plan-tasks` blocks — FAIL-LOUD case). No signal; review proceeds as if lens did not run.

Prior sidecars are never deleted. On re-run, the agent renames the existing sidecar to `.coordinator-local/plan-sidecars/<plan-stem>.plan-coverage-check.<UTC-mtime>.md` before writing the new one. This preserves the re-run history for feedback-loop analysis — `.coordinator-local/plan-sidecars/` is an unreaped-by-design archive class (Z1) for exactly this reason.

## When NOT to run

The trigger heuristic is skill-internal, so "when not to run" is encoded in the skip logic rather than EM judgment. The agent silently skips plans without an oracle table. Concretely, this covers:

- **Greenfield design plans** — no audit table, no found-facts list, just a proposed design. The agent emits `SCOPE-MISMATCH` and writes a sidecar carrying that verdict (and, for `feature` / `architecture` / `spike` plans lacking a ratified problem-set, the advisory problem-set nudge). The verdict still signals "no coverage lens ran"; the sidecar exists so the advisory nudge has a surface to land on.
- **Single-file mechanical fixes** — a plan that says "edit line 47 of file X to fix Y" has no oracle/slate structure worth parsing. Skip.
- **Doc redesigns and wiki rewrites** — no fix-slate shape. Skip.

If you are unsure whether a plan has an oracle, dispatch the agent — a `SCOPE-MISMATCH` is cheap and does not block the pipeline.

## Distinction from sibling pre-flights

The four pre-flights answer orthogonal questions:

| Pre-flight | Question | Corpus | Authority |
|---|---|---|---|
| **plan-coverage-checker** (this) | Does the slate cover the oracle? Are deferrals architectural (and, on the task-spine, PM-ratified)? Is the task-spine well-formed? Do in-repo citations match disk? | The plan itself + in-repo disk | REPORT-ONLY; fold before reviewer |
| **prior-art-checker** | Have we already established something relevant about this? | Project wikis, global wikis, lessons, improvement queue | REPORT-ONLY; Conflicts survive to reviewer (five direction options) |
| **docs-checker** | Are external API claims factually correct? | Context7, LSP, project-RAG, cppreference | AUTO-FIX allowlist for tradeoff-free corrections |
| **external-pattern-checker** | Are there public-domain patterns we should know about? | Web (public documentation, RFCs, community patterns) | REPORT-ONLY; informational |

**Key divergence from prior-art-checker fold posture.** prior-art-checker WARN sidecars survive to the named Opus reviewer — the reviewer's judgment shapes direction-of-correction on Conflicts (five valid directions, some requiring product input). plan-coverage-checker INCOMPLETE findings fold BEFORE the reviewer, because coverage gaps have only three valid EM-mechanical resolutions (add-to-slate / architectural-OOS / oracle-was-wrong) — none of these require reviewer judgment. The mechanical nature of a missed audit item is what makes pre-fold the correct posture; passing it through the reviewer wastes Opus tokens on a question the EM can resolve mechanically.

## Feedback loop on plan quality

When the same oracle shape produces repeated MISSED findings across multiple plans, that is a feedback signal pointing upstream — the **plan template**, not just the individual plan, has a gap.

If a recurring oracle type (e.g., "all plans that audit CLI flags consistently miss deprecation entries in the flag registry") produces MISSED findings in ≥3 plans, surface to the EM as a candidate for plan-template addition. The plan-coverage-checker thus becomes a quality loop on plan-authoring patterns, not just individual plan correctness.

<!-- Review: code-reviewer — claiming a specific step number (Step 4) was false precision; the activity isn't a named sub-step yet. -->
Operational hook: during `/workweek-complete`, as part of the weekly retrospective sweep (informal — not a numbered sub-step yet; promote to a named sub-step once the cadence proves itself), the EM scans recent `.coordinator-local/plan-sidecars/*.plan-coverage-check*.md` sidecars for recurring MISSED patterns across plans. Two plans with MISSED on the same oracle shape within a quarter means the plan template (or the authoring skill) has a structural gap worth addressing. This is judgment-based, not automated — but the responsibility lives in the weekly cadence so it does not drift.

## Plan-lifecycle gaps this checker does not close

Every lens above is scoped to a single plan artifact. That scoping is itself a limit, and the
following failure shapes recur in the surrounding pipeline precisely because nothing — this
checker included — reads across plans or across a plan's own lifecycle.

### Cross-plan collision — the RELATION between two correct plans is unchecked ground

plan-coverage-checker (and prior-art-checker, and the named Opus reviewer) each read one plan
against its own oracle, its own accumulated prior art, or its own body. None reads a plan against
*other in-flight approved plans*. Two individually-correct, individually-reviewed,
individually-PM-authorized plans can independently design and get authorized to build the exact
same mechanism — an 18-reference, three-file seam duplicated across two plans, one of which
named the collision and one of which never reciprocated, both having cleared every existing gate.
The defect lives in the relation, not in either artifact, so it stays invisible until the
campaign fires and two executors race the same files. **Before firing any multi-baton parallel
campaign:** extract file paths from every in-flight plan, invert to a file→claimant-plans map,
and treat any file with more than one WRITE claimant as hot — distinguishing write-claims from
mere citation-claims. Where two plans build the same *mechanism* (not merely touch the same
file), dispatch eng-director for an ADOPT-A / ADOPT-B / SYNTHESIZE verdict and hoist the
mechanism into a foundation wave owned by neither, reducing both to consumers.

The scan's target set must be every artifact that **claims work**, not every artifact named
"plan": `docs/plans/`, `state/roadmap/`, `state/handoffs/` entries with `deployment_state`
`ready_to_fire`/`in_flight`, and `docs/problems/`. A scan limited to `docs/plans/` came back
clean while a plan was drafted that duplicated a live nine-stub roadmap already carrying a
pending PM shape-approval gate on the exact question the new plan answered unilaterally — a
roadmap stub is a *stronger* claim than a plan chunk, since it usually carries its own wave
structure and blocking gates, and both downstream pre-flight checkers caught it independently
where the EM's own scan did not.

The collision risk survives past authorship, too: a **valid, reproducible PM execution stamp can
be invalidated by a sibling plan taking the ground under it**, not only by body drift. Stamp
integrity (hash matches, body unchanged) and body drift are both about the artifact itself; they
say nothing about whether a *different* approved plan has since declared `supersedes_roadmap`
over the same target files and begun executing against them. Before dispatching execution against
any stamp not minted this session, check target *ownership* as well as body integrity: grep other
plans for the same `scope: paths`, and check `supersedes_roadmap`/`agent_sessions` frontmatter on
siblings for a live working holder.

### Gate-achievability — a reorder-for-correctness can create an unsatisfiable gate

A plan's own sequencing gate can be self-defeating: sequencing chunks behind "cross-repo memo
confirmed landed" while every cross-repo chunk in the same plan says "draft only, do not send,"
with no Out-of-Scope section resolving the tension, is a deadlock that three prior surgeries and
two pre-flights all missed. Introducing a gate for correctness reasons can create this by
accident — check that any newly-introduced gate names an achievable trigger before the plan
ships. Where the achievable path crosses a repo boundary, split the plan along that boundary so
each half is dispatchable on its own clock.

### A plan's own exit condition outranks the ceremony's unconditional stamp

`/workstream-complete` Step 2.4 stamps the governing plan `status: implemented` unconditionally on
the governing-plan predicate. A plan whose spine is fully shipped can still be deliberately
non-terminal — e.g. a cross-plane plan that holds `executing` until a sibling repo's half lands
and a consumer is observed firing on real data — and running the ceremony's default stamp there
asserts a completion the plan itself forbids. When a plan carries an explicit exit condition,
skip the stamp and say so in the summary; the ceremony's default assumes spine-complete equals
done, and that assumption is not universal.

### A superseded plan invalidates the stub's Plan pointer, not the roadmap dependency edges

After plans are superseded by merge, `blocked_by`/`blocks`/`gate_dependency` edges naming the
superseded plans can look stale without being stale: those edges name roadmap **stubs**, which
stay alive — only each stub's own `Plan:` pointer has resolved onto a tombstone. Fixing the
pointer lines collapses the whole class; mass-repointing the dependency edges instead fixes the
wrong locus. Verify what a citation actually names — a stub identity vs. the plan document
currently backing it — before mass-editing anything downstream of a supersession.

### An anti-scope line handing a surface to a sibling plan needs the wire, not the sibling's claim

When a plan anti-scopes a surface because "a sibling plan claims it," that claim can be true and
the surface can still go unconverted: each plan correctly believes the other owns it, the sibling
ships a real implementation, and nobody ever wires it into the consuming call site — the surface
then sits built but unconsumed. An anti-scope line handing a surface to another plan must cite the
consuming call site (a grep that returns non-zero for the not-yet-wired case), not the sibling
plan's stated intent to own it.

### Grep for an existing baton before authoring a spinoff for the same deliverable

Before drafting a spinoff for what looks like new work, grep `state/handoffs/` for the topic and
check `deliverable_id`. A PM-authorized spinoff can mint a second `deliverable_id` for work that
already has a live `ready_to_fire` handoff — forking the ledger for one piece of work, the same
drift class a cleanup session may already be fighting elsewhere. Report the existing baton instead
of duplicating it.

## Distribution

The reviewer-side consumption block (`snippets/plan-coverage-check-consumption.md`) is synced via `verify-snippet-sync plan-coverage-check-consumption --fix` to all Opus reviewer prompts that may receive plans with oracle tables:

- `agents/staff-eng.md` (the Staff Engineer)
- `agents/staff-data-sci.md` (the Data Science Reviewer)
- `agents/senior-front-end.md` (the Front-End Reviewer)
- `agents/eng-director.md` (the Director of Engineering — reviews plans at Director-of-Engineering altitude)
- example-game-repo sibling repo `game-dev/agents/staff-game-dev.md` (the Game Dev Reviewer — example-game-repo-resolved via machine-local registry key `repos.claude_unreal_holodeck`; skipped when example-game-repo repo is absent locally; `game-dev` retired from OSS agent-coordinator distribution)

**Excluded intentionally:** `agents/code-reviewer.md` (Sonnet code-shaped review, not plan-shaped) and `agents/staff-ux.md` (the UX Reviewer — UX flow review rarely has audit/slate structure). These exclusions are the same as for the sibling consumption snippets.

The sync verifier is auto-discovered by `/update-docs` Phase 11b. The tripwire entry lives in `coordinator/docs/wiki/coordinator-tripwires/`.

## Field rules

- **Citation verification and population verification are different checks.** A cited field can exist and be populated on almost no records; count population before building a leg on it.

## Machine-Parseable Task Spine

> Schema: `coordinator/schemas/plan-tasks.schema.json` (per-row shape), wired into `coordinator/schemas/plan.schema.json`'s `tasks` property via `$ref`.

A plan's `## Tasks` section carries **EXACTLY ONE** fenced code block, info-string
` ```yaml plan-tasks `, directly under the `## Tasks` heading. This is the
**parser-locate rule** — a mechanical tool (`plan-coverage-checker`, the deferred-harvest
CLI) locates the block by scanning for that exact heading-then-fence adjacency, not by
scanning the whole document body for any YAML fence. The block body is a YAML list of
task objects, one per plan chunk (shipped or deferred).

**Zero fenced `plan-tasks` blocks, or more than one, is a defined error** — but the two
consumers disagree deliberately on severity:

- **`plan-coverage-checker` FAILS LOUD.** It cannot do its job (verifying the fix slate
  against the spine) without exactly one spine to read.
- **The deferred-harvest CLI WARNS-AND-SKIPS.** A plan mid-authoring may not have a task
  spine yet — the harvest should not hard-fail an in-progress plan that simply hasn't
  reached the point of drafting `## Tasks` yet.

**A plan carrying a `## PM brief` body section owes every non-deferred, open/coded row a
`traces_to_brief`** — a verbatim substring of that section quoting the phrase the row serves,
never a paraphrase. `plan-spine-check.py` enforces this: a missing or paraphrased trace is
STRUCTURAL, naming the row id and the offending value. A plan with no `## PM brief` section is
exempt and reports informational `NO-BRIEF` instead — see the `traces_to_brief` field row below
for its shape.

### Authoring the block

Each list item is a task object with the following fields:

| Field | Type | Required? | Semantics |
|---|---|---|---|
| `id` | string | required | Chunk id (`C1`, `D1`, ...). Unique within the plan. Deferred rows conventionally use a `D<n>` prefix — this is a naming convention, not a schema-enforced discriminator; `deferred: true` is the actual signal a tool reads. |
| `title` | string | required | One-line brief. Becomes the queue-entry title on harvest. |
| `change_kind` | enum | required | The **WIDER UNIVERSAL** enum: `doctrine-edit`, `agent-prompt-edit`, `hook-edit`, `script-edit`, `snippet-sync-update`, `wiki-new`, `wiki-append`, `skill-edit`, `doc-edit`, `test-edit`, `code-edit`, `config-edit`, `verification`. The value names the **surface changed**, not the flavour of the change — do not coin a work-shape token (a bash-to-Python port of a `bin/` utility is `script-edit`); a non-member routes nowhere on harvest, which is how a ratified deferral gets dropped. `verification` is the one member for a row whose deliverable is evidence, not a diff. |
| `surface` | string | required | The harvest/coverage **PRIMARY-TARGET** field — a single path or subsystem. Maps to the queue entry's `surface` field ONLY. This is deliberately **not** the wave-map's write-files set (which may enumerate many files) — `surface` names the one primary target a triager would look at first. |
| `queue_scope` | enum `project`\|`central` | optional (default `project`) | Which improvement-queue the harvest writes into. `central` is a per-deferral opt-in, mapping to `coordinator-queue-append --queue-scope central`. |
| `execution_mode` | enum `agent`\|`operator` | optional (default `agent`) | WHO can run the row. `operator` means the work is something only a person can physically do (a credential, hardware, an interactive login), so the row is excluded from dispatch and surfaced to a human instead — on the same non-dispatchable path an uncleared `external_gate` takes (`plan-tasks.schema.json` >= 1.11.0). It is an execution-capability claim, not a resolution state: the row stays `disposition: open`, keeps its `writes`, and close-out still counts it. Do not reach for `external_gate` (its `owner_repo` names another repo, and a fabricated one fails the whole emission), `deferred: true` (asserts a scope cut the row has not taken), or a closed `disposition` (a stealth-skip — the work has not happened). A review, stakeholder alignment included, is never `operator`: the row names a reviewer persona and dispatches as `agent`. |
| `performer` | enum `executor`\|`em` | optional (default `executor`) | WHICH dispatch seat performs the row (`plan-tasks.schema.json` >= 3.5.0). `em` means the EM performs the row itself, when the declared outputs are EM work. A code deliverable in `writes` can route the row to a worker even with `em_run: true`. Split mixed rows by owner. For independent measurement, commission `coordinator:exit-criterion-falsifier` before drafting the task spine. Give it the prime criterion, the verbatim PM promise and repository access. Have the EM row consume the pinned script and baseline as inputs. An ordinary plan row includes task details that would compromise this measurement. It is not `execution_mode: operator`: `performer: em` names an agent seat that can do the work, `operator` says only a person can and surfaces the row to a human. A row that needs a held capability an executor lacks (live credentials, a browser session, seeded users) is never left `executor`: `em` when the EM's session holds it, `operator` when only a person does. A row that messages a peer session (`SendMessage`, a same-repo peer the memo channel cannot reach) is `em`: executors hold no `SendMessage`. |
| `agent_type` | string | optional | WHICH agent runs the row, **overriding the write-target derivation entirely** (`plan-tasks.schema.json` >= 1.13.0). Absent, the emitter derives the type from `writes` as it always has — plan/problem-body paths to `coordinator:enricher`, everything else to `coordinator:executor` — so a spine omitting it emits unchanged. Optionally plugin-qualified (`coordinator:workflow-maker`). Malformed fails loud at emit; a well-formed unknown passes through, because the engine does not own this repo's agent roster. **NOT the fan-out escape hatch:** a chunk whose work is dispatching N sub-agents is N chunks — one worker per row, disjoint `writes`, all depending on the row producing their shared input. Reach for `agent_type` only where decomposition does not dissolve the need. A row whose work is a heavy command (a test-suite run, a benchmark, a baseline measurement) names `coordinator:test-runner`: `coordinator:executor` is not on the heavy-command allow-list, so the guard denies the run at execute time. The mixed-row refusal still fires first: naming an agent does not reconcile a row writing both an immutable body and ordinary code. |
| `agent_model` | string | optional, but **required alongside any `agent_type` the engine carries no model row for** — the emit refuses and names this field | WHICH model that agent runs on. The emitter resolves models by table lookup with a silent default, so an agent type it does not know emits `sonnet` with nothing raised and nothing logged — naming an Opus persona and quietly getting Sonnet is the failure this field exists to prevent. |
| `deferred` | bool | **LEGACY — read-tolerance only, no live authoring path** | Formerly `true` meant this row is NOT shipped by this plan. Superseded by `disposition: backlogged` (see below). Retained on the schema only because a live consumer's corpus still contains it; do not write it on new rows. |
| `disposition` | enum | optional (default `open`) | **THE authoring surface for row resolution.** `open \| coded \| spun_off \| backlogged \| wont_do`. `open` is live, undecided work. `coded` means the row shipped (evidence: a commit SHA). `spun_off` / `backlogged` / `wont_do` are closed dispositions — the row is not being built by this plan, and each names why. This is a deliberately separate vocabulary from `handoff.carried_items[].disposition` (`carried \| closed \| spun_off \| blocked`, `coordinator/schemas/handoff.schema.json:706-712` <!-- Review: coordinator:code-reviewer — citation off by one, corrected to the disposition field's actual span -->) — the two enums share exactly one member, `spun_off`, and are otherwise disjoint by design: a handoff row answers what TRAVELS to the next session, while a plan-tasks row answers whether the work GOT BUILT. |
| `disposition_ref` | string | **required for `coded`/`spun_off`/`backlogged`; forbidden for `open`/`wont_do`** | The forward-pointer evidence, singular by contract (never a range, comma-list, or branch name). `coded`: a single 7-40 char hex commit SHA, pattern-validated. `spun_off`/`backlogged`: a single repo-relative path (a spinoff doc, a queue-entry filename). |
| `disposition_detail` | string | **required for every non-`open` disposition** | Prose rationale. `wont_do` carries no `disposition_ref`, so this is its sole evidence for why the row was cut. |
| `case_against` | string | **required for `backlogged`/`wont_do`** | The strongest HONEST case for doing the work now, plus the EM's recommendation, confidence, and what would change it. Written at `plan_tasks.mutate set` — no new verb; see § Both-Sides Deferral Argument below. |
| `pm_approved` | bool | **LEGACY — read-tolerance only, no live authoring path on a governed plan** | On a plan with no `grouping_approvals` frontmatter block (a legacy plan), this per-row bool is still the gate: `false` or absent on a closed-disposition row (or a legacy `deferred: true` row) is a `plan-coverage-checker` flag. On a **governed** plan (frontmatter carries `grouping_approvals` — see § Grouping Approvals below), this field is not read as authorization at all; ratification lives in the plan-document-level `grouping_approvals` block, one per grouping, and a bare `pm_approved: true` on a row in that plan records nothing the gate consults. `coded` never needed PM sign-off either way — it is evidence of work done, not a scope decision. |
| `body` | string block | optional | Multi-line detail. Maps to the queue entry's `body` field. |
| `writes` | array of strings | **required on every non-deferred row** (`deferred: true` rows are exempt — harvest candidates, never dispatch candidates) | Repo-relative paths this task writes (plain strings; no glob syntax in this version). This is the surface-vs-write-files-set distinction `surface` points at above: `surface` is the single harvest/coverage primary target, `writes` is the net-new full write set, and write-overlap/wave-map derivation is a pure function of `writes` across the spine's rows. **Three spellings; name the one you wrote and never call any of them "empty".** Key **absent**, or **present with no value** (YAML null — colon, then nothing): equivalent, both *not-yet-knowable*. Such a row is not provably disjoint from any other, so it lands in a solo wave, which then refuses at commit time until the row is filled in. `writes: []` is the opposite — a **positive claim that this row writes nothing**: it may share a wave with declared-writes rows, and is excluded from that wave's commit pathspec. **Every entry is a file.** A trailing `/` or `\` is refused by the schema (`plan-tasks.schema.json` >= 2.0.0) and by the emitter; stripping the separator strands the wave. A memo row writes nothing here (`memo.send` commits in the receiver), so it spells `writes: []`. |
| `writes_under` | array of strings | optional | Directory prefixes, each ending in `/` or `\`, for a row whose filenames are chosen at run time: a dated audit, a live run's output, a write into a growing corpus. Joins write-overlap and ordering like `writes`. The executor names the files it wrote under each prefix and the commit takes exactly those, bounded to the row's own prefixes. A row with a prefix and no `writes` reads as `writes: []`, never undeclared. A file you can name now belongs in `writes`, not here. |
| `appends` | array of strings | optional | Subset of `writes` this row only appends one entry to (a shared registry or index). Plans that only append to a path don't collide on it; an append still collides with an in-place write. |
| `reads_at_head` | array of strings | authored on every executor row (plan-author contract; `plan-tasks.schema.json` does not refuse its absence) | A **HEAD-time reference read** — the path as it stands when this row starts. **Never orders**: a sibling row that writes this same path does NOT order this row after it. Same string-array shape as `writes`. Lists the repo-relative paths the chunk must read at HEAD, including the tests that cover each write. Declare this by default for a read that is only consulted, not consumed. |
| `consumes` | array of strings | optional | The row needs another row's **output** at this path. **Orders**, exactly as legacy `reads` does: a path here that a sibling row `writes`/`writes_under` orders that writer before this row. Reach for this only where the row genuinely needs the sibling's produced content. |
| `reads` | array of strings | **LEGACY — not authored on new rows** | Ordered exactly as `consumes` is ordered (never reinterpreted as a HEAD read — doing so silently drops ordering on a plan already carrying it). A live plan's owner splits it by hand into `reads_at_head`/`consumes` when they next touch the spine; `plan-spine-check` prompts this with a non-fatal `LEGACY-READS` line. Refused by the schema alongside either `reads_at_head` or `consumes` on the same row — a mixed row has no single honest reading (`plan-tasks.schema.json` >= 3.2.0). |
| `depends_on` | array of objects | optional; **absence is a positive claim of no non-computable gate on this row** | One entry per predecessor row this task's execution is gated on — object shape `{chunk, gate_kind, note?}`, never a bare chunk-id list. Required wherever the author imposes a gate the write-overlap graph cannot derive on its own (never for write-overlap itself — the wave-builder computes that from `writes`/`writes_under`/`consumes`). Full field shape, valid `gate_kind` values, and a worked example: § Substrate-Migration Sequencing below. |
| `depends_on_plan` | array of objects | optional | One entry per chunk of ANOTHER plan in this repo this row waits on — `{plan, chunk, gate_kind}`, `plan` a repo-relative path (no `..`, no leading `/`), `gate_kind` as in `depends_on`. The emitter withholds the row, and its dependents transitively, until the named chunk is `coded`; a missing plan, unknown chunk or terminal non-coded predecessor is refused (`mise-prep-gate`: `predecessor-plan-dangling`). Not sequenced within one mise run: the dependent waits for the next. Cross-repo blockers use `external_gate`. Tripwire: `A-SAME-RUN-PLAN-DEPENDENCY-IS-NOT-SEQUENCED-WITHIN-THE-RUN`. |
| `external_gate` | array of objects | optional | Declared blockers on work owned by ANOTHER repo — one entry per blocking party. Each entry: `owner_repo` (required, bare hyphenated repo shortname; confirm the spelling with `machine-local keys | grep '^repos\.'`; never this repo's own shortname — that's an intra-plan blocker, belongs on `depends_on` — and never a session id), `condition` (required, prose — what must become true before this row executes), `closure_evidence` (optional — memo path, commit SHA, or probe naming HOW closure is or will be verified; clears nothing on its own), `cleared` (optional bool — asserts the gate IS discharged; `cleared: true` clears it outright, `cleared: false` is an explicit negative that overrides a truthy `closure_evidence`), `closure_key` (optional object, `{kind, id}` — the machine-matchable IDENTITY of what discharges the gate, `kind` one of `deliverable`\|`memo-thread`; a reader matches it against a `discharges.closure_key` block on a cross-repo memo from `owner_repo` and may propose the `cleared: true` flip, never perform it), `blocks` (optional, enum `execution`\|`ac-closure`, default `execution` — whether the gate blocks the row's execution or only a named acceptance criterion's closure). A sibling field to `depends_on`, not nested in it: an external blocker has no local predecessor row, so it cannot fill `depends_on[].chunk`. NOT for intra-plan edges (use `depends_on`) and NOT a substitute for the write-overlap gate the wave-builder computes from `writes`/`writes_under`/`consumes` (legacy `reads`). |
| `traces_to_brief` | string | **required on every non-`deferred`, open/coded row when the plan body carries a `## PM brief` section** | A substring of that section's text, after whitespace normalisation, naming the brief phrase this row serves. Checked by `plan-spine-check.py` (`trace_ok`), which reports STRUCTURAL for a row that omits it or whose value paraphrases rather than quotes. A plan with no `## PM brief` section is exempt — the checker reports an informational `NO-BRIEF` line instead. A row that can quote no phrase is scope growth: surface it in the row body rather than inventing a trace. |

**Which closure field to write.** Three fields on an `external_gate` entry look related and
answer different questions: `condition` is reader-facing prose, never machine-evaluated —
what a human reads to judge the gate. `closure_evidence` names HOW closure is or will be
verified — a probe, a path, a SHA — and clears nothing by itself. `closure_key` names WHAT
identity discharges the gate, machine-matchable and writable before the discharge happens.
`cleared: true` is the one and only clearing path, on both readers. Reaching for
`closure_evidence` to declare a gate discharged is the common mistake — set `closure_key` for
identity and flip `cleared: true` to actually clear it.

**Closure needs PM ratification — this is not a self-service escape hatch.** A row resolved to
`spun_off`, `backlogged`, or `wont_do` is a plan author cutting scope, and that cut needs the
PM's sign-off before it counts as closed. On a **governed** plan (§ Grouping Approvals below)
that sign-off lives on the plan document itself, as a `grouping_approvals` block per grouping —
`do` / `defer` / `ruled_out` — not on the individual row. `plan-coverage-checker` is a
**report-only** surface: it surfaces an unratified cut to a plan author at review time, but it
does not itself gate anything closed. The hard enforcement — the check that actually refuses to
treat a row as authorized-closed — lives in the engine's frontmatter layer
(`schema_validate.py`'s `check_plan_tasks_grouping_approval`) together with the write-guard pair
that blocks a plan-body edit from mutating its own approval state. Only a grouping carrying
`status: approved`, a non-empty `pm_utterance`, and a digest that matches a fresh recomputation
over the grouping's current membership authorizes the rows in it; a plan author toggling
`pm_approved: true` on a governed plan's row does not do this work — see the table above.

**An execution authorization is not a scope authorization.** "Handoff for execution when ready,"
an `execution_authorized_at` stamp, or any prior go-ahead on the plan authorizes *building what
the plan says* — it never pre-approves a scope decision the plan makes afterwards. A closed
disposition IS a scope decision, so it is never covered by an earlier "execute when ready."
Neither are changed deliverables. The PM's framing, verbatim:

> "sometimes EMs just think that because I said 'handoff for execution when ready' that that
> constitutes an approval of whatever the plan will become. Instead, I'd rather that deferrals get
> flagged to me, and a 'when ready' doesn't cover 'scope-shaped' items or 'deliverables changing'."

On a governed plan, that utterance is what `pm_utterance` on the grouping's `grouping_approvals`
block carries — verbatim, never synthesized or backfilled from "the PM would have approved."
`pm_approved: true` on the row itself is the pre-grouping shape: still read-tolerated on a legacy
plan, but it is a bare bool with no utterance attached, which is exactly the gap the grouping
block closes. An EM concluding the PM would have approved is the failure this whole mechanism
exists to make visible. Flag the cut and get the answer; do not infer it.

**`deferred` is legacy; `disposition` is the live vocabulary.** New plans author `disposition`
directly — a row that ships is `disposition: coded` with the shipping commit SHA in
`disposition_ref`, not left implicitly-shipped-by-absence. `deferred: true` with no `disposition`
set is treated as legacy-equivalent to `disposition: backlogged` by every live consumer
(`coordinator-harvest-deferrals`, `plan-coverage-checker`) — read-tolerance for the pre-existing
corpus, never a shape to write on a new row.

### Both-Sides Deferral Argument (`case_against`)

A candidate scope-cut row is authored `open`, carrying its argument, and only later flipped to
`backlogged`/`wont_do` once ratified. That argument is **both-sided**, not a one-sided pitch for
the cut: the case FOR (`disposition_detail`), the case AGAINST (`case_against`), and a
recommendation naming the EM's confidence and what would change it.

**This requirement is blanket, not scoped to the EM's own uncertainty.** An EM who is confident
in a cut does not get to skip `case_against` on the theory that a confident cut needs no
counter-argument — the EM proposing the cut has already decided, which makes the EM the *least*
reliable party to judge which cuts deserve the PM's attention. The field exists precisely for the
cuts the EM feels most sure about, not the ones already in doubt.

**Honest-limit clause.** The bar is the strongest HONEST case against the cut, not any case. A
strawman — a case against phrased so weakly it can't win — satisfies the field's mechanical
presence requirement while defeating the rule it exists to serve. `plan-coverage-checker` narrows
this (a specificity sub-check asking whether `case_against` names a concrete consequence tied to
the row's own surface, versus merely negating `disposition_detail`) but cannot fully close it by
grep alone — presence of the field does not settle whether the question was honestly asked. Read
the field, don't just count it.

**PM ruling — the positive clause.** An EM's case FOR deferring often rests on a constraint only
the PM can lift: cross-team alignment the EM cannot get, a resourcing call the EM cannot make.
Because that constraint is visible only to the PM, `case_against` should name specifically WHAT
would have to change and WHO could change it — not just assert that the cut is disputable. This
is exactly why the argument is put to the PM rather than settled by the EM: the PM may bring
authority to the conversation the EM does not have, so a deferral's own reason can EVAPORATE
mid-conversation rather than being cleanly ratified or rejected as recorded. That is also why the
requirement stops at showing the argument and does not extend to sealing `pm_utterance` against
it after the fact — the argument is read live, at the moment of ratification, not audited later
as a static fact.

**The n=4 rule.** At 5+ candidate scope-cut rows, the EM does not enumerate five separate
arguments. It describes the shape the cuts form, groups them into buckets, and proposes a
spinoff per bucket. A long deferral list is itself a **scope-misalignment signal** — scope drift
surfacing during investigation is normal and blameless, and the correct response is re-scoping,
not writing more documentation to justify the drift. This doctrine is descriptive, not punitive:
a plan that grows a long deferral slate found something real about its own scope, and the bucket
response is how that finding gets acted on. The threshold of 4 is **provisional** — inferred from
the PM's "I've never seen more than four," not a value the PM deliberately fixed — and should be
re-derived once `plan-coverage-checker` has counted real plans. A number whose provenance is
invisible cannot be revised by anyone who did not write it, so this paragraph is that provenance.

**The airtime discriminator.** Where the EM is unsure how much depth a given cut deserves, the
test is **load-bearingness**, not EM confidence — how much would break, or how much of the plan's
outcome would change, if the cut turned out to be wrong, not how sure the EM feels about it.

### Authoring for width

Workflows exist to maximise concurrency and minimise wall clock — a two-wide workflow is a waste,
even on a four-core box. A spine chained C1→C2→C3→...→CN runs about one wide regardless of what
the scheduler can do, because the critical path IS the whole plan. Authoring for width is a
drafting discipline, not a scheduler feature:

- **Interface-first chunk in wave 0.** Put contracts, types, stubs and schema in one small chunk
  that lands first, so every dependant builds against the contract instead of waiting on the
  implementation. This also cuts cross-chunk seam defects: a dependant coded against a landed
  interface cannot silently drift from an implementation that has not landed yet, the way two
  chunks racing against a shared, evolving shape can.
- **File-level `writes` over `writes_under`.** A directory prefix orders every row that shares it
  as one blob; a file-level `writes` lets the wave-builder see two rows in the same directory as
  disjoint.
- **`reads_at_head` by default, `consumes` only for real output consumption.** A row that only
  consults a sibling's file, never its output, orders itself needlessly behind that sibling if it
  declares `reads`/`consumes` — declare `reads_at_head` instead, which never orders.
- **Shared append-only registry** (a contracts or gate index many plans add to): rows that add to it
  declare it in `appends` (and `writes`); rows that only read it declare `reads_at_head`. A
  `consumes` on such a hub orders the reader after every writer across every plan and cycles
  against declared plan order. A hub that every plan only appends to goes once in the repo's
  `coordinator.local.md` frontmatter `append_only_paths` (comma-separated). The seam check then
  treats every writer of it as appending, with no per-row `appends`.
- **Critical path ≤ ~⅓ of dispatchable rows**, measured by `plan-spine-check`'s `WIDTH` line
  (`max=<n> critical-path=<k>/<N> share=<k/N>`). This is an authoring target, not a gate — the
  checker reports the share, it never refuses on it.
- **`## Width rationale`** is the one way to state why a spine is narrower than 3 dispatchable
  rows — required whenever `plan-spine-check` reports `max < 3` and there are at least 3
  dispatchable rows; absent that section, the flag fires (advisory, never fatal).

**Worked example.** A plan that chains 8 rows
C1→C2→C3→C5→C7, so its critical path is roughly the whole plan. Rewritten interface-first: C1
(schema/contract stub) lands alone in wave 0; C2, C3, C5 build against the landed contract and run
concurrently in wave 1, each with disjoint file-level `writes` and `reads_at_head` (not `reads`)
against C1's output; C7 (the row that actually consumes what C2/C3/C5 produce) declares `consumes`
against their `writes` and lands in wave 2. Three waves rather than five serialized rows, and the
critical path drops from "the whole chain" to two hops.

### Grouping Approvals — the live ratification mechanism

A plan's frontmatter may carry a `grouping_approvals` key. Bare presence of that key is the
**whole** discriminator between a **governed** plan and a **legacy** one — there is no
`schema_version` conjunct and no version fallback anywhere in the read path. A plan without the
key is legacy and keeps the per-row `pm_approved` gate described above, unchanged. A plan with
the key is governed, and ratification for its closed rows lives on the block, not on the row.

Three groupings, **derived** from each task-spine row's `disposition` and never stored anywhere
themselves:

- **`do`** — rows with `disposition: open` or `disposition: coded`. Live or shipped work; never
  gated by this mechanism.
- **`defer`** — rows with `disposition: spun_off` or `disposition: backlogged`.
- **`ruled_out`** — rows with `disposition: wont_do`.

Each grouping carries its own approval block: `status` (`pending` | `approved`), `approver`,
`approved_at` (a date), `pm_utterance` (the PM's verbatim reasoning — required non-empty when
`status: approved`), and `digest` (`sha256:<64 hex>`, required when `status: approved`).
Plan-level approval is the **sum** of the three block statuses, computed at read time — there is
no fourth "plan approved" field to keep in sync, because a stored rollup is a second home for a
derivable truth and the two would drift.

**The digest's scope is narrow on purpose.** It covers only the sorted set of `(row id,
disposition)` pairs for the rows currently in that grouping — nothing else. It does **not** cover
plan body prose, row order, row `body`/`disposition_detail` text, or any other frontmatter field.
Widening it to a whole-body hash is the specific regression to avoid: a whole-document digest
looks like it makes approval "more thorough," but it actually reintroduces self-certification —
whoever edits the plan can recompute and re-stamp a whole-body hash themselves, exactly as they
could a bare bool, just with more bytes hashed. The narrow membership-set digest is what forces a
fresh PM utterance whenever the *set of rows in a grouping* changes, without also invalidating
approval every time someone fixes a typo in unrelated prose.

**Presence-only is not taken bare, either.** A governed plan whose `grouping_approvals` block is
malformed, or that is missing the block a closed row's grouping needs, fails loud with a remedy
naming the grouping — it does not silently degrade to the legacy per-row gate. A malformed
governed plan is a defect to fix, not a reason to fall back.

### Harvest routing (informational — the harvest CLI owns the mechanics)

The harvest-eligible slice of `change_kind` is the project-tier subset
(`script-edit`, `skill-edit`, `wiki-append`, `wiki-new`, `hook-edit`, `agent-prompt-edit`,
`doc-edit`, `test-edit`, `code-edit`, `config-edit`, `verification`) — these route to `coordinator-queue-append --schema
improvement-queue --queue-scope <row queue_scope, default project>`. The remaining two
values (`doctrine-edit`, `snippet-sync-update`) route instead to
`coordinator-lesson-promote` (the lessons-outbox path) — the improvement-queue schema
rejects those two kinds at project scope. Harvested rows land with `status: open` (never
the queue's own `status: deferred` value — a harvested row is newly-opened work, not a
pre-deferred queue entry). **`## Anti-scope` items are never harvested**, regardless of
their `deferred`/`pm_approved` values — anti-scope is a warning about what NOT to do, not
a deferred-work candidate.

**A harvested deferral carries both sides.** The queue entry a harvest writes carries
`title`/`body`/`surface`/`change_kind`/`proposed_action` — all of which state the case FOR the
work. Without more, the moment a deferral becomes a backlog item the only surviving record is the
argument that *won* the cut, and the triager who picks it up months later inherits a one-sided
file with no way to see what was argued on the other side. `improvement-queue.schema.json` (1.2.0)
therefore carries an optional `case_against` string mirroring the task-spine field (§ Both-Sides
Deferral Argument above), so the argument survives the cut rather than stopping at the plan.

The field is **optional, and not yet populated**: the harvest CLI is owned by the control-plane
engine, not by this doctrine surface, so the schema half lands here while the population half is
requested of that capability separately. An entry written by today's harvest simply omits the
field and stays valid. Do not read the field's presence in the schema as evidence the harvest is
already filling it.

### Malformed-row disposition

**Keep the fence immediately under the `## Tasks` heading — only blank lines are tolerated between them.** The parser-locate rule (§ Machine-Parseable Task Spine above) permits ONLY blank lines between the `## Tasks` heading and the ` ```yaml plan-tasks ` fence; any non-blank content there — including an HTML review comment — makes the locator return nothing, which the harvest CLI reads as "no spine yet" and silently skips (never a loud failure). Put review/chunking comments AFTER the fence, or inside a chunk body, never between the heading and the fence.

A row missing a required field, or a block that fails `yaml.safe_load` entirely, is:

- **SKIPPED-WITH-WARNING** by the harvest (defensive parse-or-skip — one bad row must not
  abort a harvest run over an otherwise-valid spine).
- **FLAGGED** by `plan-coverage-checker` — report-only, but the surface a plan author
  actually sees at review time.

**Post-scaffold hand edits to the `## Tasks` block are Tier-2 (warn, never block)** — the same
posture the whole coordinator system applies to free-form prose-seam edits. A hand-edited
row that drifts from the schema is warned on, not rejected outright; the mechanical gates
above (coverage-checker FAIL-LOUD, harvest WARN-AND-SKIP) are what actually catch drift at
the points that matter.

### New Decision Records: writes_under, Not a Projected Filename

**A row creates a record only with a human user's verbatim quote and date in hand that state the
decision outright; if unclear, ask the PM (`A-DECISION-RECORD-IS-THE-PMS`). A spec or requirement
is a wiki page, a process rule a doctrine, guard or engine change, a gap a memo or lesson, never
a record.** **A chunk that creates a new `docs/decisions/` record does not know its
`DR-<N>` id at plan-authoring time.** `coordinator-doc-new --type decision` allocates it at scaffold time
(`coordinator_core/ops/docgen/dr_allocator.py::allocate_dr_number`, the engine's own copy) — the
one allocator that reads BOTH existing filenames and frontmatter `id:` fields. Never project a number with a hand-typed
probe (`ls docs/decisions | grep -oE 'DR-[0-9]+' | sort | tail -1` and variants): a lexical `sort`
returns the id that sorts last, not the highest, and even a correct probe races every concurrent
plan landing on the same projection.

So a task-spine row that creates one MUST declare `writes_under: ["docs/decisions/"]` (see the
field table above) — the "filenames chosen at run time" case it exists for — never a `writes:`
entry naming a guessed filename. `writes:` freezes at spine-emission time; a guessed filename
frozen there diverges from the allocator-assigned one, and the committer refuses the undeclared
path as a pathspec divergence. Prose in the row cannot widen a scope emission already froze.

### App Router Dynamic Segments: Name the File in writes:

A Next.js App Router path (`src/app/(main)/players/[slug]/page.tsx`) names a concrete file, not a
glob, even though it carries `[`/`]`/`(`/`)` — declare it directly in `writes:` and keep
file-level collision detection. The emitter's pathspec derivation (`inventory_mint.is_glob_pathspec`,
`pathspec.py`) treats a bracket or paren confined to a WHOLE path segment — a dynamic route
segment (`[slug]`, `[...slug]`, `[[...slug]]`) or a route group (`(main)`) — as literal, never as
glob metacharacter; only a bare `*`, `?`, or a bracket/paren that spans more than one segment or
is unbalanced is refused as an unbounded pathspec. The committer receives the path with git's own
`:(literal)` pathspec magic prefixed automatically, so git's default glob-reading of `[`/`]`
never disagrees with this classification.

Fall back to `writes_under: ["app/<route>/[param]/"]` only for the ordinary "filenames chosen at
run time" case (see New Decision Records above) — never merely because the filename contains
brackets. If a footprint entry's brackets/parens are NOT confined to a whole segment (a stray
`[` mid-segment, or a shape this rule does not recognize), an explicit `:(literal)`-prefixed
entry is also accepted.

## Substrate-Migration Sequencing

When a plan introduces a layout change (directory shape, file naming, schema location, persistence path) that a downstream producer depends on, the layout-creation work MUST be its own explicit task that lands BEFORE the producer task — not assumed to "exist by the time the producer runs." Plan-documented and reviewer-approved layout invariants do not guarantee runtime existence; the executor for the producer task will hit `ENOENT` / `IsADirectoryError` / `FileNotFoundError` at first run and the recovery shape (create directory inline, fall back to old path, etc.) is exactly the silent-pick footgun this rule prevents.

**Procedure at plan-write time:**

1. Walk every layout assumption the plan makes (new directories, new schemas, new persistence paths, new registry entries, renamed/moved files).
2. For each, ask: *does this exist at the moment the producer task runs?* If "yes, because Task K creates it" — Task K must precede the producer task explicitly, declared on the producer's `## Tasks` row via `depends_on` (`plan-tasks.schema.json`, ≥ 1.5.0). It is an array of objects, one per predecessor — a producer with three predecessors carries three entries — and each entry names its gate kind, because a bare chunk-id list would force the EM to re-derive the kind from prose at execute time:

   ```yaml
   - id: C7
     title: Emit the projection into the new layout
     change_kind: code-edit
     surface: coordinator_core/projection/
     depends_on:
       - chunk: C3
         gate_kind: output-consumption-runtime
         note: C3 creates state/projections/ — C7 opens it at first run.
       - chunk: C4
         gate_kind: output-consumption-runtime
         note: C4 lands the schema C7 validates against at runtime.
   ```

   A layout artifact that must EXIST when the producer *executes* is `output-consumption-runtime`, not write-overlap — the two chunks need not write the same file at all. Use `epistemic-premise` only for a predecessor that decides whether this row should exist. Do **not** hand-declare `file-write-overlap`: it is computed from the write-target graph (`skills/execute-plan/SKILL.md` Phase 1.6), and a hand-written copy is a second source of truth free to desync. `output-consumption-content` and `contract-change` are not writable here either — Phase 1.6 requires both to downgrade to concurrent-with-pinned-interface, so pin the interface in the consumer's body instead of declaring an edge. If the predecessor is owned by ANOTHER repo rather than a row in this plan's spine, `depends_on` cannot express it at all — use `external_gate` instead (`plan-tasks.schema.json` ≥ 1.8.0, § Machine-Parseable Task Spine above).
3. If "yes, because the substrate is naturally present" — grep the substrate to confirm. Don't assume; tests in CI run on clean checkouts.
4. If the answer is genuinely "no, the producer creates it" — that producer task's spec MUST include the creation step explicitly. Not a side-effect, not "it'll mkdir as needed" — an explicit step in the task body.

**Non-discriminating reviewer rationale is the warning sign.** When a reviewer's rationale for accepting a layout decision is true of multiple shapes (e.g., "PersistentClient needs a directory" — true of both old and new shapes), the reviewer didn't actually pick the right shape; they ratified a non-decision. Plan reviewers should be asked: *what about your rationale would change if we picked the OPPOSITE layout?* If the answer is "nothing," the rationale is non-discriminating and the layout decision isn't actually grounded in this review. Re-decide explicitly, or flag the decision as deferred.

**Default-RETIRE is lazy when an axiom assigns production capability to a specialist repo.** When an axiom assigns a domain to a specialist repo, it assigns *production capability*, not just receive-side responsibility for existing artifacts. The correct default disposition for types the specialist doesn't yet produce is PORT (specialist authors the missing producers); RETIRE is the override case requiring explicit per-type justification of why coverage isn't lost. Defaulting 39 specialist-only chunk types to RETIRE because the specialist lacked producers was the documented error; PM corrected it hard.
