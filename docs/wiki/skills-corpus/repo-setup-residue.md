# repo-setup residue — moved detail

Detail cut from `coordinator/skills/repo-setup/` resident text. The rules stay in the skill; this page holds the procedure notes a run reads only when the step fires.

## Widened spawn

Copy `test_no_bare_python_spawn.py` and `spawn_detect.py` (verbatim, stdlib-only) plus the `no_console_creationflags()` helper (`_win_portability.py` for hooks, `win_portability.py` for lib/bin) into `<scope>/guards/`. Set `SCOPE_SUBDIR`; extend `spawn_detect.DEFAULT_EXCLUDE` with the repo's ephemera dirname. Exemptions key on `# guard-allow: <rule-id> <rationale>`, never `file:line`.

## Guard-regression set

The copy list lives in `residue/mechanics.md`; the `_tripwire_root.resolve_repo_root()` sibling rides with it. `test_no_absolute_path_literals.py` and `_tripwire_root.py` go in via `python3 <coordinator-plugin-root>/scripts/fleet_abs_path_lint.py --adopt .`, never a plain copy; nonzero exit → one `### Needs Attention` line with its output.

## Extended seeds

- `setup-detect-test-cmd.py --root` writes `fast_test_cmd`/`full_test_cmd`; never silent-picks an ambiguous candidate.
- `setup-seed-health-ledger.py`: every row `?`.
- `setup-rag-decision.py --root` (author box only): UE + daemon present → offer to index, else `un-indexed; use Tier-3` in CLAUDE.md.
- `setup-fnm-pin.py`: only with `.node-version`/`.nvmrc`; never installs `fnm`.

## Phase 4

A plugin loaded from source (`--plugin-dir`) is live; restart (or `/reload-plugins`) to pick up mid-session edits. The AGENTS.md fill-in reminder fires only when `_PHASE_3A_RENDERED_CLAUDE_MD=true`. `machine-local get repos.*` failure: no registry dir or command not found → `/coordinator:install` Phase 3; registry present, no keys → `machine-local set repos.<name> <path>` per sibling.

## `.gitignore` warnings

Warn, never auto-fix: `.claude/` blanket-ignored; content tracked under `scratch/` or `tasks/_*.log`; project-rag corpus paths tracked (break-class); a lockfile from a package manager other than the repo's own (`packageManager` field, else the tracked lockfile). Offer delete-or-ignore, never auto-remove.

## Pre-commit guard template

The hook is a POSIX `#!/bin/sh` script (Git for Windows runs hooks through its bundled sh) that picks the first working `python3`/`python` and execs the guard through it. The guard is a forwarder importing `lib/` beside itself, so it is exec'd in place.
