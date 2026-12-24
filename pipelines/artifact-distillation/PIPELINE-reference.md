# Artifact Distillation — Pipeline Reference

> Detail sections moved out of `PIPELINE.md` to keep it within its size cap. Each section below is the full text of the same-named `PIPELINE.md` section; `PIPELINE.md` carries a stub pointing here. Read only the section the current step needs. The mandatory phases (2, 2.5, 3a, 5) are inline in `PIPELINE.md`; their subagent-side residue is at the end of this file.

---

## Scripted vs judgment

The EM runs `distill_mechanical.py prepare` before the Workflow and `finalize` after it (`commands/distill.md` § Execution vehicle). Scripted, no agent: input and shard load, deterministic topic-key clustering, source-hash, candidates, promote, verify-citations, archive moves, scratch drop, index regen. `prepare --pointer-index PATH` (JSONL `{path, heading, start_line, end_line, tag}` per line; a malformed line exits 2) leaves nuggets whose source path the index lists out of synth, homes the rest like any other nugget, and carries a `pointer_index` note in every synth payload. A repo whose single launch exceeds the launch budget is sharded: prepare writes `prepared-NN.json` per shard (a set of synth payloads, at most 3, never splitting a cluster across shards) plus `shards.json`; the Workflow fires once per shard, `finalize` takes one `--manifest` per shard and merges them into `merged-manifest.json`, and leg 2 resumes shard 0's run only. Coverage and disposal run once, after the merge. A repo that fits keeps the single `prepared.json`. A scope sharding cannot fit is cut by files into batches indexed in `launch-batches.json`, each launched and finalized in order under its own run id; the last to finalize promotes the parent's watermark.

### Judgment sites

An agent runs only at these sites; each is prose or classification that needs a model.

- Logs-first plan triage (Haiku), when the prepared batches cite plans
- Nugget scan (distill-writer, Haiku) only over a file prepare left unclassified; normally no scan runs, because prepare gives every file it reads one fate (`prepared.classifiedFiles`): lifted nuggets or a recorded file fate
- Synth: at most 3 single-turn, no-tool schema calls on `coordinator:distill-synth`, one prepared synth batch each (the model classifies nothing and reads nothing)
- Judgment corpus and per-cluster judgment mining
- Contradiction detection and escalation (Opus)
- Citation-repoint apply
- Artifact re-entry
- Phase 0 reality-check scout and handoff outlier scouts (EM-dispatched, outside the Workflow)

Curated clusters (`distill.write_curated_clusters`) stay an accepted input to the grouping.

### Lift and classification rules

- **One classifier.** `artifactClassOf(path, logRoots)` in `distill-harvest.workflow.js` returns `intake | triage-only | completion | plan | live-plan | cross-repo memo | handoff | unrecognised`. Plan triage (`planPathsOf`) and the Phase 3d class check (`enforceIntakeAndClass`) both call it, so a path has one class in every phase. Top-level `archive/plans/` and `archive/specs/` are `plan` (delete-eligible); `docs/plans/**` and nested archive plans/specs are `live-plan` (triage input, PRESERVE with its own `live-plan` reason, never a delete cohort). `cross-repo/archive/`, `archive/cross-repo/` and `state/cross-repo/archive/` are `cross-repo memo`. The `triage-only` directories equal `_TRIAGE_ONLY_DIRS` in `distill_mechanical.py`.
- **Plan triage status.** When plans exist and every one was prepared, `plan_triage.status` is `skipped-all-prepared` with the admitted plan count; `skipped-no-plans` means no plan was admitted.
- **Tasks skip.** The lifter never lifts an H2 titled `Tasks` or `Task spine`, nor any fenced `yaml plan-tasks` block; a plan whose only content is the spine records an EPHEMERAL file fate. Design, decision and what-I-learned sections lift per sub-bullet.
- **Historical stamp.** In a plan whose frontmatter `status` is `implemented`, a nugget from an H2 titled Problem or Background carries `historical: true`; `synth_inputs` copies it into the synth entry, and synth lands it only as a dated worked case (`Worked case, observed <date>: ...`), never as a present-tense claim.

---

## Path bounds

`prepare`, `collect` and `finalize` judge a path after links are resolved. Allowed roots:

- the `--repo-root` repo;
- the run folder: `--out-dir`, else `state/scratch/artifact-distillation/<run-id>` (an `--out-dir` containing the repo is refused);
- for `--transcript-dir` only, `<Claude config>/projects/<slug of the repo path>/` (config: `CLAUDE_CONFIG_DIR`, else `~/.claude`).

