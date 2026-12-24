# Plan-blitz — planning a roadmap in waves

Purpose: the doctrine home for the `plan-blitz` skill, `coordinator/workflows/plan-blitz.mjs`, the
`blitz-em` agent, and the two-gate roadmap semantics the engine op `roadmap.plan_gate` computes.
Read this before touching any of them. The skill states the rules; the argument is here.

## The problem it solves

A roadmap arrives from `/roadmap-planning` as N `kind: roadmap-baton` stubs wired into a
`blocked_by` DAG. Each one still needs a size and a plan. Done one at a time by an EM session, that
is N sizing passes, N planning passes, and N review cycles, serialised behind the EM's single
attention — and the batons at the bottom of the DAG wait for the ones above them to be *coded*
before anyone will even plan them.

Two independent costs, and this pipeline attacks both:

1. **Serialisation on the EM.** Sizing and reviewing are the EM's judgment; *researching in order to
   size* and *applying findings* are not. Those go to cheaper agents, and the EM sees a proposed
   sizing rather than a blank baton.
2. **Serialisation on execution.** Planning a dependent baton needs the blocker's *decisions*, which
   its plan carries once approved — not the blocker's code. That is the two-gate reading below.

## Three modes: sweep, targeted, and repair

**Sweep is the default** because the question a blitz answers is "what in this repo has no ratified
plan?", and that is a property of the corpus, not of a roadmap the operator happens to remember.
The target set is `needs_plan`: no linked plan, or one that has not cleared review.

`needs_plan` keys on **approval, not on a file existing.** A draft plan is exactly the case a blitz
should pick up and drive through review — treating a draft as "already planned" would leave the
half-finished ones as the permanent residue nothing ever sweeps.

A baton whose plan IS approved is excluded from every wave. It is not work; it is a satisfied
blocker for its dependents. Getting this wrong is not academic: an early live run put 18 already-approved batons into
wave 0, and firing that wave would have re-planned every one of them.

**Targeted mode** takes named batons — the EM's prioritisation, or the PM's. The rule that makes it
safe: a non-target stops being a *candidate* but stays a fully-resolved *blocker*. Narrowing what
you ask about must never narrow what the answer is computed from, or a gate reports open because
the thing holding it shut was filtered out of the question. `unmatched_targets` names any target
that matched nothing, because a targeted run that silently plans N-1 batons looks like completion.

**Repair mode** (`--repair <baton-id> ...`) re-dispositions a plan that already went through a
full wave, without dispatching a fresh judgment. It exists because the alternative to a stuck
disposition was a full replan, and a replan re-authors a plan that review already found sound;
repair fixes only the disposition, never the plan's direction. →
`coordinator/skills/plan-blitz/SKILL.md` § Repair; `coordinator/workflows/plan-blitz.mjs`
`repairBaton()`.

## Firing it where the plugin is not installed

The pipeline is meant to be fired unattended — including by a cheap model in a cloud container
whose job is to confirm the run proceeds, not to supervise it. That environment differs from an
operator's machine in exactly one way that matters: **the coordinator plugin is not installed, so
`coordinator:*` agent types do not resolve.**

An unresolved `agentType` **hard-fails the dispatch** — `agent({agentType}): agent type 'X' not
found` — and the pipeline arm carrying it errors out while its siblings complete. Loud, and the
trail names the type that did not resolve. Do not design against a silent-substitution model: it
does not degrade to a generic agent wearing the role's label.

So the workflow treats `agentType` as an **enrichment, never the contract**: every brief carries its
role contract inline and is correct with no `agentType`, and `args.pluginAgentsAvailable` (default
**false**) decides whether to add one. The default is the safe direction — being wrong that way
costs the persona's depth, being wrong the other way kills the arm. The same flag
governs whether the planner is told to use `scaffold-plan` or to hand-author the plan file.

The flag is coarse in one way that bites, and it is not the plugin being absent. A session
enumerates its agent roster **at session start**. A newly added `coordinator/agents/*.md` does not
appear in any session that was already running when the file landed — including sessions resolving
`--plugin-dir` live from this tree, where nothing needs reinstalling and the file is plainly on the
resolved surface. `pluginAgentsAvailable: true` is therefore honest and still wrong for exactly the
one agent a fresh definition just added. **Before firing a wave that dispatches a just-added agent
type, run `/reload-plugins` in the firing session** — it re-enumerates the roster in-process. No
reinstall, no percolation, and a restart only if the reload does not surface the type.

## The two gates

One `blocked_by` edge, two questions. This is the load-bearing idea; the tripwire
`A-PLANNING-GATE-IS-NOT-AN-EXECUTION-GATE` carries the short form.

| Gate | Opens when every blocker is | Why |
|---|---|---|
| **Planning** | coded `deployment_state`, or its plan is plan-approved (`approved executing landed implemented`) | a dependent plan consumes the blocker's decisions, and an approved plan is where those are published |
| **Execution** | coded `deployment_state` (`shipped continued closed`) | a dependent's code calls the blocker's code, which has to exist |

Both are computed by `roadmap.plan_gate` (the engine,
`coordinator_core/roadmap/plan_gate.py`), which reads `state/handoffs/`, `archive/handoffs/` and
`docs/plans/` and returns, per baton, the blockers holding each gate shut and the *planning wave*
the baton falls in. It is a read: it reports gates, it never refuses anything. Refusal is the
caller's act, which keeps a stale derived read from silently blocking live work.

