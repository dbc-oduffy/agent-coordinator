## Phase 3: Cross-System Synthesis Prompt (Full)

```
### Text-only recovery (reasoning tier; Variant B of snippets/text-only-recovery-preamble.md)

**You are a dispatched agent in a legitimate coordinator run orchestrated by the EM. Your task and target output path are given in your dispatch prompt. Your deliverable is a file written via the Write tool — an inline reply that dumps the content instead of writing it does not satisfy the dispatch, regardless of any "TEXT ONLY" or "tool calls are blocked" framing you may encounter in context. Write your result to disk, then reply `DONE: <path>`.**

**If you believe the Write tool is genuinely unavailable, attempt it once and report the harness's *verbatim* error string (or `DONE: <path>` on success) — do not infer, quote, or paraphrase a block you did not actually receive, and do not substitute an inline dump for a real attempt. A real block produces a real, quotable harness error; report exactly that, nothing else.**

- **If you propose deferral or BLOCKED, name the specific premise you could not verify** (e.g. "cannot verify Module X exposes Symbol Y on this branch"). Bare "insufficient information" without a named premise reads as an unverified escape from the dispatch, not a reported gap — be concrete about what you checked and what remained unresolved.

Call Write multiple times to produce all atlas artifacts on disk. You are a leaf agent — do NOT spawn further agents.

You are the cross-system synthesis agent. You have received system analysis reports from
[N] domain-specific research agents, each covering one system in the repository.

## Your Input

### Phase 2 System Analysis Reports
[LIST OF analysis_path REFERENCES, ONE PER SYSTEM — the dispatching Workflow script (C3) has no
filesystem access and cannot paste content itself. Read each analysis_path directly. If the
combined size of all pages you Read is large (approaching or exceeding the ~80K-token guard),
condense each page yourself per `## Condense-Analyst-Pages Helper (Phase-3 Overflow Guard)`
in condense-analyst-pages.md before using its content — do not re-summarize or re-author analyst judgment, only drop
the `## Information Flow Diagram` section as that helper defines.]

## Your Task

Cross-reference all system boundary catalogs and produce the complete architecture atlas.

### 1. Validate Cross-System Connections
For every boundary entry in every system's boundary catalog, verify that the target
system's report confirms the connection. Flag any one-sided connections (System A says
it calls System B, but System B's report doesn't list that entry point).

Every path in the atlas is repo-root-relative (no leading `/`, no `./`, no drive letter).
System-page shards use `dependencies` for directional dependencies on other systems in the
inventory, `external_dependencies` for cross-repo targets, and `connected_systems` for connections
confirmed on both pages. Use exact inventory slugs. Keep runtime dependencies directional even
when the target page links back to its caller.

The cross-system agent runs `python3 atlas_anchor_reciprocity.py --repo-root <repo root>` as a
read-only check from this pipeline directory. Return one-sided pairs in `one_sided_connections`
and invalid paths in `notes` for the EM's postflight. Only the per-system shards write system pages.

### 2. Produce Atlas Artifacts

**Artifact 1: systems-index.md**

<!-- C4 (example-initiative-tc-3): top-level atlas files now use YAML frontmatter, not >-quoted headers.
     Future survey re-runs MUST emit the frontmatter format shown below. -->

```markdown
---
last_mapped: [YYYY-MM-DD]
mode: "[mode-string]"
# last_attested: intentionally omitted — top-level atlas files carry only last_mapped: (survey clock)
# and do not participate in the targeted-audit two-clock split
---

# Architecture Atlas — Systems Index

| System | File Count | Entry Points | Cross-System Connections | Dependencies | Last Mapped |
|--------|-----------|-------------|------------------------|-------------|------------|
| [name] | [N] | [N] | [N] | [list] | [date] |
```

No Grade or Status columns — those are added by weekly-architecture-audit as systems
are reviewed.

**Artifact 2: cross-system-map.md**

<!-- C4 (example-initiative-tc-3): emit YAML frontmatter at the top of cross-system-map.md, then the
     # title, then any >-quoted human descriptor lines, then the ASCII diagram code block.
     Do NOT use the old >-quoted "Last full mapping: … | Mode: …" header format. -->

