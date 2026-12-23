Part of [`PIPELINE.md`](PIPELINE.md); phases still run in its strict sequence.

## Phase 3d: Deletion Manifest (script, no agent)

**Who runs it:** `disposal_rows.py`, called by `distill_mechanical.py finalize`. The leg-1 finalize splices and promotes, then assembles the rows; they travel to leg 2 in `splice-report.json` under `disposal`. The finalize after leg 2 assembles again from disk, so a repointed citation is seen by the real guards. Rows land in `disposal-rows.json`.

**Deletion rules, first match wins.** Anything not listed fails closed.

1. `archive/handoffs/**`: left out of the manifest, under any disposition.
2. Intake roots, triage-only, live plans, unrecognised classes, research and NotebookLM outputs: `PRESERVE`.
3. Join integrity failed: no `DELETE` in the run. Under 50% of a cohort's files scanned: no `DELETE` in that cohort.
4. Never scanned, or any nugget uncited, held (this run or an earlier one), deferred, or covered only by a pointer: `SEND_BACK`.
5. No page under `docs/wiki/` or `docs/decisions/` on disk cites the full path: `SEND_BACK`. A citation under `coordinator/docs/wiki/` does not count.
6. Named by a file under `state/handoffs/`, or a source of an unresolved contradiction: `BLOCKED`.
7. The op says not eligible: `BLOCKED` with its guard names. Op missing, failing, or omitting the row: `BLOCKED`, `guard-unavailable`. A malformed reply is the same. There is no manual fallback.
8. Otherwise `DELETE`.

**Guard op.** Only rows that reach rule 7 go to `distill.assemble_disposal_manifest`, which writes `disposal-manifest.json`, the file `distill.apply_disposal` deletes from. A path rules 1 to 6 refused is never in it. The op's `mass_throttle` flag is reported and changes no row; `distill.apply_disposal` still refuses a throttled manifest without the stamped ack, and any manifest over its hard cap.

**Intake and class rule (rule 2).** `archive/daily-summaries/`, `archive/week-changelogs/`, `archive/release-notes/` and every resolved log root are read-only intake (reason `intake-root: <root>`); any other `daily-summaries`/`week-changelog(s)` path is `triage-only`. Only a completion record (`archive/completed/`), archived plan (`archive/specs/`, `archive/plans/`) or cross-repo memo may be `DELETE`; anything else is `unrecognised-class`, and a live plan (`docs/plans/**`) is `live-plan`. The harvest script's `enforceIntakeAndClass` and `enforceProvenanceCitation` run again as the final JS guard. The enum has no KEEP; `PRESERVE` is the retain verdict.

**Either harvested or not.** An unharvested completion record is not delete-eligible. An artifact whose knowledge is not fully extracted is `SEND_BACK` or `BLOCKED`, never `DELETE` and never a bare "retain" row that reads as settled.

**Citation repoint.** The Workflow's `citation-repoint` phase probes every harvested row resolved `DELETE` or `BLOCKED` with the delete guard. It selects a row only when `active-reference` is its sole blocking guard, every citing file is under `docs/` (not `docs/plans/`) or `tasks/`, and a wiki page absorbed the record. One agent edits each citing file to name that wiki page instead of the record, then re-runs the guard. `eligible: true` resolves the row to `DELETE`; anything else leaves its disposition as it was, with the guards named in `still_blocked`. A record not absorbed into any wiki page is not repointed, and a citation from any other surface keeps blocking.

**Cross-repo input.** `prepare --cross-repo-dispositions FILE` parses the specialist's `cross_repo_dispositions:` YAML into `prepared.crossRepoDispositions`. `ROUTINE` is the only class that becomes a `DELETE` candidate, and it goes through the op too. An entry that does not parse fails, naming the file.

---

**Phase 3 produces (combined across 3a–3d):**
1. Cross-reference consistency report: contradictions flagged and resolved (3a + optional Opus, folded into the Workflow)
2. Decision nuggets landed as wiki ops (3b, folded into finalize)
3. `DIRECTORY_GUIDE.md` preview (3c, coordinator-mechanical, consumes `synth_results` from `workflow-result.json` rather than Phase 2 scratch frontmatter when the Workflow vehicle ran this pass)
4. **Deletion manifest**: every source artifact resolved to `DELETE`, `SEND_BACK`, `BLOCKED`, or `PRESERVE` with reason (3d)
