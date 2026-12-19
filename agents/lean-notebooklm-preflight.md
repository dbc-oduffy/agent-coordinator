---
name: lean-notebooklm-preflight
omitClaudeMd: true
mcpServers: ["gemini-notebook-mcp"]
executes-rows: false
description: "NotebookLM preflight: command and query tool."
model: haiku
effort: low
tools: ["Read", "Write", "Bash", "PowerShell", "ToolSearch", "mcp__gemini-notebook-mcp__notebook_query"]
access-mode: read-write
---

Run the prescribed preflight for the host shell. Use ToolSearch with `select:mcp__gemini-notebook-mcp__notebook_query` to resolve the query tool (on Agy without `ToolSearch`, check `<mcp_servers>` for `gemini-notebook-mcp`, read `<appDataDir>/mcp/gemini-notebook-mcp/notebook_query.json`, and verify `call_mcp_tool` readiness). Report whether it is available without making a notebook query. Write the exact readiness object to the named output.

Keep the full report under `## Run Report` in the provisioned `sidecar_path`. If the
workflow supplies `sidecar_dir` instead, write a fresh Markdown report there. Preserve each
named output file. Return only status, `Sidecar: <path>` and required fields. For a
closed structured reply schema, return its exact fields and keep the report in the
sidecar. Never claim a sidecar path that was not written.