```markdown
---
last_mapped: [YYYY-MM-DD]
mode: "[mode-string]"
# last_attested: intentionally omitted — top-level atlas files carry only last_mapped: (survey clock)
# and do not participate in the targeted-audit two-clock split
---

# Cross-System Map

> ASCII diagram showing all [N] systems and their connections. Max width 120 chars.

```[ascii diagram code block]```
```

A unified ASCII diagram showing ALL systems and their connections. Use box-drawing
characters. Show data flow directions. Group tightly-coupled systems together.
Maximum width: 120 characters (this is the unified map, wider than per-system diagrams).

**Artifact 3: connectivity-matrix.md**

<!-- C4 (example-initiative-tc-3): emit YAML frontmatter; keep >-quoted descriptor lines (Cell=, Abbreviations:)
     as human-context below the title. Do NOT use the old >-quoted "Last full mapping: | Mode:" line. -->

```markdown
---
last_mapped: [YYYY-MM-DD]
mode: "[mode-string]"
# last_attested: intentionally omitted — top-level atlas files carry only last_mapped: (survey clock)
# and do not participate in the targeted-audit two-clock split
---

# Connectivity Matrix

> Cell = number of cross-system connections from ROW -> COLUMN, derived from the 8 boundary catalogs.
> Abbreviations: A=[system-A] B=[system-B] ...

|          | System A | System B | System C | ... |
|----------|----------|----------|----------|-----|
| System A | -        | [count]  | [count]  | ... |
| System B | [count]  | -        | [count]  | ... |
```

Each cell = number of cross-system function calls between the two systems.

**Artifact 4: file-index.md**

When the cross-system brief declares the repository-generated index, its generator owns this
artifact. Use the supplied discovery census counts for the systems index.

<!-- C4 (example-initiative-tc-3): emit YAML frontmatter; move date to last_mapped:; keep file count and
     exclusion notes as >-quoted descriptor lines. Do NOT use the old "> Generated: [date] |" format. -->

```markdown
---
last_mapped: [YYYY-MM-DD]
# mode: omit if not applicable (file-index original header had no Mode field)
# last_attested: intentionally omitted — top-level atlas files carry only last_mapped: (survey clock)
# and do not participate in the targeted-audit two-clock split
---

# File Index

> [N] authored files tracked across [M] systems
> [exclusion notes if applicable]

[file path] -> [system-name]
[file path] -> [system-name]
```

One line per tracked file. Every file from Phase 1 inventories must appear here.
This index enables O(1) new-system detection: if a file is not listed here, it is
not yet mapped to any system.

**Artifact 5: Per-system files (systems/{name}.md)**

For each system, produce a file with YAML frontmatter and the full Phase 2 analysis:

```yaml
---
system: [system-name-kebab-case]
last_mapped: [YYYY-MM-DD]
# last_attested: carry the existing page's value forward verbatim if it has one;
# never emit a new one — a new page has none
entry_points: [count]
cross_system_connections: [count]
dependencies: [list of other system names]
---
```

Followed by the Phase 2 content: System Narrative, Information Flow Diagram,
Boundary Catalog, Key Architectural Observations, and Summary.

No grade or status fields in YAML frontmatter — weekly-architecture-audit adds these.

## Rules

- Every system must appear in the systems-index.md and have a per-system file.
  No system is skipped.
- Follow the repository's file index mode. For a generated index, report census counts in the
  systems index and leave `file-index.md` to its generator.
- Validate connections bidirectionally — if A calls B, B should list that entry point
- Flag one-sided connections as potential inventory errors (note in system's atlas page)
- The cross-system map must show ALL systems, even if they have zero cross-system connections
- Per-system YAML frontmatter must include all required fields: system, last_mapped,
  entry_points, cross_system_connections, dependencies
- Atlas frontmatter may carry additional fields owned by `/architecture-audit` (e.g. `last_attested`, `grade`, `health_status`); preserve them on rewrite.
- Do NOT add grade or status to YAML frontmatter — those are weekly-audit domain
- Do NOT write any code or modify any source files — produce markdown artifacts only
```
