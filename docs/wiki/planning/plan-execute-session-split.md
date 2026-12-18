---
title: Plan/Execute Session Split — Execution Defaults to a Fresh Handoff
created: 2026-07-09
type: doctrine
related:
  - plugins/agent-coordinator/coordinator/docs/wiki/em-operating-model/workflow-orchestration.md
  - plugins/agent-coordinator/coordinator/skills/handoff/SKILL.md
  - plugins/agent-coordinator/coordinator/skills/execute-plan/SKILL.md
  - plugins/agent-coordinator/coordinator/skills/review/SKILL.md
  - plugins/agent-coordinator/coordinator/docs/wiki/reviewer-pipeline/review-integration-doctrine.md
provenance:
  - distilled: 2026-11-13
    run_id: 2026-11-13-11h40
---

<!--
Purpose: Canonical doctrine for the plan→execute session boundary. Names the reversal (default
same-session execution → default fresh-session execution via handoff), the empirical driver
(context-saturation tool-call instability, first captured here), the pinned mechanism
(execution handoff + plan-frontmatter authorization stamp), the three sanctioned exceptions
(/autonomous, token-economics carve-out, `/mise` invocation), and the anti-deferral reconciliation
that keeps this narrow rather than a general handoff-at-any-tidy-point license.
Negative-spec: NOT a rewrite of handoff/execute-plan/review mechanics (those skills own their own
procedures and cite this doctrine); NOT a license to hand off at any convenient stopping point —
the trigger is review-integration completing with execution work still pending, not "felt like a
good pause"; NOT the same
observation as workflow-orchestration.md's mid-execution compaction risk (see § Relationship to
workflow-orchestration.md below); NOT a bare-date stamp — `execution_authorized_sha` binds the
stamp to plan CONTENT and must be re-verified by every consumer, not just checked for presence.
Domain vocab: execution handoff, execution_authorized_by, execution_authorized_at,
execution_authorized_sha, execution_authorized_note, Plan to Execute, context saturation,
token-economics carve-out, plan-frontmatter authorization stamp, content-binding, write-bar.
-->

# Plan/Execute Session Split — Execution Defaults to a Fresh Handoff

## The rule

Planning through review-approval and review-integration stays in one session — that part of the
pipeline does not change. What changes is the tail: **after review-integration completes, the
default is a fresh session, not same-session `/execute-plan`.** Instead:

1. The EM writes an **execution handoff** — a `kind: session-handoff` handoff (no new `kind:`
   value, no new frontmatter enum) whose next action is `/execute-plan <plan-path>`, carrying
   `deployment_state: ready_to_fire` and a `## Plan to Execute` body section (see § Pinned
   conventions below) — and stops. Writing (or picking up) the baton IS the PM's authorization;
   there is no separate PM-ask step to insert before it.
2. A **fresh session** picks up the handoff and runs `/execute-plan`, which mints the plan's YAML
   frontmatter authorization stamp of record from the act of invocation itself (or re-verifies an
   existing one):

   ```yaml
   execution_authorized_by: PM
   execution_authorized_at: <YYYY-MM-DD>
   execution_authorized_sha: <hash>
   execution_authorized_note: "<verbatim PM utterance>"
   ```

   `execution_authorized_sha` binds the stamp to the plan's CONTENT at authorization time, not
   merely a date (see § Content-binding below for the failure mode this closes and the exact
   recipe). `execution_authorized_note` is the self-attesting field — see § Write-bar below.

   The stamp is minted at invocation, never earlier. Stamping ahead of the invocation binds a sha
   to a plan body that can still change, which is precisely the drift `pickup-assemble
   stamp-check`'s STALE-substantive halt exists to catch — an early stamp manufactures that halt
   rather than recording anything.

This reverses the prior default, in which after a plan cleared review the EM only paused to ask
the PM before invoking `/execute-plan` in the same conversation — a "yes" meant same-session
execution by default. That is now the exception, not the rule (§ Default vs. exceptions below).

## The empirical rationale

**This is the first capture of this observation in the repo — there is no prior doctrine stating
this failure mode.** Executing a plan in a session already saturated with the full planning +
review + doctrine context degrades model reliability: tool-call channel leaks and instability were
observed on 2026-07-09 in exactly this shape — a single session carrying plan authorship, review
dialogue, and integration all the way through into execution. The failure surfaces as corrupted or
dropped tool-call framing, not as an obviously-wrong answer, which makes it dangerous: a saturated
session doesn't announce degraded reliability, it just starts losing tool calls.

The fix is not "be more careful" — it's giving execution a context budget that hasn't already been
spent on the plan/review dialogue. A fresh session that picks up the handoff reads the plan and the
authorization stamp fresh, with a full context budget dedicated to execution alone. This is why the
fresh session is framed as the **superior** next action for execution, not a courtesy pause before
it — the empirical driver is a reliability argument, not a process nicety.

### Confidence and review trigger

**Honest confidence note:** the empirical driver above is a SINGLE observation — one session, one
day, no reproducer, no frequency estimate. This doctrine reverses a repo-wide default
governing every plan execution on the strength of that one observation. The reversal is adopted on
a cheap-and-reversible basis: the mechanism (a handoff + a stamp) costs little to run and little to
undo, which is the right posture for acting on a strong-but-unproven signal — but n=1 is n=1, and
this note exists so it does not calcify into settled law without ever being re-examined.

