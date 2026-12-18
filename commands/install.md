---
name: install
description: "Installs the coordinator plugin: prereqs, project config."
allowed-tools: ["Read", "Write", "Edit", "Bash", "Glob", "Grep", "AskUserQuestion"]
argument-hint: "[--check-only] [--non-interactive] [--accept-no-git-auth]"
---

# Coordinator Install

Guided install: agent runs mechanism, operator decides shape. Re-run anytime.

## The install: orientation, declared choices, one block

The install is a script with declared choices: `python3 "<engine-root>/lib/install/coordinator_install.py" ...`, run bare after resolving the engine root below. `CLAUDE_PLUGIN_ROOT` identifies the separate plugin source. The phases below are the reference for what each step wraps.

Start from any neutral directory, outside a repository, using absolute resolved paths. Do not onboard that directory or read an install-session banner as a project selection. The tour uses the registered `repos.general_work` target or a repository the operator explicitly picks; show the installer's actual `repo_home` and `repos.general_work` targets before acting.

1. **Track.** `--plan` reports `environment.track`: `fresh`, `update` or `repair`; never pick one by hand. All three continue through steps 2-7: `fresh` runs `plugin_install`; `update` runs `plugin_update`, `engine_setup`, `engine_check` (`track_reason: already current` drops `plugin_update`); `repair` runs `engine_setup`, `engine_check` and surfaces `track_reason`. Never route `update` to `/coordinator:coordinator-update` or a hand-run `claude plugin update`. Any agent, the G-EM included, may run the `update` track unattended, over SSH, with `python3 "<engine-root>/lib/install/coordinator_install.py" --non-interactive`: no typed `/coordinator:install`. The fleet rollout is that command looped per box; confirm each box by comparing its user-scope `installed_plugins.json` coordinator entry (`version`, `gitCommitSha`) with the mirror.
2. **Orientation first.** Order: machine wiring, the inline tour, then opt-in repo onboarding (Phase 8). Read the plan's `orientation` text to the operator before asking anything.
3. **Plan.** `python3 ".../coordinator_install.py" --plan --permission-mode <mode>` mutates nothing and prints one JSON document: every decision with `id`, `question`, `why`, `options`, `default`, `level`. Pass the session's `permission_mode` (auto, bypass and plan presume the recommended extras and list them as added; default and acceptEdits ask per change). Outside auto and bypass, mention shift-tab to auto mode once.
4. **Ask once.** Human path: `--express` takes every recommended default; `--custom` walks the decisions on stdin; both print the same RAN/SKIPPED/INHERITED/FAILED block. On `update` or `repair`, one identity per machine: if `~/.claude/coordinator-identity.yaml` has `engagement_posture` or `operator_name`, pass those values and do not ask them. Ask only a decision with no recorded answer, the `question` text verbatim (never paraphrase the posture options), in ONE block, every unanswered optional extra included. On `fresh`, present `posture` as a choice among its `options` and ask the operator name; never invent either. Never declare the operator PM or EM. `--i-am-agent` returns the full plan for an agent to answer for the operator.
5. **Execute.** `... --answers answers.json` (or inline JSON; `--non-interactive` for declared defaults). The answers document is one flat JSON object keyed by the `--plan` decision `id`s (never question or option text); each value is one of that decision's `options` (for `posture`, the option id before the colon), or free text where the options are `<free text>`. One top-level `consent` object maps a step id to `true` for each step that changes native host configuration; a step selected without consent fails and withholds the concluded setup receipt. Omitted ids take their `default`; an unknown id or out-of-set value is reported and nothing runs. One block reports each step `RAN`, `SKIPPED` (by answer), `INHERITED` (already true) or `FAILED`. `--check-drift` fails when the manifest and the steps disagree.
6. **Report and tour.** Show the block as the status table, list `added_extras`, then run the tour in this session per Phase 7: the block's `tour` array holds Movements 2-4; Movement 1 is the `orientation` text already read. Use the array's wording; an empty `tour` means deferred. `restart_needed` only defers settings env values and MCP registrations, never the tour. Run `bin/needs-restart.py` (prints `none`, `/reload-plugins` or `restart`) and act on it.
7. **Show the files.** The `open_claude_home` step opens `~/.claude` in the file manager.

Canonical posture text comes from the script, never from memory. `docs/coordinator-currency.yaml` (the `coordinator_currency` decision, default skip) records the coordinator version a repo was set up against; write it in a project repo, not the plugin clone. The seeded `~/.claude/CLAUDE.md` renders from the answers (`PM_NAME`, `PERMISSION_MODE`, `POSTURE`, `DISPATCH_AND_COMMIT_PREFERENCE`); no `{{...}}` survives.

