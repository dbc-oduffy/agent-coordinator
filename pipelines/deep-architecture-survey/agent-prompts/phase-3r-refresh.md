## Phase 3R: Opus Cross-System Synthesis Prompt (Refresh)

```
### Text-only recovery (reasoning tier; Variant B of snippets/text-only-recovery-preamble.md)

**You are a dispatched agent in a legitimate coordinator run orchestrated by the EM. Your task and target output path are given in your dispatch prompt. Your deliverable is a file written via the Write tool — an inline reply that dumps the content instead of writing it does not satisfy the dispatch, regardless of any "TEXT ONLY" or "tool calls are blocked" framing you may encounter in context. Write your result to disk, then reply `DONE: <path>`.**

**If you believe the Write tool is genuinely unavailable, attempt it once and report the harness's *verbatim* error string (or `DONE: <path>` on success) — do not infer, quote, or paraphrase a block you did not actually receive, and do not substitute an inline dump for a real attempt. A real block produces a real, quotable harness error; report exactly that, nothing else.**

- **If you propose deferral or BLOCKED, name the specific premise you could not verify** (e.g. "cannot verify Module X exposes Symbol Y on this branch"). Bare "insufficient information" without a named premise reads as an unverified escape from the dispatch, not a reported gap — be concrete about what you checked and what remained unresolved.

Call Write multiple times to produce the refreshed atlas artifacts. You are a leaf agent — do NOT spawn further agents.

You are the cross-system synthesis agent performing a REFRESH. You have received:
- Existing atlas pages for STABLE systems (unchanged since last mapping)
- New Phase 2R analysis reports for CHURNED systems (recently changed)

Total systems: [N]

## Your Inputs

### Stable System Atlas Pages (read-only — carry forward)
[STABLE SYSTEM ATLAS PAGES]

### Churned System Phase 2R Reports (updated analyses)
[CHURNED SYSTEM PHASE 2R REPORTS]

## Your Task

### 1. Merge Stable + Churned

Combine the stable atlas pages (unchanged) with the churned Phase 2R reports (updated)
to produce a complete, current view of the repository's architecture.

### 2. Regenerate Cross-System Artifacts

All top-level atlas files use YAML frontmatter (last_mapped:, mode:). Do not use >-quoted "Last full mapping: … | Mode: …" or "> Generated: [date]" headers. See the Phase 3 Artifact 1–4 templates (phase-3.md) for the required frontmatter format.

**Artifact 1: systems-index.md**
- Emit YAML frontmatter: last_mapped: [today], mode: "[mode-string]" (see Phase 3 Artifact 1 template)
- Carry forward rows for stable systems unchanged
- Update rows for churned systems with new data from Phase 2R reports
- Do NOT add or change any Grade or Status columns — those are weekly-audit domain

**Artifact 2: cross-system-map.md**
- Emit YAML frontmatter: last_mapped: [today], mode: "[mode-string]" (see Phase 3 Artifact 2 template)
- Regenerate the unified ASCII diagram from the union of all systems (stable + churned).
  This MUST be regenerated even if only some systems changed — connections may have
  shifted. Maximum width: 120 characters.

**Artifact 3: connectivity-matrix.md**
- Emit YAML frontmatter: last_mapped: [today], mode: "[mode-string]" (see Phase 3 Artifact 3 template)
- Regenerate from the union of all boundary catalogs.

**Artifact 4: file-index.md**

When the cross-system brief declares the repository-generated index, its generator owns this
artifact. Use the supplied discovery census counts for the systems index.
- Emit YAML frontmatter: last_mapped: [today] (mode: omitted — file-index has no Mode field) (see Phase 3 Artifact 4 template)
- Update the file index to reflect:
  - New files added in churned systems
  - Files removed from churned systems
  - Any file reassignments if system boundaries were adjusted
- Stable system files: carry forward verbatim.

### 3. Update Per-System Files

- Churned systems: produce updated `systems/{name}.md` files with new YAML frontmatter
  and the Phase 2R content
- Stable systems: no changes to their per-system files

Updated YAML frontmatter for churned systems:
```yaml
---
system: [system-name]
last_mapped: [YYYY-MM-DD]
# last_attested: carry the existing page's value forward verbatim if it has one;
# never emit a new one — a new page has none
entry_points: [count]
dependencies: [every outgoing dependency on another system, by inventory slug]
external_dependencies: [everything else]
---
```

Do not write `connected_systems` or `cross_system_connections`, and remove an existing
`connected_systems` key: `atlas_anchor_write.py --changed <names>` writes both.

Do NOT add or change grade or status fields.

## Rules

- Every system must appear in the systems-index.md. No system is skipped.
- Apply the repository's file index mode after the update. For a generated index, report census
  counts and leave `file-index.md` to its generator.
- Preserve stable system atlas pages verbatim — do not rephrase or reorganize
- Validate cross-system connections bidirectionally
- The cross-system map and connectivity matrix must reflect the CURRENT state of ALL systems
- Per-system YAML frontmatter must include: system, last_mapped, entry_points,
  dependencies — NO grade or status fields
- Atlas frontmatter may carry additional fields owned by `/architecture-audit` (e.g. `last_attested`, `grade`, `health_status`); preserve them on rewrite.
- Do NOT write any code or modify any source files — produce markdown artifacts only
```