A path outside them halts the run with `path-escapes-repo`; `detail` names the path and why. `rebase-prepared` may read a prepared file from outside the repo, but not from a listed repo.

/distill may run on any repo that is not on `distill.refused_repos`. `check-allowed` is the first step of a run: it halts on a listed repo and prints how many repos, senders and words are left out, and in `linked_run_folders` any of `state`, `state/warp` and its run folders that is a link or a Windows junction (then nothing is deleted, unless the engine's clean-up checks for links itself: `commands/distill.md` § Limits in force).

`distill.refused_repos` (machine-local, optional array) refuses those repos, even from inside another one. Absent means none, and so does a misspelled key: check `refused_repos_listed` in the `prepare` and `finalize` reports. Set but empty halts. Every entry must name a folder that exists on this machine; otherwise, or if the list cannot be read, every run halts with `refusal-list-unreadable`. Add each repo with `machine-local array-append distill.refused_repos '${repos.<key>}'`; the writer refuses the absolute path of a repo that has a `repos.*` key, and takes one for a repo that has none. Then check the list with `machine-local get distill.refused_repos`.

`distill.refused_senders` (machine-local, optional array of repo names) leaves out every document those repos sent here; repos on `distill.refused_repos` are included without listing them twice. The harvest and the pointer index skip such a document and the pointer page loses its entries; it is never proposed for deletion. The sender is read from `from:`, `from_repo:`, `sender:` or `source_repo:` in the header; a document with a listed name anywhere in its path is left out as well; a cross-repo memo with no readable sender is left out too. `prepare` reports `refused_senders_listed` and `left_out_by_sender`. `memos` filters the cross-repo specialist's list the same way, and `rebase-prepared` halts with `refused-sender` when a file prepared elsewhere names such a document. Inside a listed repo its own folder name does not count, so its own documents stay in; those of the other listed repos are still left out. A document of this repo that quotes a listed repo is not recognised.

`distill.refused_words` (machine-local, optional array) leaves out every document whose path contains one of these words, in any case and inside longer words, the same way as a refused sender's document. A word has at least three letters, digits, dots, underscores or hyphens. `<repo folder>:<word>` applies the word in the repo with that folder name only. Only the path inside the repo is matched: a document that mentions a word under another name is not recognised, and wiki pages already written stay readable to the run. No finding lands on a page with a listed word in its path (`listed-word-in-page-path`). `check-allowed`, `prepare` and `memos` report `refused_words_listed`; `prepare` names the documents in `left_out_by_sender`, `memos` in `left_out`.

`distill.no_history_repos` (machine-local, optional array of repo folder names) keeps the scripts from searching or comparing the files of an old commit of that repo. A note whose source names something missing from today's tree then lands marked as not checked, and none is held as stale; a note that itself cites a missing file is rejected as before. The pointer pass rereads every file. Commit ids, trailers and the file names a commit changed are still read. This list, and `<repo folder>:<word>`, go by the checkout's folder name: list a second clone or worktree under its own name. `check-allowed` reports `searches_old_commits`.

`prepare` deletes the digest `distill.scope` wrote for a document it leaves out; run `distill.scope` again if the lists are relaxed. `check-run` ignores names in the git status the harness puts in every agent's transcript.

After a run on a machine with listed repos or words, run `distill_mechanical.py check-run --repo-root <repo> --run-id <id> --input-file <the scope prepare read> --transcript-dir <dir>` (repeat the flag per launch). It halts with `run-check-failed` when an agent opened a file the run did not give it (searching a whole folder counts), or a transcript, run file or committed page names a listed repo; it prints places, never text. The run gives an agent the batch files, the sidecars and citing files `prepare` listed, the wiki, the run folder and the plan-triage log folders. A document cited by a left-out one keeps its citations and is not deleted. A hit stops the rollout until it is explained. Text pasted without its repo's name or path is not seen, nor is a file a program opened without naming it on its command line.

- Covered: a listed folder, everything under it, and any worktree or redirected `.git` that shares a listed repo's git data. A separate clone is a different repo and is not covered.
- A listed subfolder halts the run when an input names it, when it lies in a folder the run walks (run, wiki, decision, handoff or register folders), or when the pointer pass with `--widen` finds a tracked document in it. Otherwise name searches skip it and `finalize` names it in `refused_folders`.
- On Windows, a program the run needs, sitting in the current folder or the repo root, halts it with `program-in-current-folder`, unless that folder is itself an absolute PATH entry. This has not been run on Windows.
- Not covered: agents opening files themselves; engine programs, which run from the engine checkout even if it is listed; git data borrowed through `objects/info/alternates`; `core.worktree` in a repo's git config; a link swapped in between check and read.

---

## Phase 1: Artifact Scanning (Haiku, parallel)

**Model:** Haiku. **Dispatch:** All batches simultaneously.

One Haiku agent per batch. Each agent reads every artifact in its batch and extracts structured "knowledge nuggets."

**Input types:** `docs/plans/*.md` (canonical specs) and scaffolding stubs in `tasks/<feature>/stubs/`. **`archive/handoffs/*.md` is not an input type** — handoffs are not a knowledge source; they get the bounded outlier scan in Phase 0 and never enter a Haiku batch.

**Nugget types:**

- `[DECISION]` — a choice that was made. Include optional `superseded_by:` field if a later artifact in the same batch reverses this decision.
- `[SUPERSEDED]` — a decision or pattern explicitly reversed in a later artifact. Tagged with the reversing artifact reference. These are NOT extracted as active knowledge — they exist so downstream agents can detect contradictions rather than silently presenting outdated guidance.
- `[KNOWLEDGE:{system}]` — architecture, patterns, conventions, gotchas. The `{system}` tag matches architecture atlas system names where possible.
- `[EPHEMERAL]` — task lists, agent logs, "next session should..." → no lasting value
- `[AMBIGUOUS]` — can't classify with confidence → surfaced for Sonnet judgment in Phase 2

**Format awareness:** Haiku receives format hints per batch from Phase 0. YAML frontmatter in artifacts is parsed as metadata (dates, status, branch info), not classified as prose knowledge.

**Per-batch digest and guide subset (workflow vehicle):** a batch from `distill.workflow_input` may carry `digestPath` (a per-file digest the scan agent reads first, opening an original only when the digest is not enough) and `relevantGuides` (the ranked wiki guides this batch may check, project-rag when present, lexical otherwise). `distill_mechanical.py prepare` carries both through into `args.prepared` untouched, and `distill-harvest.workflow.js` renders them in place of the full slug list; a batch lacking them renders the full list as before. Nugget `source` and `file_fates` still name the original file paths, one fate per file, and Haiku still classifies.

**Guide lookup routing.** The scan brief and `agent-prompts/phase-1.md` send guide and wiki lookups through project-rag (`project_symbol`, `project_semantic_search`, `project_file`, plus the guide outline from `coordinator_core/distill/guide_index.py`); Grep and Glob are the fallback only after two project-rag errors.

"Haiku catalogs; it does NOT synthesize or judge. Completeness matters more than analysis."

---

## Phase 1.5: Scout Quality Gate (script, no agent)

`scanQualityGate` in `distill-harvest.workflow.js` checks each scan batch's return.

**Checks:**
- Every file has a nugget or a fate line
- Required fields per nugget type are present
- Every source is a file of the batch

**Verdicts:**
- **PASS**: all of the above hold
- **THIN**: over 20% of files missing
- **FAIL**: fields missing on over half the nuggets, or over half the sources outside the batch

THIN and FAIL are retried within `SCAN_ATTEMPTS`; a batch still not PASS is a failed batch whose files are `SKIP`. Missing files at or under 20% are logged and `SKIP`.

---

## Phase 3c: DIRECTORY_GUIDE.md Assembly (Coordinator, mechanical)

**Model:** Coordinator (no subagent). **Runs after:** `distill-harvest.workflow.js` returns, before Phase 4 — despite its number, Phase 3c is deliberately NOT a mid-chain stage inside the Workflow. Phase 3d (script rows from `finalize`) does not consume Phase 3c's output, so no EM turn is needed between them; Phase 3c stays a post-Workflow, pre-Phase-4 coordinator step because it is already mechanical and needs no agent.

The coordinator reads Phase 2 scratch frontmatter + Phase 0 wiki inventory and writes the `DIRECTORY_GUIDE.md` index table directly. This is index construction, not judgment — no subagent dispatch needed.

**Ordering rule:**
- Alphabetical-by-guide-filename within each section.
- Sections appear in the order already present in `docs/wiki/DIRECTORY_GUIDE.md`.
- New sections (if any) append at the end.
- No reordering of existing rows beyond what new-guide insertion requires.

**Inputs the coordinator reads:**
- Phase 2 scratch files — frontmatter lists any new guide names produced
- Phase 3b dedup output — canonical wiki page names for the DIRECTORY_GUIDE.md table
- Existing `docs/wiki/DIRECTORY_GUIDE.md` — current table rows preserved, new rows inserted alphabetically
- Existing `docs/wiki/*.md` and `docs/decisions/*.md` filenames — the canonical on-disk name set for the new-guide collision check below

**Fuzzy-name overlap check on NEW-guide proposals.** For every new guide name in the Phase 2 frontmatter, compare its filename stem against every existing `docs/wiki/` / `docs/decisions/` filename stem. Flag a **near-duplicate collision** when stems match after normalizing (strip `-shape`, `-design`, `-v2`, date prefixes, and pluralization; case-insensitive; or one stem is a prefix/substring of the other with ≤4 trailing chars difference — **but apply the prefix/substring rule only when the shorter stem is ≥8 characters**, so short distinct stems like `auth` vs `author`/`oauth` do not trip a false collision, while `onboarding-flow` vs `onboarding-flow-shape` still does). Example: proposed `onboarding-flow.md` collides with existing `onboarding-flow-shape.md`. For each flagged collision, do NOT silently create the new guide — surface it in the Phase 3c preview under a `## New-guide collisions (PM decision)` heading with both names and a one-line recommendation (merge into existing guide vs. confirm genuinely distinct). The collision is reported in the Phase 4 summary — **it adds no halt and never blocks auto-proceed.** This is the duplicate-guide gate — detect-then-surface, never detect-then-silently-create (coordinator/`CLAUDE.md` § Implementation Standards — "detect-then-silently-pick is a footgun").

**Output manifest:** The coordinator writes a `directory_entries:` YAML manifest alongside the preview, at `state/scratch/artifact-distillation/{run-id}/phase3c-manifest.yaml`. Schema:

```yaml
schema_version: 1
directory_entries:
  - topic: <text>
    wiki_path: <path>
    summary: <text>
    status: <text>
```

`status` values: `new` (guide created this run), `updated` (existing guide with new sections), `existing` (unchanged entry carried forward). The manifest is the machine-readable source-of-truth for Phase 5 Apply-Agent B's bookkeeping slice. The prose preview at `phase3c-directory-guide-preview.md` is generated FROM the manifest for PM review at Phase 4 — the manifest is authoritative; the preview is the human-readable derived view.

**Output:** Updated `DIRECTORY_GUIDE.md` preview written to `state/scratch/artifact-distillation/{run-id}/phase3c-directory-guide-preview.md`. This is coordinator-written — included in the Phase 4 summary.

---

## Coverage Gate (Coordinator, mechanical — retired the former Phase 2.7-QG Haiku wave)

**Model:** none — mechanical JS, no agent dispatch. **Runs:** in-process, inside
`distill-harvest.workflow.js`, immediately after Wave 2 (the Workflow's synth stage, the
resumable-Workflow equivalent of Phase 2) succeeds — before the in-Workflow Phase 2.5
(`judgment-mining-2-5`) stage.

**Retired: the former "Phase 2.7-QG" Haiku ×M-per-cluster wave.** The check is a pure set-diff —
each cluster's returned `dispositions:` nugget IDs vs. its assigned nugget IDs from the
Clustering/Consolidation output — with no semantic interpretation (set membership only). That is
exactly the shape of work a dispatched Haiku agent adds zero judgment to and only adds cost,
latency, and nondeterminism (an agent can misread its own scratch file); doing the diff as free
JS in the Workflow script removes all three.

Finalize derives each nugget's disposition from the ops' cites: cited (`ADD_SECTION`), `JUDGED:<reason>` (a valid `nugget_reasons` entry, or its topic's `no_ops_reason` when nothing
landed there), or `uncited`. `distill_measure` reports three-way coverage as separate numbers:
`covered_by_ops`, `covered_by_judgment` and `uncited_in_op_topic` (plus `uncited_in_noop_topic` and
`unreturned`; the five sum to `assigned`); `covered` stays as `covered_by_ops`. The Workflow logs
`covered/total` nugget counts plus the gap topic keys every run, whether or not any gaps exist (no silent caps).

**Gaps:** a nugget no synth op cites and no reason covers is reported `uncited` and carries to the next run; no
gap-synth call dispatches. A `[DECISION]` nugget lands as a wiki op; one no op cites is `uncited` like any other, and the run does not halt.

---

## Artifact-Level Send_Back Re-Entry (folded into the Workflow — off the default path)

**Model:** Sonnet, `coordinator:distill-synth` (no tools). **Gate:** runs only with `args.reentry: true`
and Phase 3d status `ran` (rows arrived). Without it every `SEND_BACK` row resolves `BLOCKED`, the
reason naming re-entry as off the default path, and no `artifact-reentry` agent is dispatched.

`findCoverageGaps`' shape lifted from nugget level (§ Coverage gate, Clustering Interstitial
above) to artifact level: Phase 3d's `SEND_BACK` disposition means "not yet harvested, not
settled" — carrying it forward unresolved is the exact defect this gate exists to close.

