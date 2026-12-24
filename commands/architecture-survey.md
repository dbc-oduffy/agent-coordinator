---
name: architecture-survey
description: "Build or refresh the architecture atlas (also searched for as /architecture-atlas)."
allowed-tools: ["Agent", "Read", "Write", "Edit", "Bash", "Grep", "Glob"]
argument-hint: "[--refresh]"
disable-model-invocation: true
---

# Architecture Survey — Deep System Discovery

Builds/refreshes the architecture atlas in `docs/architecture/`. Not for weekly spot-checks
(`architecture-audit`), daily reviews (`code-health`), or one-off investigation. Occupies
~25-90 min of context — not background work, and top-level EM only: a dispatched agent cannot
fan out (`A-SKILL-PHASE-NAMES-ITS-ACTOR`). Purpose, layout, rationale, retired mechanics:
`coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md`.

**Script first:** a
deterministic query decides what changed; a model reads at most a ~10k-character preview per
plan; never a fan-out over the whole corpus.

## Arguments

`--refresh` → refresh mode. No atlas + no flag → bootstrap. Atlas exists, no flag → ask the PM.
Announce the resolved mode before starting.

## Phase 0: Scope (YOU)

0. Choose the run ID and resolve the published engine root before preflight. From the repo root, run
   `python3 <plugin-root>/pipelines/deep-architecture-survey/survey_symbols_step.py --repo-root . --engine-root <published-engine-root> --run-id <run-id> --preflight-only`.
   Any `python3` can run it: the step extracts with the interpreter registered as
   `coordinator.python`, which install provisions with `symbol_extract`. Exit 3 means that
   interpreter lacks the package; exit 5 means the TypeScript extraction probe failed. Either
   prints the interpreter and the fix on stderr, and its `symbols-preflight-receipt.json` path on
   stdout. Apply the fix, then repeat preflight.
1. Read `DIRECTORY.md` if present; proceed silently if absent.
2. Discriminate scope from PM phrasing — targeted single-system / atlas-wide refresh /
   bootstrap. Classification rules: `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md` § Scope-calibration detail.
