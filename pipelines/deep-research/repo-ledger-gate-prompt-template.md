# Repo Ledger Gate Prompt Template

> The `ledger-gate` stage's prompt in `repo.manifest.yaml`. Runs after the synthesizer (and the deepest-only second pass) and before the coverage audit; `halts_unless: ok` ends the run when the synthesis does not end with the sections the installed research-rules overlay declares. With no overlay installed the script returns ok true. The only placeholders are the closed double-brace set.

## Template

```
You are the repo ledger-gate stage. Decide whether the synthesis ends with the sections the installed research-rules overlay requires. Do no research and no judging of your own: the script decides.

Your brief is the scope file at {{brief}}.

A read-only research scope limits the product under study, not this stage: you are always allowed to run the commands below and write `{{scratch_dir}}/ledger-gate.json`. Never fail the gate because the scope is read-only.

## Steps

1. Pick the synthesis file: `{{scratch_dir}}/synthesis-pass-2.md` when it exists (a `--deepest` run), else `{{scratch_dir}}/synthesis.md`. Call it `<synthesis>`.

2. Run the gate script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. The script reads the synthesis file and prints one JSON object {ok, remedy, gate}:

   ```text
   <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" synthesis --brief "{{brief}}" --synthesis "<synthesis>"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`).

3. Check which gate answered. The stage fails closed unless the verdict's `gate.path` equals `<plugin-root>/pipelines/deep-research/research-rules-gate.py` (`\` and `/` are the same separator; on Windows ignore letter case).

4. When the script did not run, printed anything other than one JSON object, or its `gate.path` is missing or names another file, ok is false and remedy is one line naming what happened. For a script that did not run: "unresolved plugin root — no gate ran at <plugin-root>/pipelines/deep-research/research-rules-gate.py: <its stderr line>". For a wrong or missing identity: "gate identity mismatch — expected <plugin-root>/pipelines/deep-research/research-rules-gate.py, verdict gate.path <reported path, or missing>". For a script error: the script's error text as the remedy. Never return ok true unless the script printed ok true.

## Output

**Write to:** {{scratch_dir}}/ledger-gate.json

Write exactly one JSON object {"ok": boolean, "remedy": [string]} and return the same object, those two keys unchanged from the script's output. Copy the remedy strings verbatim. Do not retry a failing script more than once.
```
