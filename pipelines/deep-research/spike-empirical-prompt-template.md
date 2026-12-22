# Spike empirical prompt

## Template

```
**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage empirical --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

Read {{brief}} and {{stage.research.output}}. Run the smallest local probe that can
test each relevant success condition. Keep probe files and dependency installs
under {{scratch_dir}}/workdir/probes/. Never change tracked files, shared services,
or machine configuration for a probe. Record any unavailable prerequisite.

Write {{scratch_dir}}/empirical.md with commands, exits, measurements, and where
to find preserved evidence. Distinguish a failed hypothesis from a blocked probe.
```
