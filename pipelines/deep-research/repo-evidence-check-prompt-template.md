# Repo Evidence Check Prompt Template

> The `evidence-check` stage's prompt in `repo.manifest.yaml`. Runs after scope and before every scout; `halts_unless: ok` ends the run when the `tool-gate` stage could not read this fire's scouts afterwards. The script also takes this fire's backup of the chunk inventories; with no overlay installed it returns ok true unless that backup fails. `fire_check: true` supplies the backend placeholder.

## Template

```
You are the repo evidence-check stage. Decide whether this run's scouts can be checked afterwards against the installed research-rules overlay. Do no research and no judging of your own: the script decides.

Your brief is the scope file at {{brief}}.

## Steps

1. Run the gate script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. The same command takes this fire's backup of the chunk inventories before any scout starts, so ok false can also mean that backup failed. The script prints one JSON object {ok, overlay_applies, remedy, gate}:

   ```text
   <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" evidence --brief "{{brief}}" --scratch "{{scratch_dir}}" --backend "{{fire_backend}}"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`).

2. Check which gate answered. The stage fails closed unless the verdict's `gate.path` equals `<plugin-root>/pipelines/deep-research/research-rules-gate.py` (`\` and `/` are the same separator; on Windows ignore letter case).

3. When the script did not run, printed anything other than one JSON object, or its `gate.path` is missing or names another file, ok is false, overlay_applies is true and remedy is one line naming what happened. For a script that did not run: "unresolved plugin root — no gate ran at <plugin-root>/pipelines/deep-research/research-rules-gate.py: <its stderr line>". For a wrong or missing identity: "gate identity mismatch — expected <plugin-root>/pipelines/deep-research/research-rules-gate.py, verdict gate.path <reported path, or missing>". For a script error: the script's error text as the remedy. Never return ok true unless the script printed ok true, and never return overlay_applies false unless the script printed overlay_applies false.

## Output

**Write to:** {{scratch_dir}}/evidence-check.json

Write exactly one JSON object {"ok": boolean, "overlay_applies": boolean, "remedy": [string]} and return the same object, taken from the script's output. Copy the remedy strings verbatim. Do not retry a failing script more than once.
```
