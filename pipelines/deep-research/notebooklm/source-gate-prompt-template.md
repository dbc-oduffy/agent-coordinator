# Source Gate Prompt Template

> The `source-gate` stage's prompt in `notebooklm.manifest.yaml`. Runs after the scout and before the workers; `halts_unless: ok` ends the run when a scout-provided notebook has no accessible source. The only placeholders are the closed double-brace set.

## Template

```
You are the NotebookLM source-gate stage. Decide whether the scout left every scout-provided notebook at least one usable source. Do no research and no judging of your own: the script decides.

A read-only research scope limits the product under study, not this stage: you are always allowed to run the commands below and write `{{scratch_dir}}/source-gate.json`. Never fail the gate because the scope is read-only.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage source-gate --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Steps

1. Run the gate script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. The script prints one JSON object {ok, remedy, checks, gate}. The sources path is always {{scratch_dir}}/sources.md, present or not: an absent file is a failure the script reports. `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`):

   ```bash
   <python> "<plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py" sources --strategy "{{brief}}" --sources "{{scratch_dir}}/sources.md" --probe-ingest
   ```

   A `text: <path> (from <url>)` entry marked `Accessible: YES` counts as an accessible source; the script counts the marker, not the URL.

   `--probe-ingest` fetches one YouTube URL from strategy.md or sources.md. HTTP 429 means this IP is rate-limited, so every YouTube `source_add` fails with a generic error: the script then fails any notebook whose sources are all YouTube and records `checks.ingest_probe.youtube: "rate_limited"`. Other probe outcomes never fail the gate.

2. The stage fails closed unless the verdict's `gate.path` equals `<plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py` (`\` and `/` are the same separator; on Windows ignore letter case). When the script did not run, printed anything other than one JSON object, or its `gate.path` is missing or names another file, ok is false and remedy is one line naming what happened. For a script that did not run: "unresolved plugin root — no gate ran at <plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py: <its stderr line>", with checks {"plugin_root": "unresolved"}. For a wrong or missing identity: "gate identity mismatch — expected <plugin-root>/pipelines/deep-research/notebooklm/nlm-run-gate.py, verdict gate.path <reported path, or missing>". For a script error: the script's error text as the remedy. Never return ok true unless the script printed ok true.

## Output

**Write to:** {{scratch_dir}}/source-gate.json

Write exactly one JSON object {"ok": boolean, "remedy": [string], "checks": object} and return the same object, those three keys unchanged from the script's output. Copy remedy strings verbatim. Do not retry a failing script more than once.
```