**Falsification trigger:** re-evaluate this default if either holds — (a) fresh-session executions
picked up via the execution handoff exhibit comparable tool-call instability to what same-session
execution showed (i.e. the fix doesn't fix it), or (b) the saturation→instability link fails to
reproduce across a reasonable number of same-session execution-handoff cycles under instrumented
saturation (i.e. the failure mode this doctrine exists to prevent turns out not to recur). Either
result should trigger a revisit of the default, not a quiet dismissal of the trigger.

<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-11-003, batch-11-004 -->
The deferred enforcement hook and this n=1 falsification trigger are owned by a `state/improvement-queue` entry for the instance-3 revisit, so the trigger has a tracked owner.

### Relationship to `workflow-orchestration.md`

`workflow-orchestration.md` is adjacent prior art on the general theme "EM context is the
instability risk," but it names a **different** failure and a **different** fix. That doctrine
addresses **mid-execution compaction**: an EM hand-orchestrating a multi-wave plan burns its own
context holding the wave-map, and compaction mid-run loses that state — the fix is a background
Workflow that keeps the orchestration out of the EM's context entirely. This doctrine addresses
**pre-execution saturation**: a session that is still context-fresh at the point `/execute-plan`
would start, but has already spent its budget on planning and review dialogue before execution
even begins — the fix is a session boundary, not an orchestration primitive. A plan can (and
routinely will) need both: a fresh execution-handoff session at the front, *and* a background
Workflow once that fresh session starts orchestrating multi-wave execution.

## Pinned conventions

These exact strings and shapes are the contract. Every surface that implements this doctrine
(review, handoff, execute-plan, pickup, autonomous, writing-plans) uses them byte-identical — do
not paraphrase.

- **Mechanism name: "execution handoff"** — a `kind: session-handoff` handoff whose next action is
  `/execute-plan <plan-path>`. No new `kind:` value, no new frontmatter enum is introduced by this
  doctrine. It carries `deployment_state: ready_to_fire` like any other pickup-ready continuation
  handoff.
- **Plan-frontmatter authorization stamp** — set in the plan document's YAML frontmatter
  (`docs/plans/*.md`):

  ```yaml
  execution_authorized_by: PM
  execution_authorized_at: <YYYY-MM-DD>
  execution_authorized_sha: <hash>
  execution_authorized_note: "<verbatim PM utterance>"
  ```

  The presence of `execution_authorized_at` with a date **is** the authorization of record. It
  replaces the old, weaker definition — "the PM said 'execute' somewhere in this chat" — with a
  disk-persisted fact a fresh session with zero chat history can read and verify. It is minted by
  the authorizing act itself — the reviewing session writing (or a fresh session picking up) the
  execution handoff, or a direct `/execute-plan` invocation — never checked as a precondition
  before that act.

  **Write-bar (when the stamp may be written).** The stamp is written ONLY when the PM's message
  NAMES execution — "execute", "proceed to execute", "run it", "go ahead and execute", or an
  unambiguous captain's-order "go" idiom ("make it so", "engage", "hit it", "let's fly").
  Plan-approval words ("looks good", "lgtm", "approved", "nice") authorize the PLAN, NOT its
  execution, and MUST NOT trigger the stamp. If in doubt, the stamp is not yet warranted.
  Read for execution-naming INTENT, not keyword presence — a phrase like "ship it" is
  colloquially ambiguous (it can mean merge/ship a diff rather than execute a plan) and should be
  judged in context, not pattern-matched.

  **`execution_authorized_note` — self-attesting.** Captures the PM's actual authorizing
  utterance verbatim (or a close paraphrase if the utterance is long), so a fresh session and any
  auditor can see exactly what was authorized rather than trusting that the stamp-writing session
  read the PM correctly. A stamp without a note that names execution is a signal the write-bar may
  not have been met.

  **`execution_authorized_sha` — content-binding.** A bare date stamp survives a post-approval
  amendment: PM approves → EM stamps → EM edits the plan body (adds a phase, changes a file
  target, alters scope) → a fresh session picks up the handoff, sees a valid stamp, and executes a
  plan the PM never approved in its amended form. `execution_authorized_sha` closes this hole by
  binding the stamp to the plan's executable BODY content, not just a timestamp.

  **Canonical hashing recipe** (byte-identical everywhere — every consumer cites this exact
  command, never re-derives it):

  ```
  awk '/^---[[:space:]]*$/{fm++; next} fm>=2{print}' <plan-path> | git hash-object --stdin
  ```

  This hashes the plan BODY — everything below the YAML frontmatter delimiters — so writing or
  reading the stamp fields in frontmatter never invalidates the hash; only a material change to
  the executable body does.
  This recipe assumes LF line endings — plan files must not be CRLF, since a CRLF frontmatter
  delimiter could fail to match and fold the frontmatter into the body hash.

  **Set:** at the `coordinator:review` Exit gate, when the stamp is written — after the plan body
  is final, computed against the approved body text.

  **Ordering — the stamp is the LAST write of the approval commit.** The approval step naturally
  does body bookkeeping alongside the stamp: on a LEGACY plan (no `grouping_approvals`
  frontmatter block), ratifying deferred task rows via the read-tolerated per-row
  `pm_approved: true` bool — a `plan-tasks` body-fence edit; either way, also updating the
  plan-header `Status:` line and folding a final integration note. Every one of those is a BODY
  edit and therefore invalidates a hash computed before them. On a GOVERNED plan, by contrast,
  landing a grouping's `status: approved`/`pm_utterance`/`digest` fields for whichever of
  `do`/`defer`/`ruled_out` the approval covers is a **frontmatter** edit and does NOT invalidate
  the hash — the recipe excludes frontmatter by construction (see above). Therefore: land ALL
  plan-body edits the approval entails FIRST, then compute the recipe, then write the frontmatter
  stamp fields (which, on a governed plan, now includes the grouping-approval fields alongside
  `execution_authorized_sha`/`_note`). The stamp write must be the last body-affecting operation
  of the approval commit — and since the recipe excludes frontmatter, writing the stamp itself is
  safe by construction. A hash computed before the same-commit body edits describes a body state
  that ceased to exist the instant it was recorded — the gate is then stale at birth, and every
  downstream reader gets a STALE verdict that means nothing. If a body edit is unavoidable AFTER
  the stamp lands (a `Status:` line pointing at an execution baton that does not exist until the
  handoff is written), re-stamp in that same follow-up commit rather than leaving the binding
  stale — carry the reason in `execution_authorized_note`. This is exactly the ordering bug a
  grouping's membership digest is built to make detectable on a GOVERNED plan: the digest covers
  the sorted (row id, disposition) set for that grouping, so flipping a row's disposition after
  computing it changes the set the digest describes, and a subsequent recompute-and-compare
  surfaces the mismatch rather than silently trusting a stale approval.

  **Re-verified:** at BOTH `execute-plan` Phase 1 (the "Confirm authorization" step) AND `pickup`
  Step 3.4e — the consuming session recomputes the recipe against the plan file as it currently
  stands and compares the result to `execution_authorized_sha`.

  **Stale → triage the delta, then re-stamp or halt. Never wave through, never halt reflexively.**
  A STALE verdict does not by itself mean the PM's approval was invalidated — it means the body
  changed; whether that change matters is a separate question the reader must answer, not skip.

  1. Diff the plan body across the stamp commit to see what actually changed:
     `git log --oneline -S"execution_authorized_sha: <stamped-hash>" -- <plan-path>` to find the
     stamp commit, then `git diff <stamp-commit>..HEAD -- <plan-path>`.
  2. Classify the delta. **Authorization bookkeeping** — a `grouping_approvals` block landing on a
     GOVERNED plan (or, on a LEGACY plan, the read-tolerated per-row `pm_approved:` flip), the
     plan-header `Status:` line, review-integration notes, typo/formatting — is not a change to
     what the PM approved. **Substantive** — a new chunk or task-spine row, a changed file target,
     altered scope or acceptance criteria, a reversed decision, or a row moving between groupings
     without the corresponding grouping's `digest` being recomputed — is.
  3. Bookkeeping-only → **proceed, and do not re-stamp** (why:
     `execute-plan-residue.md` § Authorization stamp). Re-stamp on UNSTAMPABLE and on a Group-EM
     delegated approval; there, record why in
     `execution_authorized_note` via the CLI's `--append-note <text>` flag — do not
     overwrite the PM's verbatim utterance. `--append-note` appends `<text>` onto whatever the field
     already holds (onto an absent or empty note it behaves as a plain set — no leading separator);
     `--note` is the sibling flag and still REPLACES the field wholesale, which is correct for the
     FIRST stamp at the review Exit gate (nothing to preserve yet) and wrong on a re-stamp, where it
     would destroy the PM's verbatim authorizing words. The two are mutually exclusive — passing both
     is a usage error. The separator between the existing note and the appended text is a literal
     two-character `\n` (the characters backslash-n, not an actual newline byte) — deliberate, since
     a real line break would break the single-line-per-field frontmatter primitives this tree uses.
     Re-running an identical `--append-note` is a genuine no-op: the convergence check asks whether
     the existing note already *ends with* the given text, not whether it equals it, so a repeated
     re-stamp cannot grow the field without bound. (Rewriting the note is safe under either flag, and
     so is repairing one by hand: `execution_authorized_note` is frontmatter, which sits outside the
     body hash the stamp binds to per the canonical hashing recipe above, so editing it does not
     re-stale the stamp.)
     Then proceed. This leaves a real binding for the next reader instead of a known-broken one.
  4. Substantive → surface the specific delta to the PM and STOP. Do not execute on a body the PM
     did not approve. This is the case the gate exists for.
  5. Cannot classify confidently → treat as substantive and surface. The asymmetry is deliberate: a
     needless PM ask is cheap, executing an unapproved amendment is not.

  This triage is doctrine, not EM improvisation, for a mechanism-level reason: a gate that reports
  STALE routinely gets waved through routinely, so the failure mode is desensitisation, not
  obstruction — the triage exists to keep a STALE verdict meaningful.

  **Post-execution body amendment — a third case, distinct from bookkeeping/substantive above.**
  The bookkeeping/substantive ladder above is a **PRE-execution** remedy: it assumes execution
  hasn't happened yet, so re-stamping (bookkeeping) or halting-to-ask (substantive) both still make
  sense as next actions. A plan already `status: implemented` that later needs its body corrected
  (a post-hoc doc fix, a correction discovered after execution) has no "before proceeding" left to
  gate — proceeding already happened. Re-stamping such a plan would falsely assert the PM
  authorized the corrected text, when they only ever saw the pre-amendment body. The convention:
  record the amendment explicitly instead of re-stamping —

  ```yaml
  body_amended_post_execution: true
  body_amendment_note: "<what changed, and why the stamp is deliberately not recomputed>"
  ```

  Deliberately do **not** re-stamp `execution_authorized_sha` in this case. A future re-verification
  (`execute-plan`/`pickup`, or any computed-skills pass that happens to touch an implemented plan)
  reporting this plan STALE against the pre-amendment sha is **expected and correct, not a defect**
  — the STALE verdict is telling the truth: the current body diverges from what was authorized, and
  the divergence is documented, not accidental. This case is orthogonal to the bookkeeping/
  substantive ladder above — don't fold a post-execution amendment into "bookkeeping → re-stamp"
  just because it superficially looks like tidy paperwork; the ladder's re-stamp path is a
  pre-execution remedy and doesn't apply once execution has already occurred.

- **Execution-handoff body section** — every execution handoff's body includes a `## Plan to
  Execute` section containing (a) the plan path, and (b), when a stamp already exists, a line
  citing the plan's `execution_authorized_at` (and, per the content-binding above, its
  `execution_authorized_sha`). Handing off — or picking up — the baton is itself the
  authorization; a pre-existing stamp is not a precondition for either act. When `/pickup` Step 1
  (Classify, Load, and Reconcile Against Reality) finds a stamp already present, it re-verifies
  `execution_authorized_sha` against the current plan body (the staleness leg, unaffected by this)
  rather than trusting the handoff prose alone; when none exists yet, invoking `/execute-plan`
  mints it.
- **Canonical doctrine home** — this file,
  `coordinator/docs/wiki/planning/plan-execute-session-split.md`. Every other surface that touches this
  boundary (review, handoff, execute-plan, pickup, autonomous, writing-plans, and the CLAUDE.md
  layer) cross-references it by this exact path rather than re-deriving the rule locally.

## Default vs. exceptions

- **DEFAULT (interactive sessions).** Review-integration completes → the EM (1) writes an
  execution handoff via `/handoff`, (2) stops — writing (or picking up) the baton is itself the
  PM's authorization, so no wait for a write-bar utterance gates the handoff. If the PM does
  explicitly name execution in-session first (see the write-bar above), the EM may stamp the plan
  frontmatter immediately as a courtesy record; otherwise the stamp is minted downstream, at
  `/execute-plan` invocation. A fresh session picks the handoff up (`/pickup`) and runs
  `/execute-plan`, which mints or re-verifies `execution_authorized_sha` before proceeding.

- **EXCEPTION 1 — `/autonomous` mode.** No PM-ask, no handoff; execution continues same-session
  straight into `/execute-plan`. Autonomous mode already bypasses the review checkpoint (it isn't
  waiting on a PM approval to stamp) and exists specifically to run continuously through
  compaction rather than stop at session boundaries — the default-handoff behavior does not apply
  to it at all. **The stamp is intentionally ABSENT under `/autonomous`** — the review checkpoint
  was bypassed upstream, so there is nothing to stamp. The stamp is the authorization-of-record
  for the DEFAULT (handoff) path only; under `/autonomous` the sentinel
  (`<gettempdir()>/coordinator/_fleet/autonomous-run-${SESSION_ID}`) is the authorization — but the sentinel path is now shared
  with EXCEPTION 3 below, both writing the same path with different content.
  A future auditor or fresh session reading stamp-absence together with the sentinel must read the
  sentinel's CONTENT, not merely its presence: only content `autonomous` supports treating the run
  as authorized-by-autonomous; content `mise-en-place` means EXCEPTION 3 applies instead. Bare
  presence alone is not sufficient to conclude "authorized-by-autonomous" — see EXCEPTION 3 for the
  sibling case.

- **EXCEPTION 2 — token-economics carve-out.** Same-session execution is permitted, narrowly, only
  when ALL of the following countable conditions hold — "feels fine" / unmeasured judgment is
  explicitly disallowed, and if any of (a)-(c) fails, the default (handoff) applies:
  - (a) NO auto-compaction has occurred in this session yet, AND
  - (b) the plan's task-spine is ≤ 3 tasks (single-phase plans qualify), AND
  - (c) the EM logs the carve-out to the flight recorder with the measured plan-size and
    compaction-count.

  This is a rare carve-out, not a default-in-disguise — the bound exists because the actor judging
  "not saturated" is the same actor the empirical driver (§ The empirical rationale) says cannot
  reliably self-report saturation; a countable, externally-checkable bound closes that gap where
  self-assessment cannot. When this exception is taken, the EM still names it as a deliberate,
  justified choice, citing which of (a)-(c) it verified, rather than silently skipping the handoff
  step.

  **Enforcement — the session-freshness gate.** This carve-out is not merely documented, it is
  ENFORCED at `/execute-plan` Phase 1's session-freshness gate (`skills/execute-plan/SKILL.md`
  Phase 1 step 3), which runs after the "Confirm authorization" step and before any executor
  dispatch. The gate is the mechanical checkpoint that makes (a)-(c) above a checked artifact
  rather than an EM-self-graded honor system.

  **Fresh-vs-same-session discriminator.** The gate answers ONE factual question the EM can
  answer without introspecting context saturation: *did THIS session author/review this plan
  (same-session invocation), or did it pick the plan up fresh (fresh execution session — e.g.
  via `/pickup` of an execution handoff)?* This discriminator is the load-bearing fact that scopes
  the ≤3-task bound (condition (b) above) to the same-session carve-out ONLY — a fresh session
  executes plans of ANY size; the ≤3-task bound never applies to it. Conflating "fresh session"
  with "same session" and applying the ≤3-task bound universally would break the default path
  this doctrine exists to establish (§ The rule above).

  **Background-Workflow vehicle breaks the ≤3-task bound (PM-directed).** The ≤3-task bound in
  condition (b) is a *proxy* for "the EM's context won't saturate during execution." That proxy
  assumes the executor's tool-output lands in the EM's window. A **background Workflow breaks that
  assumption**: executor tool-output stays out of the EM window entirely (the same property that
  makes a Workflow the default multi-wave vehicle — see `workflow-orchestration.md`), so the
  saturation the ≤3-task bound guards against does not apply. Therefore, when the PM *explicitly*
  directs same-session execution of a plan larger than 3 tasks, honoring that direction by running
  it via a background Workflow is legitimate — the ≤3-task proxy is moot because the mechanism it
  proxies for is absent. The EM honors the PM direction AND notes the mitigation (Workflow vehicle)
  as the reason the freshness bound does not bite. This is not a general relaxation of condition (b)
  for interactive same-session execution — it is specific to the out-of-window Workflow vehicle
  under explicit PM direction.

- **EXCEPTION 3 — `/mise` invocation.** No PM-ask, no handoff, no stamp — parallel to EXCEPTION 1,
  content-sensitive on the shared sentinel. A sentinel whose content reads `mise-en-place` is the
  authorization-of-record for a `/mise` run (basis: `mise-en-place.md:10` — "PM authorization is
  implicit in invocation"). The run's `state/mise-inventory/<run-id>.md` record — which carries the
  run's authorization basis (which plans/items the PM named at invocation, and when), not merely
  the chunk table — is CORROBORATING DETAIL, not the sole trace; the sentinel content is the
  primary, machine-written authorization-of-record. Sentinel-content `mise-en-place` vs
  `autonomous` distinguishes the two authorization bases: an auditor who finds stamp-absence plus a
  sentinel must read the sentinel's CONTENT to know which basis applies, and must not treat
  sentinel-absence-under-mise as unauthorized either (the sentinel is Phase-5-to-Phase-6 scoped,
  not a permanent record — the inventory record above is the durable trace).

## Anti-deferral reconciliation

`/handoff`'s anti-deferral core — "don't hand off when you could take the next action now" — stays
intact everywhere except this one boundary. It is tempting to read the plan→execute handoff as
exactly the tidy-pause deferral that rule forbids. It is not, for a specific, named reason: at this
boundary, the fresh session genuinely **is** the correct next action, because the empirical driver
above is about reliability degradation from context saturation, not about convenience or momentum.
Handing off here isn't punting work to "later" — it's routing the work to a session that can
actually execute it reliably.

This distinction is narrow on purpose. The plan→execute handoff is a **specific,
empirically-justified first-class trigger**, gated on review-integration having completed with
execution work still pending — it is not a general license to hand off at any tidy stopping point.
A plan that has NOT yet cleared review-integration and "feels like a natural pause" is still
exactly the deferral the NO-test forbids: STOP-and-dispatch (or continue), not hand off.
Review-integration-complete is the discriminator between the sanctioned trigger and the general
anti-deferral rule that still governs everywhere else.

## What does NOT change

- **Review-integration stays in-session.** The reversal only touches the boundary *after*
  review-integration completes — plan authorship, review dialogue, and integration remain one
  continuous session exactly as before.
- **`/spinoff` is still the wrong primitive here.** The execution handoff is a *continuation* of
  the same workstream's next phase (plan → execute), not a fork to a different workstream.
  `/spinoff` produces `kind: spinoff`, `predecessor: none` handoffs for genuinely different work;
  the plan→execute boundary is a `/handoff`-authored continuation, full stop.
- **`/autonomous`, the token-economics carve-out, and `/mise` invocation are the only exceptions.** Every other
  same-session execution shape is now non-default and needs the deliberate carve-out framing
  above, not silent inertia.

## Key Patterns for Multi-Plan / Multi-Workstream Execution

### Parallel execution for multi-plan dispatch

When executing multiple plans concurrently, resolve real write-sets first, then partition into
disjoint tracks plus a serial tail for any collisions. Observed pattern: resolving write-sets
across several plans found exactly one collision (16 files) — the response was three disjoint
parallel tracks running concurrently, with the colliding work handled as a serial tail after the
parallel tracks landed. This mirrors the general fan-out discipline (disjoint scopes, serial
commit for anything that overlaps) applied at plan-execution granularity rather than
task-dispatch granularity.

### Spawn-parallelization once foundation lands

PM directive: once a foundational tier is in, independent workstreams on disjoint
scripts are cleared to run as 2-3 concurrent build waves rather than serially — e.g. once a T0
foundation tranche landed, several dependent tranches proceeded as concurrent tracks. The only
hard gate is file-write-overlap on the shared tree, not a general serialization requirement —
the same disjoint-scope discipline as the multi-plan pattern above, stated as a standing
directive rather than a one-off observation.

## Where This Doctrine Is Wired (implementation reference)

This doctrine touches eight surfaces (E1-E8), useful as a map of where execution-model doctrine is
enforced or referenced:

- **E1** — this file (`coordinator/docs/wiki/planning/plan-execute-session-split.md`): the canonical
  doctrine home; all other surfaces cross-reference it by path.
- **E2** — `coordinator/skills/review/SKILL.md`: exit-gate cites this wiki.
- **E3** — `handoff/SKILL.md`: trigger-gate, NO-test handling, `## Plan to Execute` section.
- **E4** — `execute-plan/SKILL.md`: authorization defined as the frontmatter stamp, Phase 1
  read/confirm step, upstream entry points via `/handoff` + `/pickup`.
- **E5** — `pickup/SKILL.md` + `autonomous/SKILL.md`: Step 1 stamp-verification, `/autonomous`
  exemption.
- **E6** — global `CLAUDE.md` § Implementation Standards — Extensions (the EM-only clauses have no
  surviving heading under `coordinator/snippets/em-operating-doctrine.md` — the content lives only
  at the global-CLAUDE.md location).
- **E7** — `writing-plans.md`: execution-mode reorder — fresh session is the DEFAULT, with the
  same-session carve-out documented as the exception.
- **E8** — `coordinator/commands/mise-en-place.md`: Phase 5/6 sentinel write, and
  `mise-en-place.md:10`'s "PM authorization is implicit in invocation" as EXCEPTION 3's
  authorization basis.


## Pre-Dispatch Substrate Verification — Extended Rules

These rules extend § Codebase Research (before file mapping) and § Negative-Search Before Drafting with patterns that recur across plan failures but were not covered by the earlier rules.

### Writers-of-the-file enumeration (config mutation plans)

**Rule:** when authoring a plan that mutates a config file, grep every writer of that file (`grep -rln '<filename>' bin/ lib/ hooks/`) and read each one. Cite them in the plan's substrate section. Existence ≠ exclusive ownership.

**Why:** empirically, a plan wrote to the meta-repo's `settings.json` without reading `coordinator/templates/bin/platform-localize.py`, which already performed a wholesale-write to `settings.local.json`'s `extraKnownMarketplaces` key from a directory-scan — a two-writer tension on the same key, flagged at review as critical/major. The plan body's "Substrate verification" bullets named what existed but not what *wrote* to it.

Add a "writers-of-the-file" enumeration step between the path-verification row and the symbol-liveness row in every config-mutation plan.

### Inbound-reference grep for path-migration plans

**Rule:** when authoring a path-migration plan, grep the old path across `docs/`, `README.md`, and the project's wiki tree at plan-write time (Branch B), not at close-out. Inbound consumer docs reference the old path convention and ride below the file-overlap radar.

**Why:** the 2026-06-15 deep-research-workdir plan listed 9 pipeline driver files + 2 wiki + .gitignore + memo in scope. C4 closeout grep discovered 3 downstream consumer docs (`docs/architecture/systems/deep-research.md`, `docs/guides/coordinator-infrastructure.md`, `docs/guides/deep-research-infrastructure.md`) also referencing the old path. Caught and fixed inline as scope expansion, but the right move is to surface it at plan-write time.

Extend Branch B substrate verification to include: `grep -rn '<old-path>' docs/ README.md`.

### Parse-contract masquerade detection

**Rule:** when a plan brief contains a "Read X, locate heading Y, enumerate Z" step, ask "what is X's actual format, and is the parse contract codified?" If the producer's output format is free-form, the consumer's parse step IS a format contract — spec the producer-side schema explicitly OR carry the data inline to eliminate the indirection.

**Why:** empirically, a plan phase expansion specified "Read scout file, locate section_anchor heading, enumerate paths under that section (until next H2 or EOF)." Review caught it as a Markdown-parse contract masquerading as mechanical — path-line format unspecified, H2 boundary unverified. Fix: tighten the scout format to fenced YAML-under-anchor; the consumer parses YAML, not Markdown prose.

A "Read file / locate section / enumerate items" step in a plan is a specification-of-a-parse-contract, not a mechanical one-liner. Confirm the producer format before the plan body asserts the consumer can do it.

### Computed-value consumer sweep (extends shared-symbol reverse-reference scan)

The § Shared-State Pre-Flight Gate above covers *mutations* to a shared symbol's signature. This rule extends it to *mutations in how the value is derived or resolved*.

**Rule:** when a fix changes how a widely-consumed value is COMPUTED — a session id, a hash, a normalized path, a default resolution algorithm — grep every consumer that *namespaces/keys/branches* on that value and confirm the new computation doesn't break their assumption. This is the "runtime contract change → grep every assertion" discipline applied to value-derivation, not just call signatures.

**Why:** empirically, a spike switched a handoff-claim function's session-id resolution from a machine-shared sentinel file to a per-session env var (correct locally). But an existing same-machine concurrent-pickup guard relied on the OLD behavior — it namespaced the atomic-`mkdir` claim path on the session id, and same-machine sessions only collided because they shared the sentinel sid. Per-session sids → distinct claim paths → `mkdir` never collides → the guard silently never fired (split-brain dual pickup). The fix's author saw only the local correctness win, not the downstream consumer that assumed the shared value.

At plan-write time, for any proposed change to a computed value's derivation: enumerate every consumer that branches or keys on that value (not just callers of the API surface) and verify the new distribution doesn't break their assumption.

### Prior-art-checker corpus excludes `skills/` — manual skills/ grep required

**Rule:** `prior-art-checker` scans wikis, lessons, central queue, and optional peer repos — it does NOT scan `skills/**/SKILL.md`. A plan that authors a new predicate, classifier, or rubric must also grep `skills/**/SKILL.md` manually for an existing implementation, OR the named Opus reviewer must. A green-or-near-green pre-flight does NOT guarantee no skill collision.

**Why:** the 2026-06-18 /distill reshape plan invented a brand-new plan-ripeness predicate; prior-art-checker returned WARN on 3 completeness gaps but MISSED that `skills/plan-delivery-audit/SKILL.md` already IS the canonical done-vs-in-flight classifier (keyed on the real `status: implemented`). The Staff Engineer (the Opus reviewer pass) caught it and blocked.

Add a "grep skills/ for existing predicates" row to Branch B when a plan authors any new classifier, rubric, or predicate logic.

### Consumer audits must enumerate skill-altitude consumers, not just code

**Rule:** when auditing whether a doctrine surface "has a downstream consumer," the audit must scan SKILLS, agent prompts, and wiki narrative references — not just scripts that grep the artifact. A skill body that reads a plan section IS a consumer; an Opus persona prompt that references an artifact IS a consumer. Consumer audits that check only code will misclassify load-bearing surfaces as ABSENT and recommend retiring them.

**Why:** a workstream-complete ceremony-calibration audit initially recommended dropping the `## Deviations` table on ABSENT-mechanical-consumer grounds. PM corrected: `/distill`'s skill body reads plan bodies as the consumer ("any undocumented plan deviation means crystallizing something incorrect"). Both consumers were real; the audit caught the mechanical one and missed the skill-altitude one.

Consumer audit dispatches must explicitly request HARD (script-parsed), SOFT (skill body / agent prompt / wiki narrative reference), and ABSENT verdicts as three distinct buckets. Before recommending retirement of any doctrine surface, name the skills whose body reads it and confirm retirement doesn't break their reading contract.

### A `pending` gate/decision-table row is a lagging indicator — read the artifact before re-litigating

**Rule:** when a pm-gate or decision table shows a row marked `pending`, read the SHIPPED ARTIFACT (code header marker, decision record, closed type header) before surfacing it to the PM as an open fork. On a fast multi-session roadmap, table-lag is the common case — the table was never updated after the work shipped. Re-opening a ratified decision because the table still says `pending` is the re-litigate-a-ratified-call anti-pattern.

**Detection pattern:** grep the shipped code/headers for ratification markers (e.g., `Gate N ratification: "<decision>" — the Staff Engineer → PM, <date>`) and the git log for the workstream-complete commit. If either exists, fix the stale table row and proceed without re-opening the decision.

**Corollary — unowned "driver" gaps:** when mappers/consumers defer work to "the X walk/driver" without naming an owning chunk, that unowned gap masquerades as someone else's done work. Before closing a workstream, grep that the deferred surface has an owning cluster. A gap that every chunk deferred to but none owned is a planning failure, not an adjacent chunk's residue.

Sister to "broken-today claims need HEAD verification" and "verified-at-plan-write is decaying.".

### "Verified at plan-write" is a decaying claim within a single long session

**Rule:** when a plan's gate-posture or substrate-blocker matrix asserts a dependency is absent / broken / unlanded ("SB-2: tc-7 not landed, verified at plan-write"), re-verify against HEAD at *review-integration* AND at *execute-plan Phase 1* on any session longer than ~1h or with known concurrent branch activity. A concurrent EM can land the blocker mid-session while the plan is in review — the "verified" timestamp is intra-session-stale, not just pickup-to-now stale.

**Distinct from `§ (h) Plan-time dispatch decisions go stale`** (which governs dispatch-shape staleness at ~24h): this rule is specifically about *substrate-absence/blocker-state* claims going stale within a SINGLE session due to concurrent sibling execution on a shared branch. The staleness window is minutes-to-hours when concurrent sessions are active, not days.

**How to apply:** any plan row that reads "X is currently absent/broken/unlanded" is a time-stamped claim — add a note to re-run the verification step at the two pipeline stages above, especially when the plan's authoring session overlaps known concurrent EM activity. (Empirically caught via `git cat-file`/`ls` against HEAD.)

### Spec-table bucket names are not detection-category names — iterate ALL named buckets

**Rule:** when a plan reads a config/allowlist table keyed by named buckets (a TOML allowlist, a routing map, a category-to-action table), iterate over EVERY named bucket the table actually defines — do not look up entries by an assumed detection-category name. The bucket names in the table need not match the detection-category vocabulary the plan author has in mind; a lookup-by-category misses buckets whose names diverge from the categories.

**Why:** the 2026-06-08 case (from the meta-repo): allowlist TOML bucket names were treated as if they equalled detection category names, so an entry was looked up by category and missed — the correct shape iterates all named buckets and matches each.

### Schema field-meaning change invokes the contract's named ratifiers even when "free" (no shipped consumer)

**Rule:** a schema field-*meaning* change (replacing a field's type, semantics, or structural role) invokes the contract's named ratifiers even when it is "free" — i.e., grep confirms zero readers. "No consumer yet" is an extenuating circumstance, not an exemption from a clause that names roles by authority. The correct path is to run the named ceremony (PM ack + named reviewer affirm), not route around it because the change appears low-risk.

**Distinguish field-addition from field-meaning-change:** field-*addition* is often an unconditional additive op (add a new field, leave the old one); field-*meaning-change* (replacing a stringly-typed field with a typed struct, changing what an existing field encodes) is typically gated. When in doubt, add a new field rather than repurposing an existing one — the additive path is always unconditionally available.

**How to apply:** at plan-write time, when a chunk proposes to change an existing field's meaning, locate the versioning/schema contract and look for a `who-must-ratify-meaning-changes` clause before treating the change as free. You cannot substitute "it's low-risk" for the named approval.

### Default-flip in writer code requires same-commit audit of parallel reader code

**Rule:** when a plan flips a default in *writer* code (a config-write, a schema-emit, a manifest-build, an install-time default), the same commit's pre-flight MUST grep the codebase for the affected key/value and audit every *reader* that asserts or branches on that default. Three reader-locus signs: `default=<old>` in comments, initial-value assignments mirroring the old default, and branch conditions like `if missing: <old-default-behavior>`.

**Why:** a C7 chunk flipped `bMcpNativeTransportEnabled` install-time default from FALSE→TRUE in setup scripts, but the parallel doctor probe kept the pre-flip "default=disabled" comment and `setting_state="unknown"` initialization — producing INFO/unknown verdicts on every fresh default-ON install. Caught at C8 verification, not pre-merge. The C7 author commit named only the writer (setup script) as scope and didn't grep for downstream readers asserting the old default.

**Sister rules:** `Detect-then-silently-pick is a footgun`, `Premise-pass before regenerating torn-down structure` — all three are "the symptom isn't the locus" failures. The writers-of-the-file enumeration rule above covers multi-writer tension on config files; this rule covers the mirror: code that *reads* a default that has been flipped in writer code.

### Widening a shared type/interface obligates every producer, consumer, and fixture — not just the one you came for

**Rule:** when a plan widens a shared contract type, row interface, or DTO (adds required fields, changes a field's shape), the widening chunk's scope is every producer that declares or populates that type, every consumer that reads it, and every test fixture that encodes its old shape — not only the caller the plan was written to serve. Two failure shapes recur:

- **Sibling producers of the same declared type go stale silently.** A "do NOT touch the sibling loader" scope instruction, written to prevent scope creep, is the wrong instruction when the sibling declares the SAME interface being widened — a type-level generic (e.g. a SQL driver's `.prepare<Params, Row>()`) is a pure compile-time assertion with no runtime validation, so the untouched sibling keeps returning rows statically typed to the old shape while actually undefined at runtime, and neither `tsc` nor tests exercising only the widened loader catch it. Before writing a "do not touch sibling X" constraint, grep whether X declares the interface being changed; if it does, the constraint manufactures a latent type-lie.
- **The widen chunk ships without a consumer/fixture-sweep chunk or producer-population wiring.** Chunking only "widen the type" leaves every downstream consumer, test fixture, and — critically — the code that actually POPULATES the new fields unaddressed; execution goes red at the AC gate with typecheck errors plus a runtime verify failure, needing an unplanned fixup wave. A contract-widen chunk implies, in the same plan: (a) a dedicated consumer/fixture-sweep chunk, and (b) explicit producer-population wiring for the new fields.

**How to apply:** grep the interface/type name for every DECLARING producer (not just call sites) before finalizing chunk scope, and draw the consumer-sweep + producer-wiring chunks alongside the widen chunk rather than treating them as later discoveries.

### Peer-port Branch-B substrate scan — grep action names, not directory names

**Rule:** when planning a peer-port from a reference implementation, the Branch B substrate scan's first grep is the ACTION-NAME set across `**/*.{cpp,h,ts,py}` — NOT a directory enumeration. A `find -type d -iname "*<Domain>*"` returns "no module named X → greenfield" even when a flat handler file implementing all target verbs already exists inside an existing module under a different naming convention.

**Why:** `find -type d` answers "is there a module *named* X?" — a peer-port needs to answer "does this *functionality* already exist anywhere?" — a content question, not a structure question. In one case, a `find -type d -iname "*Landscape*"` scan concluded greenfield, missing 3,800+ lines of already-shipped landscape handlers in a flat file inside an unrelated module, plus 8 already-shipped peer methods under a different verb. The plan would have re-implemented ~80% of already-shipped code in parallel.

**How to apply:** for any peer-port or "looks greenfield" first impression, before declaring the target scope, grep the full action-name set (from the reference impl's public interface) across the target tree with `-r`. Only after that search returns empty is "greenfield" a safe claim.

### Version-bump and sentinel-allowlist cascades enumerated at plan-write

**Rule:** a plan that bumps a version constant or adds a sentinel/allowlist entry must enumerate the full cascade of co-dependent surfaces at plan-write time — every file that pins the version, every allowlist that must gain the new sentinel, every check that asserts the old value. A bare "bump the version" or "add the sentinel" chunk that doesn't enumerate the cascade ships a half-applied bump that fails a downstream gate the plan never named. Walk the cascade (`grep` the literal version/sentinel token across the tree) and list every site in the chunk's scope before dispatch.

**Parity invariants extend the cascade — not just `assert X == N` literals.** Sentinel-cascade enumeration must include ALL parity invariants: set-equality tripwires, `len()`-asserts, `_VALID_*`/`_ALLOWED_*`/`_REGISTERED_*` frozenset/list definitions whose membership must stay in lockstep with the bumped symbol, count-trail comments, and shim `__all__` unions — not only literal `assert X == <constant>` patterns. Prior-art-checker catches `assert ... == <value>` patterns but misses set-equality tripwires of different shape. Grep both `assert X == <constant>` (literal value) AND frozenset/list definitions the bumped symbol must stay in lockstep with. Pattern for versioned-enum changes: a `_Verdict` Literal change must pair with a `_VALID_ENVELOPE_VERDICTS` membership update + a count-trail comment update — three surfaces, one change.

**Reconcile in the SAME chunk — do not split the bump and its cascade update across chunks.** A `BLOCKED`-then-EM-inline reconcile is silent scope expansion, and a later chunk that "eats" the reconcile leaves the suite red between commits. Empirically, a command-seam plan carried its 10-site version-pin reconcile in-chunk and stayed green; a sibling skill-seam plan omitted it and hit 12 red tests at execution. When the cascade is too large for one chunk, add an explicit substrate-completion chunk listing the full cascade as in-scope — do not leave cascade sites as executor-time discovery.

### A Dispatch Ledger must decompose EVERY path-shape/variant its ACs name, not just the salient one

**Rule:** when an acceptance criterion enumerates N shapes / variants / forms (a fallback-form AND a bare-form path, two casings, three envelope shapes), the Dispatch Ledger must carry rows covering **all N** — not just the version front-of-mind at ledger-build time. Enumerate the full AC oracle when building the ledger; a fan-out decomposed against only the salient variant under-scopes and silently leaves the other variants' sites unmigrated. This is the ledger-to-AC coverage twin of the "enumerate every X" substrate rules above (call-sites, write-paths, cascade surfaces): here the oracle is the AC's own variant enumeration, and the ledger is the thing that must match it row-for-row.

**Empirical:** an install-shape plan's AC7 required migrating BOTH the fallback-form and bare-form flat paths, but the Dispatch Ledger only decomposed the fallback form; the first fan-out under-scoped and left ~150 bare-form sites untouched. `plan-coverage-checker` cross-references the fix slate against an audit oracle, but the AC's own N-variant enumeration is the oracle the *ledger* must satisfy — check it at ledger-build time, not at executor-stall time.

### Cross-repo contract evolution — enumerate the byte-exact fixture surface upfront

**Rule:** when a plan evolves a cross-repo contract whose conformance is checked by byte-exact fixtures (golden files, recorded payloads, snapshot tests in a sibling repo), the fixture surface expands the execution scope — the contract change is incomplete until every byte-exact fixture is refreshed. Plan-authors enumerate the fixture surface (which fixtures encode the old contract shape, in which repo) at plan-write time; reviewers flag a missing fixture-refresh chunk as a substrate gap, not a stylistic miss. A contract-evolution plan that ships without the fixture-refresh chunk red-fails the sibling's conformance gate at merge.

### Write-site specs enumerate ALL execution paths (function:line per site), not just the recently-touched one

**Rule:** when a plan's fix targets a write site (a logging call, a state mutation, an emit), enumerate EVERY execution path that reaches an equivalent site — `function:line` for each — not just the most-recently-touched or narratively-prominent one. Narrative positioning ("the X handler writes Y") names one site and silently omits shape-equivalent sibling paths (a retry branch, an error path, a second caller that does the same write). Grep the write pattern across the tree and list every match in the plan body; a single-site spec ships a fix that the sibling paths route around. (Sibling of § Durability Assertions Must Cover ALL Writers of a File — that rule covers a single file's writers; this covers a single logical write's execution paths.)

### Closed-enum / discriminated-union KIND bump — run a mechanical schema-migration-auditor as backstop

**Rule:** when a plan bumps a closed-enum or discriminated-union `KIND` (adds a new variant, renames a variant, or removes one), run a mechanical schema-migration-auditor before dispatch — enumerate every `switch`/`match`/`if-chain` on the discriminant, including recursive child-block visitors that descend into nested subtrees, and confirm each handles the new variant or will fail-loud on the unknown case. Hand-enumeration of switch sites is reliably incomplete on large trees: reviewers miss recursive visitor branches and mid-tree secondary switches that are not adjacent to the top-level dispatch. The mechanical backstop (a grep for the discriminant token + pattern-match on switch/case/match arms) is the enumeration gate, not the reviewer's memory. Add a "schema-migration-auditor run" sub-step to any chunk proposing a closed-enum KIND change — before the executor writes any code.

### Migration scripts own their own parse logic — no cross-queue parser reuse

**Rule:** when a plan extends a `migrate-X.py` pattern across multiple sibling surfaces (different queues, schemas, or entry shapes), add a Hard Constraint that each migrator owns its own parse logic and bans copying the reference migrator's parse function. Structure (dry-run/apply, stale-guard, unmigrated-bucket) ports cleanly across queue shapes; the parse function does not — it is specific to the entry shape of the reference queue.

**Why:** the Staff Engineer F4 on the structured-queue-medium-rollout caught this pre-execution. `_extract_promote_fields` from `migrate-improvement-queue-universals.py` is pipe-delimited-shape-specific; debt-backlog is a 6-column markdown table, bug-backlog is YAML-frontmatter + markdown-table, improvement-queue is pipe-delimited prose. Copying the parser across queues silently produces wrong title/body splits — and the unmigrated-bucket guard does NOT catch this because parse *succeeds* against the wrong field positions.

## Plan skill residue — Branch A/B/D rationale

Rationale moved out of the resident `plan` skill (`SKILL.md`, `residue/shared-corpus.md`, `residue/plan-corpus.md`). The rules stay resident; this is the reasoning behind them.

- **Concurrent-session pre-flight.** Two concurrent EMs independently planning the same work is the failure mode, caught before any scout or reviewer spends tokens. The `source_memo:` leg catches only the plan-routed collision; a commit-only or `inline` realization is caught by the memo claim-lock (while `in_progress`) and the archived `realized_by` claim-of-record.
- **Scope-path staleness.** The pre-flight greps `docs/plans/` and `source_memo:`; neither looks at the paths the plan proposes to change, so a peer shipping the fix into the plan's own scope files passes silently. A moved cited line number is the cheapest staleness signal. Composition on a large plan takes long enough for a peer to land the work mid-draft, so a clean B.0 says nothing about commit time. A peer's acceptance landing mid-draft inverts the stated blast radius: chunks written for the decline branch describe a shape the delivered thing deliberately lacks. No pre-flight lens reads the cross-repo inbox. `peer_sha_lint` also flags in-repo SHAs and session ids, so it runs near-100% false-positive on a single-repo plan.
- **Eighth dimension.** It resolves to the same loop-back as the seven so Branch B keeps a two-valued exit. Widening `_LARGE_TSHIRTS` would reroute M-sized `jtbd_unclear` asks from `plan` to `shape`. The trampoline exists to stop contingent chunks that assume an unproven mechanism works. A bare `/spike` without the DEC-4 `trampoline: true` signal is always PM-gated.
- **Verified-scope collapse.** `roadmap`/`pm-decision` are unreachable because `--probe-signal collapse` only moves the t-shirt down. Branch A's trampoline and this edge have disjoint re-entry points, so no cycle guard is needed.
- **Self-evident behavioral facts** (a matcher's path-relativity, a cache's invalidation trigger, an API's ordering guarantee) skip verification precisely because they look obvious; a wrong one invalidates the mechanism at execution rather than at review.
- **Fix-locus liveness vs discrimination.** A green `docs-checker` verifies the external API claim, not that the in-repo symbol still has the assumed shape; a concurrent session may have shipped, renamed, or removed it. A positional call site with a cut parameter shifts the trailing argument into the vacated slot: silent, review-invisible corruption.
- **Registry and host-seam rows.** A parallel `else if` re-introduces dispatch fragility; a parallel addon front-end duplicates routing and turns every host upgrade into a re-port. Cross-references to a renumbered value rot silently when only the declaration site is found.
- **Tier T.** Naming the fast tier or full suite as a chunk's test surface defers the identical deny until after the plan is reviewed and ratified on a row that was never enforceable.
- **Fan-out chunking.** A plan collapsing N disjoint-write deliverables under "file-overlap" has mistaken read-overlap for write-overlap. `writes:`/`depends_on:` make wave-map derivation a pure function of the spine.
- **Rename closeout.** Renames orphan inbound links the renaming executor never sees; private-repo absolute self-URLs return 401/404 and carry no signal.
- **Handoff/spinoff chunks.** "Chunk N: write a spinoff" launders the PM gate through plan approval; by execution time it reads as a checklist item and the spinoff's Step 0 never fires. Unmarked fenced bash gets transcribed into broken shell.
- **Branch D.** Substrate drift is plan-substrate failure, not executor failure; importing the full lane's chain into the S lane re-adds the gate the lane exists to remove, and silently expanding scope bypasses the lenses, prior-art check, and reviewer pass. Autonomous mode suppresses handoff nudges, not product judgment.
- **Branch A.** The sizing wall's absence is covered only by EM behaviour: omitted `--sizing-object` writes clean and a body-only citation is invisible to both checks. Handoff sizing runs low on cross-repo co-design because it sees the structural problem, not the blast radius. A sent memo is an output of the plan, so a later wave can contradict it.
- **Plan-corpus.** The coverage evidence is already computed by `plan-coverage-checker` Lens 1. Amend vs supersede are distinct tokens: the supersede note is a backstop seen at next `/workstream-start`, not a substitute for HEAD-drift discovery. `git log` busy with no debt row means the pattern was never named.

## Field rules

- **Scope a doc-corpus chunk from the corpus's INDEX location.** Find where the corpus and its index file actually live before naming the path; a hand-typed scope sends the executor to the wrong tree.
- **Trace a rendered field end-to-end before planning to render it.** Present in the contract schema and fixtures does not mean present at render: follow it through ingest → store → loader → DTO; ingest can drop it silently.
- **A passing grep oracle covers only the tokens it names.** A negative-assertion / over-claim oracle is not proof of no over-claim; pair it with a reading review.
- **Grep each doc a re-framing plan names for the OLD framing, not just stale status tokens.** A prior bulk conform pass is not proof every doc was conformed; a doc it skipped forecast as a token flip under-delivers.
- **Before reshaping a plan on a cited doctrine, check for a same-day ruling on the seam.** Run prior-art-checker and grep sibling inboxes; an affirmed wiki can be superseded by a ruling hours old.
- **Read a library's shipped source before adjudicating library-vs-CLI transport.** If the library spawns the same binary over the same protocol, the conflict dissolves without a tiebreaker.
- **Verify a config-key premise against the code that reads it.** Which file and which semantics govern (local override only, non-empty value only) is decided by the resolver, not by a file that happens to hold the key.
- **A handoff's stated fix mechanism is a hypothesis.** Before scoping, grep the fix locus for invariant comments (especially same-day ones) and check whether the target signature already supports the need.
- **A chunk that authors a registrable artifact owns its registration site.** Put the registry wiring in the same chunk's write-files, or the artifact ships green and inert.
- **A chunk's write set covers what its title and body promise.** Cross-check title/body against `writes:`; a narrower write set ships the chunk half-wired.
- **Pair a cross-plan collision audit with a negative-space pass.** Parallel plans each disclaiming "consumed, not built" leave the question unowned, and a clean collision audit cannot see it.
- **When a chunk states an assertion twice, mark which formulation is normative.** Executors implement the most operational-looking one (a regex sketch over the prose intent).
- **Every gate a plan introduces has an achievable trigger.** A chunk gated on a memo the plan forbids sending deadlocks; re-check after any correctness-motivated reorder.
- **A memo chunk closes on delivery evidence, never on the staged draft.** Staged drafts stay gitignored; closure cites the receiver's inbox path plus the delivery commit SHA, with the sent record (`memo_sent_records.iter_view`) as local corroboration ([cross-repo-memo-lifecycle § Delivery is receiver-side](../cross-repo-communication/cross-repo-memo-lifecycle.md#delivery-is-receiver-side--key-a-closure-identifier-to-the-receivers-inbox-never-the-senders-outbox)).
- **An anti-scope handing a surface to another plan cites the consuming call site.** A non-zero grep makes built-not-wired detectable at review.
- **A chunk that deletes or renames a script enumerates every test that spawns it.** Unowned spawn targets grade the code being replaced.
- **Take a file's coupling from its test loaders, not its docstring.** Grep which tests load any file a plan leaves untouched or hand-edits.

## Plan skill residue

Full text relocated from `skills/plan/residue/shared-corpus.md`:

Plan review altitude is graded by lane: a named Opus persona on the `plan` route, a Sonnet
`plan-reviewer` lens ahead of it on the accepted-XL lane, and on the `spec-dispatch` lane a
single pre-dispatch `plan-reviewer` pass and no Opus review. The lane's compensating control is
the light terminal's own mandatory scoped `code-reviewer` pass (§ `spec-dispatch` row), binding
on every exit; the pre-dispatch pass reviews the plan body and does not replace `code-reviewer`'s
post-hoc review of the executor's diff.

---

  → **Schedule a post-execution `doc-link-checker` dispatch as the closeout chunk, subject to the precondition below.**
  → **Precondition, checkable inline:** grep the repo for inbound links to each moved path (`grep -rn "<old-path>" --include=*.md`), then diff against what `validate-references` already covers. Schedule the closeout chunk ONLY when the residual is non-empty. **Skip, and note why, when** inbound links are private-repo absolute self-URLs or already covered by `run-all-checks`.
  → **When the gate fires and the plan hands the move to an executor**, the chunk brief MUST carry the rename procedure (`coordinator/agents/executor.md` § Moving or Renaming Files — plain `mv`, not `git mv`; report both path sets to the EM), and the chunk's `writes:` MUST enumerate BOTH sides — old paths and new. `writes:` takes plain strings, no glob syntax (`coordinator/schemas/plan-tasks.schema.json:107-110`); a directory-shaped move is enumerated path-by-path.

---

  → **Resume — all seven routes disposed:** **`plan`** → resumes at **Branch C**, not Branch B; full terminal. **`spec-dispatch`** → Branch C at S-lane weight; light terminal. **`dispatch`** → abandon the pass and dispatch directly. **`shape`** → leave `plan`, shape's exit chains back here. **`roadmap`/`pm-decision`/`goal-setting`** → **unreachable by construction** (the probe signal only moves the t-shirt down); one returning anyway means the probe signal was mis-fed — stop and re-read the Branch B evidence.

---

    - **(a) Timing.** Fires HERE, before Branch C begins; the deferred plan-authoring intent is captured in the verdict record's **`gated route`** field, never a plan-body stub or parked chunk list.
    - **(b) Dispatch.** Invoke `coordinator:spike` on the specific mechanism, carrying the DEC-4 structural `trampoline: true` signal, which the Branch B entry path supplies; a bare `/spike` without it is always PM-gated — do not fabricate the signal outside this entry path.
    - **(c) Resume.** On a `viable` verdict, **resume re-enters Branch B — NOT a fresh Branch A triage, NOT a full seven-dimension re-run.** Only the eighth dimension flips; carry the other seven forward. Continue into Branch C.

### Relocated from plan/SKILL.md Branch A rows

  → **What the machine actually enforces.** `scaffold-plan --sizing-object` refuses an unresolvable path; `assert-plan-sizing-citation` sweeps frontmatter only. Neither catches ABSENCE; only the trampoline does, as EM behaviour.

---

  - **Provenance-blind.** A picked-up cross-repo memo's `ask` is novel work in THIS repo — it needs the lobby too.

---

  - **The existence of a sibling is not the trigger — negotiated co-design is.** A *memo* (one ask) does not escalate here. If you cannot name the coordinating party and the shared contract still being negotiated, this row has not fired.

---

 **Termination:** sizing always writes an object before returning, so re-entry lands on the conform detent, never back here.

### Relocated from plan-corpus.md

**Un-gaming clauses for step (2)** — a yes/no "I have the shape ✓" is banned:

1. The least-certain item must be **the scope boundary whose wrong guess costs the most rework**, not merely "something you're unsure about."
2. State the **probability-weighted consequence** ("if I'm wrong about X, chunks C2–C4 are rework"). A trivial selection self-evidently fails this.
3. It must be a **PM-altitude question** (product intent, scope boundary, success criteria). Tactical uncertainties (naming, test framework, commit shape, file structure) are **disqualified as off-altitude**, not merely low-stakes — resolve them, never surface them.

---

**If the criterion is not observable in artifact state, the CRITERION is wrong — never add a chunk
to make it observable.** Rewrite it against what the work actually produces, or accept a narrower
one you can observe.

**An artifact-state check must respect a ratified absence** — a plan may rule an artifact out of
scope (no migration, no shim, no row). **Where the plan has ratified an absence, the instrument
observes THAT — the absence is the expected state, and its appearance is the failure.** Check what
the plan decided before writing a presence assertion. Measured failure tells behind these three
rules, and the review cycle their absence cost: writing-plans.md § Prime Exit Criterion.

---

  → **Name no execution vehicle.** Anti-scope binds the change; the vehicle is the executing EM's
  call at dispatch time, default a background Workflow. *"Do not fan this out"* / *"EM-sequenced,
  chunk at a time"* will be overridden, so write the real constraint instead: a shared write target
  is a `depends_on` edge on the spine, a Workflow-inexpressible shape is a named carve-out
  (`coordinator/docs/wiki/em-operating-model/workflow-orchestration.md`). Tripwire: `A-PLAN-DOES-NOT-PICK-THE-EXECUTION-VEHICLE`.
