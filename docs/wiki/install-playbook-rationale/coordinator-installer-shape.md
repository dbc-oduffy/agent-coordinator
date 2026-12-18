---
title: Coordinator installer — design shape and audience contracts
created: 2026-05-19
kind: wiki
spec_backlink_arch: "2026-05-19-coordinator-installer-redesign.md (lives in meta-repo docs/plans/; not bundled with the plugin)"
spec_backlink_impl: "2026-05-19-coordinator-installer-redesign-implementation.md § C7 (lives in meta-repo docs/plans/; not bundled with the plugin)"
---

# Coordinator installer — design shape and audience contracts

Purpose: document the three audiences `/coordinator:install` serves, the operator-identity
primitive it introduces, the render-template primitive it depends on, and the
`--non-interactive` contract that lets downstream callers invoke it without interactive
prompts. This is the canonical reference for the installer's current design.

---

## 1. Three audiences

`/coordinator:install` is load-bearing for three distinct audiences. Understanding which
audience you are shapes which flags and flows are operative.

### OSS adopters

**Who:** First-time user, fresh `~/.claude`, no prior coordinator install.

**Operative constraints:**

- Interactive by default — no `--non-interactive` flag needed.
- Full phase sequence runs: environment checks, operator-identity capture, meta-repo
  doctrine install, project-local scaffolding direction, optional features, status report.
- Trust-baseline-setting interaction: the installer's first-impressions quality (error
  tolerance, friendly prompts, completeness) sets expectations for the entire coordinator
  system downstream.
- Idempotency is not a concern on first run, but every phase is safe to re-run in case of
  interruption.

### Internal users (example-game-repo team and other downstream consumers)

**Who:** Teams where coordinator is a semi-hard prerequisite — chain step 5. These callers may invoke
`/coordinator:install` programmatically from a setup wrapper (e.g. `scripts/example_game_repo_setup.sh`).

**Operative constraints:**

- Speed, idempotency, low-prompt. Hanging on an `AskUserQuestion` in a CI-like flow is a
  hard failure.
- Pass `--non-interactive` to suppress all prompts. Each prompt site has a documented
  fallback (see § 4. `--non-interactive` contract).
- The canonical example-game-repo pre-flight invocation is `--check-only --non-interactive` — reports
  substrate state without any mutation, without any prompt.
- Parse the status-report table to determine pass/fail. Column names and value enums are
  a stable contract — see `docs/wiki/install-playbook-rationale/coordinator-installer-status-schema.md`.

### Meta-repo operator dogfooding