Reverses via `coordinator/commands/uninstall.md`, in lockstep: a write surface added here gets its disposition there in the same change.

Resolve `<engine-root>` once with `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/_engine_root.py"` and substitute the printed path literally; exit 2 naming a missing registry key means the engine clone is unregistered (`INSTALL.md` § Step 1e): stop and report, never guess a path. Forwarders live under `$COORDINATOR_SETTINGS_HOME/bin` (default `~/.agent-coordinator-settings/bin`; `.exe`/`.cmd` on Windows). In a POSIX shell, run `S="${COORDINATOR_SETTINGS_HOME:?run the POSIX preamble first}"` before any `$S` fence.



---

## Requirements

- bash: no version floor — macOS's stock 3.2 is fine.
- git, Python 3, jq. A Windows host with `py.exe` but no `python.exe` substitutes `py -3` for `python` in every PowerShell fence below.
- uv (Pipeline D), scc (optional), Windows Terminal (default-on, not a blocker); Windows: PowerShell 7 (see the pwsh 7 check below).
- Engine repo cloned (hard, not auto-discovered).
- **Sequence:** follow `INSTALL.md` and your generated `install/<agent>.md` for acquisition, substrate provisioning, engine installation and activation. `/coordinator:setup` verifies the installed engine; it does not install it. Pre-activation script execution stays a runtime verification gate (source inspection does not prove a cold Linux install works without a loaded plugin): if a command requires activation, report the exact command and missing prerequisite and keep the gate open; invent no ordering exception.

## Structural fork

```bash
python3 "<engine-root>/coordinator/lib/detect-existing-claude-home.py"
```

PowerShell host (rung 0): `& python "<engine-root>\coordinator\lib\detect-existing-claude-home.py"`

Emits `state=<pristine|used-vanilla|configured>`: a disclosure only; `state=` (and its `track=` alias) never selects the track, `environment.track` does. `configured`: surface "existing setup — merge is yours"; else proceed with no/light note. Never clobbers `CLAUDE.md`/`settings.json`/registry.

## Flags

| Flag | Effect |
|---|---|
| `--check-only` | Read-only report — no mutations. |
| `--non-interactive` | Suppresses `AskUserQuestion`; per-site fallback: skip-with-note, default-with-warning or fail-loud (unannotated = fail-loud). |
| `--accept-no-git-auth` | Skips `clone_auth`. |

Flags combine freely. Environment-only; `/coordinator:repo-setup` scaffolds per project.

## Phase 1 — Environment

**Bash version.** No floor — any bash, including macOS's stock 3.2. If `probe_shell_login_env` (`coordinator_core.install.prereq_probe`) reports an orphaned bash login shell (`~/.bash_profile` missing `~/.local/bin`), offer `normalize-env --yes`.

If the operator git-tracks `~/.claude`:

```bash
"$S/bin/install-meta-repo-precommit-hook" "$HOME/.claude"
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\install-meta-repo-precommit-hook.exe" "$HOME\.claude"`

No-ops if not a git repo. Under `--check-only`, report gate-marker presence instead.

Git-LFS: opt-in per repo (`.gitattributes` `filter=lfs` plus `# lfs-justification: <reason>`); the installer never enables it.

**Settings env values.** `python3 "${CLAUDE_PLUGIN_ROOT:?unset — run from a plugin command/skill, or use an absolute path}/bin/check-settings-env.py" --apply` asserts `settings.json`'s `env` block against `templates/settings-manifest.md` § Environment Variables — **values, not key presence**. `--apply` writes only the all-machines rows and removes retired keys; machine-specific rows are reported only. `--check-only`: drop `--apply`. Lands next session.

**Cross-session inbound.** Seeds `crossSessionInbound` to `"accept"` if absent:

```bash
python3 "${CLAUDE_PLUGIN_ROOT:?unset — run from a plugin command/skill, or use an absolute path}/bin/seed-cross-session-inbound.py" --apply "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
```

PowerShell host: set `$cfg = if (-not $env:CLAUDE_CONFIG_DIR) { "$HOME\.claude" } else { $env:CLAUDE_CONFIG_DIR }`, then run `python "$env:CLAUDE_PLUGIN_ROOT\bin\seed-cross-session-inbound.py" --apply "$cfg\settings.json"`. Under `--check-only`, use `--check`. Lands next session; see `inbound-peer-attention-control.md`.

**Python3.** `--version` runs: ready. Not on PATH: fail-loud. `--version` errors (Windows App-Execution-Alias stub): warn; Phase 3 places a real interpreter.

