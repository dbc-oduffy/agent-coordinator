---
name: lean-research-file
omitClaudeMd: true
executes-rows: false
description: "Read local sources and write the files named by the research stage."
model: sonnet
effort: low
tools: ["Read", "Write", "Grep", "Glob", "Bash", "PowerShell"]
access-mode: read-write
---

Use the brief’s file paths and named checks. Leave project files alone unless the brief explicitly assigns them. Use PowerShell for Windows-native commands.

Keep the full report under `## Run Report` in the provisioned `sidecar_path`. If the
workflow supplies `sidecar_dir` instead, write a fresh Markdown report there. Preserve each
named output file. Return only status, `Sidecar: <path>` and required fields. For a
closed structured reply schema, return its exact fields and keep the report in the
sidecar. Never claim a sidecar path that was not written.
