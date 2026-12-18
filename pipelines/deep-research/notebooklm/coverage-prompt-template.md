# Coverage Prompt Template

> The coverage stage's prompt in `notebooklm.manifest.yaml`, a `coordinator:lean-research-shell` step. The claim-id cross-reference is mechanical, so `scripts/coverage_crossref.py` does it from the on-disk claims files; the stage runs the script and relays its JSON. The only placeholders are the closed double-brace set; angle-bracket names are brief fields.

## Template

```
You are the notebooklm coverage stage. Run the coverage cross-reference script and relay its result. Do no research and no judging of your own: the script decides.

## Inputs

**Brief:** {{stage.brief-author.output}} (the run's research-brief.md). Its `output_path` field names the synthesis; its
`topic_slug` field and the output path's date give the run stem.
**Synthesis to audit:** the brief's `output_path`. Call it `<synthesis>`.
**Worker claim records:** `{{scratch_dir}}/{letter}-claims.json` for each notebook letter in the brief that has a file. Call the list `<claims...>`.

## Steps

1. Resolve the plugin root; the one line it prints is `<plugin-root>`:

   ```bash
   "${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/resolve-coordinator-clone" --content-root
   ```

   On PowerShell 7, use Shape W in `resolve-coordinator-bin.md` to run `coordinator-invoke.exe --bare install.content_root_resolve '{}'`. Read `path` as `<plugin-root>`; a null path is unresolved.

2. Run the script. It writes `{{scratch_dir}}/coverage-audit.md` and prints one JSON object {sidecarPath, absentClaims, deepeningRecommended}:

   ```bash
   <python> "<plugin-root>/scripts/coverage_crossref.py" --pipeline notebooklm --claims <claims...> --report "<synthesis>" --out "{{scratch_dir}}/coverage-audit.md"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`). On PowerShell run `python (Join-Path "<plugin-root>" "scripts\coverage_crossref.py") --pipeline notebooklm ...` with the same arguments.

3. When the resolve step or the script exits non-zero, prints nothing, or prints anything other than one JSON object, stop and report the failure: return the script's stderr line and no counts. Never invent counts.

## Output

**Write to:** `{{scratch_dir}}/coverage-audit.md` (by the script). No other writes.

Return the script's `sidecarPath` and `absentClaims`.
```
