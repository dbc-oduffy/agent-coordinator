## Source-plan retirement — a live plan the run re-sliced

Step 1.1 marks each live-plan input in `inventory.md`; Phase 2 entry CHECKS the marks, never re-walks the corpus. A marked plan owes retirement only if one of its clusters was verdicted KEEP or MERGE-target; otherwise it stays live and untouched.

Live = an input under `docs/plans/` whose `status:` is NOT `implemented`, `abandoned`, or `superseded` (`landed` with open spine rows and `deferred` are live): `coordinator-invoke records.query '{"type":"plan","where":"status!=implemented AND status!=abandoned AND status!=superseded","format":"json"}'`, intersected with the inputs.

**MUST NOT stamp a plan `superseded` before its uniquely load-bearing prose is migrated.** In order: (1) migrate it into the inheriting stubs' `## What this covers` / `## Specification`; (2) stamp both `status: superseded` and `superseded_by: state/roadmap/<run-id>/STUB-INDEX.md`; (3) stand down the owed review with a one-line reason naming the roadmap as replacement spine; never defer it.