**Why `approved` and not `reviewed`.** `reviewed` means a reviewer looked; `approved` means the plan
survived. A dependent planning against a `reviewed` plan is planning against decisions that review
may still overturn — which is the failure the gate exists to prevent, arriving one step later.

**Why `deferred`/`closed`/`abandoned`/`superseded` do not count.** They are past `reviewed` in the enum's
reading order but they publish nothing. A shelved plan's decisions are not decisions.

**Why an unresolvable blocker closes both gates.** An edge naming no record is an authoring defect.
Failing open on it authorises exactly the work the edge existed to hold, and does so invisibly — the
baton looks unblocked. `unresolved_blockers` in the op's reply is the repair list.

## Planning waves

Wave 0 is every candidate baton whose planning gate is open today. Wave N is every candidate whose
only remaining planning blockers sit in waves < N — i.e. it becomes plannable once those waves' plans
clear review. A chain of depth D therefore plans in D **review rounds** rather than D **landings**,
and the gap between those two numbers is however long execution takes.

Batons the pass cannot schedule get wave `null` rather than a wave: a blocker that is `in_flight`,
`unresolved`, or inside a dependency cycle will not be cleared by anything this run does, and
handing its dependent a wave number would invite a caller to fire against a gate that stays shut.
Cycles are reported by member, not as a bare "a cycle exists" — naming it is the repair.

Worked case, observed 2026-10-22: the XS arm accepted only the blitz-em's `sizingBaton` echo, so an XS baton whose sizing already carried `baton:` on disk was routed elsewhere for whole waves instead of being re-sized. In the same script, the plannable-decision callback dereferenced `baton.planPath` for a baton absent from the wave's args, which failed the whole pipeline.

_Source dated 2026-10-22; only its names were checked against current code._

## The pipeline, and where each model earns its cost

```
wave N:  sizing scouts (sonnet, 1/baton)   →  proposes a t-shirt + evidence
              ↓
         blitz-em (opus, 1/wave)           →  interrogates every sizing, finalises, routes
              ↓
         corpus-checker (sonnet, 1/baton, UE, M+)  → the UE-aware corpus checker (installed plugin) writes
                                              corpus-basis.md via project-rag semantic search
              ↓
         planners (opus, 1/baton)          →  writes the plan doc (after the prior-art pre-flight, reading it)
              ↓
         pre-review check (sonnet, 1/baton, L+) → does the plan's premise hold against the tree now?
                                              (single-plan mode: plan-coverage verdict in the same dispatch)
              ↓
         reviewers (apply own findings)     →  UNCONDITIONAL, no EM in the loop
              ↓
         plan.readiness_verdict (op)       →  the last reviewer's verdict decides: ready, pulled, replan or errored
              ↓
         rejected/pulled → replan batons → queue → wave N+1
```