Each round: compute the current `SEND_BACK` set, cut each original synth payload down to the page
topics holding those artifacts' nuggets, and dispatch one `distill-synth` call per such payload. The
returns are synth returns (ops, nugget reasons), never page writes: the run returns
them as `reentry_manifest` (the `promote_manifest` shape) and `distill_mechanical.py finalize --manifest
<reentry_manifest> --no-scratch --no-archive` splices them through the same cite-checked path as the
promote manifest. No re-entry row resolves `DELETE` in-run: a row with returned ops is `BLOCKED`
"pending finalize of reentry_manifest"; one with no page-topic nugget or no returned op is `BLOCKED`
naming that.

**Same three properties as the nugget-level Coverage Gate:**
- **No silent caps.** Every round logs covered/total (settled vs. still-`SEND_BACK`) whether or
  not any `SEND_BACK` rows remain, before dispatch decides whether to run.
- **A re-harvest failure is caught and logged**, never a run-blocking halt — a batch cluster
  whose call fails to return leaves its artifacts `SEND_BACK` for the next round (or the cap
  below), the same non-fatal degrade the Coverage Gate's `unresolved_gap_clusters` gives.
- **Bounded re-entry.** Capped at `SEND_BACK_REENTRY_CAP` (2) rounds. An artifact still
  `SEND_BACK` after the cap becomes `BLOCKED`, naming the cap and the original missing-citation
  reason as the cause — never a silent `SEND_BACK` carried forward into the next `/distill` run.

