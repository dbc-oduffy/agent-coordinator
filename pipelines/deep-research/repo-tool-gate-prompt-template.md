# Repo Tool Gate Prompt Template

> The `tool-gate` stage's prompt in `repo.manifest.yaml`. Runs after the regate and the conditional stub and before the atlas sketch and specialists; `halts_unless: ok` ends the run when a scout chunk still shows no calls to the installed research-rules overlay's required tools after the rescout. With no overlay installed the script returns ok true. The only placeholders are the closed double-brace set.

## Template

```
You are the repo tool-gate stage. Decide whether the scouts used the tools the installed research-rules overlay requires. Do no research and no judging of your own: the script decides.

Your brief is the scope file at {{brief}}.

A read-only research scope limits the product under study, not this stage: you are always allowed to run the commands below and write `{{scratch_dir}}/tool-gate.json`. Never fail the gate because the scope is read-only.

## Steps

1. Run the gate script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. The script reads the scouts' tool-call record for chunks A to D and prints one JSON object {ok, remedy, failed, gate}:

   ```text
   <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" scout --brief "{{brief}}" --scratch "{{scratch_dir}}"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`).

2. Check which gate answered. The stage fails closed unless the verdict's `gate.path` equals `<plugin-root>/pipelines/deep-research/research-rules-gate.py` (`\` and `/` are the same separator; on Windows ignore letter case).

3. When the script did not run, printed anything other than one JSON object, or its `gate.path` is missing or names another file, ok is false, failed is ["A", "B", "C", "D"] and remedy is one line naming what happened. For a script that did not run: "unresolved plugin root — no gate ran at <plugin-root>/pipelines/deep-research/research-rules-gate.py: <its stderr line>". For a wrong or missing identity: "gate identity mismatch — expected <plugin-root>/pipelines/deep-research/research-rules-gate.py, verdict gate.path <reported path, or missing>". For a script error: the script's error text as the remedy. Never return ok true unless the script printed ok true.

## Output

**Write to:** {{scratch_dir}}/tool-gate.json

Write exactly one JSON object {"ok": boolean, "remedy": [string], "failed": [string]} and return the same object, those three keys unchanged from the script's output. Copy the remedy strings verbatim. Do not retry a failing script more than once.
```
