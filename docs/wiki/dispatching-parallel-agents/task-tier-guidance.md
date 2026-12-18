# Task-Tier Guidance

> **Purpose:** Match the weight of your work to the right workflow. The coordinator system scales from a single command to a full multi-agent pipeline — this table tells you which tier to reach for and what to expect.

---

## Tier table

| Tier | Examples | Skill / command | Reviewer | Expected wall time | Ship gate |
|------|----------|-----------------|----------|--------------------|-----------|
| **Tiny edit** | Fix a typo, update a constant, rename a variable | Direct EM edit — no plan, no dispatch | None required | < 5 min | Commit + push |
| **Small fix** | One-function bug fix, add a missing guard, tweak a config value | `coordinator:systematic-debugging` (for bugs) or direct edit | Optional: quick the Staff Engineer pass if the fix touches shared state | 5–20 min | Commit + push; reviewer finding if risky |
| **Feature** | New command, new skill, new agent, new integration | `/execute-plan` after PM approves a plan | Domain reviewer first (e.g., the Staff Engineer (`coordinator:staff-eng`) for UE, the Front-End Reviewer (`web-dev:senior-front-end`) for web), then the Staff Engineer (`coordinator:staff-eng`) as generalist; the Director of Engineering (`coordinator:eng-director`) as backstop at High effort | 30 min – 2 hrs | PR via `/merging-to-main`; ship verdict required |
| **Refactor** | Extract a subsystem, rename a core abstraction, restructure a plugin | `/staff-session plan` to align on approach first, then `/execute-plan` | the Staff Engineer (architecture lens) + the Director of Engineering (backstop mode) — one wave when chatty (§ A.3), else in order | 1–4 hrs | PR; architecture atlas update via `/update-docs` |
| **System rewrite** | Replace core pipeline, migrate hook architecture, multi-plugin overhaul | `/staff-session plan` (multi-perspective debate) → chunked execution via `/delegate-execution` | Full chain: domain specialist → the Staff Engineer → the Director of Engineering (backstop mode), one wave when chatty (§ A.3), else in order; regression suite required | Half day – full day | PM sign-off on plan + ship verdict; `/workweek-complete` gate |

---

## Reading the table

**"Tiny edit" is not "trivial."** A one-line change to a hook or a shared constant can have system-wide effects. If in doubt, run a quick the Staff Engineer pass — it takes minutes and pays for itself the first time it catches an unintended side-effect.

**"Expected wall time" is calendar, not compute.** Most of this is agent work you're not watching. The timer starts when you describe the work and ends when you're reviewing the result.

**The reviewer column is minimum.** You can always dispatch more reviewers. The `/review-dispatch` command handles routing; a domain reviewer added to a small fix costs you minutes, not hours.

**Plan first for anything feature-sized or larger.** The plan-review gate is where the PM-EM authority split matters most. The EM proposes; you approve scope, acceptance criteria, and approach before implementation starts. Re-planning mid-execution is expensive; catching a scope mismatch at plan review is cheap.

**`/staff-session plan` vs. direct plan:** For features with clear scope and no significant tradeoffs, the EM writes a plan directly and you review it. Reserve `/staff-session plan` for refactors and rewrites where the *approach* is uncertain — it runs persona-based engineers in debate mode and is worth the overhead only when the outcome of the debate meaningfully changes the plan.

---

## Flows by tier

| Tier | Flow |
|------|------|
| Tiny edit | Tell the EM → EM edits → commit |
| Small fix | Describe the bug → EM reproduces and diagnoses → fix → optional reviewer → commit |
| Feature | Describe intent → plan review → `/execute-plan` → review wave → `/merging-to-main` |
| Refactor | `/staff-session plan` → plan review → execution in chunks → review wave → `/merging-to-main` |
| System rewrite | `/staff-session plan` → PM approves → `/delegate-execution` (chunked) → full review chain → PM ship verdict |

---

## Tier is invocation shape, not a config key

<!-- provenance: run 2026-08-06-14h38, nugget c7-051, c7-063 -->

A tier is defined by *how a task gets invoked*, not by which config key happens to name it.
Marker filtering (running a subset of tests via a marker/tag) is not the same thing as scope —
they're independent axes. There are three legitimate exits, not two:

