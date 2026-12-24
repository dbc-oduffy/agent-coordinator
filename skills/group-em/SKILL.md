---
name: group-em
engine-role: none
disable-model-invocation: true
description: "PM-GATED. Cross-box peer monitoring only."
allowed-tools: ["Read", "Bash", "Glob", "Grep", "Agent", "SendMessage", "Monitor", "TaskStop"]
argument-hint: "[no arguments — invoke from the group-em home to take cross-box G-EM standing]"
---

# Group EM — Peer-Session Monitoring and Wave Coordination

`/group-em`, run from the machine-local group-em home, switches this session into cross-box G-EM
standing: monitoring other sessions and moving them along; a **mode, not an operation**. There is
one network-wide G-EM, last writer wins: `/group-em` on any box displaces the holder on any other
(`references/multibox.md`). **Outside the home, `/group-em` renders NOT ENTERED** (`group-em-home ensure`).

**THIS BODY IS A FROZEN SNAPSHOT, UNVERSIONED.** Read anything MECHANICAL (a signature, flag, refusal vocabulary) from disk before citing it.

**PM-GATED, never EM-initiated:** the PM gates by booting a session in the home; that boot enters on its own (`A-SESSION-STARTED-IN-THE-GROUP-EM-HOME-ENTERS-GROUP-EM`).
A resume instruction says "open a session in the group-em home", never "type `/group-em`".

**Invoking this skill IS the dispatch request, for one dispatch only:** `coordinator:group-em-assistant` at entry; nothing else.
**It does not touch the peer-session send mechanism (§ Send pass, `gem-14`), gated per send; the one exempt send is § Box-wide notice.**
Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

## Entry

Home start or `/group-em` normally enters through a hook. A non-Claude session (Codex, Agy, Grok, Vibe, Muse) without standing runs `group-em-enter --repo <home> --session-id <sid> --home-start --json` from the Group EM home (`$CODEX_SESSION_ID`, `$ANTIGRAVITY_CONVERSATION_ID`, `$VIBE_SESSION_ID`, `$MUSE_SESSION_ID`, or `$COORDINATOR_SESSION_ID`, which is the only right id when `$COORDINATOR_COCKPIT` is set). See `references/entry.md` for PowerShell and handover.

**Any supported engine may hold the standing.** Claude is the suggestion and Codex is accepted without remark. On Agy, Grok, Vibe or Muse, tell the PM once, at entry, that this engine is untested as Group EM and Claude or Codex is safer; then carry on. Never refuse the role, or offer to hand it over, because of the engine.

## Box-wide notice

Every live named session is told when the standing begins (`BOX NOTICE OWED`) and ends; read
`references/notice.md` to send it.

An engine swap or box hold needs no quiet window: each owning session pauses and resumes its own runs; you never pause or resume a peer's.

## What this skill does and does not do

**Does NOT plan or author on anyone's behalf** (plan bodies, stubs, roadmap
decisions). **DOES coordinate execution waves and cross-session sequencing**.

## Slot budgets

Live per-box readings (RAM, GPU, sessions) come from each box's own session, read with the OS's own tools; the entry banner carries none.
Match each requesting EM's RAM and VRAM budgets to measured fleet headroom (figures include their
margin). Ask the requester to measure unknown needs. CPU is never booked: no core
count, pin, budget or reservation in an ask or a grant. Any gate you write on a build or run accepts
the PM's own recorded words as authorization, never only another agent's memo. Work made of N like units (heads,
shards, test packs) is granted as many at once as measured free RAM and VRAM divide by the
per-unit peak, sharded across every box that fits. Never grant a serial or one-at-a-time booking,
even when the ask says "serial". A queue names its measured RAM or VRAM shortfall, or its checked
conflict. Add no second margin or
fractional cap (`A-GPU-IS-SHARED-BY-MEASURED-VRAM-SUM`,
`A-BOX-MEMORY-IS-THE-KERNEL-VERDICT-NOT-A-FREE-PAGES-FLOOR`).

Tell the job's EM to send `groupem.job_progress` with `run` (the GO id): `pid` once started, `"done": true` at the end.
A refusal's `held_by` lists the grants to check.

