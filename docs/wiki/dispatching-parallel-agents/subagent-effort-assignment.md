# Subagent Effort Assignment

> Why every agent in `coordinator/agents/` carries an explicit `effort:` value, what each one is
> set to, and the standing ceiling on raising it. The assignment is a deliberate choice recorded
> as data, not an omission left to whatever the session happens to default to.
>
> **The values themselves are not stated here — `coordinator/agent-effort-registry.yaml` holds
> them, and `coordinator/tests/test_agent_effort_registry.py` enforces them.** This page explains
> the reasoning; the registry is the source of truth. A table of per-agent values duplicated into
> prose is a table that goes stale silently, which is the failure this whole mechanism exists to
> end.
>

## The ceiling — standing PM ruling

**`low` and `medium` are the operating range. `high` requires dispensation. Nothing goes beyond
`high`, ever.**

`xhigh` and `max` are not options a frontmatter default may select, and not options the EM may
select at dispatch time either. This is a cost ruling, and it is not re-derivable from a
measurement — do not re-run an A/B against `max` to "check": the answer cannot change the policy,
so the data is unactionable by construction and only spends money. (A session that re-ran the A/B
against `max` anyway, and the PM's response to it, is why this paragraph exists.)

The reason the *default* matters so much: **`high` is already the Sonnet 5 session default.** An
agent with no `effort:` line is not neutral — it is silently running at the level that needs
dispensation. Setting the field is what makes the choice deliberate; that is why every agent carries one
rather than only the ones being moved.

## The field is honoured — verified empirically, 2026-07-27

`effort:` is a documented frontmatter field for subagent definitions (`low|medium|high|xhigh|max`,
"overrides the session effort level"). Documented was never the question — **observed** was.

Two things are worth carrying forward from proving it:

- **The invalid-value oracle proves nothing.** An agent with `effort: banana` loads, appears in the
  dispatchable roster, and dispatches successfully. There is no load-time or dispatch-time
  validation, so silence is consistent with both "read, then silently defaulted" and "never read."
  Don't spend a session on this oracle again.
- **The behavioural A/B is the real instrument, and it is runnable.** Two agent definitions
  differing only in `effort:`, one fixed reasoning-heavy prompt, compare subagent output tokens.
  Measured on the plugin agent-loading path: a ~28x spread between the low and high ends. The field
  is read and it is live.

**Run the A/B at `low` vs `medium`, not `low` vs `max`.** Both ends stay inside the sanctioned
range, and the yes/no signal is what the test is for. Reaching for the extreme buys a bigger margin
and a number nobody is allowed to act on.

### The hot-reload wall, and how to get around it

**Agent definitions are not hot-reloaded.** A newly-written `coordinator/agents/*.md` is not
dispatchable until the next session boot — dispatch returns `Agent type not found` with the file
plainly present on disk. This blocks any in-session probe of a new agent, by the EM or by a
dispatch-capable subagent alike, and it cost three separate failed attempts before being named.

The way through is that **a `claude -p` subprocess is a fresh boot.** Run the probe from a
scratchpad cwd against a throwaway plugin dir (`--plugin-dir`, minimal `.claude-plugin/plugin.json`
plus an `agents/` dir) so no hook fires against the live tree and no probe agent is ever written
into `coordinator/agents/`. Read `modelUsage` out of `--output-format json`: when the probe runs on
Sonnet and the parent on Opus, `modelUsage["claude-sonnet-5"].outputTokens` isolates the subagent's
own output cleanly. This generalizes to any "is this agent-definition field live?" question.

Corollary for probe hygiene: a probe agent must never reach a commit or an install —
`coordinator/agents/` is the live running plugin and percolates to the OSS mirror. The throwaway
plugin dir keeps that structurally impossible rather than relying on a delete-it-afterward note.

## Model and effort are one decision

Setting `model:` and `effort:` via separate passes lets nothing revisit one
when the other changes — promoting an agent's model carries its old effort along unexamined, and
no artifact notices. The registry records the pair together with the band that
justifies it, and the gate fails when frontmatter and registry disagree. The practical effect:
changing a model turns the suite red, and the only route back to green runs through the row where
model, effort, and rationale sit side by side.

**Effort is a property of the band, not of the agent.** Agents are grouped by the shape of the
work they do and the band carries the tier. To change one agent's effort you either move it to a
different band or argue the band — both visible edits. Hand-tuning a single agent's effort is
itself a gate failure, because that is precisely how the assignment drifted before.

## The pre-flight carve-out: overturned for corpus-matching, upheld for discovery

An earlier revision of this page explicitly REJECTED folding the semantic pre-flights into `low`,
on the grounds that their false-negative rate is what the review pipeline pays for. That reasoning
was sound but untested, so it was tested.

**Measurement.** Matched pairs of `sonnet`/`low` against `sonnet`/`medium` on
prior-art-style tasks built to have headroom: a corpus whose rules are worded differently from the
claims, containing a superseded document whose rule was reversed, scope-qualified rules that only
bite under a stated condition, and conflicts visible only by reading two documents together.

- `low` and `medium` both recovered **every** conflict, including **every** composite conflict.
- `low` cost roughly **half** as much and ran in roughly **two-thirds** the wall time.
- The only divergence was on a genuinely ambiguous claim, where `low` was less stable across
  repeats — it gave three different answers in three runs where `medium` gave one.

So the carve-out is **overturned for pre-flights that match a supplied corpus** (prior art,
coverage, documented API behaviour): the tier was not buying the false-negative protection it was
credited with. It is **upheld for the one pre-flight whose corpus is discovered rather than given**
— open-ended web research, where the judgment is in deciding what to go looking for, and where
this measurement does not transfer.

Read the instability finding honestly: `low` is equally accurate on decidable questions and
noisier on genuinely ambiguous ones. That is an argument for keeping judgment-shaped work at
`medium`, not an argument for paying `medium` on matching-shaped work.

## The assignment

Applied with judgment against the C2 buckets, not mechanically. Bands and per-agent rows live in
`coordinator/agent-effort-registry.yaml`; the reasoning for each band is stated inline there.

The bands, in the order they were reasoned about:

| Band | Effort | The work |
|------|--------|----------|
| `retrieval` | `low` | Run a tool or a query, normalize the output. The contract says "no opinions." |
| `scout` | `low` | Breadth-first location. Judged on coverage, not insight. |
| `aggregator` | `low` | Verbatim, no-rewrite assembly. A fixed-rule reduction (the weekly gate's `weekly-gate-synthesize.py`) is code, not an agent tier. |
| `preflight-matching` | `low` | Semantic matching against a **supplied** corpus. Retiered on the 2026-07-30 measurement above. |
| `preflight-openended` | `medium` | The pre-flight whose corpus is **discovered** — open-ended web research. |
| `apply` | `low` | Applies decisions made upstream and escalates disagreement rather than resolving it. |
| `execution` | `medium` | Writes to the tree against a spec; a miss lands in the repository. |
| `review` | `medium` | Reads a diff and decides what to surface. |
| `deep-specialist` | `medium` | Deep-reads an inventory and challenges peer claims; analysis is the deliverable. |
| `persona` | `low` | The Opus reviewer personas. Judgment is the whole deliverable; `low` is a cost-and-latency call, held because the measured medium gain was small (~0.06) and noisy. |
| `orchestrator` | `medium` | Sonnet-tier synthesizers and sweeps reconciling many workers into one artifact. Measured on opus: `medium` recall 0.640 vs `low` 0.493 (n=2 per arm, one task), at ~1.7x wall-clock; re-measure if the band's cost becomes material. |

Which agents sit in which band is the registry's business, not this page's. None above `medium`.

## Changing a level

- **Per-agent default** — edit the frontmatter **and the registry row together**. The frontmatter
  is what the harness reads; the registry is what records the decision. The gate fails if you move
  one without the other, deliberately: that split is the drift this mechanism exists to stop.
- **One exceptional dispatch** — the dispatch-time `effort` override is still available and is the
  right tool for a task that genuinely warrants more. It does not change the default.
- **Anything at `high`** — needs dispensation, per the ceiling above. Record why.

**Hold effort constant per agent rather than varying it per dispatch.** An effort change
invalidates the prompt-cache prefix, so churning the value costs cache re-creation on every flip.

## The model axis — measured 2026-09-19

This page states the *effort* axis in full; the sibling *model* axis (`model: mistral-large-4` on the
`persona` and `orchestrator` bands) went unmeasured until this pass. Full method, arms, and
per-row reasons: `docs/research/opus-model-tier-measurement/2026-09-11-opus-model-tier-measurement/synthesis.md`.

**`orchestrator` band — measured, STAYS on `opus`.** All three rows
(`research-synthesizer`, `structured-synthesizer`, `research-sweep`) share one band-level
result: `opus/low` beats both `sonnet` arms at matched effort on a real
reconciliation task, `opus/medium` is the ceiling, and blind judging ranks `opus/medium`
unanimous #1 on both surfaces measured. No `sonnet` arm is competitive at any effort tested.
This is a measured STAY, not an unexamined default.

**`persona` band — measured, STAYS on `opus`, and the stay is not this plan's to move
regardless of direction.** The persona-surface measurement (real code review, ten persona
contracts run as one surface) also reads STAY: both `opus` arms clear both `sonnet` arms on
recall and blind ranking, a narrower gap than the orchestrator surface but the same direction.
Independent of what the evidence found, every persona row's `description:` carries a literal
`Personas are Opus-only.` clause, pinned by
`coordinator/tests/test_boot_description_envelope.py :: test_persona_clause_within_first_1024_chars`
and restated by eight further doctrine surfaces — any model-tier move on this band needs that
clause and doctrine addressed first, which this page and this measurement do not do. 
**What the model-axis measurement does not cover:** every run was tools-denied, so nothing here
describes `ReportFindings`-mediated behaviour; and both real surfaces sampled are narrower than
each band's full remit. See the research record's "What this does not establish" section for the
full list, including the absent dollar-cost figure.

## Negative spec

This wiki does **not** cover context-pressure estimation or the 40/47 bands — see
`context-pressure-estimation.md`. The two mechanisms share an originating plan and
nothing else. Nor does it cover prompt *content* authoring, which is `prompt-authoring.md`; the
only overlap is that wiki's note that `effort` replaced the removed `budget_tokens` lever.

## Parallel Executors Authoring Cross-Referencing Artifacts Own No Contract By Default

**When fanning out a scaffold-executor and a code-executor (or any N executors whose outputs reference each other), the shared contract (build deps, include paths, type signatures at the seam) belongs in EVERY brief that touches it, not assumed by one — and when the host can't compile, the EM MUST verify cross-artifact coherence on return.**

Each parallel executor is blind to the others' output at authoring time. If Executor A authors a module scaffold (`.Build.cs`, dir layout) and Executor B authors code that imports from that scaffold, the cross-module include/link contract is owned by neither executor unless it is pinned verbatim in both briefs. On macOS hosts that cannot compile Unreal or Windows C++ in-process, there is no compiler to surface the gap at dispatch time — the EM is the verification layer.

**EM verify on return (no-compiler environments):**

- Grep that the `#include` path B authored resolves against what A's module exposes (Public dir, out-of-line symbol exports).
- Confirm B's Build.cs dep entry matches A's module name exactly.
- Check that any type B uses from A is actually declared in A's produced headers.

**Distinction from § Shared-API Gap in Parallel Waves.** That section covers the serial case — a shared helper not yet written that all executors try to create. This section covers the *parallel dispatch coherence-ownership* gap: two executors each writing their own file, where the outputs reference each other but neither brief specifies the seam. The fix is not a predecessor wave (the artifacts don't share a file) — it is pinning the cross-artifact interface in both briefs. (observed empirically.)

**A compiler/typecheck pass does not close this gap — a module can define a LOCAL copy of a sibling's type, or a vacuous test, and both stay green with zero end-to-end wiring.** When N executors build modules that reference each other's types/contracts, per-module typecheck and per-module tests can pass even though nothing yet exercises the wired path: one module re-declares its own copy of a sibling's exported type instead of importing it (the two silently drift), or a test asserts an invariant using an input that never triggers the real failure mode (e.g. a "no-op write" test that only ever pulls an empty result, so a real pull's `SQLITE_READONLY` never fires). The integration/review gate for a parallel fan-out of interdependent modules MUST exercise the WIRED end-to-end path per invariant, not just per-module units — treat "typecheck + tests green" as insufficient evidence when the invariant's actual failure mode is never triggered by any test in the suite. (observed empirically: clki-04.)

## Shared-API Gap in Parallel Waves

When a parallel wave dispatches executors that all call a shared helper that hasn't been written yet, the executors surface the gap as footprint violations — each tries to create or reference the missing surface and collides. This is the diagnostic signal, not a wave-sequencing failure.

**Rule:** Promote shared-API work to the predecessor wave. The shared surface must land and be verified before any consumer executor fans out. Never schedule shared-API work parallel-with-consumers — the writes will interleave against an absent contract.

**Diagnosis:** if a fan-out wave produces footprint violations across multiple independent executors touching the same path, the likely cause is a missing shared surface that each executor assumed was already present.

## Parallel Executor Fan-Out on Same Test File Races

When N parallel executors all edit the same test file, their writes interleave regardless of how disjoint the logical sections are. The result is a partially-written file where the last writer wins and earlier writes are silently lost. Standard worktree vs. same-worktree analysis (see § Worktree vs. Same-Worktree Dispatch) applies — but test files are a recurring collision point because executors often add test cases to a shared suite file rather than creating new files.

**Rule:** when dispatching parallel executors that all need to extend the same test file, choose one of:

1. **Per-class test files** — the cleanest break. Assign each executor its own test file; no overlap, no ceremony. This is the preferred approach when the test suite is new or the executor scope maps naturally to a class boundary.
2. **Serialize the test-file edits** — sequence the executors so each sees the previous executor's test additions before writing its own. Adds latency but eliminates the race for an existing test file that can't be easily split.

Do NOT dispatch N executors with "append to `tests/foo.test.ts`" in parallel. The overlap analysis in § EM File-Overlap Pre-Dispatch Pass applies — test files are files.

**Per-class test files break the race cleanly; sequential consolidation wave handles the shared suite.** When 3+ scanner-shaped waves each produce an independent test class, assign each its own `tests/test_<feature>_<scanner>.py`. A final consolidation wave (single executor, sequential) adds the end-to-end integration test to the shared file — the only append that can't be parallelized. Waves that share a test-file seam only in the consolidation step can run in parallel for the bulk of work. (observed empirically.)

## Don't Delegate Opaque Long Test-Runs — Background In-House + Branch-Check Before Dispatch

**Running a long test suite has no judgment content — don't delegate it; background and monitor it in-house.** A dispatched executor running a test suite runs opaque for 20-30 minutes, can't be interrupted, and may conflict with concurrent peer work on the same shared branch. Use `run_in_background` + Monitor instead, keeping results in hand for the fix-wave dispatch (where judgment actually is needed).

**Test-Breadth Ladder.** The rule above generalizes into three tiers, and who may invoke each:

- **Tier T — targeted.** A path-scoped invocation naming specific test files, directories, or node-ids that the caller authored or touched (e.g. `pytest coordinator/tests/test_parser.py`). Allowed to everyone, including subagents. Ungated.
- **Tier F — fast tier.** The repo's configured `fast_test_cmd`. Allowed to the top-level EM only, and only with a live authorization grant — the same grant Tier U requires below (an explicit PM grant, or the implicit grant held by a ceremony on the ratified list). Subagents must not invoke it. **`fast_test_cmd` must be a single command** — a ratified ruling, not an interim stopgap: multi-step logic belongs in a wrapper script that accumulates exit codes explicitly, which also avoids `&&`'s short-circuit-on-failure. Separately, the guard also enforces this today for chained values (`&&`, `;`, a pipe): the invocation guard's whole-string-vs-per-segment-argv comparison can never match a multi-segment value, so the EM's Tier-F invocation is denied as Tier U — don't reshape the command to dodge the deny. That guard-level enforcement fix is still pending; the shape rule itself is already settled.
- **Tier U — full suite.** The repo's configured `full_test_cmd`, or any unscoped runner invocation (bare `pytest`, `npm test`, `pytest <dir>` covering the whole suite). Allowed to the top-level EM only, and only with a live authorization grant — either an explicit PM grant, or the implicit grant held by a ceremony that structurally requires green (`/workday-complete`, `/workweek-complete`, `/merging-to-main`).

A dispatched agent gets exactly one rung: T. It never runs the fast tier and never runs the full suite — not "prefers not to," must not. A dispatch brief must never contain a Tier-F or Tier-U command; verification breadth above T is the EM's job, performed once, after the wave lands. **Per-chunk Tier-T verification and the wave-boundary Tier-U run are different obligations, and the second cannot be delegated into a chunk brief** — every chunk's own scoped-green reading can be individually true while the full suite is red commits later; the wave-boundary suite run is the EM's own obligation, exercised once after the wave, never assumed satisfied by the chunks' own T-level greens. **Concurrent suite runs are forbidden outright** — this is not merely slow: on a shared working tree, a test can read a source file mid-edit — transiently in a partial state — and assert against a constant HEAD already defines correctly, producing a fake failure that is a concurrency artifact, not a defect (a narrower, more severe variant: a test that opens a large native-backed store in-process while another session holds the write lock can abort the test runner process outright). Two agents running suites concurrently produce garbage, not signal.

**Check the shared branch before any dispatch.** Before dispatching any executor on the shared `work/{machine}/{date}` branch, run `git log --oneline` since session start. Adjacency on a shared branch is collision, not coincidence — a concurrent peer working the same surface invalidates the executor's baseline.

**Pickup-time reconcile has a short shelf life — re-ask at dispatch time, not only at pickup.** A reconcile done when a session picks up a baton goes stale within hours: an EM dispatched work a concurrent session had already landed, byte-identical, because "is this still mine to do?" was answered once at pickup and never re-asked before the actual dispatch. On a shared branch, re-run the `git log` check immediately before dispatch, not just at session start.

## Fan-Out Fuzzy-Boundary Classifications Must Be Pinned Verbatim in Every Brief

**Fan-out boundary classifications drift between workers and survive review — only executable assertions force the contradiction to the surface.** When a parallel wave classifies items (nodes, events, assets, layers) into categories, the category *definitions* must be pinned **verbatim** in every worker brief, not described in prose or referenced by name only. Prose drifts under paraphrase; verbatim pinning holds. Add a cross-worker consistency assertion to the regression net so future drifts surface at CI, not at reviewer-review.

## Haiku Subagents Do NOT Inherit the Parent's 1M-Context Flag

**Only Opus has a 1M-context tier.** A parent session running with the 1M-context flag does NOT pass that flag to Haiku subagents — Haiku operates at its standard context ceiling regardless of the parent's tier. This is distinct from the billing-gate bypass (Haiku bypasses the 1M-context billing gate that blocks Sonnet/Opus subagent dispatch) — the bypass is about *dispatch permission*, not *context window size*.

**Implication:** size Haiku dispatch prompts to fit within Haiku's actual context ceiling. A prompt that works when dispatched as Sonnet under a 1M-context parent may silently fail or be truncated when the same parent dispatches it as Haiku. Enumerate tool schemas and long context payloads carefully; lean on tool-bounded subagent types rather than catch-all dispatch when the prompt envelope is large.

## Mechanical Multi-File Migrations Fan Out, Never Serial

When migrating, renaming, or reformatting N files with the same mechanical transformation (move + path-update, rename + import-fix, format-convert), **fan out across files in parallel, never assign one executor to grind them serially**. One executor handed a list of 10 files and told "do each in sequence" accumulates context, extends its blast radius with every file, and degrades judgment as the window fills — the overload in slow motion.

The correct shape: break into file-bounded chunks of ≤5 files per executor, dispatch in parallel waves, EM commits serially after each wave. This is the mechanical-migration instance of the HARD RULE ("small-remit-and-many beats large-remit-and-one, every time"). Serial is correct only when files have a content dependency (file B imports the renamed symbol from file A and must see the updated name). Content-independent renames and format conversions have no such gate — parallelize by default.

## Haiku Dispatch on `claude` Catch-All Fails With "Prompt Is Too Long"

**Haiku scout/inventory dispatch on the `claude` catch-all subagent_type fails with "Prompt is too long" — the ~250-tool deferred-MCP schema surface overruns Haiku's system-prompt headroom; Sonnet is unaffected.** This is the same root cause as the `general-purpose` Haiku envelope ceiling: Haiku has no 1M context tier, so a parent session with a heavy MCP tool envelope (100+ deferred tools) pushes the effective system-prompt past Haiku's limit before the first tool call.

**Rule:** For Haiku scouts and inventory dispatches, default to a tool-bounded subagent type (`coordinator:repo-scout` or similar) rather than the `claude` catch-all. Reserve the `claude` catch-all for Sonnet/Opus dispatches where the context headroom is sufficient.

## Chunk-Size Signal — 14-Minute Single-Executor Run Is Under-Decomposed

**A 14-min single-executor run is the primary signal of under-decomposition.** The EM owns the gate-graph at dispatch time — split a plan "chunk" further when it spans multiple distinct surfaces or concerns. A chunk that touches 6 files across 3 concerns in ~14 min is at minimum 2-3 separate dispatches; "the plan called it one chunk" is not a reason to dispatch it whole. Target ~5-10 min on ONE coherent surface — 15 min is the hard ceiling, and a run approaching it (like this 14-min example) is already the signal to split; the plan's chunk boundaries are a starting point for the overlap/gate-graph analysis, not the final word. (git-root-resolution Wave 2.)

**Applies inside Workflow-script `agent()` phases too — an in-workflow phase that runs the agent >10 min compacts it and degrades results the same way an over-budget executor does.** Split the phase into a lean foundation dispatch plus parallel suites rather than one long `agent()` call. The one exception: a tightly-coupled shared file both suites would otherwise race on (e.g. a shared `conftest.py`) is authored whole by one agent rather than split, per § Coupling Rules Out Concurrency.

## Inspiration-Audit / "Compare to Upstream X" — The Three-Agent Fan-Out Recipe

For "compare our work to upstream X" / inspiration-audit tasks — auditing our coverage against an external reference system, skill suite, plugin, or body of prior art — the natural shape is a **three-agent parallel fan-out into a synthesizer**, not one agent grinding the comparison serially. The three reads are independent (disjoint sources, no write-overlap, none consumes another's output) so they parallelize freely under § Dispatch-Gate Taxonomy.

**The three parallel agents:**

1. **Upstream deep-read.** Read the full reference corpus — every `SKILL.md` (or equivalent unit) plus its assets — and extract what it does, its themes, and its coverage.
2. **Our-coverage audit.** Audit *our* coverage across the enumerated themes — which the upstream deep-read names, or which the brief pins — surfacing what we have, what we lack, and where we diverge.
3. **Prior-meta-research check.** Check what has *already been said* about this comparison (existing wikis, research docs, lessons, decision records) so the audit doesn't re-derive settled ground.

**The synthesizer.** A single synthesizer reads all three outputs **from disk** and writes the audit document, the relevant INDEX entry, and a recheck marker (`tasks/*-recheck-due-YYYY-MM-DD.md`) if the comparison should be revisited. Per § Synthesis Discipline it assesses/fills/frames — it does not re-author the three specialists' content.

**Disk-first hand-off is load-bearing here.** Each of the three agents writes its output to a known path and the synthesizer reads from disk, not chat. In the source run this kept TEXT-ONLY hallucination at zero (see `coordinator/snippets/disk-first-done-preamble.md`). When any of the three is a read-only auditor (Explore), persist its inline output EM-side at dispatch-completion (§ Read-Only Auditor Outputs Need EM-Side Persistence).

**Note on provenance.** The skill that originally embodied this recipe was retired; the *dispatch shape* is reusable and is documented here as a named fan-out recipe so future "compare to upstream" tasks reach for the three-agent-into-synthesizer shape rather than reinventing it.

## Plan-Body Edits Never Ride in an Executor Brief

Edits to a plan's own body (`docs/plans/*.md`) must be carved out of executor briefs at
brief-writing time, not discovered at dispatch time — `block-subagent-plan-body-write` denies a
plan-body edit from an executor identity correctly, but only after the brief has already been
written and dispatched, which is an expensive way to learn the routing. **Route plan-body edits by
job shape, not by naming the file as in-scope:** naming `docs/plans/<file>.md` as "your only write
scope" in an executor brief does not lift the guard, because the guard reads the dispatched agent's
*type*, not the brief's scope claim. A plan-body edit belongs to the enricher or the EM inline —
never an executor, however narrowly its brief is scoped.

## Fan-Out Scan Success Must Be Measured Per-File, Not Per-Batch

A fan-out scan/audit/sweep that reports success per-batch can hide near-total failure at the
per-file level: nine of nine batches "succeeded" while only 40 of 135 files were actually read.
Batch-level success is not file-level coverage — a batch can complete cleanly while most of the
files assigned to it were never touched.

**Rule:** verify fan-out coverage with per-file accounted-for records against fully-qualified
identifiers, and take the mechanical assigned-vs-covered set-diff — never trust a batch-level
"succeeded" count. This generalizes to any scan, audit, or sweep dispatched as a fan-out wave.

**A schema-valid subagent return can still be semantically empty.** A record that satisfies the
expected schema perfectly can still be a shape-valid junk record — present, well-formed, and
contributing nothing. Validate fan-out coverage against the *expected set* of what should have
been produced, not against the schema the returned records happen to satisfy; schema validity is
necessary, not sufficient, evidence of real coverage.

## Convergent Executor Pushback Signals a Spec Defect, Not an Executor Defect

When N independent executors dispatched off the same shared spec line all balk at the same
instruction, the convergence is itself the evidence — read it as confidence that the *spec* is
wrong, not that the executors are wrong. **Stop the wave and fix the shared spec** rather than
overriding, re-explaining, or replacing the pushing-back executors one at a time. Independent
agents converging on the same objection about the same line is a stronger signal than any single
agent's objection, and the correct response is to treat it as pointing at the spec.
