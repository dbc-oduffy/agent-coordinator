# Deep Research

> Referenced by `/deep-research`. This is a pipeline definition, not an invocable skill.

## Overview

- **Internet Research (Pipeline A v2.1):** Multi-source investigation. One Haiku scout and up to five Sonnet specialists produce JSON claims and Markdown summaries, challenge claims through mailboxes and rebuttals, then hand directly to the sweep for coverage, gap filling and framing.
- **Repo Research (Pipeline B):** Two size-derived scouts (Haiku small, Sonnet large), four Sonnet specialists and one synthesizer. The evergreen assessment stands alone. `--compare` adds a point-in-time comparison, `--deeper` a dependency-weighted repomap and `--deepest` post-synthesis atlas artifacts.

The EM scopes and fires one chatty background Workflow. Only the overseer returns to the EM. Workers use mailbox files. See `coordinator/docs/wiki/dispatching-parallel-agents/chatty-workflows.md` and `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/mechanical-vs-judgment.md` for all four pipelines (web, repo, structured, NotebookLM) and their measured cost floor. Use Haiku for mechanics, Sonnet for analysis and Opus for architectural judgment.

Announce the topic and whether this is repo assessment, assessment with comparison, or internet research.

## When to Use

Use repo research for architecture, reference implementations and design quality. Use `--compare` for port fidelity or unexpected runtime behavior. Use internet research for verified multi-source evidence, competing approaches, current practice or domain preparation. Use Context7 or a focused read for simple lookups.

## The One-Line Bug Principle (Comparison Mode)

Look for existing code with no caller, computed data routed to the wrong consumer, isolated mechanisms and configuration coincidences without enforcement. Compare end-to-end wiring against the reference.

## The Fix-Forward Default

Give each cross-checked finding a tier and effort estimate.

## Peer lens (opt-in)

