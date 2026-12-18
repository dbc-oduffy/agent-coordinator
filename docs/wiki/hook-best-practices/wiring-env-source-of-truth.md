---
title: Wiring.env — Source of Truth (DEPRECATED — transitional layer)
created: 2026-05-18
status: deprecated
deprecated_at: 2026-05-20
superseded_by: docs/wiki/hook-best-practices/machine-local-registry.md
provenance:
  - spinoff_plan: 2026-05-18-daemon-reads-wiring-env-directly.md under docs/plans/
    audit_synthesis: tasks/comprehensive-audit-2026-05-18/SYNTHESIS.md
    audit_theme: Theme E (closed-circuit deprecation)
---


# Wiring.env — Source of Truth (DEPRECATED — transitional layer)

**Deprecated.** `~/.project-rag/wiring.env` is the transitional
write-through cache that the daemon-boot read path uses during the
coordination window. The canonical source of per-machine config is
**`~/.claude/machine-local/`**, populated via `machine-local set <key> <value>`
and read via `machine-local get <key>` — see
[`machine-local-registry.md`](./machine-local-registry.md). New addons MUST
target machine-local; wiring.env retirement is the worked precedent named in
`machine-local-registry.md` §11.
>
> This page is retained as the reference for daemon-boot wiring while
> wiring.env still exists. Once host daemon reads
> `addons.ue.paths.corpus` (or the composed `core.whoami` CLI) directly, this
> page goes to `archive/`.


`~/.project-rag/wiring.env` carries environment-variable declarations that the
project-rag daemon needs at boot — typically corpus-band pointers set by addon
setup phases. This page is the single reference for **who writes it**, **who reads
it**, and **how precedence works** — wiring consumption runs from the daemon
itself, not shell wrappers.

## What writes wiring.env

**Producer: `scripts/wire.py` (AD-16 implementation).**

`project-rag-cli wire` (Phase 6 of `/project-rag:setup`) invokes `wire.py` to
persist addon-provided env declarations to `~/.project-rag/wiring.env`. The file
format is standard `KEY=VALUE` dotenv syntax.

Key properties of the writer:

- **Idempotent.** Re-running with the same key-value pair is a no-op; existing
  values are preserved.
- **Conflict-fail-loud.** If a second addon tries to set a key that already exists
  with a different value, the writer raises rather than silently overwriting.
  (Spec: `2026-05-17-engine-rag-setup-doctor-catalog.md` L-5, under `docs/plans/`.)
- **Location fixed at `~/.project-rag/wiring.env`.** The machine-local path is a
  producer-side decision — see § Producer-side open question below.

## What reads wiring.env

**Consumer: the daemon `main()` function in `project_rag_mcp/project_rag_server.py`, via
`_load_wiring_env`.**

`_load_wiring_env(project_root)` is called **before** `_boot_server()`'s
`_parse_args()` pass, so argparse env-fallback flags and any `os.environ.get(...)`
calls downstream of boot see the wiring.env values:

```
main()
  └── _pre_parser.parse_known_args()   ← extracts --project-root
  └── _load_wiring_env(project_root)   ← dotenv.load_dotenv(path, override=False)
  └── _boot_server()
        └── _parse_args()              ← sees mutated os.environ
```

Path resolution inside `_load_wiring_env`:

1. `PROJECT_RAG_WIRING_ENV` env override (undocumented escape hatch; used in tests
   to redirect to a `tmp_path` fixture).
2. `~/.project-rag/wiring.env` (current convention; matches `scripts/wire.py`'s
   `_WIRING_ENV` constant).

**Direct-launch behaviour is identical to wrapper-launch.** A daemon started with
`python project_rag_mcp/project_rag_server.py --project-root <p>` (bypassing
`scripts/ensure-project-rag-server.{sh,ps1}`) picks up wiring.env through exactly
the same `_load_wiring_env` call. There is no wrapper-vs-direct split.

