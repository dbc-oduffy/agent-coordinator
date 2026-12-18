# Plan-Deviation Reconciliation


A plan document is a **forecast**. `/distill` crystallizes ALLOWLIST sections of that forecast
into evergreen wiki entries. Without reconciliation, a deprecated forecast shape — a function
signature that changed, a decision that was reversed, an API contract that shipped differently —
becomes the canonical record when distill runs. `/workstream-complete`'s `plan-vs-reality-reconcile` judgment point closes this gap by
reconciling forecast→reality **at the source**, upstream of distill, so the shipped shape
crystallizes and the deprecated forecast does not.

---

## Two Contact Points

| Step | Role |
|------|------|
| `/workstream-complete`'s `plan-vs-reality-reconcile` judgment point | **Writer** — corrects the plan doc in place via `(was: <plan-forecast>)` ALLOWLIST annotations. The `## Deviations` audit table is **NOT AUTO-APPENDED**; historical archived plans may carry one. |
| `/distill` Phase 5a | **Consumer** — extracts `[SUPERSEDED]` nuggets from corrected ALLOWLIST sections. Drops any legacy `## Deviations` table as `[EPHEMERAL]` (backwards-compat for archived plans). |

These are the only two contact points. `/handoff` does not reconcile (mid-flight: the deviation
set is not final). `/merging-to-main` and `/workday-complete` do not reconcile (downstream of the
seam that already reconciled at workstream-complete).

**Status-stamp note:** Step 2.4 now also stamps `status:` → `implemented` on the governing plan via `archive-stamp-cli stamp-plan-implemented <plan_path>` () — guarded (only non-terminal source statuses flip; no-op otherwise). This is a header-agreement stamp, not a distinct reconciliation mechanism — see `docs/wiki/coordinator-tripwires.md § STAMP-PLAN-STATUS-ON-SHIP`.

---

## In-Place ALLOWLIST Correction

When the implementation deviated from what the plan's ALLOWLIST sections (Decisions Made, API
Contracts / Function Signatures, Sequencing) forecast, the EM corrects the affected item in place
using the `SHIPPED:` annotation:

```
SHIPPED: <what actually shipped> (was: <plan forecast>)
```

**Examples:**

- `SHIPPED: POST /api/v2/runs (was: POST /api/v1/runs)`
- `SHIPPED: reconcile_plan_doc(plan_path, session_ctx) (was: reconcile_plan_doc(plan_path))`
- `SHIPPED: Step 2.4 fires after Step 2 as a micro-chain (was: Step 2.4 is a sequential-gates peer)`

The `(was: Y)` half is inline supersession provenance — it records what was displaced, not a
live decision. What crystallizes into the wiki is the shipped `X` half: Phase 1 extracts the
corrected line as a `[DECISION]` nugget whose decision *is* `X`, so `Y` cannot crystallize as a
competing decision. (Distill's standalone `[SUPERSEDED]` nugget class is for a *later artifact
reversing an earlier one* — it is not auto-derived from the inline `(was:)` syntax; the loop does
not depend on that tagging.) Verbose deviation reasons live in git (`last_verbose_sha`) and the archived spec's
verbatim-trimmed ALLOWLIST section.

**No-deviation case:** if nothing deviated, the ALLOWLIST sections need no annotation. Step 2.4
is a no-op in that case — do not manufacture corrections.

---

## Acceptance Criteria Table Deviations — Handled Differently

AC tables in plans are optional prose artifacts for review context. Their Criterion and Status
columns should be treated as **read-only after the plan is authored** — free-text mutation
of those cells corrupts the structured record that reviewers and the post-ship narrative rely on.

When an AC shipped differently from what was forecast:

1. **Status column** — change to `shipped-differently` and add a one-line note naming what shipped
2. **Substantive delta** — record in the Decisions Made section's `(was: <plan-forecast>)` ALLOWLIST annotation

The Criterion cell remains as authored. The Decisions Made `(was: ...)` annotation is
the narrative record; the AC table carries only the status signal.

---

## Partially-Met Acceptance Criteria — Split+Route Decomposition Norm

*Source: PM ruling, replacing the struck `ac_reconciliation` payload shape (a recorded
per-criterion "partially met" state) as too squishy — a norm, not a mechanism.*

A partially-met acceptance criterion is decomposed into a met unit and an unmet unit, AND the
unmet remainder MUST BE ROUTED — to improvement-queue, bug backlog, spinoff plan, or an explicit
won't-do. A split with no routed remainder is the SAME EVASION as "partially met," just
reformatted: splitting without routing is gameable in exactly the direction that looks good —
decompose until everything achieved reads as a met criterion and everything else sits in an
unrouted box, and the met-count always looks favorable. The obligation is routing, not merely
splitting; state it that way or the doctrine ships only the gameable half.

**Illustration (not the whole norm):** a 10k goal where 9k was run and the rest walked is not
"partially met." It is a met 9k goal plus an unmet 1k goal (9+1), with the unmet 1k then routed
somewhere.

**Graceful degradation — the norm does not force manufactured sub-criteria.** A genuinely atomic
criterion (e.g. "the migration is atomic") has no partial-credit shape to split into. It does not
decompose; it stays one box, unmet, and is routed as-is. This is not an escape clause carved out
of the norm — the norm simply does not apply where there is nothing to split. Both halves — the
routing obligation and the atomic case — are mandatory in any application of this norm; applying
only one ships only the gameable half.

---

## `## Deviations` Section Format

