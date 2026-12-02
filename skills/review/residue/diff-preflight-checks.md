---
segment_id: diff-preflight-checks
surface: diff
class: protected
order: 20
---

Three independent pre-flight checks beyond the diff freeze; each fires or skips on its own condition.

**Check 1 — TDD compliance (self-check, no agent)**

- _New behavior (feature, fix, behavior-changing refactor)?_ → Verify against the TDD checklist before dispatch. A test written *after* the production code: surface to PM with the gap.
- _Config-only / doc-only / generated code?_ → Skip.

**Check 2 — Cited external APIs (docs-checker)**

- _Code cites C++ or Unreal Engine APIs?_ → **Mandatory** `docs-checker`, auto-provisioned its `assessment`-typed sidecar at spawn (`state/subagent-share/<session>/<provision_key>.md`); it returns the pointer. Other external APIs are EM judgment; in-repo-only skips, except on a UE run.
- _UE run with project-rag installed (`unreal` signal, or repo declares `project_type: unreal-engine`)?_ → **Mandatory**, no EM skip, in-repo-only and pure-prose diffs included. No-op without project-rag, and the other rules then apply; a `project_type: unreal-engine` repo still always runs.
  _See `coordinator/docs/wiki/reviewer-pipeline/docs-checker-pre-review.md`._

**Check 3 — Test evidence (`weekly-gate-tests.py`)**

- _Diff includes **unintended** failing tests, runtime artifacts, or stack traces in the WIP notes?_ (an undiagnosed problem, NOT verdict-bearing smoke output where a BLOCK or WARN is expected) → EM runs the failing invocation, captures stdout/stderr to a file, then `"$_py" <plugin-root>/bin/weekly-gate-tests.py --test-output <path> --out <findings>`. Real failures block the dispatch; flakes/env failures get logged and the review proceeds.
- _Clean test runs, or no test surface yet?_ → Skip.

**Phase walk (`--surface diff`).** Phase 2.5 → 2.7 → 2.7b → 2.7c → 2.8, then dispatch, then Phase 3.5 → 3.7 → 4 → 5.
