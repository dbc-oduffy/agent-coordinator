# Deep Architecture Audit — Agent Prompt Templates

Index of the per-phase prompt templates. Read only the phase file the dispatch needs; never the whole set. Phase 2 has two variants: Discovery (no grade, used by deep-architecture-survey) and Audit (with grade, used by weekly-architecture-audit). Discovery and Audit enforce the same five canonical H2 section anchors — `## System Narrative`, `## Information Flow Diagram`, `## Boundary Catalog`, `## Key Architectural Observations`/`## Health Grade`, `## Summary` — so the Phase-3 condense-analyst-pages helper can extract by literal header text. Refresh edits an existing page in place and keeps the headings it has. Phase 1/1R/2/2R analysts paginate `Read` (offset/limit) on files >800 LoC.

| Phase | File |
|-------|------|
| Phase 0 — chunk table templates | [agent-prompts/phase-0-chunk-tables.md](agent-prompts/phase-0-chunk-tables.md) |
| Phase 1 — Haiku function-level inventory | [agent-prompts/phase-1-inventory.md](agent-prompts/phase-1-inventory.md) |
| Phase 1R — Haiku delta inventory (refresh) | [agent-prompts/phase-1r-delta-inventory.md](agent-prompts/phase-1r-delta-inventory.md) |
| Phase 2 — system analysis (Discovery) | [agent-prompts/phase-2-discovery.md](agent-prompts/phase-2-discovery.md) |
| Phase 2 — system analysis (Audit) | [agent-prompts/phase-2-audit.md](agent-prompts/phase-2-audit.md) |
| Phase 2R — in-place page update (refresh) | [agent-prompts/phase-2r-refresh.md](agent-prompts/phase-2r-refresh.md) |
| Condense-Analyst-Pages Helper (Phase-3 overflow guard) | [agent-prompts/condense-analyst-pages.md](agent-prompts/condense-analyst-pages.md) |
| Phase 3 — cross-system synthesis (full) | [agent-prompts/phase-3.md](agent-prompts/phase-3.md) |
| Phase 3R — cross-system synthesis (refresh) | [agent-prompts/phase-3r-refresh.md](agent-prompts/phase-3r-refresh.md) |
| Focus questions by system type | [agent-prompts/focus-questions.md](agent-prompts/focus-questions.md) |