**`_load_wiring_env` is the canonical reload primitive.** Every wiring.env consumer
— boot-time `main()`, the audit-remediation `_reload_env_from_marker()` handler
(per `2026-05-18-comprehensive-audit-remediation.md` under `docs/plans/` line 340), any
future SIGHUP handler — invokes this same function. The precedence chain and
`override=False` invariant hold across all call sites.

## Precedence

```
operator-exported env  >  wiring.env  >  flag defaults
```

`load_dotenv(path, override=False)` enforces this: if a key is already present in
`os.environ` at the time `_load_wiring_env` runs, the wiring.env value is
**silently skipped**. An operator who does `export PROJECT_RAG_ENGINE_VECTOR_STORE=…`
in their shell always wins.

This inverts the historical bug (audit finding P1-5): the old `.sh` wrapper sourced
wiring.env *after* its own `_project_root` resolution, so `PROJECT_RAG_PROJECT_ROOT`
in wiring.env had zero effect on the wrapper's path decisions. The daemon-direct
approach runs the dotenv load in `main()` before any env-reading code path.

## Removed: shell-sourcing in wrappers

**Removed** by spinoff `2026-05-18-daemon-reads-wiring-env-directly.md` under `docs/plans/`.

The two wrapper scripts previously sourced wiring.env before launching the daemon:

- `scripts/ensure-project-rag-server.sh` lines 32–36 (restart branch) and 80–85
  (pre-daemon-launch).
- `scripts/ensure-project-rag-server.ps1` lines 127–141 (full wiring block).

Those blocks are replaced with trail comments in the source (the comment text
explains what was removed and why). The sourcing was removed because:

- **Audit P1-3:** PS1 quoting heuristic missed tab-in-value and Windows paths
  containing `&`/`(`/`)`.
- **Audit P1-5:** `.sh` sourced wiring.env *after* `_project_root` resolution, so
  `PROJECT_RAG_PROJECT_ROOT` in wiring.env had no effect.
- **Audit P1-6:** PS1/SH parsers diverged on quoting, continuation lines, and
  shell-metacharacter handling.
- **Audit Theme E ("closed-circuit deprecation"):** the sourcing pattern was the
  recurring class of bug being closed by this spinoff.

## Producer-side open question — project-scoped wiring

The current location `~/.project-rag/wiring.env` is machine-local (global across
all project roots on the machine). A project-scoped location
(`<project_root>/.project-rag/wiring.env`) is a **producer-side design call**
that lives with `scripts/wire.py`, not with the daemon reader.

This spinoff is **consumer-only** and does not change where `wire.py` writes. The
machine-scoped location works today for project-rag-on-project-rag (the canonical
live Python consumer per `CLAUDE.md § Ambition`) because there is exactly one
daemon serving one project root, and `~/.project-rag/` is unambiguous on the
machine. When a second Python consumer ships (e.g., `example-repo`), the
producer-side plan re-opens the location question.

Note: a circular-bootstrap risk exists for project-scoped wiring — the daemon
needs to know `project_root` to find wiring.env, but wiring.env might declare
`PROJECT_RAG_PROJECT_ROOT`. The consumer's `project_root` parameter in
`_load_wiring_env` is accepted for forward-compat but currently unused while the
machine-scoped path is canonical.

## Cross-references

- **Writer:** `scripts/wire.py` — AD-16 implementation; conflict-fail-loud contract.
- **Reader:** `project_rag_mcp/project_rag_server.py::_load_wiring_env` — dotenv consumer,
  canonical reload primitive.
- **Conflict-fail-loud spec:** `2026-05-17-engine-rag-setup-doctor-catalog.md` L-5, under `docs/plans/`.
- **Audit synthesis Theme E:** `tasks/comprehensive-audit-2026-05-18/SYNTHESIS.md`.
- **Spinoff plan:** `2026-05-18-daemon-reads-wiring-env-directly.md` under `docs/plans/`.
- **Operator-facing context:** `<rag-root>/docs/wiki/project-rag/project-rag-install-and-dogfood.md` (`<rag-root>` = `repos.project_rag`)
  § wire-project-rag-server.

