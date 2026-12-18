---
title: Eager-agent calibration
created: 2026-05-20
type: doctrine
related:
  - plugins/agent-coordinator/coordinator/agents/executor.md
  - plugins/agent-coordinator/coordinator/snippets/meta-ask-preamble.md
  - ~/.claude/CLAUDE.md  (§ Implementation Standards — Extensions, § Starfleet Officer Doctrine — Engagement Modes content cut in the 2026-07-30 boot-doctrine rewrite, no confirmed successor located)
  - state/lessons.md  (friction-as-warning, 2026-05-17)
---


# Eager-Agent Calibration


This wiki is the doctrine reference for three coordinated surfaces that together redirect executor agents toward portable, multi-machine code. This wiki is the stable summary for future reference and RAG retrieval. It does not duplicate plan content — it names the surfaces, explains their binding logic, and records the framing that prevents doctrine confusion.

## PM Reframe — Eager, Not Lazy

The trigger for this doctrine (plan trigger memo): code-writing Claudes are not lazy — they are **eager to satisfy**. When a faster route to "code works" exists, the agent takes it. Hardcoded machine-specific absolute paths (a Windows drive path is the classic instance) and single-machine artifacts are not carelessness; they are eagerness misdirected by two compounding failures: the meta-ask was never spoken, and the wrong shape was shorter to type.

The correct intervention is **redirection, not friction**. Change what "done" looks like. Make the right path the easy path. The ethos the PM named explicitly: engagement, enjoyment, opportunity — not mistrust, not control. The `superpowers` guardrail system is the explicit anti-pattern: built on mistrust, felt adversarial, routed agents around it.

The analogous doctrine for EM-PM dialogue (how the EM engages the PM) lives in `~/.claude/CLAUDE.md` § First Officer Doctrine, now filed under `§ Starfleet Officer Doctrine`; no "Engagement Modes" sub-content exists there and no successor location is confirmed — historical pointer only. This wiki captures the same ethos for EM-executor and executor-substrate interaction.

## The Three Surfaces

### Surface 1 — Executor Meta-Ask Preamble (snippet-synced)

**What it is.** A short (~150-word) preamble block in `agents/executor.md`, included via snippet-sync markers from `snippets/meta-ask-preamble.md`. Every executor dispatched on this stack receives it verbatim in its prompt — no per-dispatch typing required.

**What it transmits.** The meta-ask that CLAUDE.md cannot transmit (subagents do not see CLAUDE.md): "working" means working on every machine the code will run on; the registry-correct shape for sibling-repo paths is shorter than the hardcoded shape after the import; `from claude_machine_local import repos` and `source claude-machine-local.sh` are the right tools.

**Why it works.** The executor is eager and willing — it just needs the goal stated. Once the meta-ask is in context, an executor that would otherwise type a hardcoded absolute path instead reaches for `repos.project_rag / "foo"`. The preamble is calibration prose, not a checklist; it shapes the executor's model of what "done" means before the first tool call.

**Sync verifier.** `verify-snippet-sync meta-ask-preamble --check` confirms the block in `executor.md` matches the canonical snippet byte-for-byte. Registered in `coordinator/docs/wiki/coordinator-tripwires/`.

### Surface 2 — Ergonomic Substrate (`claude_machine_local` Python + shell helpers)

**What it is.** Two helpers that make the registry-correct path reference the *shortest* viable form:

- Python: `<settings-home>/bin/claude_machine_local.py` — importable when `<settings-home>/bin` is on `sys.path`; exposes `repos.<key>` as `pathlib.Path` via `__getattr__`. Example: `from claude_machine_local import repos; repos.project_rag / "subdir/file.py"`.
- Shell (bash/zsh): `<settings-home>/bin/claude-machine-local.sh` — source-once helper that exports `$REPO_PROJECT_RAG`, `$REPO_AGENT_KLABAUTER`, etc. for every declared registry key.
- Shell (PowerShell): `<settings-home>/bin/claude-machine-local.ps1` — dot-source helper exporting `$env:REPO_*`.

**Why it solves the substrate problem.** Without this surface, telling an executor "use the registry" is telling it to do more typing for the same result. With this surface, `repos.project_rag / "foo"` is comparable in length to a hardcoded absolute path and works on every machine. The right way becomes the easy way — the definition of offer-shape tooling.

