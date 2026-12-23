# Claims Gate Prompt Template

> The `claims-gate` stage's prompt in `notebooklm.manifest.yaml`. Runs after the workers and before the sweep; `halts_unless: ok` ends the run when the worker fan-out differs from the strategy's `worker_count`, a worker ran outside the strategy, or the strategy's notebooks produced zero claims. The only placeholders are the closed double-brace set.

## Template

```
You are the NotebookLM claims-gate stage. Decide whether the workers produced a run worth sweeping. Do no research and no judging of your own: the script decides.

A read-only research scope limits the product under study, not this stage: you are always allowed to run the commands below and write `{{scratch_dir}}/claims-gate.json`. Never fail the gate because the scope is read-only.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage claims-gate --brief {{stage.brief-author.output}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Steps

1. Run the gate script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. The script reads every <letter>-dispatch.json marker and <letter>-claims.json in the scratch directory and prints one JSON object {ok, remedy, checks, gate}:

   ```text
   <python> "<plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py" claims --strategy "{{stage.brief-author.output}}" --scratch "{{scratch_dir}}"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`).

2. Check which gate answered. The stage fails closed unless the verdict's `gate.path` equals `<plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py` (`\` and `/` are the same separator; on Windows ignore letter case).

3. When the script did not run, printed anything other than one JSON object, or its `gate.path` is missing or names another file, ok is false and remedy is one line naming what happened. For a script that did not run: "unresolved plugin root — no gate ran at <plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py: <its stderr line>", with checks {"plugin_root": "unresolved"}. For a wrong or missing identity: "gate identity mismatch — expected <plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py, verdict gate.path <reported path, or missing>". For a script error: the script's error text as the remedy. Never return ok true unless the script printed ok true.

## Output

**Write to:** {{scratch_dir}}/claims-gate.json

The script's `checks` carry `usable_sources` and `confident_not_found` per notebook and fail a near-empty notebook; add nothing to them.

Write exactly one JSON object {"ok": boolean, "remedy": [string], "checks": object} and return the same object, those three keys unchanged from the script's output. Copy the remedy strings verbatim. Do not retry a failing script more than once.
```
