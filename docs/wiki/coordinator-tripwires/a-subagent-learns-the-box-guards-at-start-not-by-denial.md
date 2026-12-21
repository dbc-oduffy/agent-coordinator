## A-SUBAGENT-LEARNS-THE-BOX-GUARDS-AT-START-NOT-BY-DENIAL

**Tell:** a dispatched subagent burns turns discovering that `pytest` is denied, that a `python` spawn needs thread caps, that a guard-denied compound command ran none of its parts, or that `rm -rf` of its own scratch is refused.

**Rule:** the `subagent-box-guards` block is injected at SubagentStart for `general-purpose` and the shell-running types that run python (`contract_blocks:` in `subagent-sandbox-policy.yaml`; never `coordinator:test-runner`). The resident block is a pointer to this page. The guards enforce: pytest is the EM's or `coordinator:test-runner`'s; all five thread-cap variables (`OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `NUMEXPR_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS`, each a positive integer within the box cap the denial names) ride the same command as the spawn (a leading `KEY=n` prefix on each command; an `export`, even in the same call, does not count); a denied compound runs no part, so re-issue the allowed parts separately; `rm -rf` scratch is left in place and named in the report for the EM. A new shell-running type that runs python gets the block in its `contract_blocks:` row, not a line in the EM's brief.

Source: `coordinator/snippets/subagent-box-guards.md`; guard: `coordinator/hooks/scripts/guard-runaway-spawn.py`.