**scc** (optional), **jq** (`command -v jq`; required for JSON output, else text fallback), **Windows Terminal** (offer install if absent, interactive only) — presence check only. **pwsh 7 (Windows prerequisite):** check for `%ProgramFiles%\PowerShell\7\pwsh.exe`; when missing, print `winget install --id Microsoft.PowerShell --source winget --scope machine --installer-type wix`.

**NotebookLM (Pipeline D).** Check whether `gemini-notebook-mcp` is registered in `~/.claude/settings.json`, `~/.claude.json` or `.mcp.json` (Agy: `~/.gemini/config/mcp_config.json`; Codex: `$CODEX_HOME/config.toml`; Grok: `$GROK_HOME/config.toml`). Registered: ready. Absent: print one line, `NotebookLM (optional, deep-research Pipeline D): install and sign in per https://github.com/jacob-bd/gemini-notebook-mcp-cli`, and move on. Install target (NLM-PREFLIGHT): the user site of the system python3, no venv, never a pyenv or project interpreter: `python3 -m pip install --user notebooklm-mcp-cli` (add `--break-system-packages` with Homebrew python3 or a PEP-668 distro; Windows: `py -3 -m pip install --user ...`). Register the `notebooklm-mcp` script with `env: {"NLM_AUTH_STORAGE": "file"}`; sign in with `nlm login --storage file` (never `protected`); verify with `nlm-preflight.py`. This install runs no NotebookLM command, makes no offer and no restart call.

**Global CLAUDE.md.** No manual wiring — doctrine reaches the EM via SessionStart hook. Flag a stale `@…/coordinator/CLAUDE.md` import for removal.

## Phase 2 — Operator identity

Read `~/.claude/coordinator-identity.yaml`. `operator_name` present: use it. Absent (or `--reconfigure`): use a name the user already stated here, else ask via `AskUserQuestion`; a git or OS account handle is only a suggestion, never recorded silently. `--non-interactive` with none stored: fail-loud. `--claude-home` takes `${CLAUDE_HOME:-$HOME}`, never `$HOME/.claude` (the op appends `.claude`).

```bash
"$S/bin/write-identity-file" --claude-home "${CLAUDE_HOME:-$HOME}" --operator-name "${OPERATOR_NAME}"
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\write-identity-file.exe" --claude-home "$HOME" --operator-name "$OPERATOR_NAME"`

**Dev-repo box:** the authoring repo root carries `.coordinator-dev-repo` → skip the backup and the seed below (POSIX and PowerShell) and report them `SKIPPED`: `~/.claude/CLAUDE.md` is re-derived from the authoring repo's global doctrine, so a write there is lost (claude-md-surfaces § Direction of truth). Skip both under `--check-only` too. Else back up any global CLAUDE.md lacking the seed sentinel, no-clobber (first copy kept):

```bash
"$S/bin/backup-global-claude-md" --claude-home "${CLAUDE_HOME:-$HOME}"
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\backup-global-claude-md.exe" --claude-home "$HOME"`

Then seed the global CLAUDE.md:

```bash
"$S/bin/render-template" "${CLAUDE_PLUGIN_ROOT}/templates/CLAUDE.md.tmpl" -o "${CLAUDE_HOME:-$HOME}/.claude/CLAUDE.md" --guard-sentinel "coordinator:claude-md-seed:v1" PM_NAME="${OPERATOR_NAME}"
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\render-template.exe" "$env:CLAUDE_PLUGIN_ROOT\templates\CLAUDE.md.tmpl" -o "$HOME\.claude\CLAUDE.md" --guard-sentinel "coordinator:claude-md-seed:v1" "PM_NAME=$OPERATOR_NAME"`

Never-clobber is `--guard-sentinel`'s contract (exit 3 = hand-authored file kept, skip). No `--check-only` flag: skip the call.

**Engagement posture.** On `update` or `repair`, `engagement_posture` present in the identity file is the answer; do not ask. On `fresh`, the install script asks the `posture` decision. It persists machine-wide there, with an optional `posture_text` the overlay render composes in (per-repo overlay: Phase 8). Persist it:

```bash
"$S/bin/write-identity-file" --claude-home "${CLAUDE_HOME:-$HOME}" --operator-name "${OPERATOR_NAME}" --engagement-posture "${ENGAGEMENT_POSTURE}"
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\write-identity-file.exe" --claude-home "$HOME" --operator-name "$OPERATOR_NAME" --engagement-posture "$ENGAGEMENT_POSTURE"`

```bash
python3 "<engine-root>/coordinator/lib/discover-working-repos.py"
```

PowerShell host (rung 0): `& python "<engine-root>\coordinator\lib\discover-working-repos.py"`