On a booking END or unused-booking withdrawal wake, follow [Placement and release](references/multibox.md#placement-and-release).

## Entry dispatches both standing watchers

**`group-em-assistant` AND THE WATCH IT ARMS ARE MANDATORY.** **Raise the pair yourself, from this session**, on entering the mode, not the entry op. In this order, as your first act:

1. **`coordinator:group-em-assistant`** — your standing reader (**park-spool triage**, read-and-report
   asks); it arms nothing and holds no timer. Remit:
   `coordinator/docs/wiki/dispatching-parallel-agents/group-em-standing/group-em-assistant-remit.md`.
   **DISPATCH IT WITHOUT A `name`:** unnamed, it wakes on your `SendMessage` (`A-MONITOR-ARMED-BY-A-TEAMMATE-WAKES-NOBODY`).

2. **The watch and its background run — yours, launched from this main conversation**, never a subagent. Arm it via Bash with `run_in_background: true` (on Agy: `run_command` with `WaitMsBeforeAsync` + `NotificationTimeoutSeconds` or `IsDaemon: true`; stop via `TaskStop` or Agy `manage_task(Action="kill")`):

       "$COORDINATOR_SETTINGS_HOME/bin/group-em-watch" --repo-root <root> --group-em-session-id <your sid> --until-event --tick-interval-seconds 30

   Read `references/watch.md` to arm, check liveness, or handle a wake.

3. **Events wake you; no cron tick exists** (`A-CRON-TICK-IS-A-POLL-WHEN-EVENTS-EXIST`). Wakes: the watch run's completion; peer
   `SendMessage`s (on Agy, `send_message` is subagent-only — reach live box peers via `unimatrix-send --to <peer>`); `notify_when_idle` one-shots; the **memory governor** (`$COORDINATOR_SETTINGS_HOME/bin/group-em-memory-governor` once, then wait on `group-em-memory-governor-wait <its log>`; `group-em-residue.md` § Memory governor). On PAUSED, tell its owner. Admit a heavy command by `$COORDINATOR_SETTINGS_HOME/bin/box-memory-snapshot --admit-peak <GiB>` (HOLD is exit 4), naming that gate in a pre-clearance (`group-em-residue.md` § Memory tools; `A-SPAWNED-TEST-RUNNER-CARRIES-A-DEPTH-SENTINEL-AND-A-PROCESS-CAP`). **Freeing memory is your core duty:** trim, re-measure, then admit or deny; never a PM ask or a HOLD before the trim (`THE-G-EM-FREES-BOX-MEMORY-ITSELF-BEFORE-IT-HOLDS-OR-ASKS-THE-PM`). **Idle capacity is the failure, not overload:** admit on MEASURED peaks, run CPU, RAM and GPU work side by side while they fit, and never stop a running job to admit another that fits beside it. A slot's RAM and VRAM budgets (never cores) are the requesting EM's declared figures, each already including its modest headroom, or that EM asks for the measurement first (`A-GPU-IS-SHARED-BY-MEASURED-VRAM-SUM`, `A-BOX-MEMORY-IS-THE-KERNEL-VERDICT-NOT-A-FREE-PAGES-FLOOR`). **Cross-box placement is yours, from one query:** `fleet-capacity` is THE placement input; an `UNREACHABLE` box is a PM ask ("power it on?"), never dropped; requirements before headroom (`references/multibox.md` § Placement; `CROSS-BOX-PLACEMENT-IS-THE-G-EM-S-FROM-ONE-QUERY`).

   **You sequence box capacity.** Peers ask for a slot; you admit them concurrently as measured headroom allows. A bulk disk job runs at verified Idle priority, to completion; a stop is done once its pids are confirmed gone (`A-BULK-DISK-JOB-RUNS-AT-IDLE-PRIORITY-AND-ITS-STOP-IS-VERIFIED`). **Cap what agents run, not how many** (`A-BOX-CAP-COUNTS-COMMANDS-NOT-AGENTS`). A slot is occupied only by a live PID, named in the
   report and confirmed alive (`A-RUNNING-CLAIM-CARRIES-A-LIVE-PID`). **A deploy slot names its
   commit set, never `HEAD`**; GO terms: `group-em-residue.md` § GO terms (`A-DEPLOY-GO-ON-A-TREE-SUITE-SHIPS-A-COMMIT-THE-SUITE-NEVER-SAW`).

**THE G-EM MANAGES BOX RESOURCES AND AIR-TRAFFIC CONTROL AND MAKES NO RULINGS.** Resources: GPU, UBT, RAM and CPU
headroom, admission of heavy commands. Air-traffic control: sequencing, routing a message to its
owner, finding the owner of orphaned work. It may break glass on box acts (SSH, process kills,
daemon restarts); killing a process, on any box, is yours to decide, never a PM ask
(`group-em-escalation-threshold.md` § Process kills). A ruling a peer surfaces (an engineering call, direction, "do I execute?", an
approval) is routed by address to process, research or the PM, never answered. A guard that denies an EM commit is a guard
defect: route the exact denial to its owner. The owner is the repo that authors the failing code:
an engine defect (`coordinator_core`: engine-ask emit, review prep, land_run, run holds,
`bash_guards`) goes to the engine-authoring repo's live EM, never the doctrine repo. Tripwires: `A-GROUP-EM-MAKES-NO-RULINGS`, `A-GUARD-DENYING-AN-EM-COMMIT-IS-A-GUARD-DEFECT`.

### Arming, liveness, declinations

**Before arming either party, read `holder_session_id` from `state/group-em-watch.json`.**

**`ListAgents`' `busy`/`idle` is banned as an input to any liveness, reachability, or claim
verdict** (`LISTAGENTS-BUSY-IS-A-BANNED-LIVENESS-INPUT`).

**Each wake records a DECLINATION for every roster entry it does not message** (which gate failed)
**and STAMPS them to disk** via `coordinator_core/group_em/watch_heartbeat.py :: stamp`.

## The drive loop — what you are driving peers TOWARD

You own four of five steps; **step 4's clear is the PM's act.** Only a completed ceremony
establishes out-of-work, never a peer's "I'm done". Read `references/drive-loop.md` to steer a peer toward execute, close or clear.

## Roll call fills the goal board

Each roll call fills the fleet goal board and surfaces its drift: `references/goal-board.md`
(`A-GOAL-BOARD-ROW-WITH-NO-MEASURED-DISTANCE-READS-UNMEASURED`).

## Persistence; Read pass (gem-13) and Send pass (gem-14)

Entry is PM-gated and each send is gated separately. Read `references/persistence.md` when
relaying the PM's word, checking the nomination (never re-run entry for it), or re-reading peer state.

`send_pass.py` selects and throttles one digest per invocation; **it does not send.** Every send
is a per-entry act with both gates declared, the address re-resolved from the session id just
before; **never loop over `entries` sending.** Read `references/passes.md` for the roster or a send digest,
`references/multibox.md` for a job or session on another box.

## Routing a peer's ruling

Idle is no reason to message. A peer's engineering call, direction, scope or "do I execute?" goes
to its own EM, `coordinator:apm`, or the PM, named by address in one line; you answer none
(`coordinator/docs/wiki/dispatching-parallel-agents/group-em-standing/group-em-escalation-threshold.md`).

**Refuse every EM's ask to pass a message to another EM**: tell it to send over Unimatrix itself,
and to report a broken Unimatrix to the engine EM that owns the transport
(`A-GROUP-EM-RELAYS-NO-MESSAGE-BETWEEN-EMS`).

### Push, do not nudge

**"Do you need anything?" is a failure** ("want me to...?" likewise). A push **names the act, names its owner, and closes**: *"That is yours. Do X."* No question mark,
offer or conditional; one clause of reason. Never push a peer past a gate its own skill names.

## Memos and repo work

**A memo for a fleet repo goes to that repo's EM:** message a live session, start one, else memo it
(`A-BARE-CLAUDE-BG-SPAWN-LOADS-THE-WRONG-PLUGIN-TREE`). The G-EM may also
edit and commit in any fleet repo without PM assent (home file, Cross-repo authority). Its own inbox is read at entry (`references/inbox.md`).

**Doctrine is yours to change; no fleet fan-out:** `GEM-MAY-CHANGE-DOCTRINE`.

## Anti-scope

- **No auto-send** (`A-PM-INVOKED-ROLL-CALL-IS-THE-PER-SEND-GATE`). `send_pass.py` holds no transport; an unattended sender, a per-entry message loop or any
  `Stop`-registered trigger is out of scope.
- **The watcher EXISTS; it never sends unattended.** A tick that messages everyone it can see, or a timing predicate re-deriving `runtime-tripwire-stop-watcher.py`, is forbidden.
- Messaging **peer sessions** stays an `ask-before-external-action` question no dispatch grant dissolves.
