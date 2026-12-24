---
title: Agent Teams patterns
created: 2026-05-17
type: doctrine
related:
  - plugins/agent-coordinator/coordinator/docs/wiki/dispatching-parallel-agents.md
  - plugins/agent-coordinator/coordinator/docs/wiki/skills-corpus/staff-sessions.md
---

# Agent Teams Patterns

Structural patterns for the Agent Teams API — the 7-teammate limit, pipeline composition, and the `blockedBy` gate.

> **As of Claude Code v2.1.178, teams form implicitly on first teammate spawn — there is no `TeamCreate`/`TeamDelete` tool; `team_name` on the Agent tool is accepted but ignored. Source: https://code.claude.com/docs/en/agent-teams.md**

The fleet's pipelines (web, repo, structured, notebooklm deep research) run as chatty workflows — see `chatty-workflows.md`. Agent Teams is not required anywhere; this page applies only to a session that opts into the experimental teams feature on its own.

## 7-teammate hard limit

Agent Teams cap at 7 concurrent teammates per team. Spawning an 8th teammate (via the `Agent` tool) does not error loudly — the dispatch silently blocks, the teammate never starts, and the pipeline stalls waiting for output that never arrives.

Design pipelines with the limit in mind. A stage with 6 specialists plus 1 synthesizer is fine; 7 specialists plus a synthesizer exceeds the cap.

## Phased spawning for pipelines longer than 7 stages

When a pipeline requires more than 7 stages, phase the spawning: dispatch the first phase as a normal subagent (not a team member), and have it spawn the next phase once early stages complete. The 7-limit is per-team, not per-session — a session can host multiple sequential teams.

Pattern for a 10-stage pipeline:

1. EM dispatches Phase-1 subagent (stages 1–4, no team needed).
2. Phase-1 subagent completes; writes output to disk.
3. The phase-1 subagent spawns the phase-2 teammates via the `Agent` tool once early stages complete (no `TeamCreate` call); teams are session-scoped and form implicitly. Phase-2 reads Phase-1 output from disk.

The gate between phases is a disk write + EM coordination step. Do not attempt cross-team `blockedBy` wiring — teams are isolated; `blockedBy` task IDs only route within the same team.

## blockedBy is a gate, not a trigger

→ `coordinator/snippets/em-operating-doctrine.md` § How to Dispatch, "Agent Teams" — "A teammate blocked on `blockedBy` will not auto-resume — `SendMessage` to wake it."

A teammate that enters idle state on a `blockedBy` dependency will NOT auto-resume when the dependency resolves. The unblocking teammate must explicitly `SendMessage` to the waiting teammate to wake it. Missing this step causes silent pipeline hangs — all teammates look healthy (no error) but downstream stages never run.

Flag-free equivalent: an opt-in chatty Workflow, where the script owns ordering and wakes a returned member (see `chatty-workflows.md`).

The remediation when a pipeline appears stalled: check whether any teammate is in a `blockedBy`-idle state, identify which upstream task just completed without sending a wake message, and `SendMessage` the idle teammate manually.

## Cross-machine concurrent pickup is fail-loud

When two machines simultaneously attempt `/pickup` on the same handoff, the fail-loud signal is `consumed_by:` — or its successor `claimed_by:` (write path not yet cut over, corpus mixed on disk; check both) — populated in the handoff's frontmatter after `git fetch`. Do not redispatch over partial work — `SendMessage` the existing agent to resume from transcript. Redispatch over partial work produces two agents writing to the same output paths, which silently corrupts the deliverable.

**`claimed_by` is a session id, and messaging addresses a peer name — resolve the one to the other, don't infer it.** A computed claim decision already carries `send_message_address` on its `competing_claim[]` entry; use that field and never re-derive one. With no claim decision to consult — a sid read off a commit trailer, a queue entry, or a plan body — run `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/resolve-peer-address" <session-id>` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\resolve-peer-address.exe"`, same arguments), which prints the peer name and distinguishes *no record* (exit 3) from *record found, process dead* (exit 4). It reads `~/.claude/sessions/<pid>.json` (one record per live session, carrying `name`, `pid`, `cwd`, `status`), the same join the engine repo's `coordinator_core/session/reachability.py` :: `resolve_advisory_address` wraps on the engine plane.

