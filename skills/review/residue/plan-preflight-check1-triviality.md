---
segment_id: plan-preflight-check1-triviality
surface: plan
class: protected
order: 2
---

**Check 1 — Triviality and pre-dispatch field resolution (prior-art-checker)**

- _Plan covers non-trivial work?_ (anything beyond a single-file fix) → dispatch `prior-art-checker` with the plan path; its sidecar (`.coordinator-local/plan-sidecars/<plan-stem>.<lens>.md`) is auto-provisioned: pass the brief's path through unchanged. **Conflicts** → surface to PM with wiki quote; **Compatible-but-relevant** → fold into "Considered alternatives"; **Silent** → no action.
- _Plan is genuinely trivial?_ (one-line doc fix, typo, link repoint) → skip `prior-art-checker`.

**Resolve `fleet_capability_index:` before dispatch (plan mode, non-blocking).** Use the in-process `coordinator_core.ipc.dispatch_message`, method `"fleet.aggregate_capability_index"`, `common_dir` scope via `_origin_worktree`; never invent a second seam. Any failure → proceed without the field. Confirm `state/capabilities/fleet-index.json` parses against `coordinator/schemas/fleet-capability-index.schema.json` (invalid → absent), then pass its path as the `fleet_capability_index:` brief field.