**Who:** The meta-repo operator (Dónal O'Duffy, or any future operator running
`~/.claude` as their personal coordinator tree) re-running `/coordinator:install` after
a percolation cycle that updates plugin content. ("Personal coordinator tree" describes
`~/.claude` as this audience's live install, re-run after each percolation cycle — not as
an authoring surface; see § 8's post-cutover statement, where "Central" names the
doctrine repo's source clone, not `~/.claude`.)

**Operative constraints:**

- Operator identity is already captured (`~/.claude/coordinator-identity.yaml` exists).
  Setup skips the identity-capture prompt silently — idempotency contract applies.
- `--check-only` is the typical mode for a "did percolation break anything?" sweep.
- `--reconfigure` re-prompts the identity-file step even when the file is already present,
  for the rare case where the operator name should change.
- This is the highest-frequency consumer of the installer; every phase must be fast and
  must never re-ask things that were already answered.

---

## 2. Operator identity primitive

### File location

```
~/.claude/coordinator-identity.yaml
```

This file is **operator-local**. It is written by `/coordinator:install` at runtime and
read by downstream skills that need the operator's display name. It is **never** a
publish-target — do not add it to `setup/publish-targets.sh`. (The retired `CLAUDE.local.md.tmpl`
template followed the same operator-local/publish-target split before that whole file class was
retired; identity.yaml has no template counterpart of its own — it is written directly by
`/coordinator:install`.)

### Schema

```yaml
# ~/.claude/coordinator-identity.yaml — operator-local, NEVER a publish target
version: 1
operator_name: <string>  # the form the EM should use when referring to the operator
# future fields are additive-only; bump `version:` if a field becomes mandatory
```

### Reader contract

Any consumer reads `version:` first and refuses to consume a higher major version than it
knows. If the file contains `version: 2` and the consumer only understands version 1, it
must fail-loud with a remediation message rather than silently consuming unknown fields.

### Writer contract

`/coordinator:install` writes `version: 1` today. Migration is documented when `version: 2`
ships; no migration is owed for version 1 since there are no version-0 consumers.

### Why operator-local, not a publish-target

The identity file captures a specific human operator's name. Publishing it would
propagate personal configuration into the coordinator plugin's shared template set,
which is designed for any operator. It has no publish-side template of its own; the retired
`CLAUDE.local.md.tmpl` was the comparable case — a template that rendered a local-only,
operator-specific product. That retirement doesn't change the rule here: publishing the identity
file itself would still silently overwrite other operators' configuration on their machines,
which is why it stays operator-local regardless.

### Idempotency contract (from D2)

| Condition | Behavior |
|-----------|----------|
| File exists + `version: 1` + `operator_name` present | Skip the identity-capture prompt silently. |
| File exists + `engagement_posture` present | Reuse it on update or repair. Do not ask posture again. One identity per machine. |
| File exists + `version:` higher than known | Fail-loud; log warning; do not consume unknown schema. |
| File exists + outdated/missing fields under known version | Migrate silently (no-op today — no v0 consumers exist). |
| File does not exist (or `--reconfigure` passed, interactive) | Prompt via `AskUserQuestion`; write file on completion. |
| File does not exist, `--non-interactive` | `fail-loud` — operator name is not derivable; exit non-zero with remediation. |

---

## 3. Render-template primitive

`/coordinator:install` and `/repo-setup` both render templates. The shared helper
is `render-template.py` (top-level coordinator `bin/`, not nested under a skill, since
multiple skills consume it).

A test suite lives at `bin/tests/test-render-template.py`. Run as:

```sh
bash bin/tests/test-render-template.py
```

from the coordinator plugin root. Emits PASS/FAIL per case; exits non-zero on any failure.

### Narrow contract

The helper's contract is deliberately narrow:

- **Substitution:** literal `{{KEY}}` → the supplied value string. Exact match only.
- **Whitespace inside braces is NOT tolerated.** `{{ FOO }}` does not match `FOO=bar`
  and is treated as an unsubstituted key. This is intentional — it forces consistent
  template style and prevents silent partial-match failures.
- **Fail-loud on unsubstituted keys.** If any `{{KEY}}` pattern remains in the rendered
  output after all substitutions, the helper exits non-zero and writes to stderr:
  `render-template: unsubstituted keys: KEY1, KEY2 in <template-path>`.
- **No conditionals, no loops, no includes, no escaping, no default values.** The narrow
  contract is load-bearing — adding any of these features silently changes what templates
  work correctly under the helper.
- **Output:** rendered content to stdout, or to a file when `-o <path>` is supplied.
  The `-o` path write is atomic: render to a temp file, then `mv` to target.
- **Exit 0** on successful render with all keys substituted.

### Why the narrow contract matters

`repo-setup/templates/CLAUDE.md.template` originally used `{{IF_GLOBAL}}...{{/IF_GLOBAL}}`
conditional blocks. Preserving the narrow contract required flattening those conditionals
into `repo-setup/SKILL.md` driver code (C5 in the implementation plan). This
was the *cost* of keeping the helper scope-minimal — driver code constructs the appropriate
value strings before calling the helper, rather than the helper growing a conditional engine.
The narrow contract prevents that growth path and keeps the helper a dumb substituter.

---

## 4. `--non-interactive` contract (D4)

### The 2×2 interaction matrix

| | interactive | `--non-interactive` |
|---|---|---|
| **mutating** | default: prompt at each `AskUserQuestion` | per-callsite annotation governs fallback |
| **`--check-only`** | reports without mutating; skips prompts with a note | strict superset: no mutation regardless of interactivity; `--non-interactive` controls only the `AskUserQuestion` fallback |

`--check-only` is a strict superset of `--non-interactive`. Combining both is explicitly
supported and is the canonical example-game-repo chain-step-5 pre-flight invocation shape.

### Per-callsite annotation vocabulary

Each `AskUserQuestion` callsite in `/coordinator:install` carries one of three annotations:

| Annotation | Behavior under `--non-interactive` |
|---|---|
| `skip-with-note` | Do nothing at this callsite; surface a status-table row noting the skip. |
| `default-with-warning` | Apply the documented default value; surface a status-table row. |
| `fail-loud` | Exit non-zero with a remediation message; do not proceed. |

**Default for any unannotated callsite: `fail-loud`.** The installer is loud about gaps
rather than silently picking. Callsites with safe, well-documented defaults carry explicit
`default-with-warning` annotations; callsites where a wrong default would silently corrupt
downstream state carry `fail-loud`.

`--non-interactive` controls only the `AskUserQuestion` fallback. It does not affect
mutation behavior, file writes, or status-report output beyond the prompt-fallback rows.

### Current prompt sites and their annotations

Five prompt sites exist in `/coordinator:install` (per substrate-correction B in the
implementation plan):

| Phase | Prompt | Annotation | Rationale |
|-------|--------|------------|-----------|
| Phase 2 — Operator identity | Operator name (`AskUserQuestion`) | `fail-loud` | No safe default — operator name is not derivable; a wrong name silently misidentifies the operator in all downstream renders. |
| Phase 3 — Meta-repo doctrine | Git-init Initialize/Skip (`AskUserQuestion`) | `default-with-warning` | Default: `Skip`. `git init` is reversible; defaulting to skip is safer than defaulting to init. |
| Phase 4 — Project-local | `project_type` prose-prompt | `fail-loud` | Note: the prompt fires only when `coordinator.local.md` is absent. When it fires under `--non-interactive`, no safe default exists — `general` might be correct but it might silently miss domain-specific scaffolding. |
| Phase 4 — Project-local | `project_subtypes` prose-prompt | `default-with-warning` | Default: empty subtypes list. Subtypes are advisory; empty is the documented neutral default. |
| Phase 5 — Optional | Persona customization Keep/Customize prose-prompt | `default-with-warning` | Default: `Keep defaults`. Customization is opt-in cosmetic; the canonical names are the default. |

For the producer-side row contract that example-game-repo-callable wrappers should pin against
(column names + value enums), see `docs/wiki/install-playbook-rationale/coordinator-installer-status-schema.md`.

---

## 5. Step Zero — preflight gate and env-normalization


Step Zero runs BEFORE Phase 1 of `/coordinator:install`. It gates the install on functional prerequisite verification and offers idempotent fixes for advisory failures.

### Position in the install flow

```
Step Zero  →  Phase 1 (environment probes)  →  Phase 2 (operator identity)  →  …
```

Step Zero is the only phase that calls `python3 scripts/setup.py --preflight` and `scripts/normalize-env`. All subsequent phases assume Step Zero completed without hard failures (Python probe passed). Advisory WARNs from Step Zero are surfaced in the Phase 7 status table but do not block the install chain.

### Probe-lib / fixer / gate contract

Three components, three roles — never conflated:

| Component | Role | Mutation |
|---|---|---|
| `coordinator_core.install.prereq_probe` (native Python port, the engine repo) | SSOT functional probe lib — executes minimal runtime checks for the prereq set; `probe_all()` emits NDJSON; `inconclusive` is first-class | **Never mutates** |
| `scripts/normalize-env` | Sole writer for fixable env conditions; consent/backup/restore shape; blast-radius-last ordering — Python trampoline over the engine repo's `coordinator_core.ops.normalize_env` | **Sole mutation surface** |
| `python3 scripts/setup.py --preflight` | Gate — reads probe lib, tables results, exits non-zero on hard failures only (Python) | **Never mutates** |

Separating probe from fixer from gate is load-bearing: a probe that mutates state is a vacuous-pass hazard (it fixes the condition it was testing, then reports clean). See `install-surface-completeness.md § Step Zero Preflight and Env-Normalization Shape § FB-2 rule`.

### normalize-env — a Python trampoline over a Python probe SSOT

`normalize-env` is a Python trampoline whose actual mutation logic lives in the engine repo's
`coordinator_core/ops/normalize_env.py`, invoked in-process (template-variant #1, no
`register_op`). The bash-3.2-parseability constraint that governed the retired `.sh` oracle no
longer applies anywhere in this surface: the former in-process bash-source bridge to
`scripts/lib/prereq_probe.sh` (`bash -c 'source ...'`) was retired on the
2026-07-21 de-bash cutover — probe logic now runs in-process via the native
`coordinator_core.install.prereq_probe` port. `scripts/lib/prereq_probe.sh` itself is **not**
deleted — per the de-bash contract it remains on disk as the byte-stable vendor SSOT that
project-rag-ue-addon and deep-research vendor-and-source; only the doctrine repo's own bridge to
it was retired ("MIGRATE, not PORT" — the engine repo owns the port, the doctrine repo + the
vendored consumers migrate to the seam). Cross-ref: `cross-platform-shell-portability.md` §
support matrix.

### Windows platform — cross-platform Python env-probe layer (post-cutover)

The env-prerequisite probe layer (`coordinator_core.install.prereq_probe`,
`coordinator_core.install.step_zero_emit`) is **cross-platform Python** as of the 2026-07-21
de-bash cutover — no bash dependency on any platform, including Windows.

**How it works on Windows:** `python3 scripts/setup.py --preflight` is the canonical Step Zero entry
point on every platform, including Windows; it calls `prereq_probe.probe_all()` in-process and
fires the semi-hard `clone_auth` gate through the same code path that macOS and Linux use. The
bash-only requirement (git-bash/WSL on Windows) applies only to the retired
`prereq_probe.sh` oracle and does not govern this surface.

**PowerShell handles manifest deps only.** `scripts/setup.ps1` and `scripts/lib/dep_check.ps1`
handle the manifest-dependency severity walk (the install-chain DAG) and nothing else. Neither file
contains `clone_auth`, `step_zero`, `prereq_probe`, `--preflight`, or any env-prereq probe
logic — verified by grep (zero matches). The env-probe layer's single SSOT is
`coordinator_core.install.prereq_probe`; adding a parallel probe implementation to PowerShell would
create a second SSOT for probe logic, breaking the probe-fixer separation described in § Probe-lib
/ fixer / gate contract above.

**No Windows-native bypass.** There is no documented Windows-native install path that skips
Step Zero. `python3 scripts/setup.py --preflight` is the canonical Step Zero entry point on Windows same
as macOS/Linux (per § "How it works on Windows" above) — the env-probe layer is cross-platform
Python, so there is no bash preflight left to skip on any platform. The Windows setup wrapper's
header documents 1:1 parity with its POSIX counterpart as the mirror constraint, and that parity
now holds for env probes too, post-cutover.

_Follow-up note:_ if a future Windows install wrapper invokes `setup.ps1` without also invoking
`python3 scripts/setup.py --preflight`, `clone_auth` and the other env prereqs will be silently
unverified on that path. Flag any such wrapper to the coordinator maintainer for a
preflight-invocation step.

### Severity model summary

Python is the only `hard` probe. `clone_auth` is `semi-hard` — blocks the preflight exit but is escapable via `--accept-no-git-auth`. All remaining prereqs (`uv`, `longpaths`, `pwsh`, `ue`) are `advisory` WARN — surfaced in the Phase 7 status table but do not stop the gate. Adding a new hard-fail to `--preflight` after consumers already exist requires PM sign-off and advisory-WARN migration window (see `install-surface-completeness.md § Post-Consumer Gates Must Be Advisory WARN`).

---

## 5a. Provenance

This wiki documents the installer's ratified design. Full decision
trail:

- **Architecture parent:** `2026-05-19-coordinator-installer-redesign.md` (lives in meta-repo
  `docs/plans/`; not bundled with the plugin) — four decisions (D1 installer shape, D2 operator
  identity, D3 render-template primitive, D4 non-interactive contract); PM ratifications; the Director of Engineering
  review (APPROVED_WITH_NOTES).
- **Implementation plan:** `2026-05-19-coordinator-installer-redesign-implementation.md` (lives
  in meta-repo `docs/plans/`; not bundled with the plugin) — seven chunks (C1–C7), file-overlap
  analysis, sequential gate order. The Staff Engineer review integrated prior to execution.

- **Related wiki updates:**
  - `docs/wiki/install-playbook-rationale/plugin-identity-and-health-sentinels.md` — narrowed scope to
    runtime-queryable state, making the operator-configuration/runtime-identity distinction
    explicit (operator name is stable configuration, not runtime state).
  - `docs/wiki/ceremony-calibration.md` — added second valid override shape for
    instance-#1 promotion with named-instances-#2/#3 blocked on the same surface (the
    D3 case: three named templates on the same installer surface with structural dependence
    on the same renderer).

