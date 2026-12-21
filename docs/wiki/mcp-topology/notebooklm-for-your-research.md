# NotebookLM for Your Research

Guide to the external NotebookLM MCP server that backs deep-research Pipeline D — what it unlocks, where its install lives (upstream), how to verify the tools resolve, and migration off the retired vendored server.

## What Pipeline D unlocks

Pipeline D is the deep-research mode built around [NotebookLM](https://notebooklm.google.com/) —
Google's grounded-research tool. Where the web/repo/structured research pipelines can only reach
text Claude can fetch or grep, Pipeline D reaches **media Claude cannot access directly**:

- **YouTube videos** — talks, tutorials, product demos, recorded panels
- **Podcasts and other audio** — interviews, episodic series
- **PDFs and long-form documents** dropped into a notebook as sources, queried and cross-referenced
  the way NotebookLM's own UI does it — grounded answers with citations back to the source, not a
  blind hallucination risk

If a research question hinges on "what did they actually say in that video / episode," plain web
search and page-fetch tooling structurally cannot answer it — the content lives inside media, not
crawlable text. Pipeline D exists for exactly that gap.

Once installed, NotebookLM is a `sources: [notebooklm]` entry on a research sizing fired through
`/coordinator:research`, and it is not PM-gated. The NLM preflight (`nlm-preflight.py`) is the runtime
check that the server is registered and authenticated. It is never invoked from a subagent. See
`coordinator/docs/wiki/skills-corpus/deep-research-pipelines.md` for how Pipeline D fits alongside the other
deep-research pipelines.

## Install

Install, Google auth and Claude Code registration belong to the external,
independently-maintained **[jacob-bd/gemini-notebook-mcp-cli](https://github.com/jacob-bd/gemini-notebook-mcp-cli)**
project. Follow its README; coordinator does not run, wrap or script any of it.

**No venv.** Install into the user site of the OS's system or package-manager python3, an
interpreter no later install shares; never a pyenv or project interpreter. Its `fastmcp` 4.x needs
`mcp>=2.3`, so any later install into the same interpreter that pins `mcp<2` (project-rag does)
breaks it at import (`No module named 'mcp.server.request_state'`, then `CONNECTION_CLOSED` in
Claude Code).

- macOS: Homebrew `python3 -m pip install --user --break-system-packages notebooklm-mcp-cli`; register `$HOME/Library/Python/<ver>/bin/notebooklm-mcp`.
- Linux: `python3 -m pip install --user notebooklm-mcp-cli` (add `--break-system-packages` on a PEP-668 distro); register `~/.local/bin/notebooklm-mcp`.
- Windows: `py -3 -m pip install --user notebooklm-mcp-cli`; register the `notebooklm-mcp.exe` in `%APPDATA%\Python\Python3xx\Scripts`.

`nlm-preflight.py` starts the registered command and reports an import failure with the reinstall remedy.

Upstream registers the server under the key **`gemini-notebook-mcp`**, which is the key coordinator
agents whitelist (`mcp__gemini-notebook-mcp__*`). On Agy (Antigravity CLI), register with
`agy mcp add --env NLM_AUTH_STORAGE=file gemini-notebook-mcp "<absolute path to notebooklm-mcp>"`,
which writes `$HOME/.gemini/config/mcp_config.json`. Restart Claude Code or Agy after registering: MCP
servers are wired at session start.

Research workers run without anyone to approve a prompt, so a tool that is not pre-approved is
denied. An agent's `tools` list does not approve anything. On Claude Code, add
`mcp__gemini-notebook-mcp__*` to `permissions.allow` in the settings of each repo that runs these
workers; `notebook_delete` stays blocked by the agent definition.

## Verify

After restarting Claude Code, confirm the tools resolve:

```
ToolSearch("select:mcp__gemini-notebook-mcp__notebook_query,mcp__gemini-notebook-mcp__cross_notebook_query,mcp__gemini-notebook-mcp__notebook_list")
```

In Agy (where MCP tools under `<mcp_servers> # gemini-notebook-mcp` are lazy-loaded and there is no
`ToolSearch`), read `<appDataDir>/mcp/<server>/<tool>.json` (for example
`<appDataDir>/mcp/gemini-notebook-mcp/notebook_list.json`) with `read_file`, then invoke
`call_mcp_tool(ServerName="gemini-notebook-mcp", ToolName="notebook_list", Arguments={})`.

If the schemas come back (or `call_mcp_tool` succeeds), Pipeline D is live. If resolution finds nothing:

- Confirm the restart actually happened (a fresh terminal tab reusing an old session process
  doesn't count).
- Check the registered key in your MCP config (such as `~/.claude.json` or `$HOME/.gemini/config/mcp_config.json`):
  a leftover `notebooklm-mcp` entry is the stale one;
  the key is the name the server registers under, not its source directory name.
- Re-run upstream's setup per its README.

## Migrating from the old vendored server

If you previously used coordinator's **vendored `PleasePrompto` browser-automation NotebookLM
server** (tools under the retired `mcp__plugin_notebooklm_notebooklm__*` prefix), that server is
retired — Pipeline D now points exclusively at the external
`jacob-bd/gemini-notebook-mcp-cli` server.

**The tool suffixes are identical across both servers — only the prefix changes.** Every tool you
used before (`notebook_query`, `notebook_create`, `research_start`, `studio_create`, etc.) exists
under the new server with the same name; you're re-pointing the prefix, not re-learning the
surface.

To finish the migration:

1. Remove the old server's entry from your MCP config (check `.mcp.json` or your Claude Code
   settings for a stale `plugin_notebooklm_notebooklm` or `notebooklm-mcp` entry) so the servers
   don't collide.
2. Follow the **"Migrating from another NotebookLM MCP"** section in
   [jacob-bd/gemini-notebook-mcp-cli's GETTING_STARTED guide](https://github.com/jacob-bd/gemini-notebook-mcp-cli/blob/main/docs/GETTING_STARTED.md)
   — maintained upstream and the source of truth for migration specifics.
3. Restart and re-run Verify above.

## Operating notes

- **Pipeline D is the only research mode that ingests YouTube, podcasts and audio/media.** It was
  restored via the external NotebookLM MCP server after the vendored one was retired.
- **Installer default follows prereqs.** The installer section 1d offer
  defaults Y when `uv`/`uvx` is on PATH and N when absent.
- **`nlm login` is operator-run and foreground-only.** It drives Chrome over the DevTools protocol;
  backgrounding it defeated both prior attempts. Until it succeeded, `research-worker`,
  `research-sweep` and `notebooklm-research-scout` were silently non-functional, so a research
  agent returning nothing from Pipeline D is an auth question first.

## Source policy

- `research_start` is opt-in and never a notebook's only source; the accessibility check applies to
  every source, whatever path added it.
- There is no transcript fallback: a YouTube URL NotebookLM rejects is a failed source.
- The pipeline gate tolerates bold `Source strategy` labels and fails near-empty notebooks.

## Storage placement — don't let this land inside a repo

If you need a **reference clone** of `jacob-bd/gemini-notebook-mcp-cli` (to read its source or
migration guide offline), clone it into a **dedicated packages directory** — for
example one under your documents folder — never inside a working repo tree. A third-party reference clone
inside a project repo inflates its footprint, pollutes searches, and risks accidental commits.

## See also

- `coordinator/docs/wiki/skills-corpus/deep-research-pipelines.md` — how Pipeline D fits alongside Pipelines A-C
- `coordinator/commands/install.md` § 1d NotebookLM (Pipeline D) — recommended — the installer's
  pointer to upstream
- [jacob-bd/gemini-notebook-mcp-cli](https://github.com/jacob-bd/gemini-notebook-mcp-cli) — upstream source,
  README, and the authoritative GETTING_STARTED / migration guide
