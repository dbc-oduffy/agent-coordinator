# Lessons and Setup — Residue

Detail relocated from `coordinator/skills/setup/SKILL.md` and `coordinator/skills/learn-lessons/SKILL.md`
to keep them inside their weight budget. The skill bodies carry the rules; this page carries the detail.

## Setup probe detail (Step 6)

- Probe 0 passes on marketplace registration OR live `--plugin-dir` resolution (`PASS (live-resolved)`).
- Probe 1: optional `--settings <path>`; omitting `--plugin-dir` FAILs a live-resolved install.
  `PASS`/exit 0, `[WARN]`/exit 0 if settings.json is missing or unparseable, else `FAIL`/exit 1.
  Retired `<name>@<marketplace>` keys `[WARN]`; `--prune-retired` removes them.
- Probe 2: every coordinator-owned hook path in `<PLUGIN_ROOT>/hooks/hooks.json` must exist.
  `PASS`/exit 0; `FAIL` lists the missing paths, exit 1; `[WARN]`/exit 0 when hooks.json is absent,
  unparseable, or has no coordinator hooks.
- Probe 3: `PASS`/exit 0, `FAIL`/exit 1. Probe 1's WARN propagates here.
- Probe 4: the interactive `claude.exe` must be a DIRECT child of the invoking shell. `PASS`/exit 0,
  `FAIL` names the offender/exit 1, `SKIP`/exit 0 on non-Windows or with no rendered launcher pair.

## Setup Group EM home remote

With `gh` authenticated and no operator opt-out, create or reuse one private repo per owner and push
the shared branch. `remote_opt_out` values: `gh-absent`, `gh-unauthenticated`, `declined`.

## Learn-lessons discovery detail

Changelog-first: the weekly changelog, then condensed daily logs for impactful changes; only batons
joined to those plans by `deliverable_id` are lifted. `doc-topic-groups` is read one `--group <id>`
or `--cursor` page at a time (CLI via `machine-local get repos.project_rag`). Previews stay ≤ ~10k
chars per plan.

## Learn-lessons local flow detail

Step order: `lessons_mechanical.py prepare --repo-root <repo> --run-dir <run_dir>` runs the age-sweep
and mechanical dispositions (rows missing a required field are `malformed`, never triaged) and packs
the residue into `<run_dir>/prepared.json`. Fire
`Workflow({scriptPath: coordinator/pipelines/learn-lessons/lessons-triage.workflow.js, args: {prepared, budget_tokens}})`
with the parsed `prepared.json` and the default budget; save `synth_results` and `budget_ledger` as
`<run_dir>/synth-results.json` and `<run_dir>/budget-ledger.json`. `finalize --run-dir <run_dir>`
applies refute-upheld verdicts and reports `residue_for_grind` and `remaining_budget`.

Empty residue: go to the Phase 8 report. Non-empty: emit `emit-dispatch-workflow --queue state/lessons
--profile lessons --appetite standard --out <repo scratch dir>/<run>.workflow.mjs --repo <target repo>`
over that residue only and fire with the `Workflow({scriptPath, args})` call it prints, never `--fire`,
passing `budget_tokens: <remaining_budget>`: a hard cap. Routing records land under `<run_dir>/records/`,
never `state/lessons/`.

## Learn-lessons post-run and cross-repo detail

Post-run consumption by type: `baton` → cluster and mint batons carrying triage's sizing evidence, no
second gate; `route-to-central` → `coordinator-lesson-promote` per row with `--title-file`/`--body-file`;
engine-originated types → counted in Phase 8, rows left open. Related: `${CLAUDE_PLUGIN_ROOT}/snippets/em-operating-doctrine.md
§ How to Plan and Hand Off, "Improvement Queue"`.

The sibling EM commits only its own row's `promoted_to` stamp; the central-mode EM commits the outbox
file(s) before the central route run reads them. `defer` rows go to `coordinator-queue-append --schema
improvement-queue` with `queue_scope: central`; `reject` rows close as `discarded` through
`backlog-grind-assemble grind-row close`. The Phase 8 report cites
`state/queue-grind/<profile>/runs/<run-id>.json`; there is no dry-run mode.
