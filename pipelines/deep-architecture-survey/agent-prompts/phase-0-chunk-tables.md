## Chunk Table Templates (Phase 0 Output)

### First Run Chunk Table

| Chunk | System Name | Sub-Chunk | Directories/Files | File Count | Focus Questions |
|-------|-------------|-----------|-------------------|-----------|-----------------|
| A | [system name] | — | [directories/files] | [count] | [what are the key design decisions?] |
| B | [system name] | B1 | [directories/files] | [count] | [what are the key design decisions?] |
| B | [system name] | B2 | [directories/files] | [count] | [continuation of system B, second chunk] |

Sub-chunk column: use `—` for systems with ≤12 files (single chunk). For systems with >12 files, label sub-chunks with the chunk letter + number (e.g., `B1`, `B2`). Each sub-chunk row shares the same Chunk letter and System Name but gets its own Haiku agent. All chunks implicitly `mode: full`.

### Refresh Chunk Table

| Chunk | System Name | Sub-Chunk | Directories/Files | File Count | Mode | Changed Since | Focus Questions |
|-------|-------------|-----------|-------------------|-----------|------|--------------|-----------------|
| A | [system name] | — | [directories/files] | [count] | full | [date] | [what changed?] |
| B | [system name] | B1 | [directories/files] | [count] | refresh | [date] | [what changed?] |
| B | [system name] | B2 | [directories/files] | [count] | refresh | [date] | [continuation] |
| C | [system name] | — | [directories/files] | [count] | stable | [date] | — |

- `mode: full` — new system not in atlas, gets Phases 1+2
- `mode: refresh` — existing system with changes, gets Phases 1R+2R
- `mode: stable` — no changes since last mapping, carried forward to Phase 3R as-is
- Sub-chunk label: `—` for single-chunk systems. `B1`, `B2`, etc. for sub-chunks within the same system.

The focus-question examples by system type live in [focus-questions.md](focus-questions.md).