---

## 6. Phase architecture

```
Phase 1 — Environment probes (bash version, git repo, python3 real-vs-AppX-stub, agent-teams env var, scc, jq, pwsh, Windows Terminal, deep-research, global CLAUDE.md import)
Phase 2 — Operator identity (coordinator-identity.yaml existence check; capture or skip; working-repos discovery; personal-layer CLAUDE.md seed)
Phase 3 — Machine-local registry substrate (install-substrate.py, install-health-run.py, plugin.mirrors, coordinator venv, canonical structure, fan-out threshold, platform-localize)
Phase 4 — Meta-repo doctrine (~/.claude git-tracking offer)
Phase 5 — Project-local (coordinator.local.md install and project_type capture; currency stamp)
Phase 6 — Optional (persona customization, percolation setup)
Phase 7 — Status report (setup-state receipt, guided-onboarding offer, repo-bootstrap offer)
```

All Phase 1 probe steps are independent — they can fan in parallel before Phase 2 consumes their results.

### Flag contract

| Flag | Effect |
|---|---|
| `--non-interactive` | Suppresses `AskUserQuestion` calls; each callsite has a documented fallback (fail-loud, default-with-warning, or skip-with-note). |
| `--check-only` | Strict superset of `--non-interactive` — no mutations regardless of interactivity mode. Status report shows "would write" rows instead of writes. |
| `--reconfigure` | Re-runs Phase 2 even when `coordinator-identity.yaml` already exists with matching schema. |

The canonical invocation from the example-game-repo install chain (chain step 5) is `--check-only --non-interactive`.

---

## 7. Status-report schema

Phase 6 emits a structured status report. The schema is stable (append-only across coordinator versions; renaming or removing a check identifier is a breaking change requiring a version bump). Consumer (`example-game-repo` wrapper) matches via `<Check> .* <Status>` regex.

**Check identifiers:**
`git_repo`, `agent_teams_env`, `scc`, `deep_research`, `notebooklm`, `global_claude_md_import`, `meta_repo_doctrine`, `claude_git_tracking`, `coordinator_local_md`, `percolation`, `project_scaffolding`, `operator_identity`, `non_interactive_contract`, `render_template_helper`

**Status vocabulary:**
`ready`, `missing`, `not_configured`, `not_a_repo`, `skipped (non-interactive default)`, `failed`, `not_applicable`

Full schema wiki: `docs/wiki/install-playbook-rationale/coordinator-installer-status-schema.md`.

---

## 8. Central vs publish-target separation

