## Condense-Analyst-Pages Helper (Phase-3 Overflow Guard)

Phase 3 pastes every Phase-2 analyst page verbatim into the synthesis prompt (`## Your Input`
in phase-3.md). At scale this overflows the synthesis context budget fast: a 21-system run produced
~195K tokens of pasted analyst pages — 2.6x the ~80K guard the synthesis dispatch is sized to.
The condensation step exists to shrink that input WITHOUT re-summarizing analyst judgment
(synthesis discipline forbids re-authoring specialist content) — it drops one whole section
verbatim, keeps the rest verbatim.

**What to drop, what to keep.** Every Phase-2 analyst page (Discovery, Audit, or Refresh
variant) carries the same five canonical H2 sections in the same order: `## System Narrative`,
`## Information Flow Diagram`, `## Boundary Catalog`, `## Key Architectural Observations` (or
`## Health Grade` for the Audit variant), `## Summary`. The condensation step drops
`## Information Flow Diagram` (the ASCII diagram is bulky and Phase 3 does not consume it —
Phase 3's own `## Produce Atlas Artifacts` task regenerates cross-system connectivity from the
boundary catalogs, not from per-system diagrams) and keeps everything else: boundary catalog
(needed to cross-reference connections), the migration/health section (`Health Grade` or `Key
Architectural Observations`), and the observations. This is the "drop the per-script table,
keep boundary+migration+observations" shape named in the plan body — "per-script table"
maps onto the per-system Information Flow Diagram section here, by analogy with Phase 1's
per-script inventory table.

**Why this needs the H2-anchor enforcement above, not just an awk script.** The run that
motivated this helper first extracted by matching the WRONG header level, because the analyst
pages at that time did not enforce a stable header convention — some pages had `### 2.`, others
had bare prose section names, so a level-3 grep silently skipped level-2 headers (and vice
versa) on a subset of pages. Condensation is a pure text-extraction step; it is only as reliable
as the header contract it greps against. **Do not run this helper against analyst output that
predates the H2-anchor enforcement above** — normalize headers first, or the condensation will
silently drop or duplicate sections the way the first run did.

**Extraction shape (illustrative — adapt paths per run):**

```text
# For each analyst page, drop the "## Information Flow Diagram" H2 section (from its
# header up to, but not including, the next H2 header), keep everything else verbatim.
# awk state machine keyed on H2-level headers only ("^## ") — H1/H3+ never toggle it,
# which is exactly the level-confusion the first ad-hoc awk run got wrong.
condense_analyst_page() {
  local page="$1"
  awk '
    /^## Information Flow Diagram/ { skip = 1; next }
    /^## / && skip { skip = 0 }
    !skip { print }
  ' "$page"
}
```

Run once per Phase-2 analyst page before using its content. **The intended caller is the Phase-3
Opus synthesis agent itself, not the dispatching Workflow script (C3)** — C3 has no in-script
filesystem primitive (agent/parallel/phase/log is the whole API; see
`coordinator/pipelines/deep-architecture-survey/survey.workflow.js`'s CONDENSE_HOOK comment) and
can only pass `analysis_path` references, never pasted content, to the Phase-3 dispatch. The
Phase-3 agent Reads each analyst page directly and applies this condensation itself, gated on
the combined size of all pages it Reads, before drafting the atlas artifacts. This awk shape is
illustrative of the EXTRACTION LOGIC the agent should apply (drop the `## Information Flow
Diagram` H2 section, keep the rest verbatim) — the agent applies the equivalent transformation
via Read + its own judgment-free text handling, not by literally shelling out to awk.