## Verify a config-key against its RESOLVER, not the first matching file

A plan's substrate-verification can land on an inert placeholder. The example-store-repo rename assumed the machine-local key lived in `registry.toml` as an empty entry that resolved "by existence" — but the actual reader (`resolve_sibling_repo` rung 4) reads `registry.local.toml` **only**, and keys on a non-empty **VALUE**, not on the file merely containing the key. The premise matched a filename; it did not match the file the code consults.

**Rule:** before asserting any "config-file X carries key K with semantics S" premise, trace the actual reader code — grep the resolver and confirm *which* file it opens and *what* it keys on (existence vs. non-empty value vs. a specific field). A matching filename is not the same as the file the reader consults, and a present-but-empty entry is not the same as a resolvable value. This is the config-resolution analog of the reader-precedence discipline documented above for `wiring.env`: the file that looks authoritative and the file the code actually reads are two different questions.

*Source: example-store-repo rename.*

## `HOME` / `USERPROFILE` / `CLAUDE_HOME` — fail-loud vs warn-and-ignore

The three home-directory anchors have **different validity semantics by origin**, and conflating them produces silently-broken installs:

- **`CLAUDE_HOME` — operator override → fail-loud `ValueError` on relative value.** This env var exists only because an operator chose to set it. A relative value (`./claude`, `claude-home`) is a configuration error worth surfacing immediately. Silent fall-through hides operator intent and produces process-cwd-anchored installs whose later joins look correct in logs but resolve to wherever Claude Code happened to launch from.

- **`HOME` / `USERPROFILE` — OS-provided → warn-and-ignore relative values, try the next candidate.** These are inherited from the shell / process environment; the program did not ask for them. A relative value here is typically an OS quirk or transient shell state, not operator intent. Warn-and-ignore preserves the resolution chain (next candidate gets a chance) and avoids hard-failing well-installed users on environment noise we did not cause.

**Why the polarity matters.** Both classes end at the same join — `home_dir() / ".claude" / ...` — so a relative anchor at *any* layer of the chain anchors the whole tree at the process cwd. Catching the operator-set case loudly and the OS-supplied case quietly keeps the loud signal aimed at the layer where the human can act, and keeps the install path resilient to environments we do not control.

Empirical: `2026-05-28-claude-home-exec-hardening.md` introduced this split after a sequence of OS-environment-driven relative-path resolutions silently produced cwd-anchored installs.

## 13. Regeneratability Classification

*Relocated from `machine-local-registry.md`.*


Every coordinator-owned registry key is classified by its **regeneratability** — the answer to: *if this value is lost (e.g., a fresh-machine clone, a crash, or a gitignored file not restored), can it be recovered without losing work?*

### Three-value enum

| Value | Definition |
|---|---|
| `idempotent-regeneratable` | The value can be re-derived by running an idempotent script or installer step with no human input and no state loss. Example: `coordinator.python` is repaired by `coordinator_core.install.ensure_venv` when unset or unhealthy. |
| `session-accumulated-must-survive-crash` | The value is set by the operator or an install step and cannot be regenerated from code alone — it encodes the operator's machine layout. Loss requires the operator to re-enter the path manually on each machine. |
| `ephemeral` | The value is transient or can be ignored on loss; it is not needed for correct operation after a restart. |

### Canonical home — `[regeneratability]` TOML table

Classification lives in a real `[regeneratability]` TOML section in `registry.toml` (tracked). This is the **machine-readable form** consumed by `bin/check-machine-local-regeneratability.py`. Do NOT use inline `# regeneratability:` comments — `tomllib` discards comments on load and they cannot be surfaced by the `machine-local` CLI.

```toml
[regeneratability]
"coordinator.python"       = "idempotent-regeneratable"
"repos.project_rag"        = "idempotent-regeneratable"
"publish.targets"          = "ephemeral"
```
<!-- Review: code-reviewer Slice-C — F1: repos.* reclassified to idempotent-regeneratable (rung-2 autodiscovery); F2: publish.targets reconciled to ephemeral to match registry.toml:172-173. -->

