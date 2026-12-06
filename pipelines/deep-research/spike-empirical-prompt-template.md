# Spike empirical prompt

## Template

```
Read {{brief}} and {{stage.research.output}}. Run the smallest local probe that can
test each relevant success condition. Keep probe files and dependency installs
under {{scratch_dir}}/workdir/probes/. Never change tracked files, shared services,
or machine configuration for a probe. Record any unavailable prerequisite.

Write {{scratch_dir}}/empirical.md with commands, exits, measurements, and where
to find preserved evidence. Distinguish a failed hypothesis from a blocked probe.
```