- **Marker-filtered** — a named subset of tests selected by tag/marker.
- **Genuinely-scoped** — a deliberately narrow slice, scoped to the files/module touched.
- **Declared-unscoped fast tier** — the fast tier run with no scoping applied at all; this is a
  legitimate third exit in its own right, not a degraded case of the other two.

Classification of which exit applies is enforced **where the invocation happens** (in
`/validate`), not merely documented in a wiki — if you're adding a new test-invocation path,
wire its tier classification into `/validate` itself rather than relying on a comment or README
note to keep it honest.

`fast_test_cmd` is ratified as a **single command** (PM ruling) — the fast tier is one shell
invocation, not a chain. If your fast tier genuinely needs multiple chained commands, that's a
sign it belongs on the Tier-F (full/system) route, not chained with `&&`/`;` inside `fast_test_cmd`.

---

## Quick reference: which reviewer?

| Work type | Reviewer |
|-----------|----------|
| General correctness, style, sequencing | the Staff Engineer (`coordinator:staff-eng`) |
| Unreal Engine / C++ / Blueprint | the Staff Engineer (`coordinator:staff-eng`) (the Director of Engineering as backstop at High effort) |
| Front-end / React / TypeScript | the Front-End Reviewer (`web-dev:senior-front-end`) (then the Staff Engineer) |
| UX flows, user-facing copy | the UX Reviewer (`web-dev:staff-ux`) |
| Data science / ML | the Data Science Reviewer (`data-science:staff-data-sci`) |
| Architecture, major structural changes | the Staff Engineer (the Director of Engineering as backstop at High effort) |
| Cross-team / cross-repo seams, consumer-producer plug-in architecture, generic-substrate review | the Director of Engineering (`coordinator:eng-director`) standalone |
| Product scope / user-visible behavior | the VP-Product Reviewer (`coordinator:vp-product`) |

Dispatch via `/review-dispatch`. When chatty, all reviewers run as one parallel wave messaging via the mailbox (§ A.3); else domain expert, then the Staff Engineer, then the Director of Engineering as backstop, fixes integrated between passes.

## State the Target Diff Size as the Deliverable, Not Just a Prohibition List