<!-- Review: code-reviewer — "Central meta-repo" throughout this section refers to the doctrine repo's clone (as of the 2026-07 cutover); the table column and header retain the legacy label for brevity. -->
The Central meta-repo (the doctrine repo's clone as of the 2026-07 cutover) and the OSS publish-target are deliberately asymmetric. Expected diffs:

> **Flat-layout / CLI-primary install.** The OSS publish-target is a flat Claude Code marketplace
> (top-level `coordinator/ deep-research/ web-dev/ data-science/` +
> `.claude-plugin/marketplace.json`); install is via the native `claude plugin` CLI + post-restart
> `/coordinator:install`, not a `setup/install.sh` script. The `setup/install.sh` row below is
> retained as a legacy pointer — it is **not the OSS entry point** and is not shipped to
> OSS `main`.
| Artifact | Central | Publish-target |
|---|---|---|
| `setup/install.sh` | Absent | **Not shipped** (legacy/sandboxed manual fallback only — replaced by the `claude plugin` CLI + `/coordinator:install`) |
| `setup/publish_sync.py` | Present | Absent (Central meta-repo sync tool) |
| `setup/publish-targets.sh` | Present (machine-local, gitignored) | Absent |
| `machine-local`, `bin/_machine_local.py` | the engine repo's `coordinator/bin/` (migrated, not Central) | Absent |
| `coordinator/docs/wiki/install-playbook-rationale/coordinator-doctor.md` | **Absent in both** | **Absent in both** (deliberate gap — no dedicated coordinator doctor entry point) |

Structural divergence beyond path substitutions (`agent-coordinator/coordinator/` → `coordinator/`) and persona depersonalization is a drift signal worth investigating.

**Publish-repo content (setup scripts, top-level docs) is authored in the doctrine repo's source clone only.** Direct edits to the published `agent-coordinator` mirror's `setup/install.sh` or similar bypass the planning/review/doctrine pipeline and drift silently. The canonical source is `coordinator/dist/publish-repo-{setup,toplevel}/` in the doctrine repo's clone; `setup/publish_sync.py` propagates outward to the `~/.claude/plugins/agent-coordinator` published mirror.

---

## 9. Gotchas

### machine-local/ install home — lives at the settings home

> `/coordinator:install` Phase 3 Step 1 lays down the machine-local substrate via `install-substrate.py` (idempotent; never clobbers live registry files).
>
> The install destination is `~/.agent-coordinator-settings/machine-local/`, NOT `~/.claude/machine-local/`. `install-substrate.py` runs a one-time idempotent migration BEFORE any `mkdir`/seed so that an upgrading operator's `registry.local.toml` (carrying `repos.*` sibling paths and `plugin.mirrors.*`) is migrated intact. After migration, `~/.claude/machine-local` is a realpath-symlink to the settings home — retained for consumers that read the old path through the compat window.

The `.content-root` bootstrap pointer lives at the settings home (`<settings-home>/machine-local/.content-root`, beside its sibling `.agent-klabauter-root`), not in `~/.claude` — the git-tracked `~/.claude` copy would sync between machines and fight over one file when a Mac and a Windows box each write their own absolute clone path, so the writer does not target it there. A read-only legacy `~/.claude/.content-root` fallback rung remains for machines installed before the move. Everything coordinator manages under this settings surface lives at `~/.agent-coordinator-settings/`. See §10 for the full install-home shape and compat contract.

~~Neither `install.sh` nor `publish.sh` creates or seeds `~/.claude/machine-local/`. The deprecated `publish-targets.sh` fallback activates silently when the directory is absent.~~ OSS newcomers now get the substrate laid automatically at install time under the settings home; no manual bootstrap step is required.

---

## 10. Durable Substrate Install Home — `~/.agent-coordinator-settings`


As of 2026-07-06, `/coordinator:install` Phase 3 installs the durable coordinator substrate to a **settings home** that is a deliberate sibling to `~/.claude` — NOT inside `~/.claude`. The settings home is clone-mutation-independent: a user editing the agent-coordinator plugin clone cannot break example-game-repo's or project-rag's identity/config resolution.

### Settings home location

```
COORDINATOR_SETTINGS_HOME              (explicit home root override — XDG, CI, sandbox)
  else ${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings
```

**Linux/XDG users:** set `COORDINATOR_SETTINGS_HOME=~/.config/agent-coordinator` if you prefer XDG placement — it is not auto-detected because the home is a deliberate sibling to `~/.claude` and follows the `CLAUDE_HOME` redirect (auto-XDG would break sandbox isolation). `COORDINATOR_SETTINGS_HOME` must be set before running `/coordinator:install`.

### What installs to the settings home

| Settings-home sub-path | Contents |
|---|---|
| `machine-local/` | TOML registry (`registry.toml`, `registry.local.toml`, concern files) |
| `bin/` | Resolver family: `machine-local`, `_machine_local.py`, `claude-home`, `_claude_home.py`, `coordinator-settings-home`, `_settings_home.py`, `resolve-coordinator-clone`, `platform-localize.py`, `.cmd` shims |
| `.coordinator-venv/` | The coordinator Python venv — REBUILT (never copied) by `install-substrate.py` (C10a) via `coordinator_core.install.ensure_venv` (engine-resident, native Python); `coordinator.python` registry key pinned to `<settings-home>/.coordinator-venv/bin/python`; legacy `~/.claude/.coordinator-venv` removed only after rebuild + health probe confirm healthy. |
| `setup/` | Percolation mechanism |
| `settings-manifest.md` | Durable reference manifest |

### The one intentional `~/.claude` residual

**`.content-root`** — a single-line read-only bootstrap pointer, read by `resolve-coordinator-clone` rung-1 on cold-start. The `session-start-register-coordinator-content-repo-root.py` SessionStart hook writes it (and its `.coordinator-content-root` twin) at both `<settings-home>/machine-local/` and `~/.claude/`, on every session start in a confirmed coordinator-content-repo clone, rewriting it when it names a different clone.

All other coordinator-owned `~/.claude` content (harness-owned `settings.json`, `.mcp.json`, `plugins/`, `projects/`, `.claude.json`) is Anthropic's — coordinator populates those files per the harness API but does not own their location.

### `~/.claude/machine-local` compat symlink — retained; `bin/` compat mirror — retired

**`~/.claude/machine-local` symlink** — a realpath-symlink to `<settings-home>/machine-local/`. Consumer direct reads (e.g. `registry.local.toml`) resolve through the symlink unchanged. This one remains gated open; its own phase-2 tail is separate and still pending.

**`~/.claude/bin/`** is not written by any installer path. The `bin/` resolver family's compat mirror (the installer's Step 3c-compat producer, plus its `compat_bin_dst` mkdir) is deleted (Gate 6): a fresh install writes forwarders to settings-home only, minting nothing into `~/.claude/bin`. `~/.claude/bin/machine-local` is not functional on a fresh install. All 5 consumers (example-game-repo, project-rag, project-rag-ue-addon, cockpit, the engine repo) confirmed migrated off the legacy `~/.claude/bin` surface before this producer was deleted, including `project-rag-ue-addon`'s absolute-path probe.

### Uninstall / teardown symmetry

The uninstall path MUST clean the **settings home** (`~/.agent-coordinator-settings/`) substrate, not the old `~/.claude/bin` or `~/.claude/machine-local` legacy locations. A relocation that installs to the new home but uninstalls the old one leaves orphans at the settings home. The install and uninstall surfaces are:

- **Install:** `install-substrate.py` → writes to `<settings-home>/machine-local/`, `<settings-home>/bin/`, `<settings-home>/.coordinator-venv/`
- **Uninstall:** must remove `<settings-home>/` contents (not `~/.claude/machine-local/` or `~/.claude/bin/coordinator-*`) — see `external-plugin-live-resolution.md § 9. Install/Uninstall Symmetry — settings-home paths`

Pre-existing installs may still carry real files under `~/.claude/bin` from before the compat mirror was retired; uninstall leg #7 sweeps them individually (never `rm -rf`), separately from the settings-home cleanup above.

---

### example-game-repo repo discovery uses wrong env var as primary

`/example-game-repo:doctor` repo-discovery routing uses `EXAMPLE_GAME_REPO_REPO` (deprecated env var) as its primary lookup instead of `machine-local get repos.holodeck`. Operators who populate `registry.local.toml` with `repos.holodeck` but don't also set `EXAMPLE_GAME_REPO_REPO` hit the cwd-marker check or hard error silently. Fix: replace with `$(machine-local get repos.holodeck --default "")`.

### project-rag:doctor hardcodes a machine-specific drive letter

`project-rag:doctor` Step 1 hardcodes `"<drive>:/project-rag"`. Violates "build for someone else's machine." Fix: `$(machine-local get repos.project_rag --default "")`. <!-- foreign-path-ok: the hardcoded path IS the anti-pattern being critiqued -->

### workstream-start --red-only is vacuous-pass eligible on fresh installs

`scan-addon-health.py --red-only` (workstream-start) is silent when no sentinel files exist. Fresh-install machine sees the health check pass with no signal that their install has never been doctor'd. `/workday-start` uses `--red-and-stale` (correct for daily triage); the asymmetry is intentional but means fresh-install gaps only surface at daily cadence.