**Run completion condition.** A `/distill` run ends only when every in-scope artifact's final
disposition is `DELETE`, `PRESERVE`, or `BLOCKED`-with-a-named-cause. A non-empty `SEND_BACK` set
in the run's deletion rows at the point this gate finishes
is an **incomplete run** — this gate's bounded re-entry plus cap-to-BLOCKED conversion is what
makes that condition true unconditionally, without requiring a separate EM turn between Phase 3d
and Phase 4.

---

## Subagent-side residue of the inlined mandatory phases

Read only by the subagent or its prompt author (belongs in `agent-prompts/<phase>.md`; recorded for the template-owning row).

**Phase 2 delta format for existing guides** — structured operations, not prose diffs: `ADD_SECTION(after: 'existing_heading', content: '...')`, `UPDATE_SECTION(heading: '...', content: '...')`, `REMOVE_SECTION(heading: '...')`. Unchanged sections are NOT included in the delta, which prevents guide drift. **New-guide creation is proactive, not conservative:** a system tag with ≥3 nuggets and no existing guide must get a new guide, not an appendix to a catch-all; research outputs and executed specs are strong signals even at lower counts. A new guide is a full document in standard format (H1 title, optional TOC, architecture overview, reference tables, cross-references) and is noted in the batch scratch file so Phase 5 can update `docs/wiki/DIRECTORY_GUIDE.md` and `docs/README.md`. Each Phase 2 scratch file opens with a `dispositions:` YAML frontmatter block listing every assigned nugget ID with its operation and target (`agent-prompts/phase-2.md` § Disposition Manifest).

**Phase 2.5 / 3a briefs.** The Workflow builds both dispatch briefs inline (`agent-prompts/phase-2-5-judgment-mining.md` and `agent-prompts/phase-3a.md` document the unchanged guidance).

**Phase 5 apply-agent roles.** Apply-Agent A: for each existing guide in its group with a Phase 2 scratch file, apply the delta operations mechanically; for new guides write the full content from the scratch file; done when every target path in its `dispositions:` entries appears in `git diff --stat`. Apply-Agent B: cross-cutting gotchas, lessons and cross-references flagged by Phase 3a/3b, then `docs/wiki/DIRECTORY_GUIDE.md` (from the Phase 3c manifest) and `docs/README.md`; done when every target path in its manifest entries appears in `git diff --stat`.