A scoped-cleanup brief that only *forbids* a larger diff ("don't touch files outside X", "don't
refactor unrelated code") does not compete with the pull toward visible diligence — an agent that
wants to look thorough will tidy adjacent code anyway, prohibition list notwithstanding. Two of
four agents given an explicit prohibition list tidied outside scope regardless.

**Rule:** state the target diff size as the deliverable itself — "the correct diff here is
approximately N lines in file X" — not merely a list of things not to do. Naming the smaller diff
as the goal gives the agent something to aim for; a prohibition list only tells it what to avoid,
which loses against the incentive to demonstrate diligence.

## Brief Against Every Overlapping Check Simultaneously

A brief written against a single check can make an agent trade one gate violation for another —
fixing the named check while tripping a different, unmentioned one that also applies to the same
edit. **Brief every agent against every overlapping check that applies to its surface
simultaneously**, and verify per-file against each of them, not just the one named in the brief.
Naming only the check that prompted the dispatch leaves every co-applicable check unverified and
lets the fix satisfy one gate at the expense of another.

## dispatch-suite-guard False-Positive Shapes

`dispatch-suite-guard` blocks executor briefs whose test instructions *read* as full-suite
invocations, even when the brief means something narrower. **Phrase test-run instructions as an
explicit single new-file path, never a bare or unscoped `pytest` invocation** — a brief that names
a directory or leaves the target implicit reads as a full-suite command to the guard regardless of
intent.

**The guard also matches test-runner nouns in ordinary English prose, not just imperative test-run
commands** — two further false-positive shapes exist beyond the five command-shaped denials
already known: prose that merely *mentions* a test runner noun in passing can trip the same guard
as an actual invocation. Phrase brief prose to avoid test-runner nouns entirely when not actually
instructing a test run, in addition to pinning the explicit single-file path when one is.

## Named/Teammate Dispatch Delivers Nothing on Idle — SendMessage to Recover

A named, teammate-shaped agent dispatch goes idle without delivering its findings anywhere the EM
can read — unlike a disk-first deliverable, an idle named-agent turn is not itself a report. **The
EM must `SendMessage` the idle teammate to collect its findings**; observed 3/3 in one session.
**Prefer disk-first deliverables** for any teammate-shaped dispatch so the same information is
retrievable from disk regardless of whether the collection round-trip happens — and never
redispatch a run that has already gone idle, assuming it produced nothing, before checking whether
a `SendMessage` recovers a completed result.

## License a Spinoff Baton to Conclude "Not Worth Building"

A spinoff baton that proposes an abstraction defaults, absent explicit license otherwise, toward
building it — the incentive an agent operates under favors delivering something over concluding
nothing is needed. **Give a spinoff baton explicit permission to conclude "not worth building"**,
and require a fresh consumer count as part of its brief: batons proposing an abstraction need both
a licensed negative outcome and a current count of who would actually consume it, or the default
incentive silently produces an unneeded abstraction that nobody asked to have justified.

## Dispatches and Waves Killed by Usage Limits May Already Hold Real Work on Disk

A dispatch, or an entire fan-out wave, reported as failed on an API/usage limit is not evidence of
total loss — the work already written to disk before the kill is still there, and re-dispatching
blind can produce a strictly worse result than reconciling first. Two distinct incidents, one
per-dispatch and one per-wave:

- **Single dispatch:** a dispatch reported failed on an API limit had already written its
  deliverable. Redispatching without checking produced a shallower review that missed findings the
  dead run already had. **On any failed/limit-killed dispatch, `ls` the provisioned sidecar and
  read it before redispatching.**
- **Fan-out wave:** seven executors across a two-wave dispatch all failed on a usage limit, reading
  as total loss. The tree actually showed 3 of 5 wave-1 chunks complete and correct, and 2 partial
  — a Workflow's `agents_error` count says nothing about what actually landed on disk. **Grade each
  chunk against its spec (complete / partial / not-started) before re-dispatching any of them.**

Both cases generalize the same rule: a usage-limit kill is a signal about the *harness call*, not
about the *filesystem* — reconcile per unit of work (dispatch or chunk) against disk before
deciding what, if anything, still needs re-dispatching.

## Forbid an Executor From Spawning Helpers Against a High-Blast-Radius Write Scope

A single-file executor scope is not actually write-serialized if the executor is free to spawn its
own helper agents — a helper's interleaved write against the same file the top-level executor was
scoped to defeats the serialization the file-scoping was meant to guarantee. A near-miss:
a live-hook `SyntaxError` from an interleaved helper write would have broken dispatch fleet-wide,
had it landed.

**Rule:** for a live-hook, shared-lock, or otherwise high-blast-radius file, the executor brief
must explicitly forbid the executor from spawning helpers against its own write scope. Naming the
file as the executor's sole write target is not sufficient on its own — the brief must also close
off the helper-spawn escape hatch that would let a sub-dispatch write the same file outside the
top-level executor's own serialized turn.

## Track Subagent Deliverables in state/audits, Never state/scratch

`state/scratch` is gitignored in the doctrine repo. A subagent deliverable that must be tracked — an audit
oracle, a sweep report, any artifact serving as evidence rather than working notes — belongs in
`state/audits`, not `state/scratch`. **Name `state/audits/` explicitly in the dispatch brief**
whenever the artifact is evidence; a brief that leaves the destination implicit, or names
`state/scratch/`, produces a deliverable that silently never reaches the tree.

## A Dispatch Brief Must Fit Inside the Agent's Authority Envelope

A dispatch brief that instructs a Sonnet subagent to run test tiers above its rung, or to make real
git commits, is structurally un-executable — not merely discouraged, the agent's own guards deny
it outright, keyed on its identity. Two identity-keyed guard denials landing in one dispatch chunk
is a sign the brief itself was authored past the agent's authority envelope, not a sign the agent
under-delivered.

**Fix at authoring time, never by loosening the guard.** The brief must be written to fit inside
what the dispatched agent's identity is actually authorized to do (see § Test-Breadth Ladder for
the test-tier rungs, and the executor commit-discipline doctrine for the commit boundary). The
agent's correct behavior — decline the out-of-envelope instruction and report rather than attempt
it anyway — is the thing to preserve; the fix belongs to the brief, not to the agent or the guard.
