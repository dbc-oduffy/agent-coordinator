---
name: repomap-rag-gating
status: active
---


# Repomap RAG-Gating Contract

Use Project RAG for structural lookups when its freshness verdict is current. The
gitignored `.claude/repomap.md` is the fallback orientation map. The published engine's
`generate-repomap.py` writes it beside `.claude/repomap-cache/` unless given an output path.

`docs/architecture/file-index.md` is a tracked mapping from source paths to atlas systems.
Refresh its mapping with `setup/doe-tools/generate-file-index.py`. A full architecture survey
also refreshes system narratives and cross-system artifacts.

## Startup and document maintenance

- SessionStart's `project-orientation.py --lightweight` reads the verdict in
  `.coordinator-local/index-freshness-verdict.json`. A fresh verdict suppresses the fallback
  warning. A stale or unknown verdict reports the available fallback and the last observed
  reason or lag. Startup reads the cache without launching the classifier or the generator.
- The full diagnostic orientation path calls the installed `check-rag-state` launcher with a
  one-second deadline. It reports a launcher failure as unknown.
- Run `update-docs-probes repomap-gate` from the repository with the installed launcher.
  Follow the settings-home resolver in `coordinator/snippets/resolve-coordinator-bin.md`.
  Use the reported outcome in the Update Docs summary.

| RAG state | Update Docs action |
|---|---|
| Fresh | Skip generation and use Project RAG. |
| Absent | Generate the repomap for orientation. |
| Stale or unknown | Generate the repomap as a fallback and report the RAG state. |

The engine classifier accepts the documented `RAG_STATE` override and reads the plugin marker
`tasks/.rag-state` or the path in `CLAUDE_RAG_STATE_FILE`. Its persisted marker is separate
from the freshness cache read at lightweight startup. Report stale or unknown index status
through the registered skill precondition. A caller-supplied override needs to reach the engine
process. Verify the classifier exit and state before treating an injected value as a live result.

## Audit Log (update-docs Phase 10b)

When `/update-docs` generates repomap as a RAG-fallback (`RAG_STATE` is `stale` or `unknown`),
it appends an audit log entry to `state/repomap-audit.log`:

```
<ISO-date> | rag_state=<state> | generated=yes | unique_value=<yes|no|unknown>
```

After two consecutive `no` entries, `/update-docs` surfaces a retirement recommendation.
The generator script itself does not audit — auditing is an `/update-docs` concern.
