---
name: update-docs
description: "Reconcile docs and handoffs with current evidence."
allowed-tools: ["Read", "Write", "Edit", "Bash", "Grep", "Glob", "Agent"]
argument-hint: "[--no-distill]"
---

# Update Documentation — Repo-Wide Maintenance

Repo-wide doc maintenance, any prior agent's changes. `--no-distill` skips Phase 13. Doc, atlas,
distill and index freshness is a standing invariant (`A-FRESHNESS-THE-OPERATOR-MUST-REMEMBER-IS-NOT-MAINTAINED`);
this sweep is a near-no-op when it holds.

**Split:** the EM runs every script and CLI phase directly, no agent spawned, and all escalations;
run the script and CLI phases first. The judgment agents are 2c's wiki refresh and 8b's keep/prune call
on ambiguous candidates (`model: "zai-glm-5-3"`, dispatched UNNAMED; named breaks report delivery), one agent
each and only when its rows are non-empty. Wiki pages are refreshed only from the 2c op's `pages[]`, never
by an agent reading the wiki or plan corpus. Either agent is out-of-scope for
`gh pr create/merge`, `git push origin main`, any commit to `main` — surface a merge urge to the EM instead.

Unless a row below says otherwise: **non-zero exit → surface path+error to PM, don't auto-fix,
don't abort. Zero/nothing found → no Phase 14 line.** All CLIs run per
`${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md` — Shape W (`& "$env:COORDINATOR_SETTINGS_HOME\bin\<name>.exe"`)
on PowerShell, `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/<name>"` on
POSIX hosts. Rationale, worked examples, and incident write-ups for any row: wiki.

### Pre-flight

`update-docs-probes fresh-scaffold-probe` (3-axis AND, false-negative-NEVER). Exit 0: relay the
printed no-op message verbatim, stop. Exit 1: continue.

Before any agent dispatch, run every check registered for `update-docs` in
`coordinator/skill-preconditions.yaml` and state each verdict in the dispatched brief. Stale or
missing: the entry's `on_stale` applies (`queue` = one line in the brief and Phase 14, never a
reindex).

### Phases (every row is EM-run, by script or CLI; judgment agents: 2c listed pages and 8b ambiguous candidates only)

