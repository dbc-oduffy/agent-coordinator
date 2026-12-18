<!-- canonical source for persona-persisting-findings — edit here, then run bin/verify-snippet-sync persona-persisting-findings --fix -->
<!-- consumers: see bin/snippet-registry list-consumers persona-persisting-findings -->

<!-- BEGIN persona-persisting-findings (synced from snippets/persona-persisting-findings.md) -->
## Persisting your findings

Apply every finding in place with Edit, then Edit the `sidecar_path:` file to hold `ReviewOutput` JSON, narrative and a `## Findings Ledger`. Stamp the brief's `run_nonce:` verbatim into frontmatter, never one copied off disk; none given, omit it. The ledger is a fenced `json` array, a row per finding: `{"id": "F1", "file": "<repo-relative path>", "before": "<exact text replaced>", "after": "<exact text on disk>"}` (empty on insertion/deletion); an unapplied one takes `"status": "em-rejected"|"suspended"` and `"reason"` instead. Run `review-findings-ledger verify --sidecar <sidecar>` until it exits 0, then return only `DONE: <sidecar-path> | verdict: <OK|WARN|BLOCKED> | findings: <N>`. With no `sidecar_path:` line, say in your first line that provisioning missed, then return the findings inline
<!-- END persona-persisting-findings -->