A live peer of another model family (Codex, say) is an adviser colleague in research: the EM may consult one on a framing, a synthesis or a claim set, as an extra angle from a different training base. The contract is [Peer lens in pipelines](../../docs/wiki/cross-repo-communication/live-peer-consult.md#peer-lens-in-pipelines): opt-in per run, non-gating, report-only, silent when no peer is live. No stage here dispatches, waits on or consumes the consult, and the synthesis stands without it.

## Family binding (opt-in)

`coordinator/pipelines/stage-family-binding.yaml` binds scouts and research specialists to grok, each dispatched through `coordinator:family-stage-runner`. It applies only when the run's brief names the binding (`opt_in: per-run`); a brief that names none runs Claude as before (`A-STAGE-FAMILY-OVERRIDE-IS-OPT-IN-NEVER-DEFAULT`). A `BLOCKED` or `FAILED` record reruns that stage on Claude (`fallback: claude`), and the run records the rerun. No workflow script reads the binding yet, so the opting-in EM performs that rerun by hand until the engine seam lands.

---

# Pipeline B: Repo Research (chatty Workflow)

## Architecture

```
EM: Scope (define 4 chunks) → Fire Workflow → FREED → [notification] → Cleanup
                                │
                                ├── 2 size-derived scouts (2 chunks each, parallel, no blockers; Haiku small / Sonnet large)
                                │   Map target repo files + identify comparison files (if --compare)
                                │   Write to: {chunk-letter}-inventory.md
                                │
                                ├── 4 Sonnet specialists (one per chunk, start after BOTH scouts return)
                                │   Deep-read repo (assessment) + compare against project (if --compare)
                                │   Write to: {chunk-letter}-assessment.md + {chunk-letter}-comparison.md
                                │
                                └── 1 synthesizer (overseer; starts after all specialists return)
                                    Cross-reference, produce ASSESSMENT.md + GAP-ANALYSIS.md (if comparison)
```

**Roster:** 2 + 4 + 1 = 7 agents across serialized stages.

**Why 4 chunks:** a bounded fan-out of 4 specialists keeps concurrent callers and rebuttal continuations small. If a repo naturally has 5-6 areas, the EM merges smaller ones.

**Why 2 scouts, not 1:** Parallelism. Two Haiku scouts inventory the repo in half the time. Each scout gets 2 chunks. The even split is simple and predictable.

**Why specialists wait for BOTH scouts:** Cross-subsystem connections. Scout 1's chunks may have data flow into scout 2's chunks. Specialists need the COMPLETE inventory to understand these connections.

## Stage Order

```
Scout 1 (chunks A, B) ─┐
                        ├──→ Specialists A, B, C, D (parallel) → rebuttal continuations
Scout 2 (chunks C, D) ─┘                │
                                         └──→ Synthesizer (overseer)
```

- **Scouts → Specialists:** the script awaits both scouts' `parallel()` before dispatching specialists. No messaging — the return is the signal.
- **Specialists → Synthesizer:** the script awaits the specialists and one rebuttal round (continuations for specialists with unread mailbox lines), then dispatches the synthesizer. No `blockedBy`, no DONE messages.

## Phase 0: Scope Definition (EM Direct)

**Model:** EM (Opus). **Time:** ~5 min (~7 min with `--deeper`).

1. Read the README, pin the version
2. Survey repo structure (2-3 `ls` commands + file count estimates)
2b. If `--deeper`: generate dependency-weighted repomap via import extraction + cross-reference counting. Writes `{scratch-dir}/repomap.md`. Skipped if import graph is too thin (<5 files with 2+ refs).
3. Define exactly 4 domain-aligned chunks (informed by repomap centrality data if `--deeper`)
4. Assign chunks to scouts (A+B to scout 1, C+D to scout 2)
5. Estimate file counts per chunk (tripwire for specialist quality recovery)
6. Write focus questions
7. If `--compare`: identify domain keywords for comparison file identification
8. Ask PM for timing preferences

**Output:** `{scratch-dir}/scope.md`

## Phase 1: File Inventory (Haiku scouts, parallel)

**Model:** Haiku. **Count:** 2 scouts, 2 chunks each. **Timing:** Ceiling 5 min.

Each scout reads every file in its chunks and produces structured inventory:
- File path, line count, key structs/functions with signatures
- Actual numeric constant values
- Data flow: what each function consumes, produces, who calls it
- Cross-subsystem connections
- If `--compare`: comparison file candidate mapping (glob project → match → map)

Reserve five minutes for exhaustive repo inventory versus the three-minute web scout ceiling. Tighten the repo ceiling only after consistently faster dry runs.

**Output:** `{scratch-dir}/{chunk-letter}-inventory.md` (one per chunk, two per scout)

## Phase 2: Analysis (Sonnet specialists, parallel)

**Model:** Sonnet. **Count:** 4 specialists (one per chunk). **Timing:** Floor 5 min + 3 files; ceiling 15 min.

Each specialist:
1. If `--deeper`: reads the repomap first (structural importance lens)
2. Reads the scout inventory for their chunk
3. Deep-reads the most important files (using inventory as map, prioritized by repomap if available)
4. Analyzes architecture, patterns, data flow, strengths, limitations
5. Cross-pollinates with peers through mailbox files (max 3 lines per peer)
6. If `--compare`: reads project files identified by scout, produces comparison artifact
7. Self-governs timing (floor/diminishing returns/ceiling)
8. Converges: writes output and returns; the script starts the synthesizer after the stage

**Quality recovery for thin scout output:** If inventory lists fewer files than `[EXPECTED_FILE_COUNT]`, specialist uses Glob to discover additional files and budgets 3 extra minutes for self-directed discovery.

**Dual output:**
- Assessment artifact (`{chunk-letter}-assessment.md`): Always. Repo on its own merits.
- Comparison artifact (`{chunk-letter}-comparison.md`): Only if `--compare`. Gap analysis per chunk.

Assessment is written FIRST, comparison SECOND. The assessment stands alone.

## Phase 3: Synthesis (synthesizer)

**Model:** Sonnet. **Input:** All specialist assessments + comparisons (if any).

Cross-references all findings and produces:
- **ASSESSMENT.md** (always) — evergreen document describing the repo on its own terms
- **GAP-ANALYSIS.md** (if `--compare`) — point-in-time comparison with tiered findings

**Output format:** Inline in `repo-synthesizer-prompt-template.md`.

## Phase 3.5: Atlas Generation (only if `--deepest`)

**Model:** Sonnet (plain subagent, outside the Workflow). **Input:** All scout inventories, specialist assessments, synthesis, repomap.

After synthesis completes, the EM dispatches a Sonnet subagent that produces 4 atlas artifacts from the research findings:
- **File index** — every file → system (chunk) mapping
- **System map** — ASCII connectivity diagram
- **Connectivity matrix** — cross-system dependency counts
- **Architecture summary** — per-system details with YAML metadata

Systems = EM-defined chunks. Atlas from assessment data only (no comparison data). Atlas failure is non-blocking — assessment is committed regardless.

**Timing:** 10-minute ceiling with self-timing.

## Phase 4: Cleanup (EM)

1. Verify synthesis has substantive content
2. If `--deepest`: verify atlas artifacts, copy to output directory
3. Commit
4. The paper trail stays in `{run-dir}/workdir/`; nothing moves out of the run dir
5. Delete scratch directory contents the run does not keep
6. Present executive summary to PM (mention atlas artifacts if `--deepest`)

## Protocol and Templates

- **Team protocol:** `repo-team-protocol.md` — stage order, mailboxes, timing, comparison mode, deeper/deepest modes
- **Scout prompt template:** `repo-scout-prompt-template.md` — file inventory + comparison file identification
- **Specialist prompt template:** `repo-specialist-prompt-template.md` — dual-output analysis + return-value convergence
- **Synthesizer prompt template:** `repo-synthesizer-prompt-template.md` — synthesis with Phase 4 template reference
- **Atlas prompt template:** `repo-atlas-prompt-template.md` — post-synthesis atlas generation (`--deepest` only)
- **Scout agent:** `agents/repo-scout.md` — Haiku, Read/Glob/Grep, no mailbox
- **Specialist agent:** `agents/repo-specialist.md` — Sonnet, Read/Glob/Grep + mailbox files
- **Synthesizer agent:** `agents/research-synthesizer.md` — Sonnet, shared with Pipeline A

---

# Pipeline C: Structured Research (chatty Workflow)

## Architecture

```
EM: Read spec → Pre-process into scout-brief.md → Fire Workflow → FREED
                  │
                  ├── 1 Haiku scout (reads scout-brief.md, maps findings to schema fields)
                  │   Writes per-topic: {scratch-dir}/{subject}-scout-{topic_id}.md
                  │
                  ├── 1-5 Sonnet verifiers (1 per topic, start after scout returns)
                  │   Verify claims, compare against existing data, produce schema field tables
                  │   Writes: {scratch-dir}/{topic_id}-findings.md
                  │
                  └── 1 synthesizer (overseer; starts after all verifiers return)
                      Cross-topic reconciliation, schema validation, YAML/JSON output
```

**Roster:** 1 + N + 1 where N = topic count.

**Key difference from Pipeline A:** The EM pre-processes the spec YAML into a flat `scout-brief.md` because Haiku cannot reliably parse complex YAML. Quality gates from the spec are embedded directly in verifier prompts — self-validation replaces orchestrator re-dispatch.

## Phase 0: Spec Pre-Processing (EM Direct, ~1 min)

1. Read spec YAML and existing data for subject
2. Compare existing data against output_schema — identify gaps
3. Write `{scratch-dir}/scout-brief.md` with flattened topics, search domains, focus questions, schema field targets
4. Extract gate rules for embedding in verifier prompts
5. Ask PM for timing preferences

## Phase 1: Discovery (Haiku scout)

**Model:** Haiku. **Timing:** Ceiling 3 min.

Scout reads scout-brief.md, executes searches per topic, maps findings to schema fields, writes per-topic discovery files. Same mechanical rules as Pipeline A scout.

## Phase 2: Verification (Sonnet verifiers, parallel)

**Model:** Sonnet. **Timing:** Floor 5 min + 5 sources; ceiling 15 min.

Each verifier:
1. Reads scout's per-topic discovery
2. Deep-reads recommended sources via WebFetch
3. Verifies or refutes claims
4. Compares against existing subject data (CONFIRMED/UPDATED/NEW/REFUTED)
5. Structures output as schema field table
6. Self-checks acceptance criteria AND gate rules (embedded in prompt)
7. Cross-pollinates with peer verifiers through mailbox files
8. Converges and returns; the script starts the synthesizer after the stage

## Phase 3: Synthesis (synthesizer)

**Model:** Sonnet. **Input:** All verifier schema field tables.

Produces:
- Schema-conforming YAML/JSON matching the spec's `output_schema`
- Annotations table (field → source → confidence → notes)
- Cross-topic reconciliation table (where verifiers conflicted)
- Gaps remaining table (unfillable fields with reasons)

## Phase 4: Validation + Cleanup (EM)

1. Read synthesizer output
2. Validate schema conformance before archival
3. If validation fails: fire a continuation synthesizer whose brief carries the corrections
4. If passes: update manifest, commit, archive, present to PM

## Protocol and Templates

- **Team protocol:** `structured-team-protocol.md`
- **Scout prompt template:** `structured-scout-prompt-template.md`
- **Verifier prompt template:** `structured-verifier-prompt-template.md`
- **Synthesizer prompt template:** `structured-synthesizer-prompt-template.md`
- **Scout agent:** `agents/research-scout.md` (reused from Pipeline A)
- **Verifier agent:** `agents/research-specialist.md` (reused from Pipeline A)
- **Synthesizer agent:** `agents/structured-synthesizer.md` (new — schema-conforming output)

---

# Code-Comparison Mode (single-agent fan-out, NOT a Workflow pipeline)

> Market-intel input: one structured record per `(subject, competitor, axis)`. Pipeline B's `--compare` instead produces a prose gap analysis.

## Architecture

```
Invoker: supplies subject repo + peer/competitor code target + axis list
                  │
                  └── 1 self-contained Sonnet agent (fan-out dispatch, NOT a Workflow stage)
                      Reads both targets axis-by-axis, compares, writes structured
                      comparison records directly to disk. No scout, no specialist
                      stage, no synthesizer — the agent does the whole job alone.
```

Route `--code-compare <peer-target> --axes <axis-list>` through `repo-driver.md` § Mode Dispatch — `--code-compare`. Skip Workflow Steps 1–7.5. Compare only invoker-supplied axes. `--compare` alone still routes to Pipeline B.

**What the agent does:**
1. Reads the subject repo and the peer/competitor code target
2. For each invoker-supplied axis, compares peer state against subject state
3. Emits one structured record per `(subject, competitor, axis)` — record shape, negative-specs
   (no `competitor_uid`, no CONFIRMED/UPDATED/NEW/REFUTED classification), and `SourceRef` usage
   are defined in `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/code-comparison-record-schema.md`
4. Writes the output file itself — no downstream synthesis step in this pipeline's scope

**Prompt template:** `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/code-comparison-agent-prompt-template.md`
— fill in the bracketed fields (subject repo, peer target, axis list) and dispatch as a single
`Agent(...)` call (fan-out shape), not via a Workflow script. The output path is bound,
not an EM fill-in — see `repo-driver.md` § Mode Dispatch — `--code-compare` step 2:
`<content-root>/state/emissions/code-comparison/{run-id}.yaml`.

**Record schema:** `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/code-comparison-record-schema.md`
— shares the `SourceRef` shape with `spec-format.md` (same vocabulary, not forked).

Market-intel resolves `peer_ref` to `competitor_uid`, applies CONFIRMED/UPDATED/NEW/REFUTED and populates the `intelligence[]` envelope. Emit only the neutral handoff records.

---

# Pipeline A: Internet Research (chatty Workflow)

## Architecture (v3.0)

```
EM: Phase 0 (scope) → Fire Workflow → FREED → [notification] → Decision gate
                        │
                        ├── 1 Haiku scout (read queries from scope.md, build source corpus)
                        │
                        ├── up to 5 Sonnet specialists (one per topic, start after scout returns)
                        │   Deep-read sources, verify, challenge peers via mailboxes, rebuttal round, output structured claims + summary
                        │
                        └── 1 sweep (overseer; starts after specialists and rebuttal return)
                            Adversarial coverage check → gap-fill research → exec summary + framing
                            Writes structured gap report with YAML severity scores

                  ──── Decision Gate (EM) ────
                  │                           │
          coverage_score >= 4           coverage_score <= 3
          high_severity == 0            OR high_severity >= 2
                  │                           │
                  ▼                           ▼
            Step 7: Finalize          Step 6.6: Pass 2 (Deepening)
                                              │
                                              ├── 0-1 Haiku scout (new queries if needed)
                                              ├── 1-3 Sonnet gap-specialists (per gap cluster)
                                              └── 1 sweep (merge mode → delta)
                                              │
                                              ▼
                                        Step 7: Merge + Finalize
```

**Key design decisions (v3.0):**
- **No consolidator.** v2 had a Sonnet consolidator between specialists and sweep — it became a bottleneck (empirically 4 min slower than the sweep). Specialists own their fidelity via adversarial peer interaction; the sweep reads their outputs directly.
- **Structured specialist output.** Specialists write JSON claims (`{LETTER}-claims.json`) + markdown summary (`{LETTER}-summary.md`). Primary reader is the EM (Opus), not humans.
- **Adversarial specialists.** Challenges are expected, not just permitted. Unresolved challenges produce `[CONTESTED]` claims with both sides' evidence.
- **Sweep phased discipline.** Three explicit sequential phases: (1) assess all claims + emit gap report, (2) fill gaps via web research, (3) frame with exec summary + conclusion.
- **Iterative deepening.** After pass 1 completes, the EM reads the sweep's structured gap report (YAML severity scores + Gap Targets table). If significant gaps remain (high_severity >= 2, or coverage_score <= 3), the EM fires a smaller second Workflow (1-3 gap-specialists + merge-mode sweep) for targeted follow-up. Hard cap at 2 passes. Pass 2 failure is non-blocking — pass 1's output is already complete. `--shallow` flag skips the decision gate.
- **Deferred to v2.3:** Citation-first synthesis, fail-and-retry on weak retrieval.

## Phase 0: Research Framing (EM Direct, ~5 min)

1. Define 3-5 topic areas to investigate
2. Write focus questions for each topic
3. Craft search queries for the scout (3-5 per topic, including adversarial)
4. Ask PM for timing preferences
5. Write scope to `{scratch-dir}/scope.md`

Default 4 topics.

## Phase 1: Source Discovery (Haiku scout)

**Model:** Haiku. **Timing:** Ceiling 3 min.

Scout reads search queries from scope.md, executes via WebSearch, vets accessibility via WebFetch, writes shared corpus to `{scratch-dir}/source-corpus.md`.

## Phase 2: Analysis (Sonnet specialists, parallel)

**Model:** Sonnet. **Timing:** Floor 5 min + 5 sources; ceiling 15 min.

Each specialist:
1. Reads shared corpus, identifies sources relevant to their topic
2. Supplements with own WebSearch if corpus is thin
3. Deep-reads top sources via WebFetch
4. Verifies claims, resolves contradictions
5. Cross-pollinates AND challenges peers through mailbox files (adversarial interaction expected), answering challenges in the rebuttal round
6. Outputs structured claims JSON + markdown summary
7. Self-governs timing, converges, returns

## Phase 3: Sweep

Three explicit sequential phases:
1. **Assess:** Read all specialist claims, compare across specialists for contradictions, identify absent claims. Emit gap report.
2. **Fill gaps:** Research gaps via WebSearch/WebFetch. Investigate cross-topic connections and negative space.
3. **Frame:** Write exec summary, conclusion, advisory (if beyond-scope).

## Phase 4.5: Iterative Deepening (v2.2, conditional)

**Trigger:** After Phase 4 (pass 1 completion), the EM reads the gap report's YAML front-matter and evaluates deepening criteria. Skipped if `--shallow` flag was passed.

**Decision criteria:**
- DEEPEN if: `high_severity_gaps >= 2`, `contested_unresolved >= 1` (material), or `coverage_score <= 3`
- SKIP if: `high_severity_gaps == 0` AND `coverage_score >= 4`

**If deepening:**
1. EM clusters HIGH/MEDIUM gaps from the Gap Targets table into 1-3 specialist assignments
2. Fires the pass-2 Workflow: 0-1 scout + 1-3 gap-specialists + 1 merge-mode sweep
3. Gap-specialists use the `gap-specialist-prompt-template.md` — receive pass 1 findings as context, fill specific gaps
4. Sweep operates in merge mode — produces `deepening-delta.md` (structured delta, not a full document)
5. EM merges delta into pass 1's synthesis, strips provenance markers, produces seamless final document

**Pass 2 timing:** Gap-specialists use tighter timing (floor 3 min/3 sources, ceiling 8 min) since scope is narrower than pass 1.

**Depth limit:** Hard cap at 2 passes. Pass 2's remaining gaps go into "Open Questions," not a pass 3.

**Non-blocking:** Pass 2 failure doesn't invalidate pass 1's output. If all gap-specialists fail, the EM finalizes with pass 1's synthesis as-is.

## Protocol and Templates

- **Team protocol:** `team-protocol.md` — stage order, mailboxes, the engine-emitted fire, adversarial challenges, convergence
- **Scout prompt template:** `scout-prompt-template.md` — web search + accessibility vetting
- **Specialist prompt template:** `specialist-prompt-template.md` — structured claims + adversarial mailbox exchange
- **Gap-specialist prompt template:** `gap-specialist-prompt-template.md` — pass-2 gap-focused specialist variant with Prior Findings, tighter timing, D-prefixed claim IDs
- **Scout agent:** `agents/research-scout.md` — Haiku, WebSearch/WebFetch
- **Specialist agent:** `agents/research-specialist.md` — Sonnet, WebSearch/WebFetch + mailbox files
- **Sweep agent:** `agents/research-synthesizer.md` — Sonnet, shared with Pipeline B

---

## Working Directory

Both pipelines write only inside the run dir `{run-dir}` = `docs/research/<topic>/<YYYY-MM-DD>-<run-slug>/`. Run ID format: `YYYY-MM-DD-HHhMM`; the run-slug is the lowercased `HHhMM` plus a short slug.

Fixed children of `{run-dir}`: `synthesis.md` (the deliverable), `trail.yaml`, `verdict.md` (spike class), `outputs/` (further committed outputs: claims pair, gap report, run record, coverage audit), `workdir/` (scratch).

Throughout this document, `{scratch-dir}` is an alias for `{run-dir}/workdir`. The workdir is created inside the run dir and stays there after completion; there is no archive move.