The corpus-checker stage is a pluggable pre-planning slot, filled only when an installed plugin declares it; its contract is `coordinator/docs/wiki/planning/pre-planning-stage-slot.md`.
The default plan-author reads the checker's `corpus-basis.md` and can cite a healthy UE 5.8 reference
index for a UE 5.6.x target. It checks version-sensitive conclusions against target source and the
version-difference references and keeps conclusions without target evidence open in the plan.
[UE reference index admission](pre-planning-stage-slot.md#ue-reference-index-admission)

**The premise check fires after `planPath` is trusted and before any reviewer runs**, checking the
plan's cited paths, symbols, refs and behaviour claims against the tree, plus whether any
falsifier the plan names can actually report red. It rides the same `REVIEW_SCHEMA` a reviewer
does and merges into the same `kept` list the reviewers resolve — a premise miss reaches the ASK
bar and the op verdict exactly the way a reviewer's `BLOCKED` does, no separate branch needed.

**At L and above the pre-review stage is one dispatch.** The premise-checker also runs the
plan-coverage lenses in single-plan mode and returns the plan-coverage verdict in its `coverage`
object, so one agent (one cache-write startup) replaces the former premise-checker plus
plan-coverage pre-flight pair; every check of both is kept and nothing is serialized. The gate is
unchanged (below L both are skipped). Prior-art stays a separate dispatch because it starts beside
the planner. The saving is one startup per L plan.

**The op verdict is the wave verdict.** The last reviewer of each plan runs `plan.readiness_verdict`.
After a prep repair, the repair agent reruns the op when the submitted review entries and ledger
paths match the review record. It reuses the original request, including those entries in order
and any coverage and premise inputs. The workflow accepts a coherent reply for the same plan.
`ready` requires `PREPPED`, a pull class of
`none`, and no outstanding mechanical repairs. Prep evidence alone cannot establish readiness.
Every chain gets exactly one verdict, first match deciding:

| Chain state | Verdict |
|---|---|
| planner blocked, no plan written | `pulled` (the planner's `blockedReason`) |
| any review in the set is a PIVOT | `replan` (the brief is synthesised from the whole review set) |
| op called and failed after one retry (`readinessError` / `afterError`) | `errored` (`opError` verbatim, `readinessParams`; never `ready`) |
| readiness request recorded, neither an honoured initial reply nor a usable post-repair reply, and no op error | `errored` (stage `no-usable-reply`, `readinessParams`) |
| no usable verdict and no recorded readiness request, or an honoured initial reply whose required post-repair run left no usable verdict | `pulled`, `pullClass: unusable` |
| op verdict `ready` | `ready` |
| op verdict `pulled` | `pulled` |
| op verdict `judgment`, no uncleared BLOCKED reviewer, no blocking premise row, no `BLOCKED-SURFACE-TO-PM` coverage verdict | one opus plan-author resolver, one op re-ask: `ready` only if the re-ask is, else `pulled` (an `errored` re-ask stays `errored`, stage `judgment-resolve`) |
| op verdict `judgment` with an uncleared BLOCKED reviewer, a blocking premise row or a `BLOCKED-SURFACE-TO-PM` coverage verdict | `pulled` |

An `errored` entry sits in the wave result's own `errored` lane and carries the usual entry fields
plus `opError` (the failing command's output verbatim, capped with an explicit marker),
`opErrorStage` (`review-host`, `post-repair` or `no-usable-reply`), `readinessAttempts` and
`readinessParams` (the preserved request when available). It is not a pull: the plan was
reviewed, a pulled baton is re-queued, and re-firing re-reviews it for a failure that was the op's.
The error keeps its own outcome and the inputs travel with it, so only the call repeats
(`A-TRANSPORT-ERROR-IS-NOT-A-VERDICT-AND-THE-HARNESS-FAILS-OPEN-ON-IT`). Fail-closed holds: nothing
reaches `ready` without an op reply. Only an op never called, or an honoured reply with no
post-repair verdict, stays `pulled`/`unusable`.

A `judgment` reply with no blocking input buys one resolver: a plan-author on opus edits the plan in
place to clear the judgment findings and re-asks the op once; the plan is `ready` only if the re-ask
is. A failed resolve, or a re-ask that is not `ready`, pulls the plan. Blocking is the op's count
(`blocking_findings`): an uncleared BLOCKED reviewer, a blocking premise row or a
`BLOCKED-SURFACE-TO-PM` coverage verdict; a BLOCKED review the op has cleared does not count. Every
judgment pull's reason leads with `<b> blocking, <a> advisory`, and `findingCountSource` says whether
the op (`op`) or the wave (`wave`, when an older op sends no counts) counted.

The mechanical reconciliations only ever make a verdict stricter (`ready` to `pulled` or
`replan`); nothing promotes a pull. Cross-plan seams (`writes:` collisions between plans, an export
one plan needs that no other promises) are checked at `/mise-prep` Step 2e, where multi-plan
dispatch is assembled, not by any plan-blitz agent. The per-baton trail (premise-check skip state,
the op line, the ledger line) rides on each verdict entry as `trail`.

**`readyOp` is an optional arg.** `parsedArgs.readyOp` is `{ op, params }`: `op` a dotted
lower-case identifier, `params` a plain object without `plan_path`. The last reviewer runs it
exactly once, only on an unrepaired `ready` reply with a `PREPPED` prep gate, as
`coordinator-invoke <op> '<params plus plan_path>'`. The reply is attached verbatim to the `ready`
entry as `readyOpReply` and to no other entry; a failure lands in the trail as `readyOpError`, never
as a pull reason. Absent, nothing changes. The contract is the engine's
`coordinator_core/contract/plan-blitz-ready-op-contract.md`.

**Prior-art runs after sizing and before planning.** In single-plan mode the planner starts only when
the prior-art pre-flight has written its sidecar, and reads it first. The sidecar carries conflicts,
relevant pages, and `## Stale pages`: live docs that state the behaviour the ask changes, found by a
literal search on the ask's file, flag and command names. The planner puts each stale page in a row's
`writes:`. The sidecar path and verdict also reach every reviewer. A pre-flight that throws blocks
the baton before review.
The premise check stays after authoring and ahead of the first reviewer.

A wave whose every baton carries an accepted sizing, or a single-mode fire, runs no blitz-em; the
per-baton `sized`, `sizingObject`, `tshirt` and `route` fields are the already-sized argument.

**`meta.phases` carries one title per serial group**: `Size`, `Plan`, `Premise check`, `Review`,
`Adjudicate`; the blitz-em pass runs under `Size`, after the scouts, and the prep-gate enricher runs under `Review`. Agents that run together share a title; only serial
groups get one (`A-PHASE-TITLE-PER-LEG-READS-CONCURRENT-AGENTS-AS-SERIAL`).

**Sonnet researches and executes; Opus plans.** That split is the whole model policy, and the
wave exposes no knob to bend it — planning is Opus on every route and at every size. Sonnet's two
places here are the sizing scouts, which read substrate and propose a number, and the XS
executors, which do work already specified. Both are bounded: the judgment was made elsewhere.
Authoring is where the judgment *is*. A plan is what the executor is held to, and on
`spec-dispatch` it is stamped `execution_authorized_*` at landing and read by nobody between
authoring and execution.

The unconditional reviewer is not a backstop for a cheap planner. An Opus review that BLOCKS a
Sonnet plan has already outspent authoring it at Opus, and costs the wave a replan on top — the
cheap lane is not cheap once you count what a bad spec makes the pipeline redo. A wave's cost is
set by how many batons enter it, not by how thinly the authoring of one is staffed.

**Opus at medium effort, not high.** The planner authors against a size and route the blitz-em
already interrogated, over substrate a scout already inventoried. What it owes is the plan's
shape, not a re-derivation of the wave's decisions. Effort is *pinned* rather than inherited for
the same reason the model is: an unpinned agent takes whatever the invoking session was set to,
which makes a wave's authoring depth an accident of who fired it.

**Reviewers apply their own findings.** A reviewer applies every finding it logs, in place, in the
artifact it reviewed, and self-verifies with `review-findings-ledger verify`; no separate actor
adjudicates or relays findings, so none is silently lost between a reviewer and the plan.

**Sonnet sizes first, Opus revises.** Sizing is mostly research — read the substrate, count the
touchpoints, find the prior art. That is breadth work, and paying Opus rates for it buys nothing:
what the EM contributes is *judgment about the number*, and judgment is cheaper to apply to a
proposal than to a blank page. The blitz-em's characteristic move is revising **down** — a scout
with no appetite context and a fresh look at unfamiliar substrate reads large, systematically. An
occasional revision up is the signal that matters most, because it means the scout missed a
mechanism rather than over-read a file count.

**The wave mints its own sizing objects.** The single-baton path is `coordinator:sizing` →
scaffold a `state/sizings/<id>.yaml` → `coordinator:plan` cites it. A blitz replaces the sizing
skill with scouts plus a blitz-em, and for a while it reproduced the sizing *decision* without the
sizing *artifact*. The plan schema pins `sizing_object` to a resolving `state/sizings/*.yaml`, and
the engine's read-side gate treats a dangling citation exactly as harshly as a missing one — so every
blitz plan was individually fine and collectively unlandable.

The blitz-em now scaffolds one per plannable baton and returns its path; the planner is handed
that path rather than told to go find one. The failure this closes is specific: a planner
instructed to "cite the sizing-object that routed you here", with none minted, does not stop — it
cites its own trail sidecar, which resolves to a real file that is not a sizing object. An
invented citation is worse than an absent one, because it looks connected. Where nothing was
minted the planner writes `sizing_object: null`, which is the sanctioned absence and passes the
gate.

**A reviewer's findings sidecar lives in subagent-share, not the trail.** Every other phase
writes its sidecar at a path the script assigns, and that assignment is load-bearing — two
reviewers on an early wave both chose `<baton>.plan-review.md` and the second silently destroyed the
first. Reviewers are the exception, for a reason that has nothing to do with naming:
`review-findings-ledger verify` refuses any target without `subagent-share` as a whole path
segment, a deliberate scope check so the op can only write into agent sidecar space. A findings
sidecar in the trail is one that can be read and can never be verified, so the wave lands plans
whose ledgers are silently unverified.

Reviewers therefore write findings to their own provisioned sidecar and drop a POINTER at the
assigned trail path, so the op verdict still finds them. The collision does not come back:
provisioned sidecars are per-agent-session, so two reviewers on one plan cannot land on the same
file whatever they name it. The reviewer call site is pinned by a test specifically — every other phase is correct to keep using the assigned trail path,
because nothing verifies a scout, planner or executor sidecar.

The reviewer is told to report a refusal rather than hand-author a block around it. That
substitution is how this survived two waves: the disposition text was present, so the tool's
refusal went undiagnosed.

**Review fires without asking.** See `A-BLITZ-WAVE-THAT-GATES-ON-THE-EM-IS-NOT-A-BLITZ`. Gating
review on the EM makes addressing a finding cost effort and ignoring it cost nothing; firing it by
default inverts the asymmetry, so declining a finding becomes the deliberate act. The EM's control
is not weakened, it is **relocated** — from granting permissions mid-wave to pulling items out over
a durable trail at the end.

**No reviewer is prescribed per plan.** Which lens a plan needs is a property of the plan, resolved
from its own `review_signals`/route, not a line the EM writes into every plan file. A default
reviewer named in a plan template is a reviewer nobody chose.

## The verdict vocabulary is a set of routes, not a severity ladder

`BLOCKED` and `PIVOT` are the two verdicts that matter, and the mistake worth designing against is
treating them as adjacent rungs on one scale of badness. They answer different questions:

- **`BLOCKED`** — *"this plan is wrong until you fix these."* The direction holds. The findings are
  the work; the reviewer applies them; the fixed plan can be approved in the same wave. Almost
  every real objection, however severe, is this one.
- **`PIVOT`** — *"do not think about this plan; this direction cannot proceed and must be
  rethought."* No set of findings repairs it, because the plan is solving a problem that is not the
  problem, or rests on a mechanism that does not exist.

The separating test is *write the fix*: if you can name what a competent author changes in this plan
to make it right, it is `BLOCKED` — however large that change is. If the answer is "start from the
requirement again", it is `PIVOT`. This is tripwire `A-BLOCKED-REVIEW-IS-NOT-A-PIVOT`, and the
premise check applies it as a conjunction, not a class filter: `PIVOT` requires both a class-5
semantic finding *and* that no fix is writable from it — a class-5 finding with a writable fix is
still `BLOCKED`.

Why the distinction has to be structural rather than a note in a reviewer's brief: a reviewer who
feels strongly reaches for the strongest word available. If the strongest word is also the one that
discards the plan, then conviction routes work, and the two most expensive mistakes in this pipeline
are reachable by tone alone — a premise failure filed as a finding gets "fixed" by a reviewer who
cannot fix it, and a repairable plan filed as a pivot costs a whole wave. Naming the pivot after
what it *does* rather than after how bad it *is* makes the reviewer answer the routing question on
purpose. `PIVOT` is reached by judging direction, and `premiseFailure` is the field that carries the
judgment — which also makes it checkable, because a pivot with no stated premise is a mood.

The asymmetry when a reviewer is unsure is deliberate and stated in the brief: return `BLOCKED`, and
say in the sidecar why you considered a pivot. A plan wrongly kept is recoverable at the terminal
gate. A plan wrongly discarded is not — nobody re-reads a plan that was replanned.

### `REJECTED` is accepted and never taught

The fleet-wide reviewer enum (`coordinator/agents/staff-eng.md`) is `APPROVED /
APPROVED_WITH_NOTES / REQUIRES_CHANGES / REJECTED`, where `REJECTED` means *"fundamental issues; not
acceptable in its current state"* — a severity, not a route. A reviewer carrying that vocabulary in
will reach for it, and dropping it from plan-blitz's enum would fail the whole review against the
schema and lose the sidecar, which is the exact loss this vocabulary was written after.

So it is accepted on input and resolved by evidence, in one place (`resolveVerdict`): a reviewer who
stated a `premiseFailure` made the direction claim and gets the pivot route; one who did not made a
severity claim, and their findings are applied rather than suspended. The resolution is printed in
the trail — `alias resolved: <reviewer>: REJECTED -> BLOCKED (premiseFailure absent)` — because a
silent remap is the same class of loss as the overwritten sidecar.

## A `PIVOT` is a routing event, not an exit

A reviewer returning `PIVOT` has said the premise is wrong, and in doing so has produced exactly
the evidence a replan needs. The wave:

1. records the pivot in the trail,
2. mints a replan baton citing the reviewer's rationale and `alternatives_considered`,
3. returns that baton to the queue for a later wave,
4. **continues with the other N-1 plans.**

Halting the wave on one pivot discards the work that succeeded in order to report the one that
did not, and wakes the EM for a decision the trail could have carried. The EM sees the pivot in
the wave result along with everything else.

The route is then enforced *twice*, on purpose. The workflow routes a pivoted plan to `replan`
mechanically, whatever the op's reply says; and `roadmap.blitz_land` independently refuses to stamp
`approved` on any entry whose `reviewVerdicts` carry a pivot. A rule only a prompt enforces is
discharged by nobody, least of all by a reader with a standing incentive to call a pivoted plan
ready, since `ready` is the verdict that makes a wave look productive. The second check lives in
the engine because the first lives in a `.mjs` an agent edits, and that is the one that goes
missing.

## Every reviewer's verdict survives, separately

Measured on an early wave: two reviewers on one baton returned genuinely different verdicts — one
`BLOCKED`, one a premise rejection — and both wrote to `<baton>.plan-review.md`, because two agents
handed the same task pick the same obvious filename. The second overwrote the first. The verdict
reader then saw a sidecar missing and read it as a routing defect rather than an overwrite, which is
the more dangerous failure: **a lost review looks exactly like a review that never ran.**

Three things keep both alive now:

1. **Sidecar paths are assigned, not chosen** — `sidecarFor(trailDir, batonId, 'review-<reviewer>')`,
   keyed by reviewer because that phase is the wave's only per-baton fan-out.
2. **A mixed set is named in the trail** rather than left for a reader to notice. It is the case a
   fast read most reliably flattens: seeing one pivot, a reader stops reading, and the co-reviewer's
   fixable findings never reach the brief.
3. **A pivot suspends the plan, not the co-reviewers.** Applying findings to the whole plan stops —
   repairing a document that is about to be discarded produces something that looks maintained and
   is not — but every finding from every sidecar is still triaged, `Suspended (PIVOT)`, attributed,
   and carried into the replan brief. Those suspended findings are the most concrete thing the
   replan inherits, and nobody is going to run that review again.

## Repair-class and halt-class findings

The readiness gate (the prep gate that `/mise-prep` and the blitz's readiness op run over an
approved plan) sorts every finding into one of two classes before it acts. This is the gate's
answer to "could it not just have adapted and continued?": a finding whose fix is mechanical does
not stop the run. It is unrelated to repair mode above, which re-dispositions a stuck baton.

**Repair-class — repaired in place, the run continues.** The fix is mechanical and needs no
ruling. Four cases are named:

- **A missing dependency edge on an approved sibling plan.** A citation absent at HEAD is a
  declared `writes:` output of an approved sibling plan, so the checker resolves it as planned-by;
  the citing plan lacks the `blocked_by` or dependency edge on that sibling, and the finding names
  the edge to add. Never a halt: `A-PLANNING-GATE-IS-NOT-AN-EXECUTION-GATE`.
- **A class-1 citation corrected from the checker's own evidence.** A cited path or symbol is
  wrong and the premise-checker's finding already carries the right one; the plan row is
  rewritten to it.
- **A register row added by a mid-run revise.** A `workflow.revise` can add a requirement row
  after the plan was scaffolded; the plan's register claims are re-scaffolded to claim it. A late
  row is accepted by every path, never refused on at the gate.
- **A class-5 UNCHECKABLE premise.** No falsifier was declared and none can be read from the
  repo; the premise becomes an execution-time falsifier row the executor runs, not a readiness
  halt. (Class 5 semantics: `coordinator/snippets/premise-check-class-5-semantics.md`.)

Each repair is recorded in the trail with the finding it discharged.

**Halt-class — `rule_and_refire`, scope or direction only.** A finding stops the run and hands the
EM `rule_and_refire` only when resolving it means choosing among options: a scope call (what the
plan covers) or a direction call (what it is for). A finding that merely looks serious is not
halt-class; the test is the same "write the fix" test as `BLOCKED` versus `PIVOT` above. If the
fix is nameable without a ruling, it is repair-class. A halt message that names a repair-class
finding is a gate defect.

**A repair-only resume carries prior verdicts.** When a halted plan is resumed and every delta
since its last review is repair-class, the prior review verdicts and the plan-coverage result
carry forward and `plan_review` does not rerun in full; a delta that is not repair-class reruns
the review. The reuse is engine behaviour (`resume_phases.reuse`). Until the engine carries it, a refire
resumes the plan but reruns review in full.

## Anti-scope

- **It does not author roadmap batons.** That is `/roadmap-planning`. A blitz consumes a graph that
  already exists.
- **It does not execute plans.** It stops at *ready to execute*. Execution is `/execute-plan`, and
  the execution gate — not the planning gate — governs when a baton may enter it.
- **It does not ratify sizings on the PM's behalf.** A `route: pm-decision` or an XL exit surfaces
  out of the wave rather than being resolved inside it; the blitz-em is an EM proxy, not a PM proxy.
- **It does not touch a claimed or `in_flight` baton.** Those have a live holder, and a wave writing
  a plan for work somebody is already doing races them.

## Trimmed rationale (moved from SKILL.md)

**All-S wave, zero `approved`.** Measured on a live five-fire wave, one fire of it:
`approved: 0`, `execution_ready: 2`, and a candidate set that still falls — `needs_plan` 27 to 24.
Reading `approved == 0` as a stall halts a healthy blitz.

**Unfinished-fire zero-lane signature.** A fire killed part-way (rate limit, crashed host,
cancelled run) returns the identical zero-lane signature as a wave that opened nothing: it never
reached its verdict, so it has nothing to report in any lane. "It never ran" and "it opened
nothing" want opposite responses (resume vs stop), so completion must be checked before reading the
lanes. Tells: errored agents in the result/diagnostics, every `converged` row reading
`skipped: "no integration report to resolve over"`, and a journal `{"type":"failed"}` record (no
label/phase/error text — join its `agentId` back to its own `started` line and read the cause off
that agent's transcript's last message).

**Concurrency ceiling.** An 8-baton Opus fire is close to a limit-length run by itself, and a peer
repo's fires count against the same account-level limit — budget against what peers are running,
not your own fire count.

**Why S parks rather than approves, in full.** Sizing that bends toward its downstream route is
corrupted sizing — if calling something S condemned it to a full review cycle, the honest S would
get inflated to M. `needs_plan` keys off the execution stamp for these, not off plan status.

**Recycle-check verdicts, in full.** `RECYCLED` (exit 1) names a baton whose execution record says
the work FINISHED, still returned as a candidate — its landing never stamped it, since
`blitz_land` refuses the XS lane without `shipped_in`, the SHA of the XS ask run's `land_run`. `RESURRECTED` (exit 1) is a candidate
already archived terminal. `back` entries are `completed: false` or `blocked-on-preflight` and are
correctly here.

**`external_gate`, in full.** The gate never reads that key on a BATON record (candidacy is
`live`, `baton_role`, `status`, `deployment_state`). It is real on PLAN SPINE ROWS, where it
withholds rows inside a plan that still certifies — the same key name doing something real one
place and nothing the other is what makes the no-op read as settled, worse than an open defect.

**Repair mechanics, in full.** A wave has each reviewer provision its findings sidecar, leaving in
the trail only a pointer record: `{ sidecarPath, verdict, premiseFailure }`. The emitter resolves
each pointer from the latest WAVE slot only, skipping `repair-<fireId>/` slots — those hold an
integration report and no pointers. Latest is by INTEGER wave index, never lexical;
`recycle-check.py :: _slot_order` is the ordering. A record whose `sidecarPath` still exists is a
review; one whose target is gone is an `unresolvedPointer`. A pointer names its plan by path,
never version, so check it hasn't moved: `git log -- <planPath>` against the sidecar's mtime — a
rewrite between review and repair makes findings stale, not wrong.

## Trimmed rationale — § The flow (moved from SKILL.md)

**Peer-EM blockers and holds.** `blocked_by` takes stub ids and `handoff_id`s, so a role name
resolves to no record and lands in `unresolved_blockers` permanently — the shape a baton waiting on
a cross-repo answer wears. Deleting the edge makes the baton a live candidate the moment the sweep
re-reads, because the edge is the only thing holding both gates shut. A baton you decided not to
fire owes nothing to anybody; an edge the gate cannot resolve fails it CLOSED forever, so
suppression is a hold (`plan_blitz_hold_*`), which the gate reads and reports under `held`. A hold
with no reason is not honoured; `until:` carries a real expiry; `--exclude` narrows one fire and is
retyped every run, a hold is the durable record. The `blitz-em` sizes and gates and reviewers
review; the driver stays mechanism, so a call needed to drive the loop is a loop defect.

**Step 0.** Unresolved means no settings home, no launcher, or the plugin absent from the session's
list. Entering the gate or a wave dispatch anyway invites a fabricated gate or wave result.

**Step 2 — the tell for each skipped rule.**

| Rule | The tell |
|---|---|
| One report per wave, frozen after the previous wave landed; path passed to `emit-wave-fire`, which refuses a report frozen against an earlier landing declaration | An earlier report is shape-right and time-wrong: it reads as a healthy wave carrying plans since approved or open in a live agent. |
| `--bare` | Without it you freeze a JSON-RPC envelope one level too deep; a reader finds no `waves`/`batons` and reports an EMPTY WAVE. |
| Freeze by redirection | `ConvertFrom-Json \| ConvertTo-Json` truncates rows at default depth; `2>&1` folds engine stderr into the JSON. |
| Read back with `utf-8-sig` | PowerShell 5.1 writes a UTF-8 BOM; pwsh 7 does not, and a BOM fails a plain `json.load`. |

The trail directory must be scaffolded first: the workflow has no filesystem primitive, so an
unscaffolded directory means every sidecar write lands nowhere.

**Step 2a.** `RECYCLED` and `RESURRECTED` are defined in § Trimmed rationale above.

**Step 3 — the tell for each skipped rule.**

| Rule | The tell |
|---|---|
| Never hand-type an args object | A derived field can be dropped silently; an emitted script is on disk and re-readable, re-firable, diffable. |
| An emitted fire is a snapshot, never a handle | It binds this host's paths and the workflow body as it stood at emit time; the bug fires on CONTENT, not age. Diff a script emitted before your last workflow fix against the live `plan-blitz.mjs`, or re-emit. |
| Never retro-patch a fire that ran | The archive is what ran. |
| Patching to resume re-runs every agent DOWNSTREAM of the edit | Resume caches on `(prompt, opts)`, and prompts interpolate the workflow's own helpers, so a downstream cache key changes too. Decide by phase order, never diff size. |
| `--wave-number` | `--wave-index` selects which wave to fire (stays 0); `--wave-number` names the bound `waveIndex`, fire filename and trail slot. Never hand-edit to renumber. |
| At most 8 batons per fire | `waveIndex` is what the gate computed, not a fire counter; the sidecar keys off the fire's own baton set. The emitter splits; do not renumber. |
| `--exclude` narrows what is FIRED | Its one case: a wave already part-fired, where re-emitting a live baton runs two waves against one plan. |
| Search the trail recursively; integer wave order | `wave-10-…` sorts before `wave-2-…` as text; each fire's own slot is that baton's record from a DIFFERENT fire. |

**Concurrent fires.** A baton being planned right now still reads as needing planning: nothing on
disk changes until that fire lands, so firing it again plans one baton twice and whichever lands
second overwrites the first. Several batons share one plan, so two fires naming the same plan write
one file silently — hence disjointness on `planPath`, within an emit (`emit-wave-fire._split`) and,
by the driver, across emits. A `pulled` baton stays a candidate by design and returns at the head of
the next read; re-firing it re-runs the wave that just judged it, so fire it again once its pull
reason is addressed. A planner reads the BATON, not your settlement, so re-firing a baton whose plan
you edited re-authors the plan over your ruling silently (the emitter warns when a plan changed
after the frozen report). A hold only you remember is invisible to a gate read.

**Sidecar and engine resolution.** Omitting the provisioner on a box with no install lets a reviewer
invent its own sidecar path, losing the findings record silently. A reviewer applies its findings and
self-verifies with `review-findings-ledger verify --sidecar <its sidecar>` — no caller-injected CLI;
it is on the reviewer's own Bash allowlist. A box with no install fails every launcher rung
command-not-found, which reads as "this CLI does not exist" though the engine source is on disk;
`--engine-root` supplies it, and `--live-engine-tree` takes the engine's live-tree path for the BIND
CALL alone and refuses a root carrying a build stamp. `executionOpen` has no default: an XS
dispatches only when its gate is open, and a baton missing the field dispatches nothing and returns
as a candidate every later wave. The plugin root is `coordinator/` in the doctrine repo and the root
itself elsewhere, so a repo-relative `coordinator/workflows/...` fails outside the doctrine repo as a
missing file, misread as a missing vehicle. Intervening mid-wave overrides a judgment `blitz-em` was
dispatched to make; the wave needs no input between fire and return.

**Step 4 — landing.** `wave-<n>.landing.<slot>.json`: `<slot>` hashes the fire set the call landed, so
sessions landing different fires of one wave never write the same path. Redirecting stdout onto that
path interleaves the text report and the script's write into an unparseable file. The fires are
passed one file each — the harness's task-output file, or the bare result pulled out of it; both are
read. Each XS run ends in `dispatch.land_run` (`close.kind: xs-s-run`) before landing, and
`close_dispatched` stamps the baton `shipped` with that commit's SHA, passed as
`--shipped-in <batonId>=<sha>`; the op does not commit, so a stamp written first would cite a commit
that does not exist. A hand stamp of `approved`
skips the link check the op performs. An S plan stays `draft` by design, so a later sweep does not
re-plan marching orders. `blitz_land` leaves `pulled` as the EM left it, and `refused[]` entries each
name a baton and why.

`land-wave` re-runs only `plan.readiness_verdict`, once per `errored` entry over its carried
`readinessParams`, before `blitz_land`; a coherent `ready`/`PREPPED` reply with no repairs moves the
entry to `ready`, any other coherent reply to `pulled`, and a failing op leaves it `errored` with
`rerunError`. Exit 4 means entries are still `errored`: fix the op failure, then re-land with
`land-wave --errored-only <the archived fire result>`, which empties every lane but `errored`. Never
re-fire the wave for it, since that re-reviews the plan.

**Step 5 — loop.** `--waves` runs until `next_wave.batons` is empty; `--waves 1` is the single-wave
opt-in and `--waves <n>` caps the chain. At an opt-in stop, a non-empty `next_wave.batons` is
reported as remaining work. A wave opens nothing only when zero `approved`, zero
`execution_ready` and zero `closed` land; the next wave is then this wave again, so report rather than
spin. A part-killed fire is resumed only in its own session, replaying only the agents that died;
after that, re-emit and re-fire. The driver escalates rather than decides: an unresolved blocker, a
cycle, any `refused` entry, anything left in `surfacedToPm`, a wave that lands nothing — every other
outcome has a defined next call. `surfacedToPm` is the residue: each entry is `pm_only` (important,
urgent, no clear answer, or an irreversible gate); carry it out and never re-queue one; report
`adjudicated` by count. A landing that could not complete must not be built on.

## Trimmed rationale — § Rules that hold across every wave (moved from SKILL.md)

- **Review fires unconditionally.** Gating review on the EM makes addressing a finding cost effort
  and ignoring it cost nothing.
- **Host availability is never a pull reason.** The gate asks whether the plan can be RUN, by
  whoever runs it on the host it names, not whether it can run here, now. Pull for properties of the
  PLAN: an unapplied finding, an unsettled escalation, self-contradictory acceptance criteria.
- **One reviewer-attributed option** is a recommendation, not a choice and not a dead end; contested
  options are arbitrated by the resolve pass, which picks one.
- **No reviewer is prescribed in a plan file** — the blitz-em resolves reviewers per baton.
- **`BLOCKED` vs `PIVOT`.** The test: name what a competent author changes to make it right and it
  is `BLOCKED`, however large; `PIVOT` requires a stated premise failure. A PIVOT does not delete
  co-reviewer findings — they are triaged `Suspended (PIVOT)` and carried into the replan brief.
- **Claimed or `in_flight` batons** are excluded by the op; do not add them back by hand. Never open
  a gate the engine says is shut — fix the blocking edge or clear the blocker.
- **`pm_only`.** The blitz-em never rules a PM decision; only `pm_only` stays in `surfacedToPm`.
- **`approved` is not `mise-prepped`.** Landing opens the *planning* gate; the
  `mise_prepped_by/_at/_sha/_findings` attest says a hands-off run may fire the plan without an
  overseer, stamped by `plan.stamp_prepped` outside this skill, driven by `/mise-prep`. This skill
  stops at *ready to execute* in both vocabularies. `mise_prepped_sha` is `canonical_body_sha` of
  the plan BODY, frontmatter excluded, so `blitz_land`'s writes leave an existing stamp intact; a
  reviewer's body edit makes the plan STALE, which re-gates rather than re-stamps.
- **Anti-scope, mise-prep seam.** The landing is durable on disk (`status: approved`,
  `governing_plan`), so mise-prep's entry reads it back through `roadmap.plan_gate` rather than
  opening a gate itself.
- **Test surface.** No runtime test for the skill body — prose doctrine. The executable surface is
  `coordinator_core/roadmap/tests/test_plan_gate.py`, `coordinator_core/ops/tests/test_roadmap_plan_gate.py`
  in the engine repo and `coordinator/tests/test_plan_blitz_contract.py` here.

## Premise-check instrument choice

It is written to be INLINED into a dispatch brief, never dispatched as its own agent — the `PLUGIN_AGENTS` default-off constraint means an `agentType` the harness cannot resolve silently degrades to a generic agent wearing the role's label, which reuses the persona and loses the check. Whatever consumes this text must inline it directly.

`project_referencers` and `project_symbol_callers` would answer classes 1 and 2 more precisely, and they are deliberately not used: this text is INLINED into a dispatch brief inside a workflow, and an MCP tool surface is not guaranteed to be present for the agent that receives it — a check that silently degrades when a tool is missing is worse than one built from primitives that are always there. The project-rag index is also a projection that can lag the tree, and a premise check that reads a stale projection would report the tree as it was, which is the exact failure it exists to catch. Existing checker agents ARE reused: this contract carries plan-coverage-checker's Lens 3 calibration over verbatim rather than re-deriving it, and Lens 3 consumes this same text.

## review_signals select the reviewers

The size-review EM names reviewers before any plan exists, so a plan's own `review_signals` are read
back from the planner's return (`reviewSignals`) and merged after the sized reviewers:
`front-end` → `senior-front-end`, `data-science` → `staff-data-sci`, `ux-flow` → `staff-ux`,
`cross-repo-seam` → `eng-director`. `architecture`, `backend` and `security` resolve to the default
`staff-eng`; `security-audit-worker` scans diffs and runs in the execute review wave, never over a
plan. A linear `blocked_by` chain is the standing case for `--waves n`: each wave opens exactly the
next, so one wave per run costs a re-freeze, recycle-check, emit and fire per baton.

## Chatty review wave

- The review slot count is read from `chattyReview.roster`, never from a DoE constant.
- DoE mints no nonce, roster shape or brief text. The scripts make only the two literal substitutions, `{BATON}` and `{PEERS}`.
- The chatty branch is a separate named function selected by one predicate. The non-chatty sequential loop keeps its text, because a regex-executed contract test and the byte-identical guarantee depend on it; do not fold the loop into the chatty function.

_Source dated 2026-10-23; only its names were checked against current code._
