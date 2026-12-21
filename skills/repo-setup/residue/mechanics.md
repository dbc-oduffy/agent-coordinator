# repo-setup mechanics (W = `coordinator/docs/wiki/skills-corpus/repo-setup-residue.md`)

## Detection

`coordinator.local.md` present: its `project_type`, `project_subtypes`, `cross_platform` win over `detected_type`. Marker scan (Shape W): `& "$env:COORDINATOR_SETTINGS_HOME\bin\detect-project-runtime.exe"`; advisory only, warn and continue if the forwarder or its engine-plane target is unresolvable; no skill/agent/hook reads it programmatically.

Type from markers: `*.uplugin`/`*.uproject` → `game-dev`; `package.json` + JS framework → `web-dev`; `requirements.txt`/`pyproject.toml` → `data-science`; `Cargo.toml`, `go.mod`, or none of the above → `general`.

## Rendering and scaffolding

*Author box only* steps skip silently on a consumer box (`machine-local get coordinator.machine_profile` is `consumer`, or empty with no `.coordinator-dev-repo` under any `repos.*`).

**AGENTS.md** (if missing; a lone CLAUDE.md migrates into it): Write from `render-template templates/CLAUDE.md.template` with `PROJECT_NAME`, `PROJECT_TYPE`, `SUBTYPES`, `GLOBAL_EXTENDS_LINE` (iff `~/.claude/CLAUDE.md` exists), `PROJECT_TYPE_BLOCK` (`templates/project-type-block.<type>.template`). `## Runtime conventions`: marker scan, else "no runtime markers detected; PM to fill". Set `_PHASE_3A_RENDERED_CLAUDE_MD=true`.

**docs/README.md** (if missing): `render-template templates/README.md.template`. **docs/exec-summary.md** (if missing): `repo-setup-args-and-register resolve-exec-summary-generator --run`; unresolvable → `### Needs Attention`.

**Directories.** Consumer box: `docs/`, `docs/plans/`, `state/handoffs/`, gitignored `scratch/subagent-sandbox/`. Author box: `docs`, `scratch/subagent-sandbox`; the rest via the `coordinator_core.install.scaffold_structure` CLI (`--manifest-root <coordinator-plugin-root>`; unresolved: skip). Tracker files are lazy except `state/orientation_cache.md` and `state/distillation-log.md`.

**`.gitignore`.** Append only the lines missing from `templates/gitignore.project.template` (incl. `scratch/`, `state/**/fire-*.mjs`, `state/**/*.mjs.emitted.json`, `.project-rag-corpus-artifacts/`, `.project-rag-corpus-store/`); tracked → `git rm --cached` after adding the rule. Warn on tracked `scratch/`/`tasks/_*.log`: W § `.gitignore` warnings.

**Pre-commit corpus-artifact guard**: exec'd in place, never copied (W § Pre-commit guard template). `G="${CLAUDE_PLUGIN_ROOT:?coordinator plugin root unset}/bin/pre_commit_corpus_artifact_guard.py"`; write `${CLAUDE_PLUGIN_ROOT}/templates/hooks/pre-commit-corpus-guard.sh.tmpl` to `.git/hooks/pre-commit` with `<G>` → `G`, `chmod +x`; verify `.git/hooks/pre-commit </dev/null` exits 0.

Hook installs write the cwd repo only. Post-commit auto-push hook: report `post-commit: not installed (auto-push hook retired)`. Session-Id trailer hook: `coordinator-ensure-prepare-commit-msg-hook` (Shape W); report `installed` or the skip reason (custom hook: `p3f5.custom-hook-skip`). `coordinator-configure-git`; `ensure-vscode-readonly --root <repo-root>`. *Author box only*: `install-meta-repo-precommit-hook <meta-root>` solely when `canon(<repo-root>) == canon($HOME/.claude)`; override `COORDINATOR_OVERRIDE_PRECOMMIT_EXEC_BIT=1`.

## Substrate seeds (ALWAYS, idempotent)

**Currency stamp**: `<agent-klabauter-root>/coordinator/lib/coordinator_currency.py write "$(pwd)"
<coordinator-plugin-root>`; skip for `published-artifact`. **`state/orientation_cache.md`** (if missing): `## Active workstreams`, `## Branch`, empty `## Pinboard`. **`state/distillation-log.md`** (no-clobber; tracked): `render-template templates/distillation-log.md.template`. **Extended seeds** (fail-loud): W § Extended seeds. **Agent-install-manifest.json** (if absent): contract version 3, `packageability_compliance.declared: true`. **Strategic self-description** (if absent): `state/strategic/self-description.yaml`.

**Guard-regression tripwires** (only where `<coordinator-plugin-root>/tests/templates/` exists, else one `### Needs Attention` line): copy no-clobber into `<tests-path>/guards/` (`fast_test_cmd`'s path argument) `test_machine_local_state_tracked.py`, `test_foreign_platform_paths.py`, `test_registry_toml_machine_paths.py` (iff a tracked `registry.toml`), `test_guard_wiring_completeness.py` (iff `hooks/hooks.json`), `test_every_test_tree_is_collected.py`, `test_gitattributes_line_ending_coverage.py`, `test_no_bare_python_spawn.py` (W § Widened spawn), plus `_tripwire_root.py`; `test_no_absolute_path_literals.py` via W § Guard-regression set (`fleet_abs_path_lint.py --adopt .`). Verify `fast_test_cmd` (pure in-memory core, see test-design-discipline § fast tier) collects them.

**Fleet memo-destination registration** (*author box only*): on accept, only-if-absent via `repo-setup-args-and-register register-repo` (key derived the same way `cross-repo-memo`'s `_receiver_repo_key` does). `### Created` on success; else `### Needs Attention` with the manual command when declined, skipped, or `machine-local` unavailable.

## Phase 4 report

**Declared exemption from the ≤200-word EM→PM budget**: do not shorten this walkthrough. `### Created` and `### Needs Attention` always print; `### Already Existed (untouched)` only when non-empty.

```
<!-- ceremony-mandated:start -->
## Onboarding Complete — [Project Name]

### Created
### Already Existed (untouched)
### Needs Attention
### Recent Roadmap (last 90d, top-10 by size)
### What's next
<!-- ceremony-mandated:end -->
```

`### What's next`: W § Phase 4.
