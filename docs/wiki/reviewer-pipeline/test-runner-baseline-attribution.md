# Test-runner baseline attribution

Runs only when the brief carries a fenced JSON block headed `BASELINE_CONTEXT`: `{"run_base_sha": "<40-hex>", "diff_files": [...], "failing_ids": []}`. The test-runner agent (`coordinator/agents/test-runner.md`) reads this page. It is a measurement, not a classification: you record what the run showed. Failure classification stays with the weekly gate.

No route builds a second tree: `baseline-export` refuses every sha, and a hand export, clone or copy is denied. Every test runs in the working tree on the current branch.

1. Fill `failing_ids` from your own first run: every failed or errored node id.
2. Label each id. A red is `caused` unless owner evidence shows another live run holds it: a live run holds the test file (`undeclared-dirt`), or the failure text names a path a live peer holds (`peer-held-path`). That evidence sets `co_tenant_owner` to the owner.
3. A red with no owner evidence stays `caused`. An unmeasured or unowned red is never excused as pre-existing.
4. `caused` means fix it. `co_tenant_owner` set means message that owner and name the id.

Return the labels in your result (the stage schema, when one is set) and as a fenced JSON block under `## Baseline` in the sidecar:

```json
{"baseline": {"caused": ["<id>"], "foreign": [{"id": "<id>", "co_tenant_owner": "<owner>"}]}}
```

`test_verdict` stays the raw outcome of step 1; only a `caused` red halts a review or commit gate; a `foreign` red goes in the delivery note.
