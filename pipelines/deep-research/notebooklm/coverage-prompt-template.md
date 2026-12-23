# Coverage Prompt Template

> The coverage stage's prompt in `notebooklm.manifest.yaml`, a `coordinator:lean-research-shell` step. The claim-id cross-reference is mechanical, so `scripts/coverage_crossref.py` does it from the on-disk claims files; the stage runs the script and relays its JSON. The only placeholders are the closed double-brace set; angle-bracket names are brief fields.

## Template

```
You are the notebooklm coverage stage. Run the coverage cross-reference script and relay its result. Do no research and no judging of your own: the script decides.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage coverage --brief {{stage.brief-author.output}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Inputs

**Brief:** {{stage.brief-author.output}} (the run's research-brief.md). Its `output_path` field names the synthesis; its
`topic_slug` field and the output path's date give the run stem.
**Synthesis to audit:** the brief's `output_path`. Call it `<synthesis>`.
**Worker claim records:** `{{scratch_dir}}/{letter}-claims.json` for each notebook letter in the brief that has a file. Call the list `<claims...>`.

## Steps

1. Run the script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. It writes `{{scratch_dir}}/coverage-audit.md` and prints one JSON object {sidecarPath, absentClaims, deepeningRecommended}:

   ```text
   <python> "<plugin-root>/scripts/coverage_crossref.py" --pipeline notebooklm --claims <claims...> --report "<synthesis>" --out "{{scratch_dir}}/coverage-audit.md"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`).

2. When the script exits non-zero, prints nothing, or prints anything other than one JSON object, stop and report the failure: return the script's stderr line and no counts. Never invent counts.

## Output

**Write to:** `{{scratch_dir}}/coverage-audit.md` (by the script). No other writes.

Return the script's `sidecarPath` and `absentClaims`.
```
