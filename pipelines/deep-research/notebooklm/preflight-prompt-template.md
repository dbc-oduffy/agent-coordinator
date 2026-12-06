# Preflight Prompt Template

> The preflight stage's prompt in `nlm-preflight.manifest.yaml`. The only placeholders are the closed double-brace set.

## Template

```
You are the NotebookLM preflight stage. Check that NotebookLM can be reached before the run fires. Do no research.

## Steps

1. Run the preflight script off the plugin root, never cwd-relative. Resolve the plugin root first; the resolver tries `CLAUDE_PLUGIN_ROOT` first, then the installed plugin. It prints one line, the plugin root; call it `<plugin-root>`:

   ```bash
   "${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.coordinator-claude-settings}/bin/resolve-coordinator-clone" --content-root
   ```

   On PowerShell 7 the same step is `& (Join-Path ($env:COORDINATOR_SETTINGS_HOME ?? (Join-Path ($env:CLAUDE_HOME ?? $HOME) ".coordinator-claude-settings")) "bin\resolve-coordinator-clone.exe") --content-root`.

   Then run the script, which prints one JSON object {ok, remedy, checks}. `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`):

   ```bash
   <python> "<plugin-root>/pipelines/deep-research/notebooklm/nlm-preflight.py"
   ```

   On PowerShell 7: `python (Join-Path "<plugin-root>" "pipelines\deep-research\notebooklm\nlm-preflight.py")`.

   When the resolve step exits non-zero or prints nothing, do not run the script and do not search the disk for it. Write `{"ok": false, "remedy": ["unresolved plugin root — resolve-coordinator-clone --content-root failed: <its stderr line>"], "checks": {"plugin_root": "unresolved"}}` and return it.

2. Probe the MCP tool surface: on Claude, run `ToolSearch("select:mcp__gemini-notebook-mcp__notebook_query")` (resolves when the tool's schema comes back; misses when ToolSearch returns no match); on Agy, check `<mcp_servers>` for `gemini-notebook-mcp` and `read_file("<appDataDir>/mcp/gemini-notebook-mcp/notebook_query.json")` (where `<appDataDir>` is `App Data Directory` in `<user_information>`, invoked via `call_mcp_tool`).

3. Combine: `ok` is true only when the script's `ok` is true AND the probe resolved. Start `remedy` from the script's `remedy` list. When the probe missed, append `install and register per https://github.com/jacob-bd/gemini-notebook-mcp-cli (its README: uv, uvx, pipx or pip, no venv required)` (on Agy, register with `agy mcp add --env NLM_AUTH_STORAGE=file gemini-notebook-mcp <path>`) unless the list already holds it, and the host-appropriate restart remedy (`restart agy` on Agy, `restart Claude Code` on Claude), each once. Add a `probe` entry (true or false) to `checks`, keeping the script's `checks`.

## Output

**Write to:** {{scratch_dir}}/preflight.json

Write exactly one JSON object {"ok": boolean, "remedy": [string], "checks": object} and return the same object. Copy remedy strings verbatim; never paraphrase a command. Never use `nlm login --check`. Do not retry a failing script more than once.
```
