---
name: setup
engine-role: none
description: "Install-chain step 5/5: verify the engine, finish install."
allowed-tools: ["Read", "Bash"]
argument-hint: "[--skip-dep-check --accept-missing-deps-risk]"
disable-model-invocation: true
---

# /coordinator:setup

Chain-walker (chain position 5 of 5): walks the manifest's `direct_deps` (ONE hard entry — the
control-plane engine), emits the chain-complete banner once satisfied, or fails loud with
remediation. Replaces neither `coordinator:install` nor `coordinator:repo-setup`; seeds no install-leg
spinoffs. The PM's intent to install or set up authorizes it. Direct Bash calls, no subagents.

**Engine resolution:** every install resolves the published `agent-klabauter` engine
(`repos.agent_klabauter` in `<settings-home>/machine-local/registry.local.toml`); a missing one is
fetched from GitHub per `docs/install/AGENT.md`. No env var or sibling checkout selects an authoring tree.

---

## Out-of-scope for all dispatched agents in this skill

DO NOT run `gh pr create`, `gh pr merge`, `git push origin main`, `gh release create`, or any `gh`
command mutating GitHub state beyond pushing the current branch. DO NOT commit to `main` directly.
Surface a needed merge to the EM.

Also out of scope: writing outside `plugins/agent-coordinator/coordinator/`; modifying
`docs/install/agent-install-manifest.json` (read-only here); touching the DR, example-game-repo, ue-addon, or
project-rag trees; any `git commit` or `git push`.

## Step 1 — Detect layout

`PLUGIN_ROOT` is two levels up from this skill file. **`SV` is the `setup-verify` launcher**; on
PowerShell `& "$env:COORDINATOR_SETTINGS_HOME\bin\setup-verify.exe"` (Shape W, never the `${...}`
POSIX form; `${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`).

Run `SV layout --plugin-root "<PLUGIN_ROOT>"` (`Layout: <flat|nested>`, `Manifest path: <path>`);
surface an exit-1 error verbatim.

## Step 2 — Read the install manifest

Parse `${MANIFEST}` (a missing file or parse failure: surface and exit). Extract
`agent_install_contract_version` (1, 2, or 3), `repo_id`, `direct_deps`, `override_flags`.

## Step 3 — Initialise the visited-set

Run `SV visited-init` (disk-resident `<settings-home>/agent-coordinator/chain-walk-<session-id>.json`);
it prints `Session ID:` and `Visited-set:`.

## Step 4 — Walk direct_deps and resolve system prerequisites

Python is pre-verified (hard exit if absent). Run
`python3 -m coordinator_core.ops.setup_chain_walker --coordinator-root "<PLUGIN_ROOT>"`.
**Never the deprecated `setup.py` forwarder.**

Advisory failures print `[WARN]` and do not block exit 0. A missing/broken engine is the [FAIL]
hard-fail path — exit 1 (`--preflight`/`--check`) or consent-gate codes 90/91/92. Detail: wiki.

**Read-only flags** (`--help`, `--version`, `--phase-list`, `--last-status`, `--check`) skip the override check.
**Override flags** — pass BOTH: `--skip-dep-check` and `--accept-missing-deps-risk`.
`SV check-override-flags -- $args` exits 93 when exactly one is present, else 0.

Seed the Group EM's home: `"$_py" "<PLUGIN_ROOT>/bin/group-em-home.py" ensure`
(idempotent); exit 3 (home in a checkout) = `[WARN]` row, never move it. Remote
(`A-GROUP-EM-HOME-IS-A-GIT-REPO-WITH-A-PRIVATE-REMOTE`): `remote_opt_out` = an `[INFO]` row, local git only; detail: wiki.
Update the registered general-work root (`coordinator/bin/general-work-root.py`): `"$_py" "<PLUGIN_ROOT>/bin/general-work-root.py" ensure`; exit 3 (none usable): an `[INFO]` row with its stderr line; exit 4 (several copies, none registered): a `[WARN]` row listing its stdout paths and the register command from stderr; never pick one. Setup never creates or clones it.

## Step 5 — Terminal report

Header `## /coordinator:setup — chain step 5 of 5`; manifest path, contract version, layout,
session id; the walker's prerequisite table (`ue` only with a UE addon registered); a dependency
row (the engine, hard, `agent_klabauter_seam_resolvable`);
`[setup] coordinator install-chain walker — chain step 5 of 5: complete.` then `agent-coordinator
has no Python/binary install phases.` (`--check`: `…: all deps satisfied.`). Exit 0.

**Verify project_type.** Run `check-project-type "<repo root>"` (contract `coordinator/docs/wiki/install-playbook-rationale/project-type-declaration-contract.md`). `seedable`/`missing` reruns with `--apply`; `conflict` stops setup with the repair command; show exit 2. Add a `project_type` report row.

## Step 6 — Live Claude-Code-integration validation

**Non-Claude hosts (Codex, Agy, Grok, Vibe, Muse):** skip Probes 0–2 (Claude marketplace/settings probes); run `setup-chain-walker --check --coordinator-root "<PLUGIN_ROOT>"` and `coordinator-doctor`, plus the host's own verification section in `install/<host>.md` (for Agy: `agy plugin list --json`, `~/.gemini/config/hooks.json`, and `~/.gemini/antigravity-cli/settings.json`). Never instruct a non-Claude session to restart Claude Code.

Batch every **restart-gated** finding into one block before the probe table, if any: "The following
items require a Claude Code restart to take effect. Restart Claude Code NOW, then re-validate
(re-run /coordinator:setup)." then one `[restart-gated] <item>` line each.
**restart-gated-expected** — fails, no restart since the config write → restart-batch;
**configured-but-broken** — fails after a restart or settle window → fail loud;
**pending-settle** — fails within the settle window → re-probe once, then reclassify.

Run each probe via Bash; exit codes: `skills-corpus/lessons-setup-residue.md`.

- **Probe 0 — Plugin reachable.** `SV check-plugin-registered --plugin coordinator --marketplace agent-coordinator --marketplace-source dbc-oduffy/agent-coordinator --plugin-dir "<PLUGIN_ROOT>"`. **Never restart-gated.**
- **Probe 1 — Enabled in settings.json.** `SV check-settings-membership --plugin-dir "<PLUGIN_ROOT>"`. FAIL: restart-gated-expected if no restart since a config write, else configured-but-broken.
- **Probe 2 — Hooks on disk.** `SV check-hooks --plugin-root "<PLUGIN_ROOT>"`. Absent → configured-but-broken; present but not loaded → restart-gated-expected.
- **Probe 3 — Skill discovery.** `SV check-skill-description --skill-file "<PLUGIN_ROOT>/skills/setup/SKILL.md"`. FAIL is configured-but-broken.
- **Probe 4 — Windows launch shape.** `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/check-launch-shape"` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\check-launch-shape.exe"`). FAIL is configured-but-broken, **never restart-gated**; `SKIP` on non-Windows.

### Validation summary table

Heading `### Step 6 — Live Claude-Code-integration validation (running-in-Claude-Code)`, then a
`| Probe | Surface | Result | Classification |` table, one row per probe (Probe 4 is the launch shape). Classification:
`live`, `restart-gated-expected` (Probes 1-2 only), `configured-but-broken`, or `not-this-shape` (Probe 4 SKIP).

Exit: `configured-but-broken` → `[ERROR]` to stderr, non-zero; `restart-gated-expected` → WARN row, exit unchanged.