### Cross-plugin coupling via ~/.claude.json parsing

`/workday-start` Step 3.6 originally parsed project-rag's `~/.claude.json` entry to extract the project-root path. This is cross-plugin coupling at the wrong layer — when project-rag migrated from stdio to HTTP transport, the args[]-walk pattern raised `KeyError`. The coordinator's contract with plugin CLIs is: **invoke + read exit code + read stdout**. Coordinator must not parse peer-plugin MCP entries.

Fix shipped: Step 3.6 now invokes project-rag's `cli.py cmd_staleness_survey` directly (with `PROJECT_RAG_PROJECT_ROOT` env), removing the coordinator-side JSON parsing.

---

## Install-spinoff layer — durable multi-repo install under coordinator

> The §Skill chain-walker model dispatches recursive subagents within a single
> session. That holds for a short walk, but installing several repos in one vanilla session overruns
> its context — a session asked to install a whole chain can lose the thread and loop. The install-spinoff layer makes a multi-leg install **durable**
> by handing the work to a coordinator-ified session that has a flight recorder, the Tasks API, and
> saved-to-disk handoffs/spinoffs. The recursive walker and this layer are not alternatives — the
> walker is how a single repo locates and probes its direct deps; this layer is how *several legs*
> are sequenced across the load-bearing coordinator reboot without losing state.

**The shape is one spine, N spinoffs** — exactly what `coordinator:roadmap-planning` produces.
Coordinator onboarding (`continue-onboarding-and-installation.md`) is the **handoff**: the genuine
continuation across the reboot, same workstream. Each *other* repo the operator queued is a
**spinoff**: a fork of a different install topic, `predecessor: none`. Continuation vs. fork — each
in its proper folder, each with its native semantics (no lineage exception to explain).

**Coordinator is standalone-first and chain-agnostic.** It installs and runs on its own; it is the
root that other repos *can* build on, not part of any mandatory chain. Coordinator hardcodes no
downstream leg by name: every leg is whatever the operator queued. Nothing in the coordinator surface
hardcodes a particular chain, order, or leaf repo — that knowledge lives in each downstream repo and
arrives only as the spinoff that repo seeds.

> **deep-research is NOT a downstream install leg.** It is folded into the coordinator plugin for
> everyone (`deep-research-claude` is archived read-only on GitHub, not a live, separately-installable
> repo). If you have coordinator, you have deep-research. It carries
> **no opt-in** (no pre-restart "do you want deep-research?" question), **no separate install**, **no
> separate orient leg**, and **no `install_chain_order:` baton** — it is not seeded into or discovered
> from the rendezvous/handoffs folder. Treating deep-research as coordinator's "one downstream by
> name" with a seeded install-leg baton discovered via the Step-0 sweep is a **vestige of the
> deprecated separate-repo model** and is affirmatively false. For a genuine install-leg baton, the
> reference shape is  (the engine repo is a real
> coordinator-seeded install leg).

### Authorization — the pre-restart question is the spinoff gate

Spinoffs are normally PM-authorized and keyword-gated (`/spinoff`); EM-initiated spinoffs are
forbidden (`docs/wiki/baton-lifecycle/spinoff-handoffs.md`). Install-leg spinoffs are the **one sanctioned
non-`/spinoff` creation path**, and they do not erode that gate: the authorization is captured at the
install's **pre-restart question** ("what else do you want to install?"). The operator selecting a
leg there *is* the human authorizing that fork — the same authorization `/spinoff` captures, captured
at a different but equally explicit moment. A leg never appears as a spinoff unless the operator chose
it; the script merely materializes a choice the human already made. (Full carve-out: `spinoff-handoffs.md`.)

### The rendezvous: the standard handoff folder

```
$(coordinator-settings-home)/state/handoffs/
```

Install legs are ordinary `/pickup`-valid **spinoffs** (`kind: spinoff`, `predecessor: none`) dropped
into the **standard handoff folder**, re-rooted at the per-machine settings-home prefix — the *same*
place `/spinoff` and `coordinator:roadmap-planning` already write spinoffs, now resolved through
`coordinator-settings-home` instead of a hardcoded `~/.claude`. This is the load-bearing reason for the
spinoff frame: `query-records --type handoff` globs `state/handoffs/*.md` under the resolved
settings-home root, `/pickup` Step 1 (Classify, Load, and Reconcile Against Reality) classifies a `kind: spinoff` file there as a spinoff, and
`/workday-start` surfaces it under "spinoffs awaiting pickup" — all unchanged. There is **no new folder
and no new convention**: the folder is still `state/handoffs/` — only its root moved, from
`~/.claude/` (legacy) to `$(coordinator-settings-home)/` (current). A downstream repo's whole
obligation is "drop a `kind: spinoff` baton (carrying `install_chain_order:`) into the rendezvous
handoffs folder at `$(coordinator-settings-home)/state/handoffs/` (inline fallback:
`${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings/state/handoffs` — see `state-placement-law.md`)."
The `install_chain_order:` tag is what distinguishes an install leg from the coordinator onboarding
handoff in the same folder. They do not linger as stale batons because coordinator's Step 0 builds an
install-chain spine that drives every leg to conclusion before the install workstream is completed
(see `coordinator/templates/plans/install-chain-tracking.md`).

> Do **not** invent a `tasks/spinoffs/` (or `tasks/install-chain/`) directory: no coordinator
> machinery scans it, so a baton dropped there is invisible to `/pickup`, `query-records`, and
> `/workday-start`. The standard `state/handoffs/` folder is the only surface all three already read.
>
> **Compat read (transition window).** A consumer resolving the rendezvous MUST read-new-first: try
> `$(coordinator-settings-home)/state/handoffs/`, and only if a baton is not found there, fall back to
> the legacy `~/.claude/state/handoffs/` location for the duration of the migration window. This is a
> read-new-first, legacy-fallback compat read, not a permanent dual-write — new seeds target
> settings-home only.

### Spinoff frontmatter contract

Each conforming repo seeds ONE spinoff per install leg, with `/pickup`-valid spinoff frontmatter plus
the install-chain fields below. A repo MAY additionally seed a **separate orient leg** (a second
`kind: spinoff` baton carrying the post-install orientation) — see § Orient-leg discovery and the
`orient_after:` field.

