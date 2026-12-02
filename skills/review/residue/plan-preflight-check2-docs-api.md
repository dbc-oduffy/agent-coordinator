---
segment_id: plan-preflight-check2-docs-api
surface: plan
class: protected
order: 3
---

**Check 2 — Cited external APIs (docs-checker)** _(independent of Check 1)_

| API surface cited in plan | docs-checker? |
|---|---|
| UE run with project-rag installed (`unreal` signal, or `project_type: unreal-engine`) | **Mandatory**, no EM skip, in-repo-only and pure prose included. No-op without project-rag; a repo declaring `project_type: unreal-engine` still always runs. |
| C++ or Unreal Engine APIs | **Mandatory**, regardless of EM judgment. |
| Other external library APIs | EM judgment; skip silently if not justified. |
| Pure prose / in-repo-only references | Skip. |

Sidecar auto-provisioned at spawn, as in Check 1 (`coordinator/docs/wiki/reviewer-pipeline/docs-checker-pre-review.md`).
