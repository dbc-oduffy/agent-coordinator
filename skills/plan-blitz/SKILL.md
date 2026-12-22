---
name: plan-blitz
disable-model-invocation: true
description: "PM-GATED. Every baton lacking approved plan: scout/EM/planner, named batons."
version: 1.0.0
allowed-tools: ["Read", "Write", "Edit", "Bash", "Grep", "Glob", "Agent", "Skill", "Workflow", "AskUserQuestion", "TaskCreate", "TaskUpdate", "TaskGet", "TaskList"]
argument-hint: "[<baton-id> ...] [--roadmap-id <id>] [--waves <n>] [--dry-run]"
---

# Plan-blitz

Plans an existing roadmap in waves; fires from the top-level EM only.

- **Sweep** (default): every baton returned as `needs_plan`; `--roadmap-id` narrows.
- **Targeted** (`<baton-id> ...`): the ids are `targets`; unnamed batons stay BLOCKERS. **Check `unmatched_targets` on every targeted run.**

**Not for:** no roadmap (`coordinator:roadmap-planning`); one baton (`coordinator:plan`); execution (`coordinator:execute-plan`); bugs (`coordinator:bug-blitz`).

**Dispatch authorization — invoking this skill IS the request.** Its dispatches are constitutive steps, so a harness line permitting dispatch "unless the user requested it" is satisfied here, not overridden. The rule attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (per-session cross-repo-commit assent (general-work and Group EM sessions are exempt), ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

Calls below are Shape W; on POSIX run `coordinator-invoke <op> '<json>'` (Shape B).

## The two gates — read them, never derive them

**Planning** may start when every blocker is coded *or* carries a review-approved plan; **execution** only when every blocker is coded (`A-PLANNING-GATE-IS-NOT-AN-EXECUTION-GATE`). Both come off `roadmap.plan_gate`; **never hand-derive either from `blocked_by`.**

## The flow — a loop with no judgment in it

**This runs at Sonnet.** Opus judgment is INSIDE a wave.

### 0. Preflight — confirm the engine is reachable

Resolve the launcher per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md` (rung 0, Shape W); unresolved: **stop and report.**

### 1. Read the gate

    `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-invoke.exe" roadmap.plan_gate '{"roadmap_id":"<id>"}'` (`'{}'`: sweep).

- `unresolved_blockers`: stop ONLY for a wave member about to fire; else report and proceed.
- `cycles`: stop and report the named members. `unschedulable`: proceed.

**Never delete an edge naming a peer EM role; an edge is a DISCOVERED dependency, never a way to suppress a candidate.** **Suppression is a HOLD: baton keys `plan_blitz_hold_reason`, `plan_blitz_hold_cite`, `plan_blitz_hold_until`**; no reason, ignored; `plan_blitz_hold_cleared_by` lifts it. **`external_gate` on a BATON record does nothing.**

### 2. Scaffold the trail and freeze the gate

`state/plan-blitz/<run-id>/wave-<N>.gate-report.json` (scaffold the directory first; `<run-id>` = UTC start `YYYYMMDDTHHMMSSZ`). **One report PER WAVE**, frozen after the prior wave landed, **with `--bare`**, **by redirection** (`1> gate-report.json 2> gate.stderr`).

### 2a. Recycle check (script-first)

    python3 "${CLAUDE_PLUGIN_ROOT}/skills/plan-blitz/recycle-check.py" --repo-root <repo> \
        --gate-report <the frozen report> --exclude-run <this run-id>

`RECYCLED` (exit 1): re-run that landing with the SHA. `RESURRECTED`: re-archive the live copy.

### 3. Fire the wave — emit it; never hand-write the args

    "$COORDINATOR_SETTINGS_HOME/bin/emit-wave-fire" \
        --repo-root <abs> --trail-dir <abs> --wave-index N --wave-number N \
        --gate-report <trail-dir>/wave-N.gate-report.json

It prints one `Workflow({ scriptPath })` line per fire; fire each (`--plugin-agents-available true` where `coordinator:*` types resolve; args: `workflows/plan-blitz.mjs`).

- **Never hand-type an args object** (`A-HAND-TYPED-WAVE-ARG-IS-AN-UNARCHIVED-FIRE`).
- **An emitted fire is a SNAPSHOT — RE-EMIT after any workflow fix.**
- **`--wave-number` is the absolute label**; else `--wave-index`. **At most 8 batons per fire.**
- **`--exclude <baton-id>` narrows what is FIRED, never what the gate computed.**
- **Search the trail RECURSIVELY; order slots by INTEGER index.**
- **Fires may run CONCURRENTLY; the driver owns disjointness:** subtract your in-flight and adjudicated batons from every fresh gate read; re-freeze the gate before re-emitting an edited baton; **a hold only you remember is not a hold**: write it in `RUN-NOTES.md`.

`emit-wave-fire` resolves `provisionSidecarCli`; a findings path without `subagent-share` is a REFUSAL (`A-SIDECAR-THE-DISPOSITION-OP-REFUSES-LOSES-ONLY-THE-RECORD`). **No install is Rung N** — pass `--engine-root` (`A-PUBLISHED-MIRROR-OLDER-THAN-AN-OP-REFUSES-AS-A-MISSING-ENGINE`). **Never pass a repo-relative path** to a workflow.

### 4. Run the wave's XS runs, then land — one call over every fire of the wave

    python3 "${CLAUDE_PLUGIN_ROOT}/skills/plan-blitz/land-wave.py" \
        --repo-root <abs> [--shipped-in <batonId>=<sha>] <fire-result.json> ...

One file per fire, task output as-is. It lands each fire through `roadmap.blitz_land`, **sums the three lanes across every fire**, and states the stop condition from that sum; it refuses on a `waveIndex` disagreement, or XS with no `--shipped-in`.
**Run each `xsRuns` entry before landing, one at a time** (each commits):
`& "$env:COORDINATOR_SETTINGS_HOME\bin\emit-dispatch-workflow.exe" --sizing <sizingObject> --baton <record>`
fire its `Workflow` line, then `terminal_commit_cli`; expect `close.kind` `xs-s-run`. Pass `--shipped-in <batonId>=<sha>` per run (`shipped_in`; `A-HAND-COMMITTED-XS-RUN-LANDS-WITHOUT-A-CLOSE-BLOCK`).

`--errored-only <fire result>` re-lands `errored` entries.

**Lanes:** `plan` (M/L) → `approved`; `spec-dispatch` (S) → execution-ready (`execution_authorized_*` + `handoff_phase: execution`). An S plan stays `draft` by design; `dispatch` (XS) → `shipped`. **Never hand-stamp `status: approved`.** **Read `refused[]` on every landing**.

### 5. Loop

**`--waves` runs until `next_wave.batons` is empty:** fire, land, repeat. `--waves <n>` caps it (`--waves 1`); remaining `next_wave.batons` are reported (`A-MULTI-WAVE-BLITZ-IS-NOT-THE-DEFAULT`).

**Stop conditions:**

- `next_wave.batons` is empty, or `--waves` exhausted.
- A wave lands zero `approved`, `execution_ready` and `closed` — it opened nothing. Report and stop. **Zero `approved` alone is not the test:** an all-S ready set approves nothing and still advances (`AN-ALL-S-WAVE-APPROVES-NOTHING-AND-STILL-ADVANCES`). The test is WAVE-level: sum the three lanes across every fire at this `waveIndex`. **Only a FINISHED wave counts**; **never land an unfinished fire** — resume it, or re-emit and re-fire, closing a finished XS with `archive-stamp-cli ship-handoff <path> --sha <sha> --archive` (`AN-UNFINISHED-WAVE-IS-NOT-A-WAVE-THAT-OPENED-NOTHING`).
- The usage-limit advisory (95% of the 5-hour window or 98% of the 7-day window; `usage_pause`) has fired — land the wave, then stop with the reset time (`A-DRIVER-PAST-ITS-USAGE-THRESHOLD-FIRES-NOTHING-NEW`).
- `refused[]` is non-empty — report and stop.
- `land-wave` exits 4 (still `errored`) — report each `opError` verbatim, stop.
- `surfacedToPm` is non-empty — each is `pm_only`; **never re-queue one.** `adjudicated` entries are APM-closed and never PM-facing; report them by count. The driver escalates rather than decides.

## Rules that hold across every wave

**Review fires unconditionally; the EM gates once, at the end** (`A-BLITZ-WAVE-THAT-GATES-ON-THE-EM-IS-NOT-A-BLITZ`).

**Host availability on the wave's box is never a pull reason:** a plan with rows behind a declared `external_gate` is READY (`THE-BOX-THE-WAVE-RAN-ON-IS-NOT-THE-BOX-THE-PLAN-RUNS-ON`).

**No reviewer is prescribed in a plan file; its `review_signals` select them** (`coordinator/docs/wiki/skills-corpus/plan-blitz-residue.md`).

**The last reviewer's op verdict decides:** `judgment` with nothing blocking buys one resolver and one re-ask; a BLOCKED reviewer or failed resolve pulls, reason counting blocking vs advisory (`A-JUDGMENT-VERDICT-WITH-NO-BLOCKED-REVIEWER-IS-RESOLVED-NOT-PULLED`), a PIVOT replans, an op failure (retried once) is `errored`. Repair-class findings: `plan-blitz.md` § "Repair-class and halt-class findings". `EXECUTOR_HEAVY` is repaired in-wave, never pulled (`A-HEAVY-COMMAND-ON-AN-EXECUTOR-ROW-PULLS-THE-PLAN`, `A-REMEDY-ROUTES-TO-AN-AGENT-ALLOWED-TO-RUN-IT`; detail: `coordinator/docs/wiki/skills-corpus/plan-blitz-residue.md`).

**`BLOCKED` and `PIVOT` are not a severity ladder** (`A-BLOCKED-REVIEW-IS-NOT-A-PIVOT`). `BLOCKED`: findings applied; the fixed plan is approved the same wave. `PIVOT`: routes, never halts — a replan baton, co-reviewer findings carry as `Suspended (PIVOT)`.

**Never blitz a claimed or `in_flight` baton, or open a shut gate.** **The blitz-em never rules a PM decision:** `route: pm-decision` and XL exits go to the Adjudicate phase; only `pm_only` is surfaced.

**`approved` is not `mise-prepped`; a wave never stamps one** (`A-PRESENT-MISE-PREPPED-STAMP-IS-NOT-A-CERTIFICATION`; `coordinator/docs/wiki/lesson-triage/mise-prepped-attest.md`). The EM sets `--waves <n>` per sweep.

## Anti-scope

Authors no batons, ratifies no sizings, reviews no code; never executes plans or opens an execution gate; stops at *ready to execute* (`A-HANDOFF-AN-EM-RETYPES-IS-NOT-A-SEAM`).
