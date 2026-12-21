# Close-ceremony residue — rationale, calibration, and reference tables

`coordinator/skills/workstream-complete/SKILL.md` cites this page by anchor wherever the skill
body states an operative rule but the *why*, the calibration evidence, or a reference table isn't
needed on every close. Nothing here is a control-flow input the skill body defers to — every rule
that gates a decision is stated in the skill body itself. This page exists because
`CLAUDE.md § Conventions` puts rationale, evidence, and worked examples in the wiki, not the skill.

Provenance: this page was split out of `workstream-complete/SKILL.md` to keep the skill body short.

---

## Judgment-point class taxonomy

A judgment point earns its place only if a different competent EM, given the same artifacts on
disk, could reasonably answer it differently. The census's own taxonomy has two boxes —
directive (computable by a CLI) and judgment point (needs the EM's own judgment) — but a fact
that requires interpretation without requiring *this EM's* interpretation has no honest home in
either. Read every candidate against three classes:

- **Class 1** — computable by a CLI. A directive; not a judgment point at all.
- **Class 2** — requires interpretation, but not this EM's interpretation: the inputs are
  enumerated, the output enum is closed and already stated in source prose, and a differing
  answer would be demonstrably wrong given the artifacts — not merely differently defensible.
  Demote off the EM's plate when a demotion path exists; where none exists yet, it is carried by
  necessity, named as such, never silently folded into the undifferentiated set.
- **Class 3** — requires accumulated session judgment, taste, or a tradeoff. Two competent EMs
  can disagree and both be right.

The line between class 2 and class 3 is *correctability*, not agreement-in-practice: could a
differing answer be shown wrong, or only differently defensible? `completion-nature-classification`
is class 2 — given four enumerated inputs (touched paths via `git diff --name-only`, commit
messages via `git log --oneline`, workstream kind, resolved chain slug) and the closed enum
`{roadmap, bugfix, tech-debt, infra}`, one answer is right given the diff and the others are
wrong. `commit-significance-filter` stays class 3 beside it — two competent EMs grouping the same
commits differently are both right; no diff-derived fact makes one grouping correct. A criterion
that asks only "would a competent classifier return the same answer" isn't enough on its own —
that question is self-certifying and would swallow class-3 items one at a time; ask instead
whether a differing answer is *wrong*, not merely *unusual*.

**Calibration set** (drawn from the skill's own prose, not the engine's registry — ruling on
registry entries is not this doctrine's job):

| Item | Class | Why |
|---|---|---|
| `completion-nature-classification` | 2 | four enumerated inputs, closed output enum, a differing answer is wrong given the diff |
| `commit-significance-filter` | 3 (KEEP) | two competent EMs group commits differently and both are right — no diff-derived fact settles it |
| `review-partition-strategy` | 3 (KEEP) | no mechanical rule for slicing a diff — package boundary, concern, or directory cluster are all defensible |
| `finding-tradeoff-escalation-check` | 3 (KEEP) | distinguishing a genuine tradeoff from a nitpick is taste, not a closed enum over enumerated inputs |
| `commit-message-authoring` | 3 (KEEP) | authorial prose, no closed correct answer |
| `session-work-summary` | 3 (KEEP) | authorial prose, no closed correct answer |
| `scratch-disposition-per-file` | 3 (KEEP) | per-file judgment over evidence the assembler surfaces but does not decide |

**Reporting obligation, cross-plane.** Any pass that re-tests the judgment set names a class per
item for *every* item it keeps, not only every item it demotes, with the criterion that carried
it — a kept item with no stated class is the tell the test wasn't applied. Across planes, the
obligation binds on class-per-item-with-criterion, never on this taxonomy's value set: a plane
obliged to classify its output names its own enum in its own artifact, and no plane may impose one
on another. A differing local split is legitimate where that plane's architecture makes a
demotion it cannot yet perform. What's required everywhere is that the class is stated with its
criterion and its resolver, for every item, kept and demoted alike.

---

## Recommendation handling

**A shipped `recommendation` is applied by default and shown to you, not put to you as a
question.** Where the assembler ships one, carry it into the decisions map and report what was
filed as a receipt — the paperwork done for you, correctable where you disagree. What is retired
is the *asking*, not the *reading*: treating a recommendation as an offer rather than a
control-flow input you must accept manufactured a questionnaire out of an engine that had already
done the work, and its absence is the rule — restoring it would restore that.

**Default-applied is not unquestionable, and a receipt you skim is not a receipt.** Read what was
filed. A recommendation is the engine's best read of evidence it holds, and it can be wrong in
ways only you can see — it may rest on an input that went stale mid-session, or on a
classification the session's actual substance contradicts. Overriding one costs nothing and needs
no justification; a recommendation you can see is *wrong* and apply anyway is the failure this
whole shape exists to avoid, and it is worse than the questionnaire was. The point is that
attention lands on the two or three points that deserve it instead of spreading thin across
twenty that never did.

**Three causes for a null recommendation, only one is yours.** Read `reason` before assuming a
null earns your attention. **Genuine** (evidence originates outside the engine, or the answer is
authorial or a real tradeoff) is yours: an untrusted-gate point carries no recommendation by
design. **Blocked computation** (unresolved only because a computable input was not computed) and
**missing producer** (`reason` naming a data source that does not exist) are break-class defects
to report, not questions to answer — resolve the input yourself where you cheaply can, and where
the gap is engine-side, memo it rather than absorbing it silently every close.

---

## Review class-3 survivors

**Four of the eight review judgment points sit outside this ceremony** — `/workstream-complete`
does not dispatch or scale code review (review runs as stages of the emitted `/execute-plan`
workflow; see `coordinator/skills/workstream-complete/SKILL.md` § Resolve judgment points). The
reference material below covers all eight; the four that bind this ceremony are stated in the skill body.

- ~~`review-partition-strategy`~~ — how to slice a large diff: package boundary, concern, or
  directory cluster, no mechanical rule. Slicing now happens inside the execute workflow's review
  stage, gated by `review-brightline-gate`.
- ~~`reviewer-count-on-oracle-disagreement`~~ — tier B/none: reconcile `plan_oracle`/`chain_oracle`/
  `session_oracle` when they disagree. Tier A is a hard stop, not a judgment call.
- `shared-schema-touch-check` — does a touched file count as a shared schema/seam. **Survivor.**
- `governing-spec-identification` — which spec(s) govern this session's diff, row 3+ only. **Survivor.**
- `finding-tradeoff-escalation-check` — fix every finding including nitpicks; escalate only a
  genuine tradeoff. **Survivor.**
- `shallow-row3-waive-check` — the EM's backstop waive authority on a genuinely shallow row-3
  diff; diff shape, not row number, is the test. **Survivor.**
- ~~`review-dispatch-vehicle-choice`~~ — hand-dispatch vs. the `review-wave` background Workflow.
  Hand-dispatch is recommended: a Workflow-internal `agent()` spawn never fires the
  `Agent`-matched `PreToolUse` hook that provisions report sidecars, so an eligible agent type
  arrives without the `sidecar_path:` its contract promises unless you pre-provision and inject
  it.
- ~~`quota-retry-vs-escalate`~~ — on a `scan_dispatch_output` quota match: retry vs escalate, based
  on remaining budget.

---

## decide_review_scale basis (reference — this ceremony computes no review scale)

The full basis column, row by row (the skill body keeps only the Diff-shape/Scale columns):

| Diff shape | Scale | Basis |
|---|---|---|
| Doc-only edits, lesson capture, no executor, no code touched | None | Read: `git diff --name-only` (all touched paths are docs/lessons) and `dispatched-agents.txt` empty of an executor entry |
| Single-file fix <50 LOC, no shared schema, no executor | None (commit message names the change) | Read: `git diff --stat` (one file, <50 LOC) and `dispatched-agents.txt`; whether the file counts as shared schema is `shared-schema-touch-check`, not mechanical |
| Executor dispatched, OR >50 LOC code, OR shared schema/seam touched | `code-reviewer` | Read: same `git diff --stat`/`dispatched-agents.txt` facts, OR'd with `shared-schema-touch-check` |
| Brightline: ≥500 gross LOC, OR ≥5 commits, OR ≥4 distinct surfaces | Partitioned — mandatory | Read: `gates['review_scale']` already carries `gross_loc`/`commit_count`/`surface_count`, engine-measured |
| Chain-end, non-trivial chain diff | `code-reviewer` on chain diff | Read: same `git diff --stat` facts, over the chain range `resolve_mid_chain_review_scope` resolves |
| Chain-end, chain diff exceeds the brightline | Partitioned — mandatory | Same brightline inputs and gap, chain-scoped |

The brightline and chain-end rows override the plain workstream-complete rows when both apply —
partitioning is the integration-risk control, not a chain-end privilege. `d-run-review-brightline-gate`
computes the mechanical gate verdict feeding this table.

**The chain-end rows have no gate script behind them.** The chain-end coverage walk, its
range-termination disbelief predicate, and the predecessor-consumed two-oracle brightline gate
were all removed — read the chain-end rows off `gates['review_scale']`'s measured
`gross_loc`/`commit_count`/`surface_count` over the range `resolve_mid_chain_review_scope`
resolves, the same facts the mid-chain rows use. A chain-end run that waits for a gate verdict
waits for a producer that is not coming; the brightline stays mandatory on the measurement alone.
<!-- guard-allow: directive-ids-are-engine-current — K-001/K-005 (coverage gate) and K-007 (two-oracle brightline) removed these; named so a reader who remembers them learns they are gone rather than hunting a missing producer -->
Removed with their mechanisms: `d-run-chain-coverage-gate`, `d-verify-trail-range-termination`,
`d-run-chain-plan-brightline-gate`.

---

## decisions["review"] enums

Required keys: `sha_range`, `reviewer`, `scope`, `verdict`, `diff_loc`, and `reviewer_evidence`
wherever `reviewer` demands it. Three are enums that reject the spelling a reader naturally
reaches for:

| Key | Allowed | The wrong-but-natural spelling |
|---|---|---|
| `reviewer` | `code-reviewer` \| `code-reviewer+staff-eng` \| `staff-eng` \| `ubt-compile` \| `em-verified` \| `waived` \| `wsc-auto-adjudication` | the namespaced agent type (`coordinator:code-reviewer`), or the retired persona spelling (`the Staff Engineer`) |
| `scope` | `chain` \| `session` \| `workstream-close-auto` | a free-text description of what was reviewed |
| `verdict` | `blocked` \| `ok` \| `pending` \| `waived` \| `warn` | the reviewer's own uppercase `WARN`/`OK`/`BLOCKED` |
| `reviewer_evidence` | delegate reviewers: an existing sidecar path under `state/subagent-share/` or `.coordinator-local/plan-sidecars/`, or a dispatch id matching column 1 of `dispatched-agents.txt`. `em-verified`/`waived`: ≥20 characters of real justification | a prose summary where a resolvable path/id is required; an absolute path, or any path outside those two prefixes |

**`reviewer_evidence` correlates a typed reviewer name with an artifact proving the review ran.**
It is a write-time gate input, never persisted into the record — supplying it changes whether the
write is accepted, not what the trail says. Omit it in exactly two cases: `wsc-auto-adjudication`
(machine-provenance, exempt), and a delegate reviewer at `verdict: pending` (the freeze-time
record that opens a review loop, asserting nothing yet). Everywhere else, a missing or
unresolvable value is a refused write.

---

## Apply exit-code ladders

**There is no commit-tail directive and no tail exit ladder.** `apply` commits nothing; the close
commit is an EM scoped commit, and there is no trail write at all — the review record is the
`review_receipt:` block a dispatched reviewer stamps into its own sidecar, read by
`gates.review_receipt`. `review_trail.write` and its CLIs are a K-060 gravestone with no
successor; the receipt IS the successor. A reader carrying the old tail ladder inverts the one code that matters:
under it exit `2` meant the commit HAD landed, under `apply` it means nothing landed.
<!-- guard-allow: directive-ids-are-engine-current — K-046 removed `d-run-wsc-tail`; named because a reader who remembers its ladder reads `apply`'s exit 2 backwards -->
A client-side `cc_invoke` timeout is not a
failure signal either way — reconcile against `git log -1`/`git status` before deciding anything
failed, never blind-retry (→ archaeology wiki § The async push contract).

**`COORDINATOR_DISPATCH_TIMEOUT_SECS` widens the client-side `cc_invoke` wait — it does not widen
a ceremony op.** The engine's own record states the setting "cannot widen a ceremony op at any
setting," so it is not an operator escape hatch for a stuck `wsc-tail` — reaching for it at the
moment of a 30 s IPC timeout will not change the ceremony op's own deadline. On the next 30 s
`wsc-tail` IPC timeout, the useful artifact to capture is the op's `timing.measure` spans under
real contention, not the timeout itself; a `skip: _read_sentinel_sha` line in stderr at that point
is claimed noise, not evidence of the stall.

**`apply`'s own exit ladder** (`WorkstreamApplyExitCode`, separate from the CLI calls above): `0`
success — every directive that fired landed clean. `1` `HALTED_AT_JUDGMENT` — one or more
directives are still gate-closed; resolve the blocking judgment point(s) and re-run. `2`
`DIRECTIVE_FAILED` — a dispatched CLI returned non-zero or raised; nothing landed. `3`
`TRANSPORT_FAIL` — the brief itself failed (never trusts a caller-supplied decision object; it
recomputes `brief()` in-process). `4` `PARTIAL_MUTATION` — a non-empty `failed`; some directives may have landed. Every non-success
downgrade records a `failed` entry, so a partial apply, a close commit that did not land
(`not_landed`, including "nothing to commit"), a `commit_failed`, and a budget breach before any
mutation all exit 4. Exit 4 is a failure to reconcile and re-close, never a "done with residue"
report. Reconcile before re-running (re-running is not idempotent-safe against directives whose
CLI has already mutated disk once).

Push is a deferred, detached post-commit event, not an in-band confirmation —
`push_status: "deferred"` is success. Confirm landing via `git branch -r --contains <sha>` or
`.git/push-failures.log` after a short interval, allowing for the detached child still being in
flight; never issue `git push` yourself to "fix" an apparent delay.

---

## not-applicable vs indeterminate

Leg A branches on the consumed handoff's own `kind`. For `kind: session-handoff` only, the gate
stops reading that baton's body for acceptance criteria — session-handoffs structurally do not
carry them (0 of 34 in this repo's corpus) — and instead joins on the baton's `deliverable_id`
and evaluates the resolved plan's own `status:`. No `deliverable_id`, a join resolving to zero or
more than one plan, an unreadable plan, or a plan whose `status:` is terminal with no uncleared
`close_out_last_partial:` marker all yield `not-applicable`: there was nothing to look at, and
that is correct. `indeterminate` means the opposite — the gate tried to look and could not.
Reporting `not-applicable` would fire on 30 of 34 session-handoffs here, which is precisely the
noise this verdict exists to remove, so it stays silent in the summary line exactly as `clean`
does. The per-element detail remains readable at
`gates.consumed_handoff_completeness.elements[i].leg_a`, whose `detail` always names which branch
fired and, for `open`, the plan path and status it evaluated. `not-applicable` never blocks —
`blocks` tests `== "open"` by exact string, so a future refactor toward set-membership must not
sweep this verdict in.

**The silence rests on a precondition, not on the token.** Suppression is correct only while every
branch yielding `not-applicable` had nothing to read. A branch returning it over a plan that read
fine — declining to look because a self-declared field said it needn't — is `indeterminate`
wearing the wrong token, and report-by-exception renders that as a positive all-clear no EM
diligence catches. A branch earns this token by having nothing to read, never by trusting a claim.

---

## Dispatch authorization — why the skill does not re-ask

The dispatches `workstream-complete/SKILL.md` § Genuine EM actions names are constitutive steps of
the ceremony, not a separate thing to get cleared: invoking a skill requests the actions that skill
performs. A harness line permitting dispatch "unless the user requested it" is therefore satisfied
at skill entry, not overridden — no precedence claim is needed and none is made. Re-asking spends
the very context the dispatch exists to protect. The rule attaches to skill *entry* and dissolves
no PM-authored gate: keyword-gated skills still gate entry, and every gate the skill's own body
names still binds.

## Rebuild-verdict routing — why not the reviewer-applies-own-findings contract (reference — this ceremony dispatches no Kira and routes no rebuild verdict; that routing happens inside the execute workflow's review stage)

The reviewer-applies-own-findings contract (`review-integration-doctrine.md`) fixes findings
against an existing artifact one at a time. That is the wrong mechanism for "discard this shape
and build it again from the spec," which is what `rebuild_recommended: true` asserts — hence the
`coordinator:executor` refactor remit instead, with
`rebuild_rationale` as the brief body and `rebuild_scope` as the `writes:` boundary. The
run-report sidecar record exists so the routing can be checked after the fact against
`state/review-trail`/`state/subagent-share` rather than remembered.

## Terminal-baton drain — why it cannot wait for the next ceremony

A record stamped archivable and left in `state/handoffs/` is an unfinished close, because every
surface that counts open batons reads it as *unstarted* for however long the gap runs. The drain is
idempotent and a sub-second no-op when there is nothing to move. It runs when the session stamped a
baton of its own; that it also moves other sessions' terminal residue is incidental. A session with
no baton of its own does not run it for the fleet's sake: every close sweeping the fleet makes each
session pay its neighbours' upkeep, and `/workday-complete` is the corpus backstop. No directive
performs it and nothing downstream catches the miss — which is why the skill body states a
checkable close condition rather than an intention.

The two hand-stamped carve-outs are narrow on purpose: double-writing
`deployment_state`/`shipped_in` against a baton `apply`'s `handoff_dispositions` leg already
stamped is the failure the narrowing exists to prevent. The carve-out is also *not* a rule that omits every non-`shipped` baton from the payload; the skill omits
exactly two states and nothing else, and emits every other `closed`/`abandoned`/`continued` baton.

## Kira ordering — why the proportionality lens runs first (reference — Kira dispatch is not a workstream-complete action)

A correctness pass over a shape Kira (`coordinator:overengineering-reviewer`) is about to condemn is
wasted work, and worse: its integrated findings become sunk cost arguing against the rebuild. Ask
"should this code exist in this shape" before "is this code correct." That is also why the
`code-reviewer` pass after a fired rebuild runs over the rebuilt shape and is never skipped —
the ordering buys a correct review of the right artifact, not the absence of one.

## Hand-measuring the brightline — the peer-commit inflation specimen

Summing per-owned-commit diffs rather than an `oldest..newest` range is not a stylistic
preference. On one close, measuring `oldest..newest` returned 33,246 gross LOC where summing this
session's own commits (`<sha>~1..<sha>` each) returned 16,037 — a different brightline row
entirely. The inflation is peer commits landed in that window on a shared branch, a confirmed,
recurring failure mode this repo's own lessons corpus already names. A hand count also uses
different definitions from the engine's: 1245/9 by hand against the engine's 976/26/4 on one diff.

## L+ trigger — why `plan.schema.json` carries no t-shirt field

The plan is derived from its sizing object, so the sizing's `estimate.tshirt` *is* the plan's
t-shirt, and the `sizing_object:` frontmatter citation is the only keying surface. Adding a
t-shirt field to `plan.schema.json` for this trigger would duplicate `estimate.tshirt` with no
synchronization and create two sizes for one plan that drift apart.

## The trampoline — why the two routes read as one

Both the ordinary low-context handoff and the review-owed-close trampoline exit through
`/handoff`, which is what makes an EM cite the wrong one. They are not the same: one names a
blocker with a clearing event outside this session's reach, the other names nothing because there
is nothing to clear. Running low on context is the most ordinary handoff condition there is, so it
is never admitted into trigger 4's closed class — which explicitly forbids admitting a reason by
resemblance or analogy.

## The review receipt — why an EM-folded Kira verdict leaves nothing

`gates.review_receipt`'s `detail` reading `no integrator receipt (review ran, findings not recorded
as applied)` is legitimate for a `code-reviewer` slice and must simply be said out loud at close.
It is never legitimate for a Kira verdict carrying findings: the route's stamp is the only artifact
discharging the routing rule, and an EM-folded verdict leaves none. Having already applied the findings yourself is not a
reason to skip the routed reviewer stamp; verifying and stamping is a legitimate remit.

`review_trail.write` and its CLIs are a K-060 gravestone with no returning implementation, so a
refusal from them is the dead surface answering, never a signal about your close. A close whose
reviewers stamped receipts is reviewed; it does not read `blocked` because a dead op declined to
record it.

## `shipped_in` — why the last touching commit

`shipped_in` is the commit *after which that baton's acceptance criteria hold*, which is why it is
the last commit in this session's own owned-commit list that touched the baton's declared
deliverable paths rather than the newest commit, the close's own commit-tail sha, or a range. The
code-only `.md`/`.yaml`/`.yml` filter that the brightline measurement applies must not be applied
here: it discards exactly the doc-only commits this repo's batons usually ship in.

## `apply`'s commit ordering — the green-looking-ceremony failure

`_run_close_commit_tail` folds the `handoff_dispositions` ship-stamps into its own commit's
`stage_paths` before committing. Reading `apply`'s exit as having left nothing landed is exactly
the green-looking-ceremony-with-no-record failure the skill's ordering rule exists to prevent — the
EM's scoped commit is a *second* commit, landing after the one the stamps went into, and never
carrying the stamps itself.

## Reading `gates.completion_verdict`

**Two census gates are not ordinary `indeterminate`: `owned_uncommitted` (files the session owns
that are still uncommitted) and `unstamped_run_batons` (run batons never stamped shipped).** Read in
both `brief` and `apply`; while either is open the close never reports complete and the open
reading lands in `failed` (exit 4). Neither is routine, neither is narrated as "done with residue",
and neither is waived by judgment: commit the owned files, stamp the batons, re-close. Files under
`state/sizings/` are committed through the engine's close commit (it stages the session's own dirty
sizings), never by hand.

The three readings below govern the remaining gates only:

- **The completeness gate collapses two distinct cases into one `indeterminate`** — a leg that is
  "not chain-terminal" (nothing to check yet) and a leg that "is chain-terminal but the consumed
  handoff could not be read" (an archived-away handoff degrades into this case). Both read
  `indeterminate` on the wire; the narration cannot tell them apart without checking the
  underlying leg detail at `gates.consumed_handoff_completeness.elements[i]`.
- **`applies: false` is not a uniform status axis.** It does not mean the same thing on every gate
  within one envelope, so treating one gate's `applies: false` as equivalent to another's gives a
  false-clean reading.
- **`indeterminate` is the ordinary case** on the five original gates, not the exception — a
  typical close reads `indeterminate` on 3 of them. Narration that treats any `indeterminate` as noteworthy
  fires on nearly every close, and rendering the common case as "incomplete" makes a healthy close
  look broken. Only a gate-specific reading, per the two points above, says which
  `indeterminate`s are routine and which are worth naming.

The `review_scale` exclusion (`resolved: false` feeding no verdict input) is objected to, not
accepted as designed; the objection is recorded and sits on the engine plane. Neither is an open
call and neither goes to the PM.

## Archival is not automatic, and the drain is the only implementation

An automated mechanism's routine success is never a PM line — pushing is auto-pushed and the cache
regenerates itself, so the machine is reported only when it *failed*, and the PM is never asked to
verify what it already did. Archival is not in that set. The spine stamps the governing plan and
any actioned memo, and `apply`'s `handoff_dispositions` payload does stamp `shipped_in` and flip
`deployment_state` for every emissible baton — but the ceremony emits NO archival directive:
disposal is not archival, and the record stays under `state/handoffs/` until the drain moves it.
So archival is never described to the PM as something that happened by itself, and no second sweep
is authored against the one that exists. The drain is backstopped, not owned, by the
`/workday-complete` spine's `handoff-housekeeping` directive.

## Concurrent-EM case (c) — why weak signals default to it

There is no cross-machine liveness signal, so case (c) is often a live peer's in-flight files
rather than an orphan. `brief` classifies a/b/c mechanically and surfaces the peer-vs-orphan call
as `concurrent-peer-attribution`, revalidated at dispatch because a peer can claim between `brief`
and `apply`; disposing case (c) is EM judgment, and weak or contradictory signals default to case
(c) rather than to a guess. Orphan `.tmp.<pid>.<nanos>` files are an Edit-tool crash artifact,
which is why they are diffed before deletion rather than swept.

## Handoff-disposition payload rules (relocated from workstream-complete)

**The `shipped_in` rule.** Deliverable paths are declared, not guessed: the union of `writes:`
across spine rows of the plan whose frontmatter `deliverable_id` matches the baton —
grep-resolvable, the only declared source; no `deliverable_paths` key exists anywhere, and
`deliverable_id` is plan-level, never per-row. No such plan → no `shipped` arm. `shipped_in` is
the last commit in this session's own owned-commit list touching those paths — the commit after
which the baton's acceptance criteria hold. Resolve it by this session's own owned-commit
enumeration, sliced `<sha>~1..<sha>` per commit as § Resolve judgment points slices the brightline
walk (never an `oldest..newest` range, which attributes peer commits on a shared branch), filtered
on path-touch. This is its own step, reusing the slicing convention only: not the brightline walk's
conditional trigger (it runs only once `stage_paths` is supplied and the gate still will not
resolve), and **never** its code-only `.md`/`.yaml`/`.yml`
filter, which discards the doc-only commits batons usually ship in. One full-length sha per baton
(`git rev-parse` form) — never a range, PR ref, list, or the close's own commit-tail sha; the
engine derives and defaults none. **No fallback arm**: no commit touched the deliverable → not
`shipped` — routes to `closed` (with `closed_reason`) or `continued`, never a placeholder or
nearest sha.

**An entry is silently dropped unless three preconditions hold**: an object (never a bare string); this session holds the claim; the record is still active under `state/handoffs/` at `apply` invocation (not a later commit-tail moment). Miss one and `apply` drops the entry with no error — a silent skip, not a raised error. **Separately, reachability**: the whole disposition leg runs only when `decisions` also carries a `subject` — a payload emitted on a close with no `subject` is read by nothing.

**Two reachable states get no entry at all — deliberate omission, a narrow named carve-out, never the memo's blanket exclude-by-omission rule (which told this repo to omit every non-`shipped` baton and starved the disposal leg).** (1) The deliverable is carried only by the close's own commit: no `shipped_in` sha exists yet, no `closed_reason` is honest, `continued` is refused. **Payload: omit the baton**, and the terminal stamp is owed to the residual hand route (§ Genuine EM actions). (2) The record was already archived — typically by `/handoff`'s supersession route, the only writer of `deployment_state: continued`, which archives the predecessor in the same move on a clean chain. **Payload: omit the baton**; any stamp still owed is the same residual hand route. **Nothing wider** — a `closed`/`abandoned`/`continued` baton outside these two named states is always emitted.

**The payload implies a ceremony order — transition, dispose, archive — not optional.** `continued` is refused unless `deployment_state` already reads `continued` (transition before disposal); disposition is refused once the record has left `state/handoffs/` (disposal before archival, never after). A successful disposal releases this session's claim; `closed`/`abandoned` alike land the record at `deployment_state: closed`.

## Relocated from quick-wrap Step 2

  **A citation does NOT pin a record in place, and archiving a cited one does not dangle.**
  `plan.schema.json` does constrain `sizing_object` to `^state/sizings/.+\.yaml$` and the plan is
  never repointed — but the FK is archive-agnostic by design:
  `coordinator_core/ops/_sizing_citation.py::resolve_sizing_citation` resolves live-then-archive,
  probing `archive/sizings/**` by basename, and both consumers call it
  (`assert_plan_sizing_citation`, `dispatch_emit/emit.py`). A value resolving only under `archive/`
  is correct, not broken — the sizings sibling of the existing handoff FK fallback. So archive
  every terminal record; `close_gate.terminal_sizings` filters on status alone, which is correct as
  built rather than a producer gap.

---

  (the schema enum admits only `open`/`claimed`). Same first-hand-observer ground as the
  `dispatch`-routed sizing below — the session that did the work observes its own completion.
  Leaving it unstamped strands a claim no successor will ever release, and
  `sweep-terminal-handoffs` never archives it — it classifies an unstamped record `not-terminal`
  and walks past. Nothing downstream catches this: there is no boot-time sweep behind it. Both
  keys, or the baton sits in `state/handoffs/` indefinitely and every roadmap that counts it reads
  behind its real state. The stamp makes it archivable; the drain below is what files it.

---

**Pass `session_id` explicitly — the op refuses without it.** Scope is "none", so identity is
never taken from the environment, and `cwd` does not supply it either: `cwd` selects which tree is
scanned, nothing more. With no explicit `params.session_id` and no carried identity on the wire the
op returns `caller identity could not be established`, rather than falling back to the environment
of whoever spawned the warm server and committing one session's paths under another's claim. Both
params are required in practice: `cwd` for the tree, `session_id` for the identity.

## Relocated: handoff trigger 4 and finishing-a-development-branch validation prose

**Trigger 4 (review-owed close) is an instance of this same blocked-next-action skip, not a
second discharge.** The ratified closed class of un-runnable-here reasons is the roster given here.
Trigger 4 qualifies only when the
owed review is un-runnable in this session for a reason on that class — a hard-stop oracle
disagreement, a
quota-exhausted dispatch, a live peer's files this session must not touch, or the `review_scale`
gate returning unresolved on the row-4 brightline inputs where the per-owned-commit summation
that would otherwise name the scale by hand is itself un-runnable in this session for a
separately named external reason (not merely un-performed) — each with its clearing event outside
this session's reach. Name the blocker and the event that clears it, in the
successor's remit, exactly as above — no parallel discharge for the review case, and no reason
admitted off this roster by analogy.
**A successor session existing is not itself a qualifying clearing event:** the clearing event is
the outside-the-session fact (a PM/reviewer-pool decision, a quota reset, a peer's landing) that
lets the review actually run, never merely the fact that a successor could pick this up. Naming a
successor without naming that fact is the "the next session can review this" tell
`workstream-complete/SKILL.md:82` already forbids, and does not qualify. `/handoff` itself reviews
nothing (`residue/065-does-not-review.md`) — the successor runs the owed review, against the
settled diff, at its own close.

---

If no such evidence exists, a scoped run beats a broad one: prefer targeted tests covering the touched files over the fast tier. Reaching for the fast tier at all means reaching for the grant first — this skill is not on the implicit-grant ceremony list (`/workday-complete`, `/workweek-complete`, `/merging-to-main`), so before invoking a resolved Tier F command, check (POSIX-host form below; on a PowerShell host
use the `.exe` launcher through the call operator — Shape W, `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`)
`tier-u-grant-cli check` (the same session-scoped token Tier U consumes). Exit 0 = granted, resolve and run via `coordinator-resolve-validation-cmd --fast` (rc 0 = resolved, run the result and capture its exit code; rc 2 = no `fast_test_cmd` configured — skipped, not failed). Exit 1 (ungranted) halts before invoking it: ask the PM for a session grant, run under a ceremony that already holds the implicit grant, or defer and report `Validation: skipped` for this invocation. Either way, a full-suite gate belongs to the merge ceremony downstream (Option 1 chains into `merging-to-main`, which runs its own CI-gated checks) — this step never substitutes for that gate. Interim caveat: a chained `fast_test_cmd` (`a && b`, `a; b`, a pipe) is denied by the invocation guard today — don't reshape the command to dodge it; configure `fast_test_cmd` as a single command, with multi-step logic in a wrapper script instead.

## Relocated from workstream-complete (judgment-point classes, brightline, tells)

**3 classes.** 1 = CLI-computable (not listed here). 2 = interpretation, but not *this EM's* — the
passage raising it already specifies the inputs and closes the output enum, so a differing answer
is demonstrably wrong, not merely differently defensible; demote when a demotion path exists,
else carry it as a judgment point **by necessity**, named as such. 3 = judgment/taste/tradeoff —
two competent EMs can disagree and both be right. **Do not author a fact as a judgment point when
the same passage specifies its inputs and output enum** — that is class 2. Calibration:
`completion-nature-classification` (four inputs, closed output enum off the diff) is class 2;
`finding-tradeoff-escalation-check` (below) takes a diff and a review posture but closes on no
enumerable output, so it stays class 3. A re-test names a class per item it **keeps**, not only
those it demotes — a keep with no stated class is the tell the test was not applied.

---

**Hand-measuring the brightline is a last resort, never a shortcut past the gate** — only once
`stage_paths` has been supplied and `review_scale` still returns `resolved: false`. **Sum
per-owned-commit diffs** (`<sha>~1..<sha>` each — `~1`, never `^`: cmd.exe eats a literal `^` in
argv on Windows), **never a range across `oldest..newest` — a shared branch adds every peer commit
landed in the window (specimen: 33,246 LOC against its own 16,037)**, and **count code only**
(`.md`/`.yaml`/`.yml` excluded). Method and evidence: `coordinator/docs/wiki/ceremony-calibration/workstream-complete-review.md`
§ Hand-measuring the brightline.

---

**Capping with the review unrun is forbidden; `verdict: pending` is not the escape hatch.** Tells
to trampoline instead: "the next session can review this"; `reviewer: waived` paired with a
non-`waived` verdict; a range narrowed to one commit because the honest range was refused;
"mandatory" reasoned as advisory. Tripwire: `PARTITION-MANDATORY`.

---

**A stamp line can carry a failed archival move.** The sweep reports `status draft -> implemented`
and `N of M moves failed` on one line — move any remainder, or the plan's
`.workflow.mjs`/`.emitted.json` sidecars stay orphaned in `docs/plans/`.

## Relocated from workstream-complete (overlap re-check, Kira routing, session-shape)

**Spinoff overlap re-check, same step.** `/pickup`'s "no overlapping handoff" reconcile is point-in-time — a concurrent peer can fork a handoff for the same scope while this session planned, reviewed, and executed, so the pickup-time finding does not stay true through to close. Before reporting complete, list every open (`kind: spinoff`) handoff this session or its chain authored, and for each, <!-- VERBATIM -->`git log --since=<its authored-at> -- <its named scope/paths>` against `state/handoffs/` and the scope paths themselves. A hit means the scope landed (by this session or a peer) since the spinoff was forked — surface it to the PM as a candidate for `superseded`/`consumed` rather than leaving a stale spinoff open for a peer to pick up. No hit is the ordinary case — omit the line. `coordinator/docs/wiki/ceremony-calibration/workstream-complete-review.md` § Re-check for overlapping peer spinoffs at workstream-complete.

---

**`jp-session-shape` is honoured by the tail but never reflected back in `brief`'s gate readout** — a re-`brief` still shows `gates.session_shape.disposition` at the original detector verdict, exit 0, no diagnostic. Not a discarded decision: confirm from `apply`'s output, never re-`brief`, never re-answer or reach for `override-known-in-flight`.

---

**The relay fallback's last turn, every mode (hands-on, pm, ceo).** An accepted
`emit-dispatch-workflow` submission closes in-run and never reaches this ceremony. Only when the
engine refused it does this fire, in the same EM turn as `dispatch.land_run`, after the PM
accepts the execute digest. It never commits the run's product changes itself — the terminal
commit already landed them. It is bookkeeping: plan status, lessons, docs, commit/merge hygiene,
handoff. The § Final Summary one-line-plus-exceptions output IS the
`close` wake digest: its one-line verdict maps to `outcome`, its exceptions map to
`decision_required` and `deviations`.

## Relocated from spinoff and uhura skill bullets

- **`reviewed_at_workstream_complete:` does NOT apply to spinoffs.** Spinoffs are forks authored mid-session, not continuations of a session's own work — the workstream-complete review marker tracks what the *current* EM reviewed before handing off a workstream they were executing. A spinoff has no executed diff to review; it is a brief for someone else's future session. Do not add `reviewed_at_workstream_complete:` to spinoff frontmatter.

---

- **Don't bake content generation into this skill.** No heuristic templates that fill `## Specification` from the slug. The body is the value — the scaffold provides the shape, the EM provides the content.

---

- **Don't auto-delete or auto-merge spinoffs that get picked up.** Spinoffs follow the standard handoff lifecycle on consumption: `/pickup` mutates frontmatter in place, then the picking-up session's `/handoff` (chain-archival) or `/workstream-complete` moves the file to `archive/handoffs/`. The `<!-- consumed: -->` marker is deprecated — do not write it.

---

- **Don't replace `/handoff` with `/spinoff`.** They serve different needs. The writer-of-spinoff still ends their own session with `/handoff`.
- **Don't migrate prior orphan-promotion handoffs.** Their lifecycle is over; renaming retroactively is churn. New spinoffs use the `kind:` field; old ones stay as-is.

---

- **The apparatus persists nothing but the holder record — the rulings it carries are a different
  matter.** No triage log, no escalation queue, no peer facts — `/group-em`'s no-registry rule
  applies to the apparatus unchanged, and the one-line holder record is the same legibility
  carve-out the Group EM already won. That is not a bar on committing a PM ruling itself: per
  "Downward" above, a ruling becomes actionable only as a record, and the record commits the
  ruling's **bounds**, not only its verdict — a verdict without its bounds is re-litigated on
  first contact.

---

- **Does not manufacture PM authority**, including by relaying an EM's claim that the PM already
  said something. A peer's report of a PM decision is not a PM decision: find the record or treat
  it as unmade.

## Relocated from learn-lessons rules

- **Universals-pending is a post-run count, not a pre-run stop.** A local run hands back
  `route-to-central`; surface ≥ 20 in the Phase 8 report with a central-run recommendation.
- **Never fabricate a routing `id`** — every cited id must exist in its extraction. Never
  hand-correct a router's fabricated output; re-dispatch it instead.

---

- **Fail-close:** a strip-list id with no routed sibling record blocks the run's `COMPLETE`
  sentinel — surface to the PM, don't push through.

---

- **Local mode auto-applies** `discard`/`wiki-append`/`retag-local`/dedupe/age-sweep, plus a
  tradeoff-free `agent-prompt-edit`, `hook-edit`, `script-edit`, `snippet-sync-update` or
  `project-structural` row below plan weight. The PM-surface list keeps only direction and taste
  calls: `doctrine-edit`, `memory-pointer`, `doe_escalation`, and product or taste choices.

## Relocated from workstream-complete (EM actions, review survivors)

- **Execution-observations fold**: read each sidecar's `divergence` as quoted narrative, never EM-authored prose; surface a crashed-executor marker before deleting it. For a plan carrying a `## Tasks` spine, cite `plan-completeness status <plan-path>`'s divergence rollup — including its non-conformant count — rather than re-reading N per-chunk sidecars one at a time; a plan predating the spine still reads sidecars directly.

---

- **An idle subagent has not failed.** A review that never delivered its verdict is recovered from its transcript under `subagents/` (`stop_reason: end_turn` means it finished), never replaced with `em-verified` — that overwrites an independent finding with the author's own. `AN-IDLE-SUBAGENT-HAS-NOT-NECESSARILY-FAILED`.

---

**Verify once and trust it:** a close-time suite or oracle check runs once, foreground — no rerun loops, no background waiters (`coordinator/docs/wiki/test-design-discipline.md` § Verify once and trust it).

---

**Review — 4 class-3 survivors, no mechanical rule for any**, so none demotes: `shared-schema-touch-check`, `governing-spec-identification`, `finding-tradeoff-escalation-check`, `shallow-row3-waive-check` (`coordinator/docs/wiki/ceremony-calibration/close-ceremony-residue.md` § Review class-3 survivors). The other four named there — `review-partition-strategy`, `reviewer-count-on-oracle-disagreement`, `review-dispatch-vehicle-choice`, `quota-retry-vs-escalate` — are not judgment points of this ceremony: they live inside the execute workflow's review stage (`coordinator/skills/execute-plan/SKILL.md`, `review-brightline-gate`).

## Relocated from cloud-channel step 1

1. **Record the operator.** Cloud commits are authored `Claude <noreply@anthropic.com>` and carry
   no trace of the human whose session made them. That is what makes `/consolidate-git`
   hold them for a verdict instead of absorbing them. Load the GitHub MCP tools with
   `ToolSearch`, call `get_me`, and run
   `git config --global coordinator.operator "<id>+<login>@users.noreply.github.com"`. The
   `prepare-commit-msg` hook stamps it on every later commit as an `Operator:` trailer. If
   `get_me` is unavailable, skip this step; nothing else depends on it.

## Relocated from workstream-complete (Final Summary, does-not-do)

**A baton shipping here can newly close its whole chain.** Run
`"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/baton-chain-closure" signal <this-handoff-path>` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\baton-chain-closure.exe"`, same arguments) after this ceremony's own
close. It re-derives chain closure from disk and emits nothing unless this baton's whole chain has
resolved — silence is the common case. Output already conforms to `group-em-output-contract.md` —
do not re-shape it. **Do not run `chains` here**: that verb enumerates the corpus and is
diagnostic, never PM-facing.

---

**`not-applicable` is not `indeterminate`.** `not-applicable` = nothing to look at (e.g. a `session-handoff`'s leg A resolves via `deliverable_id`/plan `status:` and finds no live plan) — stays silent, as `clean` does. `indeterminate` = the gate tried to look and couldn't, and must be reported. Tripwire: `NOT-APPLICABLE-SPANS-TWO-SILENCES`.

---

- Rebuild the Step-0 session-shape gate, the coverage judgment point, or `resolve_repo_root` — already correct.
- Compose or extend `apply_base.py` — a deliberate divergence from the `pickup`/`baton`/`merge`/`consolidate` lineage.
- Propagate `/workday-complete`'s dirty-tree auto-disposition — stricter surface here, on purpose.
- Auto-resolve tier-A oracle disagreement — a hard stop; needs `/autonomous` plus a recorded reviewer.

## Relocated from workstream-complete (apply commit tail, plan stamp)

**`apply` commits — `_run_close_commit_tail` is not optional.** It runs unconditionally,
immediately after `_execute_directives` returns, gated only on `decisions` carrying a `subject`
(and `sid`) — the same `subject` the disposal leg requires. When it fires it folds the
`handoff_dispositions` ship-stamps into that commit's `stage_paths` **before** committing, so the
stamps land inside `apply`'s own commit, never separately-committed. **Never read `apply`'s exit
as leaving nothing landed.** Then, still yours to make:

1. **Scoped commit** of the completion entry, Session Ledger row, and your own files, per
   `snippets/scoped-commit-route.md` — a **second** commit, landing after `apply`'s own close
   commit and never carrying the stamps itself.

---

**A run-stamped plan already carries `implemented`; the ceremony verifies it, never restamps.**
Where `land_run` did not stamp, `d-stamp-plan-implemented` is gated engine-side (a blocked stamp is not a failed one) and carries three empty-`resolves` judgment points on its `depends_on`:
`jp-open-spine-rows-block-stamp` (unwaived `open` rows, or `indeterminate`),
`jp-landed-reconciliation-block-stamp` (plan `landed` with unticked ACs),
`jp-review-receipt-block-stamp`. An unresolved one lands in `report["blocked"]` under
`HALTED_AT_JUDGMENT`, **not** `report["failed"]` — a close exits non-failing with no stamp.
`waived_open_spine_row_ids` clears leg 1's `applicable` arm only. Never build a doctrine gate
beside these — report the incomplete, resolve the leg. Tripwire:
`AN-HONEST-INCOMPLETE-DOES-NOT-EARN-THE-WRAP-OFFER`.
