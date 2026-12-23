---
name: learn-lessons
description: "Turn lesson entries into doctrine changes."
engine-role: backlog-workflow
allowed-tools: ["Read","Write","Edit","Bash","Grep","Glob","Agent","Skill","AskUserQuestion","TaskCreate","TaskUpdate","TaskGet","TaskList"]
---

# learn-lessons — Lesson Processing and Queue Activation

Runs the `lessons` queue-grind profiles over `state/lessons/*.yaml` (and `state/lessons-outbox/`
in central mode) as change-requests against doctrine, agent prompts, hooks, scripts, wiki guides,
and improvement queues — one destination + change-kind per lesson. Success: doctrine and queues evolved. **Supersedes `coordinator:lesson-triage`.** Taxonomy, change-kind
dispatch, promotion-sprint procedure and phase mechanics: wiki.

**Grinder defaults**: script-first triage folds duplicates and closes already-applied lessons
before an agent sees one; every run carries a default `budget_tokens`; the EM reads 25/50/75%
checkpoints; each applied lesson is one scoped commit per green row.

**Every coordinator CLI named here is engine-homed** — resolve per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`, never a bareword.

**Announce:** "I'm using the coordinator:learn-lessons skill in `<mode>` mode." Default: cwd
`~/.claude` central → `central`; else `local`; PM can override.

## Pre-dispatch

Run every check registered for `learn-lessons` in `coordinator/skill-preconditions.yaml`
(`A-FRESHNESS-THE-OPERATOR-MUST-REMEMBER-IS-NOT-MAINTAINED`) and state each verdict in every
dispatched brief. Stale or missing: the entry's `on_stale` applies (`queue` = one line in the brief and report, never a reindex).

## Hard Rules (not engine-enforced)

- **Actor split.** The run's committer stage commits the run's fixes and closes. The EM commits
  everything outside a run: post-run promotes and `promoted_to` stamps, baton minting, `pm_decision`
  writes, the run stamp. A dispatched lead never commits.
- **No-defer.** A `wiki-append`/`wiki-new` record with a named destination applies THIS run, bar a
  structurally-required cross-mode block (`strip-local` before its central commit SHA lands) or a record awaiting an adjudicator verdict.
- **Wikis are the default destination.** `doctrine-edit`/`memory-pointer` are doctrine-plane-only
  — a worker NEVER emits either; downgrade to `wiki-*` + `doe_escalation: true` before the EM's `pm_decision` write.
- **Extraction never runs through an LLM** (`extract-lessons`); routing judgment can, behind the verify gate.
- **Mechanical-contract lessons need an executable witness** (test, live behavior, official docs);
  discard if none or one contradicts the claim.
- **Domain-looking universals default to `retag-local`**, never a blind `[universal]` replace.
- **A `wiki-append`/`wiki-new` target must be reachable** from a traversal surface (index, skill step, dispatch preamble).
- **Local mode auto-applies** `discard`/`wiki-append`/`retag-local`/dedupe/age-sweep plus tradeoff-free `agent-prompt-edit`, `hook-edit`, `script-edit`, `snippet-sync-update`, `project-structural` rows below plan weight; `doctrine-edit`, `memory-pointer`, `doe_escalation` and product/taste rows go to an adjudicator agent, never the PM.
- **No lesson or distill decision goes to the PM.** Central mode: the EM, sole writer of `pm_decision`,
  writes it from the route run's verify verdict — pass → `apply`; refuted twice as already covered →
  `reject`; any other refutation or `needs-judgment` → an adjudicator agent rules `apply`/`defer`/`reject`.
  Per-cluster allowed.
- **A strip run follows the apply run it cites** — no row strips before its central commit exists.
- **Fail-close:** a strip-list id with no routed sibling record blocks the `COMPLETE` sentinel; the EM re-runs the route or apply run.
- **Universals-pending is a post-run count:** surface ≥ 20 `route-to-central` in the Phase 8 report with a central-run recommendation.
- **Never fabricate a routing `id`** or hand-correct a router's output — re-dispatch it.
- **An emit refusal is reported, not routed around.**

## Phase Flow (invocation pointers — mechanics: wiki)

Central flows: `coordinator_core.learn_lessons_pipeline`'s `apply` entrypoint emits the Phase 8
`COMPLETE` stamp as an engine directive — read it from the fired decision object, never derive it.
Local reads no engine brief or roots op.

Discovery: the target repo's own `state/lessons`. **Candidates come from the changelog-first
triage `/distill` runs, never a whole-queue model read**; each lifted baton's `## What I Learned`
bullet is a candidate, never an auto-promote. Since-last-run set: `project-rag-cli doc-delta --json
--project-root "$(pwd)" --since <watermark>` (a commit sha, a `YYYY-MM-DD` date or `gen:<n>`),
ripeness `project-rag-cli doc-corpus-digest --json --project-root "$(pwd)"`, clusters `project-rag-cli doc-topic-groups --json --project-root "$(pwd)"`
(CLI: on PATH, else `machine-local get project_rag.bin.project_rag_cli`; both missing is a refusal naming that key; exit 3 is a named
`no-producer` line, never a git or frontmatter scan). Cluster and dedupe model-free, one synthesis
for each topic; spend counts against `whole_backlog_token_bar` in `coordinator/contract/ceremony-budget.json`,
one run a `slice`. Never fan out over the corpus.

