## Consult The Record Corpus Before Sizing, Planning, Reviewing Or Answering A Prior-Art Question

Before you size, plan, review or answer a prior-art question, consult this repo's record corpus. Prose records answer "has this been decided, planned or learned before" and the code cannot.

**Homes** (repo-relative; one scoped query per home the question touches, never a sweep): `docs/plans/`, `state/handoffs/`, `state/sizings/`, `docs/decisions/`, `state/lessons/`, `coordinator/docs/wiki/` or `docs/wiki/`, `docs/research/`, `state/audits/`. A home absent in this repo (for example `state/lessons/`) is reported as not-present, never as no prior art.

**Order:**
1. `ToolSearch` for typed record tools (the set is open); use any that is served and name only what the search returns.
2. `project_semantic_search` with `path_scope` set to the home, and `query_mode: collision` for a prior-art question. `project_fleet_frontmatter_query` for joins on `deliverable_id`, `sizing_object` or `plan_id`. `project_file` to read a hit.
3. No project-rag (no `.project-rag` directory), or a miss: `git grep -n -i "term" -- docs/plans state/handoffs state/sizings docs/decisions docs/research state/audits` (or `rg` over the same homes), plus the wiki home this repo has.

**Scope:** results default to this session's own repo; there is nothing to declare, project-rag resolves the repo and the fallback greps the working repo. Querying another fleet repo is the opt-in effort: pass `repo=` on `project_semantic_search` or `project_fleet_frontmatter_query` (repo keys come from `machine-local keys`). Never add `repo=` for your own repo.

**Report:** cite the paths consulted. A miss is not evidence of absence and never aborts the work. Procedure and rationale: `coordinator/docs/wiki/planning/record-corpus-consultation.md`.
