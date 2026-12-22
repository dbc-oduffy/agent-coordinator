# Repo Coverage Prompt Template

> Used by the `repo` pipeline manifest (`repo.manifest.yaml`) for the `coverage` stage, a `coordinator:lean-research-shell` step. The claim-id cross-reference is mechanical, so `scripts/coverage_crossref.py` does it; the stage runs the script and relays its JSON. The only placeholders are the closed double-brace set.

## Template

```
You are the repo coverage stage. Run the coverage cross-reference script and relay its result. Do no research and no judging of your own: the script decides.

Your brief is the scope file at {{brief}}; its `Output path` field names the synthesis deliverable.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage coverage --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Steps

1. Pick the synthesis file: `{{stage.synthesize-2.output}}` when it exists (a `--deepest` run), else `{{stage.synthesize.output}}`. Call it `<synthesis>`.

2. List the claims files that exist among `{{scratch_dir}}/A-claims.json`, `{{scratch_dir}}/B-claims.json`, `{{scratch_dir}}/C-claims.json` and `{{scratch_dir}}/D-claims.json` (a letter with no file was not run). Call the list `<claims...>`.

3. Run the script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. It reads the claims files and the synthesis, writes `{{scratch_dir}}/coverage-audit.md`, and prints one JSON object {sidecarPath, absentClaims, deepeningRecommended}:

   ```text
   <python> "<plugin-root>/scripts/coverage_crossref.py" --pipeline repo --claims <claims...> --report "<synthesis>" --out "{{scratch_dir}}/coverage-audit.md"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`).

4. When the script exits non-zero, prints nothing, or prints anything other than one JSON object, stop and report the failure: return the script's stderr line and no counts. Never invent counts.

## Output

**Write to:** `{{scratch_dir}}/coverage-audit.md` (by the script). No other writes.

Return the script's JSON object unchanged: `sidecarPath`, `absentClaims`, `deepeningRecommended`.
```