| Field | Type | Required | Description |
|---|---|---|---|
| `repo` | `string` | yes | The leg's `repo_id` (matches the manifest). The spine key for the leg. |
| `install_chain_order` | `integer` | install legs only | Relative install position (lower = installed earlier; coordinator = 0). The coordinator EM sorts the spine by this; **absent → discovered order**. Also the tag the Step 0 sweep greps to distinguish install legs from both the onboarding handoff AND orient legs, so an install leg MUST include it and an orient leg MUST omit it. |
| `plan` | `string` | no | Relative path to a leg plan file, when the leg warrants one. Plans live in the seeding repo's `docs/plans/`; the spinoff names the path. |
| `orient_after` | `string` | orient legs only, optional | Cross-capability ordering hint for an orient leg that must run after an install leg *other than* its own paired one (the "knowledge-before-control" case). Value is **`<repo-id>`** (the `repo:` of the install leg this orient must follow) **or the sentinel `"leaf"`** (after the highest-order install leg present in the chain). **Absent → the orient leg interleaves after its own install leg ONLY if that install is the leaf; paired to a non-leaf install it defers to the absolute tail** (batch-equivalent, safe — see § Provision sub-axis). To interleave a non-leaf orient leg mid-chain, seed `orient_after:` explicitly (this field is the opt-in). The value is **NOT** an `install_chain_order:` integer: install-order integers are operator-queue-relative (assigned at Step 0 from whatever leg-set the operator picked), so a seeding sibling cannot predict the integer at seed-time — `<repo-id>` is the stable, sibling-predictable identifier. **Edge (a):** the named `<repo-id>` is absent from the operator's queued chain → the dependency is unsatisfiable this session; the orient leg falls back to unpaired-tail ordering AND the spine surfaces `"orient_after: <repo-id> unmet — named leg not in chain"` (visible, not dropped). **Edge (b):** the named `<repo-id>` is present but `deployment_state: awaiting_gate` → the orient leg inherits the deferral (orders at/after the gated leg's tail, consistent with § Provision sub-axis `awaiting_gate` deferral). `"leaf"` needs no edge handling — it resolves to whatever the highest install leg is at walk-time. |