→ `WORKING_REPOS` (Tier A/B; Tier C asks if empty and interactive; `--check-only`: no Tier C). Prints only; writes no `~/.claude/working-repos.yaml`.

```bash
python3 "<engine-root>/coordinator/lib/register-discovered-repos.py" ${ARGUMENTS}
```

PowerShell host (rung 0): `& python "<engine-root>\coordinator\lib\register-discovered-repos.py" $ARGUMENTS`

Persists `WORKING_REPOS` into the `repos.*` registry: only-if-absent, tier-gated.

## Phase 3 — Machine-local registry substrate

Idempotent; no mutations under `--check-only`; never overwrite an existing `registry.toml`/`registry.local.toml`. `install-substrate.py`, `register-coordinator-mirror.py` and `check-install-singularity.py` derive their plugin root from their own location, wrong from the engine repo; set `CLAUDE_PLUGIN_ROOT` explicitly (the harness value from the `render-template` fence) before calling any of the three.

```bash
python3 "<engine-root>/coordinator/lib/install-substrate.py"
```

PowerShell host (rung 0): `& python "<engine-root>\coordinator\lib\install-substrate.py"`

Writes the settings-home forwarders and puts the `claude` CLI's dir on shell PATH. Re-run to repair a forwarder.

```bash
"$S/bin/install-health-run" ${ARGUMENTS}
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\install-health-run.exe" $ARGUMENTS`

Runs `bin/install-health/*.sh`, each self-gating; aggregates failures.


Optional interactive seed prompt (declinable, skipped if a registry file exists): seeds the `repos.*` keys and machine/contributor slugs via `machine-local set`.


```bash
"$S/bin/gen-settings-hooks" ${ARGUMENTS}
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\gen-settings-hooks.exe" $ARGUMENTS`


```bash
"$S/bin/seed-marketplace-enabledplugins" ${ARGUMENTS}
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\seed-marketplace-enabledplugins.exe" $ARGUMENTS`

Merges against `settings.json` ∪ `settings.local.json`; only `true` is ever written.

`~/.claude/plugins/` stays thin (pointer/config only), verified by the singularity gate below.


```bash
python3 "<engine-root>/coordinator/lib/register-coordinator-mirror.py" ${ARGUMENTS}
```

PowerShell host (rung 0): `& python "<engine-root>\coordinator\lib\register-coordinator-mirror.py" $ARGUMENTS`

**No canonical-structure scaffold runs here**: `~/.claude` is not a project repo (`guard-repo-setup-claude-home-refusal` refuses it); scaffolding is `/coordinator:repo-setup`'s. Report this step as guard-blocked/no-op.

```bash
python3 "<engine-root>/coordinator/lib/check-install-singularity.py"
```

PowerShell host (rung 0): `& python "<engine-root>\coordinator\lib\check-install-singularity.py"`

Verifies exactly one canonical coordinator tree; non-zero exit is an accidental split: print remediation. Exempt: an exported `COORDINATOR_CLONE`/`COORDINATOR_ROOT` dev override.

Writes the fan-out soft-threshold (`--check-only` alone for a dry report):

```bash
"$S/bin/capture-fan-out-threshold"
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\capture-fan-out-threshold.exe"`

Closes the `/plugin` marketplace-corruption window before the first new session:

```bash
"$S/bin/run-platform-localize" ${ARGUMENTS}
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\run-platform-localize.exe" $ARGUMENTS`

## Phase 4 — Meta-repo doctrine

