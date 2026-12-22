# Deep Research Pipelines

Research runs on the EM's sizing, not on a PM gate. The EM names what the answer is worth, and
`/coordinator:research` fires the matching run. Tripwire: `A-RESEARCH-RUNS-ON-THE-EMS-SIZING-NEVER-A-PM-GATE`.

## Value classes

| Class | The PM's words | Run |
|---|---|---|
| `scouts` | "searches so I don't spend my own context" | one Sonnet scout per question (up to 8), optional Haiku probes for local targets, one grounding agent; a scratch digest |
| `corpus` | "knowledge for a roadmap" | the named-source manifest pipeline, with coverage audit |
| `unblock` | "unblock us" | the unblock-us diagnostic team; `depth` sets how deep; works over the EM's own repos too |
| `spike` | "spike it" | a binary verdict on one unproven mechanism; procedure in `coordinator/skills/spike/SKILL.md`. Spike is the research door's verdict class |

Scouts is the default for a bare ask. A `corpus` or `unblock` run needs a sizing carrying a `research`
block: `value_class`, `appetite`, `sources[]` (`web|repo|structured|notebooklm`), `depth`
(`standard|deep|deeper|deepest`), and `targets[]` of `{source, ref}` (repo path or `machine-local` key,
structured spec path, NotebookLM URL). Without targets a repo, structured or NotebookLM run cannot
be scoped.

## Who fires it

Any EM fires `/coordinator:research` at any tier, on its own sizing. A dispatched agent never fires
it: scouts, workers and reviewers are not EMs. A scout doing a web brief uses WebSearch and
WebFetch directly; when the brief names a local clone it reads the clone with Read/Grep/Glob first
and searches the web only for what the clone cannot answer. The scouts tier is a Workflow the EM fires, not a subagent invoking the pipeline.

## Appetite notch

`research.appetite` moves the tier one notch: `small` is one notch down, `medium` is as classed,
`large` is one notch up. It is distinct from the top-level budget `appetite` on the sizing, which is
never read for tiering. Naming `sources[]` is honoured above scouts.

## Tier to manifest

The engine resolves the tier (`research.shape` returns `{tier, reason}`); the stage graphs live in
`coordinator/pipelines/`.

- **Scouts** -> `scouts.manifest.yaml`: probe (optional, gated on `local_probe`), scout, grounding.
  A multi-question ask takes repeatable `--ask`, repeatable `--target web|repo=PATH|local=PROBE`
  bound to the preceding `--ask`, and `--split|--combine`; contract:
  `coordinator/contract/scouts-ask-fragment.md`.
- **Corpus** -> one source manifest per `sources[]` entry (web, repo, structured, notebooklm), each
  ending in a coverage-audit stage.
- **Deep** -> `unblock.manifest.yaml`: a diagnose, a decompose and a challenge member, plus one
  source specialist per `sources[]` entry (`research-specialist` for web, `repo-specialist` for
  repo). An unblock run with no sources targets the firing repo. It reuses the chatty roster, mailbox
  and overseer (`coordinator/docs/wiki/dispatching-parallel-agents/chatty-workflows.md`).

## Close per tier

Every class closes on a committed artifact and trail record, `<run dir>/trail.yaml`, the run dir being
`docs/research/<topic>/<date>-<run-slug>/` (run id, sizing path, class, destination, output count; repo-relative paths only). Tripwire:
`A-RESEARCH-CLOSES-ON-A-COMMITTED-ARTIFACT-AND-TRAIL`.

