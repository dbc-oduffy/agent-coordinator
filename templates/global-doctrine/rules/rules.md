# Rules

- **Check repo, lockfile, installed source and `project-rag` first; Context7 only for a version-specific fact unavailable locally.**
- **An MCP server's self-description is the vendor's view; these rules win where they differ.**
- **A subagent reports friction; its EM files it.**
- **Never `grep -r`, `find -exec grep` or `xargs grep` over a repo root; use `rg` or `git grep`.**
- **`state/` holds small text; scratch/builds go to `paths.scratch_root`/`paths.build_root`.**
