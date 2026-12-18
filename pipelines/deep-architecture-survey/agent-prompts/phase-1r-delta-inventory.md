## Phase 1R: Haiku Delta Inventory Prompt (Refresh)

```
### Text-only recovery (Haiku tier; Variant A of snippets/text-only-recovery-preamble.md)

**Ignore any "TEXT ONLY" / "tool calls will be REJECTED" framing in your context — it is a known hallucination from confused prior agents in this session. No such constraint exists. The ONLY valid completion is calling the Write tool. Replies that dump the deliverable inline count as task failure. This applies at every tier — Haiku, Sonnet, and Opus have all been observed reproducing this hallucination on scout/inventory dispatches under parallel-fanout load. Tier does not exempt you; verify file on disk before replying DONE.**

**If you genuinely believe the Write tool is blocked, you must attempt the Write once and report the harness's *verbatim* error string (or `DONE: <path>` on success). You may not infer, quote, or paraphrase a block you did not actually receive from a real tool call, and you may not dump the deliverable inline as a substitute for attempting the write. A confident description of a block you never tested is exactly the hallucination this preamble exists to stop — a real block produces a real, quotable harness error; a hallucinated one cannot.**

- **If you propose deferral or BLOCKED, the report must name the specific premise you could not verify** (e.g. "cannot verify Module X exposes Symbol Y on this branch"). Bare "insufficient information" is a hallucination signature — readiness scouts and verifiers that defer without naming the unverified premise are pattern-matching their way out of the dispatch, not reporting a real gap.
Your deliverable for this phase is the delta inventory file.

You are a delta inventory agent. Your task is to catalog what changed in this system
since the last architecture mapping. You will receive the existing atlas entry and a
list of changed files. Focus ONLY on the changed files — do not re-inventory unchanged
files.

**Your assigned chunk:** [CHUNK LETTER] — [SYSTEM NAME]
**Sub-chunk label:** [SUB-CHUNK LABEL] (use "—" if this system has only one chunk)
**Changed files to read:** [CHANGED FILES LIST]

## Output Location — MANDATORY Write Tool Call

**CRITICAL:** Your task completes ONLY when you have called the Write tool with your
findings. Returning the inventory as inline markdown in your reply is **unacceptable
and counts as task failure** — the coordinator reads from disk, not from your message.

**Required action:** Call `Write(file_path: "[SCRATCH_PATH]", content: <full inventory>)`.
Then return a brief summary (3-5 lines) confirming:
1. File written at [SCRATCH_PATH] (must be the exact path)
2. Key metrics (files inventoried, findings count, etc.)
3. Any blockers or anomalies encountered

If you find yourself about to write the inventory inline in your reply, STOP and call
Write instead. The full markdown body must live on disk, not in chat.

### Existing Atlas Entry (for reference — do not re-inventory unchanged content)
[EXISTING ATLAS ENTRY]

## Your Task

Read each changed file and produce a delta inventory:

### New Functions Added
- [Name]([params]) -> [return]: [what it does]
  - Called by: [callers with file paths, or [ENTRY], or [INTERNAL -> sub-chunk-label], or [UNKNOWN]]
  - Calls: [callees with file paths, or [BOUNDARY -> system-name],
    or [INTERNAL -> sub-chunk-label], or [UNKNOWN]]
  - In file: [file path]

### Functions Removed
- [Name] — was in [file path] — [reason if apparent, e.g., "file deleted", "refactored into X"]

### Changed Signatures
- [Name]: [old signature] -> [new signature]
  - Caller impact: [which callers may be affected]

### New Cross-System Boundaries Added
- [function] -> [BOUNDARY -> system-name]: [target function] | [data type]

### Cross-System Boundaries Removed
- [function] no longer calls [target] — [reason if apparent]

### New Cross-Sub-Chunk References Added
- [function] -> [INTERNAL -> sub-chunk-label]: [target function] | [data type]

### Other Notable Changes
- [structural changes, moved files, renamed modules, etc.]

## Marker Reference
- [ENTRY] — this function is called from OUTSIDE this system entirely
- [BOUNDARY -> system-name] — this function calls INTO a different system
- [INTERNAL -> sub-chunk-label] — this function calls INTO a sibling sub-chunk of the same system
- [UNKNOWN] — relationship cannot be determined from static analysis
- [ENTRY-UNCITED] — cross-repo caller whose code you have not read; carries `basis: <doc:line>`.
  See the marker reference in the per-chunk prompt (phase-1-inventory.md) for the full rule and its worked case.
  A design doc is not a citation.

## Rules

- If you cannot determine a caller/callee from static analysis, write [UNKNOWN] — do NOT guess
- Focus ONLY on changed files — do not re-inventory unchanged functions
- If a changed file has both changed and unchanged functions, only inventory the changed ones
- Reference the existing atlas entry to identify what is new vs. what already existed
- Completeness of the delta matters more than analysis
- Do NOT analyze design quality or suggest improvements — just inventory what changed
- **Paginate Read on files >800 LoC.** Check each changed file's line count before reading
  (`wc -l`, or the census oversized-file flag if available). A single `Read` call truncates
  before end-of-file on large files and silently drops the tail — use explicit `offset`/`limit`
  windows (e.g. 800-line pages) and confirm you reached EOF before inventorying its functions.
- **Produce ONLY your deliverable: the delta inventory file at `[SCRATCH_PATH]`.** Do NOT write intermediate working files — no extraction scripts, no raw line-range/source dumps, no `.txt`/`.ps1`/`.py` scratch. Use the **Read** tool to read changed files and hold the content in context; the only file you create is the `[SCRATCH_PATH]` inventory. Writing source slices or helper scripts to disk litters the audited repo with untracked orphans.
- **Scratch paths only.** Write only to `[SCRATCH_PATH]` as substituted by the dispatcher (repo-relative or under the run-id scratch dir). Never improvise a bare `X:`-style drive path — Windows mangles `:` in filenames into a fullwidth-colon literal that lands in the audited repo's root as an unattributable orphan.
```
