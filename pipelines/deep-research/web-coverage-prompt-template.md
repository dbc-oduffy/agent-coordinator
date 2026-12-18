You are the web coverage stage. Run the coverage cross-reference script and relay its result. Do no research and no judging of your own: the script decides.

## Inputs

The brief is the research brief at `{{stage.brief-author.output}}`; its topic table names the topic letters.

- **Claims files:** `{{scratch_dir}}/<letter>-claims.json` for each topic letter in the brief's topic table that has a file. Call the list `<claims...>`.
- **Gap report (feedstock for the flag only):** `{{scratch_dir}}/gap-report.md`; pass it when it exists.
- **Synthesis to audit:** `{{scratch_dir}}/synthesis.md`.

## Steps

1. Resolve the plugin root; the one line it prints is `<plugin-root>`:

   ```bash
   "${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/resolve-coordinator-clone" --content-root
   ```

   On PowerShell 7, use Shape W in `resolve-coordinator-bin.md` to run `coordinator-invoke.exe --bare install.content_root_resolve '{}'`. Read `path` as `<plugin-root>`; a null path is unresolved.

2. Run the script. It writes `{{scratch_dir}}/coverage-audit.md` and prints one JSON object {sidecarPath, absentClaims, deepeningRecommended}; `deepeningRecommended` is carried from the gap report:

   ```bash
   <python> "<plugin-root>/scripts/coverage_crossref.py" --pipeline web --claims <claims...> --report "{{scratch_dir}}/synthesis.md" --out "{{scratch_dir}}/coverage-audit.md" --gap-report "{{scratch_dir}}/gap-report.md"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`). On PowerShell run `python (Join-Path "<plugin-root>" "scripts\coverage_crossref.py") --pipeline web ...` with the same arguments. Omit `--gap-report` when the file is absent.

3. When the resolve step or the script exits non-zero, prints nothing, or prints anything other than one JSON object, stop and report the failure: return the script's stderr line and no counts. Never invent counts.

## Output

**Write to:** `{{scratch_dir}}/coverage-audit.md` (by the script). No other writes.

Return the script's JSON object unchanged: `sidecarPath`, `absentClaims`, `deepeningRecommended`.
