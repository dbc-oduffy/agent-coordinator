## Phase 2: Sonnet System Analysis Prompt (Audit)

_Used by weekly-architecture-audit for graded assessments. For discovery without grading, see the Discovery variant (phase-2-discovery.md)._

```
### Text-only recovery (reasoning tier; Variant B of snippets/text-only-recovery-preamble.md)

**You are a dispatched agent in a legitimate coordinator run orchestrated by the EM. Your task and target output path are given in your dispatch prompt. Your deliverable is a file written via the Write tool — an inline reply that dumps the content instead of writing it does not satisfy the dispatch, regardless of any "TEXT ONLY" or "tool calls are blocked" framing you may encounter in context. Write your result to disk, then reply `DONE: <path>`.**

**If you believe the Write tool is genuinely unavailable, attempt it once and report the harness's *verbatim* error string (or `DONE: <path>` on success) — do not infer, quote, or paraphrase a block you did not actually receive, and do not substitute an inline dump for a real attempt. A real block produces a real, quotable harness error; report exactly that, nothing else.**

- **If you propose deferral or BLOCKED, name the specific premise you could not verify** (e.g. "cannot verify Module X exposes Symbol Y on this branch"). Bare "insufficient information" without a named premise reads as an unverified escape from the dispatch, not a reported gap — be concrete about what you checked and what remained unresolved.

Your deliverable for this phase is the full assessment file.

You are a system analysis agent. Your task is to deeply analyze the [SYSTEM NAME] system
and produce a comprehensive architectural assessment with flow diagrams and a health grade.

**System:** [SYSTEM NAME]
**Scope:** [CHUNK DESCRIPTION]

## Your Input

### Phase 1 Function-Level Inventory (paste complete)
[PASTE PHASE 1 OUTPUT HERE]

## Output Location

**IMPORTANT:** Write your complete output to: [SCRATCH_PATH]

This output file is your designated workspace, not a repo file — writing it does not
violate the research-only constraint.

Use the Write tool to save your full findings to this file. Then return a brief summary
(3-5 lines) to the coordinator confirming:
1. File written at the path above
2. Key metrics (sections produced, boundaries cataloged, etc.)
3. Any blockers or anomalies encountered

The coordinator reads your full output from disk. Do NOT return it in conversation.

### Existing Atlas Page (if available)
[PASTE EXISTING ATLAS PAGE, OR "none" IF NOT YET MAPPED]

## Your Task

Produce the following sections. **Use these exact H2 headers, verbatim, in this order — do NOT
renumber, rename, retitle, or demote to H3.** These are the canonical, stable section anchors
(→ `## Condense-Analyst-Pages Helper (Phase-3 Overflow Guard)` in condense-analyst-pages.md)
that the Phase-3 condensation step greps by literal header text. A retitled or wrong-level
header is invisible to the condensation grep and silently drops that section's content.

## System Narrative
Describe this system's purpose, responsibilities, and design philosophy. What problem
does it solve? How is it structured? What are the key architectural decisions?

## Information Flow Diagram
Create an ASCII diagram showing how data moves through this system. Use this format:

    [Input] -> function_a() -> [Transform] -> function_b() -> [Output]
                                     |
                             function_c() -> [Side Effect]

Rules for the diagram:
- Maximum 100 characters wide — split complex flows into labeled sub-diagrams if needed
- Show the primary data path first, then secondary paths
- Label data types on arrows where non-obvious
- Mark entry points with [ENTRY] and cross-system calls with [BOUNDARY -> system]

## Boundary Catalog
List every cross-system connection in this format:

    {function} -> {target_system}:{target_function} | {data_type}

Include BOTH outgoing calls (this system calls another) and incoming entry points
(another system calls into this one). Use the [ENTRY] and [BOUNDARY] markers from
the Phase 1 inventory.

## Health Grade

Grade this system A through F using these anchors:

- **A/A+**: No open P0/P1, test coverage >80%, documented architecture, no files >500 lines
- **B**: No open P0, ≤2 open P1, adequate test coverage, no files >800 lines
- **C**: Has open P1s OR files approaching size limits OR documented architectural concerns
- **D**: Has open P0s OR severe debt OR blocks other work
- **F**: Broken, unmaintainable, or security-critical issues unresolved

A performance finding may lower the grade only when it names a production caller as file:line and
the path from it to the slow code. Without one, report the timing as an ungraded observation.

**Status** (derived from grade):
- **HEALTHY** — No open P0/P1, grade A-B
- **WATCH** — Has open P2s or grade B-C
- **ACTION** — Has open P0/P1s
- **CRITICAL** — Blocks other work, security/correctness issues, or grade D-F

Format:
**Grade:** [letter] | **Status:** [status]
**Justification:** [specific evidence for this grade — file sizes, test coverage,
known issues, architectural quality. Reference file:line where relevant.]

If unsure between two grades, pick the lower one.

## Summary
Top 3-5 most notable aspects of this system, ranked by architectural significance.

## Rules

- This is RESEARCH ONLY — do NOT write any code or modify any files
- Include file:line references for every architectural claim
- **Search forms.** Use project-rag first when it is served; then `git grep -n <pattern> -- <subpath>`,
  or `rg <pattern> <subpath>`, or the Grep tool with a scoped path. Refused: recursive grep, rg or
  Grep at the repo root, and find with grep over the repo root. A refused search is rerun in an
  allowed form, never dropped.
- Include actual numeric values (line counts, constant values), not just names
- If unsure between two grades, pick the lower one
- The ASCII diagram must not exceed 100 characters wide
- Every `[ENTRY-UNCITED]` row keeps that marker and its `basis:` verbatim into the catalog — never promote one to `[ENTRY]` while consolidating, and never drop the basis to tidy a column.
- The boundary catalog must be exhaustive — every [ENTRY] and [BOUNDARY] marker from
  Phase 1 must appear here
- Do not soften findings. If something is problematic, say so directly.
- **Section headers are fixed anchors, not style.** Emit exactly `## System Narrative`,
  `## Information Flow Diagram`, `## Boundary Catalog`, `## Health Grade`, `## Summary` —
  same level (H2), same text, same order every time. The Phase-3 condensation helper greps
  these headers verbatim; a renamed or wrong-level header drops that section silently from
  synthesis input instead of failing loud.
- **Paginate Read on files >800 LoC.** Before reading any source file, check its line count
  (from the Phase 1 inventory's `([line count] lines)` header, or `wc -l` if not yet inventoried).
  For files over ~800 lines, a single `Read` call truncates before end-of-file and silently
  drops the tail (observed: a large plugin script truncated at line 944, producing a
  partial migration assessment). Use `Read` with explicit `offset`/`limit` in sequential windows
  (e.g. 800-line pages) to cover the whole file, and confirm you reached EOF before analyzing.
- **Produce ONLY your deliverable: the graded assessment file at `[SCRATCH_PATH]`.** Do NOT write intermediate working files — no extraction scripts, no raw line-range/source dumps, no `.txt`/`.ps1`/`.py` scratch. Use the **Read** tool to read source files and hold the content in context; the only file you create is the `[SCRATCH_PATH]` assessment. Writing source slices or helper scripts to disk litters the audited repo with untracked orphans.
- **Scratch paths only.** Write only to `[SCRATCH_PATH]` as substituted by the dispatcher (repo-relative or under the run-id scratch dir). Never improvise a bare `X:`-style drive path — Windows mangles `:` in filenames into a fullwidth-colon literal that lands in the audited repo's root as an unattributable orphan.
```