**(Legacy / historical only — not auto-written at `/workstream-complete`'s `plan-vs-reality-reconcile` judgment point.)** Historical archived plans may carry a `## Deviations` table from before retirement; `/distill` drops them as `[EPHEMERAL]` for backwards-compat. Do not hand-author new ones — forecast-vs-shipped reconciliation happens entirely via the `(was: <plan-forecast>)` ALLOWLIST annotations above.

**Heading:** exactly `## Deviations` (no variants).

**Format:**

```markdown
## Deviations

| deviation | reason | commit |
|-----------|--------|--------|
| <brief description of what shipped vs forecast> | <why> | <short SHA or "n/a"> |
```

One row per deviation. Keep descriptions brief — verbose context lives in the commit message
(cited via the commit column) and the archived spec. The section is **provenance-only audit
material** — it is intentionally non-crystallized and `/distill` drops it as `[EPHEMERAL]`
without re-homing its rows.

**`/distill` exemption:** `## Deviations` is the first and only exception to distill's
unconditional re-homing scan for DENYLIST sections. The exemption is bounded to headings that
exactly match `## Deviations`. All other DENYLIST sections retain the unconditional re-homing
scan. The crystallized equivalent of each deviation row already lives in the corrected ALLOWLIST
section (`SHIPPED: X (was: Y)`) — the `deviation/reason/commit` lines add audit depth, not new
facts, and are intentionally non-crystallized.

---

## Proportionality — When Step 2.4 Fires

Step 2.4 is **conditional**: it fires only when a governing plan or spec exists for this session's
work (reusing Step 2.9's existing predicate). Sessions with no governing plan skip Step 2.4
entirely. Do not invent a plan to reconcile against.

This keeps the gate proportional per `docs/wiki/ceremony-calibration.md`: plan-governed sessions
get a reconciliation write-back; organic fix/doc-touch sessions see no added ceremony.

---

## Distill Behavior Summary

| Section type | Distill fate |
|---|---|
| Corrected ALLOWLIST (contains `SHIPPED: X (was: Y)`) | Crystallizes the shipped shape `X` as the live `[DECISION]`; `(was: Y)` rides along as inline supersession provenance (NOT auto-tagged `[SUPERSEDED]` — that nugget class is for cross-artifact reversal). The forecast `Y` never crystallizes as a competing decision. |
| `## Deviations` table | Dropped as `[EPHEMERAL]`; no re-homing; does not trigger negative-AC halt |
| Uncorrected ALLOWLIST sections | Crystallize normally (no deviation, no annotation) |

---

## Distill-Forked Open DRs — Reconcile Against Shipped Reality

*Source: project-rag-ue-addon. [universal]*

`/distill` crystallizes plan ALLOWLIST sections into wiki entries. When a plan has an "open DR" or unresolved decision recorded in an ALLOWLIST section, distill may crystallize it as an *open question* in the wiki — even when the implementation already resolved it in code. The distilled wiki then carries a stale "open" marker for a decision that shipped months ago.

**Rule.** Before treating a distill-forked DR as genuinely open, reconcile it against shipped reality: grep the codebase for the decision's subject, check the git log for commits that settled the question, and read the relevant `(was: <plan-forecast>)` ALLOWLIST annotations in the source plan (or the legacy `## Deviations` table on an older plan). If the current code answers the question, update the wiki entry in-place (remove the "open" marker, write the actual decision) — do not defer as a "separate triage item." An unreconciled "open" DR in a wiki is doctrine rot that misleads future reviewers and prior-art checkers.

## Spinoff Fix-Slates Are Forecasts Too — Reconcile Against Recently-Shipped Sibling Plans at Pickup

The opening framing — *a plan document is a forecast* — applies with equal force to a **spinoff
handoff's proposed fix-slate**, and the reconciliation contact point is different: it fires at
**pickup**, not at distill. A spinoff authored today can be substantially obsoleted by a concurrent
sibling migration that lands between spinoff-authoring and pickup. A real instance: a handoff
prescribed "patch 4 shell scripts," but a sibling plan had already shipped the fleet-op wiring and
the keystone bug was engine-resident (fixed via memo) — reading the cited scripts plus the git log
for recently-landed plans collapsed the work from a rewrite to one selector hole plus cleanup.

**Rule.** At pickup, before executing a handoff's fix-slate, grep `docs/plans/` (and `git log`) for
recently-committed work touching the handoff's scope. Reconcile the slate against what already
shipped — do not execute the forecast as written when reality has moved underneath it. This is the
pickup-time cousin of § Distill-Forked Open DRs above: both refuse to action a stale forecast
without first checking shipped reality.

## Merge-Time Reference Stranding — Distinguish Fix-Locus Error from Real Staleness

<!-- provenance: run 2026-08-06-14h38, nugget c7-042 -->

*Source: 2026-07-25-adhoc-5e7a7d.md*

Merging several plans together can strand inbound references (dependency edges, cross-plan
pointers) that look broken at first pass but are not evidence of staleness. In one instance,
merging four plans stranded roughly 55 inbound references; triage found the largest class was
**fix-locus error** — dependency edges correctly named stubs that were still alive, just
relocated by the merge — not genuine forecast/reality drift. Only four stub pointer lines
actually needed moving to a new location.

**Rule.** When a merge strands a batch of references, do not treat the whole batch as deviation
to reconcile via `(was: <plan-forecast>)` annotations. First classify: is the referenced stub
still alive (fix-locus error — just update the pointer) or genuinely gone/changed (real
staleness — reconcile per the ALLOWLIST correction pattern above)? Conflating the two inflates
the reconciliation workload and risks manufacturing corrections for content that never actually
deviated (see § Proportionality above — do not manufacture corrections).

## Reconciliation Can Surface Live Decision Collisions — Narrow Scope, Don't Force Through

<!-- provenance: run 2026-08-06-14h38, nugget c7-054 -->

*Source: 2026-07-26-stale-bin-plan-repair-sweep-54dacd.md*

Repairing a stale reference or handoff axis during reconciliation can surface a genuine design
collision with a ratified decision record, not just a mechanical pointer fix. One instance: repair
of an `abandoned-to-closed` handoff axis surfaced that the axis, if repaired as originally
proposed, would drive the engine repo into re-divergence from the lifecycle vocabulary. The resolution was not to force the
original repair through — the axis was narrowed to the plan/initiative/goal axes only, and the
narrowed scope was verified isolated from the lifecycle vocabulary collision before landing.

**Rule.** When a reconciliation repair collides with a ratified decision, narrow the repair's
scope to what's provably isolated from the collision rather than overriding the decision inline.
A reconciliation task is not license to relitigate a DR — surface the collision, narrow, verify
isolation.

## Duplicate Plans Merge Rather Than Retire — Preserve Disagreements as Open Questions

<!-- provenance: run 2026-08-06-14h38, nugget c7-041 -->

*Source: 2026-07-25-adhoc-5e7a7d.md*

When plan reconciliation uncovers confirmed duplicate plans (same work forecast twice, e.g. an
mcollab/oaxis plan pair), the default disposition is **merge, not retire** — retiring one twin
loses whatever unique context it carried. One sweep merged four confirmed duplicate pairs this
way. Where the merged pair's authors had reached different design conclusions, those five
disagreements were preserved as **open reviewer questions** in the merged plan rather than
silently resolved in one direction — silent resolution would have destroyed the losing side's
reasoning with no record it ever existed. One pair merged against the prevailing direction: the
nominal survivor was externally gated (blocked on an outside dependency) while its twin was
immediately dispatchable, so the dispatchable twin's content became the merge target even though
it was not the "nominal" survivor.

**Rule.** Merge confirmed duplicate plans; do not retire one to save effort. Preserve genuine
design disagreements as open questions for reviewer resolution rather than picking a winner
silently. When one twin is externally blocked and the other dispatchable, prefer the dispatchable
twin as the merge target regardless of which was "nominal."

## Re-Running Pre-Flight Sidecars Can Flip a Verdict — Don't Trust a Stale "Passed"

<!-- provenance: run 2026-08-06-14h38, nugget c7-043 -->

*Source: 2026-07-25-adhoc-5e7a7d.md*

A plan marked COMPLETE can be carrying stale pre-flight sidecar verdicts that were treated as
"passed" but never re-run against current substrate. Re-running two such sidecars flipped the
plan's status from COMPLETE to BLOCKED: the re-run exposed ten substrate rows marked verified
against files that had already been deleted three days earlier. The plan's own "supposedly
complete" sweep had covered itself — it had not re-checked its own verification claims against a
moving substrate.

**Rule.** Do not treat a pre-flight sidecar's recorded verdict as durable truth — re-run it before
trusting a COMPLETE status, especially when substrate (files, rows, artifacts) could have moved
since the verdict was recorded. A plan claiming completeness is itself a forecast subject to the
same reconcile-against-shipped-reality discipline as any other ALLOWLIST section.

## The Highest-Yield Check Is Reading the Whole Plan, Not Another Gate

A reconciliation pass against one large, carefully-evidenced live plan found fourteen defects in a
day, and **none of them needed new information** — every one was a claim someone had already
written down, still true when written. A recorded fact has no expiry, no owner, and no mechanism
that re-checks it, so a plan accumulates confidently-stated history that reads exactly like current
state. Ranked by what actually found each defect, highest yield first:

1. **Reading the plan end to end** — highest yield by a wide margin (nine of fourteen defects in
   the specimen). Nobody had done this since the plan grew past its original size; every session
   arrived, read only its own chunk, and left. The recurring shape this surfaces: the narrative
   prose and the plan's own machine-readable spine (its chunk/AC records) drift apart, always in the
   same direction — the narrative gets updated, the spine does not — so an AC can read DISCHARGED in
   prose while its owning chunk's structured status still reads open, or a chunk can carry a "this
   is a trade" framing after the finding that established it as a pure gain.
2. **Running the thing instead of reading its table.** A quoted pass-rate or coverage figure can be
   a day stale and simply wrong when re-run; re-running is cheaper than trusting the quoted number.
3. **Checking the artifact the code actually writes** — a live outage was invisible in every test
   and obvious in one look at the log file the affected code writes; nothing had looked at it.
4. **Mapping every AC to its owning chunk's live disposition** — the plan's own recommended check,
   never taken up on, which finds orphaned ACs whose owning chunk shipped, stalled, or was dropped
   without the AC's status ever being touched.

**Rule.** The cheapest intervention when a plan has been live long enough to accumulate this kind of
rot is not another gate — it is periodically reading a live plan whole and checking its load-bearing
claims against the system, in that yield order. This is not claimed to scale to every plan in a
large corpus; it is claimed to be the highest-yield single pass available on a plan that has grown
complex enough that no one has read all of it in one sitting.

## Companion Doctrine

- `/workstream-complete`'s `plan-vs-reality-reconcile` judgment point — the writer; see `skills/workstream-complete/SKILL.md`
- `/distill` Phase 5a — the consumer; see `commands/distill.md`
- `docs/wiki/planning/writing-plans.md` § Plan Document Lifecycle — plan authors: forecast-vs-shipped reconciliation uses `(was: <plan-forecast>)` ALLOWLIST annotations; `## Deviations` is not auto-written
- `docs/wiki/ceremony-calibration.md` — proportionality calibration

## Negative-Search Before Drafting

Before committing to a prescribed shape, run a negative search to surface prior decisions that argue against what the plan proposes to introduce or restore.

**No-fabrication branch — predicates citing fields must grep the field first.** A plan or predicate that asserts on a frontmatter key, env var, config field, or schema column without grepping for the literal name is fabrication, not verification. Extends the no-duplicate dimension into no-fabrication: *does the named field exist on disk?* Before writing any trigger gate, abstain condition, or rule that references a structured data field (`outcome:`, `status:`, `kind:`), grep the schema definition (e.g., `schemas/handoff.schema.json`, frontmatter validator) and quote a file:line citation. Absence of a grep citation against the schema is a plan smell. Empirically, a pre-flight checker's plan trigger-gate cited a non-existent `outcome: failed` field on a handoff schema (the actual enum was `active | consumed | superseded`); the gate would have fired on EM mood, not signal. See `coordinator/docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md` § Premise-Pass Discipline (`no-fabrication`).

1. **Identify the central nouns/abstractions** the prescription introduces or restores (e.g., a pattern name, an architectural layer, a specific tool or verb).

2. **Search for those nouns paired with prohibition vocabulary.** Grep `state/lessons/` and `docs/wiki/` for each noun alongside: `do not`, `never`, `tear down`, `deprecated`, `forbidden`, `removed`, `do NOT`. `bin/query-records` is also useful here for frontmatter-indexed records.

3. **If a prohibition exists, the plan must do one of two things:**
   - **(a)** Acknowledge the prior decision in §1 Objective and explicitly justify the reversal — with reasoning that engages the original argument, not merely reasserts the new direction.
   - **(b)** Recuse the prescription and choose a different shape that does not conflict with the prior decision.

4. **Reversal-verb hint:** If §1 Objective uses any of `restore`, `reintroduce`, `reconstitute`, `undo`, `re-add`, or `bring back`, the plan author should *consider suggesting* a staff-session to the PM before approval. This is a suggestion only — the PM owns the call. Frame it as: "This plan reverses prior direction; PM may want a staff-session before approving execution."

5. **External-doctrine proposals — independent location-challenge.** When a peer audit or external review recommends a fix, never adopt the proposed *location* uncritically — proposals frame fixes from where they noticed the problem, which is rarely the cheapest place to apply them. Run an independent location-challenge before drafting: would an upstream surface (producer skill, hook, dispatch template) prevent the class of problem more cheaply than the proposed downstream patch?

**Index/overview doc enumeration is NOT authoritative on a target file's actual headings.** Before dispatching against a named section in a multi-file refactor keyed off an overview or pipeline doc, grep the target file's own headings (`grep -nE '^#+ ' <target-file>`) and confirm the section exists. A PIPELINE overview lists phases; it is not a manifest of any one file's internal section structure. Full treatment: `docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md` § Index/Overview Docs Are Not Authoritative.

**Versioned-token plans must name the axis, not just the token.** When multiple distinct version concepts share a token spelling (e.g. three `SCHEMA_VERSION` constants — DDL/on-disk, consumer-graph, addon-protocol — coexisting in one tree), a plan that bumps "the SCHEMA_VERSION" without naming *which axis* will edit the wrong one or all three. Grep the literal token, enumerate every definition site, and state in the plan body which axis the change is on. This is the no-fabrication discipline applied to ambiguous-token identity, not just field existence.

**Read the LANDED schema for a cross-artifact id-prefix contract — never guess the prefix in a plan.** A plan that references another artifact's id prefix (goal-id, plan-id, session-id) must read the prefix from the *landed* schema before writing any well-formedness regex or field-shape table against it. Guessing the scheme (`gol-`/`g-` for goal-ids) ships a plan whose C-rules and regexes are wrong from the outset — even when a gating precondition later forces the executor to catch it, the plan should never have carried the wrong prefix. This is the no-fabrication discipline (§ above) applied to identifier *shape*, not just token spelling or field existence: grep the schema (`schemas/<artifact>.schema.json`) and quote the actual scheme. Empirical case: a spinoff-provenance plan speculated `gol-`/`g-` across its field-shape table and C2 rule; the landed `goal.schema.json` scheme was `goal-<slug>` (kebab, no enforced regex).

**Plan-substrate CLI verification via `--help` / argparse grep.** When a plan cites a script's CLI flags, require a `--help` excerpt or `argparse.add_argument` grep in the plan body — source-range inspection misses the actual surface. Reviewing the source file for argument *definitions* is insufficient; flag names surfaced to callers are in the `add_argument` call strings, which may differ from internal variable names. The Staff Engineer-level reviews have missed invalid flags this way (empirically, `--source engine --authority engine` cited in a plan were not valid flags).

**Remediation prose must name a command that BOTH exists AND performs the named action — verify existence *and* behavior.** When a plan's gate, runbook step, or recovery clause tells the executor to do something via a named slash-command, flag, or script ("stop the daemon via `/doctor --fix`", "reset state with `--clean`"), grep that the named primitive exists AND read what it actually does before hard-coding it. Existence is half the check: a primitive can exist and do the *opposite* of the named action. The 2026-05-30 case: a plan gate said "stop the daemon via `/doctor --fix`" — but no daemon-stop `--fix` existed, and the real `--fix` *restarts* the daemon, so the remediation would have done the reverse of what the gate intended. This extends the `--help`/argparse existence check above with a behavior check: confirm the primitive's effect matches the verb the prose assigns it. Prefer naming a dedicated script with a single unambiguous effect over a composite verb (`--fix`, `--repair`, `--reset`) whose behavior is broad and unconfirmed.

**Grep existing test fixtures before prescribing new ones.** Plan-write substrate verification must `ls tests/_*_fixture.py` and `grep -l "<symptom symbol>" tests/conftest.py tests/_*_fixture.py` before prescribing a NEW fixture. Canonical fixtures frequently ship before the plan that needs them — a plan that authors a duplicate fixture wastes executor time and creates a drift surface between two near-identical helpers. Rule: if a match exists, cite it as the canonical fixture; if absent, scaffold a new one. The fixture search is the same no-fabrication / no-duplicate check applied to the test layer.

**Verify prereq-cited banks/baselines with a dry-scorer/dry-validator pass before consuming downstream.** Handoff prereqs naming a specific class of artifact (smoke bank, graded bank, scored baseline) need a dry pass before leg 1 of the consuming workstream runs end-to-end. Without the dry pass, the consumer silently operates on a mismatched input class and produces subtly wrong outputs that pass all structural checks.

**Registrar-bound callables read like globals — grep the registration shape before asserting invocation counts.** Before drafting a plan whose fix slate cites N invocations of a callable like `foo()`, grep the registration shape (`def register_*`, FastMCP `register_*_tools`, FastAPI `Depends`, pytest fixtures) for `foo` as a *parameter* — a global-looking identifier at a call site may be bound at registration time by production wiring (e.g. `register_live_tools(mcp, get_project_root, …)` bound to `lambda: _effective_project_root()`). Grepping the literal name confirms the name *exists*, not what it *resolves to*; read the production call site that constructs the registrar args. plan-coverage-checker misses this — it verifies token presence at cited lines, not the symbol's binding. (Empirically, a plan asserted "10 boot-pinned `get_project_root()` sites" that were already parameter-bound and correct; it would have shipped a duplicate of already-shipped code.)

**Content-migration inbound-link greps must enumerate every citation form.** For any cross-repo / mass-delete content migration, the inbound-link grep pattern MUST enumerate all three markdown ref shapes per target — absolute (`docs/wiki/name.md`), bare-name (`name.md`), and self-relative (`./name.md`) — not just the absolute-prefix form. Markdown ref resolution is per-source-file relative, so the same target appears in 3+ shapes across the tree; a writer-mental-model grep ("how the path appears in MY edits") misses the reader-mental-model shapes. Empirically, an absolute-prefix-only grep let 25 broken links escape to the final gate on one such migration.

**When porting a pattern from a reference impl, verify every flag, path, and command-name against the TARGET repo.** Reference implementations carry environment-specific tokens — flag names, path conventions, command-name aliases — that are correct for the reference but may not exist in the target. Before dispatching an executor based on a reference-impl port, grep the target repo for each flag and path cited in the plan to confirm they exist there. Operator-doc attribution (e.g., which skill or hook owns a phase) must come from the target's live routing table, not from the reference's documentation.

**Deleting a vendored or shared constant requires grepping its re-export (back-compat shim) sites, not just direct importers.** A `from module import CONST` grep finds direct importers; it does not find modules that re-export the same constant for backward compatibility (`from original import CONST; __all__ = ["CONST"]`). A re-export shim hides the deletion's blast radius — downstream consumers of the shim break silently after the delete lands. Before any constant-or-symbol deletion, grep for the literal name in `__all__`, `from X import Y as Z`, and `importlib.import_module` patterns across all modules, not just the primary call sites.

**Durability assertions over a multi-writer file must enumerate ALL writers.** An assertion like "this file is durable across restarts" is quantified over every path that can write or overwrite the file. Single-writer coverage of a multi-writer surface produces a silently-false durability claim: if any writer resets the file, the durability contract is broken regardless of how careful the one covered writer is. Before asserting durability, grep for every writer of the target file (open for write, atomic rename, truncate+write) and enumerate them in the plan body.

**A policy-activation or value-relocation change that looks like a 2-file edit is usually an N-consumer + co-writer sweep — enumerate both directions at plan-write.** Two change shapes hide their real blast radius behind a small surface:

- **Monkey-patch passthrough → active policy.** When a patched API shifts from passthrough to enforcing a policy, every existing caller of that API becomes a new policy consumer. Grep every direct caller of the patched API (e.g. `git grep 'chromadb.PersistentClient'`) and check each against the new policy; add the call-site audit as a substrate-findings bullet. Treat "monkey-patch policy change" as a plan-coverage trigger to enumerate the patched-API call-site set as the oracle.
- **Untracking a machine-specific value from a shared tracked file.** A value in a shared file has N readers AND M writers. Moving it breaks any reader still pointed at the old file, and risks a clobber if a full-rewrite writer drops a co-tenant table. Grep every reader AND every writer, classify each as moved-key vs stays, and check install ORDER between co-writers — a later full-rewrite writer must preserve the earlier writers' tables.

**Vocabulary substitution instructions must be verified against the authoritative project glossary before mass-rename dispatch.** When a brief instructs X → Y vocabulary substitution, grep the project's `CONTEXT.md` (or canonical glossary document) first. The glossary may already reserve Y for a different concept, making the substitution a collision; or it may list X as a deprecated alias that maps to a different canonical term than Y. A mass-rename dispatched against an unverified substitution ships the collision into every occurrence. Require a glossary-diff step in the plan before any rename wave.

**Grep-absence ACs must target the specific marker, not a broad substring.** An AC asserting something is GONE (`sh:! grep -qi <phrase> <file>`) must match the literal retired marker, not a substring that legitimately survives elsewhere in the file. A broad substring false-positives on an unrelated pre-existing line that happens to contain the same words (e.g. `! grep -qi transitional <file>` tripping on a pre-existing "Accepted transitional cost" comment) and would fail a correct deliverable. Write the grep against the exact retired heading or sentinel text, not a word that recurs in legitimate prose.

**A retirement's name-grep AC is scoped to live wiring, never bare string presence.** "This grep returns no hits outside docs/" reads as a completeness oracle and is the AC most likely to contradict another one: an uninstall/cleanup AC that must match the retired name to find what it removes, or a chunk that leaves the name in a comment or docstring recording the retirement. A name grep cannot tell live wiring (declarations, dispatch arms, phase names, env-var reads, imports) from prose about its absence. Before ratifying, read the grep AC against every other AC and every chunk body; if any requires writing the name, the criteria are mutually unsatisfiable and the grep needs narrowing at authoring time. Prefer a structural oracle that already exists (phase absent from every registry leg, a retired flag exiting non-zero, a doctor probe returning PASS).

**Vacuous-true is not an AC pass.** When an acceptance criterion turns out vacuous at close-out time — the seam it was designed to exercise has moved, or the criterion reduces to a trivially-satisfied structural check — either re-anchor it to the moved seam or surface it as a stub-quality finding. A criterion that passes because nothing is checked is not evidence of correctness; it is evidence of an unverified requirement. The plan-coverage-checker's "vacuous-pass" bucket is the mechanical signal; the resolution is always re-anchor or open-finding, never mark-closed.

## Fix-locus discrimination

**Green — this is the right layer to patch.** Planner has identified the upper-layer registry/dispatch/extension site by `file:line` (one level above each proposed edit site) AND can name a concrete reason patching the upper layer is wrong (registry already gates this case; upper layer is closed contract; upper layer is hot-path with unrelated callers).

**Red:** planner cannot articulate why the upper layer is the wrong locus, OR the upper layer already has the gate type the patch would re-implement at the call site.

**Action on red:** loop back to Tier 1–3 investigation on the upper-layer mechanism before drafting the plan body.

**Worked example** — 2026-05-19 python-first-class-corpus-closure plan, the Director of Engineering standalone review F1/F2/SI-1:

- **(a) Patch-shaped fix as proposed:** threshold patch inside `consumer_runner.py:547` (`_run_embed_cpp_chunks`) — skip chunks below threshold inside the embedder.
- **(b) Upper-layer surface that should have been amended:** the `run_consumers()` substrate-applicability gate one level up — refuses to dispatch the embedder when no applicable substrate exists, making (a) redundant and fragile.
- **What would have flipped green→red:** identifying (b) by `file:line` during Branch B would have returned Red — forcing Tier 1–3 investigation before the plan body was drafted. Instead, the prior checklist returned all-green on a patch-shaped plan where an upper-layer refactor was correct.

**Failure mode prevented:** the prior checklist returning green while the plan is patch-shaped at a call site where an upper-layer gate exists or should exist.

**Cross-references:**

- `coordinator/docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md` § Plan-Time Verification Checklist, "Audit symptom is correct; locus may be wrong" — conceptual ancestor, firing at investigation time.
- `coordinator/docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md` § Plan-Time Verification Checklist, "Reviewer rationale must discriminate chosen shape from alternatives" — analogous discipline at review time.

Fix-locus discrimination fires **between** them: at plan-author time, after substrate verification, before the first task is drafted.

**Protocol-tier semantics aren't a default to flip — multi-tier resolvers make every "default change" a contract break.** When a plan proposes to "change the default" on a stringly-typed dispatch slot (a routing key, a verdict enum value, a kind tag), grep the resolver before approving. If resolution is multi-tier — exact-match plus an umbrella/glob/group fallback, or any layered cascade — the affected token is at protocol altitude: every existing producer encodes assumptions about which tier their token resolves on, and a "default" flip silently re-routes those producers without their authors' knowledge. The right shape is almost never a default change; look for an `accept-with-nag` analog already in the codebase (the dispatch still routes the legacy way, but a one-shot warning surfaces the migration). Surface multi-tier resolution to the reviewer at plan altitude and reframe the chunk as a recommendation/nag rather than a default swap.

**Reference-plan prose is hypothesis; the shipped manifest is truth.** When mirroring an existing artifact's disposition — "do what plan X did for case Y" — grep its *shipped* manifest (probe block, test ID, config file, hookspec entry) plus the runtime behaviour, not the prose of the cited plan. The reference plan's stated disposition can diverge from its own shipped artifact (a late chunk amended the manifest after the body froze; a follow-up DR overrode the original framing; a corollary chunk landed without back-porting the prose). Inheriting the prose-disposition into your own plan inherits the divergence. Discipline: every "mirror existing precedent" plan body cites the *manifest line and the runtime witness* it inherits from — not just the precedent's plan title.

**"Mirror function X exactly" dispatch briefs need a negative-spec naming what NOT to mirror when X has side effects.** Telling an executor to make a new function "an exact structural analog of `X()`" is safe only when `X` is pure. When the reference function publishes a boot-state sentinel, burns a once-only token on a `None`→value transition, or mutates shared state on first call, a verbatim copy corrupts that shared state on the analog's first run. Before writing a "mirror X" brief, read X for side effects; if any exist, add a negative-spec block enumerating the side-effecting lines the analog must NOT reproduce. Empirically, a plan-review caught a `get_engine_structural_index_path()` brief told to exactly mirror `get_engine_collection_path()` — the reference published the engine boot-state sentinel and burned an exactly-once token, so the verbatim copy would have corrupted the freshly-shipped sentinel and written a struct-index at the wrong transition.

**A fork arm that rests on an external binary is only as real as that binary RUNNING on the target platform — verify it RUNS before ranking the fork.** When a plan weighs two or more approaches and the "precise" / "architecturally correct" arm depends on an external CLI or binary (a language-server indexer, a transpiler, a vendored analysis tool), that arm's cost is contingent on the binary actually executing on the target OS — not on its existence in a package registry. Before letting the dependent arm weight the decision, run `--version` (or a minimal invocation) on the target platform and check installed-vs-latest plus any known platform breakage. If the binary crashes or is unavailable, the "correct" arm is DOA, and the cost of vendoring/patching upstream must go in *that arm's cost column* before you choose — otherwise the ranking inverts the moment the executor discovers the binary doesn't run. The 2026-05-30 case: scip-python 0.6.6 (latest) crashes on Windows, so the "architecturally correct" arm that rested on it was dead on arrival; ranking it as the winner without a `--version` check would have inverted the recommendation. **Distinct from the runtime-degrade external-CLI-producer rule** (a producer that degrades at *runtime*): this is verifying a *candidate* binary runs *at plan-time* before its availability weights a fork-ranking decision.

## Hard Constraints for Executor-Bound Plans

These apply to any plan that will be handed to an executor agent. Violations here are the most common source of scope bleed and unauthorized work.

### (a) Executor specs must include explicit file-scope constraints

"Restructure the cheatsheets" or "fix the auth module" is insufficient — an executor without a scope constraint will modify adjacent files, run scripts, and create unauthorized commits. Every executor-bound stub MUST include a constraint block:

```markdown
**Scope constraint:** Declared writes: `<pattern>` (the ordering and disjointness record). A needed write outside it is made and named in the run report; only an edit guard's denial stops a write. Do NOT run scripts beyond `<allowed list>`. Do NOT create commits.
```

The scope names the paths the row is expected to write so waves can be ordered and kept disjoint; it never refuses a write. Name the allowed paths explicitly. If the stub says "update the config files," list them by path — don't rely on the executor to infer scope.

### (b) Orchestrator agents in plans must be read-only planners

The Agent tool is single-level nesting — subagents cannot spawn further subagents. When a plan calls for an agent that decomposes work and "dispatches sub-tasks," that agent MUST be configured as a read-only planner:

- No `Agent` tool in its `allowed-tools`
- No `execute-*` tools either (omni-tool gravity: if the tool is present, the agent will use it)
- Sub-task dispatch happens back at the EM level, not nested inside the orchestrator

If a plan step says "an orchestrator agent will analyze and dispatch," rewrite it: "orchestrator agent analyzes and returns a briefing; EM dispatches sub-tasks based on briefing."

### (c) Cross-plan reconciliation is a separate pass

When plan A depends on plan B — shared paths, asset names, API contracts — a reviewer of A in isolation cannot see contradictions with B. Plans that interlock require an explicit cross-plan reconciliation step:

- Read both plans' cross-references side by side
- Verify mount paths, asset names, and assumed APIs align
- Document any conflicts before execution begins

**In the plan document itself:** If interlocking plans exist, add a `**Depends on:**` line in the header and a reconciliation checklist as the final pre-execution step. Do not leave this implicit.

**Cross-plan conflict scan before executor dispatch (procedure).** A `**Depends on:**` header is insufficient when sibling plans were authored concurrently and neither knew about the other. Before dispatching any executor on a freshly-written plan, run a mechanical scan over both `docs/plans/*.md` AND `plugins/*/*/docs/plans/*.md` that have been touched since the plan-author last reconciled (or are still in `## Active` state) — a single-owner declaration can live in a plugin-nested plan dir, and a scan that only globs the top level will not reach it:

1. **File-overlap grep.** For each chunk-scope file in the new plan, grep sibling plans (both glob roots) for the same path. Any sibling that names an overlapping file is a candidate conflict — read the sibling's relevant section.
2. **Architectural-seam grep.** For each new abstraction, registry entry, hookspec, schema field, or contract the new plan introduces, grep sibling plans for the seam's central noun. A sibling that mentions the same seam (even with a different name) is a candidate conflict.
3. **Ownership-frontmatter check.** Before claiming a hotspot file unowned, grep sibling plans for `owns_plans:` / `install_surface_index:` frontmatter naming it — a file can be declared single-owner by frontmatter alone, with no body prose a path grep would catch.
4. **Fold into `## Cross-plan coordination` section.** Add a section to the new plan body enumerating: (a) each sibling plan touched on the same file or seam, (b) what assumption each carries, (c) whether the new plan amends, defers to, or supersedes the sibling. No conflicts found → write the section with this body:

   > **Cross-plan coordination:** scanned `docs/plans/*.md` and `plugins/*/*/docs/plans/*.md` — no overlapping file scope, seam citations, or ownership-frontmatter claims.

   Empty-but-present section is fine; missing section is the failure mode.

A reviewer (the Staff Engineer / domain reviewer) will dispatch against the assumption that this scan has happened; surfacing a sibling-plan conflict at executor time is plan-substrate failure, not executor failure.

### (d) Tool resolution in teammate prompts

When a plan step dispatches a teammate agent that needs MCP tools, use graduated ToolSearch in the teammate's prompt — never hardcode a single tool name prefix. MCP tool names vary across teammate spawn contexts (e.g., the current NotebookLM server's `mcp__gemini-notebook-mcp__*`, vs the prefix of the older `notebooklm-mcp` server key, vs the bare `mcp__notebooklm__*` form, vs the retired vendored `mcp__plugin_notebooklm_notebooklm__*` prefix — four different prefixes for the same tool suffixes across sessions/installs).

**Graduated resolution order:** `select:exact` → `+prefix` keyword fallback → graceful failure message. Any teammate prompt that names an MCP tool should follow this pattern; hardcoding a single prefix is a silent failure waiting for the next spawn context change.

### (e) No fallback escape hatches in stubs

Python-fallback / "if MCP missing, use Python" / "if X unavailable, fall back to Y" clauses are a structural fault — under firefight pressure executors pick the fallback every time, bypassing the canonical surface precisely when it most needs exercising. Fix is structural, not prose: remove the clause; convert the "missing verb" branch into an explicit Step 0 prerequisite that fails loudly.

**Doc-doctrine corollary:** Don't advertise the escape hatch in the README or stub preamble. When a primary path and a fallback both exist, the entry-point promotes one path only; the fallback file lives on disk but isn't surfaced.

**One spec sentence carrying both a hard requirement and a soft fallback reads two ways — split it at plan-write.** A sentence like "use the MCP verb (or fall back to Python if unavailable)" gives the executor a hard mandate and a soft escape in the same breath; executor and reviewer resolve the ambiguity in opposite directions (executor takes the fallback under pressure, reviewer reads the mandate). Resolve at authoring: state the hard requirement as a flat imperative and demote the fallback to an explicit Step 0 prerequisite that fails loudly (per (e) above) — never weld both into one sentence.

### (f) Concurrency-safe file design

When a plan proposes shared-file appends across N machines or sessions, prefer **per-machine paths** over "atomic per-block append" merge logic — the latter is a euphemism for "PM resolves merges at daily wrap." Per-machine files sidestep the conflict class entirely.

### (g) File-overlap analysis before parallel dispatch

Plans that claim "fully independent files" still need EM-side file-overlap analysis before parallel executor dispatch. Trust-but-verify: a 30-second cross-check against the plan's file lists prevents two executors from racing the same file under independence assumptions.

**Index files are hidden shared substrate.** `docs/README.md`, `docs/wiki/DIRECTORY_GUIDE.md`, and any central index get rewritten by every chunk that touches them. These files never appear in per-chunk file lists yet every chunk that adds a new wiki page, doc, or plan entry implicitly writes to them. In mise/parallel-dispatch file-overlap analysis, the anchor chunk must own all index rows and forward-references. If no anchor is designated, index files must be committed by the EM after all chunks land — never by individual parallel executors.

**Concurrency unit is the file, not the chunk — and file-overlap is necessary but not sufficient for parallel-safety.** Two facts compound here. First, the unit of parallel safety is the *file*: a wave is parallel-safe only when no two concurrent executors write the same path, so the overlap analysis is per-file, not per-narrative-chunk. Second, file-disjointness alone does not license parallelism — cross-wave *contract coupling* (a signature, schema field, or wire shape one chunk produces and another consumes) must be enumerated separately and pinned before declaring parallel-safe. A plan that proves "no file overlap" but skips the signature-dependency pass races two executors against an unpinned interface. Enumerate both axes: (a) file-overlap graph, (b) cross-wave signature/schema/contract dependencies.

**Cross-wave test-substrate drift — earlier-wave tests assert intermediate shapes later waves change.** When a multi-wave plan lands tests in an early wave, those tests can assert on a substrate shape (schema, file layout, envelope field) that a *later* wave deliberately mutates — the early tests then go red not because of a regression but because they encoded a transient intermediate state as a permanent contract. At plan-write time, walk every test an early wave ships and ask: does any later wave change the shape this test asserts on? If yes, either defer the test to after the mutating wave, or write it against the final shape from the start.

### (h) Plan-time dispatch decisions go stale

Dispatch-shape decisions written into a plan (Haiku/Sonnet/Opus, parallel/serial, scout vs general-purpose) are valid at plan-write time only. Phase-2 dispatch must re-check that the chosen shape still fits the substrate; staleness window is ~24h.

### (i) Read-current-and-increment for periodic baselines

Increment math is durable; absolute baseline values rot. Stubs touching a periodically-changing baseline (orphan count, lesson count, queue depth) MUST instruct executor to `read-current-then-increment-by-N` rather than asserting absolute target values.

### (j) PM redirect mid-pipeline invalidates completed reviews

PM redirect mid-pipeline (scope/direction change after dispatch is in flight) counts as structural rework — completed reviews are invalidated against the new surface and MUST be re-run before treating the pipeline as resumable. Don't smuggle pre-redirect review approvals across a surface change.

### (k) No-TBD-thresholds (extends substrate-verification confidence checklist)

Any plan that ships with `TBD` / `???` / `<placeholder>` in a threshold position (cutoff value, retry count, timeout) is unsafe to dispatch — the executor will either fabricate the value or fail at runtime. Resolve thresholds at plan-write time or explicitly defer the chunk.

### (l.1) Executor briefs authoring meta-repo subpaths must pin `${CLAUDE_HOME:-$HOME}/.claude` verbatim

**Any executor brief that writes, reads, or references a path inside the meta-repo's `.claude` directory must pin the resolution `${CLAUDE_HOME:-$HOME}/.claude` verbatim in the brief — never hardcode a bare tilde-path.** The `CLAUDE_HOME` override is the multi-machine portability seam: on machines where the meta-repo's `.claude` directory is symlinked or relocated (e.g., for shared installs or custom home dirs), a bare tilde-path expands to the wrong root. An executor brief that hardcodes a bare tilde-path bakes the primary machine's path into the executor's commands, fails silently on all other machines, and cannot be caught by the path-verification row above (that row checks repo-relative paths, not meta-repo-relative tilde paths). Mechanism: `${CLAUDE_HOME:-$HOME}/.claude` expands to `CLAUDE_HOME` when set, falling back to `$HOME/.claude`.

### (l) Plan frontmatter is EM-only territory

Plan frontmatter (`status:`, `landed_in:`, `reviewed_by:`) is EM-only territory. Executor dispatch briefs MUST include verbatim "DO NOT modify plan frontmatter — that is the EM's bookkeeping surface." Even with this, audit `git diff` on plan files in the post-dispatch verification step.

### (m) Seam Contract for cross-stub symbols

In a multi-stub plan, every cross-stub symbol dependency — a function in Stub-1 that calls a symbol Stub-2 is supposed to produce — is a *seam*. The producer stub MUST ship its symbol in the same wave as the consumer that references it. A `getattr(module, "X", None)` or `try/except AttributeError` graceful-degrade clause against a planned primitive is a permanent fallback, not a temporary bridge: once the consumer ships and the producer hasn't, the degrade clause silently becomes load-bearing infrastructure and the call path permanently no-ops. If the producer is genuinely not in the same wave, the consumer stub MUST include a task that ships the symbol — not a degrade clause. Distinct from (e): (e) governs runtime fallbacks; (m) governs plan-time forward-references.

### (n) Plan-AC "commit required" must carve out the executor commit prohibition explicitly

When a plan's AC genuinely requires a commit to exist (e.g. `cited:<sha>` acceptance, a "land the regression net" task), it collides with the standing executor "DO NOT create commits" scope constraint (per (a)) and the EM-serial-commit discipline. The plan wins — but the dispatch brief MUST carve out the exception explicitly: name *which* task is permitted to commit, *which* pathspec, and that all other files stay out of that commit. A bare "commit required" AC with no carve-out leaves the executor choosing between two contradictory instructions, and it picks wrong under wrap-up pressure. Distinct from (l) (frontmatter immutability) — (n) governs the commit *action*, not the bookkeeping surface.

### (o) Verbatim-parity audit — enumerate ALL branches, or weaken the claim

When a plan declares "VERBATIM parity" with a source mechanism, it MUST copy ALL branches and side-effects of that mechanism — including `--check-only` paths, error branches, fallback clauses, and conditional sub-steps. Partial duplication that lies about being verbatim is worse than honest divergence: it causes the plan's executor to ship an incomplete implementation that silently diverges precisely in the less-common paths.

**Rule:** before writing "verbatim" or "reuses the exact mechanism from X", enumerate every branch in X (if/else trees, conditional flags, mode switches). Mirror each or explicitly name the deviation and weaken the claim: "reuses the headline invocation, omitting the `--check-only` branch." the Staff Engineer's review surface is the backstop — a "VERBATIM" assertion in a plan is a known attention trigger for the reviewer.

### (p) A plan-body conflict resolution must reach the executor brief's VERBATIM/hard-constraints block, with a grep-AC

When review or prior-art-checker surfaces a conflict over a canonical form and the plan body is edited to resolve it, that edit alone does not change what ships: the executor reads its own brief's VERBATIM/hard-constraints block, not the surrounding narrative. The reviewer applying its own finding (or the plan author) must also edit that block — or the already-shipped code directly — to match the resolved canonical form. Any plan that states a canonical form MUST carry a grep-based AC asserting shipped code matches it; a narrative-only resolution with no grep-AC lets a stale brief or unreviewed code re-ship the flagged anti-pattern. Empirical case: a resolver-shim re-shipped the corrected `CLAUDE_HOME` anti-pattern despite a prior-art flag and a plan-body fix, because neither the executor brief nor an AC was updated to match.