| # | Action |
|---|---|
| 0 | Branch guard: refuse on `main`; stay on the current branch, create and switch none. No pre-run quick-save: a shared tree holds peers' edits. Push is Phase 9. |
| 1–2b (EM script) | `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/update_docs_bookkeeping.py" <phase> --repo "$(pwd)"` for `detect`, `indexes`, `readme` (`all` runs 1–8b in one report). A report (rows 1–8b, 11r) with `truncated: true`: work from the summary and sampled items; query `full_output` selectively by script or jq only when a judgment needs a row the sample lacks. Read-only; each `judgment_needed` row is the EM's edit, rules in `pipelines/update-docs/{detect-current-state,source-index-maintenance,docs-readme-maintenance}.md`. |
| 2c (EM) | Script first: `coordinator-invoke ceremony.wiki_candidates '{}'`, then follow `pipelines/update-docs/wiki-plan-driven-update.md`. The since-last-run doc set is `project-rag-cli doc-delta --json --project-root "$(pwd)" --since <watermark>`. The watermark is a commit sha, a date (`YYYY-MM-DD`, UTC) or `gen:<n>`: take the `commit` of the `docs-watermark` action in the `detect` report; if it is null, skip the call with a Phase 14 line saying there is no watermark. A changelog entry's plans, decisions and wiki pages are `project-rag-cli doc-changelog-touches --json --project-root "$(pwd)" <DOC[#ANCHOR]>` (CLI: `project-rag-cli` on PATH, else `machine-local get project_rag.bin.project_rag_cli`; both missing is a typed refusal naming that key; exit 3 is a Phase 14 `no-producer` line, never a git or frontmatter scan). Empty `pages[]`: no dispatch. Op not registered: Phase 14 `no-producer` line, no dispatch. Else one `zai-glm-5-3` agent gets the listed pages plus each plan's preview (at most ~10k characters per plan), nothing else; never a fan-out over the whole corpus. |
| 3 (EM script) | First `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plan_backlog_close.py" <step> --repo "$(pwd)" --apply` for `stamp-undated`, `close`, `stale`, in that order; their writes fold into the Phase 9 commit and a stamper refusal is reported, never forced. Then `update_docs_bookkeeping.py plans` judges only the residue. Never mark an executing plan complete: the engine gate (`plan.status`) refuses it; the scripts skip them. |
| 4 (EM script) | `update_docs_bookkeeping.py memory` — a pointer index (PM decisions, behavioral feedback, cross-repo/project pointers only), size-guard-capped. Lessons → `/learn-lessons`. |
| 5 | Retired, no-op — placeholder keeps numbering stable. |
| 6 (EM) | `/learn-lessons --mode=local`, run in the EM session. |
| 7 (EM script) | `update_docs_bookkeeping.py claude-md` — "no architecture change detected" (no Phase 14 line) or one `judgment_needed` row; edit the project instruction file (AGENTS.md, else CLAUDE.md) only on a real architecture/rule/build-system change. |
| 8 (EM script) | `update_docs_bookkeeping.py handoffs` — each `archive-predecessor` row carries the guarded `housekeeping.cycle` params; run per `pipelines/update-docs/handoff-archival.md`. Loop `housekeeping.cycle` while its result `more` is true. On `-32004` with `error.data.reconcile_command`: run it once, re-call only on `not_received`, never blind (`A-CLEAN-RECONCILE-AFTER-AN-INDETERMINATE-IS-NOT-EVIDENCE`). |
| 8b (EM script, then judgment agent) | `update_docs_bookkeeping.py prune` — PRUNE/KEEP inventory per `pipelines/update-docs/artifact-pruning.md`. `git rm` is EM-scope. The judgment agent takes only its `judgment_needed` rows and returns PRUNE or KEEP with a reason each; no rows, no dispatch. |
| 9 (EM) | Resolve the whole 8b inventory first: stage every PRUNE `git rm` into the commit, record each KEEP's reason. `coordinator-safe-commit --pathspec-from-file <paths this run wrote or git rm'd> "docs maintenance"` — never `--blanket`: the tree is shared, and a peer's unverified edits would ride along and be pushed; then `coordinator-invoke push.outstanding '{}'` — decides HEAD-ahead-of-upstream and pushes only when it is; warn PM on push failure. The judgment agent MUST NOT run this. |
| 9b (EM CLI) | Run `update-docs-probes repomap-gate` from the repository root. The gate resolves RAG tiering itself. Use its exit status and diagnostic for Phase 14. |
| 10 (EM CLI) | If `state/orientation_cache.md` exists: `regenerate-orientation-cache --invoker update-docs`. Never hand-author/patch it. No cache: skip. |
| 10b (EM CLI) | Only if RAG present and repomap ran as fallback: append `state/repomap-audit.log`. Two consecutive "no" entries → suggest retirement to PM, no auto-action. |
| 11 | Follow `pipelines/update-docs/atlas-integrity-check.md`; the EM runs its Mechanical layer step first, and a no-producer leg is reported, never handed to an agent. Also surface any RAG-staleness banner and >90-day `last_mapped` drift (informational). |
| 11a (EM) | Narrative agents only for pages in the step's `pages_changed`, read from `scratch/atlas-mechanical/<date>-report.json` (no report: no dispatch, a Phase 14 line). One agent takes the listed pages in turn; a split is the EM's call, named in Phase 14, and each brief then names that agent's own scratch directory (`atlas-integrity-check.md` Step 1). Each brief carries the page's `dead_paths` rows, drift notes, its system's `file_index` added/removed rows, and the index-first clause; a listed page with neither drift note nor `dead_paths` row is not sent. Empty set: no dispatch. |
| 11b | Retired, no-op — placeholder keeps numbering stable. |
| 11g (EM CLI) | One `coordinator-invoke updatedocs.gates '{}'` call (shape: `pipelines/update-docs/detect-current-state.md`) serves 11g, 11f and 11h; verdict `unavailable`, a gate missing from the reply, or a failed call is missing coverage, never clean. Read gate `11g-plugin-wiki` (`sync-plugin-wiki`). Exit 5: dev-side mirror at `~/.claude/docs/wiki/` — resolve before proceeding. |
| 11c (EM CLI) | `refresh-queries`. Changed files fold into the Phase 9 commit. |
| 11d | `lint-frontmatter --json`. `ok:false`: top 3 schemas + up to 5 files in Phase 14. Escalate at ≥2 consecutive non-zero runs. Native seam: `schema.validate` op. |
| 12 (EM script) | `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/doc_link_check.py" --repo "$(pwd)"` — local links only; it owns scope and the low-link skip. Feeds the Phase 14 doc-link line. Never halts. |
| 11f (EM) | Gate `11f-lens-orthogonality` from the `updatedocs.gates` reply (`unavailable`, missing or failed: missing coverage). Finding: lens-domain collision — rename/drop the reviewer, don't auto-fix. |
| 11h (EM) | Gate `11h-skill-anchor-links` from the `updatedocs.gates` reply (`unavailable`, missing or failed: missing coverage). Exit 1: dead anchors, don't auto-fix. Exit 2, or a run that checked zero anchors (total 0): **unverified** (broken/missing manifest or nothing checked) — report as missing coverage, never green and never a finding; absent manifest is exit 0/1, not 2. |
| 11h2 (EM) | `verify-coverage --sweep-root "$(pwd)"`. **Non-zero HALTS `/update-docs`** — retarget, add a rationale to `REF_ALLOWLIST` in the engine repo's `verify_coverage.py`, or create the artifact. A zero-total report (nothing swept) is **unverified**, not green: report it as missing coverage. |
| 11i (EM) | `update-docs-probes queue-prune-sweep`. Pruned: fold into the commit, report the count. An "unexpected structure" refusal names a queue the probe cannot read (a monolithic `.md` queue, not per-entry YAML): report it as missing coverage and continue; never reshape the queue to fit. It writes, so `updatedocs.gates` does not cover it: a launch failure, or a non-zero exit this row does not explain, is missing coverage. Never halts the sweep. |
| 11j (EM) | `reap-stale-subagent-sidecars` — reaps on session liveness AND an age floor AND a status carve-out, never `status:` alone. Reaped: `git rm` into the commit, report the count. It writes, so `updatedocs.gates` does not cover it: a launch failure, or a non-zero exit this row does not explain, is missing coverage. |
| 11k (EM) | Follow `pipelines/update-docs/claudemeta-manifest-cadence.md`. Source-repo only, no-op elsewhere. |
| 11m (EM) | `"$_py" "${CLAUDE_PLUGIN_ROOT}/bin/check-citation-integrity.py" --json` (always pass `--json`) — the doctrine corpus's citation ratchet. **Plugin-local no-launcher script (`resolve-coordinator-bin.md` rung 3).** Deliberate skip, exit 0, when `state/baselines/citation-integrity.json` is absent for the corpus being checked — not "script absent". Exit 1 names the NEW violations per class against that baseline. **Never auto-repair them**: a citation that merely MENTIONS a filename is not a broken link, and repairing a mention makes the docs false — see `citation-integrity.md`. Report them; a genuine one is the reporter's to fix by hand. |
| 11n (EM) | `${CLAUDE_PLUGIN_ROOT}/bin/check-decision-citations.py` — the decision-id citation ratchet. **Plugin-local no-launcher script (`resolve-coordinator-bin.md` rung 3).** Deliberate skip, exit 0, when `state/baselines/decision-citations.md` is absent — not "script absent". Exit 1 names the NEW dangling ids with their citing files; exit 2 is **could not check**, reported as missing coverage. Report the checker's line in Phase 14; never halts the sweep. **Fire-response:** fix the citation, or route a genuinely lost record to the recovery plan — never `--emit-baseline` as the reply. Contract: `decisions-corpus.md` § Citation integrity. |
| 11o (EM) | `${CLAUDE_PLUGIN_ROOT}/bin/fleet-claude-md-fleet-rule-scan.py` — project `AGENTS.md` (and an unmigrated `CLAUDE.md`) holds no fleet rules. **Plugin-local no-launcher script (`resolve-coordinator-bin.md` rung 3).** Scans this repo's `AGENTS.md` and `CLAUDE.md`; in the source repo (root holds `.coordinator-dev-repo`) run it with `--fleet`. Exit 1 names `stale` lines stating a retired fleet rule: cut the line in the owning repo (memo the owner when a sibling), never edit the registry. `restated` lines are advisory, reported in Phase 14. Exit 2 is **could not check**, reported as missing coverage. Never halts the sweep. |
| 11m2 (EM) | Citation drift in the docs this run touched: `project-rag-cli verify-citations --json --project-root "$(pwd)" DOC [DOC ...]` (verdicts `moved`/`dead`) and `project-rag-cli doc-drift --json --project-root "$(pwd)" DOC [DOC ...]` (`drifted` rows), same invocation and exit-3 `no-producer` rule as 2c. Report-only, never auto-repair; no door, no hand-rolled scan. `changed-symbols` has no step here (system mapping is the atlas phases'). |
| 11p (EM) | `${CLAUDE_PLUGIN_ROOT}/bin/deferral-prose-audit.py` — deferral-shaped prose outside a plan's `## Tasks` spine, report-only. **Plugin-local no-launcher script (`resolve-coordinator-bin.md` rung 3).** The operator re-runs with `--seed` (or files by hand) only for hits they confirm; report the hit count in Phase 14. Exit 2 is **could not check**, reported as missing coverage. Never halts the sweep. |
| 11q (EM) | `${CLAUDE_PLUGIN_ROOT}/scripts/dr-hygiene-scan.py` — decision records carry no amendment, revision or superseded tail and titles state the current rule. Exit 1: rewrite each named DR whole or delete it (`DR-SUPERSESSION-EDITS-IN-PLACE-OR-DELETES`), repoint citers, fold into the commit; never add to EXEMPT without a reason. Also run `--similar-titles`: a cluster is a duplicate record; delete the restatement and repoint citers (the guard test fails on any cluster). |
| 11r (EM script) | `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/declaration_gate.py" --ratchet --shrink --ty --json` — new or changed Python/TypeScript functions declaring no return or an unannotated parameter, against a shrink-only baseline (`A-NEW-PYTHON-FUNCTION-DECLARES-ITS-RETURN`). Never halts. Exit 1: name each new finding and fix it at its source; `coordinator/bin`·`lib` rows are mirrors, reported not edited. Exit 2 or `ty` skipped is missing coverage, reported; a missing baseline is created once with `--init-baseline`. A created or shrunk baseline folds into the Phase 9 commit. |
| 13 (EM) | Skip on `--no-distill`. `update-docs-probes distill-threshold` (owns the fire thresholds; its exit code is the trigger, never restate them). Exit 1: announce to PM, chain `/distill` via Skill tool with `--threshold-report="<the probe's printed line>"`. |
| 14 (EM) | Report, below. |
| 15 (EM, `~/.claude` only) | Elsewhere: "Phase 15: skipped — not running from ~/.claude." Else follow `pipelines/update-docs/cross-repo-registry-refresh.md`. |

**tasks/ vs state/ (Phases 8b, 13):** `state/` never archived/pruned/deleted except the named
ops above (11i, 11j, 10); the 8b `state/warp/` class is reported only (`warp.consumed_cleanup`
`dry_run`, never a delete; removal is `distill.apply_disposal`'s, of a terminal run — `run-outcome.json`
present, `halted.json` not `HALT_PARKED` — with a `DISTILLED`/`PROMOTE`/`EPHEMERAL` log row; `PRESERVE`/`SKIP` keeps it;
`WARP-RUN-RECORDS-ARE-HARVESTED-BEFORE-PRUNED`). `tasks/` is the aggressive target — dated reports/topic dirs, loose
scratch, `status: superseded`/`archived` frontmatter; UUID flight-recorder dirs are
Tasks-API-managed, untouched. `state/scratch/<managed-namespace>/` is exempt. Thresholds: wiki.

**`archive/daily-summaries/` is a read-only intake path**, outside the Phase 13 artifact count — see `coordinator/docs/wiki/ceremony-calibration/daily-summary-procedure.md`.

### Phase 14: Report

Report by exception — the ≤200-word budget buys a reader's attention, not a checklist.

```
## Documentation Update Summary

**Synced:** [N] doc(s) updated (indexes, plans, memory, lessons, AGENTS.md, handoffs, artifact pruning, completion archive, repomap, preamble/callout sync) — see commit for detail
```

The report carries no housekeeping decision (keep/delete, prune, archive) for the PM: a tracked-file `git rm` is recoverable, so it never meets the external-facing gate. Resolve it in Phase 9; do not ask.

Append a line only if its condition holds:

| Line | Include only when |
|---|---|
| `**Pushed:**` | the push did **not** land — auto-push handles the routine case, and its success is not a PM line |
| `**Plugin Doc-Link Health:**` | broken link(s) or a skipped-cap notice — omit when clean |
| `**Architecture Atlas:**` | drift, staleness banner, quarterly drift note, or a leg read no-producer or declined — omit when clean |
| `**Undeclared Returns:**` | 11r found N ≥ 1 new findings (count, non-mirror count), or could not run — omit at 0 |
| `Gates not checked:` | a gate or CLI in 11f, 11g, 11h, 11i or 11j is missing coverage — name each |
| `**Frontmatter Schema Drift:**` | N ≥ 1 violations, or the sweep errored — omit at 0 |
| `**Distillation:**` | threshold fired and `/distill` was chained — omit when "not needed" |
| `**Cross-Repo Registry:**` | unreachable candidate(s), or skipped (cwd-gated out) — omit when clean |
| `**Bookkeeping cost:**` | always, when 2c ran or read `no-producer`: the dispatched agent's `total_tokens` from the Agent tool's usage result (measured, never self-reported; `0 agents` when none) plus the op's `preview_chars_total` |
| `**Repomap gate:**` | Step 9b returned a nonzero exit, could not launch, or hit its 10 s caller timeout. Report the diagnostic and say the repomap refresh was unverified. Omit a successful refresh or a fresh-RAG skip. |
| `**claudemeta Manifest:**` | regenerated on drift — omit when `--check` was clean or the generator is absent |

Every other phase's count/file-list is never its own line — the commit already carries it, and
its absence is not evidence the phase was skipped. Do not re-add "for completeness" (why: wiki).

**Maintenance checkpoint — `git.maintenance` hourly tier.** Fires after Phase 9's push, advisory,
non-zero reported, ceremony continues:

`& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-invoke.exe" git.maintenance '{"tier":"hourly","repo":"<repo-root>"}'`

Shape W above / Shape A/B POSIX — `snippets/resolve-coordinator-bin.md`. `--repo` flag refused
(`scope='none'`); `repo` goes in the JSON params, not omitted. The op maps `tier=hourly` to
`--task=commit-graph`, never `--schedule=hourly` — no schedule flag appears at this call site.