Base spinoff fields are required per the canonical spinoff schema (`spinoff-handoffs.md` § Frontmatter
schema): `title`, `created`, `kind: spinoff`, `status: active`, `predecessor: none`,
`authoring_session:` (the audit trail back to origin that replaces the predecessor link — for an
install leg, name the install + the operator's opt-in), `workstream:`, plus `deployment_state:
ready_to_fire`, `pickup_ready: true`, `scope:`. See
 for the reference shape (the engine repo is a
genuine coordinator-seeded install leg; deep-research is NOT — it is folded into the coordinator
bundle, see § the deep-research callout above).

#### Orient-leg discovery

An orient leg is a **separate** `kind: spinoff` baton carrying a repo's post-install orientation,
seeded alongside (not folded into) its install leg. Because orient legs deliberately omit
`install_chain_order:` (orientation is post-install onboarding, not an install-chain leg), the
install-leg sweep cannot see them. Step 0 therefore runs a **second, additive discovery sweep** —
reading the same rendezvous folder, `$(coordinator-settings-home)/state/handoffs/` (compat-read:
legacy `~/.claude/state/handoffs/` fallback during the transition window) — that identifies an orient
leg by the conjunction:

> `kind: spinoff` **AND** no `install_chain_order:` **AND** (filename matches `orient-*.md` **OR**
> the `summary:`/`title` frontmatter matches a **word-boundary** "orientation").

The discriminator operates on **baton shape only** — it names no repo. The `kind: spinoff` gate and
the **word-boundary** "orientation" match (not a bare substring) are load-bearing: they keep a
recovery handoff or a plan baton that merely *mentions* "orientation" (e.g. "lost orientation after
crash", "spine orientation rework") from being falsely swept into the operator's install walk. The
`orient-*.md` filename arm is exact; the `summary:`/`title` arm is the human-legibility convention
(§ Orientation-supersession) promoted here to *also* serve as a discovery signal. This is an
**additive sweep over existing baton shape**, not a new `kind:`, baton type, or folder.

### The two roles

- **Downstream repos SEED.** A conforming repo's installer drops its `kind: spinoff` baton into
  the rendezvous handoffs folder at `$(coordinator-settings-home)/state/handoffs/` (see
  `state-placement-law.md`). Seeding is a cheap `cp`/`sed`/`curl`, not a heavy install — it can run
  for every chosen leg *before* the coordinator reboot (per the pre-restart question, § Authorization
  above), so the durable session sees the whole chain at once. Idempotent
  (overwrite-on-reseed). Seed via `cp`/`sed`, **not the Write tool** — a Write into `state/handoffs/`
  without an active authoring skill trips the unauthorized-handoff nudge; `cp` does not.
  The engine repo seeds its own spinoff from a shipped template
  () via coordinator's onboarding flow — a coordinator-seed
  rather than a self-seed (a design choice, not a structural necessity — see § Which model a new
  node adopts below). (deep-research is NOT a leg — it is folded into the coordinator bundle for
  everyone and seeds no baton; see § the deep-research callout above.)
- **Coordinator STITCHES + DRIVES.** Post-reboot, `continue-onboarding-and-installation.md` Step 0
  greps `$(coordinator-settings-home)/state/handoffs/` (compat-read: legacy `~/.claude/state/handoffs/`
  fallback during the transition window) for `install_chain_order:` legs, writes a lightweight
  install-chain spine listing every leg found, and drives each to conclusion via `/pickup`. This is
  the durability a vanilla session lacked — and it is agnostic: it tracks whatever spinoffs are
  present, asserting no fixed set. Because coordinator is the DAG root (`direct_deps: []`), its
  `--phase seed-install-spinoff` is a deliberate no-op: it confirms it is the spine, prints a one-line
  explanation, and exits 0 without writing any install-status or baton state — the only
  coordinator-seeded baton is the engine repo's (from ), seeded
  by coordinator's own onboarding flow, not by the leaf-walk phase.

**Which model a new node adopts — the discriminator.** A generic downstream leaf node **self-seeds**
(§ Guidance for conforming (downstream) repos, step 1): its own installer drops its `kind: spinoff`
baton into the rendezvous handoffs folder. Coordinator-seed is the alternative model — used today for
the engine repo by continuity convention, not because any repo is structurally barred from
self-seeding. **Seeding-ownership is ratified "both":** at a per-machine settings-home, no repo hosts
the rendezvous folder itself, so self-seed and coordinator-seed are uniformly valid for any repo —
either model reaches the identical drop target. Being a hard *upstream dependency* of other repos (e.g.
`project-rag`) does **NOT** make a repo coordinator-seeded — it still self-seeds. (A
coordinator-*bundled* capability such as deep-research is not seeded at all: it ships inside the
plugin for everyone and is never an install leg — see § the deep-research callout above.) If you are
adding a new leaf node: **self-seed** is the default; use coordinator-seed only if you have a specific
continuity reason, as the engine repo does.

### The spine is cold-start-only — downstream runbooks route post-restart to `/workday-start`

**The leg/spine seeding asymmetry is correct by design, not a gap to close.** Leg batons are
shell-seeded and **idempotent** (overwrite-on-reseed) because each per-leg install is genuinely
re-runnable. The spine (`continue-onboarding-and-installation.md`) carries coordinator's *one-shot*
onboarding — the first-time co-write of `CLAUDE.md` and the First Officer framing choice — so it is
**not idempotently re-seedable**: re-seeding it would resurrect that first-time conversation against
an operator who made those choices months ago. The spine seeds once, gets consumed, and stays gone.

> **CLI-install.** Coordinator installs via the native `claude plugin` CLI, and its cold-start
> install path has **no `install.sh` and no scripted `cp`** — nothing auto-seeds the
> spine. On the **solo** coordinator install (the common OSS case) there is no multi-leg chain to
> orchestrate; `/coordinator:install` drives the single leg to conclusion (it records the
> `setup_concluded` receipt) and handles onboarding directly, post-restart. The spine **template
> remains** in the repo as the orchestrator a multi-leg chain consumes if one is ever seeded; the
> contract does not rely on the CLI-install path to seed it.

**Three verbs, three jobs — don't conflate them when a remediation message needs to redirect a
bootstrap-seeking agent.** <!-- src: plan21-026, plan21-027, plan21-028 --> `/coordinator:install`
is the canonical machine-bootstrap remediation (Phase 3 of it — machine-local registry substrate,
env vars, venv, scaffolding — is fully agent-runnable via `--non-interactive`, no human keystroke
required: every `AskUserQuestion` site in it carries a non-interactive fallback). `/coordinator:setup`
is the install-chain DAG-walker described throughout this doc — it bootstraps nothing on its own.
`/coordinator:repo-setup` is per-project consumer scaffolding, a third and distinct verb again. A
remediation string that names only `/coordinator:setup` when the actual need is bootstrap sends an
agent to a no-op; name `/coordinator:install` for bootstrap remediation specifically.

**Negative-spec for downstream runbooks.** A downstream bootstrap runbook (e.g. a example-game-repo
`/example-game-repo:install` re-run that re-seeds the install-chain legs) MUST NOT print a hard
a `/pickup` of `continue-onboarding-and-installation.md` under `state/handoffs/` as its post-restart instruction.
That path dangles on every re-run / already-onboarded machine, because nothing re-stages the spine
(and nothing should). There is **no hard-`/pickup`-of-spine site at all** — coordinator's own
cold-start playbook does not seed the spine (no §1f `cp`), so it joins the same pattern as every
downstream: route post-restart to `/coordinator:install` (solo
install, environment wiring) and `/workday-start` (when downstream legs were queued).

**The robust default post-restart entry is `/workday-start`.** It triages every `ready_to_fire` handoff in
`state/handoffs/` — the freshly-seeded install legs always, plus the spine when (and only when) a
cold-start staged one. It is the canonical reader of that folder named throughout this contract; the
spine's own Step 0 build runs whenever the spine is present, so nothing is lost. A downstream that
trusts the printed command gets correct behavior on both fresh and re-run machines.

**An equally-valid alternative — a curated, ordered direct `/pickup` of the seeded *leg* batons.** The
sanctioned test is the **safety goal, not the specific verb**: (a) no hard `/pickup` of the **spine**
path (it dangles on re-run — the negative-spec above), and (b) the batons it pickups are idempotently
re-seeded (§ Guidance step 1), so they are always present on both fresh and re-run machines. A
downstream whose operator-intent is a single capability install — **leaf-is-entry-point**, e.g. a
fresh operator who pasted a repo link and said "install this" — MAY instead print a curated ordered
leg-walk that hard-`/pickup`s each seeded **leg** baton in install order, each leg pointing to the
next. That carries none of the dangling-path failure mode (leg batons are never the spine; they are
always re-seeded) and is more operator-legible than `/workday-start`, whose name and day-orientation
purpose are a non-sequitur to an operator mid-install. Choose by operator-intent: `/workday-start`
for a general day-orientation entry; the curated ordered leg-walk for a leaf-is-entry-point
single-capability install.

> Precedent: example-game-repo's own leg-walk curates a direct ordered `/pickup` of its leg batons rather than
> `/workday-start` (documented there as "a day-orientation sweep, a non-sequitur mid-install"). This
> subsection ratifies the **safety goal** (no dangling-spine hard-pickup) as the contract — satisfiable
> by `/workday-start` **or** by a curated ordered-leg `/pickup` — so the dangling-path failure does not
> recur for other downstreams. See `2026-06-17-spine-staging-asymmetry.md` under `cross-repo/archive/`.

### Guidance for conforming (downstream) repos

This is the "teach the other side in a wiki, don't code their ceremony" half of the contract (per
`coordinator/docs/wiki/cross-repo-communication.md` § When lifting a cross-repo primitive). To align:

1. Add a **seed step** to your standalone setup script that writes a `kind: spinoff` baton (with
   `repo`, `install_chain_order`, `authoring_session`) into the rendezvous handoffs folder at
   `$(coordinator-settings-home)/state/handoffs/` (inline fallback:
   `${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings/state/handoffs` — see `state-placement-law.md`)
   via `cp`/`sed` (not the Write tool). Idempotent. If coordinator is not yet installed, drop the
   spinoff first, then run the coordinator install — so it is waiting when the durable session starts.
2. If your leg needs a plan, write it to your `docs/plans/` and name it via the spinoff's `plan:`
   field.
3. Adopt the **coordinator-lite-before-reboot** pattern: verify a minimal coordinator surface (all
   pre-reboot dependencies present) before instructing the operator to restart, so the durable
   session can follow the coordinator-style pickup flow.
4. If your addon wants to supersede another repo's orientation, add `supersedes: <orientation-id>` to
   the spinoff baton you seed in step 1. Use the same `cp`/`sed` seeding discipline — **not the Write
   tool** — and seed before the coordinator reboot (same gate as step 1) so the baton is present when
   Step 0 builds the spine. Publish your own orientation as a normal spinoff leg. The superseded repo's
   orientation file is not modified; it remains the correct default when your baton is absent. Neither
   side codes the other's ceremony: your addon seeds the `supersedes:` assertion; coordinator's
   spine-builder resolves it at Step 0.
4a. **To seed a separate orient leg** (independent of step 4 — any repo seeding orientation as its own
   baton follows this step, supersession optional), drop a second `kind: spinoff` baton that the
   § Orient-leg discovery sweep will find: name the file `orient-<stem>.md` **and/or** set its
   `summary:`/`title:` to include a word-boundary "orientation", and **omit `install_chain_order:`**
   (its presence would misclassify the baton as an install leg). Pair it to your install leg by matching
   `<stem>` to your install leg's `repo:` id (longest-prefix wins, so `orient-<repo>-<addon>` binds to
   the addon leg, not the host; an equal-longest tie is surfaced as ambiguous, never auto-paired). Use
   the same `cp`/`sed` seeding discipline (**not the Write tool**) and seed it **before the coordinator
   reboot** — the same seed-before-reboot gate as install legs (§ Orient-leg discovery; same gate as
   § Guidance step 1): an orient baton that arrives after Step 0 is invisible to the spine for that
   session. If the orient leg depends on a *later* install leg (knowledge-before-control),
   add `orient_after: <repo-id>` or `orient_after: "leaf"` (§ Spinoff frontmatter contract).

5. For your **post-restart instruction**, print either `/workday-start` **or** a curated, ordered
   direct `/pickup` of your seeded **leg** batons (in install order, each leg pointing to the next) —
   **not** a hard `/pickup` of `continue-onboarding-and-installation.md` under `state/handoffs/`. The hard
   prohibition is narrowly on the **spine** path: it is cold-start-only and does not exist on
   re-run / already-onboarded machines. Both sanctioned options satisfy the same safety goal — no
   dangling-spine hard-pickup, and (for the leg-walk) the legs are idempotently re-seeded (step 1) so
   they are always present. Print `/workday-start` for a general day-orientation entry; print the
   curated ordered leg-walk when your operator-intent is a single capability install
   (leaf-is-entry-point) and handing the operator each next install step in order is the clearer UX.
   See § The spine is cold-start-only.

Coordinator owns only the agnostic stitch (sweep + spine + drive); each downstream repo owns its own
seeded spinoff and its own install steps. Neither side codes the other's ceremony.

### Orientation-supersession

An addon-seeded `kind: spinoff` baton MAY carry a `supersedes:` field to assert that its orientation
should be preferred over another repo's orientation **when that baton is present at spine-build time**.

```yaml
supersedes: <repo>-orientation   # e.g. project-rag-orientation
```

The value is an **orientation identifier** — an opaque id the superseded repo publishes. The
conventional form is `<repo>-orientation` (for example, `project-rag-orientation`), but that example
is illustrative; the coordinator treats the value as an opaque string and asserts no canonical form.
This keeps coordinator agnostic: no single consumer id reads as the reference shape.

**No new `kind`.** Orientation-supersession rides the existing `kind: spinoff` frame. The
`supersedes:` field is additive frontmatter on a normal spinoff. No new baton *type* and no new
folder. (This bars new baton *kinds/types* — it does **not** bar the additive orient-leg *discovery*
sweep over existing baton shape described in § Orient-leg discovery; that sweep introduces no new
`kind:` value, only a second read over the same `state/handoffs/` batons.)

**Conditional and live — this is the load-bearing semantic.** The superseded orientation is **never**
marked `status: superseded`, and there is **no** `superseded_by:` back-pointer written to it.
The superseded orientation remains the correct default when the declaring baton is absent. Supersession
is **resolved at spine-build time** (Step 0 of `coordinator/templates/handoffs/continue-onboarding-and-installation.md`)
by the presence or absence of the declaring baton in `state/handoffs/` — resolved via
`$(coordinator-settings-home)/state/handoffs/` (compat-read: legacy `~/.claude/state/handoffs/`
fallback during the transition window) — not by a status flip, not by
a pointer, not by a registry entry. **Supersedes resolution runs AFTER the orient-leg discovery sweep**
(§ Orient-leg discovery), not before: a supersedes assertion can only drop a default orientation the
spine has actually discovered, so the orient sweep must populate the orient-leg set first. Contrast
this with the existing memo/handoff `status: superseded`,
which is a terminal mutation: the superseded artifact is dead and stays dead. Orientation-supersession
is different: it is live and conditional on baton presence. Removing or not seeding the baton restores
the default orientation exactly as if the field had never existed.

**Seed-before-reboot discipline.** A conforming repo that wants its baton to be in effect MUST seed it
**before** the coordinator reboot — the same pre-reboot seeding discipline already required for install
legs (§ Guidance for conforming repos, step 1). The install-chain spine is built once at Step 0 of the
durable session; a baton that arrives after Step 0 is not visible to the spine for that session.

**Legibility + discovery convention — `summary:` field.** Orientation legs SHOULD include the word
"orientation" in their `summary:` (or `title:`) frontmatter field so the spine is human-readable at a
glance (e.g., `summary: "<repo-id> orientation"`). This keyword now serves **two** roles: legibility
(a human reads the spine at a glance) **and** one arm of the § Orient-leg discovery sweep (a
word-boundary "orientation" match is a discovery signal). It remains additive frontmatter on the
existing `kind: spinoff` frame — NOT a new `kind`. The companion discovery arm is the `orient-*.md`
filename, so a leg that carries either signal (and omits `install_chain_order:`) is discovered.

### Provision sub-axis

Install, provision, and orient are three distinct sub-steps, not one monolithic phase:

- **Install** — the synchronous chain: fetch, wire, validate. Completes in one session. Gate-bound:
  the spine will not advance past an install leg that hasn't reached `status: complete`.
- **Provision** — long-running background work triggered by install (example: project-rag's
  ~1-hour index build). A slow provision step runs in the **background** and does **not** block
  the synchronous install chain. The spine does not wait on it; install completes, the session
  continues, and provision catches up asynchronously.
- **Orient** — the coordinator's first durable session for a leg after install; it **opens with
  co-writing `CLAUDE.md` together** (the first customization of the contract), then walks the operator
  through what was installed. See `continue-onboarding-and-installation.md` for the install → reload
  → orient flow.

**Orient is a separate, interleaved baton — default-on, not a batch/return-later sub-axis.** A repo
MAY seed its orientation as a **separate `orient-<stem>` `kind: spinoff` baton** (§ Orient-leg
discovery), paired to its install leg by longest-prefix stem and interleaved **immediately after**
that install leg in the spine — not batched to the end of all installs and returned to later. The
install leg's `not-yet-oriented` state below is **cleared by picking up the paired orient baton**;
the two are one leg's lifecycle viewed from the install side (a sub-axis state) and the orient side
(a discoverable baton). A `ready_to_fire` orient leg with no `orient_after:` surfaces right after its
paired install leg **only when that install is the leaf** (highest `install_chain_order:` — then
"after its install" coincides with the absolute tail, safe by construction); **paired to a non-leaf
install it DEFERS to the absolute tail** (batch-equivalent, known-safe) and is surfaced as
`"ready_to_fire orient leg paired to non-leaf install <repo-id> — deferred to tail; seed orient_after:
to interleave mid-chain"`. A non-leaf orient leg may carry an unstated dependency on a *later* install
(the knowledge-before-control case: an addon's knowledge orientation reads a surface a later-installed
repo provides), so mid-chain firing without an explicit anchor is unsafe — **mid-chain interleave of a
non-leaf orient leg is opt-in via `orient_after:`, never the silent default** (detect-then-fail-loud).
An `awaiting_gate` orient leg defers to **after the last install leg (absolute tail)**.
An `orient_after: <repo-id>` leg is an **anchor** — it surfaces immediately after the *named* install
leg (mid-chain, not necessarily the tail); `orient_after: "leaf"` anchors after the highest install
leg. **Pairing is by longest-prefix stem; if two install legs tie as equal-longest prefix the orient
leg is treated as ambiguous/unpaired and surfaced as `"ambiguous pairing — N candidate install legs"`,
never auto-picked** (detect-then-fail-loud). **When one orient leg carries BOTH `orient_after:` AND its
own `awaiting_gate`,** resolve the `orient_after:` anchor position first, then apply the `awaiting_gate`
tail-deferral relative to that anchor (both push tail-ward, no conflict — pinned for determinism).
Orientation still happens by default, just ordered correctly.

**Per-leg state the spine tracks** reflects this three-step structure. A leg that has been installed
but whose background provision has not yet finished is in a distinct intermediate state:

| State | Meaning |
|---|---|
| `installed` | Synchronous chain complete; no background work pending |
| `installed / provisioning (ETA ~Xm)` | Synchronous chain complete; background provision in flight |
| `not-yet-oriented` | Install and provision complete; first-orient session not yet run |

The long-lived state a human-readable spine entry carries is one of these three — not the generic
"in progress" of the install phase. Conforming repos that trigger a slow provision step SHOULD
write their install-leg baton with an estimated ETA in the `provision_eta:` frontmatter field so
the spine can surface a human-readable estimate.