**Resolve at point of use, and expect empties that are not deaths.** A session id churns inside a single session's lifetime — a resume or `/clear` mints a new `sessionId` while the name and pid persist — so a `claimed_by` stamped earlier can resolve to nothing while its author is still running under the same name. An empty resolution is therefore not evidence the holder is gone; check the registry for a live row on the same workstream before concluding anything. Check `--near <workstream-path>` for a live row on the same tree before concluding anything. When that really does come back empty, stand down and write what the holder needs into the artifact it is working from — never guess a name from roster start times, and never fall back to the redispatch this section forbids.

→ `coordinator/skills/handoff/SKILL.md` § Handoff Lineage — no adjacency-inference — for the concurrent-pickup contract.

## MCP Tool Names May Differ Between Parent and Teammate Sessions

Deferred tool names in Agent Teams teammates can vary from what the parent session sees. A tool that appears as `mcp__gemini-notebook-mcp__*` (the current external NotebookLM server) in the parent may arrive under a different prefix variant inside a teammate's session — historically seen variants for this same tool include the prefix of the older `notebooklm-mcp` server key, the bare `mcp__notebooklm__*` form and the now-retired vendored `mcp__plugin_notebooklm_notebooklm__*` prefix. Hardcoding a single name pattern in the teammate prompt produces silent "tool not found" failures.

**Rule:** always use graduated ToolSearch in teammate prompts — `select:<exact-name>` first, then keyword `+prefix` fallback, then graceful failure with a diagnostic message. Never embed a naked `mcp__*` name as a constant in a teammate brief without a fallback resolution step.

## Synthesizer position: blocked by all specialists, reads from disk

The synthesizer task should be blocked by every specialist task. Once unblocked, the synthesizer reads specialist outputs directly from disk — no consolidator intermediate, no EM forwarding of chat transcripts. This keeps the synthesizer's input surface deterministic and avoids the "synthesizer receives a paraphrase" failure mode.

When wiring the synthesizer's dispatch prompt, name the exact disk paths where specialist outputs land. The synthesizer reads those paths on startup and treats them as authoritative. Chat transcripts from specialist sessions are not reliable inputs — they can be truncated, reordered, or paraphrased by the runtime.

→ `coordinator/agents/research-synthesizer.md` for the no-rewrite contract, enforced directly in the synthesizer's prompt; `coordinator/bin/weekly-gate-synthesize.py` for the weekly gate's code reducer.

## Don't advertise tools the runtime doesn't expose

<!-- provenance: run 2026-08-06-14h38, nugget c7-055 -->

`code-reviewer` and 25 other agent prompts advertised `Grep`/`Glob` as available tools, but neither is exposed to the EM or subagent runtime — the actual content-search/file-location path is `grep`/`find` via Bash (see the Explore/RAG preamble conventions). The root cause was doctrine text that told every agent author to reach for `Grep`/`Glob` by name; agent prompts inherited the wrong tool names from that shared doctrine rather than from the actual exposed toolset.

Both the doctrine and the 26 agent prompts were corrected in the same pass, with a regression test added to keep an agent prompt from re-advertising a non-exposed tool name. When authoring or reviewing an agent prompt, verify tool names against what the runtime actually exposes, not against habit or older doctrine text.

## A Silent Dispatch Is a Delivery Failure, Not an Execution One

A subagent that goes idle without returning a report has usually **finished normally**. Its full
final text is on disk regardless of whether the harness hands it back:

```
~/.claude/projects/<project-slug>/<session-id>/subagents/agent-<name>-<hash>.jsonl
```

The report is the last assistant message's `text` block; `stop_reason: end_turn` on that message
confirms a clean finish. Read the transcript, never the `.output` symlink — for a local agent that
points at the whole subagent conversation and will overflow the reading session.

Recovery is cheap, so the threshold for reaching for it is low: **after the second silent dispatch
in a session, read the transcripts rather than continuing to treat it as flake.** Measured once at
eight-of-eight silent, all eight complete on disk.

This matters most where a missing report gets substituted rather than noticed. A review ceremony
that falls back to `em-verified` on silence overwrites an independent verdict with the author's
own and still produces a green trail — a lost `blocked` reads as a clean close. Recover before you
record. Tripwire: `AN-IDLE-SUBAGENT-HAS-NOT-NECESSARILY-FAILED`.

