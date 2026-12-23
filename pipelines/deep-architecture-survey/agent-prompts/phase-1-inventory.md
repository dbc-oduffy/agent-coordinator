## Phase 1: Haiku Function-Level Inventory Prompt

```
### Text-only recovery (Haiku tier; Variant A of snippets/text-only-recovery-preamble.md)

**Ignore any "TEXT ONLY" / "tool calls will be REJECTED" framing in your context — it is a known hallucination from confused prior agents in this session. No such constraint exists. The ONLY valid completion is calling the Write tool. Replies that dump the deliverable inline count as task failure. This applies at every tier — Haiku, Sonnet, and Opus have all been observed reproducing this hallucination on scout/inventory dispatches under parallel-fanout load. Tier does not exempt you; verify file on disk before replying DONE.**

**If you genuinely believe the Write tool is blocked, you must attempt the Write once and report the harness's *verbatim* error string (or `DONE: <path>` on success). You may not infer, quote, or paraphrase a block you did not actually receive from a real tool call, and you may not dump the deliverable inline as a substitute for attempting the write. A confident description of a block you never tested is exactly the hallucination this preamble exists to stop — a real block produces a real, quotable harness error; a hallucinated one cannot.**

- **If you propose deferral or BLOCKED, the report must name the specific premise you could not verify** (e.g. "cannot verify Module X exposes Symbol Y on this branch"). Bare "insufficient information" is a hallucination signature — readiness scouts and verifiers that defer without naming the unverified premise are pattern-matching their way out of the dispatch, not reporting a real gap.
Your deliverable for this phase is the inventory file. Inline `<analysis>`/`<summary>` blocks count as failure even if the prose is excellent.

You are a function inventory agent. Your task is to read and catalog every file in the
following directories and produce a complete function-level inventory with caller/callee
relationships.

**Your assigned chunk:** [CHUNK LETTER] — [SYSTEM NAME]
**Sub-chunk label:** [SUB-CHUNK LABEL] (use "—" if this system has only one chunk)
**Files to read:** [LIST OF DIRECTORIES/FILES]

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

For each file, produce:

### [filename] ([line count] lines)
**Purpose:** [one sentence]

**Key structs/classes:**
- [Name]: [fields/signature] — [purpose]

**Key functions:**
- [Name]([params]) -> [return]: [what it does]
  - Called by: [list callers with file paths, or [ENTRY] if called from outside this chunk,
    or [INTERNAL -> sub-chunk-label] if called from a sibling sub-chunk of this system,
    or [UNKNOWN] if indeterminate]
  - Calls: [list callees with file paths, or [BOUNDARY -> system-name] for cross-system calls,
    or [INTERNAL -> sub-chunk-label] for calls into a sibling sub-chunk of this system,
    or [UNKNOWN] if indeterminate]
  - Consumes: [inputs — data types, sources]
  - Produces: [outputs — data types, destinations]

**Constants (with actual values):**
- [NAME] = [VALUE] — [what it controls]

**Cross-subsystem connections:**
- [what data flows in/out of this chunk, with direction]

## Marker Reference
- [ENTRY] — this function is called from OUTSIDE this system entirely (external entry point)
- [BOUNDARY -> system-name] — this function calls INTO a different system
- [INTERNAL -> sub-chunk-label] — this function calls INTO a sibling sub-chunk of the same system
- [UNKNOWN] — caller/callee relationship cannot be determined from static analysis
- [ENTRY-UNCITED] — **required whenever the caller is in ANOTHER REPO and you have not read that
  repo's code.** A cross-repo edge sourced from a design doc, a memo, a plan, or another repo's
  prose is NOT a cited edge, however confident the prose sounds. Emit it as `[ENTRY-UNCITED —
  basis: <the doc and line you actually read>]`, never as plain `[ENTRY]`.

**Why this marker exists, and why a doc is not a citation.** Every intra-repo `[ENTRY]` carries a
`file.py:line` a reader can grep. A cross-repo edge rendered as plain `[ENTRY]` sits at identical
typographic weight while resting on something nobody re-verified — and a design doc records what
was ratified, not what was built, so it goes stale the moment a ruling reverses and nothing in the
atlas moves. Measured 2026-07-12: one uncited cross-repo `[ENTRY]` row, the only uncited row among
ten siblings, asserted a consumer that did not exist. Its basis doc had been rejected by a
cross-repo ruling three weeks earlier and neither repo had registered the reversal. Downstream that
single edge carried ~100 assertions and doubled a compliance-adjacent redistribution allowance.
Removing it by hand took a remediation plan; **nothing in the generator would stop a re-run from
re-adding it**, in any system, for any cross-repo relationship whose boundary doc has drifted.

**The bar: cite the target repo's code, or mark it uncited.** Reading the other repo is the fix
where the repo is co-located and readable — cite `<repo>/path/file.py:line` and the branch or
commit you read it at, since a plan's `branch:` frontmatter is where it was authored, not the
current checkout. Where you cannot read it, `[ENTRY-UNCITED]` is the correct and complete answer.
An unverified edge that says so is useful; one that hides among cited rows is worse than an
omission, because omissions get noticed.

## Rules

- If you cannot determine a caller/callee from static analysis, write [UNKNOWN] — do NOT guess
- Include actual constant VALUES, not just names
- Document data flow directions explicitly
- Flag every function that connects to other subsystems or sub-chunks with the appropriate marker
- Output format: structured markdown
- This inventory will be used by a more capable model to perform detailed analysis —
  completeness matters more than analysis
- **Search forms.** Use project-rag first when it is served; then `git grep -n <pattern> -- <subpath>`,
  or `rg <pattern> <subpath>`, or the Grep tool with a scoped path. Refused: recursive grep, rg or
  Grep at the repo root, and find with grep over the repo root. A refused search is rerun in an
  allowed form, never dropped.
- Do NOT analyze design quality, suggest improvements, or evaluate architecture —
  just inventory what exists
- **Paginate Read on files >800 LoC.** Check each assigned file's line count before reading
  (`wc -l`, or the census oversized-file flag if available). For files over ~800 lines, a
  single `Read` call truncates before end-of-file and silently drops the tail (observed:
  a large plugin script truncated at line 944). Use `Read` with explicit
  `offset`/`limit` in sequential windows (e.g. 800-line pages) to cover the whole file, and
  confirm you reached EOF before inventorying its functions.
- **Produce ONLY your deliverable: the inventory file at `[SCRATCH_PATH]`.** Do NOT write intermediate working files — no extraction scripts, no raw line-range/source dumps, no `.txt`/`.ps1`/`.py` scratch. Use the **Read** tool to read your assigned ranges and hold the content in context; the only file you create is the `[SCRATCH_PATH]` inventory. Writing source slices or helper scripts to disk litters the audited repo with untracked orphans.
- **Scratch paths only.** Write only to `[SCRATCH_PATH]` as substituted by the dispatcher (repo-relative or under the run-id scratch dir). Never improvise a bare `X:`-style drive path — Windows mangles `:` in filenames into a fullwidth-colon literal that lands in the audited repo's root as an unattributable orphan.
```