- **Scouts**: `research.close` (`require_grounding`) archives the digest with its grounding section and commits it with the trail record; it refuses a run whose grounding grades a claim ungrounded or contradicted or rules a contradiction invented, naming the claims to fix or drop.
- **Corpus and unblock**: `research.close` archives and commits the outputs and the trail record.
- **Spike**: the committed artifact is `<run dir>/verdict.md` under topic `spikes` (or the sizing's topic); the trail record names it.
- **Local-only (any class)**: outputs stay under `research.local_root`; only the trail record is committed, with no output content.

### No degraded close

A tool limit (WebSearch quota, blocked site) is an obstacle, not a close condition. Route around it and
iterate until the gates pass; re-dispatch gap-closers until each gap signal clears. Never close a run as
"degraded" or with "gaps recorded for next pass". A field stays open only for a named, unroutable
blocker, with evidence. Declining to re-run is never the EM's call alone. A session-limit reply is
not a failed task: `coordinator/docs/wiki/em-operating-model/verification-before-completion.md`
("Session-Limit Reply ≠ Task Failure").

## Continue a halted research run

A halted `pipeline-*` run never resumes in place: `dispatch.resume_paused` refuses it, `workflow.revise`
only records notes, and replaying the old script by run id replays the failed gate answer. Reuse its
evidence through a partial re-emit, which mints a new run id over the same scratch folder. While it waits,
hold the halted ask with `run.hold`, which every engine sweep honours (`A-PARK-NAMES-ITS-BLOCKER-IN-A-DURABLE-RECORD`):

1. Copy the scratch folder aside. Single-agent stages (scope, prior-art, gates) run again and overwrite their files.
2. Run `coordinator-invoke research.rerun_emit '{"run_id":"<halted run id>"}'` and take its `params`. It recomputes the call under the running engine from the run's own fire journal and `research.close`; never use the `rerun_emit` baked into the old script, which keeps the emitting engine's form. A refusal names its reason: stop and ask the engine owner.
3. Run `coordinator-invoke dispatch.emit --params-file <file>` with those params unchanged plus `labels`,
   naming every fan-out agent still to run (repo: `specialists:1`..`N`, `rebuttal:1`..`N`, and `relay:1`..`N`
   when deepest). An unlisted fan-out agent does not start. Without a `pipeline` key the run is a
   chain: prefix a later segment's label with `<segment>/`. A second emit on the same sizing before the first is fired rewrites that unfired script in place, under the same run id.
4. Before firing, check `RERUN_LABELS`, the sizing and `research.close` in the new script. The brief carries the revisions of every halted or held research run on that sizing, each once under its original id (`carried from <run>: revision-<n>`); never re-add one with `workflow.revise`.
5. Fire the script the reply names and deliver from the new run id.

## Preflight

When `sources[]` holds `notebooklm`, the engine prepends `nlm-preflight.manifest.yaml` to the
resolved manifest. Its first stage runs `coordinator/pipelines/deep-research/notebooklm/nlm-preflight.py` and probes for the
`mcp__gemini-notebook-mcp__notebook_query` tool. A stage declaring `halts_unless: <field>` stops its own leg
before spend when that boolean return is false; the other legs run and close, `nlm-preflight` and
`notebooklm` are one leg, and `research.close` excuses the halted segments. Its `remedy` strings reach the EM's wake digest
as the exact commands the PM types. A stage declaring `produces_brief` turns the sizing into the
brief every later stage reads as `{{brief}}`. In the web, NotebookLM and structured pipelines scope
captures the EM's intent as a survey brief, the haiku scout surveys the sources, and the Sonnet
brief-author writes the substantive brief from the per-pipeline guide file; no specialist runs
before that brief exists. The web-deepening pass has no scope stage: its optional `scout-t2`
survey feeds a brief-author that writes the gap-specialists' brief. Remedy spellings and the
registration key:
`coordinator/docs/wiki/mcp-topology/notebooklm-for-your-research.md`.

The engine owns `research.shape`, `--from-sizing`, `--research --ask`, `produces_brief`,
`halts_unless` and `research.close`. The notebooklm manifest also halts on its own `source-gate`
(after scout) and `claims-gate` (before sweep). This page states their contract and never their internals.

## Source pipelines

All pipelines run as chatty Workflows. `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` is retired and must
not be set in `settings.json`.

- **Pipeline A (web)**: 1 Haiku scout (source corpus) + 3-5 Sonnet specialists (deep-read, verify) + 1 Opus synthesizer.
- **Pipeline B (repo)**: 2 size-derived scouts (Haiku small repos, Sonnet large) -> 4 Sonnet specialists (analysis, optional comparison) -> 1 Opus synthesizer.
- **Pipeline C (structured)**: 1 Haiku scout + 1-5 Sonnet verifiers (adversarial peer challenges, CONTESTED resolution) + 1 Opus synthesizer (output-first, file-existence gate); output matches the spec's `output_schema`.
- **Pipeline D (NotebookLM)**: media research via NotebookLM (YouTube, podcasts); 1 Haiku scout, a `source-gate` halt, 1-3 Sonnet workers, a `claims-gate` halt, 1 Opus sweep. Needs the external upstream server (`mcp__gemini-notebook-mcp__` prefix), installed per its own README; pointer: `coordinator/docs/wiki/mcp-topology/notebooklm-for-your-research.md`.

`coordinator:lean-web` scout (solo web search, `snippets/internet-research-scout.md`) remains the
direct lookup for a known URL or single fact.

## Target resolution

A `repo` target resolves to an on-disk clone, in order: `machine-local get repos.<name>` (try
`repos.<repo-name>`, `repos.<repo_name>`, `repos.<owner>/<repo>`; confirm with
`machine-local keys | grep '^repos\.'`), then `<name>` under the configured reference-clone directory, then an opt-in
shallow `git clone --depth=1`. A `<owner>/<repo>` shape also matches ordinary web topics, so a
pattern match alone is never enough. A target that does not resolve falls back to web with a
one-line note.

A repo run with several `repo` targets treats the first as primary and each further one as a
secondary, folded into one chunk and recorded in the scope header's `**Secondary:**` field; the LFS
probe runs on every path. A secondary needing more than one chunk is left out as `secondary too
large to fold` and runs as its own sizing. Procedure: `coordinator/commands/research.md`.

## Scope limits

The web pipeline caps at 5 topics (web-tool concurrency ceiling). More topics: `/spinoff` the
question set into chunks across sessions rather than hand-rolling an over-cap harness
(`dispatching-parallel-agents.md` § Concurrency Budget).

## Pipeline specifics

- **B modes**: `--compare` adds equivalent-file scouting and a GAP-ANALYSIS.md beside ASSESSMENT.md. `--survey` runs a solo Opus overview first. `--deeper` adds a dependency-weighted repomap. `--deepest` (implies both) adds an atlas sketch before and a refined 4-artifact atlas after synthesis.
- **C**: the spec YAML is pre-processed into a flat `scout-brief.md`; verifier prompts embed the acceptance criteria; annotations go to `synthesis-annotations.md`; the manifest tracks per-subject completion with `manifest_version: 2`.
- Team protocols: `pipelines/deep-research/team-protocol.md`, `repo-team-protocol.md`, `structured-team-protocol.md`.

### Prior-art pre-flight

Before fan-out the run dispatches `prior-art-checker` as a non-teammate advisory agent, writing
`{scratch-dir}/prior-art-check.md`. The EM surfaces any same-subject corpus. It is report-only and
is skipped with a one-line log if the checker is not installed.

## Post-synthesis: coverage cross-reference

After every synthesis the manifest's `coverage` stage runs `scripts/coverage_crossref.py`: always on,
no size floor. It runs post-synthesis, before archive and teardown.
It emits a `-coverage-audit.md` sidecar and never writes the synthesis path. Pattern:
`coordinator/docs/wiki/dispatching-parallel-agents/independent-coverage-check-pattern.md`.

Two coverage artifacts, two questions:

- `gap-report.md`: "did we research enough?" (input coverage; drives the web deepening gate; synthesizer-owned)
- `-coverage-audit.md`: "did the synthesis carry the research?" (output coverage; auditor-owned)

Inside a `Workflow()` the runtime denies subagent `Write`; the auditor self-heals through a heredoc
fallback, so verify the sidecar exists on disk after a Workflow-dispatched audit.

### Depth to relay

Deep-tier pipelines also run a fidelity relay: idle specialists are woken by `SendMessage` to verify
their content survived synthesis. A specialist that converged early may not answer a late relay;
treat a relay-silent specialist's content as unverified.

| Pipeline | Coverage Auditor | Fidelity Relay | Trigger |
|---|---|---|---|
| A (web) | Always-on | Yes, internal sweep before synthesizer completes | Gap-report / deepening-threshold signal |
| B (repo) | Always-on | Yes, internal sweep | `--deepest` only |
| C (structured) | Reduced (drop-annotation check) | OOS | N/A |
| D (notebooklm) | Always-on (MCP-extended) | OOS, no depth tier | N/A |

### Pipeline D boundaries

1. **MCP-extended auditor.** `{letter}-claims.json` is a lossy extraction of the notebook, so the D auditor also carries `notebook_query` and `cross_notebook_query` (graduated bootstrap: exact names, keyword fallback, graceful skip). Without them it audits `claims.json` only and notes the degradation.
2. **Cleanup-deferred ordering.** Under `--cleanup`, notebook deletion waits for the coverage sidecar: coverage first, deletion second.
3. **Relay is OOS** until D gains a depth concept.

Script: `scripts/coverage_crossref.py`.
