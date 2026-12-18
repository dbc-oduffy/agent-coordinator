---
title: Host resilience and bounded subprocess spawn
purpose: Doctrine for project-rag's three-layer OOM defense — kernel ceilings, argv capture at every spawn, and embed_sidecar self-bounding. Doctrine outlives any individual incident; every future spawn-site review touches this page.
audience: EM, executors editing any file under core/, embed_sidecar/, priming/, indexer/, scripts/ that may add a subprocess.Popen or subprocess.run callsite
last_distilled: 2026-05-14
provenance:
    distilled: 2026-05-06
distilled_from:
  - tasks/install-chain-readiness/2026-05-08-readiness-confirmation.md
---



# Host resilience and bounded subprocess spawn

Three-layer defense against runaway resource consumption from any project-rag spawn site (embed_sidecar, Mode B headless UE, clang structural index, install/update pip subprocesses). Companion to the example-game-repo `host-resource-resilience` plan; project-rag is the consumer, example-game-repo is the canonical author.

## The three layers

| Layer | Mechanism | Where it lives | What it catches |
|---|---|---|---|
| **1. Kernel ceiling** | `bounded_popen` wraps every long-lived `subprocess.Popen` with a Windows Job Object (`mem_max_bytes`) or POSIX `setrlimit`. Kernel terminates on breach. | `core/host_resilience.py` (fleet SSOT) | Process committing virtual memory faster than user-space pollers can react. The "217 GB in 30 s" failure mode. |
| **2. Argv capture at spawn** | Every `bounded_popen` call logs full argv (including resolved interpreter abs-path) at INFO before Popen returns. | `core/embed_client.py:_spawn_sidecar`, `priming/producer_runner.py` Mode B, `priming/producers/structural_index_clang.py`, `embed_sidecar/app.py` torch self-test | Names the next OOM event in `Saved/ProjectRag/embed_sidecar.<pid>.log` or producer-runner log — closes the static-analysis-can't-find-it gap. |
| **3. Sidecar self-bound** | `embed_sidecar/app.py` lifespan starts a psutil RSS sampler; on `EMBED_SIDECAR_MAX_RSS_GIB` breach, sets `_self_bound_exit_reason` and raises SIGTERM → graceful drain → exit 75. | `embed_sidecar/app.py`, `embed_sidecar/config.py` | Sidecar invoked outside `bounded_popen` (debug starter scripts, manual launch) still has a ceiling. Defense-in-depth. |

## SSOT contract — `project-rag/core/host_resilience.py`

**project-rag is the single source of truth for `bounded_popen`; example-game-repo is the consumer.** `example-game-workbench-repo/mcp_server/host_resilience/__init__.py` is a re-export shim over it — the four platform-impl files it once owned are upstream-deleted. The shim raises `ImportError` naming project-rag when project-rag is not pip-installed, so a broken deployment fails loudly.

**Drift enforcement (mechanical, not doctrinal):** `project-rag/tests/host_resilience/test_vendored_helper_is_current.py` asserts the file (a) declares itself canonical in its header and (b) imports nothing from example-game-repo/`mcp_server` — a consumer-direction import would re-invert the dependency. Platform-independent by construction: no hardcoded sibling checkout path, so it is PASS-required everywhere rather than a no-op on machines without the other repo.

**Why one authored copy and not a probe-chain or path-on-disk import:** a probe-chain couples each repo's runtime to the other's install presence, in whichever direction it runs. One authored module plus a package dependency keeps the coupling declared and greppable.

## Argv-capture-at-every-spawn rule + ALLOW_LIST policy

**The rule:** every `subprocess.Popen` and long-lived `subprocess.run` call site in `core/`, `embed_sidecar/`, `priming/`, `project_rag_mcp/`, `indexer/`, `scripts/` is either (a) routed through `bounded_popen` (which logs argv), or (b) on the explicit ALLOW_LIST in `tests/host_resilience/test_spawn_helper_coverage.py` with a one-line `accepted-risk-with-reason` rationale, or (c) a test failure.

**Enforcement:** AST coverage test resolves import aliases and matches both `subprocess.Popen` and `subprocess.run` (both are long-lived spawn surfaces; the test must catch either form). Run as part of `tests/host_resilience/`.