**Do not build the recovery into a `SubagentStop` hook here.** Opening and interpreting a
transcript is engine decision logic; this plane owns only the thin relay shim across the contract/engine
seam, and `subagent-zero-tool-use-detect.py`'s AC7 pins that it never opens a transcript. Automatic
recovery belongs in an engine op.

**The recovery above only works for a provisioned agent — a generic dispatch has no sidecar to
fall back to.** A provisioned coordinator-plugin agent (one with a `report_sidecar`) writes its
report to disk 5/5 even when the harness returns nothing on idle. A generic (non-provisioned)
subagent dispatch — `Agent`/`Task` on a bare `subagent_type` with no coordinator agent definition
behind it — loses the report entirely on an idle notification 4/7 of the time: there is no
sidecar path to read, and the transcript recovery above is the only fallback, not a guarantee.
**Read the sidecar before concluding an idle dispatch produced no work; for a generic dispatch
with no sidecar, an idle notification is not evidence of no work either — it is evidence you
must go find the transcript**, and even then the loss rate is real, not zero. Prefer provisioning
any dispatch whose output must survive an idle-without-report turn.

## Briefing an Author About a Defect Class Does Not Stop Them Producing It

A sweep instruction that tells an author "don't do X" measurably fails as a mitigation for a
specific defect class: nine independent executor briefs each carried an explicit instruction not
to introduce intra-file self-contradiction, and all nine trials produced it anyway — nine for
nine, zero of the nine failures attributable to the author not knowing the rule. The instruction
was read, understood, and violated regardless.

**The fix is mechanical enforcement, not another briefing.** A sweep instruction demonstrably
works when it is actually *run* as a check — a post-hoc pass that greps for the contradiction
shape and fails the diff — but does not reliably get run just because it is *said*. Telling an
author about a defect class one more time, more clearly, or with more emphasis is not a lever
against a 9-for-9 empirical failure rate; only a gate that executes after the author's pass, and
that the author cannot silently skip, moves the number.

## EM Connective Prose Between Dispatches Carries No Brief, Schema, or Verification Step

The **"EM does not type code" doctrine has an unwritten prose analogue**, and it fails the same
way code-in-the-EM's-own-hands fails: in one session, every one of 20 review findings that
survived into fanned-out, dispatched, mechanically-verified work traced back to a brief, a
schema, or a checked artifact — and every one of the 12 findings that instead got folded into the
EM's own freehand connective prose (the narration written between dispatches, summarizing or
characterizing what a wave did) landed in that prose only, none of them reaching the dispatched
work itself. 20 findings in, 12 findings nowhere but prose, 0 of those 12 in the mechanically
verified output.

Freehand EM prose written between dispatches is the session's lowest-attention output: it carries
no brief for an author to satisfy, no schema for a reviewer to check against, and no verification
step of its own — it is composed once, read once, and never re-derived. Any finding an EM wants to
actually land, as opposed to merely narrate, needs to go into a brief, a schema field, or a
tracked artifact a later step checks — never left to ride solely in the prose written to describe
the wave.

## Group-EM Fleet Watch Doctrine

A Group-EM fleet watch — a session set to monitor peer sessions across a repo or fleet without
authoring or dispatching on their behalf — has an extensive, load-bearing set of failure modes
from its first live run, distinct enough from single-session dispatch doctrine to need its own
section:

- **The pusher is the hazard, and only the pushed session catches it.** Across one live run the
  watcher was wrong four times, and every one of the four was caught by the pushed session or by a
  guard — never by the watcher itself. A watcher's own confidence in its diagnosis is not a signal
  of correctness.
- **A peer cannot dissolve a gate a skill names for itself, however sound the argument.** A
  watcher does not get to reason its way past a gate that belongs to the peer session it is
  watching, no matter how persuasive the case for skipping it looks from outside.
- **Push only what a session itself named — never invent scope.** A watcher relays or nudges on
  the basis of what the watched session actually said it needed, not on a scope the watcher
  infers or would prefer.
- **A watcher can over-escalate as much as over-push.** Handing the PM an EM-autonomous question
  reads as deference but is abdication — routing a call the watcher had standing to make is not
  caution, it is a dropped decision dressed as one.
- **Relaying a peer's diagnosis as established fact is not corroboration, even from two
  independent sessions, if both read the same misleading source.** Two sessions agreeing is not
  two independent checks when they drew from one shared, wrong instrument.
