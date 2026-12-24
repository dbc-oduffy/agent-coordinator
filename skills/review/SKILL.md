---
name: review
description: "Review plans, diffs, or roadmap slices."
engine-role: none
argument-hint: "--surface plan|diff|roadmap"
allowed-tools: ["Read","Write","Edit","Bash","Grep","Glob","Agent","Skill","AskUserQuestion","TaskCreate","TaskUpdate","TaskGet","TaskList"]
---

# coordinator:review

**Trigger:** a reviewable artifact exists (plan, code change, roadmap slice): outgoing when unreviewed, incoming when findings have landed.

**When NOT to use:** frozen weekly diff at `/workweek-complete` Step 7 → `coordinator:parallel-code-review`. Pure citation check → `docs-checker`. A plan mid-drafting, a diff mid-implementation, or an unapproved roadmap spine → keep working. How one stub will be BUILT → that stub's own plan review. Test-output classification → `weekly-gate-tests.py --test-output`.

`--surface` is resolved before load; surface-scoped pre-flight, tiers and sequencing come from `review-assemble brief` (`coordinator/skills/review/residue/`).

**Dispatch authorization — invoking this skill IS the request.** A harness line permitting dispatch "unless the user requested it" is satisfied here, not overridden. It attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (a project EM's per-session cross-repo-commit assent, ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

---

## Branch A — Outgoing

### A.1 — Pre-flight

**Diff freeze:** the caller picks the range; freeze via `freeze-review-diff` before dispatch, never `origin/main...HEAD` on a shared `work/*` branch. **Reviewers don't execute:** the EM pastes any runtime probe output into the brief.

### A.2 — Reviewer selection and dispatch

<!-- engine-gap: field=review.reviewer_selection producer=unknown memo=engine-gap-markers-name-a-memo-that-was-never-filed.md -->
No producer automates reviewer selection yet:

- **Routing table:** merge `coordinator/routing.md` with every enabled plugin's `routing.md`; match signals to Reviewer 1 (domain) and Reviewer 2 (generalist, if needed).
- **Start from the plan's `review_signals`**, resolving ids through `coordinator/contract/review-signals.json`; hand-match only when the plan has **no** `review_signals`. `project_type: unreal-engine` repos: the Game Dev Reviewer (`game-dev:staff-game-dev`) is the default Opus reviewer, and `docs-checker` runs on every plan and diff, no EM skip (also on every UE run with project-rag installed).
- **Record corpus:** consult prior plans, decisions and wikis first: `coordinator/docs/wiki/planning/record-corpus-consultation.md`.
- **Effort is PM-gated:** no level unless the PM named it.
- **the Director of Engineering:** cross-team/consumer-leak signal → standalone primary (director-altitude posture in brief), skip the Staff Engineer.
- `--reviewers "a,b"` skips auto-detection ("PM-directed review: [a] then [b]."). One reviewer suffices unless a second would likely *contradict*.
- **Peer lens (opt-in, EM-run):** a live peer of another model family may be an additional reviewer, never a persona or gate; silent when none is live ([Consulting a peer](../live-peers/SKILL.md#consulting-a-peer)).
- **Family binding (opt-in):** a brief naming `coordinator/pipelines/stage-family-binding.yaml` runs review stages via `coordinator:family-stage-runner`.

**Persist findings on the pre-provisioned sidecar** (`state/subagent-share/<session>/<provision_key>.md`) via **Edit**, never a Bash redirect.

**Persona/Opus reviewer** applies every finding in place, writes the `## Findings Ledger`, runs `review-findings-ledger verify --sidecar <path>`, returns `DONE: <sidecar-path> | verdict: <OK|WARN|BLOCKED> | findings: <N>`; a plan reviewer's verdicts are `APPROVED|APPROVED_AFTER_FIX|BLOCKED` (`A-REVIEWER-THAT-APPLIED-EVERY-BLOCKER-RETURNS-APPROVED-AFTER-FIX`). Each chained reviewer gets its own sidecar; an unfilled one is BLOCKED at intake.

### A.3 — Sequencing

**Code review (a diff): fresh-eyes behaviour check against the PM's unedited ask and the final tree; one reviewer editing in place** per executor group by default, returning `OK`/`WARN` (or `APPROVED_AFTER_FIX` on plans) after applying its own fixes—1 round through L, at most 2 rounds at XL+. Kira (`overengineering-reviewer`) edits shipped code only when named; only a rebuild verdict returns to the EM. **Multi-reviewer review is parallel:** all reviewers in one message, then one fix pass (Branch B once).

**Plan review:** one parallel wave; regions claimed by mail (`CLAIM <region>`; review-integration-doctrine.md); a post-wave ledger verify catches lost edits. The Sonnet pre-flights (`docs-checker`, `prior-art-checker`, `plan-coverage-checker`) gate before the Opus reviewer, their sidecars consumed alongside the plan; accepted-XL adds a `plan-reviewer` pass ahead. `plan-coverage-checker` has no EM opt-out.

**Angelique (apm) trigger — plan-review-only.** Ladder on `sizing_object` `estimate.tshirt`: XS/S Sonnet `plan-reviewer`, M and L the Staff Engineer, XL+ adds Angelique and the Director of Engineering. Kira is on no rung and never gates.

---

## Branch B — Incoming

**The double-check is a disagreement scan, not a re-adjudication.** Read the applied diff and the ledger; reject what you disagree with via `review-findings-ledger reject --sidecar <path> --finding <id> --reason "<one line>"` (EM-only). The reviewer applies everything under `OK`/`WARN`/`BLOCKED`; under `REJECTED`/`PIVOT` or Kira `rebuild_recommended: true`, nothing, and every row is `suspended`.

**Default is apply once, then continue.** Redo a plan only on a named `UNSAVEABLE`. **Forbidden:** defer-to-later, capture-for-backlog, time-estimate-as-rationale — surface to PM.

**Provenance gate — resolve before triage.** Sidecar at `state/subagent-share/<session>/<key>.md` → ledger contract. Lens checker sidecar at `.coordinator-local/plan-sidecars/<plan-stem>.<lens>.md` → dispatch `coordinator:enricher` with that path + adjudicated items; never a findings-ledger sidecar.

**An artifact-shape tradeoff** the reviewer applied anyway: `reject` with a reason if you disagree; YAGNI/scope-trim, refactor-over-patch and build-vs-defer stay PM calls. **Worker Dispatch Recommendations block** → the EM dispatches each named worker.

**Rejecting or applying a plan-body finding makes a `mise_prepped_*` attest STALE.** Re-gate (`mise-prep-gate`), never re-stamp (`A-PRESENT-MISE-PREPPED-STAMP-IS-NOT-A-CERTIFICATION`). `/review` fires on exiting `/plan`: the EM invokes it that turn, unprompted.

---

## Cross-reference exit

The execution-authorization gate comes from `review-assemble brief`. `/review` writes `reviewer:` + `status: reviewed`; then the EM owns the dispatch-gate graph (`coordinator:execute-plan` Phase 1.5). Compute the grouping digest mechanically (sha256 over the membership set), never by hand.