**ALLOW_LIST seed (short-lived call sites that don't need bounding):**

| Site | Rationale |
|---|---|
| `scripts/_update_runner.py:81` | Update verb pip subprocess; transient runtime; redirected to log |
| `scripts/install_project_rag_plugin.py:865` | Installer pip subprocess; transient; redirected |
| `scripts/staleness_survey.py:149/168` | Read-only inventory probe |
| `scripts/extract_structural_index.py:1092` | Wraps clang invocation; bounded at clang spawn site instead |
| `embed_sidecar/app.py:484` | Torch self-test, `subprocess.run(timeout=90)`; kill-on-timeout already enforced; argv logged at INFO before call |
| `priming/producer_runner.py:805` (UnrealEditor-Cmd.exe) | Mode B headless UE; mid-cook kill is destructive; matches example-game-repo's accepted-risk-with-reason; argv logged |

**Adding a new long-lived spawn site:** route through `bounded_popen` with a generous-but-real ceiling (8 GiB for clang-class processes; `EMBED_SIDECAR_MAX_RSS_GIB` for sidecar-class). Ship the wiring + the AST test pass in the same commit. Do NOT add to ALLOW_LIST without `accepted-risk-with-reason` documented on the same line.

## Why argv-capture is load-bearing

The 217 GB recurring `python3.13.exe` event sits in a regime where static analysis is exhausted. Five candidate hypotheses survived; static analysis cannot distinguish them. **Two lines of code per spawn site** (`logger.info("spawn <name>: argv=%s mem_max_bytes=%d", argv, mem_max_bytes)`) name the offender on the next event — file:line, interpreter abs-path, full argument list, working directory if relevant. The argv line is the contract for "the next OOM event names itself in the log."

## Embed sidecar self-bound — the 75 exit code

`embed_sidecar/app.py` lifespan starts an asyncio task that polls `psutil.Process().memory_info().rss` every `EMBED_SIDECAR_RSS_POLL_SECONDS` (default 10). On RSS > `EMBED_SIDECAR_MAX_RSS_GIB` (default 16):

1. Log reason: `self-bound RSS ceiling exceeded: %.2f GiB > %.2f GiB; graceful self-exit`.
2. Set module-level `_self_bound_exit_reason` flag.
3. `signal.raise_signal(signal.SIGTERM)` → uvicorn's existing graceful-drain path → lifespan-teardown.
4. Lifespan teardown reads `_self_bound_exit_reason` and exits with code **75** instead of default 0.

**Why 75 (not 1, not 0)?** It distinguishes self-bound from kernel-bound at post-mortem time. The kernel-bound exit signal is `STATUS_QUOTA_EXCEEDED` (0xC0000044) on Windows or SIGKILL on POSIX. Exit 75 means "I noticed I was approaching the ceiling and exited gracefully"; the kernel exit means "the kernel terminated me." Different evidence trails; different next-step diagnostics.

**Why `signal.raise_signal(SIGTERM)` and not `sys.exit(75)` directly?** `sys.exit` from an asyncio task is unreliable — `SystemExit` is swallowed by the asyncio event loop. The signal-and-graceful-drain pattern matches `_idle_watchdog_tick` at `app.py:365` and is the established lifecycle hook.

**Configuration:**

- `EMBED_SIDECAR_MAX_RSS_GIB` (default 16) — chosen permissive; well above CodeRankEmbed's working set.
- `EMBED_SIDECAR_RSS_POLL_SECONDS` (default 10).
- Per-poll instrumentation: `logger.info("embed batch peak RSS: %.2f GiB", peak_rss_gib)` so future telemetry can validate the 16 GiB ceiling.

## BREAKAWAY_OK upstream gap (open, tracked)

Win10/11 supports nested Job Objects at the OS level, but `AssignProcessToJobObject` returns `ERROR_ACCESS_DENIED` when the parent process is itself in a job that lacks `JOB_OBJECT_LIMIT_BREAKAWAY_OK` and the child is not launched with `CREATE_BREAKAWAY_FROM_JOB`. This affects:

- GitHub Actions Windows runners (jobbed)
- Windows Sandbox
- Potentially Windows Terminal (ConPTY) under some sandbox policies

**example-game-repo's helper does NOT currently probe `BREAKAWAY_OK` on the parent job.** This is an upstream gap. project-rag is a consumer, not an author — the gap is filed against the example-game-repo plan; the SHA-pin test catches when the upstream fix lands and triggers a re-vendor.

The project-rag dev machine is not jobbed at the parent level (typical interactive shell), so W2 ships with this gap accepted. Surface this in CI failures and reviews of new spawn sites that might run inside a CI sandbox.

## Tripwires for editing this surface

- **Adding a `subprocess.Popen` or long-lived `subprocess.run` call** in `core/`, `embed_sidecar/`, `priming/`, `project_rag_mcp/`, `indexer/`, `scripts/`: the AST coverage test (`tests/host_resilience/test_spawn_helper_coverage.py`) will fail. Either route through `bounded_popen` or add to ALLOW_LIST with rationale.
- **Editing `core/host_resilience.py`**: it is the fleet's canonical `bounded_popen`, consumed by example-game-repo through a shim. Author here, and treat a signature change as a cross-repo change. Do NOT fork a second copy anywhere.
- **Touching `embed_sidecar/app.py` lifespan**: respect the `_self_bound_exit_reason` + signal-raise pattern; don't replace with `sys.exit` from inside the asyncio task.
- **Adding a `*_MIB` / `*_GB` / `*_GIB` constant** in any audited package: the AC-4 declaration-multiplier audit (`tests/host_resilience/test_no_unit_mismatch_in_size_constants.py`) will fail if `value × unit_multiplier` exceeds `2 × total_system_memory`. The audit catches declaration mismatches; interpretation mismatches (a `*_MIB` constant correctly declared but consumed at a call site as bytes) require AC-3 argv evidence on the next event.

## Call sites

*project-rag* — `core/embed_client.py` (embed sidecar), `priming/producers/structural_index_clang.py` (clang extractor, 8 GiB ceiling), plus the definition in `core/host_resilience.py`. *example-game-repo* — `mcp_server/server_lifecycle.py` (gpu_sidecar / aux-process launch from the MCP server lifespan), through the shim.

**Coupling direction, do not invert.** Prose elsewhere in the fleet still describes example-game-repo as the authoring side with project-rag vendoring by SHA pin; that description is stale, and acting on it means attempting to re-vendor from four files example-game-repo does not have. The direction is fixed by the package dependency, project-rag → example-game-repo — not by which repo has the richer caller surface.

## Long-lived subprocess hookspec (tc-2)

The tc-2 work added `project_rag_register_long_lived_subprocess` as the 7th addon hookspec. The host harness (`core.long_lived_runtime._boot_subprocess`) now owns the lifecycle for ALL long-lived daemon-style subprocesses via this hookspec:

- `bounded_popen` wrapping with memory-ceiling enforcement
- Single-instance PID lock under `<data_dir>/<spec.id>.pid` (`O_EXCL`)
- Asyncio idle-offload and process-exit watchdog (thresholds from `AddonLongLivedSubprocessSpec`)
- Doctor probe registration via `spec.doctor_probe_step_id`
- Tenant-registry write under `<data-home>/process-tenants/` (or `<settings-home>/gpu-tenants/` per `spec.tenant_kind`)

**Migration impact:** the embed sidecar's spawn mechanism moved from `core/embed_client.py:_spawn_sidecar` (deleted in WS-8) to `core.long_lived_runtime._boot_subprocess`. Observable behavior is unchanged (same port, PID file, timeouts). Tests that previously patched `core.embed_client.bounded_popen` must now patch `core.long_lived_runtime.bounded_popen`.

The embed sidecar dogfoods this seam via `BUILTIN_EMBED_SIDECAR_SPEC` in `embed_sidecar/builtin_spec.py` — registered by the host directly, no addon required for built-in subprocesses.

**Addons wanting a GPU sidecar or LSP server:** return an `AddonLongLivedSubprocessSpec` from `project_rag_register_long_lived_subprocess`. The host harness handles all lifecycle mechanics; the addon supplies `argv_builder`, `env_extras`, memory ceilings, idle/exit timeouts, health URL, and doctor probe step ID. See `core/addon_protocol.py` for the full field spec.


## Tenant registry — `<data-home>/process-tenants/`

Every long-lived subprocess registered through the hookspec writes `<data-home>/process-tenants/<port>.json` — the canonical place for cross-process process-presence assertions. `<data-home>` is project-rag's durable-data plane (`core/machine_local_reader.data_home()`), overridable by `CLAUDE_PROCESS_TENANTS_DIR`. **Nothing writes `~/.claude/process-tenants/`**: read-only legacy, union-read and GC'd by `list_tenants()` so pre-migration entries drain instead of going invisible. Implementer: `project-rag/core/process_tenants.py`.

GPU tenants are a **separate registry with a different schema**, not a second write of this one: `<settings-home>/gpu-tenants/<port>.json` (`project-rag/embed_sidecar/peers.py`, `example-game-workbench-repo/gpu_sidecar/peers.py`), carrying the VRAM `lease` block. That one is a cross-repo rendezvous — its literal string is the two-repo contract, so it moves only by coordinated union-read flip. `~/.claude/gpu-tenants/` is likewise read-only legacy.

**Tenant file schema:**

```json
{
  "name": "ls_host",
  "port": 43841,
  "pid": 12345,
  "kind": "cpu_ram",
  "extra": {}
}
```

`extra` is opaque addon-supplied metadata (subprocess id, health URL) — unenforced at this layer.

**GC policy:** stale entries are removed lazily on next tenant-registry read — PID not running, or older than `PROCESS_TENANTS_STALE_AGE_S` (default 3600s, defending against PID recycling). No dedicated GC daemon.


## Cross-repo SHA-pin policy (DR-DIST-cross-repo-sha-pin)

For any helper genuinely vendored across repos (`core/host_resilience.py` is authored, not vendored — see § SSOT contract):

1. **SHA pin must reference `origin/main`**, never `work/*` or `feature/*`. A pinned work branch that later rebases or is abandoned invalidates the vendor record without failing a test.
2. **Vendor-with-mechanical-SHA-pin beats doc-only policy.** "Keep in sync" in a CLAUDE.md has no enforcement; a test reading the SHA from the file header and checking it against the upstream git log catches drift automatically.


## An unconditional mechanism's blast radius is not greppable

Grep finds textual mentions of a symbol being retired; it does not find dependents of a *side
effect* an unconditional mechanism happened to guarantee. When a mechanism runs on every call with
no negative case, nothing downstream ever had to handle its absence — every consumer is silently
written against "this always happens," with no searchable token naming the dependency. Removing an
unconditional leg turns a universally-true precondition into a sometimes-false one everywhere at
once, and the write-list built from a symbol search alone will miss every one of those call sites.
Before retiring or relocating any always-on mechanism (a hook leg, a spawn guard, a default branch),
name what it guaranteed incidentally — not just what it is called — and run the affected suites
against the change before committing a plan's `writes:` list to a file search.

## Improvised agent fan-out bash is a fourth, unwired spawn surface

Hook-spawn migration and boot-path fixes cover the surfaces nobody improvises on. They do not touch
the surface an agent invents fresh each session: ad hoc fan-out Bash loops (`find / -iname ...`
retried after a sleep, `find -exec sh -c ... over hundreds of files, root-anchored `find` on a slow
filesystem) reached for because a needed helper was not resolvable by bare name, or because the
harness itself nudges toward Bash for reads/searches/edits under bypass-permissions mode. This
surface cannot be migrated because nothing in the repo contains it — it is generated per session,
and doctrine inheritance alone is not enough (a dispatched agent complied with the ban only when its
own brief said "NEVER the Bash tool" outright). The ban is on **shapes**, never a blanket tool ban:
a single `cat` of a known file is not the defect, a loop over forty files is; classify by shape
through the existing tokenizer classifier rather than re-deriving the poison predicates by hand, and
always name the viable single-process alternative in the deny message. Delegating a full-suite or
fan-out run to a subagent does not clear a spawn gate either — the spawns land on the same machine,
so delegation moves the load without removing it.

## Score any proposed spawn-cost fix on spawn-count delta first

On a fresh "the box is slow" diagnosis, the three obvious fixes are already spent and each looks
locally plausible only because the number quoted for it was measured through an indirection layer
rather than natively: **swapping the interpreter** looks like it should help (a Git-Bash-measured
`bash -c` vs `python3` gap of ~30x collapses to single-digit milliseconds when both are measured
natively via PowerShell/CreateProcess); **excluding the toolchain from the antivirus scanner** is
frequently already done, and the filter still attaches even to a Dev Drive under performance mode,
so moving the toolchain does not help either; **adding a fallback interpreter rung** (a bash shim, a
`.cmd` wrapper, a launcher) is pure indirection cost (~120–170ms per rung) that exists only to
survive a missing or wrong interpreter — fixing the install guarantee (so the right interpreter is
always present) makes the rung deletable rather than something to keep hardening. What is actually
left after all three are spent is **spawn count times indirection layers**: N short-lived processes
per hook event, each carrying its own layers. Score any newly proposed fix on whether it reduces
spawn **count** — if it does not, it is an interpreter swap wearing a new name, and re-deriving one
of the three spent fixes costs a session (and, for the antivirus case, the reviewer's patience).
Measure natively, never through an intermediary shell, before quoting any of these numbers again.

## Cross-references

## startup-only guard does not cover mid-life resource failure

A startup-only guard (a flag set at load time that says "resource is available") does not cover mid-life failure of the same resource. If the resource fails after startup, the guard reports it as available until the next restart. Health probes must reflect functional state (liveness), not just load-time availability. Apply: any health flag set once at import/startup must be backed by a periodic re-check or replaced with a functional probe that queries the resource directly.

## Windows asyncio ProactorEventLoop CPython #93821 — use SelectorEventLoop for HTTP daemons

Windows asyncio `ProactorEventLoop` carries CPython bug #93821 — long-running HTTP daemons using ProactorEventLoop can zombify after network transients. Use `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` at daemon start for any HTTP server that must survive multi-hour sessions. Apply: grep `asyncio` daemon entry points for Windows; add `WindowsSelectorEventLoopPolicy` guard at start.

## PID-file-holder liveness != accept-loop liveness — zombie discriminator grace window

Hook zombie discriminator: PID-file-holder liveness (process is alive) does not equal accept-loop liveness (socket is accepting connections). A process can be alive but wedged before `bind()`/`accept()` — it holds the PID file but cannot serve requests. Add a grace window (e.g., 5s) after PID-file presence is confirmed before asserting accept-loop availability, and perform a socket-connect probe, not just a process-alive check.

## three lifecycle topologies — _boot_subprocess vs ensure-script vs outer-process supervisor

Per-project Windows daemons need a per-user outer-process supervisor (e.g., a coordinator `ensure-<daemon>` script launched by `SessionStart`), NOT a Windows service AND NOT the in-process `_boot_subprocess` harness. Three distinct topologies: (1) `_boot_subprocess` — inline child managed by the caller process, dies when caller dies; (2) `ensure-script` — idempotent launch script, suitable for short-lived services; (3) outer-process supervisor — started by SessionStart hook, independent lifetime, correct for per-project HTTP daemons.
- Companion VRAM-coexistence wiki: `<rag-root>/docs/wiki/embedding-model-selection/cross-process-vram-coexistence.md` (`<rag-root>` = `repos.project_rag`)
- Doctor surface: `coordinator/docs/wiki/install-playbook-rationale/coordinator-doctor.md` Step 1.7 (watchdog status read)
- Long-lived subprocess hookspec: `docs/wiki/addon-protocol.md` §project_rag_register_long_lived_subprocess

## 12. `plugin.mirrors` — Plugin Live-Install Tracking

*Relocated from `machine-local-registry.md`.*

<!-- spec-backlink: docs/wiki/install-playbook-rationale/plugin-extraction-and-distribution.md:87 (publish.sh direction + 2026-05-20 clobber ban); docs/wiki/install-playbook-rationale/live-install-drift-audit.md:21 (drift audit doctrine) -->

The `plugin.mirrors` table namespace registers plugins whose live install may be a separate git checkout of the plugin's source repo. The drift probe (`check-plugin-drift.py`) reads these entries to detect when a live install has fallen behind its source.

**`plugin.mirrors.agent-coordinator.live_path` is also a trust anchor — the SERVED tree's own.**
`repos.content_root` names the AUTHORING checkout; this key names the plugin root a session actually
runs, which is a different tree on any box served a flat published mirror. Both are anchors in
the engine repo's `coordinator_core/trusted_root_guard.py`, matched textually, and the served mirror
must stay trusted or the install orchestrator fail-loud-refuses.

**Full schema, field reference, and operator examples live in `<settings-home>/machine-local/README.md § plugin.mirrors`** (§4e; `~/.claude/machine-local/README.md` resolves the same content via the transitional compat symlink during the phase-2 gated migration window) — do not duplicate here. The summary below covers only the doctrine decision points.

**No provenance stamp on `plugin.mirrors.<name>` writes (doctrine ruling).** Each `[plugin.mirrors.<name>]` table is repo-namespaced and single-writer — only that plugin's own installer ever writes its table, so the table key already encodes the writer. The `[provenance]` convention (§5b case 3, §6) exists specifically for *multi-writer collision diagnosis* — disambiguating which automated writer set a key several installers can write (e.g. `[provenance.unreal]` on the shared `unreal.install_root`, seeded by more than one installer). It is **not** a universal stamp on every `registry.local.toml` write. A single-writer namespaced table has nothing to disambiguate, so a provenance stamp there is ceremony, not signal. Append-only writers that structurally preserve sibling tables (read → `tomllib`-parse-absent-check → append → atomic `os.replace`) satisfy the preserve-unrelated-tables property by construction and need no provenance. (Triggered by project-rag-em's question on `_register_plugin_mirror.py`.)

**Scope of this ruling — single-writer tables only.** This "no provenance stamp" ruling applies narrowly to **single-writer repo-namespaced tables like `plugin.mirrors.*`**, where the table key already encodes the sole writer. It does **NOT** exempt **multi-writer concern files** (§5b case 3 / §6): those genuinely have several writers contributing keys to one file (`unreal.local.toml` is co-written by project-rag-ue-addon and example-game-workbench-repo per its ownership map), so per-key `[provenance.<key>]` IS the collision-diagnosis signal and is required, not ceremony. The `machine-local set --concern` CLI writer (a third writer of concern keys) stamps `[provenance.<bare_key>]` for exactly this reason. (Clarification: the boundary case of a NEW writer joining an existing multi-writer concern file was unaddressed; prior-art-check on the concern-set-writer plan surfaced the gap.)

### Three modes, three structural shapes

| Mode | When to use | Drift probe behavior |
|---|---|---|
| Default (git-checkout-managed) | Live install is a separate git checkout; source changes must be explicitly propagated via `refresh-plugin-live-install.py` | Checks git-state (commits-behind) and venv-state (editable pin, MAPPING integrity, console-script shims) |
| `propagation_mode = "source_is_live"` | Live install IS the canonical source (e.g., coordinator under a `--plugin-dir` install — `source_path` and `live_path` both point at the authoring clone's `coordinator/`; on a box served a flat published mirror, `live_path` names that mirror, not the authoring checkout `repos.content_root`) | Emits `[n/a] propagation_mode=source_is_live` and skips all checks |
| `propagation_mode = "copy_install"` | Live install is a file-copy produced by a copy-based installer (e.g., the example-game-repo trio — `example-game-repo`, `example-game-repo-control`, `game-dev`); no git remote in the live path | SHA-sentinel drift class: compares `version.txt` (40-char SHA written by the installer) against `git -C <source_path> rev-parse HEAD`; no git fetch, no venv legs |

### `source_is_live` rationale

Which tree a session runs is a per-install fact. Under a `--plugin-dir` install, `source_path` and `live_path` both resolve to the authoring clone's `coordinator/`, so there is no "source → live" propagation step and drift probing is a structural no-op; registering `propagation_mode = "source_is_live"` tells the probe so it does not report false drift. On a box served a flat published mirror, `live_path` names that mirror, not the authoring checkout (`repos.content_root`); the two are separate trust anchors (see the opening paragraph of this section). Outward percolation (`install → publish-repo` via the engine repo's `coordinator/bin/publish.py`) is a separate concern and unaffected by this entry. For the publish-direction contract (source → publish-repo, never write-back) and the ban on publish-repo → live-install clobber that motivates `source_is_live`, see `plugin-extraction-and-distribution.md:87` and `live-install-drift-audit.md:21`.

### `propagation_mode = "copy_install"`


For plugins whose live install is produced by a copy-based installer (rather than a git
checkout), set `propagation_mode = "copy_install"`. The canonical example is the
`example-game-workbench-repo` trio (`example-game-repo`, `example-game-repo-control`, `game-dev`), installed via
`scripts/install-plugin.sh` from the example-game-repo source repo.

**Applicable fields.** `track_ref` and `dist_name` do not apply — no git remote is consulted and no venv editable-install is involved. The fields that apply are:

| Field | Required | Semantics |
|-------|----------|-----------|
| `source_path` | yes | Absolute path to the plugin source repo root (for `git rev-parse HEAD` + locating the installer) |
| `live_path` | yes | Absolute path to the live install directory (for reading `version.txt`) |
| `refresh_cmd` | no | Shell command run from `source_path` to reinstall. If absent, refresh prints the manual path and exits non-zero. |
| `source_subpath` | no | Relative path within `source_path` to the plugin tree (e.g. `plugin/example-game-repo-control`). Used by the content-equivalence fallback to scope `git ls-tree`. Default: `plugin/<plugin_name>` when absent. |

**SHA-sentinel drift class.** This is a distinct third drift class alongside git-state drift
and venv-state drift. The installer writes a 40-char source HEAD SHA to
`<live_path>/version.txt` at copy time. The probe detects drift by comparing:

```
version.txt  (live install at copy time)
    vs.
git -C <source_path> rev-parse HEAD  (currently-checked-out source HEAD — no fetch)
```

Using the local HEAD (not `origin/main`) avoids constant false-positive drift: these plugins
develop on `work/*` branches ahead of main.

**Refresh action.** `refresh-plugin-live-install.py <plugin>` on a `copy_install` entry runs the
registry-supplied `refresh_cmd` from `source_path`, with a snapshot + REPLACE-semantics rollback
on failure. The git-state and venv-state legs are skipped entirely.

```bash
( cd <source_path> && bash -c "<refresh_cmd>" )    # e.g. bash scripts/install-control-plugin.sh --allow-standalone --no-enable
```

The coordinator does **not** hardcode `install-plugin.sh <plugin> --no-enable`: the example-game-repo trio
gates standalone component installs behind `EXAMPLE_GAME_REPO_UMBRELLA_INSTALL=1` (a bare component install
is *refused*), reachable only via the component forwarders' `--allow-standalone` passthrough — and
the docs/umbrella component has no forwarder. The correct invocation is installer-internal
knowledge, so it lives in `refresh_cmd` (operator/installer-supplied, same trust level as the paths
the script already executes against). `--no-enable` bypasses `enable_plugin.py` (the `settings.json`
lock). **If no `refresh_cmd` is registered, refresh prints the manual path (`/example-game-repo:install` or the
per-component forwarder) and exits non-zero — it never silently no-ops or guesses an invocation.**

**No-sentinel state.** If `version.txt` is absent, the probe emits `[info] no sentinel` and
exits 0 — this is honest degraded state, not drift. The sentinel is only written when
`requires_plugin_source_index: true` is set in the plugin manifest; for plugins without it,
`[info] no sentinel` is the expected output until the example-game-repo installer is updated (see
the example-game-repo repo's own cross-repo record.

**Known limitation.** SHA-sentinel catches **committed drift only**. Uncommitted source edits
are invisible. Content-diff (the only alternative) is a false-positive machine because the
installer injects BOMs into `.ps1` files, copies the marketplace manifest, and strips
`.mcp.json`. The sentinel is the deliberate tradeoff.

**Registration example** (a Windows box, example-game-repo trio):

```bash
machine-local set plugin.mirrors.example-game-repo-control.propagation_mode copy_install
machine-local set plugin.mirrors.example-game-repo-control.source_path <drive>:/example-game-workbench-repo
machine-local set plugin.mirrors.example-game-repo-control.live_path "$HOME/.claude/plugins/example-game-workbench-repo/example-game-repo-control"
machine-local set plugin.mirrors.example-game-repo-control.refresh_cmd 'bash scripts/install-control-plugin.sh --allow-standalone --no-enable'
# game-dev: same shape, refresh_cmd → install-game-dev-plugin.sh --allow-standalone --no-enable
# example-game-repo (docs, no forwarder): refresh_cmd → 'EXAMPLE_GAME_REPO_UMBRELLA_INSTALL=1 bash scripts/install-plugin.sh example-game-repo --no-enable'
```

For clean-install reproducibility on a fresh machine, installers should self-register these
entries at install time. See the example-game-repo repo's own cross-repo recordfor the memo requesting this from the example-game-repo installer.

### `reverse_drift_cmd` (reverse-drift merge gate)

`refresh_cmd` polices **forward** drift (source newer than live). `reverse_drift_cmd` polices the
opposite direction: a live install hand-edited *after* the last copy, which the forward-SHA probe
cannot see. It is the per-plugin command that digest-compares live against source and exits non-zero
on a hand-edit. Registered per `copy_install` plugin alongside `refresh_cmd`:

```bash
machine-local set plugin.mirrors.example-game-repo.reverse_drift_cmd 'bash bin/check-reverse-drift.sh'
```

**Invocation contract.** `/workweek-complete` Step 4g discovers registered commands via
`list-reverse-drift-cmds.py` (which reads this registry from any cwd), then runs each from its
`source_path` — the same `( cd <source_path> && bash -c "<reverse_drift_cmd>" )` idiom as `refresh_cmd`.
Because the value is shell-evaluated once by `bash -c`, operators **MUST single-quote** the value in
`registry.local.toml` (the registration example above does). The reader is referenced by its
authoritative absolute path in Step 4g; a cwd-relative path would silently no-op when
`/workweek-complete` runs from the meta-repo cwd — the exact bug per-repo reverse-drift-gate coverage fixed.

**Per-repo scoping (`--scope-repo`).** Step 4g passes the releasing repo's root
(`git rev-parse --show-toplevel`) as `--scope-repo`, so the gate is scoped to that repo, **not**
machine-global. The **meta-repo** (`${HOME}/.claude`, the coordinator home) is the explicit check-all
case — releasing it covers every `copy_install` plugin on the machine. Any **consumer repo** (project-rag,
Example-sim-repo, example-repo, …) checks only `copy_install` plugins whose `source_path` IS that repo — usually
none, so a clean no-op. This prevents a consumer-repo release from gating on a *sibling* plugin's
live-install drift, which would violate the dependency-direction invariant (a host must never be forced
to sync with a consumer's state). Path forms are normalized before comparison (Windows `the checkout root` vs MSYS
a Git-Bash drive mount such as `/c/` vs a `$HOME`-derived path), <!-- foreign-path-ok: naming the cross-platform path-shape variance this normalization step handles --> so the meta-repo and `source_path` matches survive cross-platform path
representations. Omitting `--scope-repo` (direct callers, tests) retains the legacy emit-all behavior.
The scope filter runs **before** the `copy_install`-seen counter, so a consumer repo that legitimately
sources none of the registered plugins exits `0` (clean), not `3` (misconfig).

**Distinct from `refresh_cmd` on rollback.** `refresh_cmd` runs inside `refresh-plugin-live-install.py`,
which wraps it with snapshot + REPLACE-semantics rollback (it *mutates* the live install). `reverse_drift_cmd`
is a **detection-only read** — it never mutates anything, so it is invoked bare in a loop with no
snapshot/rollback wrapper. Do not route `reverse_drift_cmd` through `refresh-plugin-live-install.py`.
See the `refresh_cmd` contract above (`docs/wiki/hook-best-practices/machine-local-registry.md`, "Refresh action").

**Fail-loud, never silent.** The reader exits `3` when `copy_install` plugins are registered but none
carry a `reverse_drift_cmd` (the gate would be structurally blind) — Step 4g turns that into a blocking
failure with a registration hint. When no `copy_install` plugins exist at all, the gate is genuinely
N/A and passes cleanly (exit `0`, empty output). Detection logic itself remains example-game-repo-owned
(`example-game-workbench-repo` repo, `bin/check-reverse-drift.sh`; resolve the repo root via `repos.claude_unreal_holodeck`); the coordinator only routes to it via this field.

### `track_ref` lifecycle

**`track_ref` lifecycle.** Register against `origin/main` by default. Pin to a workbranch (e.g. `origin/work/<machine>/<date>`) only during active rollout, and flip back to `origin/main` at merge — otherwise the drift probe goes silent (when the workbranch is deleted post-merge) or errors. Plugin authors with separate-checkout-style live installs (project-rag, project-rag-ue-addon, future plugins) should set this field as part of registration; the drift probe (`check-plugin-drift.py`) reads it.

### Idempotent registration

`/coordinator:install` Phase 3 Step 5 writes the `[plugin.mirrors.agent-coordinator]` entry to `registry.local.toml` on first run. Re-running `/setup` is idempotent — it checks for the section header before appending. Values set here follow the `registry.local.toml` gitignore convention (§9): the structural shape is declared in `registry.toml`; the machine-specific `live_path` goes in `registry.local.toml`.

### TOML flat-key table-scoping gotcha

Flat keys appended *after* a `[table]` header are scoped to that table, not the document root. `tomllib.loads()` (what the `machine-local` reader uses) scopes them correctly — so a key written after `[plugin.mirrors.agent-coordinator]` resolves as `plugin.mirrors.agent-coordinator."unreal.install_root"`, NOT as a top-level `unreal.install_root`. A naïve append to the end of the file lands the key inside whatever table happens to be last.

**Insert flat quoted keys BEFORE the first `[table]` header** (e.g. via a `_first_table_header_line()` helper); `[header]`-shaped blocks like `[provenance.unreal]` go at the end since they open their own table. **Verify by reader lookup, not text-search:** `machine-local get unreal.install_root` confirms the key resolves at the intended scope — a text-grep of the file passes even when the reader lookup fails because the key is mis-scoped.
