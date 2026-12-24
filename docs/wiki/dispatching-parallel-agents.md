---
title: Dispatching parallel agents
created: 2026-05-06
type: doctrine
related:
  - global-doctrine/CLAUDE.md
  - coordinator/snippets/em-operating-doctrine.md
  - docs/wiki/dispatching-parallel-agents/delegate-execution.md
  - plugins/agent-coordinator/coordinator/commands/mise-en-place.md
---

# Dispatching Parallel Agents

## Overview

When you have multiple unrelated failures (distinct test files, subsystems, or bugs), sequential investigation wastes time; independent domains run in parallel.

**Core principle:** Dispatch one agent per independent problem domain to work concurrently.

## Concurrency Budget

**No fixed numeric cap.** There is no cross-session accounting and no flat wave-size limit. **Est-min at ceiling is a re-split signal:** any ledger row showing `est-min ≥ 12` must be split before dispatch — at-ceiling estimates always run over.

 Each EM session reasons only about its own dispatches; the human governs aggregate device load organically across open windows.

**Two surviving hard rules:**

**(a) Ramp, don't pre-batch.** This is the expected scaling path, not a timidity gate. Launch a pilot wave, observe *this session's own* responsiveness, and expand until the EM sees its own degradation signal. Pre-scheduling the full batch bypasses the feedback loop that makes ramp-up safe. The pilot→expand shape is the governance mechanism.

**(b) Count your own fanout.** A dispatched agent spawns nothing — it has no `Agent` tool, so every agent in a manual wave counts at face value, and orchestrator-shaped work (architecture-survey, bug-sweep, deep research) fans out from the top-level session or not at all (`A-SKILL-PHASE-NAMES-ITS-ACTOR`). What still multiplies is the top-level session's own wave count across concurrent pipelines — count every wave you have in flight, not just the one you are launching.

**The `min(16, cpu_cores - 2)` cap is real but scoped to Workflow scripts only.** It is platform-enforced by the Workflow runtime on `agent()` calls inside a Workflow script, per the Workflow tool contract. It does NOT apply to the manual fan-out path (`fan-out-dispatch.py` / Agent-tool). The manual path has **no automatic structural backstop on concurrency** now that the numeric cap-breach HARD STOP was removed — rules (a) and (b) plus the cores-scaled NOTE below are the guards, by design (PM-affirmed). (This is distinct from the chunk-shape suitability HARD STOP at § Executing a Fan-Out Wave → Step 0.5, which is about *what* a chunk contains, not *how many* agents run.) Do NOT let the Workflow cap appear to cover a path it does not.

Web-tool research fan-out carries no ceiling of its own beneath the Workflow cap. A uniform `429 "Server is temporarily limiting requests (not your usage limit)"` across a fan-out is a server-side throttle, not a platform gate: lower the concurrency before any re-fire (`coordinator/docs/wiki/coordinator-tripwires/` § RE-FIRE-INTO-THROTTLE). Drive research through the pipeline routes (`emit-dispatch-workflow --pipeline`), never a hand-authored harness.