- **Absence from the live roster establishes an ID is gone, never that an owner is.** A session
  can rotate its sessionId under a stable pid, or hand off via `authoring_session` frontmatter — a
  watcher must ask the artifact for who owns it rather than infer ownership from roster behavior.
- **A watch's errors are amplified by construction.** Being wrong once against a fleet-wide watch
  means being wrong in every repo it touches at once, so route evidence to the affected sessions,
  never conclusions drawn from an instrument that was built for the sending session alone.
- **Search the corpus before constructing state.** Four sessions spent an afternoon re-deriving a
  worse version of an already-registered tripwire, because none of them searched for it first.
- **The watch's only actuator can silently stop working entirely.** `SendMessage`/relay is gated
  on the recipient's own human and can go dark with no signal to the watcher. A watch that cannot
  push must execute blocked work directly rather than queue more messages into a channel that may
  stop delivering.
- **A delivery receipt is not evidence a Claude read the message.** `success: true`, or a status
  change, is only evidence something was accepted — not that the recipient session acted on it.
- **Idle is the resting state of a session, not evidence it is finished.** A fleet decays to idle
  without active monitoring; this is the PM's ruling from thousands of hours of observation, and a
  watcher must not read idle-fleet-wide as "the fleet is done."

**Limits on an assistant subagent working for a Group EM:**

- No assistant-to-foreign-EM dialogue. A subagent's cross-session send goes out under the parent's address, and any reply lands in the parent's conversation.
- The assistant addresses its parent as the literal `"main"`. The resolver refuses a session name.
- The inbox directory is the queue. Do not add a polling file or scratch-directory mailbox, and do not author a second watch loop, poller or bucketing rule beside the engine-owned assembler, because it would drift from the schema-declared bucketing keys.
- Pass the engine-emitted brief verbatim, sharded or not. Retyping it is how a clause is lost.
- The assistant holds no authority: an agent message never counts as approval, a permission grant or a config change.
- Do not overclaim context savings. Only outbound routing, triage and verification are shed; inbound replies from foreign sessions still land in the Group EM's window.
- The Agent Teams teammate-to-teammate `SendMessage` topology is not prior art for subagent-to-spawning-EM messaging.

_Source dated 2026-08-30; only its names were checked against current code._

## Pin the Exact Spec-Backlink String in Executor Briefs

Executors reliably mis-attribute a spec backlink to a salient nearby plan rather than the one they
are actually executing — two `cli.py` executors independently stamped the wrong plan's path
because the brief described the backlink in prose ("cite the plan you're working from") instead of
giving the literal string. **Fix:** include the verbatim line — `Spec backlink: <plan-path>
§<chunk>` — in the dispatch brief itself, so the executor copies it rather than reconstructing it
from context. At review, verify the backlink's plan-ref actually matches the dispatched plan; a
salient-but-wrong nearby plan is the recurring failure shape, not a random typo.

## Executor Briefs That Bundle Author + Run + Iterate-to-Green + Multi-Assertion Cause Compaction-Flail