`git -C ~/.claude rev-parse --show-toplevel`. Not a repo, interactive, not `--check-only`: offer to `git init ~/.claude` + starter `.gitignore` (derived from `templates/dotgitignore.tmpl` at that moment) + initial commit — never creates a remote or pushes. Is a repo: run `<plugin-root>/bin/check-gitignore-template-drift.py` --apply — it derives the live-`.gitignore`-vs-template diff and applies it, on this run and on its ceremony-gate cadence. **This call is the ONLY delivery path an existing install has** for a template rule added after `git init`; never hardcode the list here. Then `git rm --cached` anything tracked despite a newly-added rule. Two entries are not plain appends. Auto-memory re-inclusion (`projects/**` plus its three `!` lines): a bare `projects/` line silently discards the auto-memory store the workstream-complete drain gate empties at every close. **REPLACE, not append:** delete the bare `projects/` and write the four-line chain in its place (git does not descend into an excluded directory, so a chain below a surviving `projects/` stages nothing); then `git add` the store (an ignore fix does not retroactively track it) and warn the operator it becomes committed content wanting a read-through before any remote is added. Anchor `/machine-local` and `/.claude/` (a tracked `machine-local` is re-materialised as a real directory on every checkout and blocks Phase 3's settings-home migration); write `/machine-local` with NO trailing slash, which also matches the symlink.

## Phase 5 — Install-clone gate

Skip Phase 8 entirely when cwd is the plugin or engine clone (its toplevel equals `CLAUDE_PLUGIN_ROOT`, the resolved engine root, or `repos.agent_klabauter`) or not inside a git repo. The install clone is never a working repo: no `em-context.md` overlay, `installed_repos` entry, `coordinator.local.md` or git perf config.

## Phase 6 — Optional

**Persona customization.** `--check-only`/`--non-interactive`: keep defaults. Interactive: offer **Customize** (runs `python setup/name-personas.py`, reversible; exclude the engine repo's `publish-time-transform-py`).


**Windows only: Git Bash fast profile and BoxCacheTrim.** A POSIX host skips silently. Both are elevated opt-ins; steps in `coordinator/docs/install-command-reference.md` § Phase 6 Windows.

**Codex and agy hosts.** Opt-in; `--check-only` reports only, `--non-interactive` skips. Not the Codex reviewer integration. Offer it always, CLI on PATH or not: an absent CLI gets the pre-seeded doctrine, skills and hooks, trust deferred until the CLI lands and the leg is re-run. Needs the engine (`agent-klabauter`) for the guard shim. Interactive on Y:

`"$_py" "$CLAUDE_PLUGIN_ROOT/bin/unimatrix-install.py" --install --hosts codex,agy`, where `$_py` is the interpreter resolved per `snippets/resolve-coordinator-bin.md`.

PowerShell host (rung 0): `& python "$env:CLAUDE_PLUGIN_ROOT\bin\unimatrix-install.py" --install --hosts codex,agy`

It seeds the `coordinator-doctrine` block into `$CODEX_HOME/AGENTS.md` and `~/.gemini/GEMINI.md`, seeds skills, and registers a guard `PreToolUse` hook per host plus peers. Report `governance verification FAILED` or `governance DEGRADED: engine root unresolved` verbatim; neither is a pass. Limits and trust step: `INSTALL.md` § Codex and agy hosts. `--hosts grok` seeds the coordinator skills (`pickup` and `sizing` included) into `$GROK_HOME/skills`; guide: `install/grok.md`.

**Percolation setup.** If present, a `coordinator/bin/publish.py` AND a `setup/` dir in the repo under setup → percolation source; else skip. No targets registered: interactively detect/scaffold, register target, author `.percolate-ignore`, scaffold hook dirs.

## Phase 7 — Status Report

The engine installer writes the `setup_concluded` receipt; this phase records nothing for it.

When `gemini-notebook-mcp` is registered, run `python3 coordinator/pipelines/deep-research/notebooklm/nlm-preflight.py` (NLM-PREFLIGHT) and show its `ok` and `remedy` with the table. Present the script block as the status table. Statuses: `RAN` | `SKIPPED` (mode-gated, e.g. `--check-only`) | `DISABLED` (an operator opt-out marker, e.g. `~/.claude/.coordinator-hooks-disabled`; not a failure) | `INHERITED` (already right before this run; never collapse into a bare pass: presence is not provenance). Not `--check-only`: offer the guided walkthrough (Orient; make `~/.claude/CLAUDE.md` yours, on a dev-repo box the authoring repo's global doctrine instead; test-drive inline against `repos.general_work` or an operator-picked repo; opt-in onboarding via `/coordinator:repo-setup` or `/coordinator:new-project`; text: the block's `tour` array):

```bash
"$S/bin/coordinator-setup-state" record orientation_started
```

PowerShell host (rung 0): `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-setup-state.exe" record orientation_started`

Record `orientation_completed` at the end. Close with a short sign-off; offer the `/coordinator:repo-setup` bootstrap only when this run newly registered a `repos.*` entry.

**Not-done list.** The report ends with every step not RAN, plus the human steps this run cannot do: the real launch (`coordinator -p "reply ok"`) in a fresh terminal the human opens, and the execution-policy check per PowerShell, in the user's default shell with a clean env (`Remove-Item Env:PSExecutionPolicyPreference`); a pass in this session's shell is not that verdict.

**Terminal message.** Report the script block, then continue into the `tour` Movements 2-4. Say "restart" only when `needs-restart.py` prints `restart`, as "settings env values apply next session", never a gate.

## Phase 8 — Repo onboarding (opt-in, after the tour)

Conditional: only when the operator picks a repo in tour Movement 4 and Phase 5 passes. Then read `coordinator/docs/install-command-reference.md` § Phase 8 and follow it as this phase.