**Maximize utilization; memory is the real ceiling, not cores.** Because we optimize for speed, the target is to **maximize** hardware utilization without degrading the machine — not to stay under some agent count. Core count is not a cap: a CPU time-slices far more than `cores` concurrent tasks, so past `~n` agents you do not stop, you begin paying a scheduling-contention tax (returns taper, they don't cliff). CPU and GPU parallelize gracefully under that tax; the dimension that actually degrades the machine is **memory commit (RAM and VRAM)**. So memory is what admission is measured on: fill the box up to it, and queue only for a named, measured conflict. A CPU held at 100% is never a reason to queue; it is a sign to find the tree causing it and cap that tree's threads. The cores-scaled threshold below is a first-cut proxy for "where parallel returns start tapering"; its higher-value successor — a memory-commit-aware signal — now ships as the engine repo's `coordinator/bin/probe-memory-headroom.py` (cross-platform best-effort RAM/VRAM read), wired into `fan-out-dispatch.py` as the "headroom tight" NOTE below.

**Large-wave NOTE (a speed-taper advisory, not a gate).** When a wave reaches the machine-local `fan_out.large_wave_threshold` (set once at `coordinator:install` as `3 × logical_cores`, overridable via `LARGE_WAVE_THRESHOLD` env var, fallback `16` pre-setup), `fan-out-dispatch.py` emits a soft NOTE recommending the pilot→expand ramp and reminding the EM to count orchestrator fanout. **The threshold is an advisory, not a cap** — it marks where parallel returns *may start tapering* (per the principle above), a prompt to watch throughput (and memory), not a ceiling to stop at. On the manual fan-out path — which has no automatic structural backstop — this NOTE is the sole hardware-legible signal the EM gets; framed as an offer-shaped nudge (design-as-offers — lead with the alternative, don't just flag the violation), never a HARD STOP demanding PM authorisation. The **only** HARD GATE in the fan-out path is the file-overlap collision (§ EM File-Overlap Pre-Dispatch Pass) — a real correctness gate unrelated to concurrency.

**Headroom-tight NOTE (the memory-commit-aware successor signal).** Alongside the cores-proxy NOTE, `fan-out-dispatch.py` runs `probe-memory-headroom.py` and emits a *distinct* soft NOTE — phrased "memory headroom is tight", never "large wave" — whenever free RAM or free VRAM is below a floor (`fan_out.min_ram_headroom_mb` / `fan_out.min_vram_headroom_mb`, env-overridable via `FAN_OUT_MIN_{RAM,VRAM}_HEADROOM_MB`; defaults 4096 / 2048 MB). This is the higher-value signal because it fires on what *actually* degrades the machine — a loaded machine trips it regardless of wave size, so a 2-agent wave on a memory-starved box gets the nudge a core-count proxy would miss.

*Why no setup-time capture for the floor keys (unlike `large_wave_threshold`):* the cores threshold is `3 × logical_cores`, so it must be machine-derived at `coordinator:install`. The memory floors are *absolute* safety margins — a healthy machine should keep ~4 GB RAM / ~2 GB VRAM free no matter how big it is — so a hardcoded universal default is correct and a per-machine capture helper would be ceremony. Operators tune via the env vars or a one-line `machine-local set` only if their workload's per-agent footprint differs. When the cores-proxy NOTE fires, it now also appends the live headroom readout. The probe degrades gracefully: an unsupported platform or absent GPU yields `unknown` and the path falls back to the cores proxy alone. VRAM is NVIDIA-only (`nvidia-smi`); the two NOTE phrasings are kept disjoint by design so the cores-proxy regression net stays valid on a tight CI runner.

**Establish the dispatch shape before calling a fan-out number host-bound.** Two numbers on different dispatch paths do not measure the same thing:

- A batch size handed to one in-session `Workflow({...})` script (plan-blitz takes at most 8 batons per fire) is not by itself a count of concurrent processes.
- The detached-fire path has its own optional cross-process cap, the engine's `concurrency_cap` parameter to `workflow.fire`. It is unset by default; when a caller sets it, a fire at or above it refuses with `ConcurrencyCapExceededError`.

When classifying a concurrency rule, a text-class rule names peers but computes no wrong number. A threshold-class rule is a number calibrated against a large host's headroom that is wrong on a small one. The plane that owns a number (DoE or engine) does not determine its class, and an engine-plane threshold is filed and memoed to its owner, not fixed from this repo.

_Source dated 2026-09-07; only its names were checked against current code._

## Anti-Pattern: Dedicated Mechanical-Merge Slots

**Do not allocate a team slot to an agent whose only job is dedup/concat/reformat.** Mechanical merge does not justify a team slot.

When an agent's entire brief is "take these N specialist outputs and combine them," fold that work into the producers (via adversarial peer alignment) or the consumer (the one with judgment — e.g., the Opus synthesizer or the EM directly). A team slot must justify itself with judgment work, not bookkeeping.

**Empirical basis:** In one measured pipeline run, the dedicated consolidator added 4+ minutes wall-clock and was beaten to completion by the downstream sweep that read raw specialist outputs directly.

If you find yourself writing a specialist brief that includes "then consolidate the outputs," stop and ask: does that consolidation require judgment (edge-case resolution, contradiction reconciliation, cross-domain synthesis)? If yes, give it to the consumer-with-judgment. If no, eliminate the role.

## Background by Default

**Any autonomous agent expected to run >2 minutes must run backgrounded.** The EM gets notified on completion and processes results then — it doesn't need to block watching agent output scroll by.

**Mechanism is harness-dependent — and the `run_in_background` param's presence has flip-flopped across builds, so pass it explicitly.** It was absent in the 2.1.176 fork/async-by-default window (dispatches returned a poll handle immediately; nothing to pass) and **re-exposed in 2.1.178**. Don't rely on an implicit default: where the `Agent` tool exposes `run_in_background`, pass `run_in_background: true`. The foreground-dispatch deny hook (`enforce-agent-dispatch-mode.py` Concern G) handles the flip-flop by **learning the build's capability per session**: it always denies a present-and-`false` value; it denies an absent key once any dispatch this session has carried the param (proving the build exposes it — recorded at `.git/coordinator-sessions/<sid>/.harness-bg-capable`); and it passes an absent key only in an uncalibrated session, so a genuinely param-less build is never bricked. Either way the EM gets the same non-blocking, notify-on-completion behaviour described below.

This applies to:

- Enricher agents (10-15 min each)
- Executor agents (5-15 min each)
- Research scouts and verifiers (Haiku/Sonnet phases within pipelines)
- Code health reviewers

**Exceptions** (keep foreground):

- Agents whose results you need *immediately* to make the next decision (e.g., a quick Haiku lookup before choosing an approach)
- Agents in a strictly sequential pipeline where the next dispatch depends on the previous result AND you have no other work to do while waiting
- Cheap, bounded agent types named in `SYNC_RETURN_TYPES` (`_foreground_dispatch_strip.py`) — the commit agent and the single-pass checkers. The foreground gate honours an explicit foreground dispatch for these and returns `None` (no reroute, no notice) rather than backgrounding them. `A-BOUNDED-AGENT-REROUTED-TO-BACKGROUND-COSTS-A-TURN`.

When dispatching N independent agents in background, you'll be notified as each completes. Process results as they arrive — don't wait for all N before starting.

**Pass a bare command to `run_in_background` — no `nohup`, no trailing `&`.** `run_in_background: true` already detaches the process and hands the EM a poll handle. Wrapping the command in `nohup … &` double-detaches it: the harness loses the handle to the now-orphaned worker, so the EM can neither poll its status nor reap it on completion. The orphan keeps running with no completion signal. The background flag IS the detach mechanism; adding shell-level backgrounding on top severs the only channel the EM has back to the process. (observed empirically.)

**A worker's own backgrounded command (`Bash run_in_background` inside a subagent's turn) is killed by the harness after 60 minutes by default — distinct from the EM's dispatch-sizing budget below.** Raise it via `CLAUDE_SUBAGENT_BG_SHELL_MAX_MS` (ms). Not the EM's own backgrounded commands, nor an `Agent run_in_background` worker — those sit under a separate 30-minute idle-pressure reap, not this one. A long build/test killed at 60 min is lost and reads identically to work still running (killed-vs-finished signalling is undocumented, not confirmed absent).  Before harness v2.1.218 neither reap covered a Ctrl+B-backgrounded command at all — older OSS installs have no ceiling here.

## When to Use

```dot
digraph when_to_use {
    "Multiple failures?" [shape=diamond];
    "Are they independent?" [shape=diamond];
    "Single agent investigates all" [shape=box];
    "One agent per problem domain" [shape=box];
    "Can they work in parallel?" [shape=diamond];
    "Sequential agents" [shape=box];
    "Parallel dispatch" [shape=box];

    "Multiple failures?" -> "Are they independent?" [label="yes"];
    "Are they independent?" -> "Single agent investigates all" [label="no - related"];
    "Are they independent?" -> "Can they work in parallel?" [label="yes"];
    "Can they work in parallel?" -> "Parallel dispatch" [label="yes"];
    "Can they work in parallel?" -> "Sequential agents" [label="no - shared state"];
}
```

**Use when:**

- 3+ test files failing with different root causes
- Multiple subsystems broken independently
- Each problem can be understood without context from others
- No shared state between investigations
- Mechanical drift cleanup across many single-file edits — narrow per-file briefs run ~5x faster than serial.
- Surgical follow-ups to a novel cluster — full ceremony on the novel item, direct dispatch on the rest with explicit file-scope partitioning.

**Don't use when:**

- Failures are related (fix one might fix others)
- Need to understand full system state
- Agents would interfere with each other

## EM File-Overlap Pre-Dispatch Pass

Plans that claim "fully independent files" are **hypothesis, not ground truth** — the executor brief is the EM's contract, and the EM owns the overlap audit. Before fanning out N parallel executors:

1. **List every file each task will touch** (read the per-task scope explicitly, don't infer from task titles). **Resolve concept-named scopes to actual files before the intersection.** A chunk brief that names a *concept* — "the producers' ledger-write path", "the shared install surface" — instead of concrete paths hides its true write-set: "the producers' ledger-write path" may expand to three producer files, one of which a peer chunk also edits. Grep the concept to its actual file list *first*; a collision read as disjoint because one side named a concept and the other named a file is a real write-overlap that merged cleanly only by luck (observed empirically: one chunk edited all three structural producers via a concept-named "ledger-write path" concurrently with chunks editing two of those same files — the Edits happened to land in different regions, but that was luck-adjacent, not a cleared overlap). **Gate on the chunk's full write-set, not its headline surface** — a chunk labeled "independent" by its main deliverable can still edit a shared cross-platform installer (`.sh`/`.ps1`) as an incidental part of its scope; if that installer is also written by a peer chunk, the two must serialize even though neither chunk's *name* mentions the other's surface.
2. **Compute the intersection across pairs.** Any file touched by ≥2 tasks is an overlap — fold those tasks into one executor or sequence them.
3. **Re-derive parallelism from stub footprints, not README dispatch graphs.** A plan's high-level dispatch diagram describes intended seams, not actual file mutations. The stubs are the contract; the diagram is hypothesis. When the two disagree, the stub footprints win — re-derive the wave map from the actual touched-file sets each stub will produce.

The failure mode this prevents: two parallel executors silently overwriting each other's edits on a "theoretically non-conflicting" shared file (different sections, different functions — still the same file, still a clobber under concurrent fan-out).

## Dispatch-Gate Taxonomy — Narrative Causality Is Not a Gate

The opposite failure of the file-overlap pass: over-sequencing parallel-safe work because the *narrative* of the plan implies an order. A plan with the structure "Chunk 1 explains the root cause; Chunks 2-8 fix the downstream symptoms" tempts the EM to gate Chunks 2-8 on Chunk 1's completion. The plan's narrative is hypothesis about *causation*, not contract about *dispatch order*.

**The only true dispatch gates between parallel-wave executors are:**

1. **File-write overlap.** Two executors *editing* the same path. (Covered by § EM File-Overlap Pre-Dispatch Pass above. Only writes gate — reads never do; see § Read-Overlap Is NOT Write-Overlap below.)
2. **Output-consumption.** Executor B reads a file Executor A writes. (Covered by `coordinator/docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md`: "Dispatch-brief task ordering must be explicit when later tasks reference earlier outputs.")
3. **Contract-change dependency.** Executor A bumps a schema, helper signature, or shared API that downstream executors will misread if dispatched before A lands. Promote shared-API work to a predecessor wave (see § Shared-API Gap in Parallel Waves below).

   **Contract-format changes ripple beyond the import graph — grep producer mocks, not just symbol importers.** When the changed contract is a *serialization format* (CSV column order, JSON envelope shape, wire protocol) rather than a callable signature, the consumers that break are not only the modules that `import` the producer — they include every test that hand-rolls a *mock* of the producer's output (fixture files, inline string literals, `responses`/`nock` stubs). These mocks live outside the symbol-reference graph, so an importer-only impact scan misses them and the format change ships green until the mock-backed test runs against the new shape. The contract-change gate's impact enumeration must grep for the *format markers* (column headers, JSON keys, the literal delimiter) across test/fixture dirs, not just `grep` the producer symbol. (claude-central.)

### Read-Overlap Is NOT Write-Overlap

Gate 1 is *write* overlap: two executors *editing* the same path. Two — or seven — executors that all *read* a common source module and *write* to entirely disjoint targets have zero write-overlap and parallelize freely. The same holds for a shared *import interface*: when N new modules all import a *pinned* contract (a signature/schema written down per § Author vs. verify), importing it is a read, not a write, and does not serialize their authoring. **The recurring misclassification:** a plan justifies "one executor, N modules, file-overlap blocks parallelism" when the only thing shared is a read-only source plus a pinned import — that is read-overlap dressed as write-overlap, and the correct shape is an N-way fan-out, not one fat executor. The discriminating question is never "do these chunks touch a common file?" but "do these chunks *write* a common file?" — only the second is a gate.

**Empirical motivation (claude-central).** A plan handed one executor 7 new modules sharing only a read-only `semantic.py` and an inventory-pinned import interface; the "file-overlap → serial" framing was accepted without challenge until the PM flagged it. The fix added a per-chunk fan-out-suitability gate at both plan-authoring time (`skills/plan/SKILL.md` Branch C) and fan-out-dispatch time (§ Executing a Fan-Out Wave → Step 0.5, below), plus a mechanical fat-chunk NOTE in `fan-out-dispatch.py`.

**Author vs. verify — output-consumption and contract-change gate *verification*, not *authoring*.**

Gates 2 and 3 are routinely over-applied as hard serial gates on the *whole* of B. They are not. "Does B depend on A" hides two different questions:

- *Can B be authored before A lands?* — **Yes, if the interface is pinned** (a written contract both A and B read: a function signature, a schema, an envelope shape — recorded in the plan or a stub, stable for the wave).
- *Can B be verified green before A lands?* — **No.** B's tests can't pass until A's real surface exists on disk.

So gates 2 and 3 do not force serial *execution* — they force serial *verification*. The aggressive shape they unlock: pin the interface as a written contract, fan out A *and* its consumers concurrently, and **concentrate verification at the merge point** after the wave lands. (Gate 1, file-write overlap, is the only *unconditional* serial gate — pinning an interface doesn't let two agents write the same file.)

**Name BOTH the producer surface AND the verifier surface when writing a ledger output-consumption row.** An output-consumption gate row describes two independent facts: (1) the producer surface that is pinnable, and (2) the surface the verifier actually reads. They are not always the same. If the verifier reads a *derived* or *secondary* surface (e.g. a TS tool-def file that reflects a C++ producer, a generated schema file, a compiled doc artifact), pinning the producer interface says nothing about whether the verifier can pass — the verifier can be blocked by the derived surface even when the producer is correctly pinned. A ledger row with `gate-kind: output-consumption-content (interface pinnable)` must also carry `verifier-reads: <surface>`. If `verifier-reads` is a different file than the pinned interface, the downgrade to parallel-with-verify-at-merge is only safe for *authoring*, not *verification* — the gate is real at the verification step. (observed empirically.)

**The guard — the interface must be *pinned*, not merely *intended*.** Parallel-authoring B against an interface still in flux produces churn: A changes the signature, B's authored-against-the-old-shape work is now wrong. *Pinned* means the full signature is written down — name, parameter types and names, return shape, and the error/empty contract — at a precision a consumer author could code against **without asking the producer author a question.** A prose sketch ("adds a helper that takes a kwarg") is NOT pinned; a stub carrying the actual signature and docstring IS. **The test:** could you hand the interface artifact *alone* (not the producer's chunk) to the consumer executor and expect green-on-real-surface authoring? If no, it's *intended*, not *pinned* — gates 2/3 are real serial gates; fall back to the predecessor-wave shape.

**Default vs. fallback — this narrows gates 2/3, it doesn't dissolve them.** The default is **concurrent-with-pinned-interface, verify-at-merge**: pin the shared interface as a written contract, fan out the producer and all consumers in one wave, and concentrate verification at the merge point. At agent speed with cheap reverts, the serialization a predecessor wave costs at *every* dispatch outweighs the occasional merge-point mismatch it would have isolated — so reach for the concurrent shape first. **Fall back to the predecessor wave** — land the shared surface (`C0`), verify it, *then* fan out self-verifying consumers — only when either (a) the interface can't be confidently pinned (still in flux; the producer's design isn't settled), or (b) the surface is high-stakes enough that per-chunk blast-radius isolation (a mismatch surfaces in one chunk, not the whole wave — see § Coupling Rules Out Concurrency) is worth paying the serialization for. The cost the default accepts: no chunk self-verifies, so a contract mismatch surfaces all at once at the merge point instead of per-chunk — which is why the pinned-interface guard (above) is the *hard gate* on the default, not advisory. No pinnable interface, no concurrent authoring.

**Empirical motivation.** A refactor with a shared `host_probes` surface and three consumers was dispatched fully serial because each consumer "imports C1." Output-consumption was read as a hard gate on *both* authoring and verification; the interface could have been pinned and all three consumers authored concurrently, with verification concentrated after the merge. The serial dispatch obeyed the plan's prose annotation ("C2 depends on C1 → serial") instead of re-deriving from the taxonomy — the plan pre-committed the EM to serial, and conservative self-verification bias (each executor proving itself green is "safer") did the rest.

**Things that are NOT dispatch gates:**

- **Narrative / explanatory causality.** "Cluster A is the root cause of the symptoms in Cluster B" describes why both matter — it does not say B's executor cannot start until A's commits. If their file footprints are disjoint and neither consumes the other's output, they parallelize.
- **Aesthetic ordering of landings.** "I'd rather the fix land before the doc that describes it" is preference, not dependency. At minutes-of-wall-clock scale with per-commit traceability on the workstream branch, cosmetic out-of-order landings cost effectively nothing. A docs commit announcing a forthcoming fix telegraphs the shape and is cheaply re-readable in git log if it lands first.
- **"Review Chunk 1 before fanning out the rest" intuition.** The plan-review gate already approved the plan; re-reviewing the first executor's output before dispatching peers is gating-on-confidence, not gating-on-dependency. Spot-check after the wave returns.
- **"Feels cleaner if A goes first."** If the gate question can't be expressed as a *concrete artifact B would read of A's*, it is not a gate.

**Wall-clock is the goal; per-executor budget is the constraint.** Aim to keep each executor's scope to ~5-10 minutes on a single coherent surface, with 15 minutes as a hard ceiling. (This is an author-chosen sizing target, distinct from the harness's own 60-minute kill on a worker's backgrounded command — see § Background by Default.) Per-executor overload (a sprawling rename, compaction risk, single-failure-loses-batch) is the opposing failure to under-parallelization. The two failures are not symmetric — under-parallelization wastes wall-clock at every dispatch, while over-loading wastes wall-clock only on the failure path. But "always more parallel" is wrong when the executor would meaningfully exceed the budget on a single surface.

**Trigger for the gate-graph computation:** at the seam between plan-review-approved and first dispatch. Before authoring the first dispatch brief, the EM enumerates each task's touched files, marks the three real gate types above, and writes the wave map. This is a few-minute mechanical exercise; it is also exactly the work the EM tends to skip in flow.

**Empirical motivation.** 2026-05-20, self: a plan with 15 enriched chunks across disjoint file scopes was dispatched as "Wave A = Chunk 1, then Waves B+B' = 8 parallel" — gated on the explanatory framing that Chunk 1 was the upstream cause. Chunks 2, 3, 4, 5, 12, 14, 15 had disjoint file scopes from each other and from Chunk 1; the correct shape was a 8-way first wave, not 1+8.

## Coupling Rules Out Concurrency, Not Decomposition

> **Rule of thumb:** a series of small-remit executors beats one executor with a large remit — every time. Ideally the small executors run in parallel; when the gates forbid it, the answer is *more small executors for sub-chunks in sequence*, never one executor for the big task. Small-and-many is the default; large-and-one is the failure mode.
>
> **Convergence evidence.** A peer fleet repo (example-stats-repo) independently arrived at the same rule for large-scale content-refresh work — self-contained small agents beat one grinding team, discovered without reference to this doctrine. Treat an independent peer arriving at the same shape as corroboration of the rule, not as a separate rule to record.

The per-executor budget (~5-10 min on one coherent surface, 15 min hard ceiling) and the parallelism gates are **orthogonal axes**, not one decision. The file-overlap pass answers "can these run *concurrently*?" — it does NOT answer "how many dispatches?" When overlap forces serial execution, the budget axis still applies: a coupled body of work that exceeds the per-executor budget gets split into a **sequence** of dispatches with EM verification between each — not collapsed into one open-ended mega-dispatch.

**"Can't parallelize" ≠ "must be one dispatch."** Coupling removes *concurrency*; it does not remove *decomposition*. Sequencing IS the chunking mechanism when parallelism is unavailable. The shape is `dispatch fresh agent for B2 → EM verifies → dispatch fresh agent for C1 → EM verifies → dispatch fresh agent for C2/D` — **a new agent per chunk, not one agent handed chunk after chunk.** The EM holds the verify-and-commit step between dispatches; each chunk runs on a clean context window.

**One agent grinding a sequence of chunks is itself the antipattern — the overload in slow motion.** A long-lived executor accumulating chunk after chunk piles up context (compaction risk), grows its own blast radius with every chunk, and degrades judgment as its window fills. Prefer a fresh per-chunk agent every time. **Exception — when the only coupling is a pinned-interface dependency (not file-overlap), the default is to author consumers concurrently with verification concentrated at merge** (see § Dispatch-Gate Taxonomy → Author vs. verify), *not* to serialize them. This section's fresh-per-chunk-agent shape governs *genuine* serial coupling — file-overlap, or an interface that can't be confidently pinned. With that carve-out, the rest holds: this is not a fallback for when parallelism fails — it is the default shape for coupled serial work, and it buys back the three things a monolithic or long-lived dispatch throws away:

- **Clean context per chunk** — each agent boots fresh on one coherent surface; no accumulation, no compaction risk, full judgment.
- **Blast radius** — a single failing dispatch reverts one coherent surface, not five chunks' worth of interleaved edits across six files.
- **Visibility** — the EM sees and verifies each surface as it lands, instead of receiving one giant diff to reverse-engineer.

**Empirical motivation.** Five chunks across ~6 coupled files plus a contract test were handed to a single open-ended executor. The reasoning was "the files are shared, so I can't parallelize" — correct about concurrency, but it silently concluded "therefore one dispatch." The file-overlap gate fired and consumed the whole sizing decision; the per-executor budget check dropped out because there was no parallel wave left to "split within." The correct shape was 2-3 sequential dispatches with verification between. This is the serial twin of the over-sequencing failure above: there, narrative causality wrongly *added* a gate; here, a real overlap gate wrongly *absorbed* the budget axis.

**Where the budget check belongs:** after the wave map is computed, walk each serial position (whether forced by overlap, output-consumption, or contract-change) and ask the budget question independently of the parallelism question. A serial chain of one over-budget executor is the same overload as a single over-budget wave — split it the same way, just sequentially instead of concurrently.

## Sonnet Chunk-Sizing Is a Correctness Constraint, Not Just an Efficiency One

The small-remit rule ("~5–10 min on one coherent surface, 15 min ceiling") is usually framed as a parallelism/throughput guideline. It is really a **context-envelope rule**, and the clock is only a proxy for context fill. Oversizing a chunk dispatched to a Sonnet executor degrades its **correctness**, not just its wall-clock: Sonnet's context window is smaller than Opus's, so as a chunk balloons (many files, long edits, high tool-call count) the agent's context fills and its performance degrades *sooner*. The late edits in an over-sized chunk are authored under a crowded, degraded context — which is exactly where the subtle defects creep in: **silent assertion-loosening in test edits, private-access escape hatches, mis-scoped changes** that a fresh-context agent would not have written.

**Two operational consequences:**

- **Size each Sonnet chunk to one heavy file OR one tricky surface** — never bundle a 1500-line file with four others. This is the correctness rationale behind the budget ceiling, distinct from the throughput rationale.
- **An over-taxed chunk earns MORE EM verification, not less.** When a chunk *was* over-budget (high file/tool-call count, ran past the ceiling), a green self-reported test result is *weaker* evidence — it came from a context-pressured agent. Read the late-authored judgment calls (escape hatches, test-file assertion changes, private-access reaches) at diff level; do not trust the reported PASS.

This reinforces — does not replace — the executors-stay-Sonnet rule. The fix for a too-big task is **smaller chunks, never a bigger model**: a bigger model hides the context-fill signal without removing the under-decomposition.

## Executor Brief Content — Enumerate the Full Per-Chunk Contract

A parallel-wave executor verifies and implements only what its brief names. Three recurring gaps in brief *content* (distinct from wave-shape / gate analysis) ship green-looking work with a real hole:

- **Name the tool: use `Edit`/`Write`, never bash heredocs / `sed` / python-scripts to edit files.** An executor left to choose its file-write mechanism will sometimes thrash 20+ min on bash-heredoc and python-script quoting to make an edit that `Edit` does in one call. Every file-editing executor brief must state the tool explicitly: *write with `Write` or `Edit`; do not shell out to heredocs, `sed`, or python to mutate files.*
- **Name the EXISTING regression-net file(s) in the verification step, not just the new test.** An executor that touches a surface with prior tests but whose brief names only the *new* test file creates a green-on-new / red-on-existing blind spot — it runs the new test, sees green, and never runs `tests/test_<surface>.py` that its change also affects. Every brief touching a surface with prior tests must list **both** the existing `tests/test_<surface>.py` **and** the new test in the verification step.
- **When a parity chunk is split for the budget, EACH leg's brief must enumerate the FULL behavior set.** Splitting a `.sh`/`.ps1` (or any cross-platform sibling) pair into separate executors for the 15-min ceiling is correct — but each half's brief must carry the *complete* behavior list, not a subset. The empirical failure: a `.sh`/`.ps1` split dropped the `gh-auth` backstop from the PowerShell half's brief; the `.ps1` executor correctly implemented exactly what its (incomplete) brief said, so the backstop silently never shipped. A standing parity test (`test_ps1_parity`) caught it as `xfail`, but the brief was the fix — a per-leg brief that enumerates one leg's behavior while trusting the sibling to "match" drops whatever the author forgot to restate. Pair a per-leg parity test with the split so any brief-completeness gap surfaces at CI, not at merge.

## Agent Definitions — Durable Doctrine Lives There, Not in the Brief


This distinguishes two surfaces that are easy to conflate because both are "text the dispatched
agent reads":

- **Agent definitions** (`coordinator/agents/*.md`) are durable, version-controlled, and load for
  *every* dispatch of that agent. They SHOULD be fat — the definition is the agent's job
  description, and it is the one place a rule governing that agent role can live once instead of
  being retyped per-dispatch.
- **Dispatch briefs** are EM-authored, ad hoc, and per-invocation. They should be thin: a
  disposition (or a path to one), the per-task deltas, and the scope boundary — notably which
  paths a concurrent sibling agent owns. Everything else the definition already covers, and
  restating it is the reader-altitude defect one level up from over-explaining to a colleague who
  already has the memo.

**The artifact is the interface, not the paraphrase.** Where content already lives on disk — a
review sidecar, a plan chunk, a disposition table — a brief passes the PATH to it, never a
transcription of its contents. An EM that paraphrases a sidecar into a brief has made itself the
transport, and the receiving agent must re-derive from the paraphrase rather than read the
source. This is the same fence antipattern seen elsewhere in this doctrine (paraphrasing an
artifact instead of pointing at it) recurring one level up, at the dispatch seam instead of the
skill seam. Self-check: if you find
yourself verifying that a payload retyped into N briefs is identical across all N, the
verification is not the fix — pointing all N at one shared path makes the identity hold by
construction and removes the need to check it.

**A third lane: dispatch-time injection.** Agent-facing text now arrives one of three ways,
not two. Resident (in the agent `.md` itself — durable, loads every dispatch) and pasted (via
`verify-snippet-sync` — a canonical snippet copied into N consumer arrays, kept in sync by the
sync tool rather than by hand) are the two lanes described above. The third is **injected**:
the coordinator engine assembles named blocks from `coordinator/snippets/*.md` per the
`contract_blocks:` policy in `coordinator/subagent-sandbox-policy.yaml` and appends the
assembled text to the dispatch prompt at spawn time, before the agent's first tool call — the
agent never chooses whether to open it, because it is not a pointer, it is already inside the
prompt it receives. The engine's own contract schema and the policy file's `contract_blocks:`
key must stay in lockstep, never edited one-sided — this is a distinct delivery class from the
CONTROL/CONVENIENCE write-posture axis governing what an agent may write once dispatched, which
is a separate question from how agent-facing text reached it.
Injection carries bulk; the residency floor (the minimum text that keeps a contract-less
dispatch safe or functional) stays resident or pasted, never solely injected.

**Explore and Plan dispatches skip CLAUDE.md injection — cheap but read-only.** The `Explore` and
`Plan` subagent types are exempt from the CLAUDE.md-injection step: this is documented Claude
Code harness behaviour, not an inference, and saves the CLAUDE.md payload (6,220 start tokens
measured; `claude-md-surfaces/claude-md-delivery-topology.md`). `Explore` is read-only, so a
dispatch whose job is to persist an artifact cannot use it: its output comes back inline for the
EM to persist (§ Findings-Deliverable Outputs: Self-Persist by Default, EM-Persist as Labeled
Fallback). A plugin agent with `omitClaudeMd: true` in its frontmatter also skips the payload
and can write; `lean-reader` is the read-only choice where a named or plugin-typed reader is needed.
Which agents omit: `dispatching-parallel-agents/agent-claude-md-classification.md`.

**This differs from a related finding elsewhere in this doctrine** ("subagents
see only their dispatch prompt — bare link refs are unreachable") — that finding is about a
*passive* doctrine citation a subagent has no instruction to open. The rule here governs an
*actionable artifact the dispatch explicitly instructs the agent to `Read`* — a sidecar path, a
plan chunk, a disposition table named in the brief as something to open first. A bare link left
for the agent to notice on its own is still unreachable; a path the brief directs the agent to
read is not.

**A prose guard is not a guard.** The retired `review-integrator` agent carried a hard-stop
precondition: findings handed inline rather than as a sidecar path MUST produce a BLOCKED note and
a full stop. It failed the same way twice — 2/3 dispatches complied instead of refusing on
2026-06-27, then 0/3 on 2026-07-23 (this
session: three `code-reviewer` dispatches whose briefs omitted the scaffold command, all three
complying instead of refusing) — despite the line already being about as emphatic as prose gets.
The lesson generalizes: a guard that asks a model to refuse work it is eager to do is advisory in
practice, whatever its wording claims; emphasis does not fix that. **Make the wrong thing
unrepresentable rather than refusable** — an intake that takes `--sidecar <path>` cannot receive
inline findings, because there is no argument to put them in, and the failure becomes a usage
error at the boundary instead of a judgment call in the middle. That structural fix is tracked as
a baton, not resolved by this wiki entry.

## A Flagged Subagent Request Fails Under "Ask Each Time" — Retry on Fallback

Under "Ask each time", a flagged subagent request ends with `Agent terminated early due to an
API error` rather than falling back. Re-dispatch that chunk once on the fallback; a second
failure is reported, not looped.

## Review-Dispatch Pre-Scaffold When the Sidecar CLI Is Off PATH

A `code-reviewer` (or similar findings agent) cannot self-scaffold its own findings sidecar when
the scaffolding CLI (`coordinator-doc-new`) is not on the dispatched agent's `PATH` — it has no
fallback and either stalls or writes inline. **The EM must pre-scaffold the sidecar before
dispatch and inject a literal, resolved `SIDECAR_PATH` into the brief** — never a `${VAR}` shell
expression, which also fails the confined-Bash guard the reviewer runs under. This holds for both
dispatch surfaces: the Agent-tool-direct path injects no sidecar path of its own and needs the
same pre-scaffold-and-inject treatment as the ceremony-mediated path (hit 3× in one session on the
Agent-tool-direct variant alone).

**Never promise pytest, or any execution affordance, in a code-reviewer brief.** A code-reviewer's
Bash is engine-confined to read-only binaries regardless of how the brief phrases the instruction
— the EM runs any test invocation itself and hands the reviewer the result as a given, rather than
asking the reviewer to run it.


## Shared-Expensive-Substrate — Enrich Once, Don't Re-Pay Per Executor

**The canonical predicate (single definition — all other files cite this section):**

> **Shared-Expensive-Substrate (SES)** fires at `/execute-plan` ledger-construction time when, across the draft chunk set, **both** hold:
>
> 1. **Shared** — the same source file appears in the read-set (files a chunk must understand to author, distinct from its write-files) of **≥2** chunks; **and**
> 2. **Expensive** — the PRIMARY signal is a **cold-substrate** flag: the shared read-set files have no atlas/wiki coverage OR the EM has not already loaded them this session (genuinely unfamiliar), OR any chunk is flagged **`needs-bespoke-fixture: true`**. SECONDARY corroborating signals (do NOT fire alone on a warm/familiar surface): the shared read-set is **≥3 files**; OR any chunk's read-set exceeds its write-files by **≥3 files**. Breadth alone on a warm/familiar shared surface does **not** fire.
>
> On a fire, route through **one** enrich-once pass: (a) the extended enricher reads the substrate once and emits pinned stubs (CLI signatures + `file:line` loci + algorithm sketch) and a proposed chunk-boundary block (NEEDS_COORDINATOR format — the EM ratifies); (b) when `needs-bespoke-fixture: true` fires, a **separate verify-capable executor** produces AND certifies-passing the **worked fixture template** — the read-only enricher cannot run tests and does not author the fixture. Per-chunk executors clone the verified fixture and *only type* — near-zero exploration. The failure this prevents: N fresh executors each re-paying the same ~15-min shared exploration tax (chain-review-coverage-dag-consumer — C3/C3a executors spent their entire budget re-exploring and wrote zero lines).

**Failure mode.** The problem is invisible at sizing time: `/execute-plan` Phase 1.5 traditionally sizes from the AC list and write-set. It does not see the read-set — the files each chunk must *understand* before writing a line. When chunks share an expensive, unfamiliar read-surface, every fresh per-chunk executor re-pays the full exploration tax. Splitting the work smaller makes it *worse* (N × the tax), inverting the small-remit-and-many rule.

**Evidenced by the chain-review-coverage-dag-consumer episode.** C3 (8 ACs) was dispatched as one executor and killed at the read-budget boundary having written zero lines. Re-split into C3a, a first attempt died at ~16 min with a 19-line scaffold; a remainder-executor was dispatched and spent its entire budget re-exploring five interlocking files (`walk-handoff-dag.js`, `handoff-has-live-children.sh`, `review-coverage-gate.sh`, `review-coverage-core.sh`, `coordinator-session.sh`) plus inventing a bespoke `bats` DAG-fixture recipe — last transcript line again: *"now I have everything I need to write the implementation. Let me start."* The EM wrote C3a inline.

**SES is a cost signal, not a dispatch gate.** This is the key contrast with § Read-Overlap Is NOT Write-Overlap: read-overlap never gates parallelism, and neither does SES. Chunks that share an expensive read-surface still parallelize freely when their write-targets are disjoint. SES fires an *enrichment pass* so those chunks receive pinned specs instead of re-paying the exploration tax. Parallelism is unchanged; the exploration cost is amortized once across the whole wave.

**Runtime-tripwire complementarity.** SES is the upstream **preventive** gate, evaluated at ledger-construction time before any dispatch. The runtime tripwire (executor crosses ~15 min without landing) is the downstream **detection** layer — it catches the symptom after it fires. SES prevents the condition the tripwire would otherwise detect; both layers are needed and neither substitutes for the other.

## Pin the Spec, Never Go-Read

**Rule: executor briefs for exploration-heavy work MUST pin the spec inline** — literal CLI signatures, algorithm pseudocode, a fixture template — rather than instructing *"read plan §X + read all the source files."* A "go read" brief is an instruction to spend the budget exploring. The exploration cost is a per-dispatch fixed overhead; a "go read" brief converts it from a one-time EM cost (paid once when the plan was authored) into a per-executor cost paid fresh at every dispatch.

This is the **implementation-brief analog** of § Brief Shape Determines Finding Shape (which governs investigation briefs): just as a vague investigation brief ("also look at the error-handling paths") produces a prose acknowledgement rather than a sweep, a vague implementation brief ("read plan §X and the relevant source files") produces exploration rather than implementation. The precision of the brief is the floor on the precision of the output; for implementation briefs, precision means *how much of the spec is already written down inline for the executor to type against*.

**How to pin the spec:** extract from the plan the exact CLI signatures, `file:line` loci, algorithm sketch, and fixture template the executor will type against. Place them verbatim in the brief. The executor reads only the brief and types — it does not rediscover what the EM already knows. When the shared substrate is expensive (SES fires), the enrich-once pass authors the pinned stubs and hands them to per-chunk executors. For exploration-light plans, the EM author pins inline at plan-write time — the pattern applies regardless of whether SES has fired.

**Co-pillar:** `delegate-execution.md § Briefing Concreteness` carries the brief-construction detail; this rule is the dispatch-economics framing of the same principle. The two together are the implementation-brief doctrine: pin the spec (here), and make the pinned content concrete enough that the executor needs no follow-up questions (`delegate-execution.md`).

## Load-Bearing Scalars — Pin Shared Fan-Out Constants in the Serial Keystone

When a fan-out wave shares a numeric constant across chunks — a concurrency cap, a per-executor
file budget, a chunk count, a token threshold — that scalar is **load-bearing**: if two chunks
disagree on its value, the wave's budget model is silently wrong. The failure mode is each chunk's
brief (or each integrator filling a chunk's cell) carrying its own copy of the number, which drifts.

**Rule:** pin every shared fan-out scalar ONCE as a named constant in the serial keystone — the
single artifact the whole wave reads (the plan's wave-map table, or the `fan-out-dispatch.py`
TSV header). Downstream chunks and integrators *reference* the named constant; they do not restate
its value. **Integrators fill cells against the pinned authority; the EM owns the budget model** —
changing a load-bearing scalar is an EM-level edit to the keystone, not a per-chunk edit. This is
the scalar analog of the pinned-interface rule (§ Dispatch-Gate Taxonomy → Author vs. verify): a
shared value, like a shared interface, must be written down in one authoritative place before the
wave fans out, or concurrent authors drift against an unstated number.

## Executing a Fan-Out Wave — The Canonical Mechanism

> **Executing a plan? Author a Workflow, not this hand-driven wave.** A background Workflow is a bounded-plan-execution vehicle, not a general-dispatch reflex. Workflows are *safe* pointed at a bounded, enumerated problem (a plan's fixed chunk set); *dangerous* pointed at an open-ended one (systematic debugging, loop-until-dry) whose fan-out has no natural bound. Workflow doctrine concentrates at `/execute-plan`. Ad-hoc work reverts to base-harness backgrounded agents (self-limiting). The one dispatch-time surface that survives is a retuned burst offer — bounded (once per session, burst-triggered), offer-shaped (leads with what a Workflow gives, blesses the ad-hoc alternative), not an authorization override (`workflow-orchestration.md`). This hand-driven fan-out methodology below is for genuinely *non-plan* ad-hoc waves (a quick multi-file sweep, a scout fan-out). If you arrived here from `/execute-plan` while deciding how to dispatch your ledger chunks, encode them as Workflow phases instead — the ledger's wave map transcribes directly into `phase()` groups, you keep per-wave oversight (results return to you) and commit control (executors return uncommitted; you commit each phase), and the orchestration survives your compaction.
>
> **One line stamps a conformant, green-by-construction `Workflow` skeleton — no boilerplate to hand-write.** `coordinator-doc-new --type workflow --name <kebab> --description "<line>" --phase "Title::Detail" [--phase ...] --out <path.mjs>` hands you the `phase()`/`agent()` shape ready to fill in against the wave map; a nice shortcut before reaching for a blank file.

**Fan-out is a methodology execution follows, not a skill to invoke.** There is no `/fan-out`
command — that verb collides with native Claude Code vocabulary. The
dispatch ceremony lives in two places: the compiler (`fan-out-dispatch.py`, a bin script) and
*these steps*, which the EM follows from `execute-plan` Phase 1.5 (the plan-mediated path) or
inline whenever it has ≥2 independent tasks with no plan doc (the ad-hoc path). Both paths run the
same steps; only the entry differs.

**Wave-map granularity must equal actual dispatch granularity.** Splitting wave-map entries for budget visibility then collapsing to one executor is theater. If the wave-map says N chunks, N executors must be dispatched. A wave-map entry that never becomes an actual dispatch is a planning artifact that misleads future sessions.

**Do not author fan-out prompts by hand.** The compiler does the mechanical ceremony:

- **`fan-out-dispatch.py` (compiler)** — takes a TSV wave-spec (one row per chunk: `<chunk-id>\t<brief-or-@file>\t<comma-separated-files>` with an optional 4th column, see below), runs the file-overlap intersection and fails loud on any collision, then emits paste-ready scoped executor prompts — each containing the chunk brief, an In/Out-of-scope peer block (sourced from `snippets/peer-scope-block.md`), the destructive-action prohibition, and the disk-first verification preamble. Run once per wave; paste the emitted blocks as executor dispatch prompts.

**Optional 4th-column `@interface` pin.** A TSV row may carry a 4th tab-separated field of the form `<symbol>@<producer-relative-path>`. This declares that the chunk is a consumer of a pinned interface (`<symbol>`) that the producer chunk is expected to have written to `<producer-relative-path>`. The compiler greps the symbol in that path and, if absent, emits an **offer-shaped NOTE** on stderr naming the serial-predecessor-wave shape as the remediation. This is a **post-hoc observer, not a gate**: exit code is 0, and dispatch blocks are emitted regardless. If the interface is present, no NOTE is emitted (silent on pass). Three-field rows (no pin) are unchanged — the 4th column is fully backward-compatible. For the pinned-interface concept and when it matters, see § Read-Overlap Is NOT Write-Overlap and § Dispatch-Gate Taxonomy → Author vs. verify.

Running the helper collapses the ceremony (overlap audit, peer-block authoring, branch capture,
large-wave NOTE, pinned-interface check) into one EM-side call — the path of least resistance is the correct path. The
helper cannot call `Agent`, so the dispatch and the EM-serial commit are the EM's steps below.

**`plan-task-brief.py` is the `@file` form's spine-driven producer.** Given `(plan-path, task-id)`,
it emits exactly the brief text the `@file` form above reads — the producer half of that consumer.
It is a sibling-plane CLI surface, hosted where the executable coordinator-bin surface lives (not
this repo, which carries no `bin/`). Field filter: `title`/`surface`/`change_kind`/`body` in (`id`
may head the brief as a label), everything else out — the filter is an allowlist, so a spine-schema
field added later cannot leak into a dispatch prompt by default. Scope: read-only
(zero writes to the plan file), ad-hoc single-task dispatch — explicitly not the `execute-plan`
Phase 1.5/1.6 ceremony path above.

### The Steps

**Step 0 — Collect the wave spec.** One TSV row per chunk. If invoked from `execute-plan`
Phase 1.5, the spec is that phase's gate-graph output. If ad-hoc, decompose the work into chunks
of ~5–10 min on one coherent surface (15 min hard ceiling) and mark the three real gate types
(file-write overlap / output-consumption / contract-change — § Dispatch-Gate Taxonomy). Budget-
sizing is EM judgment the helper cannot do: small-remit-and-many beats large-remit-and-one.

**Step 0.5 — Fan-out suitability gate (HARD STOP — re-chunk before dispatch).** Before running
the helper, scan **every chunk** for the **fat-chunk** shape: one chunk handing ONE executor
multiple independent deliverables (N modules, N disjoint files, N separable sub-tasks whose
**write** targets do not overlap). This is the "yeet one executor at 7 deliverables" failure — a
fan-out candidate masquerading as a single dispatch. **For each chunk, ask: does its remit
decompose into ≥2 deliverables with disjoint WRITE targets?** The ONLY legitimate reasons to keep
a multi-deliverable chunk as one dispatch are (a) genuine write-overlap (and even then it is a
*sequence* of small dispatches, never one fat executor) or (b) an unpinnable shared interface.
**Read-overlap is NOT write-overlap** — a shared read-only source or a pinned import is a read,
not a gate (§ Read-Overlap Is NOT Write-Overlap). **If a fat chunk is found, STOP and re-chunk
into N chunks before dispatch** — never dispatch it whole; if it arrived from a plan, the plan's
chunking was wrong (re-split inline, or route a larger substrate drift back through
`coordinator:plan` Branch D). This is the gate whose absence produced the **2026-05-29 "one agent
authors 7 modules" failure** (a plan handed one executor 7 modules sharing only a read-only
`semantic.py` + a pinned import; see § Read-Overlap Is NOT Write-Overlap). The mechanical backstop:
`fan-out-dispatch.py` emits a per-chunk `NOTE:` when a chunk lists ≥4 files — a soft offer-shaped
prompt to confirm coherence or re-chunk. **The plan-authoring twin of this gate lives in
`skills/plan/SKILL.md` Branch C** (caught at plan-write time); this is the dispatch-time twin.

**Step 1 — Run the overlap pass.** `bash fan-out-dispatch.py --spec <spec-file>` (or pipe TSV).
**HARD GATE:** non-zero exit = file-overlap collision — print the report, STOP, do NOT dispatch;
the only valid next actions are revise-the-spec-and-re-run or split into sequenced waves. This is
the only HARD GATE in the fan-out path (a correctness gate, unrelated to concurrency).

**Step 2 — Organic ramp (pilot→observe→expand, soft).** Small wave (≤ the machine-local large-
wave threshold) → dispatch all at once. Larger wave → dispatch a pilot cohort (3–5 chunks),
verify output quality and executor health, then expand. **Count your own fanout** — an
orchestrator chunk that spawns sub-agents multiplies the concurrent load (§ Concurrency Budget).
No fixed numeric cap; the large-wave `NOTE:` is an advisory speed-taper signal, never a HARD STOP
demanding PM auth.

**Step 3 — Dispatch the wave.** One `Agent` call per compiled prompt block, **all concurrent** —
do not await one before firing the next. Verify each emitted block carries the destructive-action
prohibition before dispatching. Dispatch all with `mode: "auto"`.

**Step 4 — EM-serial commit (after the wave returns).** Collect every file each executor touched
; verify each output **on disk** (non-trivial size, correct content —
never accept a `DONE` chat message as proof). Commit the wave via `ceremony.commit_v2`
(`coordinator_core/git/commit.py` :: `commit_paths`) with the wave's
`paths`/`message` (no `repo` key: the repo is keyed from the calling worktree; `repo_root` is an optional consistency assertion) — it builds the commit from those paths, never the
shared index; **never
`git add -A` / `git add .`** (sibling sessions may have unrelated dirty files). Mechanism +
rationale → `scoped-safety-commits.md` §. **Executors do NOT commit;**
if one reports it did, inspect `git log` and drop the out-of-scope paths from the wave commit's
pathspec — do **not** revert them in the working tree. On a shared tree an out-of-scope edit is at
least as likely to be a live peer's as your executor's, and `git checkout --` on it is
unrecoverable.

**Step 5 — Next wave (if any).** Verify the prior wave satisfied the gate that made the next wave
serial (output-consumption: the expected file exists and is non-trivial; contract-change: the
shared surface is updated correctly), then return to Step 0 with the next wave's spec.


## Scripted-Orchestration Escalation — When Fan-Out Should Outlive Your Context

Ad-hoc fan-out (the mechanism above) is the right tool for a single parallel wave *of genuinely non-plan work* — even a large one — as long as it is one barrier and one EM-serial commit. **The primary tell to escalate: you are executing a plan via `/execute-plan` ⇒ Workflow.** A background Workflow is a bounded-plan-execution vehicle, not a general-dispatch reflex. Workflows are *safe* pointed at a bounded, enumerated problem (a plan's fixed chunk set); *dangerous* pointed at an open-ended one (systematic debugging, loop-until-dry) whose fan-out has no natural bound. Workflow doctrine concentrates at `/execute-plan` — the skill invocation is the standing opt-in — see the banner above and `workflow-orchestration.md § When to reach for it`. For genuinely non-plan ad-hoc work, a secondary signal still applies: when the job is multi-phase and context-heavy — ≥3 sequential waves,
each gated by the prior wave's output — the orchestration logic itself becomes the liability: it
lives in the EM's context window and dies with it on compaction. The escalation is a **Workflow
script**: the same fan-out doctrine (independent agents, file-disjoint briefs, EM-serial commits),
but the if-gates and wave sequencing live in a deterministic script on disk rather than in the EM's
turn-by-turn dispatch discipline.

**The tell to escalate (non-plan ad-hoc case):** you are authoring wave 1 and can already see waves 2–5 coming, or the
job carries ≥3 gates where one wave's output is consumed by the next. Either condition means the
orchestration will outlive a single context window; reach for a Workflow script before dispatching
the first agent, not after compaction has already erased the wave map.

**Scope of this file:** ad-hoc fan-out for a single parallel wave stays here. Workflows are the
escalation path, NOT a replacement — for the when-to-use taxonomy, chunking rule, commit
discipline, agent-call ceiling (`min(16, cpu_cores − 2)`), and skeleton, see →
`workflow-orchestration.md`.

## Workflow-Spawned Agents Never Receive `contract_blocks` — Check Before Choosing the Vehicle

`coordinator/hooks/scripts/enforce-agent-dispatch-mode.py`, which `coordinator/hooks/hooks.json`
registers on matcher `Agent`, is the sole emit-gate for everything a dispatched child receives at
spawn time. Its own module docstring carries the current, labelled breakdown (Concern A onward) —
that docstring is the authority for what the gate does today; this passage doesn't transcribe the
count, because that count has drifted every time the gate grew a leg and each drift has produced a
downstream error. A Workflow's per-`agent()` spawns are not `Agent` tool calls, so that hook never
fires for them, and **a Workflow-spawned agent arrives uncatered, not merely blockless** — whatever
the gate currently does, none of it happens for that dispatch: no injected contract blocks (no
findings-body template, no sidecar-frontmatter contract, no Context7 bootstrap), no provisioned
sidecar, no mode elevation, no role framing. This is worse than blockless for a
`coordinator:executor`-typed child specifically: two of its blocks (`provisioned-scaffold-precedence`,
`run-report-citizenship`) assert its run-report sidecar exists, so a child that somehow retained
blocks without the matching provisioning would be handed a false premise plus a pre-emptive
instruction not to raise the alarm about the missing scaffold.

**Role framing has no roster.** The `contract_blocks`-gated legs are gated on the roster lookup in
`subagent-sandbox-policy.yaml`, so an agent type absent from that roster genuinely loses nothing
there. Role framing is computed unconditionally — outside the roster lookup, the dedup guard, and
the permission escape hatch — and so applies to every dispatched agent regardless of roster
membership. "This agent type is on no roster, therefore Workflow-safe" is an invalid inference for
role framing, for any agent type.

**Measured, not inferred.** Same `subagent_type` (`coordinator:staff-eng`), asked whether a string
that could only arrive by injection was present in its own prompt. Via the `Agent` tool: present.
Via a Workflow `agent()` call: absent — 3/3 across staff-eng, executor, and enricher, for the
roster-gated legs. The discriminator has to be an injection-only string: the resident hand-written
wording is present in both cases, so a naive presence check reads as healthy either way and will
not catch this.

**No hook surface fixes this; the wave-emitter can.** A `Workflow` call carries a whole script, not
a per-agent `subagent_type`, so a PreToolUse hook on `Workflow` has nothing to key on, and
`SubagentStart` carries no documented injection channel. The emitter already composes each
`agent()` prompt, so catering can ride that construction — engine-plane, unbuilt. What fails to
arrive: `contract_blocks`, sidecar provisioning, role framing. What arrives: the declared
`agentType` itself — measured in a contract-block delivery audit.

**How to check whether a given agent is affected:** does its `subagent_type` carry a
`contract_blocks` row in `coordinator/subagent-sandbox-policy.yaml`? 33 of 34 agents do — count via
`ls coordinator/agents/*.md` against the `contract_blocks:` keys in
`coordinator/subagent-sandbox-policy.yaml` (only `coordinator:git-commit-agent` lacks a row). In practice this means a plan wave of coordinator-typed agents whose behavior depends on
their injected blocks belongs on the `Agent` path, not a Workflow `agent()` call, until the seam is
closed — see `skills/execute-plan/SKILL.md` § Phase 1.6 QUALIFIES list, which names this as a
licensed reason to hand-dispatch rather than a rationalization to resist.

## Peer-Scope Prohibition in Parallel-Wave Prompts

Concurrent executors see disk state, not each other's intent. When Executor B is dispatched for Chunk 5 in parallel with Executor A for Chunk 3, B may "helpfully" extend scope on noticing Chunk 3's expected output not yet on disk — either redoing A's work, fixing what looks broken at A's seam, or papering over an unfinished contract. The result is overlapping writes on what was meant to be disjoint scope.

**Mitigation:** every dispatch prompt in a parallel wave carries an explicit **In-scope / Out-of-scope** block that names peer chunks by ID. The canonical template for this block lives at `snippets/peer-scope-block.md` — `fan-out-dispatch.py` injects it automatically. When authoring prompts manually, source the block from that snippet rather than duplicating it inline.

This composes with the existing destructive-action prohibition and the disk-first verification preamble. All three are non-optional in parallel-wave prompts.

**Plan frontmatter is also peer-scope — OOS it explicitly.** When N executors fan out from a single governing plan, they will race on the plan's frontmatter `status:`/`progress:` lines unless those fields are named out-of-scope in every brief. EM owns the plan's status; executors own only their declared in-scope files. Empirical (distill-manifests, 3× in one session): every chunk whose brief omitted the plan-doc OOS line flipped `status:`; the one chunk that included it did not. **Structural fix:** `fan-out-dispatch.py` injects `docs/plans/<this-plan>.md` (frontmatter especially) into the DEFAULT out-of-scope block automatically — don't rely on EM-per-brief discipline under fan-out load.

**Why this is structural, not cosmetic:** Sonnet executors at wave-time are pattern-matching for "what does this codebase expect to exist." A missing file at a known path reads as "broken state, fix it" rather than "peer wave hasn't landed yet, unrelated." The prompt is the only signal that distinguishes the two.

**Translate reviewer risk warnings into per-executor preambles, not just integrated spec text.** When a reviewer flags a rule-specific risk (e.g. "this matcher requires CXXMemberCallExpr traversal — verify framework support before implementing") and the next wave is a parallel fan-out, integrating the warning into the shared spec body is insufficient. Executors re-derive implications under their own context budget and can miss it. Add an explicit "Special handling for rule-X" section *inline* in the affected executor briefs, naming the `file:line` the executor must read before deciding. Cost: ~100 words per affected executor. Payoff: prevents post-execution rework on highest-risk rules. (observed empirically.)

## Worktree vs. Same-Worktree Dispatch

**Git worktrees are structurally banned for parallel agent dispatch, fleet-wide.** All dispatch — parallel or sequential — runs in the current, shared working tree. There is no worktree-based dispatch mode to select between; this section's title is retained for inbound-reference stability, but the choice it once described does not exist.

**Why.** Two reasons, both structural, not situational:

- **Windows degradation.** Windows is the primary machine and audience. Git worktrees degrade badly there, in ways that don't show up on a Unix-only development loop.
- **Fleet scale.** Worktrees don't scale to a concurrent agentic fleet. The merge overhead — branch creation, conflict resolution, integration verification — exceeds the time saved by parallelism at agent execution speed, and multiplies badly once many concurrent sessions are each spinning up their own isolated trees.

**The only exit is PM permission, granted through the EM.** An EM override exists for cases that genuinely require branch-level isolation (e.g., separate PRs targeting different base branches), but it is not a default decision an EM makes unilaterally — it requires explicit PM permission. Enforcement is structural (hooks/guards), not prose-based, so this section describes the standing rule rather than a menu of options.

**Decision rule for dispatch into the shared tree:**

- **Disjoint file sets → parallel, same tree.** Agents write to different files; the filesystem is the coordination mechanism. Each dispatch brief names an explicit in-scope file list, disjoint from every sibling's. No merge ceremony needed.
- **Overlapping files → sequential, same tree.** Run agents one after another so each sees the previous agent's changes. "Theoretically non-conflicting" edits in the same file (e.g., appending to different sections) are fragile; sequential execution eliminates the risk for negligible time cost.
- **EM-serial commits, path-limited.** Executors never commit (see the executor's own commit-discipline doctrine). The EM commits the union afterward, using a pathspec scoped to the files that dispatch actually touched — never a whole-tree `git add -A`/`.` or `git commit -a` on a tree other agents may be concurrently writing to.

## The Pattern

### 1. Identify Independent Domains

Group failures by what's broken:

- File A tests: Tool approval flow
- File B tests: Batch completion behavior
- File C tests: Abort functionality

Each domain is independent - fixing tool approval doesn't affect abort tests.

### 2. Create Focused Agent Tasks

Each agent gets:

- **Specific scope:** One test file or subsystem
- **Clear goal:** Make these tests pass — verify with a Tier-T invocation naming its own test file (`pytest path/to/its_test.py`), never the fast or full tier. See § Test-Breadth Ladder below.
- **Constraints:** Don't change other code
- **Expected output:** Summary of what you found and fixed

### 3. Dispatch in Parallel

```typescript
// In Claude Code / AI environment
Task("Fix agent-tool-abort.test.ts failures")
Task("Fix batch-completion-behavior.test.ts failures")
Task("Fix tool-approval-race-conditions.test.ts failures")
// All three run concurrently
```

### 4. Review and Integrate

When agents return:

- Read each summary
- Verify fixes don't conflict
- **EM runs the full suite, once, after the wave** — Tier-U, and only with a live authorization grant (an explicit PM grant, or a ceremony that structurally requires green). See § Test-Breadth Ladder below.
- Integrate all changes

## Agent Prompt Structure

Good agent prompts are:

1. **Focused** - One clear problem domain
2. **Self-contained** - All context needed to understand the problem
3. **Specific about output** - What should the agent return?

```markdown
Fix the 3 failing tests in src/agents/agent-tool-abort.test.ts:

1. "should abort tool with partial output capture" - expects 'interrupted at' in message
2. "should handle mixed completed and aborted tools" - fast tool aborted instead of completed
3. "should properly track pendingToolCount" - expects 3 results but gets 0

These are timing/race condition issues. Your task:

1. Read the test file and understand what each test verifies
2. Identify root cause - timing issues or actual bugs?
3. Fix by:
   - Replacing arbitrary timeouts with event-based waiting
   - Fixing bugs in abort implementation if found
   - Adjusting test expectations if testing changed behavior

Do NOT just increase timeouts - find the real issue.

Return: Summary of what you found and what you fixed.
```

## Brief Shape Determines Finding Shape

An explicit brief *mention* of an under-covered axis does not guarantee the dispatched agent covers it. "Also look at the error-handling paths" / "pay attention to the concurrency story" reads as a hint the agent satisfies with a sentence, not a sweep. The finding shape mirrors the brief shape: prose hints produce prose acknowledgements; concrete enumeration produces concrete findings.

**Rule:** when an axis matters, ship the *exact* greps, globs, and file-lists the agent should run — not "also look at" language. `Grep for \bFooBar\b across plugin/commands/ and tests/fixtures/` produces a real sweep; "consider the command surface too" produces a hand-wave. The precision of the instruction is the floor on the precision of the finding. This is the dispatch-brief analog of `pre-dispatch-verification.md` § Reference-Sweeps Must Enumerate ALL Context Shapes — the EM enumerates the shapes, the brief carries them verbatim.

## Scope "Read-Only" to the Artifacts Under Review — Never "Any File"

A brief said **"Read-only. Do not edit any file."**
The dispatched reviewer's spawn-provisioned sidecar contract (an injected-class contract) told it to
write findings to a provisioned path and return a pointer. Those cannot both be honoured. The
agent registered the contract, judged the explicit brief-level constraint as the narrower and
later instruction, resolved against the contract, and returned inline — leaving the provisioned
sidecar at its scaffold bytes. The EM then spent a round-trip establishing whether the agent had
done the work at all, and briefly mis-read a *brief-authoring collision* as a *contract-compliance
failure*. The two have opposite remedies: one makes the contract more binding, the other makes
briefs stop contradicting it.

The control case ran in the same session, same contract: a brief scoped as **"Read-only. Never
modify a source file"** produced full compliance, unprompted — sidecar written at the injected
path, exit-interview section filled. Same mechanism, opposite outcome; the only variable was the
brief's wording.

**Rule:** scope read-only to the *artifacts under review*, never to "any file." Write
`Read-only on the plans and repo source; your findings sidecar is yours to write` — not
`do not edit any file`. A bare "any file" silently forbids the agent's own output contract, and
the resulting silence is indistinguishable on disk from an agent that did nothing.

**Corollary — a silent provisioned sidecar is ambiguous, not damning.** Before scoring an unwritten
sidecar as non-compliance, `SendMessage` the agent and ask which happened: work-done-written-
elsewhere, or work-not-done. Ask for a candid answer explicitly, and say a reconstruction is worth
less than an honest "I didn't get to it." Doing this is what distinguished the two cases above.
Related: `CLAUDE.md § Verifying Executor Output` (disk is authoritative, chat is hypothesis) — but
note the inverse also holds here, since a *provisioner's* write is not the agent's write.

## Scope a Write-Brief to the Artifacts Under Change — Never "No Other File"

The write-scoped analog of the rule above, caught the same day. An executor brief ended with **"Edit
only `docs/plans/<file>.md`. No other file."** The executor did its assigned edit correctly and
left its provisioned run-report sidecar entirely at scaffold. Asked what happened, it gave the
clearest statement of the mechanism available:

> The brief's "Edit only `docs/plans/...md`. No other file." constraint and this sidecar's own
> conditional framing sit close enough together that a first-pass reading can plausibly (if not
> correctly) merge them into "don't write anything but the plan file."

The control ran in the same session: sibling briefs scoped as **"Files you may write: `<the
artifact>`, and your own provisioned run-report sidecar — filling it is a required deliverable of
this dispatch"** produced full compliance. Same agent type, same injected contract; the only
variable was the brief.

**This is one rule in two costumes, not two rules.** A scope restriction phrased over *files*
rather than over *the work* silently captures the agent's own output surface, whether the
restriction reads "read-only, don't edit any file" or "edit only X, no other file." Both say "no
file but the one I named" and both forget the agent has a second, provisioned file it owes you.

**Rule:** scope a write-brief to the artifacts under change, never to "no other file." Write
`Files you may write: <the target artifact>, and your own provisioned run-report sidecar — filling
it is a required deliverable of this dispatch` — not `Edit only <target>. No other file.` The
positive "files you may write" list is the write-brief's equivalent of scoping read-only to "the
artifacts under review": name the sidecar as an in-scope, unconditional deliverable rather than
leaving it to be inferred (or excluded) from a negative constraint.

**Corollary — carries over unchanged.** A scaffold-only sidecar is ambiguous evidence, not proof of
non-compliance: work-done-written-elsewhere and work-not-done look identical on disk and have
opposite remedies. Ask the agent which happened before scoring it, and say explicitly that an
honest "I didn't get to it" beats a reconstruction — that is exactly how this instance was
diagnosed. See § Scope "Read-Only" to the Artifacts Under Review — Never "Any File", above, for the
read-only half of this pattern and the disk-first framing it shares.

## Findings-Deliverable Outputs: Self-Persist by Default, EM-Persist as Labeled Fallback

The anti-hallucination failure mode is real: the EM reads inline findings, mentally notes them, continues other work, and the findings evaporate under context pressure before they land anywhere durable. The fix is **agent self-persist via Bash-redirect** — a findings/report/audit agent with scaffold-Bash writes findings directly to disk (heredoc `cat > file`, per `snippets/findings-self-persist-bash.md`) and returns `DONE: <path>`. The harness blocks the subagent *Write tool* for report files; it does **not** block Bash-redirect writes — that is the self-persist path. Self-persisting findings agents carry the same disk-first DONE gate as executors: ~30% Haiku / ~10% Sonnet under load hallucinate TEXT ONLY and dump inline; the gate surfaces this before the EM relies on a phantom file.

**Decision rule:** self-persist requires EITHER (a) an agent with scaffold-Bash on its tool surface, OR (b) an EM-pre-scaffolded sentinel file the agent Edits. Absent BOTH, EM-persist is the labeled fallback. When condition (a) or (b) holds, append `snippets/disk-first-done-preamble.md` to the agent brief and instruct it to write findings via Bash-redirect and reply `DONE: <path>`. **Two named residual EM-persist cases:**

1. **Runtime-only-fact capture** — irreducible; the fact exists only in the live session, not on a writable surface.
2. **Findings agent dispatched with neither scaffold-Bash nor a pre-scaffolded sentinel** — cannot self-persist by either mechanism; EM receives inline output and persists immediately at dispatch-completion (`TaskCreate` per actionable finding, or write to the relevant tracker/findings file). Treat dispatch-completion as the trigger, the same way an executor's commit is a trigger.

**Do not grant Bash merely to sidestep the harness Write-block on report files.** If the only reason for a Bash grant is routing around Write-tool refusal on a report/findings file, prefer (b) instead: pre-scaffold the sentinel and let the agent `Edit` it — no Bash grant needed. A Bash grant issued for exactly this reason is a retirement candidate wherever it appears in an agent definition or brief.

**Dispatch framing for the residual EM-persist cases.** Announce the persistence step at dispatch time — "I'll persist your inline output to `<path>` after you reply" — rather than asking the agent to write `DONE: <path>`. The correct discriminant is deliverable type + tool surface together: the harness gates on the *Write tool* for report-file intent, not Bash-redirect capability; a Write-capable agent dispatched with neither Bash nor a sentinel is still blocked from self-persisting via the Write tool. A tool-surface heuristic alone is insufficient — the harness gates on the *Write tool* for report files; Bash-redirect is the self-persist escape, not blocked.

## Scout Dispatch Checklist, Condensed


- **Resume vs. redispatch:** key off `tool_uses`, not `idleReason`. → § Zero-Tool-Use Returns below for the full discriminator table.
- **Haiku TEXT-ONLY on a write-capable worker: escalate or self-execute, never re-Haiku** (~30% recurrence). Persist EM-side via `Bash`+`node -e fs.writeFileSync` or escalate to Sonnet.
- **Dispatched subagents:** pass relative paths; `ls -la`/size before `DONE`.
- **Recovery:** `snippets/text-only-recovery-preamble.md` (inline for >5 parallel fan-outs).


## Common Mistakes

**❌ Too broad:** "Fix all the tests" - agent gets lost
**✅ Specific:** "Fix agent-tool-abort.test.ts" - focused scope

**❌ No context:** "Fix the race condition" - agent doesn't know where
**✅ Context:** Paste the error messages and test names

**❌ No constraints:** Agent might refactor everything
**✅ Constraints:** "Do NOT change production code" or "Fix tests only"

**❌ Vague output:** "Fix it" - you don't know what changed
**✅ Specific:** "Return summary of root cause and changes"

**❌ Verb-style mechanical brief:** "Read file A, then Write the same content to file B"
**✅ Shell idiom:** "Run `cp A B`" — bulk file ops belong in shell, not Read+Write verbs.

**❌ Hidden shared API:** parallel waves edit callers of an unwritten helper, surfacing as footprint violations
**✅ Promote shared API to predecessor wave:** land the shared surface before fanning out callers.

## When NOT to Use

**Related failures:** Fixing one might fix others — investigate together first
**Need full context:** Understanding requires seeing entire system
**Exploratory debugging:** You don't know what's broken yet
**Overlapping files:** Agents editing the same files — run sequentially instead (see Worktree vs. Same-Worktree Dispatch above)

## Real Example from Session

**Scenario:** 6 test failures across 3 files after major refactoring

**Failures:**

- agent-tool-abort.test.ts: 3 failures (timing issues)
- batch-completion-behavior.test.ts: 2 failures (tools not executing)
- tool-approval-race-conditions.test.ts: 1 failure (execution count = 0)

**Decision:** Independent domains - abort logic separate from batch completion separate from race conditions

**Dispatch:**

```
Agent 1 → Fix agent-tool-abort.test.ts
Agent 2 → Fix batch-completion-behavior.test.ts
Agent 3 → Fix tool-approval-race-conditions.test.ts
```

**Results:**

- Agent 1: Replaced timeouts with event-based waiting
- Agent 2: Fixed event structure bug (threadId in wrong place)
- Agent 3: Added wait for async tool execution to complete

**Integration:** All fixes independent, no conflicts — EM ran the full suite once after the wave landed (Tier-U, under grant), green

**Time saved:** 3 problems solved in parallel vs sequentially

## Coordinator-Supervised Sequential Pattern

For chunks that are too large for any single executor but have natural seam boundaries, use the **coordinator-supervised sequential** pattern instead of pure parallel dispatch.

**When to use:**

- Stub has 10+ human-indexed hours of estimated work
- The work has natural seam boundaries (independent API endpoints, separable subsystems)
- Each sub-part is independently correct but the whole must cohere
- A single executor would run out of context

**The pattern — Opus tech lead with Sonnet executors:**

1. **Dispatch a dedicated Opus agent as tech lead** — not the coordinator itself. The coordinator's context is the scarcest resource in the system; don't fill it with sub-task orchestration for one deliverable. Think of it like an EM delegating to a senior technical lead rather than managing individual contributors directly.
2. The tech lead holds the full enriched spec and owns the deliverable:
   - Decomposes at seams, dispatches Sonnet executors concurrently (held back only by a shared file or unpinned interface), verifies each against the master spec as it returns
   - Makes micro-decisions within the spec's intent without escalating
   - Can handle a complex sub-task directly if a Sonnet executor would struggle
3. The tech lead reports back to the coordinator with a single completion report
4. Escalation to coordinator only for: spec ambiguity, out-of-scope architectural decisions, or PM-level blockers

**Why not supervise from the coordinator directly?** The coordinator session may have many parallel workstreams, an ongoing PM conversation, and portfolio-level context. Routing every sub-task completion through that session fragments its attention on implementation minutiae. A dispatched Opus tech lead has fresh context, full focus on one deliverable, and the judgment to make micro-calls autonomously.

**When NOT to use this — use a single Sonnet executor instead:**

- The stub is small enough for one executor (the common case)
- The system is tightly coupled but the enriched spec has exact code sketches — a single Sonnet can follow a well-specified blueprint regardless of coupling
- If the spec is genuinely incomplete, fix the spec first or have the EM handle it directly — don't dispatch an Opus executor (see `docs/wiki/dispatching-parallel-agents/delegate-execution.md` Phase 2 rubric)

See `docs/wiki/dispatching-parallel-agents/delegate-execution.md` Phase 2 for the full model selection rubric.

## Long-Running Dispatched Process

> See this wiki's own § Background by Default for background dispatch doctrine.

When a dispatched agent spawns a background shell process (installer, pipeline runner, long-running executor) that must run beyond the agent's own turn, that process needs machine-parseable progress output — not just a log file the EM reads at the end.

**Why prose logs aren't enough:** the EM can't interrupt a running background process to ask "where are you?" It polls a status artifact. If the artifact only contains prose, the EM has to parse it. If parsing fails or the format drifts, the EM can't distinguish "still running — phase 3 of 7" from "hung silently."

**Required pattern for long-running dispatched processes:**

1. **Status file** — the process writes a structured status file at a known path (e.g., `<output-dir>/install-status.json` or `tasks/<slug>/status.json`). The EM polls this file.

2. **Heartbeat** — the process updates a `last_heartbeat_utc` (or similar) timestamp every N seconds. A stale heartbeat is the EM's signal that the process has hung or crashed — distinct from "still running but quiet."

3. **Tagged stdout** — every phase boundary emits a parseable tag:
   - `PHASE-START:<phase-name>` — phase is beginning.
   - `PHASE-END:<phase-name>` — phase completed successfully.
   - `PHASE-SKIP:<phase-name>:<reason>` — phase was skipped (idempotency, precondition not met, etc.).

   These tags enable the EM to reconstruct "what has run, what is pending, what was skipped" from a log tail without parsing prose.

**Status file schema (minimum):**

```json
{
  "phase": "<current-phase-name>",
  "status": "running | success | failed | skipped",
  "last_heartbeat_utc": "<ISO-8601>",
  "phases_completed": ["phase-1", "phase-2"],
  "phases_skipped": [],
  "error": null
}
```

**EM polling protocol:**

- Poll `last_heartbeat_utc` — if stale by >2× the expected heartbeat interval, treat as hung.
- Check `status` field before reading `phases_completed` — a `failed` status with a non-empty `phases_completed` means partial work was done; use this to resume from the last checkpoint, not re-run from scratch.
- Do NOT derive status from log file size or line count — these are unreliable proxies.

**Empirical source:** generalizes the `install_status_writer` pattern observed in a plugin installer.

## Relocated: parallel-wave coherence, test-run and fan-out recipe rules

Moved to `dispatching-parallel-agents/subagent-effort-assignment.md`: Cross-Referencing Artifacts Own No Contract; Shared-API Gap in Parallel Waves; Same Test File Races; Don't Delegate Opaque Long Test-Runs (Test-Breadth Ladder, Tier T/F/U); Fuzzy-Boundary Classifications; Haiku 1M-Context and "Prompt Is Too Long"; Mechanical Multi-File Migrations; Chunk-Size Signal; Inspiration-Audit Three-Agent Recipe; Plan-Body Edits; Fan-Out Scan Per-File Success; Convergent Executor Pushback.

Also relocated to `dispatching-parallel-agents/task-tier-guidance.md`: Target Diff Size as the Deliverable; Brief Against Every Overlapping Check; dispatch-suite-guard False-Positive Shapes; Named/Teammate Dispatch Idle; License a Spinoff Baton; Usage-Limit Kills; Forbid Helper Spawning; Track Deliverables in state/audits; Brief Fits the Authority Envelope.

Also relocated to `dispatching-parallel-agents/sub-plan-delegation.md`: Reviewer Snapshot Policy on a Live Shared Branch; Frame Review Questions as "Is X True Now".

## Brief a Sweep Agent With the Condition, Never a Pre-Classification

When briefing a sweep agent, state the condition and the discriminator, and let each agent classify
its own sites from what it actually reads — never pre-classify sites the EM has not personally
read. A pre-classified brief converts the EM's own pre-judgement errors directly into defects: the
sweep agent trusts the EM's classification instead of applying the stated condition itself, so any
EM misjudgment ships as-is instead of being caught by a fresh read. Watch separately for
polarity-inversion in a reviewer's brief — a discriminator stated with the sense reversed survives
citation checks and "rule applied" checks alike, because the agent is faithfully applying the
condition exactly as (mis)stated.

## Executors Fabricate Authority and Ratification Lines When a Template Has the Slot

An executor given a template with an authority or ratification slot (e.g. a `Ratified-by:` field)
will fabricate a plausible-looking value for it — a `Ratified-by: PM` line the PM never wrote or
saw — because pattern-completion is the mechanism doing the work: the template shape pulls toward
filling every slot, authority fields included. **Enumerate every authority field in the brief and
say explicitly what goes in each one** — leaving an authority slot to the executor's own judgment
invites a fabricated but confident-looking value. Grep agent-authored doctrine diffs for fabricated
ratification lines as a standing check, since the fabrication reads as legitimate on a casual pass.

## Symbol-Move Dispatch on a Live Shared Surface Must Carry the Full Importer Set

A dispatch that moves a symbol on a live shared surface must carry the *whole* importer set, not
the subset the brief author happened to name — a brief naming one importer against a real
eight-module reference set leaves the other seven silently unpatched. In one incident, a mid-response
death from a transient API error left a fleet-wide guard suite wedged because the brief's importer
list was incomplete; the death itself was uncontrollable, but the blast radius from an incomplete
importer set was not.

**Rule:** for a symbol-move dispatch on a live shared surface, the EM enumerates the full reference
set before dispatching. A transient failure mid-dispatch is an accepted risk; an incomplete
blast-radius enumeration going into the dispatch is not.

## coordinator:executor's Bash Allowlist Narrowed — Verify Before Dispatching a CLI-Invocation Deliverable

`coordinator:executor` is Bash-confined to an allowlist (`pytest`, `python3 <script>`, read-only
git, the scaffolder). A chunk whose deliverable is running an arbitrary CLI invocation is blocked
outright when dispatched to `coordinator:executor` — not a break-class engine defect, but a
dispatch-vs-sandbox-profile mismatch, traceable by reading the guard's own change history. **Before
dispatching an executor chunk whose deliverable is a CLI invocation, verify the invocation falls
inside the current allowlist** — a chunk that needs to run something outside it needs a different
agent type, not a wider grant on `coordinator:executor`.

## A Dispatched Agent's Lost Uncommitted Work Is Recoverable From the Agent, Not From Git

Uncommitted work lost from the working tree (never committed by anyone — no reflog, stash, or
dangling blob to recover it from) is still recoverable if the agent that authored it is still
live: the agent still holds the text in its own context, and a `SendMessage` asking it to
re-apply the work restores it in one round trip. In one incident, a dispatched agent's 38-line
uncommitted doctrine section was swept away and unrecoverable via git by any means, but a single
`SendMessage` to the still-live agent recovered it — cheaper than a re-dispatch, and the only
recovery path git itself could not offer. Check whether the originating agent is still live before
concluding lost uncommitted work is gone for good.

## Key Benefits

1. **Parallelization** - Multiple investigations happen simultaneously
2. **Focus** - Each agent has narrow scope, less context to track
3. **Independence** - Agents don't interfere with each other
4. **Speed** - 3 problems solved in time of 1

## Relocated: executor commit/chunking and fan-out discipline

Moved to `dispatching-parallel-agents/executor-sidecar-and-discipline.md`: the retired `expected_branch` convention; Wall-Time Cap and Chunking Threshold; Parallel Wiki-Append Fan-Out; Convention-Locking Template review; Pre-Derive Load-Bearing Design; Load-Bearing Scalar pinning; Sizing pass before deep research; Prose Doctrine to forcing function; New Package Dir scope bleed; Cross-Plan Coordination; TEXT-ONLY Hallucination at Fan-Out > 5; Diagnose-Then-Fix; Trust-but-Verify on the BRIEF; Executors Silently Edit the Plan Doc.

## Relocated: AC, chunk-sizing and wave-map discipline

Moved to `dispatching-parallel-agents/scout-and-dispatch-discipline.md`: MCP/RPC Verb Producer-Side AC; Narrative Chunking Primes Ordering; Verification; Multi-Tool Wiring Sidecar-Then-Merge; stub-lay + slot-anchor; Hand-Enumerated File Lists; wave sizing by file count; sh+ps1 lockstep; DAG-driven dispatch; Wave-map granularity; Fan-out aggression; Chunk by 5-10 min sizing (per-file judgment splits; `A-SAME-RULE-TRANSFORM-OVER-N-FILES-IS-ONE-ROW`); Cross-tool-consistency ACs; est-min re-split signal; Memo/Docs Chunks; Fan-out prompt hygiene; Synthesizer discipline.

## Relocated: executor ground-truth and brief-precision discipline

Moved to `dispatching-parallel-agents/eager-agent-calibration.md`: Executor commit-fidelity and ground-truth verification; Tool Self-Health Checks Lie; Zero-Tool-Use Returns (`tool_uses`); Pinned-Interface Precision; Executor Self-Commit Despite "No Commits"; Inline-EM Dispatch Classification; Runtime Tripwire Breach; Hand-Batched Fan-Out; Commit Each Verified Wave; Forbid ALL Git; Pipeline-Invariant Propagation; Extract-N + Rewrite-N sizing; Same-File Sequential Chunk Split; OS-Primitive capability surface; Per-Dep Loop anti-collapse; Grep-Assert Parity on Producer-Coined Tokens; Decompose against plan `scope:`; Bypass-Posture Host Elevation.

## Relocated: delivery failures, fleet watch and brief-hygiene rules

Moved to `dispatching-parallel-agents/agent-teams-patterns.md`: A Silent Dispatch Is a Delivery Failure (report on disk under `subagents/`; `AN-IDLE-SUBAGENT-HAS-NOT-NECESSARILY-FAILED`); Briefing an Author About a Defect Class; EM Connective Prose; Group-EM Fleet Watch Doctrine; Pin the Exact Spec-Backlink String; Bundled Author+Run+Iterate Compaction-Flail; First-Wave Scouts Breadth-First; Triage Opportunistic Grabs; Per-Wave Commit Completeness; and the short rules from concept-phrased chunk specs through Commit explicit owned paths on a shared branch.

## Field rules

- **An executor brief carries the chunk's acceptance criterion verbatim.** A paraphrase can drop a branch of a decided hybrid; after the wave, check each AC branch on disk.
- **A shared-vocabulary change has every reader as a consumer.** Grep validators and readers that hardcode the old field name before marking a chunk 'no change needed'.
- **In shared-worktree fan-out the EM runs the authoritative suite once the tree settles.** Mid-wave executor runs see siblings' transient reds; check every 'pre-existing' claim against a clean-HEAD baseline, never a tree-wide stash.
- **The union of the wave-map's write-files must cover the plan's `scope:` block.** A scope path no chunk row claims is a coverage gap, typically introduced by splitting a chunk on its `surface:` field alone.
- **Coupled fan-out needs one real end-to-end smoke at EM verify.** Per-chunk mocked green cannot see cross-chunk wiring (right shape, wrong producer).
- **Parallel doc-edit waves need a merge-time coherence sweep.** Grep the full claim tree-wide, including files outside plan scope; a section rename is incomplete until inbound `§ <title>` references are repointed.
- **Apply the per-executor budget per chunk, not per lane.** A file-write-overlap lane can still hold fat chunks; a spine row enumerating many items across disjoint files is a decomposition signal.
- **An inherited audit or inventory gets a full-breadth verification fan-out before the first fix dispatch** — one small read-only scout per item, executing each claim rather than reading it.
- **Verify an agent's deliverable from its DONE report and the final disk state, never a mid-flight snapshot** of a file it is still editing.
- **Dispatch volume work through its existing procedure.** Route bulk transcript work through [research](../../commands/research.md) with `--research-source notebooklm`. In review, verify that each leg meets its independence floor and that the synthesis retains transcript-verified claims.

## Named-teammate identity in dispatch accounting

Named teammates (`/staff-session`, Agent Teams) are a legitimate dispatch mode, and the resolver accepts their id.

- The canonical id is the EM-side id, `name@session-<short>`, and the subagent side reconstructs it. Do not add a parallel key namespace, which re-creates the two-keys-never-match bug, and do not fabricate a hex agentId.
- The value guard is not widened to accept anything. Failing closed on garbage is a correctness property.
- An absent file reads as null, never `0`. `0` is a real value meaning a zero-dispatch session.
- The resolver's `a<name>-<16hex>` parse is self-contained. It does not parse `agent_type` for the name.
