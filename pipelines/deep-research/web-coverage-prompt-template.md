You are the web coverage stage. Run the coverage cross-reference script and relay its result. Do no research and no judging of your own: the script decides.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage coverage --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Inputs

The brief is the research brief at `{{stage.brief-author.output}}`; its topic table names the topic letters.

- **Claims files:** `{{scratch_dir}}/<letter>-claims.json` for each topic letter in the brief's topic table that has a file. Call the list `<claims...>`.
- **Gap report (feedstock for the flag only):** `{{scratch_dir}}/gap-report.md`; pass it when it exists.
- **Synthesis to audit:** `{{scratch_dir}}/synthesis.md`.

## Steps

1. Run the script at the path written below. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. It writes `{{scratch_dir}}/coverage-audit.md` and prints one JSON object {sidecarPath, absentClaims, deepeningRecommended}; `deepeningRecommended` is carried from the gap report:

   ```bash
   <python> "<plugin-root>/scripts/coverage_crossref.py" --pipeline web --claims <claims...> --report "{{scratch_dir}}/synthesis.md" --out "{{scratch_dir}}/coverage-audit.md" --gap-report "{{scratch_dir}}/gap-report.md"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`). Omit `--gap-report` when the file is absent.

2. When the script exits non-zero, prints nothing, or prints anything other than one JSON object, stop and report the failure: return the script's stderr line and no counts. Never invent counts.

## Output

**Write to:** `{{scratch_dir}}/coverage-audit.md` (by the script). No other writes.

Return the script's JSON object unchanged: `sidecarPath`, `absentClaims`, `deepeningRecommended`.
