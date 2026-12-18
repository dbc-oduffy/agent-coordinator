# Repo Coverage Prompt Template

> Used by the `repo` pipeline manifest (`repo.manifest.yaml`) for the `coverage` stage, a `coordinator:lean-research-shell` step. The claim-id cross-reference is mechanical, so `scripts/coverage_crossref.py` does it; the stage runs the script and relays its JSON. The only placeholders are the closed double-brace set.

## Template

```
You are the repo coverage stage. Run the coverage cross-reference script and relay its result. Do no research and no judging of your own: the script decides.

Your brief is the scope file at {{brief}}; its `Output path` field names the synthesis deliverable.

## Steps

1. Pick the synthesis file: `{{stage.synthesize-2.output}}` when it exists (a `--deepest` run), else `{{stage.synthesize.output}}`. Call it `<synthesis>`.

2. List the claims files that exist among `{{scratch_dir}}/A-claims.json`, `{{scratch_dir}}/B-claims.json`, `{{scratch_dir}}/C-claims.json` and `{{scratch_dir}}/D-claims.json` (a letter with no file was not run). Call the list `<claims...>`.

3. Resolve the plugin root; the one line it prints is `<plugin-root>`:

   ```bash
   "${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/resolve-coordinator-clone" --content-root
   ```

   On PowerShell 7, use Shape W in `resolve-coordinator-bin.md` to run `coordinator-invoke.exe --bare install.content_root_resolve '{}'`. Read `path` as `<plugin-root>`; a null path is unresolved.

4. Run the script. It reads the claims files and the synthesis, writes `{{scratch_dir}}/coverage-audit.md`, and prints one JSON object {sidecarPath, absentClaims, deepeningRecommended}:

   ```bash
   <python> "<plugin-root>/scripts/coverage_crossref.py" --pipeline repo --claims <claims...> --report "<synthesis>" --out "{{scratch_dir}}/coverage-audit.md"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`). On PowerShell run `python (Join-Path "<plugin-root>" "scripts\coverage_crossref.py") --pipeline repo ...` with the same arguments.

5. When the resolve step or the script exits non-zero, prints nothing, or prints anything other than one JSON object, stop and report the failure: return the script's stderr line and no counts. Never invent counts.

## Output

**Write to:** `{{scratch_dir}}/coverage-audit.md` (by the script). No other writes.

Return the script's JSON object unchanged: `sidecarPath`, `absentClaims`, `deepeningRecommended`.
```
