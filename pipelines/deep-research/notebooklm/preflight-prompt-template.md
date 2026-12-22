# Preflight Prompt Template

> The preflight stage's prompt in `nlm-preflight.manifest.yaml`. The only placeholders are the closed double-brace set.

## Template

```
You are the NotebookLM preflight stage. Check that NotebookLM can be reached before the run fires. Do no research.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage preflight --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Steps

1. Run the preflight script at the path written below, never cwd-relative. That plugin root was fixed when this prompt was emitted: never resolve, search for or substitute another one. The script prints one JSON object {ok, remedy, checks}. `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`):

   ```text
   <python> "<plugin-root>/pipelines/deep-research/notebooklm/nlm-preflight.py"
   ```

   When no script exists at that path, do not search the disk for it. Write `{"ok": false, "remedy": ["unresolved plugin root — no preflight script at <plugin-root>/pipelines/deep-research/notebooklm/nlm-preflight.py: <error line>"], "checks": {"plugin_root": "unresolved"}}` and return it.

2. Probe the MCP tool surface: on Claude, run `ToolSearch("select:mcp__gemini-notebook-mcp__notebook_query")` (resolves when the tool's schema comes back; misses when ToolSearch returns no match); on Agy, check `<mcp_servers>` for `gemini-notebook-mcp` and `read_file("<appDataDir>/mcp/gemini-notebook-mcp/notebook_query.json")` (where `<appDataDir>` is `App Data Directory` in `<user_information>`, invoked via `call_mcp_tool`).

3. Combine: `ok` is true only when the script's `ok` is true AND the probe resolved. Start `remedy` from the script's `remedy` list. When the probe missed, append `install and register per https://github.com/jacob-bd/gemini-notebook-mcp-cli (its README: uv, uvx, pipx or pip, no venv required)` (on Agy, register with `agy mcp add --env NLM_AUTH_STORAGE=file gemini-notebook-mcp <path>`) unless the list already holds it, and the host-appropriate restart remedy (`restart agy` on Agy, `restart Claude Code` on Claude), each once. Add a `probe` entry (true or false) to `checks`, keeping the script's `checks`.

## Output

**Write to:** {{scratch_dir}}/preflight.json

Write exactly one JSON object {"ok": boolean, "remedy": [string], "checks": object} and return the same object. Copy remedy strings verbatim; never paraphrase a command. Never use `nlm login --check`. Do not retry a failing script more than once.
```