One flow per run kind: `pre-run directives → emit → fire → consume hand-back → post-run directive`:

- **local:** `prepare -> triage workflow -> finalize -> bounded grind` via
  `coordinator/pipelines/learn-lessons/lessons_mechanical.py` (`coordinator/pipelines/learn-lessons/PIPELINE.md`).
  `lessons_mechanical.py prepare --repo-root <repo> --run-dir <run_dir>` → fire
  `lessons-triage.workflow.js` (args `{prepared}`) → `lessons_mechanical.py finalize --run-dir <run_dir>
  --journal <notice's journal.jsonl>` (reports `residue_for_grind`, `remaining_budget`; Phase 8
  lists `id_repairs`, `rejected`, `reasked`, `unrefuted`, `tokens`). No residue: Phase 8. Else: emit
  `emit-dispatch-workflow --queue state/lessons --profile lessons --appetite standard` over that residue only, fire the printed `Workflow` call
  (never `--fire`) with `budget_tokens: <remaining_budget>`, a hard cap. Records land under
  `<run_dir>/records/`, never `state/lessons/`. Step commands, mechanical rules:
  `coordinator/docs/wiki/skills-corpus/lessons-setup-residue.md`, `coordinator/docs/wiki/lesson-triage/learn-lessons-mechanical-dispositions.md`.
- **central route:** drain the outbox, then assert cross-plane emptiness first (a FAIL stops the
  run; the EM repairs the plane split). Emit `--queue state/lessons-outbox --profile lessons-central-route`,
  fire, then the EM writes `pm_decision` per row (see Hard Rules) and commits. Defer/reject
  handling and cluster rulings: wiki § Phase flow detail.
- **central apply:** emit `--profile lessons-central-apply`, fire, then write the run stamp once
  every apply commit has landed and the fail-close holds.
- **strip:** emit `--profile lessons-strip` per repository after the apply run (`--where
  promoted_to in [...]` from its settled list); a project EM's sibling launch needs the session's standing cross-repo commit assent.

Commit authority stays EM-only. **Post-run consumption:** `needs-judgment`,
`doe-escalation`, `direction-call` → an adjudicator agent, never the PM; `route-to-central` →
`coordinator-lesson-promote` per row, then write `promoted_to` and commit; other types: residue page.

Cross-repo channel, no-dry-run: residue page.

Emit the Phase 8 end-of-run report (exempt from the ≤200-word budget) from the engine's receipt and
hand-back document, total tokens against the bar, before the `COMPLETE` sentinel. `COMPLETE` is
blocked while a route-run row carries no `pm_decision`, or the apply run handed back an
engine-originated type; the top-level EM writes it last, after every apply/commit lands.

Wrap the report in the marker pair (`em-pm-comms-instrumentation.md` § The ceremony-mandated marker):

```
<!-- ceremony-mandated:start -->
...the Phase 8 report...
<!-- ceremony-mandated:end -->
```

## Anti-Patterns

Central promotion with no EM `pm_decision`; `git add -A` for strips; deleting a discard before
archiving; default-routing to CLAUDE.md; defer-chaining wiki promotions; a hand-rolled emitter fallback. Full list: wiki.

Profiles: `${CLAUDE_PLUGIN_ROOT}/queue-profiles/lessons*.yaml`.
