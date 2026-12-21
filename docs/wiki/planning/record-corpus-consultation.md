# Record-Corpus Consultation

Every session consults its own repo's record corpus (plans, handoffs, sizings, decisions, lessons, wikis, research runs, audits) before it sizes, plans, reviews or answers a prior-art question. The coordinator plugin reaches every repo that uses it, so the discharge is plugin surfaces: the injected `record-corpus-consultation` block (`coordinator/snippets/record-corpus-consultation.md`), one-line pointers in the sizing, plan, review, pickup and workstream-start skills, the research command and five agent prompts.

## Record homes

Repo-relative. Repos that use the coordinator share this layout.

| Home | Holds |
|---|---|
| `docs/plans/` | plans |
| `state/handoffs/` | handoffs and batons |
| `state/sizings/` | sizings |
| `docs/decisions/` | decision records |
| `state/lessons/` | lessons (absent in some repos) |
| `coordinator/docs/wiki/` or `docs/wiki/` | wikis and tripwires |
| `docs/research/` | research runs |
| `state/audits/` | audits |

An absent home is reported as not-present, never as no prior art.

## Order

1. `ToolSearch` for typed record tools (the set is open); use any that is served and name only what the search returns.
2. `project_semantic_search` with `path_scope` set to the home, and `query_mode: collision` for a prior-art question. `project_fleet_frontmatter_query` for joins on `deliverable_id`, `sizing_object` or `plan_id`. `project_file` to read a hit.
3. No project-rag (no `.project-rag` directory), or a miss: `git grep -n -i "term" -- docs/plans state/handoffs state/sizings docs/decisions docs/research state/audits` (or `rg` over the same homes), plus the wiki home this repo has.

One scoped query per home the question touches, never a sweep. Report: cite the paths consulted; a miss is not evidence of absence and never aborts the work.

## Live tools

Served and named by the block: `project_semantic_search` (`path_scope` per home, `query_mode: collision` for prior art), `project_fleet_frontmatter_query` (joins on `deliverable_id`, `sizing_object`, `plan_id`), `project_file` (read a hit). Typed record tools (`project_records_query`, `project_workstate_query`, the `project_doc_*` family) are declared but not served on every install; the block tells the session to `ToolSearch` for them first and use whatever is served, and never names one as a tool to call. A repo without project-rag falls back to `git grep` or `rg` over the same homes.

## Scope

In short, results default to this session's own repo and the agent declares nothing: project-rag resolves the repo (provenance `resolved_repo`) and the fallback greps the working repo. Querying another repo is the opt-in effort: pass `repo=` on `project_semantic_search` or `project_fleet_frontmatter_query`. The own-repo default is invisible, the cross-repo query is the deliberate act.

## Relation to neighbouring rules

The prior-art-checker pre-flight and the rule that a project-rag consult names its repo and is not read off a stale hit govern how a project-rag call is made and read; this page governs that the prose corpus is consulted at all. A semantic-search miss never aborts a review.