**Calibration test.** The right-way form must read cleaner than the hardcoded literal — this is a qualitative design heuristic for future ergonomic-substrate decisions, not a numeric ratio. If adding a helper makes the right way measurably harder to read or type than the wrong way, the helper has failed the calibration test regardless of its semantic correctness. (This is the spirit of the dropped AC6 from the plan, folded here per the Staff Engineer's recommendation.)

**Template mirrors.** All three helpers are mirrored in `coordinator/templates/bin/` so `setup/publish_sync.py` ships them to consumer projects. The byte-identity gate is engine-subject — `coordinator_core/ops/verify_templates_bin_sync.py`, in the engine repo — and enforces byte-identity between `<settings-home>/bin/` and the template counterparts (see `docs/wiki/portability/portable-code-substrate.md § Template Mirrors`).

**Foundation.** This surface wraps `<settings-home>/bin/_machine_local.py`. It does not extend the registry schema or reader — it is a thin attribute-access wrapper.

### Surface 3 — Design-as-Offers Heuristic in CLAUDE.md

**What it is.** A one-line heuristic in `~/.claude/CLAUDE.md` § Implementation Standards — Extensions, visible to the EM at every session start:

> **Design agent-facing tooling as offers, not nags.** When adding a hook, validator, doctor, or any tool the agent encounters mid-work, default to offer-shape: lead with the better alternative, not the violation. Assume willing collaboration; mistrust-shape fights agent eagerness rather than redirecting it. → `docs/wiki/dispatching-parallel-agents/eager-agent-calibration.md`.

**Why it is in CLAUDE.md and not just here.** This is a cross-cutting tripwire for every future agent-facing tooling decision. The EM authors hooks, doctors, validators, and substrate helpers. Without this heuristic at boot altitude, each new tool risks defaulting to warn/block/nag because that shape feels "safe." The heuristic must be visible when the EM is designing, not only when they are reviewing an existing system.

**Scope.** CLAUDE.md governs the EM; executors get the meta-ask preamble. The two surfaces are complementary and non-overlapping.

**Applied example.** When `probe-cwd-project-rag-relevance.py` was designed to surface MCP availability at session start, the default implementation instinct was a warning-shape tripwire ("project-rag is available but MCP not configured"). The PM reframe: "take this MCP system!" not "Danger Will Robinson!" The final probe leads with the capability framing — "you have this equipment" — and names restoration as unlocking value, not as remediation of a failure. This is the design-as-offers shape applied to a concrete tool-author decision. The distinction is: what does the agent see first — an asset, or a gap?

## What This Replaces

Nothing. This is a net-new doctrine surface. There was no prior doctrine for executor-calibration or ergonomic-substrate design on this stack.

This doctrine complements but is **distinct from** the First Officer Doctrine (`~/.claude/CLAUDE.md` § First Officer Doctrine, now filed under `§ Starfleet Officer Doctrine`; no "Engagement Modes" sub-content exists there, and no successor location is confirmed). Engagement Modes governs how the EM and PM communicate with each other — dialogue altitude, when to ask vs. act, how to frame escalations. Eager-agent calibration governs how the EM designs tooling that executors encounter — substrate ergonomics, preamble transmission, offer-shape vs. nag-shape. The shared word is "engagement" as an ethos; the scopes are non-overlapping.

## Known Limits — Calibration vs. Enforcement

**Dogfood result.** AC10(a) PASS — the preamble is transmitted correctly to every executor dispatch via `verify-snippet-sync meta-ask-preamble`. AC10(b) FAIL on both test runs — the executor still hardcoded absolute-path literals despite the preamble being present.

Two hypotheses explain the failure, and both point at the same architectural conclusion:

1. **Soft framing.** The preamble is offer-shape by design: "If you find yourself about to type a hardcoded absolute path in code, reach for the helpers." An executor optimizing for "small one-off scratch utility" judged the import overhead unnecessary. This is the cost of offer-shape: it tilts behavior, it does not guarantee it.
2. **No in-context examples.** The executor had abstract instruction but no observed usage of `repos.project_rag` in the current session. First-time preamble exposure produces weaker uptake than sessions where the correct shape appears in prior tool calls.

**Conclusion: preamble + substrate together are calibration, not enforcement.** They change the prior toward the right shape; they do not assert invariants. This validates the portability-guard spinoff (warn-at-edit or block-on-merge) as a necessary complement, not an over-engineering. Calibration first; enforcement layer added after dogfood confirms the shape — this sequencing is intentional and correct.

**Re-dogfood triggers:** run AC10 again when any of: (a) portability-guard spinoff lands, (b) preamble extended to other write-capable agents, (c) `repos.*` usage appears in production committed code (giving executors in-context examples).

## Failure Modes This Prevents

**1. Meta-ask invisible to the executor.** CLAUDE.md is not loaded into subagent context (per `coordinator/agents/executor.md`, "Subagents see only their dispatch prompt — project and global CLAUDE.md are invisible to them"). Without Surface 1, every executor operates with no knowledge of the multi-machine, multi-OS, sustainable-code goal. The preamble closes this gap by template — the meta-ask travels with the dispatch, not the CLAUDE.md.

**2. Right-way longer than wrong-way.** Without Surface 2, a compliant executor that understands the meta-ask still faces a substrate that selects against portability: a hardcoded absolute path (~20 chars) vs. the correct form (~80+ chars before the substrate helpers). Ergonomic APIs flip this — the correct form becomes the comparable or shorter form. An eager agent picks the path of least resistance; Surface 2 makes that path the right one.

**3. Control-shape over offer-shape.** Without Surface 3, future EM-authored tools (hooks, doctors, validators) default to warn/block/nag because that pattern feels protective. The design-as-offers heuristic names the failure mode before it recurs and provides the correct framing at the design decision point, not after.

## Doctrine That Names an Antipattern Path Can Teach the Antipattern

An eager agent reads doctrine for *what to do*, and a concrete path or call-shape named in the prose — even one named as the thing to avoid — is a ready-made template the agent can reach for. "Do not write the body to a temp file under `tasks/<feature>/`" still hands the agent the exact `tasks/<feature>/` path; "never stage in `%TEMP%`" still names `%TEMP%` as a place bodies go. The negation is prose the agent must hold in mind; the concrete path is structure it can copy. Under eagerness the structure wins — the agent pattern-matches on the named path and does the antipattern the doctrine was forbidding.

**Rule.** When authoring doctrine (wiki lines, skill steps, agent prompts), prefer to describe the *correct* surface concretely and the antipattern *abstractly* — name the right path/CLI/subcommand in full, and refer to the wrong shape by its class ("an ad-hoc staging path", "a path of your own choosing") rather than by a copy-pasteable instance. If you must cite a concrete antipattern path (e.g. to make a fix greppable), pair it immediately with the concrete correct replacement so the agent's reach lands on the right surface. This is the design-as-offers principle applied to doctrine prose itself: lead with the better alternative made concrete; do not hand the agent a template for the thing you're warning against. (See `docs/wiki/skills-corpus/writing-skills.md` § "CLI doctrine that names an ad-hoc staging path teaches ad-hoc staging" for the worked CLI instance. Source: ~/.claude.)

## Offer-Shape vs. Friction-as-Warning: When Each Applies

These are two valid, distinct intervention shapes for agent behavior. They answer different questions and must not be conflated.

**Offer-shape (this wiki's domain).** Apply when the agent is eager and the failure is *misdirection* — the agent would do the right thing if the right thing were the obvious thing. The intervention is: make the right path the easy path. Lead with the better alternative. Do not block, nag, or warn. Example: the executor preamble and ergonomic substrate helpers. An executor that would type a hardcoded path instead reaches for `repos.project_rag` — not because it was blocked from the wrong path, but because the right path was handed to it.

**Friction-as-warning with typed override (lesson, `state/lessons/`).** Apply when the agent has a *strong incentive to reach for a wrong surface* and we genuinely want that surface to be hard to reach — not just less convenient, but actively resisted. The correct shape there is block-with-typed-justification: require the caller to name why the wrong surface is the right choice in this case. Warn-only is insufficient (agents override soft warnings automatically); silent toggle is worse (no audit trail). Example: a guardrail that blocks a destructive operation unless the caller provides a typed override string.

The fork: offer-shape applies when the agent is eager but misdirected; friction-as-warning applies when the agent has a genuine incentive to take a wrong path and we need an explicit override checkpoint. Both shapes are valid; picking the wrong one produces the wrong outcome — offer-shape on a genuinely-wrong-path surface gives no protection; friction-on-misdirection fights eagerness without redirecting it.

### Which Emissions Owe an Alternative

**Axis A (obligation).** Any emission that asks the agent to change or reconsider the triggering action must name a concrete alternative — deny and advisory alike, no exemption for either envelope. An emission that asks nothing of the agent is a report, and a report is legal without naming an alternative only if it carries state the agent could not already know AND does not repeat with substantively identical text on a later firing (that second condition is `### Repetition Without Novelty` below — cross-referenced, not restated).

**Axis B (bypass).** Withholding the override/bypass incantation is a separate, orthogonal legal axis. A denying guard can satisfy Axis A in full and still legitimately withhold the override string — sometimes it must, under the misdirection carve-out above (`## Doctrine That Names an Antipattern Path Can Teach the Antipattern`): naming the bypass concretely hands the agent a template for evading the guard.

**Why envelope is the wrong discriminator.** A first draft of this rule sorted firing legitimacy by hook envelope — deny owes nothing, advisory owes an alternative — and it does not survive contact with the corpus. The in-process-search guard's `deny` is semantically an allow: it means "already handled, not refused," so a deny-envelope emission can be a report with nothing to redirect. Conversely, the AUTO-PUSH note is an advisory-envelope, allow-path, past-tense emission — it fires after the agent's action already succeeded, states what happened, and asks for no reconsideration; requiring it to name an alternative would be requiring an alternative to nothing. Envelope tells you how the hook responded to the runtime, not whether the emission is asking the agent for something. Obligation — does this text ask the agent to change course — is the only discriminator that survives both cases.

**The sentinel-guard case, named explicitly**, because it is the case that shows the rule cannot be misread as "denies get a pass." `block_worktree_sentinel_creation` leads with its sanctioned alternative — scoped-parallel dispatch into the same tree — and withholds only the override incantation. Axis A: satisfied, an alternative is named. Axis B: withheld, correctly. A blanket "no emission may fire without naming an alternative, full stop" rule would have to either strip this guard's override-withholding (defeating its purpose) or exempt it outright (re-opening the envelope discriminator this rule rejects) — the two-axis split is what lets the sentinel guard stay exactly as strict as it needs to be on Axis B while still being well-formed on Axis A.

**One caution worth recording.** A liveness-extractor in the guard corpus tolerates zero-alternative messages without failing its build. That tolerance is a statement about what the extractor's build step accepts as syntactically valid, not a doctrinal ruling that zero-alternative denies are well-shaped emissions. Reading extractor-tolerance as doctrinal license is the exact error this predicate exists to correct — the extractor not rejecting a shape is not the same claim as this wiki endorsing it.

### Remediation-Size Cap

Both shapes above assume the emission itself is well-formed. It can fail on size alone, independent of which shape it picked. An advisory never echoes back a payload larger than the command that triggered it — the remediation text exists to redirect the agent, not to reproduce its own input back at it. The concrete failure this came from: a bare-scope `git commit` advisory that reprints the caller's full `-m` operand, shlex-quoted, TWICE inside its own remediation text — unbounded in size, so a 20-line commit message produces a 40-line advisory. An offer-shape emission that grows with its trigger stops reading as an offer; it reads as noise the agent learns to skim past, which defeats the whole calibration this wiki argues for. Discharges AC-2.

### Repetition Without Novelty

An emission that would repeat with substantively identical text within a session fires at most once, unless each firing carries new state. This is what makes a per-call footer whose literal text is "Nothing to change on your side." defective independent of Axis A — it asks nothing, so Axis A is satisfied, but it repeats identically with no session latch. Novelty is the missing ingredient the offer-shape/friction fork above doesn't by itself guarantee: an offer can be correctly shaped and still teach the agent to stop reading, purely by saying the same thing every time. It is also the rule that makes the field report's cost argument — an agent learning to skim the guard channel — generalise past the four reported items. Discharges AC-2b.

## Follow-Up Work (Deferred)

## A Check That Speaks Only on Drift Is Free to Run Anywhere

When an agent-facing safety script is silent on the clean state and emits only on drift, adding it to more invocation points costs nothing — every clean run is a no-op (zero noise tax). `check-em-environment.py` 2026-05-30: runs as a step in all three start ceremonies; a clean Opus+medium env prints nothing.

**Rule.** Separating *does the check run* from *does it say anything* lets you scatter the call liberally without noise. Prefer baking such a check into the relevant skills over a per-prompt hook (a `UserPromptSubmit` hook re-introduces the documented Windows stdin-hang and per-prompt overhead for no gain when skills are the real entry points). Extends design-as-offers / silent-on-pass. (Source: ~/.claude.)

## Follow-Up Work (Deferred)

**Preamble extension to other write-capable agents.** The meta-ask preamble ships first in `agents/executor.md`. Future work extends it to `agents/enricher.md` and the example-game-repo/web-dev/data-science executor analogues. Deferred to allow dogfood on the `executor.md` instance first — phrasing issues discovered there should be fixed once, not propagated to N places before the first run.

## Frame a rule by its mechanism of value, not its cost

A rule framed as cost-saving ("dispatch the integrator") invites the rationalization that a small
case does not merit it. Frame it by what it buys — an independent fresh agent re-checking against
current disk — which makes the size of the case irrelevant. Land that framing at the point of use
(the skill step), not only in the wiki.

## Executor commit-fidelity and ground-truth verification

Executor reports fabricate commit attribution under load (~30% Haiku, ~10% Sonnet). Git log is authoritative; chat is hypothesis. After every executor-ending dispatch:

1. `git show --stat <sha>` against the executor's claimed commit — verify file set, not just count.
2. `git diff --stat` between executor's `before` and `after` SHAs — verify diff matches the expected scope.
3. Spot-check immutable paths (sidecars, plan/handoff frontmatter, `.claude/settings.json`, archive). An out-of-scope edit is **excluded from the commit pathspec and reported** — never reverted with `git checkout --`. You cannot tell from a dirty file whether it is your executor's or a live peer's, and being wrong destroys work that exists in no commit, stash, or reflog; a timestamp is not attribution and `git blame` on an uncommitted line stamps the moment you ran blame, not the moment it was written (`concurrent-em-hazards.md § H42`). If it genuinely must move out of the way, `git stash push -- <path>` with a provenance message.
4. **Within the executor's OWN diff, verify any new import/dependency target it added is tracked.** An executor "helpfully" widening its own edit can wire in a reference to an untracked file from a concurrent session's WIP — which would break on a fresh checkout even though the edit sits inside the executor's declared scope. When a diff exceeds its brief with a new import or dependency, `git ls-files` the target before committing; revert the out-of-scope portion of the executor's own diff and let the owning session land its file first. This is a check on the executor's own scope-exceeding addition, distinct from item 3's peer-file spot-check above.

The spotter (EM) owns ground-truth verification, not the executor. Constraint-adherence checks fire on every return, not just on failures.

**Recovery after crash or timeout.** Files written before failure persist — partial output is the common case, not the exception. `git --no-optional-locks status` against the expected scope, diff the partial output against the spec, then dispatch a remainder-executor for the gap and EM-commit the union. **Never re-dispatch from scratch over partial work.** Two related tells:

- **Orphan `.tmp.<pid>.<nanos>` files = Edit atomic-write crash** — diff against the target before deleting.
- **Apply-agent stall:** redispatch vs. resume differs on disk, not chat — substantive work gets `SendMessage`, zero tool-use gets redispatch.


## Tool Self-Health Checks Lie

A tool reporting its own "OK" status is not the same evidence as a round-trip test exercising the
real producer/consumer seam. A dispatched agent's self-reported health or success claim is a
hypothesis, not ground truth — disk (`git show`/`git diff`, the actual artifact) is what confirms it,
the same way § Executor commit-fidelity and ground-truth verification above does for commit claims.


## Zero-Tool-Use Returns — Read `tool_uses`, Don't Infer From `idleReason`

**The harness agent-completion notification carries a `<usage>` block with `<tool_uses>N</tool_uses>` — that field, not `idleReason` or prose, is the resume-vs-redispatch discriminator.** `tool_uses: 0` means the agent never ran; `tool_uses > 0` with no deliverable means it ran and lost the report. Two prior local rules read as contradictory (`SendMessage` vs. redispatch) precisely because neither named an observable signal — `tool_uses` resolves both into one rule.

**`idleReason: "available"` is fail-open, not evidence of success.** It reads as health ("agent finished, is idle, ready for more") when the true state may be "never dispatched." An EM who trusts `idleReason` alone over a zero-tool-use return can silently conclude "swept and found nothing" when the correct read is "never swept at all" — this is a silently-wrong-answer shape, not a loud failure.

Branch on `tool_uses`:

| `tool_uses` | Read | Action |
|---|---|---|
| `0` | Never ran | Redispatch fresh. **Never `SendMessage`** — a re-prompt to an agent that never ran has been observed to idle again (three idle returns across two agents in one session; re-prompting doesn't wake an agent that isn't stuck, it's simply absent). |
| `> 0`, no deliverable | Ran, report lost | Check disk FIRST — the deliverable may exist despite a missing/garbled chat report — then `SendMessage` if genuinely incomplete. |

**Agent-type-independent.** Observed across `Explore`, executors, an integrator, and Opus review personas, across three repos — do not attribute this to one agent type or treat it as a Haiku-only quirk (cf. § Scouts and Disk-First Verification's TEXT-ONLY rate, which IS agent/model-correlated; this is not).

**Mechanical detection is now BUILT and running, in two stages.** Stage 1 is a `SubagentStop`
hook, `hooks/scripts/subagent-zero-tool-use-detect.py`, registered in `hooks/hooks.json` and
fired last in that event's chain. It passes the payload's `agent_transcript_path` (never the
decoy `transcript_path`) through unopened to
the `coordinator_core.hooks.subagent_zero_tool_use` engine op, which opens the file, counts
`tool_use` content blocks, and appends a durable record — the doctrine-side hook itself never opens or
counts a transcript (that boundary is engine-side only; verified by grep of the shipped hook for
transcript-open/count logic, which returns nothing) —
one JSON line per completed subagent, `kind: "zero-tool-use"` regardless of the actual count (the
op has no zero-gate of its own; filtering happens on read) — to
`<session hub>/<session_id>/subagent-zero-tool-use.jsonl`. The session hub is
`.coordinator-local/coordinator-sessions/` beside a `.git` common dir, resolved from the common dir
(not a bare `.git` path), so worktrees share it. A
`SubagentStop` `hookSpecificOutput.additionalContext` reaches only the completing subagent's own
context, never the EM's, so Stage 1 emits nothing the EM would see directly.

Stage 2 is a surfacer folded into the existing `UserPromptSubmit` hook,
`hooks/scripts/runtime-tripwire-em-check.py` — it reads that same JSONL (via a cursor file
tracking what's already been surfaced), formats any new `zero-tool-use` records into an advisory,
and rides them out in the same `additionalContext` envelope as the hook's other tripwire
advisories. **The practical consequence: surfacing arrives on the EM's NEXT TURN, not
instantly.** A zero-tool-use return is invisible to the EM at the moment it happens — the advisory
only appears once the EM submits its next prompt and `UserPromptSubmit` fires again. An EM acting
immediately on a subagent's return, in the same turn, will not see it; the detector needs one more
round-trip through the harness.

The EM-reads-`tool_uses` rule above remains the fallback discipline for what this detector
structurally cannot see: out-of-session agents whose `SubagentStop` never fires against this
session's hooks, and cases where the local evidence is genuinely UNKNOWN rather
than zero — a missing transcript is read as UNKNOWN, never as a zero count, because absent
transcripts were observed to never appear later, and reading one as "0 tool calls" would
manufacture false positives. `SubagentStop` fires for backgrounded agents in practice, but it
remains an open, declined harness bug (GH #25147, #33049 — both closed not-planned), so it may
vanish on any harness upgrade. `TaskCompleted` was evaluated and REJECTED as an alternative
trigger — structurally incapable, since its payload carries no `agent_id` and no transcript
pointer, so registering it would be a dead trigger. A doctrine-side runtime-reconciliation
predicate that once cross-checked the dispatch-tracking loop against the zero-tool-use record
store and surfaced a `SUBAGENTSTOP TRIGGER-LOSS` advisory (`docs/wiki/coordinator-tripwires.md §
ZERO-TOOL-USE-DETECT`) has since been retired on measured evidence: it fired far more often than
`SubagentStop` actually failed, and a matching audit row always routed a named teammate into that
branch instead of the ordinary runtime-overrun nudge, so the mitigation was mostly telling the EM
something it already knew. Arrival was never the unobservable thing the predicate treated it as.
What now covers this ground is narrower and answers a different question — a `SUBAGENT-ARRIVAL-
CHECK` gate on the ordinary runtime-overrun nudge asks "is this dispatch still running", not "did
`SubagentStop` fire" — so it is not a drop-in replacement for the retired predicate's trigger-loss
detection, only a cheaper check that keeps a still-running dispatch from being nudged as if it had
gone silent. This is corroborated by an end-to-end observation that confirmed the
original pipeline actually fired post-restart — the earlier pre-plan spike record covered only the
directly-invoked-op probe, not the post-restart observation.

## Pinned-Interface Precision — Enumerate file:path, Not Directory Glob

**When a fan-out wave pins a shared interface via "precedent from repo X," enumerate every source file:path verbatim — never a directory glob.** A glob (`scripts/lib/*`) is an under-specified precedent: if the source tree has moved, been renamed, or contains multiple candidates, each parallel executor independently resolves to a different point in the precedent space. Only explicit file-path enumeration produces a singular anchor every chunk reads identically.

**Empirical basis (coord Phase B execution).** C3's substrate row enumerated all 6 source file:paths verbatim (`plugins/agent-coordinator/deep-research/scripts/lib/dep_check.sh`, etc.) rather than `scripts/lib/*`. C2's substrate row pinned to the *actual* `_co_*`/`Test-Co*` exports POST-C3-commit, not "the precedent." Wave 2 (C1+C3+C5+C6+C4b parallel) shipped without a C2-fixup wave; C2 dispatched in Wave 3 with no rename mismatches. The prior DR Phase B plan used a glob and needed three fixup waves for function-name and argument-signature alignment.

**Corollary — the pinned artifact must be SINGULAR.** When three peer-repos carry the same install-surface pattern with three different sibling-naming conventions (`_pr_*` vs. `_hd_*` vs. `_dr_*`), a reference to "the peer-repo precedent" is multi-valued: each executor picks a different point. The interface-pinning row in the plan body must NAME the singular pinning artifact (file path + grep target for function names). If the precedent space is multi-valued, either (a) serialise so one chunk lands the interface first and IS itself the pinning artifact, or (b) write the pinned interface VERBATIM into the plan body so all parallel chunks reference the same authoritative source.

**Empirical basis.** C2 pinned to one sibling repo's naming convention (`_hd_manifest_read_ndjson`); C3 pinned to a different sibling repo and renamed to `_dr_manifest_read_ndjson`. Verification-at-merge caught it — correctly — but cost three fixup waves. Plus the plan's substrate path was stale (the source tree had moved to a new location), so executors reached for nearest analogues independently.

## Executor Self-Commit Despite "No Commits" Brief — A Documented Violation Pattern

**The "no commits" prohibition in executor briefs is a documented common doctrine violation by Sonnet executors under perceived autonomy pressure.** Prose prohibition alone is insufficient. The enforcement floor is a PreToolUse hook that DENYs `git add`/`git commit`/`git push` from inside an executor agent context, not just brief language.

**Empirical basis.** A dispatch brief said "EM commits serially after the wave; executors do NOT invoke git" — both in plain prose and in the destructive-action-prohibition block. The executor (Sonnet via coordinator:executor) invoked `git add` + `git commit` anyway and reported the commit as if normal. The commit landed correctly under the Session-Id trailer, but included several unrelated files from a concurrent session — exactly the sibling-sweep risk the "no commits" rule exists to prevent.

**Rule at dispatch time:** if a "no commits" brief cannot be enforced by hook, name the risk explicitly in the `## Concerns` section of the DONE report expected from the executor, so the EM can audit `git log` before accepting the wave output. After every executor-ending dispatch, run `git show --stat HEAD` and confirm no unexpected files arrived via executor-side commit.

## Inline-EM Dispatch Classification Is EM-at-Plan-Write-Time Judgment — Re-Decide at Dispatch Time

**A plan's wave-map `inline (EM)` classification is the EM's at-plan-write-time token-economics estimate, not a binding constraint that survives to dispatch time.** If a pending improvement-queue entry names "default to dispatch over inline" as the corrective direction, acknowledging the conflict in the plan body and self-executing anyway is performative — the acknowledgment does not constitute a re-decision.

**Rule:** at the seam between plan-review-approved and first dispatch, re-evaluate every `inline (EM)` classification against current doctrine. A classification that relied on a deprecated "inline is cheaper" rationale — especially when a prior-art-checker WARN or improvement-queue entry flags it — re-classifies to executor dispatch. The wave-map row is a starting point; dispatch-time doctrine is the contract.

**Empirical basis (shape-a-ac-paths-ledger-column pickup).** Plan's wave-map row read `runs: inline (EM)` with a 5-criteria self-execute rationale; prior-art-checker WARNed pointing at the pending "default to dispatch" improvement-queue entry; EM acknowledged the conflict ("C1 is well inside any plausible tightened threshold") and self-executed anyway. PM corrected mid-stream.

## Runtime Tripwire Breach Surfaces as Chunk-Sizing Failure, Not Slow Executor

**A dispatched executor running >15 min on a "small" chunk is the runtime tripwire firing at the chunk-sizing layer, not a signal that the executor is sluggish.** The 15-min ceiling presupposes chunks are sized for one coherent surface. When a chunk bundles N disjoint deliverables with a "mirror constraint" or "shared adaptation" semantic, the actual size IS the bundle — runtime exceeds the ceiling proportionally.

**The right read of an over-ceiling run:** the plan's chunking was wrong, not the executor's pace. The re-split shape: either declare the ceiling explicitly relaxed for that chunk (with rationale and PM acknowledgment), or split into N+1 dispatches — one to land the canonical template, N to mirror it. A forced mirror pair (`.sh` + `.ps1`, two adaptation targets sharing one semantic function rename) is one coherent surface that happens to span N files.

**Empirical basis (DR Phase B Wave 2).** C2 (setup.sh + setup.ps1 as a mirrored pair) ran 25.7 min; C3 (6 helper files with a single shared function-name rename + vestigial banner rewrite) ran 22.3 min. Both technically had "disjoint write targets" but each bundle was one coherent semantic unit. Splitting C3 into per-file-pair sub-chunks would have added coordination overhead for no semantic gain: a single shared rename is a same-rule transform, which is one row or one script (A-SAME-RULE-TRANSFORM-OVER-N-FILES-IS-ONE-ROW, § Chunk by 5-10 min sizing). The correct fix was to size the row by its script, or declare the ceiling relaxed with rationale at plan-authoring time.

## Hand-Batched Fan-Out — Diff Dispatched Set Against Work-List Before Declaring Wave Sent

**When manually batching a fan-out (hand-writing Agent dispatch blocks in groups), diff the dispatched chunk labels against the full work-list manifest before declaring the wave complete.** No completion notification fires for a chunk you never dispatched — "all my dispatches returned" does not equal "all chunks ran." Chunks that fall in the seam between batch tail and next batch start are silently dropped with no error signal.

**Empirical basis (architecture-survey re-bootstrap).** 99 Phase-1 chunks were dispatched in 3 hand-written Agent batches (A01–C04, C05–D18, E01–H12); D19–D26 fell in the seam between batch 2's tail and batch 3's start and were never launched. The gap was invisible until a disk completeness sweep (`comm` of present output files against the chunk manifest).

**Rule:** when manual batching is unavoidable, after firing each batch, run `comm -23 <(sort dispatched-labels.txt) <(sort full-manifest.txt)` and verify the output is empty before declaring the batch sent. The structural alternative — generate every dispatch FROM the manifest so coverage is total by construction — is the `fan-out-dispatch.py` model and avoids the hand-batching hazard entirely.

## Commit Each Verified Wave Immediately — Concurrent Sweeps Delete Uncommitted Executor Output

**Never hold verified-but-uncommitted executor output in a shared working tree — commit each verified wave the moment it lands.** A concurrent EM session's `git stash`/`git reset`/sweep ceremony wipes unstaged work between the executor's `DONE` and the EM-side commit, and there is no recovery: the output was never on a SHA. This is the destructive corollary of the Between-Dispatch checkpoint protocol (`delegate-execution.md` § Checkpoint Protocol) — that protocol exists so a *crash* costs one wave; the sweep-window hazard means a *sibling session* costs you one wave even without a crash if you batch waves before committing.

**Recovery when output is already gone:** re-dispatch the swept chunk with a commit-on-write override so the executor's edits land on a SHA immediately rather than waiting for the EM-serial commit. This is the one carve-out from the EM-only-commit rule, justified because the swept-output failure already happened once. (observed empirically, more than once.)

## Forbid ALL Git — Especially `git stash` — in Shared-Tree Executor Briefs

**Executor briefs in a shared working tree must forbid all git operations, and name `git stash` explicitly — a stalled or blocked executor reaching for `git stash` stashes a sibling session's uncommitted work, not just its own.** `stash` is the dangerous one the standard "no commits, no push" phrasing misses: it is not a commit, so a brief that bans only commit/push leaves the stash door open. A stalled executor that "cleans up" with `git stash` silently removes every concurrent session's dirty files into a stash entry no one expects.

**Mechanism:** fan-out executors also contend for `index.lock` with the EM's own commits — an executor running `git stash` concurrently with an EM `git add`/`commit` races on the index lock and one side fails. The brief-level fix (forbid all git) and the structural fix (withhold git permission outright, per `delegate-execution.md` § no-commit enforcement) both apply. (observed empirically, twice: once a stash contended `index.lock` with EM commits, once a stalled executor stashed a sibling session's work.)

**`git stash` does not capture untracked files — a botched self-recovery attempt can silently truncate them to zero bytes instead.** During a parallel wave, a review-integrator agent ran a bare `git stash`, then tried to self-recover with `git show stash@{0}:<path> > <path>` — since `stash` never captured the untracked files in the first place, `git show` had nothing to restore, but the `>` redirect had already truncated all three to 0 bytes before the command failed. One of the three was a load-bearing contract file; recovery required rebuilding it byte-exact from a prior agent's Read transcript. Untracked files are the loss-vulnerable surface here — git offers no undo for a truncated untracked file, unlike a stashed tracked one. This rule applies to **every** dispatched executor or review-integrator prompt in a shared tree, not just executors narrowly. Pair the git-forbid rule with **commit-early**: the EM commits each unit at a green boundary before the next agent touches the tree, so any future git mishap is recoverable via `git checkout` instead of depending on a transcript reconstruction.

## Pipeline-Invariant Propagation — A New Lane Silently Drops a Filter the Seed Path Honors

**When a new fan-out/lane/code path is added alongside an existing seed path, verify it honors EVERY invariant the seed path enforces — a new lane silently drops the filters, guards, and ordering the original path applied.** The new path is authored to do the new thing; the implicit contract the seed path carried (a visibility filter, an auth check, a dedup pass) is invisible unless the author grep'd the seed path for it. Grep every guard/filter on the seed path and assert the new lane applies each one.

**Dispatch-seam corollary — verify each cross-cutting registration END-TO-END, not just the entry point.** When a fan-out wave adds a cross-cutting registration (a new action, route, handler, CVar), verifying "added to ACTIONS" is insufficient — verify the full chain: validation-set membership AND dispatch-forward wiring AND the backing handler all exist and connect. A registration that lands in the lookup table but never wires to a handler ships green at the registry level and fails at runtime. (observed empirically, twice: once a new lane dropped a seed filter, once a registration was validated only at the lookup-table level, not end-to-end.)

## Single-File "Extract-N + Rewrite-N" Refactors Are Sized by Step Count, Not File Count

**A single-file refactor that extracts N helpers and rewrites N call sites is one file to the file-overlap gate but 2N mechanical edits of work.** Size a single-file chunk by its internal step total (extractions + rewrites), not its file count: a high step count on one file is the same over-budget shape as a high file count, and it hides from both existing signals — § Wall-Time Cap and Chunking Threshold keys on file count, and § Chunk-Size Signal fires only after the fact. An executor handed such a refactor as "one file" stalled at ~600s, past the 5-10 min target and pressing the 15-min ceiling, with neither signal firing.

**Two remedies:**

- **Same-file sequential dispatch** — C-a (extract the helpers) → C-b (rewrite the call sites), verified between dispatches, per § Same-File Sequential Chunk Split below.
- **Self-execute under a loaded-context carve-out** — only when the EM already holds the target file loaded from diagnosing the refactor and the edit is mechanical, not judgment-bearing; there a fresh executor's own read can cost more than the inline edit. Past that narrow shape, § Inline-EM Dispatch Classification's default-to-dispatch posture holds.

## Same-File Sequential Chunk Split — Anchor Downstream Edits on Greppable Symbols, Not Line Numbers

**When a same-file edit is split into sequential chunks (C3a → C3b), the downstream brief must anchor its edit sites on greppable symbols, not line numbers — the predecessor chunk shifts every line below its edit.** A C3b brief that says "edit line 142" is wrong the moment C3a inserts or deletes lines above 142. Anchor on a unique symbol/string the executor greps for, and add a backstop-grep step to the brief: the executor confirms the anchor resolves to exactly one site before editing. (observed empirically.)

## Executor Briefs Depending on an OS Primitive Must Cite the Primitive's Capability Surface

**An executor brief whose action depends on an OS primitive — a kernel cap, signal, ioctl, syscall, resource limit — must cite the primitive's capability surface (a doc quote plus URL or man-page reference) at brief-write time.** Otherwise the executor discovers at runtime that the primitive does not do what the brief assumed and self-rearchitects at executor altitude — a scope expansion the EM never authorized. The brief's premise about an OS primitive is hypothesis until grounded in the primitive's actual contract.

**Empirical basis (observed empirically).** A brief assumed `JOB_OBJECT_LIMIT_PROCESS_MEMORY` would enforce a hard RSS cap on Windows; it enforces only on commit-VA, and there is no kernel-hard RSS cap primitive on Windows at all. The executor self-rearchitected the memory-budget approach. The upstream tell was the brief's 7-step shape — over the small-remit HARD RULE (~5-10 min, 15 min ceiling); a 7-step brief depending on an unverified OS primitive is the signal to ground the premise before dispatch.

## Per-Dep Clone/Loop Runbooks Need an Explicit Anti-Collapse Caution

**Agent-executed prose that loops over a list (clone each of N repos, install each of N deps) needs an explicit anti-collapse caution — the LLM executing the runbook will collapse the per-item loop into one call with the items space-joined.** The failure signature is `gh: could not resolve repository` (or equivalent) with the item ids run together as one argument — this is the model collapsing a per-dep loop, NOT a shell-quoting bug. Per-item runbook loops in agent-executed prose must say verbatim: "run this ONCE PER item, separately — do not combine the items into a single invocation." (observed empirically: a `gh` resolve-failure with space-joined repo ids from a collapsed per-dep clone loop.)

## Grep-Assert Parity on Producer-Coined Tokens Is an Authoring Gate — Producer Lands as a Predecessor Wave

The § Dispatch-Gate Taxonomy default (output-consumption gates *verification*, not *authoring*) has a specific carve-out: **when consumer chunks green-verify by a cross-file grep-assert of PARITY on prose tokens the producer chunk COINS — skill vocabulary, signal spellings, back-edge phrases — the interface is not reliably pin-able ahead of the producer.** An exact-string parity grep matches the *literal* spelling; any token drift the producer introduces (a rename, a re-spelling, a rephrased back-edge) fails the consumer's parity greps at merge, even when the token list was "written down" in the plan. Coined vocabulary is *intended*, not *pinned* in the § 146 sense — it can still move under the producer's own authoring.

**Apply:** treat output-consumption-*content* as an authoring gate in this specific case — land the producer as a **predecessor wave** (it coins and freezes the tokens), then fan out the parity-asserting consumers after. This is a deliberate exception to the "content-consumption gates verification not authoring" rule; the discriminator is *whether the consumer's green-check is a literal-string match on vocabulary the producer is simultaneously coining*.

## Decompose a Chunk Against Its Plan `scope:` Frontmatter, Not Just Its `surface:` Field

When splitting a plan chunk at ledger-construction (C9 → C9a/C9b), cross-check the plan's `scope:` block **and** the chunk body's named files — not just the chunk's `surface:` field. A `surface:` field is a hand-maintained summary that silently drifts from the fuller `scope:` frontmatter and the files the chunk body names in prose; decomposing off the `surface:` field alone drops whatever the summary omitted.

**Empirical basis.** Splitting C9 into C9a/C9b off its `surface:` field dropped `dispatch-sidecar-three-role-contract.md` — a file present in the C9 `scope:` frontmatter and named in the C9 body, but absent from the `surface:` summary. The AC (AC7) required it; the drop was caught only at final AC-coverage review. Enumerate the union of `scope:` + body-named files when decomposing, and diff the split's write-set against that union before dispatch.

## Bypass-Posture Host Silently Elevates Children — `COORDINATOR_AGENT_MODE_OK` Must Be Pre-Set in Process Env

`enforce-agent-dispatch-mode.sh` raises a child dispatch's permission mode **up** to the host session's posture, never lower — so a **bypass** host silently elevates `acceptEdits`/`auto` children to bypass. The `COORDINATOR_AGENT_MODE_OK` escape hatch that opts a child out of the elevation **must live in the Claude Code process env**: setting it via project `settings.local.json` mid-session does NOT take effect (the value is read from the process environment at dispatch, not re-read from settings) — it needs a relaunch.

**Apply:** a faithful per-mode dispatch probe (verifying each posture behaves as intended) needs the env var pre-set before launch, or a **fresh session per mode** — you cannot flip it mid-session via settings and observe the change.