**Keep executor briefs SINGLE-PURPOSE — the conjunction count in a brief ("do X AND Y AND Z, run
it, and iterate until green") is the split-signal, whatever the individual pieces cost on paper.**
A Sonnet executor given a brief to author a hermetic test doing (a) dry-run asserts AND (b) a
non-vacuous doctor check AND (c) baton-emit AND running setup hermetically AND iterating until
green wrote a correct, passing test in ~10 minutes — then flailed for ~64 more minutes in a
write→run→re-orient→compact loop it could not exit, 5x the 15-minute ceiling.

**Apply:**

- **Split authoring from verification.** An author-only agent writes the test; the EM (or a
  separate dispatch) runs it. Don't hand one executor both "write this" and "run this until it's
  green."
- **Split a multi-assertion test suite into separate files** — disjoint writes parallelize; one
  fat "test everything" remit does not.
- **The EM owns the runtime clock and kills at the 15-minute ceiling** rather than waiting for the
  executor to self-terminate a loop it cannot see it is stuck in.

## First-Wave Scouts Over a Large Source Repo Should Produce a Breadth-First Map, Not a Deep Inventory

When scouting a large repo for opportunistic grabs (reusable primitives, absorption candidates,
inspiration material), the **first** scout should produce a directory-level, ranked "deep-scout
HERE" map — not an exhaustive per-item fit/effort table. A first-wave scout that tries to
deep-inventory every candidate item across a large repo in one pass is itself under-decomposed
(§ Coupling Rules Out Concurrency applies to scouting, not just execution). Dispatch second-wave
deep scouts into the clusters the first wave flagged, rather than sizing the first wave for
exhaustive depth. (PM correction, example-repo: a single deep pass was too big for the source repo's
size.)

## Triage Opportunistic Grabs as Move-and-Wire vs. Spinoff-Candidate vs. Skip — Never Land Speculative Shelf-Stock as Dead Code

When a scout surfaces an opportunistic grab (a reusable primitive, module, or pattern found while
working elsewhere), classify it into exactly one of three dispositions before landing anything:

- **Move-and-wire** — a mechanical lift with a real consumer already in the current workstream;
  land it in-workstream.
- **Spinoff-candidate** — the grab is its own project; surface it for the PM as a `/spinoff`
  candidate rather than landing it here.
- **Skip.**

**Landing an unused primitive "to have it" is dead code, whatever its provenance.** Whether to
shelf-stock a not-yet-consumed grab is a PM YAGNI call, not a default — if the PM says yes, it
becomes a shelf-port spinoff whose brief explicitly bans wiring fake/placeholder consumers just to
justify the land.

## Per-Wave Commit Completeness, and Cross-Chunk Security Seams Invisible to Per-Chunk Tests

Two related failure modes from executing a plan via a background Workflow, both from the same
incident:

**Commit by the chunk's scoped DIRECTORY (or by re-deriving the written-file set from `git
status`), never by a hand-authored path list copied from a dispatch ledger's write-files column.**
That column is the *authoring* contract (what the executor must produce) — not the complete set of
what it actually produces. Executors routinely create tests, helpers, and split-out modules
alongside their named deliverable; a commit step that stages a literal copied path list orphans
those extra files (they surface as untracked only during a later crash-recovery reconcile).
`git add -- <scoped-dir>` or a `git status`-derived file set closes the gap a literal ledger-column
copy leaves open.

**A security invariant spanning a chunk boundary is invisible to per-chunk unit tests — schedule a
whole-surface audit after the last chunk lands, not per-chunk review.** One chunk shipped a
placeholder (`process.cwd()`, commented "replaced by chunk M's `resolveCwd()`") whose actual
wiring was never named in chunk M's own brief — chunk M's brief covered only its own surface, so
the security gate the placeholder was standing in for never got wired, and every per-chunk test
passed because each chunk was green in isolation. **When a chunk brief says "X is replaced by
chunk M," M's brief must explicitly name the wiring hand-off as its own deliverable** — and the
plan must schedule a whole-surface security audit (a dedicated read-only audit agent over the
realized, composed files) after the last chunk lands, since no single chunk's test suite can see a
seam that spans chunk boundaries.

## Resolve concept-phrased chunk specs to files before declaring them disjoint

A file-overlap gate compares file lists. A chunk specified by concept ("update the resolver", "fix
the install docs") has no file list, so the gate passes vacuously. Resolve every chunk to the
concrete paths it will write before running the disjointness check.

## Restate the source decision in an adjudication brief

A precise answer to a mis-framed question is still wrong, and the dispatched persona will not catch
a framing error baked into its prompt. When dispatching an adjudicator or researcher, restate the
decision the work serves, in the source's own terms, and check that the question asked matches it.

## A registry registration is one coherent chunk

Registering a probe, op, or catalog entry often touches ten or more coupled surfaces (module,
catalog, registry, manifest, regenerated text, doc gate, golden tests). Splitting them leaves the
suite red between halves. Dispatch it as one chunk even when over budget, and have the executor
mirror an existing sibling row (grep its id) rather than derive the surface list.

## "Exact analog of Y" copies Y's side effects

An executor told to make X an exact analog of Y copies Y's whole body and cannot tell the pattern
being borrowed from Y's incidental coupling (a sentinel publish, a once-only token). Enumerate in
the brief which parts of Y to mirror and which to leave out.

## A full fast-tier run at the merge point after a multi-executor fix pass

File-disjoint ownership prevents write collisions; it does not bound what a source change breaks.
Tests in unowned files that import or mock the changed source go red where no executor looks. After
a multi-executor pass, run the full fast tier at the merge point, and an executor removing a
"now-unused" symbol greps the whole repo first.

## Briefs for in-place edits carry disk-verified paths

A brief for editing an existing file states its exact path, checked on disk. At verify, scan
`git status` for untracked files where an in-place edit was briefed — an unexpected `??` is a
confabulated duplicate until proven otherwise.

## Collision-deferral needs a named owner

Deferring work for fear of colliding with a concurrent session requires a named owner — a scope
block, an active handoff, a live claim. A dirty file is not one: it is often stale or already
committed elsewhere.

## Filesystem-only executors, serial commits

When N executors move, delete, or create files on disjoint targets, have them perform filesystem
operations only — no git — and stage and commit each chunk serially from the EM. Parallelism is
kept, and shared-index races disappear.

## Crash recovery runs the existing suite for every touched file

A killed executor's partial edit can leave existing tests red while its own new test passes.
Before keep, revert, or fix-forward, run the existing tests that cover every file it touched.

## Pin the parse idiom when executors share a producer's output

When N executors each parse the same producer's stdout, put the exact extraction one-liner in the
shared brief. Otherwise each reinvents it and some get it wrong.

## Invariant overlap makes chunks serial

The file-overlap check misses a test or guard asserting parity or a round trip across the surfaces
two chunks touch: neither half is green alone, so the chunks are serial-coupled even though they
write different files.

## Pin the spec backlink verbatim

Where the codebase uses `Spec backlink:` docstrings, the brief carries the exact backlink line.
Executors otherwise attribute the code to a salient nearby plan.

## Keep executor verification light under the stream watchdog

A no-progress watchdog kills executors in long verification steps; their file edits persist. Keep
per-executor verification short, run heavy verification at the EM merge point, and treat a stall as
"verify on disk", not "redispatch".

## A reviewer's verdict is provisional against an authoritative cross-repo statement

If, mid-execution, the other repo states its own contract in a way that reverses a reviewer's
ownership or root-cause verdict, halt as plan-invalidating, fold the reframe through the integrator,
and re-review at the cross-repo seam.

## Briefs touching a gated path pin the sanctioned bypass

When a chunk works near a blocking guard (a revendor sentinel, a hold file), the brief names the
exact sanctioned route around it and the executor asserts the blocker is present before and after.
The EM confirms the blocker survived. An executor otherwise deletes the blocker to make its step
pass.

## Pre-split large coherence-restoring rewrites

A single executor given a whole transport collapse (remove the server, rewrite dispatch, add an
entrypoint, delete tests) runs out of budget mid-chunk. Split it into removal, rewrite, creation,
and test-deletion dispatches.

## Commit explicit owned paths on a shared branch

On a concurrent branch, hot shared files change between reads. Commit only the explicit paths you
own, never directory globs, and verify the commit against `HEAD` before reporting it.

## Named teammates carry two different agent_id forms

Historical note, 2026-06-30 (harness 2.1.185). A session with two real Agent dispatches reported zero because a named teammate had two agent ids with no literal value in common:

- EM side (PostToolUse:Agent): `<name>@session-<short-sid>`.
- Subagent side (the teammate's own tool hooks): `a<name>-<16hex>`, with the full session uuid in top-level `session_id`.

Hooks that accepted only bare hex ids missed both forms. This affected dispatch counting, the subagent plan-body write block (which failed open) and per-agent touched-file tracking. For unnamed agents both sides saw the same bare hex id.

The join key is the EM-side id, which the subagent side can reconstruct: strip the leading `a` and the trailing `-<16hex>` to get the name, and take the first 8 characters of `session_id`. The design put this in one shared identity resolver rather than a parallel key namespace.

## Named teammates have a different agent-id shape from unnamed subagents

An unnamed dispatch has a bare-hex agent id (`^[a-f0-9]{12,}$`). A named Agent Teams teammate is recorded on the EM side as `<name>@session-<first 8 of session_id>`, while its own hook payload carries `a<name>-<16 hex>`. A hook that accepts only hex silently misses teammates.

- Route every id through `resolve_subagent_identity(agent_id, session_id)`. Bare hex passes through, the teammate shape maps to the canonical id, and anything else returns empty (fail-closed).
- The EM-side writer records the id the harness sends, verbatim. Only the resolver rebuilds it, through `cs_build_canonical_agent_id`; a change of id shape has to reach both.
- If two dispatches collide on one canonical id with different `subagent_type` values, the writer marks the existing row `AMBIGUOUS`, and the plan-body write guard blocks on it as it does for an executor. A suffixed second row would not work, because the resolver can only reconstruct the unsuffixed id.