See `templates/machine-local/registry.toml.example` § `[regeneratability]` for the full classification table with all coordinator-owned keys.

### Classification of all coordinator-owned keys

| Key | Regeneratability | Rationale |
|---|---|---|
| `coordinator.python` | `idempotent-regeneratable` | Repaired by `coordinator_core.install.ensure_venv` when unset or unhealthy — regeneration yields *a* working interpreter, not necessarily the one the operator had chosen, so a deliberate non-default choice is worth recording elsewhere. A healthy value is left alone. See §5c. |
| `plugin.mirrors.*` | `idempotent-regeneratable` | Mirror registrations are written by each plugin's installer; re-running the installer restores them. |
| `publish.targets` | `ephemeral` | Absent until explicitly configured; falls through to `setup/publish-targets.portable` when unset. Publish DEST roots resolve via `publish.mirrors.*.path`, not `repos.*`. |
| `publish.mirrors.agent_coordinator.path` | `session-accumulated-must-survive-crash` | Per-machine path set by the operator; no installer re-derives it. Resolves the agent-coordinator publish DEST root for the portable topology. Provision: `machine-local set publish.mirrors.agent_coordinator.path /abs/path`. |
| `repos.dronesim` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.project_rag` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.project_rag_ue_addon` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.claude_unreal_holodeck` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.geneva_mvp` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.fifa_stats` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.experiments` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.project_opticon` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.delphios` | `idempotent-regeneratable` | Derived at runtime by rung-2 marker autodiscovery via `search-roots.toml` for convention-installed repos; rung-4 `registry.local.toml` is the fallback for off-convention repos. |
| `repos.<engine-repo>` | **`session-accumulated-must-survive-crash`** — NOT rung-2-autodiscoverable | The engine repo is an engine repo, not a Claude Code plugin — it carries no `.claude-plugin/marketplace.json` marker at either scanned location (`<root>/.claude-plugin/marketplace.json` or `<root>/plugin/.claude-plugin/marketplace.json`), so the rung-2 scanner (`_scan_marker` in `templates/bin/_machine_local.py`) can never resolve it. The AUTHORITATIVE writer is the engine repo's own standalone installer — `scripts/setup.py::register_agent_klabauter_root()` (the engine repo, the `standalone_setup_script.posix`/`.windows` target in `docs/install/agent-install-manifest.json`) — which is cross-platform naked Python but is **never invoked by the doctrine repo's own install path** (`coordinator/commands/install.md`, `coordinator/scripts/install-maximalist.py`). A second, weaker writer exists and must not be mistaken for a guarantee: `coordinator_core/install/first_run.py` seeds `repos.<slug>` keys generically by discovering working repos and deriving the slug from the directory basename, so it *can* land this key — but it is opt-out-interactive (declining the prompt skips seeding entirely), best-effort (failures warn and continue under a never-block contract), and reached via a separate `coordinator/scripts/first-run` entrypoint rather than the maximalist install chain. Neither install-order (engine-first or coordinator-first) writes the key automatically: engine-first skips registration (advisory, exit 0) because `machine-local` isn't yet on PATH; coordinator-first never chains the engine's registration step at all. The operator (or an install orchestrator, on either OS) must explicitly run the engine repo's `python3 scripts/setup.py` *after* both repos are present AND agent-coordinator's `machine-local` CLI resolves, or hand-run `machine-local set repos.<engine-repo> <path>` (rung 4). Every consumer (`cc_invoke.py`, `coordinator_core/agent_klabauter_root.py`, `queue_promote.py`, `queue_append.py`, coordinator's own `python3 scripts/setup.py --preflight`, `gen-agent-klabauter-root-pointer.py`, `bin/agent-klabauter-doctor-probe.py`) fails loud with this exact remediation string when the key is unresolvable — the gap is a missing install-time write, not a silent failure. |
| `repos.agent_klabauter` | `idempotent-regeneratable` | The published coordinator-engine mirror root, distinct from `repos.<engine-repo>` (the engine-source working tree) and from `engine.working_repos.*` (§5c.3, the discriminant for repos that *develop* the engine). Written at install time by the mirror's own installer, `scripts/setup.py::register_agent_klabauter_root()`, when `resolve_repo_identity()` determines the current checkout is a published agent-klabauter mirror rather than the engine-source tree — an engine-repo install writes neither this key nor a ref/sha alongside it. No ref/sha field is stored, deliberately (a stored value nothing compares against gets trusted eventually); the sha is read live via `git rev-parse` when one is needed. Consumer: `coordinator/hooks/scripts/_engine_root.py::_resolve_published_engine()`, which also requires `(<root>/coordinator_core).is_dir()` before trusting the registered root — the half-installed-clone guard. |
| `engine.working_repos.*` | `idempotent-regeneratable` | Each key self-heals from its own repo's own installer, distinct from `repos.*`'s rung-2 autodiscovery (§ below): the engine repo's key is written by its own `scripts/setup.py::register_agent_klabauter_root()`; the doctrine repo's key is written by `coordinator/hooks/scripts/session-start-register-coordinator-content-repo-root.py`, a SessionStart hook (`async: true`) that idempotently re-derives and, if needed, rewrites the key every session from this repo's own `__file__`-resolved root, guarded by the repo-root `.coordinator-dev-repo` sentinel so it can never register a consumer repo's tree. See §5c.3. |
| `test.xdist_workers` | `idempotent-regeneratable` | Fast-tier pytest-xdist worker cap; computed count passed as `-n <N>` at invocation. Default formula: `max(1, floor(cores*0.5))`. Per-repo convention key — no coordinator infrastructure writes this; repos read it at invocation to cap parallelism on shared concurrent-EM boxes. → `docs/wiki/test-design-discipline.md § Posture: Proportional Test-Running`. |

### `repos.*` regeneratability — common case vs. rung-4 fallback

`repos.*` working-repo paths are `idempotent-regeneratable` for convention-installed repos: rung-2 marker autodiscovery derives the path at runtime from `search-roots.toml` — no absolute path stored in `registry.local.toml`. Off-convention repos that are not discoverable under any search-root or path-exception fall through to the rung-4 `registry.local.toml` fallback (`session-accumulated-must-survive-crash`), requiring manual `machine-local set repos.<slug>` entry per machine. `publish.mirrors.*.path` mirror values are always `session-accumulated-must-survive-crash` — there is no autodiscovery mechanism for publish-target DEST roots. They live in `registry.local.toml` (gitignored per §9).

**The 4-rung ladder (§4c, SSOT: project-rag's cross-machine path-resolution contract) closes the common-case Bootstrap gap for convention-installed repos.** Rung 2 (marker autodiscovery) derives `repos.<slug>` at runtime from the tracked `search-roots.toml` and the repo's `.claude-plugin/marketplace.json` identity marker — no absolute path is stored in `registry.local.toml`. A fresh-machine clone of `~/.claude` with a correctly configured `search-roots.toml` resolves all convention-installed repos through rung 2 without any manual `machine-local set` invocation.

Manual `machine-local set repos.<slug> /abs/path` (rung 4) is the last-resort fallback for repos that are genuinely off-convention (not discoverable under any `search-roots.toml` entry) and also absent from the tracked exceptions table (`path-exceptions.toml`, rung 3). This is the uncommon case, not the default.

**`repos.agent_klabauter` (value in `<settings-home>/machine-local/registry.local.toml`) is a standing rung-4 case, not a transitional one.** It is a non-plugin engine repo with no `.claude-plugin/marketplace.json` marker, so rung 2 structurally cannot resolve it on any machine, ever — it is not "off-convention today, fixable by adding a marker" but off-convention by what the repo *is*. See its dedicated row in § Classification of all coordinator-owned keys above for the writer and the current install-order gap.

For publish mirror paths, `machine-local set publish.mirrors.<key>.path /abs/path` remains a manual step — there is no autodiscovery mechanism for publish-target DEST roots.

The Bootstrap gap for *off-convention repos* (those requiring an operator-supplied absolute rung-4 path) remains open. A generative installer that interactively configures `search-roots.toml` for new operators is the longer-term fix — tracked in `docs/wiki/install-playbook-rationale/install-surface-completeness.md` § Bootstrap gap.

The regeneratability check (`bin/check-machine-local-regeneratability.py`, Step 2.95 sub-check) flags `session-accumulated-must-survive-crash` keys without a tracked baseline declaration. The remediation it offers:

```bash
machine-local set --global "<key>" ""   # adds tracked baseline declaration
# then document the manual population step in your machine's setup notes
```

## 14. New-machine landing sequence

*Relocated from `machine-local-registry.md`.*

When `~/.claude` is git-cloned onto a fresh machine, the machine-local substrate does not exist, the coordinator venv is absent, and per-machine state (`settings.local.json`, `known_marketplaces.json`, `registry.local.toml`, `.coordinator-venv/`) has not been regenerated. This section documents the end-to-end landing sequence.

### Step 1 — Clone

```bash
git clone <your-claude-config-remote> ~/.claude
```

Nothing else exists yet. The machine-local registry directory, the coordinator venv, and all gitignored per-machine files are absent by design (§9).

### Step 2 — Run `coordinator/scripts/first-run`

```bash
python3 coordinator/scripts/first-run          # interactive, preview-then-confirm
python3 coordinator/scripts/first-run --plan   # dry-run: print what would happen, no mutation
```

On Windows, prefer the `.cmd` sibling directly rather than routing through a shell — it avoids the Microsoft Store `python3` alias-stub gotcha (see `install-surface-completeness.md § Running-in-Claude-Code`):

```cmd
coordinator\scripts\first-run.cmd
coordinator\scripts\first-run.cmd --plan
```

`coordinator/scripts/first-run` is the **plugin-independent first-run entrypoint** that solves the bootstrap paradox: `/coordinator:install` is itself an unregistered plugin on a fresh clone — it cannot load before the coordinator plugin is registered. Similarly, the predecessor bash setup entrypoint hard-exits on bash < 4 and stock macOS ships bash 3.2. `coordinator/scripts/first-run` is the naked-Python trampoline (`#!/usr/bin/env python3`, with a `.cmd` sibling for Windows) that supersedes the bash oracle `coordinator/scripts/first-run.sh`; the bash original is gone from this tree (`git ls-files` confirms). The Python trampoline needs no bash-3.2 parse-safety discipline and no self-re-exec-under-bash≥4.3 dance — it runs directly as Python, invoked from wherever the coordinator plugin source lives on this machine (the doctrine-repo source checkout on dev machines; the OSS `agent-coordinator` clone for OSS installs) rather than through a repo-root `bin/first-run.sh` wrapper, which does not exist.

**What first-run does:**

1. **Toolchain detection.** Probes for bash ≥ 4.3, Homebrew, Python, Node, uv, and git-lfs. Reports gaps.
2. **Preview-then-confirm.** Prints a summary of what it will install; the operator confirms before any mutation. `--plan` exits at this point.
3. **Homebrew + bash ≥ 4.3.** Offers to install Homebrew if absent; installs bash ≥ 4.3 via Homebrew on macOS. Re-execs itself under the newly installed bash so the rest of the script runs with bash-4 features available.
4. **Python, Node, uv.** Offers each missing toolchain component; installs on confirmation.
5. **Machine-local registry seed.** Creates `machine-local/` and seeds it with `registry.toml` defaults so the `machine-local` CLI works.
6. **Per-machine state regeneration.** Runs in order:
   - `lib/install-substrate.py` — lays down `machine-local/`, installs `bin/` resolver shims (`machine-local`, `claude-home`), and (via `coordinator_core.install.ensure_venv`, in the engine) creates the coordinator venv at `~/.claude/.coordinator-venv/` and writes the `coordinator.python` registry key (§5c).
   - `bin/platform-localize.py` — generates platform-specific state (`settings.local.json`, `known_marketplaces.json`).
7. **No git-lfs step.** `first-run` does not install or enable git-lfs; LFS is opt-in per repo via a root `.gitattributes` with `filter=lfs` and a `# lfs-justification: <reason>` line.

After `first-run` completes, the machine-local substrate is populated and all regeneratable state (§13) has been re-derived.

### Step 3 — One `/reload-plugins` in Claude Code (NOT a full restart)

Open Claude Code (or the already-running session) and run:

```
/reload-plugins
```

This activates the freshly-cloned coordinator plugin for the current session. A full Claude Code restart is **not** required for plugin activation alone. There is a one-reload lag that is inherent to Claude Code's plugin lifecycle: a `SessionStart` hook fires when the session opens, before any plugins are registered — it cannot register into the already-running session. `/reload-plugins` is the correct repair, not a workaround.

After the reload, run `/coordinator:install` for the full install sequence (operator-identity capture, MCP wiring, skill registration, etc.).

### Why this regenerates rather than tracks

Per-machine state (`settings.local.json`, `known_marketplaces.json`, `registry.local.toml`, `.coordinator-venv/`) is **gitignored by design** (§9). These files contain machine-specific paths, platform-specific config, and environment-derived values that are wrong on every other machine. The correct fix for new-machine landing is **reliable regeneration on arrival** (the sequence above) plus a **machine-path guard** (values resolved through `machine-local get <key>` rather than hardcoded) — NOT tracking machine state in git. Tracking machine-specific values into git is the §8(f) and §9 anti-pattern; the §13 `session-accumulated-must-survive-crash` classification documents the one class of value (operator-set `repos.*` paths) that genuinely requires manual re-entry per machine.

**PERCOLATION NOTE:** `coordinator/scripts/first-run` (naked Python, with its `.cmd` sibling) ships to the OSS agent-coordinator publish repo via the engine's `coordinator/bin/publish.py` (resolved via the engine-root env var, migrated out of this repo in the engine repo; driven by the `/percolate` skill; the shell `publish.sh` predecessor was deleted in the percolate Python port). OSS users hit the same bootstrap paradox on a fresh clone and the same script solves it.

## 15. Operator-Identity Surface Completeness Sweep

<!-- spec-backlink: coordinator/templates/settings-manifest.md § Device-Singular vs. OSS-Canonical Discriminator -->
<!-- PM directive: 2026-07-07 — enumerate all on-device operator-identity surfaces and their disposition -->

This section is a **provably complete enumeration** of on-device operator-identity surfaces and their disposition against the device-singular vs. OSS-canonical discriminator (see `coordinator/templates/settings-manifest.md § Device-Singular vs. OSS-Canonical Discriminator`). Its job is to ensure no operator-identity surface is silently left hardcoded in committed source.

**Discriminator reminder.** Device-singular operator identity (values unique to one operator/device) → `registry.local.toml`, operator-set, fail-loud-on-unset. OSS-canonical project constants (values identical for every operator) → committed source; moving them breaks publish.

| Surface | Current location | Disposition | Notes |
|---|---|---|---|
| OwnerNamespace GitHub orgs | `owner-namespaces.ts` (deleted; formerly committed source) | **RETIRED — owner is now a validated string; no namespace enum, no registry key.** | `owner` is a validated string (`z.string().min(1)`), not a closed enum, so no namespace-enum seam exists — `owner-namespaces.ts`, `test/owner-seam.test.ts`, and `test/owner-emit-example.sh` are gone. There is no owner-namespace set to configure, so `cockpit.owner_namespaces` does not exist in `machine-local`. |
| Meta-repo slug | none — its only consumer, the cockpit snapshot emitter, is deleted | **RETIRED — no registry key.** | Nothing reads an operator meta-repo slug, so `cockpit.meta_repo_slug` does not exist in `machine-local`. Declaring it would make every install carry an empty key nobody can usefully set. |
| `COORDINATOR_PUBLISH_OWNER` / `dbc-oduffy/agent-coordinator` publish destination | Committed source | **STAYS in committed source** | OSS-canonical project constant: the canonical publish destination for the agent-coordinator OSS repo is the same for every operator running the official coordinator. Moving it to `registry.local.toml` would break publish for fresh-install operators who haven't set the key. This is NOT device-singular. |
| `working-repos.yaml` (`$ROOT/working-repos.yaml`, consumed by `coordinator/bin/emit-cockpit-snapshot.py`) | On-disk UNTRACKED config file listing the operator's fleet repo slugs | **CANDIDATE for settings-home relocation — FOLLOW-UP** | The fleet-owner identity is DERIVED via slug-split, not hardcoded. The file itself is already untracked, so it does not personalize committed source in the same way as the MOVED surfaces above. However, its placement outside the settings home (`~/.agent-coordinator-settings/`) is inconsistent with the on-device substrate doctrine (§4e). Relocation to `<settings-home>/working-repos.yaml` or representation as a `cockpit.*` registry key is a candidate follow-up, but is NOT this workstream's live case. Listed here so the sweep is provably complete rather than silently partial. |

**Sweep completeness claim.** The four rows above cover all known operator-identity surfaces in the cockpit emission path. Any new surface discovered must be added here in the same commit that reclassifies it — the table is the audit artifact.

## Harvested lessons: CLI, reader, and path-leak guards

*Relocated from `machine-local-registry.md`.*
<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-3-031, batch-3-039, batch-3-042, batch-4-020, batch-5-014, batch-5-030, batch-7-045, batch-22-037, batch-22-038, batch-22-045, batch-28-010, batch-37-007, batch-47-021 -->

- **Array verbs.** The CLI gained `array-append` and `array-set` so `publish.targets` is writable; a machine migrated off its gitignored `publish-targets.sh`. One fleet leg was forked out as structurally Mac-unreachable.
- **Bare invocation.** The harness injects only `plugins/*/bin`, not `~/.claude/bin`; POSIX forwarders for `machine-local` and `claude-home` live in `coordinator/bin`, and doctor probe P-14 tests bare resolution because earlier probes resolved absolute-first and masked the bug.
- **Daemon read failure.** The wrapper's `command -v python3` picked system Python 3.9 under a daemon's stripped PATH. The reader contract is 0 = found, 1 = clean absence, 2 = operational (deliberately not a memo's literal proposal; see 4.1).
- **Concern-file scalar types.** `_serialize_concern_file` once stringified every scalar, coercing the integer `unreal.emit_shape_version = 1` to `"1"` on read-merge, silently breaking the DR-CONTRACT-001 ABI. Fixed with type-preserving `_emit_concern_scalar` (bool checked before int).
- **Ladder fail-loud.** An empty-string sentinel in the four-rung `repos.*` ladder defeated the fail-loud fall-through; fixed before execution.
- **`unset` leaf bug.** `_locate_existing_definition` matched leading whitespace with `\s*`, swallowing the newline ending a `[section]` header when the removed key was first under it, so `_remove_key` excised one byte early. The `cmd_unset` round-trip guard refused it with rc 2, so nothing hit disk.
- **Stores.** `stores.*` added with `store` and `relocate-store` (the verb is singular), docs and a tripwire (see 5c.7).
- **Machine slug.** `coordinator.machine_slug` is persisted once; `cs_compute_machine` order is env, registry, hostname; drift fails loud at workday-start.
- **Absolute paths in tracked files.** Tracked files baking one machine's paths are a defect class (`bin/learn-lessons-roots.sh` derives roots per machine). The corpus-wide strip and `guard_concrete_path_citations` (four shapes: home path, drive letter, UNC share, mixed separators; 4,254 findings to zero, `CLAUDE.local.md` retired) enforce it. The prose detector fires on any drive root followed by a path segment (it was silent on two fleet repos before inversion); deliberate mentions carry a line-scoped marker.
- **`project_rag.python`.** Ratified write-only mirror key; candidate-restatement lines 613, 650, 764, 1104, 1141 were reviewed and each states a separate fact, so no in-place amendment was needed.