3. Derive system boundaries and the Workflow's `censusBuckets`. Chunking rules: `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md` § Chunking rules.
4. Refresh: after step 6, run
   `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/survey_select_step.py --repo-root . --run-id {run-id}`.
   The base is the later of the `--since` day (default: `last_mapped`) and the index's
   `mapped_commit`; read `base_source` and `base_reason`. `--ignore-mapped-commit` compares from the
   date. If `base_reason` says to rerun with an earlier `--since`, do so before `survey-input.json`.
   Its JSON (changed systems, their
   plans, ~10k-character previews by path, stable systems) goes into `survey-input.json` as
   `selection`, unedited; no hand churn-marking. Only changed systems are worked and reviewed: one
   in-place editing agent per `paged` system, analyst plus synthesis per unpaged one. Each entry also
   carries `paged`, `all_unsure`, `system_files`, `offered_files`, `removed_files`, `page_path`,
   `reasons_path` (the full reasons; the JSON's `reasons` is capped), `page_before_path` and
   `outcome_path`.
   Changed means content the page describes changed, or the selector is unsure. Read each
   `reasons`, `undescribed_changes`, `described_files_passed_over`, `retired_systems` and `unpaged_systems`; report the unsure and
   passed-over ones.
   The selector skips the excluded dirs step 7 passes; `excluded_systems` lists any system it dropped.
5. Select scale tier from `counts.bucketed_total`. Threshold table: `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md` § Scale-tier threshold rationale.
6. Create the scratch directory for the run ID chosen in preflight. Then hold the atlas, naming
   every system:
   `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/atlas_hold.py acquire --repo-root . --system <name> ...`
   Exit 3 stops the survey: report the holder. Exit 2 or 4 stops it as a hold failure. A survey
   that halts or is abandoned runs the same script with `release` and the same `--system` names.
   Bootstrap only, before step 7: run step 4's script as
   `--repo-root . --run-id {run-id} --capture-only --system <name> ...` with the same names, plus
   `--census-commit <full-sha>` when step 8 will pin `--source-commit`.
7. Run the consume-gate script through its settings-home launcher (`snippets/resolve-coordinator-bin.md`):
   `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/survey-consume-gate"` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\survey-consume-gate.exe"`, same arguments), feeding it the JSON config
   (`repo_root`, `agent_klabauter_root`, `run_id`, `census_buckets`, `mode`, `since`, `system_dirs`,
   `excluded_dirs`, which is required and has no default: pass `["state/", "cross-repo/"]`) on stdin. Capture its stdout verbatim and pass it straight into the
   Workflow's `INPUT.consumeGate` — a pure pass-through, do not branch on `ok`/
   `declined_reason`. Under rag-present the gate yields the tree census
   (`chunk_table.source: "tree"`) and the census wave is skipped. The agentic census wave is
   reached only when the gate declines or its output is absent/malformed — a designed, costlier path.
8. Run `survey_symbols_step.py` (same directory as the Workflow) over the consume-gate output;
   it performs the symbols extraction EM-side and writes the receipt. When the inventory is pinned
   to a commit, pass `--source-commit <full-sha>`. Every census file must exist at that commit.
   The step extracts those committed bytes in owned scratch and records the source commit in its receipt.
   Run `survey_inventory_step.py --symbols-receipt <symbols-receipt.json>` over the successful
   receipt. It writes line-oriented per-system inventory and prints a compact manifest. Include this
   manifest as `analystInventory` in `survey-input.json`.
   When the repo maintains `docs/architecture/file-index.md` with a generator, run that generator
   and set `fileIndexMode` to `generated`. The Workflow refreshes the discovery index and maps.
   The analyst manifest supplies the discovery census counts independently of the generated index.
   Write `survey-input.json`
   under the scratch dir — the consume-gate output verbatim (its `structure_path`, or null plus
   `structure_unavailable_reason`, reaches the synthesis agents from there), and the receipt as
   `symbolsReceipt` — in a per-leg directory `<run-dir>/leg-N/survey-input.json`,
   immutable once written. A receipt `halt` stops the run under that label.

Emergent-set/chunk-K detection is engine-owned. An escalation flag in the Workflow's returned
manifest → surface a re-bootstrap recommendation to the PM in the Phase 5 report; deciding it is
the PM's call, not yours.
<!-- engine-gap: field=cartography.churn.emergent producer=unknown memo=cartography-churn-live-caller-and-workday-start-staleness.md -->

The published engine reports `churn_result.skipped` while `cartography.churn` is unavailable.
Use the step 4 selector for changed systems. A skipped churn receipt can accompany a valid tree census.
`selection-census-mismatch` lists changed systems missing from the census. Reconcile the scope or
retired systems before refreshing the atlas.

## Phase 0.5-3: Invoke the Workflow

Hash the leg file's written bytes, then launch the native Workflow by `scriptPath` with `args`
exactly `{argsFile, argsSha256}`; the PreToolUse loader expands it from that file. Its header
comment documents the input shape; read it there, not a hand-copy here.

```powershell
$argsFile = Join-Path $runDir 'leg-1/survey-input.json'
$argsSha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $argsFile).Hash.ToLower()
$scriptPath = Join-Path $pluginRoot 'pipelines/deep-architecture-survey/survey.workflow.js'
```

POSIX: run `sha256sum` (macOS: `shasum -a 256`) on `$argsFile` and take the first field as `argsSha256`.

```json workflow-launch
{"scriptPath": "${scriptPath}", "args": {"argsFile": "${argsFile}", "argsSha256": "${argsSha256}"}}
```

The Workflow owns the whole extraction-through-synthesis
pipeline end to end — never hand-orchestrate it. When it returns `symbols-step-required` (the
census-fallback first leg), run `survey_symbols_step.py` with `--census-dir` set to the returned
`census_dir`, then generate `analystInventory` from the new receipt and launch leg 2 from a new
`leg-N` file (fresh hash, no `resumeFromRunId`). Resume a
rate-limit wipe on the same leg, script and args: `resumeFromRunId` stays a top-level Workflow argument. Read the returned manifest (paths plus counts); it writes every atlas
artifact. Save the final manifest unedited as `<run-dir>/manifest.json`. Mechanism detail: `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md` § What the Workflow actually does, phase by phase.

## Phase 4: Accuracy and Clarity Review (YOU)

EM-side, after the Workflow returns — its runtime has no filesystem/subprocess primitive, so
neither stage can run inside it. Why: `coordinator/docs/wiki/em-operating-model/workflow-orchestration.md`.

1. Refresh with manifest `agent_calls.refresh` above 0: run
   `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/survey_refresh_check.py --repo-root . --run-id {run-id}`.
   On exit 1 fix the named page, or restore the undeclared section from its `page_before_path`, and
   rerun. Exit 1 or 2 stops the commit: do not commit until it exits 0. At 0 calls no paged system was
   selected (no reason files): skip it and say so in the report.
2. Check the emitted atlas pages' citations with the engine-side `check-doctrine-citations` CLI,
   which HAS a settings-home launcher — Shape W shown, Shape A/B on a POSIX host:
   `& "$env:COORDINATOR_SETTINGS_HOME\bin\check-doctrine-citations.exe" --corpus docs/architecture`
   If default trees are unresolved, rerun with `--no-default-trees`, explicit `--tree` roots for
   `content_root` (the doctrine checkout), `doe_coordinator` (its plugin directory) and
   `agent-klabauter` (the stamped serving checkout), and `--plugin-root` set to the resolved plugin directory.
   Record exit status and every listed unresolvable/ambiguous citation for Phase 5's report — a
   non-zero exit means the run does not report clean.

   **This covers path resolution only.** The atlas-specific half (symbol and record citations,
   verbatim quoted spans, coverage bookkeeping) is `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/atlas-citation-check"` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\atlas-citation-check.exe"`, same arguments)
   Run it and record its counts; a non-zero exit is not a stop condition, but the number must
   shrink run over run.
3. Run `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/atlas_anchor_write.py --repo-root . --check`
   (refresh: add `--changed` with the manifest's `pages_written`; leave the flag out when it is empty); on exit 1 run it again without `--check`. Then run
   `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/atlas_anchor_reciprocity.py --repo-root .`;
   a non-zero exit from it, or writer exit 2, means the run does not report clean — record the
   listed lines in the Phase 5 report.
4. Citation and drift, script first, over the CHANGED pages (refresh: `pages_written`, skipping this
   step and step 5 when it is empty; all pages on bootstrap), by CLI
   (no import, no daemon; contract: project-rag `cli-daemonless-access.md` § Doc-ceremony verbs):
   `project-rag-cli verify-citations --json --project-root "$(pwd)" <pages>` and `project-rag-cli doc-drift --json --project-root "$(pwd)" <pages>`
   (CLI: on PATH, else `machine-local get project_rag.bin.project_rag_cli`; both missing is a refusal naming that key).
   Only a page with a moved/dead citation or a drifted span goes to a model. Exit 1/2 is a
   procedure bug: report it. Exit 3 means the index is missing: report it in Phase 5, never fall
   back to a corpus fan-out.
5. Dispatch `atlas-clarity-reviewer` once per CHANGED page, from step 4's flagged set; stable
   pages are not reviewed (bootstrap reviews every page). Collect verdicts to the sidecar.

## Phase 5: Integration and Report (YOU)

Out of scope for every agent here: `gh pr create/merge`, `git push origin main`,
`gh release create`, any `git commit` to `main` — surface a merge question to `/merging-to-main`.

1. Verify completeness (every system has a page + index row, atlas-wide artifacts present,
   frontmatter complete — including that `last_attested` was left untouched, checked by step 5).
2. RAG drift (RAG-present only): `project_subsystem_profile` vs. `systems-index.md`.
3. Flag any `last_mapped` >90 days old as narrative-drift risk. A page checked and left alone keeps
   its old `last_mapped`; say so beside the flag.
4. Write `Last full audit` in `state/health-ledger.md` — full passes only, never the targeted
   path.
5. Run the step 6 `acquire` again to claim the script-written pages; exit non-zero stops the
   commit. Atomic commit, two scoped calls, never `git add -A`:
   `git add -- docs/architecture/ state/health-ledger.md`
   A survey write is not attestation:
   `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/check-survey-attestation" --repo-root .` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\check-survey-attestation.exe"`, same arguments) must exit 0
   (exit 1 lists pages; exit 2 is could-not-check). It diffs the worktree against `HEAD`. A listed
   page means this run wrote or bumped the audit clock: restore a modified page's `last_attested`
   line to its `HEAD` value, remove it from a new page, re-stage and re-run before committing.
   Then record the mapped commit (also on a refresh with no changed system):
   `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/atlas_mapped_commit.py --repo-root . --run-id {run-id} --manifest <run-dir>/manifest.json`.
   Exit 1 wrote nothing: fix what `reasons` names and rerun; report any left. It does not by itself
   stop the commit, though the check it names may. Exit 2 is a usage error: report it. A targeted
   single-system run does no capture and no recording. Never edit `mapped_commit` by hand. Why:
   `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md` § Refresh base and mapped commit.
   `git commit -m "deep-architecture-survey: [first run|refresh] — [N] systems mapped; Last full audit bumped" -- docs/architecture/ state/health-ledger.md`
   After the commit, run `atlas_hold.py release --repo-root .` with the same `--system` names.
6. Rotation target (Shape W, `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`):
   `& "$env:COORDINATOR_SETTINGS_HOME\bin\query-completions.exe" --since "30d" --where "nature=roadmap" --format json`
   Scoring rules: `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md` § Rotation-target scoring.
7. Report to PM:
   ```markdown
   ## Architecture Survey Complete
   **Mode:** [first run / refresh]
   **Systems mapped:** [N] ([list])
   **Key findings:** [coupling hotspots, boundary patterns, notable design choices]
   **RAG drift:** [N mismatches: list / none detected / RAG absent — check skipped]
   **Narrative drift risk:** [systems > 90 days / all current]
   **Suggested rotation target:** [system name] (highest connectivity / oldest mapping)
   **Atlas location:** docs/architecture/
   **cartography_used:** [true / false]
   **In-scope file count:** [N] (from `counts.bucketed_total`; N/A on agentic fallback)
   **oversized_signal:** [unavailable — REQUIRED when cartography_used is true / N/A on fallback]
   **Atlas citation check:** [exit 0 clean / exit N — unresolvable citations listed]
   **Clarity review:** [N pages reviewed; flagged verdicts / none]
   **Changed / stable systems:** [N / M]
   **Base used:** [`base_source` — `base_reason`; N/A on bootstrap]
   **Mapped commit:** [recorded sha / refused — reasons]
   **Files offered / in system:** [system — offered_files / system_files, per `refresh_files` row]
   **Checked and still true:** [`checked_stable_systems` / none]
   **Unsure selections:** [system — reason / none]
   **Measured token cost:** [N tokens — `session-spend-report <session>.jsonl`, subagents included, via its settings-home launcher; unavailable transcript → `unmeasured: <reason>`, never a guess]
   ```
8. Clean scratch — only after commit succeeds; the maker deletes its own run dir under
   `paths.scratch_root`:
   `python3 ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/survey_select_step.py --repo-root . --run-id {run-id} --clean`
   (prints `{"cleaned": true|false}`).

Failure modes and every retired-mechanism detail: `coordinator/docs/wiki/skills-corpus/architecture-survey-residue.md`.
