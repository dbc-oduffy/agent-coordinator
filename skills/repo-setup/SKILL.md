---
name: repo-setup
description: First-time setup for an existing repo, single or --batch.
version: 2.0.0
allowed-tools: ["Read","Write","Edit","Bash","Grep","Glob","Agent","Skill","AskUserQuestion","TaskCreate","TaskUpdate","TaskGet","TaskList"]
---

# Repo Setup

First work in a project repo, or `/update-docs` reports `tracker_missing`. A NEW repo from scratch → `coordinator:new-project`. The engine repo (`AGENT_KLABAUTER_ROOT` / `repos.agent_klabauter`) must resolve first.

## Lanes

Exactly one lane fires — `new-project`, `add-existing-project`, `add-repo` (op parameter or the caller's `p1.repo-classification-ask` answer): `lanes/CONTRACT.md` (shape), `lanes/<lane>.yaml` (values), `residue/<lane>.md` (notes). `--batch` drives `add-existing-project` per repo (`residue/batch-mode.md`). A repo with no code to read (no commits, or an H1-only README) fires `new-project`, skipping Phase 1.5 (`p15.skip-gate-empty-repo`); otherwise `add-existing-project`.

## Flags

- **`--root <path>` (alias `--target <path>`) — single-repo only, optional.** Onboards a sibling repo by path; defaults to `$(pwd)`.
- **`--batch`** — fleet non-interactive. **`--check-only` is batch-mode-only.** Passed to the default single-repo mode, exit with: `"--check-only is only valid with --batch; for a single repo use --non-interactive or --answers."`
- **`--non-interactive`** (single repo) — every judgment point takes the lane value.
- **`--answers <file.json | inline-json>`** (single repo) — passed to the op; a key overrides the lane value. Implies `--non-interactive`.

## Procedure

**1. Resolve `$_TARGET_ROOT`** first. (shape per `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`; PowerShell shown) `& "$env:COORDINATOR_SETTINGS_HOME\bin\repo-setup-args-and-register.exe" resolve-target-root`. On `ERROR: ...` (stderr, exit 1) mirror it, never fall back to cwd. With `--root`/`--target`, `cd` there first.

**2. Load the lane.** Read `lanes/<lane>.yaml` in full: `round_trip_directives[]`, `terminal_offer_defaults[]`; `second_phase_deferred` per `lanes/CONTRACT.md` stays unresolved.

**3. Run the `repo.setup` op.** `coordinator-invoke repo.setup '{"root":"<$_TARGET_ROOT>","answers":{...}}'` (`answers` = step-2 values merged with `--answers`). Create-if-absent, asks nothing. Verdict `{created, already_existed, open, needs_attention}`: report `created` and `already_existed`; return every `open` (it carries its manual command) and `needs_attention` item unresolved. Then `check-project-type "<$_TARGET_ROOT>"` (`coordinator/docs/wiki/install-playbook-rationale/project-type-declaration-contract.md`): `seedable` or `missing` reruns with `--apply`; `conflict` returns as `needs_attention` with the repair command. Read `residue/mechanics.md` only for a step an `open` item names. The op scaffolds `state/metrics/<register_id>/register.jsonl` and the `structured_records` stanza (`EVERY-PROJECT-CARRIES-A-METRIC-REGISTER`, `coordinator/docs/wiki/planning/metric-register.md`).

**3a. Fill AGENTS.md** (`add-existing-project`): replace the template placeholders with what README, manifests and layout state; invent nothing.

**4. UNATTENDED-HALT SET** (`lanes/CONTRACT.md`): return unresolved as `open` items, never pre-answered.

**5. Roster.** Report the lane's `roster_slots[]` verbatim in Phase 4.

**5a. Posture overlay.** `engagement_posture` from `${CLAUDE_HOME:-$HOME}/.claude/coordinator-identity.yaml`, when set: `render-posture-overlay <posture> "$_TARGET_ROOT/.claude/em-context.md"`.

**5b. LSP index scope.** `templates/pyrightconfig.json.template` → `pyrightconfig.json` only if none exists and `pyproject.toml` has no `[tool.pyright]`; `templates/clangd.template` → `.clangd` only if none exists or it carries `coordinator-managed`; tsconfig report-only.

**6. Sentinel.** Final action: write a session-scoped sentinel so `/workstream-start` (if invoked in this same session) prints its one-line setup notice and then runs orientation once: create `state/` if absent, touch `state/.repo-setup-just-ran` (gitignored).

## Optional Tripwire Installs

`residue/tripwire-installs.md`; the lane's `terminal_offer_defaults[]` (`tw.windows-console-offer`) decides whether an offer fires. Perforce: `contract/p4-provider-fragment.md` § Registration.

## Notes

- Any onboarding bug fix needs all three layers to not recur: prevention (the install script), reactive repair (`doctor`-style), a troubleshooting row keyed on the literal error text.
