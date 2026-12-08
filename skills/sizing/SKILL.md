---
name: sizing
description: "Human-invoked discovery of an ask's size, route, and engine sizing result."
description-budget: 260
allowed-tools: ["Read", "Grep", "Glob", "Bash"]
argument-hint: "[PM ask text | nothing — describe the ask inline]"
---

# Sizing

Use this skill for on-demand discovery when the human invokes it. For new work, including
sizing-only, research-only and confident XS asks, a registered Codex or Agy EM submits the original
ask once via `engine_ask.submit` using [When the PM addresses you as EM](../../templates/unimatrix/peer-doctrine.md#when-the-pm-addresses-you-as-em) (Agy writes `.coordinator-local/em-submit.json` with `{"ask": "<PM words verbatim>", "ask_source": "pm"}`, omitting `session_id`, `caller`, and `backend`, before surveying, editing, reading this skill, or calling `invoke_subagent`; see [sizing lobby](../../docs/wiki/planning/sizing-lobby.md#one-front-door-for-sizing-research-build-and-mixed-asks)).

Follow the receipt's actual fire state and `next_action` (non-Agy callers whose identity is not auto-inferred pass native `session_id` from `$CODEX_SESSION_ID`, `$VIBE_SESSION_ID`, `$MUSE_SESSION_ID`, or `$COORDINATOR_SESSION_ID`; Agy runs `coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json`).
Check once with `coordinator-invoke workflow.fire_status '{"fire_id": "<fire_id>"}'` using the exact returned `fire.fire_id`, or wait on `workflow.fire_wait` (on Agy `run_command`, set `WaitMsBeforeAsync` + `NotificationTimeoutSeconds`; retain stage progress — stderr by default, or stdout under `--stream` or stdout-progress engines — and read the terminal reply and wait process exit status separately without parsing multi-line streamed stdout as one JSON document). If the fire handle is missing, retain the
run ID and error and reconcile before retrying. At terminal exit `AN-EM-RE-VERIFIES-WHAT-AN-EXECUTOR-ALREADY-VALIDATED`; verify delivery at the returned `commit_sha`.
PM steering uses `workflow.revise`. For an explicit `fire: false` mint, use the receipt's
complete `fire_params` with `workflow.fire` when authorized. `dispatch.minted_run` abandons a mint.

Grok: `--permission-mode auto`, absolute `--allow` per op; a `fire: false` mint reads from `coordinator-warp-run-tokens/<run_id>.json`. Windows `pwsh` (Grok, Agy): pass `--params-file`. Tripwire: `AN-EXTERNAL-SUBMIT-GOES-THROUGH-ENGINE-ASK-WITH-SOURCE-PM-OR-RELAYED`.

## Claude Workflow tool

The Workflow routes sizing-only, research-only and implementation asks.
**Default: submit, then sit back** (`THE-EM-TIME-AND-COST-SPENT-IS-A-RED-FLAG`), before any repo survey (`THE-EM-FIRES-ENGINE-ASK-WITHOUT-A-PREFIRE-SURVEY`). One call, the PM's words:
`Workflow({name: "coordinator:engine-ask", args: {ask: "<PM verbatim>"}})` — the user's opt-in, never a question (`ENGINE-ASK-SUBMISSION-IS-THE-RUN`). To add a brief, mint with op
`sizing.intake_mint` and submit the `args: {sizing}` line it returns; a refused mint leaves the bare `args: {ask}`. Separate asks go in one `args: {asks: [...]}`, never bundled (wiki `sizing-to-commit-chain-contract`). While live the EM does not dispatch, poll, verify or relay; a PM revision goes in via `coordinator-invoke workflow.revise '{"run_id":"<run id>","verbatim":"<PM verbatim>"}'` (`run_id` is the live `ask-…` dir in `state/warp/`; a peer adds `"from"`); never hand-append `requirements.md`; a halted run needs a refire of `engine-ask {sizing}`; a late `plan.tasks.mutate` `add-task` row declares `depends_on` (`A-LATE-PLAN-ROW-CHECKS-OPEN-ROWS-AND-DECLARES-DEPENDS-ON`). Below: the in-chat lobby, for `shape`/`roadmap`/`pm-decision` or engine refusal only. `NOVEL-WORK-IS-ONE-FIRE-NEVER-A-RELAY`. An operational constraint goes in `em_context` (`AN-OPERATIONAL-CONSTRAINT-IS-EM-CONTEXT-NEVER-A-REASON-TO-HAND-DO`).

**Dispatch authorization — invoking this skill IS the request.** A harness dispatch line is satisfied here, not overridden. The rule attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (per-session cross-repo-commit assent, ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

## The Claude lobby flow

`DELIVERY-MEANS-IT-RAN-END-TO-END` (`wiki/planning/wiring-table.md`): a plan's `wiring:` parts are judged apart from register rows; a binding-ask R-row is covered only when a live spine row claims it and its `writes` exist. A PM-stated ordered method is one row per step with its `mechanism:` (`A-NAME-TRACE-PASSES-A-SUBSTITUTED-MECHANISM`).

**Step 0: the engine's confident-XS predicate.** Skip the scout only when all six hold: (1) you can name without a probe the one existing module the
change lives in; (2) no new abstraction or agent, a new file only as a sibling of a pattern
that module holds; (3) no path outside this repo; (4) no held capability beyond the checkout (Step 1a); (5) the change has shipped before in this
repo (`--precedent shipped-before`); (6) the PM's words carry one instruction. All true:
`sizing-assemble --express-lane --tshirt XS` (Step 3) writes no object; submit `args: {ask}`. Any
doubt fails it. Otherwise `coordinator:sizing-scout` sizes, in the submitted run only. Its brief carries no t-shirt, lean or route; only the PM's verbatim words, `pm-turns window` output (the scout accounts for every turn or flags `unrelated_turns`), standing rulings (accepted DRs, `state/apm-rulings`), EM session id and `interaction_mode`.
The EM's act is the one `args: {ask}` call (`THE-EM-TRIGGERS-SIZING-AN-AGENT-SIZES-IT`). <!-- engine-gap: field=sizing.refactor_floor producer=unknown memo=refactor-floor-engine-gap.md -->

**Cross-examine the report:** spot-check one claim against the tree; `design_route` `canvas` halts for PM review. Then 3-4.

**1, 1a, 1b. The scout's work** (`coordinator/agents/sizing-scout.md`). Size on unknown mechanisms (depth), not touchpoints or appetite, and on what the performer must HOLD (credential, session, mounted store, guarded path): name the capability, not the route tried (`A-SCOPE-FIELD-NAMES-A-SUBJECT-NOT-A-BLAST-RADIUS`). Each non-express-lane sizing states `--premise-provenance executed|read|not-applicable`.

**2. Substrate probe — L/XL/shaky reads, mandatory on XXL.** For a judgment left under `unknown_mechanisms`, fire a `coordinator:lean-web` scout (`${CLAUDE_PLUGIN_ROOT}/snippets/internet-research-scout.md`); fold it into `--probe-signal`, `--scout-evidence-kind` and (on `raise`) `--probe-raise-basis`.

**3. Compute the route — never hand-derive the table** (`route=shape` is engine-resolved too).
Run `bin/sizing-assemble` per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`. `--tshirt` is the only required flag; `--appetite` only if the PM volunteered one. Pass `--intent "<PM's words>"` with `--intent-source pm-verbatim`, `--precedent shipped-before|novel`, `--boundary-in-notch yes|no`,
the scout's `scope_files`/`scope_lines` as `--scope-files`/`--scope-lines`, its `assemble_flags` (plus `--interaction-mode`, `--premise-evidence`), and `--jtbd-unclear`/`--well-trodden-step-change`/`--express-lane` as warranted. For routed research, `--research-class`/`--research-source` record the lane inputs. Push `route`/`detents`/`next_move` verbatim. A plan route at M+ on a UE project with example-game-repo first runs `game-dev:ue-corpus-checker` (`coordinator/docs/wiki/planning/pre-planning-stage-slot.md`) before `plan-author`. Cite the receiving repo's existing records before sizing a plan route (`coordinator/docs/wiki/planning/record-corpus-consultation.md`).

**4. Write the sizing-object** for any non-express-lane sizing: re-run Step 3's call with
`--write state/sizings/<date>-<slug>.yaml` and `--premise-evidence "<text>"`. `--exit-criterion` is owed here at every size on a firing route. It names behaviour and "tests covering touched files pass", drives the PM-described default invocation, and derives its falsifier from the PM's verbatim promise. Measure every axis the brief names before and after; never a test tier (fast, full, Tier-U, tierU). The assembler writes the `routed` record. Optional `--name` sets `name`. A non-empty scout `ask_conflicts` goes to the PM before assembly (`A-PM-ASK-CONFLICTING-WITH-A-STANDING-DR-GOES-TO-THE-PM-BEFORE-SIZING`). Record undecided direction in `surfaced_to_pm`, never `fork` or `xl_exit`. Copy `pm_verbatims` verbatim.

**Every written sizing carries the PM's instructions as a requirement register.** Continue from the engine-produced register after submission (`A-PM-TURN-IN-A-RUN-IS-AN-ASK-FOR-DELIVERY`). It records `sources` and each row's `status` and an enum for `surface`. The requirement-register rules define row accounting, amendments and plan claims (`THE-PM-INSTRUCTIONS-ARE-REGISTER-ROWS-AT-EVERY-SIZE`, `A-DROPPED-PART-IS-A-PARTIAL-CLOSE-NEVER-DONE`).

**`status`.** XS: the quick-wrap close stamps `shipped`; hand-stamp only on `j-dispatch-sizing-ship-failed` or an uncommitted sizing file. S+: the run's commit stage stamps it (`A-PLAN-SELF-COMPLETES-ONLY-ON-A-MET-TERMINAL-JUDGE`); between ceremonies `deliverable.cascade_terminal`.
**4b.** `TaskCreate` a session-goal task (wiki § Step 4b).
**5. Size approval.** XS through L on a plan, dispatch or spec-dispatch route needs no PM size approval in any mode. After Step 4's `--write` the EM's act, same turn, no ask, is `Workflow({name: "coordinator:engine-ask", args: {sizing: "<path>"}})`, end of turn; a printed `Workflow` line is not fired by hand. `emit-wave-fire --from-sizing` runs only on an engine refusal, named in the report; never Agent-tool hand-dispatch. A live plan, dispatch or spec-dispatch sizing never enters `/shape`; a baton-carrying one gets its in-flight fire, never a second (`A-ROUTED-SIZING-NEVER-ENTERS-SHAPE`). In ceo XL/XXL the run's APM rules `xl_exit`. Breadth never grounds XL (wiki sizing-lobby § Breadth is not depth). In pm and hands-on XL+ keeps the PM in the chat; a shape route keeps the room in every mode; in ceo pm-decision goes to `coordinator:apm` first. Where the PM stays (`post_size_prompt_pending`, M+): ask once, then stop: *"Looks like an X — go with that, split it, cut it?"* Never a closed fork or human time (`A-PM-ASK-STATES-SCOPE-NOT-HUMAN-TIME-GUESSES-OR-RULED-CONCERNS`). Record `pm_resolution` (`decided_on`).

**5b. `route: pm-decision`**: the M+ prompt and the XL exit question are ONE PM ask. `xl_exit` stays `null` until the PM or the run's APM picks `shape`, `roadmap`, or `accept_multi_session`. Wiki § Step 5b/5c.

**5c. Turn 1 exit on `route: plan` where the engine kept the acceptance touchpoint** (XL+, or a resize into XL; XS–L skips this step's ask). Pass `--exit-criterion`, `--interaction-mode` only if the PM named one (`INTERACTION-MODE-IS-NEVER-READ-FROM-JOB-MODE`); source documents add requirements to the Step 4 register; user-facing: `--click-path "<role>: <nav> > ... > <page>"` per role (`A-CAPABILITY-UNREACHABLE-FROM-THE-UI-IS-NOT-DELIVERED`) — and record the PM's
answer with `sizing-accept-exit-criterion --sizing <path> --pm-quote "<words>" [--statement "<amended>"] --mode <mode>`, never by hand (pm or ceo at XL+: `--apm-ruling "<ruling>" --ruling-ref <path>` replaces `--pm-quote`). At XS–L the EM writes the criterion itself (`--statement`); the ask says accepting it authorizes execution without a further ask.
After acceptance submit `Workflow({name: "coordinator:engine-ask", args: {sizing: "<path>"}})`; no `dispatch.land_run` follows. Relay fallback only when the engine refuses (name it): `emit-wave-fire --from-sizing <path>`.

**6. Hard gate.** The t-shirt→route map binds. A route that feels wrong means the size was wrong: resize with evidence (or the `plan⇄sizing` return edge).

**Appetite guards.** `appetite` never moves the estimate; a cross-team dependency is a gate (`blocked_by`/`awaiting_gate`), never the t-shirt.
