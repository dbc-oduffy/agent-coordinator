---
provenance:
  - distilled: 2026-11-13
    run_id: 2026-11-13-11h40
---

# Machine-local Registry


This wiki is the **substrate doctrine** — what belongs in the registry, how the reader resolves values, what does NOT belong. For **operator-facing health verification** of the registry (is my install populated correctly? what to do when probes fail?), see the companion wiki: [`coordinator-doctor.md`](../install-playbook-rationale/coordinator-doctor.md). Together these wikis form the doctrine-vs-operator-guide pair for the machine-local substrate.

**Purpose.** Durable doctrine for the per-machine registry at `<settings-home>/machine-local` (canonical location, resolved as `${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/machine-local` on a POSIX host, or via rung 0 / Shape W in `coordinator/snippets/resolve-coordinator-bin.md` on a PowerShell host — see §4e for the full ladder; `~/.claude/machine-local` is a transitional compat symlink during the phase-2 gated migration window, not the canonical root). Covers what belongs there, what does not, how the reader resolves values, anti-patterns, and how this substrate composes with the rest of the coordinator install chain.

## 1. Purpose and Disambiguation

The machine-local registry is **operator-set, machine-specific configuration** — the system administrator's `~/.gitconfig` is the right mental model. The operator sets values once per machine; tooling reads them deterministically. It is not:

- A **Claude Code plugin** (`~/.claude/plugins/` is the plugin directory; the registry lives at `<settings-home>/machine-local` — see §4e — deliberately outside that namespace).
- A **project-rag addon** — the host/addon split governs corpus content and MCP tooling. The registry is orthogonal to that architecture.
- An **MCP server** — nothing in the registry changes at runtime; it is not queried via a running server process. Runtime-queryable state belongs in MCP introspection (see §2).

The scope is: stable per-machine paths and environment roots that any tool, language, or repo needs to find — sibling-repo roots, vendor SDK roots (Unreal install, CUDA toolkit), and other per-machine invariants. The empirical origin is four independent EM teams each inventing the same primitive for inter-repo discovery, none aware of the others; §1 of the design plan documents all four cases.

**What this replaces — the four independent reinventions (plan §1.2):**

| Prior approach | Location | Why it fell short |
|---|---|---|
| `setup/publish-targets.sh` | coordinator meta-repo | Shell-only, single-purpose; unknown to any other tool |
| `~/.project-rag/wiring.env` | project-rag | Shell-sourceable env assignments; `.env` format breaks non-shell consumers; per-project namespace doesn't scale |
| Proposed `addon-resolvers/<addon>.py` | example-game-repo (proposal) | Wrong scope dimension (per-addon, not per-machine); dual-identity hazard |
| Distributed env-var sprawl | example-game-repo | ~9 cross-machine env vars + 5 orthogonal doctor precedence chains |

The registry is the single audited place all of these needed to be. The anti-pattern each represents is still alive; if you see a new `~/.<tool>/config.toml` or a per-repo `TOOL_ROOT=` env var being invented, that is the reinvention detector firing.

## 2. When to Put a Value in Machine-local vs. Discover at Runtime

The discriminator is **stability and source of truth**:

| Value type | Belongs in | Rationale |
|---|---|---|
| Stable per-machine path (sibling repo root, vendor SDK install dir) | `machine-local/registry.local.toml` | Set once by the operator; no live source; persistence is correct. Machine-specific paths go in `.local.toml`, never tracked `registry.toml` — see §8(f)/§9 |
| Runtime state (which corpus is currently bound, daemon PID, active consumer-project path) | Live MCP introspection | Changes with each invocation; a stale file would be a receipt, not an answer |
| Per-project state (project root, project type, skill overrides) | Project `.claude/` config | Varies per project, not per machine |
| Universal constant (same on every machine, not sensitive) | The relevant repo, committed | Git-tracked durability is the right primitive; no operator action needed |
| Sibling-repo path needed by a dispatcher CLI | `machine-local/registry.local.toml` | Cross-repo memo dispatcher resolves receiver paths at runtime; registry is the only cross-machine-stable source (PM-endorsed) |
| Per-invocation override (CI one-off, test harness path) | `MACHINE_LOCAL_<KEY>` env var | The intentional escape hatch — see §4 resolution order |

Per `docs/wiki/install-playbook-rationale/plugin-identity-and-health-sentinels.md`: live = MCP truth (current = answer); persistent = receipt (stale = signal). Machine-local values sit on the "persistent, operator-audited" side. They change when the operator reorganizes their machine, not when a tool runs. If you find yourself wanting to write to machine-local from an MCP server or a script, stop — see anti-patterns §7(b).

## 3. Relationship to `plugin-identity-and-health-sentinels.md`

The two wikis are companion doctrines. `plugin-identity-and-health-sentinels.md` defines what operator-set configuration is and why it sits outside the decay-discipline that governs plugin receipts and MCP introspection. That wiki's § Scope explicitly names machine-local registry values as operator-set configuration — stable, no live source, persistence is intentional and correct, not a decay signal.

Machine-local is where that wiki's "operator-set configuration" concept lives on disk. If you are deciding whether something belongs in machine-local or in an MCP introspection call, read `plugin-identity-and-health-sentinels.md § Scope` for the full decay-discipline framing.

## 4. Resolution Order

> **Doctrine-seed (from project-rag-em — resolution-behavior SSOT).** The durable
> cross-machine **`repos.*` sibling-repo resolution-behavior** axis — the 4-rung ladder (explicit
> flag/env → tracked OS-keyed search-roots + marker autodiscovery → tracked exceptions table →
> `registry.local.toml` fallback), the identity-marker convention, and the fail-loud seam — is
> specified by project-rag's cross-machine path-resolution contract (SSOT for that
> axis, per /shape-ratified doctrine-repo delegation). §4c and
> §5a reflect the split. Key-namespace SCHEMA, the reader contract (§7), and the helper surface
> remain coordinator-owned.

The reader (`machine-local get <key>`) resolves in this order, most-specific-and-most-local first:

```
1. <concern>.local.toml (most specific + per-machine)
2. <concern>.toml (most specific shared)
3. registry.local.toml (per-machine)
4. registry.toml (shared baseline)
5. MACHINE_LOCAL_<KEY> env override (intentional one-off escape — NOT highest precedence; env-vars are ambient, registry is deliberate; see the `REPO_<REPO_ID>` ratification paragraph below for the reconciliation with §4c rung 1's REPO_<REPO_ID>, which sits ABOVE this ladder for repos.* keys specifically — the two do not contradict once the discriminant is read as value PROVENANCE, not ambience: a registry-derived export cannot diverge from the thing it would shadow, a side-channel-derived export can)
6. --default (if provided)
7. exit 1 (clean absence — operational failures exit 2; see §4.1)
```

Layers 1–4 are all `.toml` files and all outrank the env layer. The env layer (5) sits below all `.toml` layers because env-vars in a parent process are *ambient*, not deliberate — any export in a parent shell, IDE launch configuration, `.envrc`, or CI step would silently shadow the operator's registry values if env ranked above them. The registry's authority comes precisely from being the audited, operator-set source. The env var is an emergency one-off escape valve, not the default channel.

**`REPO_<REPO_ID>` ratification.** The fleet's canonical env-override family for `repos.*` sibling-discovery is `REPO_<REPO_ID>` (§4c rung 1). **Its discriminant is value PROVENANCE, not ambience.** An ambient export is not itself a violation: `claude-machine-local.sh` (Ergonomic helpers, below) ambiently exports `$REPO_<NAME>` on every source, and that is the sanctioned surface — the value IS the registry's own live answer, so it cannot diverge from what this rung distrusts shadowing, and §4b's `[[ -z ]]` guard still lets an operator-pre-set value win. The violation is narrower: exporting a `REPO_<REPO_ID>`-shaped variable sourced from a channel that CAN diverge from the registry — a pointer file, a baked path, anything a decision record has demoted — promotes a demoted value to rung-1 authority and defeats the escape hatch exactly when someone reaches for it. Historical named case: `claude-author-shim.sh.tmpl` injecting the demoted `.content-root` mirror. `MACHINE_LOCAL_<KEY>` (this rung) and `REPO_<REPO_ID>` do not conflict — both trust only registry-equivalent or operator-typed values; they differ in scope (any key vs. `repos.*`) and ranking (below vs. above the TOML layers).

**`MACHINE_LOCAL_<KEY>` naming.** The key `repos.claude_unreal_holodeck` maps to env var `MACHINE_LOCAL_REPOS_EXAMPLE_GAME_WORKBENCH_REPO` (dots and hyphens become underscores, all uppercase). It supersedes ad-hoc per-repo env-var opt-ins (e.g. `EXAMPLE_GAME_REPO_ROOT=`, `docs/wiki/cross-repo-communication/cross-repo-citation-conventions.md § peerless-installs`): one named registry, one documented fallback chain.

**Short shell-out examples:**

```bash
# Resolve a sibling-repo root; fail loud if not set
repo=$(machine-local get repos.claude_unreal_holodeck)

# Resolve with a sibling-relative fallback (belt-and-suspenders pattern)
repo=$(machine-local get repos.claude_unreal_holodeck --default "$(cd "$(dirname "$0")/../example-game-workbench-repo" && pwd)")
```

Consumers that want the full resolution chain (registry → sibling-relative → error with remediation) compose it themselves using `--default` or by checking the exit code of `machine-local has <key>` before the fallback.

**Do not guess a `repos.<key>` from a repo's hyphenated name.** Registry keys are mostly, but not uniformly, underscore-normalized — `agent_klabauter` and `example_game_workbench_repo` underscore-normalize the repo name, but `repos.holodeck-python-audit` and `repos.zzztest-normcheck` keep literal hyphens. A wrong-separator guess (e.g. `repos.agent-klabauter` for a key stored as `repos.agent_klabauter`) is not silent: `machine-local get` emits a stderr-only "did you mean '<real key>'?" hint on the miss (separator-insensitive, so it catches this exact class of guess), and if the guess collides on both separator forms, lists all matches. Guessing the namespace itself (`repos`) instead of a leaf key gets a "namespace, not a key" pointer at `machine-local keys --prefix repos`. Run `machine-local keys --prefix repos` (or `machine-local keys | grep '^repos\.'`) to enumerate every registered key directly, rather than substituting on a guess.

### 4.1 Read-path exit-code contract — absence is not failure

A consumer that swallows any non-zero (`val=$(machine-local get X 2>/dev/null) || val=$fallback`) must be able to tell a **cleanly-absent key** from a reader that **could not produce an answer at all** — otherwise an operational failure silently masquerades as absence and the fallback fires when it should have fail-loud. The `get`/`has` read path therefore uses three exit codes:

| rc | meaning | when |
| --- | --- | --- |
| `0` | success | value found (`get`) / key present (`has`) |
| `1` | clean absence | `get`: key not found; `has`: key not set — the normal fall-back signal |
| `2` | operational failure | reader could not answer: Python < 3.11 version guard, malformed TOML |

A consumer that genuinely wants "use fallback on absence but fail-loud on a broken reader" branches on `2`:

```bash
val=$(machine-local get repos.foo); rc=$?
case $rc in
  0) : ;;                                  # got it
  1) val=$fallback ;;                       # cleanly absent — fall back
  *) echo "machine-local reader failed (rc=$rc)" >&2; exit "$rc" ;;  # operational — fail loud
esac
```

Without this contract, a reader that cannot answer (e.g. an MCP daemon launched under a stripped `PATH=/usr/bin:/bin` running the wrapper against a guard-failing system Python) exits `1`, indistinguishable from "key absent" — the daemon then degrades to `None` instead of failing loud. The write commands `set` / `array-*` have no "absent" concept and keep the simpler `0` = success / non-zero = refused-or-failed convention. `unset` (§5b.1) is the exception — an already-absent key is a legitimate no-op — so it adopts this section's 0/1/2 contract.

**Wrapper interpreter resolution.** The wrapper probes `python3.14`…`python3.11`, then the generics, and execs the first meeting the `>=3.11` guard; when none does, it execs the older one so the impl emits its guard message and rc `2`.

### 4.2 Reading more than one key — `dump`, not a `get` loop

**`machine-local get` is for ONE named key. For two or more, use `machine-local dump`.**

```bash
machine-local dump                      # every key, as a JSON object
machine-local dump --prefix repos       # one namespace
```

`keys`-then-`get`-per-key costs **1+N processes** for what is a single small file read — a shim, an
interpreter start, and a full layer parse per key. Measured against a 126-key registry on the
reference Windows box: **128 processes / 17.6s**, against **one process / 343ms** for `dump`. This
registry is read on every machine, by every repo, on paths as hot as session boot; the loop shape is
a defect wherever it appears, not merely a slow spot.

`dump` resolves through the same kernel `get` uses (`resolve_one`) — `repos.*` 4-rung ladder and env
layer included — so a dumped value is byte-identical to what `get` prints. Three contract points:

- **Membership means "`get` would succeed."** Cleanly-absent keys are omitted, never emitted as
  empty or null — including the tracked-baseline `repos.x = ""` sentinels that enumerate under
  `keys` but resolve not-found (§4.1).
- **A per-key operational failure does not abort the batch.** The failing key is named on stderr and
  rc is 2 (§4.1); stdout still carries every other key.
- **Enumeration is TOML-layer-only.** A key supplied *only* by a `MACHINE_LOCAL_<KEY>` env override
  resolves under `get` but does not appear in a dump. Resolve it by name.

**Python consumers skip the subprocess entirely:** import `_machine_local` (§4a bootstrap-lookup
rules) and call `resolve_one(key, layers)` over `_build_resolution_layers(_registry_dir())`.

### 4.3 The reader's own cost — budget it in processes, not milliseconds

This reader sits on hot fleet-wide surfaces, so both entrypoints resolve their interpreter without
spawning one to ask:

- **POSIX (`bin/machine-local`).** The forwarder is itself Python: when the interpreter running it
  already satisfies the impl's `>=3.11` guard, it loads the impl **in-process** — one process for the
  whole invocation. The probe ladder (up to six `python -c` spawns) serves the case it was written
  for, a stripped `PATH` whose `python3` is macOS system Python 3.9, where the forwarder itself runs
  under <3.11 and the fast path declines. An explicit `MACHINE_LOCAL_PYTHON` outranks the fast path.
- **Windows (`bin/machine-local.cmd`).** `cmd.exe` cannot host the impl, so two processes is the
  floor. Its `where python.exe` tier — 306–555ms per call — resolves once into a one-line sidecar,
  `<settings-home>/bin/.python-bin`, shared with the POSIX forwarder so either entrypoint warms the
  other. A cached path that fails its existence check is replaced by a fresh probe, so a moved or
  uninstalled Python self-heals.

Neither cache is re-version-checked on read — that would reintroduce the spawn it exists to remove.
An interpreter downgraded below 3.11 in place lands on `_machine_local.py`'s own version guard (rc=2,
actionable), where the last-resort fallback already lands.

**`__PYTHON_BIN__` stays tier 1** and is worth baking at install time; the cache is what makes an
unbaked install cost one slow call rather than one per call.

## 4a. `CLAUDE_HOME` — canonical escape hatch for `~/.claude` path resolution

The machine-local registry resolves *values* with a documented precedence chain (§4). The companion question — *where does `~/.claude` itself live?* — has the same shape and is formalized here as cross-repo doctrine so peer plans (project-rag F11, example-game-repo, deep-research, future Python/TS/Rust consumers) adopt one convention instead of inventing N variants.

> **Fleet ruling (ratified).** This §4a convention — `CLAUDE_HOME` is a `$HOME` substitute, not a `.claude/` substitute — is THE fleet convention; there is no competing form. Every consumer resolving `~/.claude` / `~/.claude.json` aligns to it (example-game-repo's `resolve_claude_home.sh` treating `CLAUDE_HOME` as the `.claude` dir is the divergent side and aligns to §4a). See `cross-repo/inbox/2026-07-21-example-game-repo-em-dr072-claude-home-convention-ruling-and-doe-self-deviations.md` for the ruling; canon and code agree at `coordinator/bin/host-gpu-probe.py`'s own `CLAUDE_HOME` resolution. `.claude.json` sits directly under the `CLAUDE_HOME` root per the filesystem layout below.

**Filesystem layout — `.claude.json` and `.claude/` are siblings under `$HOME`, not nested.** Reads matter here:

```
$HOME/
  .claude.json        <-- Claude Code's config (a single JSON file)
  .claude/            <-- Claude Central directory (this wiki's subject)
    machine-local/
    plugins/
    bin/
```

`CLAUDE_HOME` is a **`$HOME` substitute**, not a `.claude/` substitute. Setting `CLAUDE_HOME=/tmp/sandbox` redirects `.claude.json` to `/tmp/sandbox/.claude.json` and the entire `.claude/` install to `/tmp/sandbox/.claude/`. This matches `plugins/project-rag/scripts/_claude_config.py`'s long-standing semantics; the coordinator-side resolver was authored to be coherent with it.

**Resolution order for the `$HOME` analog.** Any tool that reads or writes `~/.claude.json` or anything inside `~/.claude/` MUST resolve the base directory in this order, most-specific first:

```
1. CLAUDE_HOME   — $HOME substitute (test sandboxes, CI runners, alt installs)
2. HOME          — POSIX-canonical (Linux/macOS/git-bash/MSYS/WSL)
3. USERPROFILE   — Windows-canonical fallback (native cmd.exe / PowerShell without HOME)
4. Path.home()   — language-stdlib last resort (Python `pathlib.Path.home()`, Node `os.homedir()`, etc.)
5. exit 1        — refuse to guess; emit remediation pointing here
```

From the resolved `$HOME` analog, the downstream paths derive trivially: `<home>/.claude.json`, `<home>/.claude/`, `<home>/.claude/plugins/`. The machine-local registry itself is the one exception — it does NOT hang off this `$HOME` analog; it resolves via the independent settings-home ladder (§4e), whose canonical target is `<settings-home>/machine-local` (`~/.claude/machine-local` is only a transitional compat symlink to it).

**Why `CLAUDE_HOME` ranks above `HOME`.** Unlike `MACHINE_LOCAL_<KEY>` env vars (which rank *below* the registry because the registry is the deliberate audited source — §4), `CLAUDE_HOME` ranks *above* `HOME` because it answers a different question: not "what is this value" but "where does the entire Claude install live for this invocation". Test sandboxes, CI runners, scratch installs, and per-user-on-shared-machine setups all need to point the resolution at an alternate root without polluting the operator's real `$HOME`. There is no "registry of registries" to consult above it; `CLAUDE_HOME` *is* the deliberate audited override at this layer.

**Canonical resolver — `claude-home`.** Installed by `/coordinator:install` Phase 3 Step 3 alongside `machine-local`. Same shape: shell shim → Python module → Windows `.cmd`. Source-of-truth at the engine repo's `coordinator/lib/claude-home/` (migrated from the doctrine repo — load-bearing module: README + tests + artifacts co-located); install destination `<settings-home>/bin/` (§4e), the only place it is minted — no forwarder exists at `~/.claude/bin/`. The `lib/<module>/` location is deliberate — it signals "cross-repo contract surface, do not customize" rather than "template scaffolding the operator may modify." Use from any coordinator-installed environment:

```bash
# Resolve the $HOME analog (CLAUDE_HOME if set, else $HOME)
home=$(claude-home home)

# Resolve the ~/.claude.json path
config_path=$(claude-home path)

# Resolve the ~/.claude directory itself
claude_dir=$(claude-home dir)

# Resolve sub-locations directly (avoids dirname/basename gymnastics)
ml_dir=$(claude-home machine-local)   # DELEGATES to 'machine-local dir' (settings-home seam) — see §4e
plugins_dir=$(claude-home plugins)
```

**`claude-home machine-local` delegation note.** `claude-home machine-local` is a **working delegation alias** — it exec-forwards to the `machine-local dir` subcommand (settings-home seam, §4e) rather than returning `<claude-dir>/machine-local` directly. This keeps existing `claude-home machine-local` callers working through the compat window. Removal is gated on the 5 consumer confirmations, same as the phase-2 compat tail. `claude-home dir` continues to return the genuine `~/.claude` directory.

Python callers may import `_claude_home` from `<settings-home>/bin/` (§4e); the shell-out form is preferred, since a second `sys.path` insertion creates a dual-identity module copy (§8(a)).

**Generic JSON I/O surface.** `_claude_home.py` ships the two generic primitives any install script touching `~/.claude.json` needs: `read_config()` (BOM-tolerant, returns `{}` for absent files, enriches `JSONDecodeError` with the file path) and `write_config()` (atomic tempfile + `os.replace`, creates parent dir, cleans up tmp files on failure). Higher-level shape-specific helpers — e.g., "update a single `mcpServers` entry under global vs `projects.<root>.mcpServers`" — stay with their consumer; those carry policy decisions (key-collision rules, project-key normalization) that don't generalize.

**Cross-repo alignment — coordinator is canonical.** `claude-home` (path resolver) plus the JSON I/O primitives ship with `/coordinator:install`. Peer repos that inline a CLAUDE_HOME precedence chain (notably `plugins/project-rag/scripts/_claude_config.py`) should consume this surface and retire their local copies; the only thing that stays peer-side is the *shape-specific* layer (e.g., project-rag's `update_mcp_entry()`). Test coverage lives at the engine repo's `coordinator/lib/claude-home/tests/test_claude_home.py` plus `coordinator/tests/test_claude_home_contract.py` (stdlib-only `unittest`, no pytest dep).

**Out of scope.** `CLAUDE_HOME` resolves *where the directory lives*, not *what is inside it*. Values inside (sibling-repo roots, vendor SDK paths, etc.) continue to resolve through the machine-local registry chain (§4). The two chains are orthogonal and compose cleanly: `CLAUDE_HOME` feeds into the settings-home ladder (§4e) that selects which `<settings-home>/machine-local/registry.toml` the reader opens; the reader's own precedence chain then resolves keys within it.

**Bootstrap-lookup vs. contents-resolution — DO NOT conflate.** A peer repo importing the central `_claude_home.py` module hits two distinct $HOME-resolution surfaces with opposite precedence rules. The mistake is using `CLAUDE_HOME` for both; the failure mode is silent test-sandbox bypass of the central path.

| Surface | What it answers | Precedence |
|---|---|---|
| **Bootstrap lookup** | Where does `_claude_home.py` LIVE on disk? | `HOME` → `USERPROFILE` → `Path.home()`. **NOT `CLAUDE_HOME`.** |
| **Contents resolution** | What paths does the module's API return (`~/.claude.json`, `~/.claude/`, etc.)? | Full chain: `CLAUDE_HOME` → `HOME` → `USERPROFILE` → `Path.home()`. |

Why: `/coordinator:install` installs `_claude_home.py` at the operator's REAL `$HOME/.claude/bin/`, never at `CLAUDE_HOME/.claude/bin/`. A test setting `CLAUDE_HOME=/tmp/sandbox` to redirect contents resolution will find no module at `/tmp/sandbox/.claude/bin/`, the import fails, the peer falls back to its inlined copy, and the central path is never exercised under CI. The bug is invisible until production drift between the two copies surfaces.

Reference adoption shape: the engine repo's `coordinator/lib/claude-home/README.md § "Adopting from a peer repo"` (migrated from the doctrine repo) carries the canonical Python snippet for the bootstrap-lookup half. Peer repos retiring inlined `_claude_config.py`-shaped modules MUST use the real-`$HOME`-only chain for the bootstrap import and let the central module own the full-precedence chain for everything it returns.

## 4b. Env-var resolver idempotency — gate re-resolution on `[[ -z ]]`

**Env-var resolvers that derive a canonical path and export it MUST gate re-resolution on `[[ -z "${VAR:-}" ]]` to prevent double-resolution in child processes.**

When a resolver script runs (e.g. the settings-home `claude-machine-local.sh` shell resolver — §4e, the only place it is minted), it exports variables such as `$REPO_PROJECT_RAG` into the shell environment. A child process that sources the same script — or a grandchild that sources it again through a nested hook — will re-run the resolver against the same registry, potentially overwriting a `MACHINE_LOCAL_<KEY>` env override that a parent process deliberately set, or recomputing a path that was already correctly set. The guard pattern:

```bash
[[ -z "${REPO_PROJECT_RAG:-}" ]] && REPO_PROJECT_RAG=$(machine-local get repos.project_rag)
export REPO_PROJECT_RAG
```

applies to every exported variable the resolver emits. The `:-` default ensures an already-set empty string is treated as unset (intentional override to blank is a separate edge case). *Source: central-improvement-queue #76.*

## 4c. `repos.*` sibling-discovery ladder — SSOT pointer


The generic key-resolution order above (§4, rungs 1–7) governs ALL keys in the registry. For the specific question of *how a `repos.<slug>` value is discovered across machines*, a four-rung behavior ladder governs the resolution and is owned by project-rag as SSOT:

**SSOT:** project-rag's cross-machine path-resolution contract

**Naming ratification:** `REPO_<SLUG>` (equivalently `REPO_<REPO_ID>`, keyed to the `repos.<id>` registry keys) is the fleet's ratified env-override family. Its rung-1 primacy holds for both a genuinely operator-typed value and a value ambiently exported from the registry itself (e.g. `claude-machine-local.sh`'s `$REPO_<NAME>` exports — the Ergonomic-helpers section); §4 states the provenance-not-ambience discriminant and the historical named case (`claude-author-shim.sh.tmpl`). Legacy `*_ROOT`-shaped names (`CONTENT_ROOT`, `AGENT_KLABAUTER_ROOT`) remain readable indefinitely by their respective resolvers but are not part of this ratified family and are retired from documentation going forward.

The four rungs in summary: **(1)** an explicit, operator-typed `REPO_<SLUG>` env-var or CLI flag overrides everything (see the ratification note above — the discriminant is value provenance, not ambience: a registry-derived ambient export qualifies too, and only a non-registry-derived export sourced from a divergence-capable channel does not); **(2)** a tracked `search-roots.toml` lists OS-keyed parent directories and the scanner autodiscovers repos via `.claude-plugin/marketplace.json` identity markers — this is the primary rung for convention-installed repos (derive-not-store, no absolute paths stored); **(3)** a small tracked `path-exceptions.toml` maps OS-keyed slug → parent-path overrides for genuinely off-convention repos that cannot appear under any standard search-root; **(4)** `registry.local.toml`'s `repos.<slug>` key is the last-resort fallback for off-convention repos not discoverable under any search-root or path-exception (rung 2/3) — the documented, supported escape hatch named in the contract's remediation string. Do NOT re-specify the rung mechanics here — the SSOT contract is the authoritative source; a second copy would drift.

Coordinator retains ownership of: the key-namespace SCHEMA (what `repos.*` keys exist and mean), the generic key-resolution order (§4), the reader contract (§7), write-authority (§5a/§5b), and the helper surface (`machine-local` CLI, tri-language wrappers). The resolution-*behavior* axis (rung order, marker convention, fail-loud seam, `search-roots.toml` format) is project-rag-contract-governed.

## 4e. Settings Home — `~/.agent-coordinator-settings` and the Registry-Dir Seam


> **Durable machine-local state does not belong in `~/.claude`.** This settings-home
> seam is the mechanism for that rule: durable, per-machine coordinator state lives in settings-home, not the
> resettable/synced `~/.claude` tree. See also `coordinator-settings-home` and
> `docs/wiki/hook-best-practices/state-placement-law.md § Surfaces That Deliberately Stay in ~/.claude`.

The machine-local registry and coordinator durable substrate (`bin/` resolver family, `.coordinator-venv/`, `settings-manifest.md`) live in a **settings home** that is a deliberate sibling to `~/.claude` — clone-independent and immune to user edits of the `agent-coordinator` plugin clone. (`setup/` stays at `~/.claude/setup/` — intentionally NOT migrated by the one-time settings-home migration.) Full registry-dir precedence ladder (most-specific wins):

```
MACHINE_LOCAL_REGISTRY_DIR             (rung-1: direct registry-dir override; bypasses home
                                         resolution entirely — test isolation / explicit dir path;
                                         ~16 test files + 4 production readers depend on this)
  else COORDINATOR_SETTINGS_HOME/machine-local
                                        (rung-2: home root override; sandboxes/CI/XDG users)
  else ${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings/machine-local
```

**Settings home itself** (used for any sub-path other than the registry dir):

```
COORDINATOR_SETTINGS_HOME              (explicit home root override — document prominently)
  else ${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings
```

**`COORDINATOR_SETTINGS_HOME` is the sanctioned escape hatch** for operators who want XDG (`~/.config/...`) or other placement. `XDG_CONFIG_HOME` is intentionally NOT auto-honored — auto-XDG would break `CLAUDE_HOME`-based sandbox isolation and decouple the settings home from the sibling-to-`~/.claude` semantics.

**Linux/XDG users:** set `COORDINATOR_SETTINGS_HOME=~/.config/agent-coordinator` if you prefer XDG placement. Sandboxes and CI runners set `COORDINATOR_SETTINGS_HOME` to redirect the entire settings home to a temp dir (same mechanism as `CLAUDE_HOME` for `~/.claude`).

**`MACHINE_LOCAL_REGISTRY_DIR` is rung-1** — it bypasses home resolution entirely and targets the registry directory directly. It is NOT part of the key-resolution order (§4, rungs 1–7); it is a separate, earlier-resolving override at the *dir-location* level. This distinction matters for test isolation: ~16 test files and 4 production readers (`list-reverse-drift-cmds.py`, `check-plugin-drift.py`, the engine repo's `coordinator/lib/detect-hardware.sh`, the engine repo's `coordinator/bin/refresh-plugin-live-install.py`) set `MACHINE_LOCAL_REGISTRY_DIR` to a sandbox path to run against a test registry without touching the operator's real registry.

**Fail-loud on divergent-realpath-both-homes:** if both `~/.claude/machine-local` AND `<settings-home>/machine-local` exist and their `realpath` values differ, the seam fails loud with a remediation pointing at the (now-completed) one-time settings-home migration. A compat symlink at `~/.claude/machine-local` whose `realpath` equals `<settings-home>/machine-local` is NOT a second divergent home and does NOT trigger fail-loud.

**Seam is location-only.** `coordinator-settings-home` (shell) and `settings_home()` (Python, `_settings_home.py`) return the home path and stop — they do not read registry contents.

**`~/.claude` compat window (transitional, phase-2 gated).** During the transition from `~/.claude`-resident substrate, `~/.claude/machine-local` is a realpath-symlink to `<settings-home>/machine-local`. Consumers that read the old absolute path continue to resolve the relocated content unchanged. The symlink is removed only at the single phase-2 gated tail, once all 5 consumers confirm migration.
**`machine-local dir` subcommand.** Returns `<settings-home>/machine-local` as an absolute path — the sanctioned dir-resolution primitive for concern-file readers that need to construct a path to a specific concern file (e.g. `project_rag.local.toml`):

```bash
# Resolve the machine-local directory itself (not the registry.toml file — use 'path' for that):
ml_dir=$(machine-local dir)

# Construct a concern-file path without hardcoding ~/.claude/machine-local:
project_rag_toml=$(machine-local dir)/project_rag.local.toml
```

`machine-local path` continues to return the absolute path to `registry.toml` (the file, not the directory). `machine-local dir` is the NEW subcommand for directory-path resolution; it is the concrete primitive consumers need to migrate hardcoded `~/.claude/machine-local/…` dir reads.

**`<settings-home>/bin/<name>` composition is a stable consumer contract.** The `bin/` resolver family (`machine-local`, `_machine_local.py`, `claude-home`, `_claude_home.py`, and siblings) lives at `<settings-home>/bin/`. A consumer that needs the **absolute path to an impl** — rather than invoking the bare-name wrapper — may compose `<settings-home>/bin/<name>` by resolving `<settings-home>` via the ladder above and joining `bin/<name>`. This is a blessed surface: the `bin/` layout is stable across the compat window and after the phase-2 gated tail.

**Windows: resolve by path arithmetic, never by invoking the wrapper.** On Windows the bare-name `machine-local` entry is a `.cmd`/shebang wrapper that hits a `CreateProcess`-no-`PATHEXT` / shebang trap when invoked from hidden-window install children. Consumers with such sites (e.g. Example-game-repo's ~8 PS1 install sites) MUST NOT invoke the wrapper to bootstrap; instead resolve `<settings-home>` by **pure path arithmetic** in their own resolver (the ladder above — `MACHINE_LOCAL_REGISTRY_DIR` > `COORDINATOR_SETTINGS_HOME` > the `CLAUDE_HOME`-or-`HOME`-rooted `.agent-coordinator-settings` default). Once `<settings-home>` is resolved, compose its `bin/_machine_local.py` path, and invoke `python <that path> get <key>`. Arithmetic resolution executes no wrapper, so it dodges the trap entirely.

**Pin the composed path to the CLI; never read `registry.toml` to resolve it.** The arithmetic resolver is a *fallback that must not drift* from the canonical `coordinator-settings-home` CLI. Pin it with a parity/drift test comparing the arithmetic result against the CLI output, and resolve using arithmetic only — never open `registry.toml` to compute a path. This is the shape project-rag adopted for its impl-path sites. A `machine-local impl-path` wrapper subcommand would NOT solve the Windows problem — invoking it hits the same wrapper trap the `.py` pin exists to dodge; arithmetic composition of `<settings-home>/bin/<name>` is the seam.


## 4d. `.claude.json` `projects` map — EM last-resort repo-discovery hint (advisory)

To ask which repos exist on this machine, the curated `repos.*` namespace answers first. When it is thin, `~/.claude.json`'s `projects` map (path via `claude-home path`, §4a) is a hint to confirm — never a registry entry: it lists every cwd ever used (noise) and omits repos never opened as a cwd (gaps), and its schema is Anthropic-owned and undocumented.

## 5. Relationship to `plugin-extraction-and-distribution.md` and `cross-repo-citation-conventions.md`

These two wikis define the **port-time cleanup contract** for the coordinator install chain: when extracting a plugin or porting vendored code, sweep absolute paths and replace them with sibling-relative references (`../<sibling-repo>/<path>`). That contract is **unchanged by this wiki** — at port time, the consumer does not yet exist to be told about machine-local. Sibling-relative is the correct vocabulary for the extraction step.

What this wiki establishes is context for the **runtime `repos.<slug>` discovery order** for consumers that already exist. That order defers to the 4-rung ladder in §4c (SSOT: project-rag's cross-machine path-resolution contract). The blind `../<sibling-repo>/` walk is not a runtime rung — marker-autodiscovery (§4c rung 2) serves the "operator hasn't populated the registry" case instead, with no sibling-layout compliance required.

The four failure modes that motivated this change remain valid doctrine — and explain WHY the walk is not the runtime mechanism: (a) it dictates operator filesystem layout; (b) it cannot represent deterministic locations (vendor binaries on a specific drive); (c) it fails opaquely with no remediation hint; (d) it does not compose with triangular dependency graphs where moving any one vertex breaks every sibling-relative inside the moved repo.

Port-time cleanup uses sibling-relatives because that is still better than absolute paths leaking into shipped code. Runtime `repos.<slug>` discovery follows the §4c ladder. Cross-link: `docs/wiki/install-playbook-rationale/plugin-extraction-and-distribution.md § 11`, `docs/wiki/cross-repo-communication/cross-repo-citation-conventions.md § Sibling-layout convention`.

## 5a. Schema-Authorship vs. Value-Writing — Who Owns What

A recurring failure mode (observed across multiple EM sessions) is reading "the coordinator owns the registry" as "EMs other than the coordinator team should not write here," then sidecarring `~/.<tool>/config.toml` to avoid the perceived gate. That is the opposite of the design intent. Two distinct authorities are at play; conflating them is the bug:

- **Schema authorship** (coordinator-team responsibility). The shape of shared keys (`repos.*`, `install.*`, `plugin.mirrors.*`), the generic key-resolution order (§4), the reader contract (§7), and the helper surface (`machine-local`, `claude-machine-local.sh/ps1`, the Python module) are coordinator-governed because every consumer depends on them. Changing the reader contract, renaming a shared namespace, or adding a tracked baseline key requires coordinator-team coherence. **Exception — `repos.*` sibling-resolution-BEHAVIOR:** the rung order, marker-autodiscovery convention, and fail-loud seam for `repos.<slug>` discovery across machines are governed by project-rag's contract SSOT; see §4c. The coordinator's schema and helper surface implement that behavior contract — they do not set the policy.

- **Value writing** (anyone on the machine). Appending values under existing namespaces, opening a new tool-specific namespace (`mything.*`), or hand-editing per-machine paths in `registry.local.toml` does NOT require coordinator-team sign-off. The reader is schemaless by design — no per-key validation, no declaration step (§7). The registry's whole value proposition is being the convenient shared place that prevents per-tool sidecars from accreting; gatekeeping value-writes would defeat the substrate.

The library/service distinction is useful here: this is a **library**, not a **service**. The coordinator ships the schema and helpers; callers freely write values under the schema. Treating it service-shaped (writes mediated by the coordinator team) is the misread §5b exists to correct.

## 5b. Adding a Value or Namespace — The Cheap Path Is the Default

Four shapes, only one is heavyweight:

1. **Per-machine path that varies across your machines.** Append a key to `registry.local.toml`. No declaration step required. The reader is schemaless; declaring an empty placeholder in tracked `registry.toml` is *optional* and only useful if you want the key shape to be discoverable across machines via git. A data location outside any repo (render root, vendor checkout, build intermediates) is declared as a store, `stores.<name>` (§5c.7), not as a bare ad-hoc `*_root` key.
2. **New namespace cluster you own** (`mything.*`, `mytool.*`). Just use it. The `concerns` array (§6) gates *concern-file isolation* (whether `mything.*` reads from a separate `mything.toml`), not *namespace existence*. A new namespace under `registry.local.toml` needs zero registration.
3. **Sanctioned auto-writer** (your installer or daemon writes values, not just reads them). Heavier — §6's machine-generated-write-authority criterion applies, with single registered writer, declared sources, loud-fail on collision, and a `[provenance]` table. Worked example: project-rag's `wire` writes `[env]`/`[provenance]` to the **untracked** `project_rag.local.toml` — those values are machine-specific corpus paths, so by §9 they belong in the `.local` layer, not the tracked baseline. The tracked `project_rag.toml` carries only the operator-stable `[addons]` registration (enabled-flags, set by setup Phase 7D — not a per-machine path). This is the only path that warrants the heavier criteria; it is heavy because *unsupervised writers* need clobber-discipline, not because *humans/EMs adding values* do. **Concern-file provenance shape:** the `[provenance]` block lives at the concern-file root (not `[provenance.<concern>]`) because the concern name is already the file's namespace; provenance uses per-key sub-tables (e.g., `[provenance.install_root]`) to support multi-writer collision diagnosis when more than one automated writer contributes keys to the same concern file.
4. **Hand-edited cross-machine value** (same on every machine — schema version, a public URL). Append to `registry.toml`. It travels via git.

If you find yourself reading the wiki to figure out whether you "may" add a value — the answer is yes, cases 1, 2, and 4 are the default and need no authorization. Case 3 is the only one with criteria, and the criteria gate *automated writer patterns*, not human authorship.

**Writing a single concern key from the CLI — `machine-local set --concern`.** The bare `machine-local set <key> <value>` writer refuses namespaced keys (a `unreal.*` write is redirected to the concern file that owns the namespace). To set one concern key without hand-editing the TOML (which loses atomicity + provenance) or invoking a concern-owner's full seeder, use:

```bash
machine-local set --concern unreal unreal.samples_root /path/to/samples
```

It resolves `<name>.local.toml`, validates the key is under the `<name>.` namespace (rejecting cross-concern writes), does an atomic read-merge-write that preserves every other key/table, writes the key under the self-named `[<name>]` table (the form the reader's self-named-table elision expects — §4), and stamps `[provenance.<bare_key>]` (`written_by = 'machine-local'`, `source = 'cli:--concern'`). If `<name>` is not yet in the `concerns` array it writes anyway but emits a note that the value will not resolve via `get` until the concern is registered (§6). This is the general-purpose CLI counterpart to a concern-owner's bespoke seeder (e.g. the addon's `_seed_unreal_keys.py --set`), which remains valid as a seeder-local shortcut. Spec: cross-repo memo `2026-06-23-machine-local-concern-set-writer.md`.

## 5b.1. Removing a value — `machine-local unset`

```bash
machine-local unset <key> [--global] [--dry-run]
```

Removes a string-scalar key from ONE file — `registry.local.toml` by default, `registry.toml` with `--global`. Use it instead of hand-commenting a line: a hand-edit loses to any peer's concurrent `set`; `unset` shares `set`'s atomic write path.

**Target-file-scoped, not resolution-stack-scoped.** After unsetting from `registry.local.toml`, `machine-local has <key>` may still exit 0 because `registry.toml`, a concern layer, or the env layer still supplies it. Correct, not a bug.

**Exit codes** — §4.1's tri-state, not `set`'s 0/non-zero. Idempotent: two consecutive calls return `0` then `1`.

| rc | meaning |
|---|---|
| `0` | present, removed (or would be, under `--dry-run`) |
| `1` | already absent — clean no-op, no write, no stderr noise |
| `2` | operational failure: malformed target TOML, array-valued key (use `array-set`), non-string scalar, an unhandled shape (inline table, array-of-tables), round-trip failure, write failure, or `--concern` |

**Negative-specs.** An emptied `[table]` header is left in place (a generic sweep is unsafe; an empty table resolves to nothing) — `unset` prints a note instead. `--concern` is accepted then refused at runtime, so the operator gets a reason rather than "unrecognized arguments": leaf removal would strand `_cmd_set_concern`'s `[provenance.<key>]` table, so hand-edit `<NAME>.local.toml`. Unlike `set`, there is no concern-namespace guard — removing a stale concern-namespace key from a registry file is this verb's cleanup case.

## 5b.2. Key references — a value names another key's root

A value `${other.key}` or `${other.key}/rel/tail` names another key's root, so a moved repo changes one `repos.*` row. `get`, `require` and `dump` expand it on every OS; a cycle or an unset reference is rc 2 (§4.1). `repos.*` roots stay absolute.

**Refusal.** `set`, `array-set`, `array-append` and `set --concern` refuse a non-root value spelling a bare drive root or a path under a `repos.*` root, and print the form to store: `machine-local set <key> '${repos.<slug>}/<tail>'`. The PreToolUse hook `pretooluse-config-abs-path-guard.py` refuses the same in registry and `*.local.toml` writes. Tripwire: [`machine-local-refuses-absolute-paths-under-a-key-root`](../coordinator-tripwires/tripwire-registry/machine-local-refuses-absolute-paths-under-a-key-root.md).

## 5c.1. `repos.*` — Sibling-Repo Discovery, Not Publish Mirrors

> **Disambiguation.** "Working" here means *not a publish mirror* (see the
> contrast with `publish.mirrors.*` in §5c.2) — `repos.*` is the set of
> sibling repos scripts/agents may need to locate on this machine. It does
> **NOT** mean "works on the coordinator engine." That narrower, disjoint
> question — "does this repo build/develop the engine itself, such that it
> must run the live checkout instead of the published artifact?" — is
> answered by a separate namespace, `engine.working_repos.*` (§5c.3). A prior
> reading of this section's old title conflated the two and produced a design
> built on `repos.*` membership as the engine-working discriminant; see
> `docs/wiki/coordinator-tripwires/` for the incident and the numbers that
> refute it (19 `repos.*` keys on the reference machine, only 2 of which are
> engine-working).

The `repos.*` namespace serves **one purpose**: sibling-repo discovery for scripts and agents (§5) — i.e. it is not a publish-mirror namespace. Publish-target mirror paths live in the distinct `publish.mirrors.*` namespace (§5c.2): DEST roots for the publish tool's targets resolve via `publish-mirror:<key>` portable rows, which resolve via `machine-local get publish.mirrors.<key>.path` exclusively (see §5c.2). `repos.agent_coordinator` does not exist — the equivalent value lives at `publish.mirrors.agent_coordinator`.

The shared publish topology (which targets exist and what they publish) is committed to `setup/publish-targets.portable` and travels via git. Only the per-machine mirror DEST path stays in gitignored `registry.local.toml` — now under `[publish.mirrors.*]` tables. Provisioning a new machine:

```bash
machine-local set publish.mirrors.agent_coordinator.path   /abs/path/to/agent-coordinator
```

After that, the engine repo's `coordinator/bin/publish.py` reads the portable topology from `setup/publish-targets.portable` and resolves all DEST roots from the registry — zero hand-authored absolute rows.

**Bootstrap precondition.** The `machine-local set` remediation shown above (and emitted by the publish tool on an unset key) presupposes the `machine-local` CLI is on PATH and `machine-local/` already exists. On a truly fresh OSS install neither may hold — the failure mode is "command not found", not a registry miss. This is exactly why a legacy pre-machine-local fallback path is deliberately retained and not retired: it gives fresh-install operators a working path before the machine-local substrate is bootstrapped.

## 5c.2. `publish.mirrors.*` — Publish-Target Mirror Destinations

The `publish.mirrors.*` namespace holds outward-only OSS distribution destinations — repos the coordinator team *pushes to* and must *never* treat as source or working trees.

### Three-namespace taxonomy

| Class | Namespace | Purpose | How to resolve |
|---|---|---|---|
| Working repos (sibling-discovery sense — §5c.1) | `repos.*` | Sibling-repo roots used by scripts, agents, and tooling | `machine-local get repos.<name>` |
| Publish-target mirrors | `publish.mirrors.*` | OSS mirror DEST roots — outward push only, never working trees | `machine-local get publish.mirrors.<key>.path` |
| Engine working-repo discriminant (§5c.3) | `engine.working_repos.*` | The (much narrower) set of repos that work ON the coordinator engine and must resolve the live engine checkout, not the published engine | `machine-local get engine.working_repos.<slug>` |
| External workspaces (§5c.6) | `external_workspaces.*` | Directories of someone else's code, registered read-only — never peers, memo receivers or `$REPO_*` exports | `machine-local external-workspace <name-or-path>` |
| Data stores (§5c.7) | `stores.*` | Data locations outside any repo that matter (render roots, vendor checkouts, build intermediates) — owned, described, probed and relocatable; never peers or workspaces | `machine-local store <name-or-path>` |
| Cross-box storage roots (§5c.8) | `docs/fleet/storage-roots.toml` (tracked) | Roots visible from more than one box (a Machine-a drive, a NAS share, a release URL) — one tracked record, not a registry key | `machine-local locate <root>` |

**Why distinct namespaces, not a class attribute on `repos.*`?** Distinct namespaces make the publish→working-repo clobber guard structural: the engine repo's `coordinator/bin/publish.py` reads only the mirror namespace, so it can never accidentally resolve a working repo as a publish destination. The clobber risk is documented at `plugin-extraction-and-distribution.md:87` and `live-install-drift-audit.md:21`.

The read-side surface for this namespace is the SessionStart boot banner: `_engine_root.resolve_publish_mirror_roster()` reads every registered `publish.mirrors.*` entry, and `project-orientation.py::engine_resolution_banner()` announces each one unprompted, naming it explicitly as not a peer repo. This closes the read-side half of a mis-attribution the write-side guards (`bump_out_of_repo_tool_write`, `block_oss_mirror_memo_delivery`, and siblings) cannot reach on their own: those guards fire on a write, and an agent that reasons its way to never writing never reaches one.

### Schema shape

Each publish mirror is a nested TOML table split across tracked `registry.toml` (owner + same-on-every-machine values) and gitignored `registry.local.toml` (per-machine absolute path):

```toml
# registry.toml (TRACKED — declarations + shared values)
[publish.mirrors.agent_coordinator]
owner = "claude-central-em"

# registry.local.toml (GITIGNORED — per-machine absolute paths)
[publish.mirrors.agent_coordinator]
path = "/abs/path/to/agent-coordinator"
```

### `publish-mirror:` sigil in `setup/publish-targets.portable`

Portable rows use `publish-mirror:<key>` in field 3. The resolver (the engine repo's `coordinator/bin/publish-resolve-target.py`) routes that sigil exclusively through `machine-local get publish.mirrors.<key>.path` — no `repos.*` read occurs in that branch.

### Namespace-stability invariant (F6)

`publish` MUST remain a **registry namespace** (keys in `registry.toml` / `registry.local.toml`) and must NOT be promoted to a concern file. If `publish` is ever added to the `concerns` array, `_clean_registry` (`_machine_local.py:234-244`) will silently drop every `publish.mirrors.*` and `publish.targets` registry entry with no error. Any proposal to add a `publish.toml` concern file must be treated as a breaking change to this architecture and requires an explicit decision record.

### Distinct from `plugin.mirrors.*`

`plugin.mirrors.*` is the live-install source→live propagation namespace (example-game-repo-control, the `agent-coordinator` live-install key, etc.) — a separate concept entirely. Do not confuse the two:

| Namespace | Purpose | Reference |
|---|---|---|
| `plugin.mirrors.*` | Live-install drift tracking (source→live propagation mode + paths) | §12 |
| `publish.mirrors.*` | OSS publish-target DEST roots (outward push, never live-install) | this section |

### `$REPO_AGENT_COORDINATOR` / `$REPO_DEEP_RESEARCH_CLAUDE` env exports

The `claude-machine-local.sh` shell helper exports `$REPO_<NAME>` for every `repos.*` key. `repos.agent_coordinator` is not in `repos.*` (it is a publish DEST key, never a dev-tooling source path; no active consumers of that env export exist), so `$REPO_AGENT_COORDINATOR` is intentionally absent from the helper's export set. Where the publish DEST path is needed, use `machine-local get publish.mirrors.agent_coordinator.path` directly.

## 5c.3. `engine.working_repos.*` — Engine Working-Repo Discriminant

-> Relocated to [`lookup-vs-live-state.md`](lookup-vs-live-state.md).

## 5c.4. Role-key indirection — a value that names another registry key

-> Relocated to [`lookup-vs-live-state.md`](lookup-vs-live-state.md).

## 5c.6. `external_workspaces.*` — Someone Else's Code, Registered Read-Only

An external workspace is a directory of code the operator reads but does not own (first instance: a
read-only Perforce client of coworkers' source). It is findable by name and by path, and it is
never a peer: not a memo receiver, not a `$REPO_*` export, not enumerated as part of the fleet.
Tripwire: `AN-EXTERNAL-WORKSPACE-IS-NEVER-A-PEER-REPO`.

```toml
# registry.local.toml (GITIGNORED — per-machine; never registry.toml, never a concern file)
[external_workspaces.p4_example_stats_repo_slice]
path = "<absolute root>"       # required; per-machine
kind = "external-readonly"     # required; the only value
vcs = "p4"                     # optional: p4 | git | none
p4_client = "example-mac-slice" # optional; feeds the p4 no-submit identifiers
```

- **Fail closed.** An absent or unknown `kind` is read as `external-readonly`. An entry counts only
  when `path` is a non-empty existing directory.
- **Containment.** A path is inside a workspace when it equals the root or sits under `root + os.sep`
  after `os.path.normcase(os.path.realpath(os.path.abspath(p)))` on both sides.
- **Read verb.** `machine-local external-workspace <name-or-path>` prints
  `key<TAB>path<TAB>kind<TAB>vcs` and exits 0 for a registered key or a path equal to or under a
  registered root; 1 when not registered; 2 on operational failure (§4.1).
  `machine-local external-workspace --list` prints every entry.
- **Excluded by construction.** Every `repos.*` reader (memo resolution, `$REPO_*` exports via
  `dump --prefix repos`, peer enumeration) reads a different namespace and so never sees the
  workspace. Do not add a `kind` field to `repos.*` entries: each reader would have to learn a filter,
  and one miss makes the workspace a peer again.
- **Root namespace, not a concern.** The engine's merged registry read consults no concern layer, and
  a concern needs an install-time migration on every box; like `publish.mirrors.*`, this namespace
  stays in `registry.local.toml` (F6, §5c.2).
- **Registration is an operator act per box**, via `machine-local set external_workspaces.<key>.path <root>`.
  `machine-local set repos.<k>` refuses a path inside a registered workspace.
- **Never written by an agent.** Tool writes into a workspace are hard-denied for every caller with
  no cwd pass-through; git history writes and `p4 submit`/`shelve` are hard-denied. None has an override.

## 5c.7. `stores.*` — Data That Matters but Lives Outside Any Repo

A store is a filesystem location outside every repo that something depends on: a render root, a
vendor model checkout, a scraped-data folder, index build intermediates, a pin checkout. It is
findable by name and by path, owned by a repo, probed for existence, and re-pointed after a move.
It is data, never a peer and never someone else's code: not a `repos.*` key, not an
`external_workspaces.*` entry. Tripwire: `A-DATA-STORE-OUTSIDE-A-REPO-IS-FOUND-BY-NAME-NEVER-BY-DRIVE-SCAN`.

```toml
# registry.local.toml (GITIGNORED — per-machine; never a concern file, never under repos.*)
[stores.example_stats_repo_facepack]
path = "<absolute path>"             # the location. Exactly one of path / path_key.
# path_key = "likeness.render_root"  # OR: adopt an existing registry key; its readers keep working
owner = "example_stats_repo"                 # required: a repos.* key slug (the owning repo)
purpose = "EXAMPLE-STATS-REPO facepack renders"    # required: one line
dependents = ["<abs file>"]          # optional: files outside the registry that spell this path
```

- **Path XOR path_key.** `path` is the location. `path_key` adopts an existing registry key
  (`paths.*`, `vendor.*`, `likeness.*`, `project_rag_ue_addon.*_root`): the store resolves to that
  key's value and the key's readers keep working with no change. A `path_key` may not name a key under
  `repos.`, `external_workspaces.`, `publish.mirrors.` or `stores.`.
- **A vanished store is kept.** An entry whose path does not exist stays registered; the absence is
  the finding `--check` reports.
- **Read verb.** `machine-local store <name-or-path>` prints
  `name<TAB>path<TAB>owner<TAB>purpose` (tabs and newlines in `purpose` rendered as spaces) and exits 0
  for a registered name or a path equal to or under a store's root (deepest root wins); 1 when not
  registered; 2 on operational failure (§4.1). A resolved store whose path does not exist still exits 0
  and adds one stderr line naming it. `--list` prints every store.
- **Existence probe.** `machine-local store --check` prints one typed line per finding and exits 1,
  or exits 0 with no output when clean (2 on operational failure):
  `missing<TAB>name<TAB>path` (path empty, absent on disk, or `path_key` unresolvable);
  `orphan<TAB>name<TAB>owner` (owner absent, or `repos.<owner>` does not resolve);
  `incomplete<TAB>name<TAB>field` (no `purpose`, both or neither of `path`/`path_key`, or a barred
  `path_key` namespace); `dead-dependent<TAB>name<TAB>file` (a declared dependent file that no longer
  exists). An orphan is a store whose declared owner does not resolve; there is no drive scan for
  unregistered directories.
- **Write verb.** `machine-local relocate-store <name> <new-path> [--dry-run] [--allow-missing]`
  records a move the operator already made. It canonicalises `<new-path>` to absolute and refuses
  (exit 2) an unknown name, a `<new-path>` that does not exist unless `--allow-missing`, a `path_key`
  naming a concern-namespace key (the message names `set --concern`), and a `path_key` under
  `repos.`, `external_workspaces.`, `publish.mirrors.` or `stores.`. It writes through the `set` writer
  to `stores.<name>.path`, or, for a `path_key` store, to the key it names so that key's readers
  follow; the write lands in `registry.local.toml`, so a `path_key` defined only in `registry.toml` is
  shadowed locally, not edited. It then prints `stale-dependent<TAB>name<TAB>file` for each declared
  dependent still spelling the old location (as stored, `/`-separated, `\`-separated or `\\`-escaped)
  and exits 0. It never moves, copies or deletes data.
- **Relocate reports dependents; it never writes them.** A dependent is a file another owner
  maintains (a `wire`-aggregated concern file the next `wire` run clobbers, a sibling repo's own
  config). Relocating a location is a contract change owed a consumable signal to every dependent
  reader, discharged by routing the reader through an accessor that resolves the current location.
  The store name is that accessor; `path_key` lets existing readers follow with no change; each
  dependent still embedding a copy is named by `relocate-store` and `--check`, and its owner converts it to read the registry.
- **Adopt, do not migrate.** Existing ad-hoc path keys become findable and relocatable by naming them
  in `path_key`; they are not moved into `stores.*`, unset or renamed.
- **Root namespace, not a concern.** Like `publish.mirrors.*` and `external_workspaces.*`, this
  namespace stays in `registry.local.toml` (F6, §5c.2). Tracked `registry.toml` carries only the
  `[regeneratability]` entry `"stores"`.
- **Registration is an operator act per box**, via `machine-local set stores.<name>.path <root>`
  (plus `.owner` and `.purpose`; `machine-local array-set` for `dependents`).

## 5c.8. Cross-box storage roots — one tracked record, found with `locate`

-> Relocated to [`scratch-lifecycle.md`](scratch-lifecycle.md).

## 5c. Coordinator-owned Keys — Reference

-> Relocated to [`lookup-vs-live-state.md`](lookup-vs-live-state.md).

## 6. Concern-file Convention

Most values belong in the core `registry.toml`. A concern file (`unreal.toml`, `cuda.toml`) is warranted only when a surface meets at least one of:

- More than five keys for that namespace, OR
- Version-multiplexed values (e.g., Unreal 5.4, 5.5, 5.6 each with their own install root), OR
- **Machine-generated write authority** — the file is written by an automated process from declared sources (e.g., `cli.py wire` aggregating each installed addon's `CorpusBand.required_env` declarations), not hand-edited by the operator. Concern-file isolation here is doing different work from the count/version criteria: it separates machine-generated content from operator-edited config so the automated writer's clobber radius can never touch operator-set values, and so the file's `[provenance]` attribution stays co-located with the keys it describes. The criterion gates on the **writer pattern** (registered automated aggregator from declared sources), not on key count or addon presence — a hypothetical addon whose two keys are hand-edited by the operator still belongs in `registry.local.toml`. Worked example: project-rag's `wire` aggregator. Its machine-specific `[env]`/`[provenance]` output (written exclusively from each installed addon's declared sources; loud-fail on cross-addon key collision; `[provenance]` records addon→key attribution that the predecessor `wiring.env` lost) lands in the **untracked** `project_rag.local.toml` — per §9, the corpus paths differ per machine, so they belong in the `.local` layer. The tracked `project_rag.toml` carries only the operator-stable `[addons]` registration (setup Phase 7D). Hand-editing a `wire`-managed key would be silently clobbered on the next addon install — the operator's leverage is via the source declarations, not the concern file.

When a concern file is listed in `registry.toml`'s `concerns` array, that concern's namespace (`unreal.*`, `cuda.*`) is **resolved exclusively from the concern file**. Keys with that prefix in `registry.toml` are ignored and emit a warning — the concern file wins. Put `unreal.*` keys EITHER in the core registry OR in `unreal.toml`, never both. This is a read-resolution rule (avoids silent shadowing for operators), not an ownership/permission rule — see §5a for the schema-authorship-vs-value-writing distinction.

**Registered concern files — reference.**

| Concern name | Tracked baseline | Per-machine values file | Writer | Key namespace | Justification (§6 criterion met) |
|---|---|---|---|---|---|
| `unreal` | `unreal.toml` | `unreal.local.toml` | project-rag-ue-addon + example-game-repo installers (multi-writer) | `unreal.*` | Version-multiplexed values (5.3–5.7 install roots) + machine-generated write authority (multi-writer requires `[provenance]` stamping per §12) |
| `project_rag` | `project_rag.toml` | `project_rag.local.toml` | `cli.py wire` aggregator; `project_rag_scripts/lib/record_cli_path.py` (install-time) | `env.*` (machine corpus paths); `project_rag.python` (ratified: interpreter the host's editable install ran under; write-only mirror, no project-rag resolver reads it; out-of-repo tooling reads it via `machine-local get project_rag.python`) | Machine-generated write authority — single registered aggregator from declared addon sources; loud-fail on cross-addon key collision; `[provenance]` records addon→key attribution |
| `hardware` | `hardware.toml` | `hardware.local.toml` | `lib/detect-hardware.sh` (called by `lib/install-substrate.py` on install; single writer) | `hardware.*` | Machine-generated write authority — the install-time hardware audit writes `hardware.cores`, `hardware.ram_gb`, and optionally `hardware.gpu`/`hardware.vram_gb` from declared system sources; values differ per machine (not operator-editable); idempotent re-audit on re-run. |

**`hardware` concern — shape and lifecycle.** The concern follows the same two-file split as `unreal`:

- **Tracked `hardware.toml` schema baseline** — copy-if-not-exist at install time (same `install-substrate.py` logic as the `unreal.toml` baseline at lines 96-98). Contains the key declarations for the concern namespace; no machine-specific values. Travels via git so the key shape is discoverable across machines.
- **Gitignored `hardware.local.toml` machine values** — written (and upserted on re-run) by `lib/detect-hardware.sh` via `machine-local set --concern hardware hardware.cores <n>` etc. (the `--concern` writer from the machine-local-concern-set-writer plan). Values are regeneratability class `idempotent-regeneratable` (§13) — lost values are recovered by re-running `lib/install-substrate.py` or the OSS `setup/install.sh --setup-only`.
- **Concern registration** — `registry.toml`'s `concerns` array includes `"hardware"` so that `machine-local get hardware.*` resolves from `hardware.local.toml` rather than falling through to the core registry. The install-substrate.py migration step (AC10) performs a TOML-aware upsert to add `"hardware"` to the `concerns` array on existing installs where the entry is absent.
- **Doctor probe** — the hardware-absence probe registered in `bin/doctor-probes.toml` detects missing `hardware.cores`/`hardware.ram_gb` and emits population-aware remediation: "run coordinator:install Phase 3" for coordinator-install users; "re-run setup/install.sh" for OSS users. See `coordinator-doctor.md` for the probe narrative.

**Writing concern-namespace keys via the CLI — `machine-local set --concern`.** The bare `machine-local set <key> <value>` writer REFUSES concern-namespace keys (the concern file owns the namespace; a bare `set unreal.x` redirects to the concern owner). To set an individual concern scalar without hand-editing the TOML or running a concern owner's full seeder, use the explicit opt-in:

```bash
machine-local set --concern unreal unreal.samples_root /c/ExampleSampleProjectStarterGame
```

The writer resolves `<name>.local.toml`, validates the key is under the `<name>.` namespace (rejects cross-concern pollution; rejects mixed-case keys fail-loud), performs an atomic read-merge-write that preserves every co-writer key/table **with its scalar type intact** (the DR-CONTRACT-001 witness integer `unreal.emit_shape_version` round-trips as an int, not a string — see §12), and stamps `[provenance.<bare_key>]` with `written_by = machine-local`, `source = cli:--concern`. This is purely additive: bare `set` still refuses concern keys (the negative-spec is preserved; `--concern` is the explicit carve-out). A concern owner's own seeder (e.g. project-rag-ue-addon's `_seed_unreal_keys.py --set`) remains valid as a seeder-local shortcut. Spec: cross-repo memo `2026-06-23-machine-local-concern-set-writer.md`.

**Extension path (per the Director of Engineering review, F7).** Per-repo metadata (role, version, consumer-set) belongs in a new concern file (e.g., `repos_meta.toml`), not in a restructured flat `repos.*` namespace; the flat namespace is correct for the current consumer set (sibling-repo roots are strings, not structured objects). A directory that is not a peer repo at all belongs in `external_workspaces.*` (§5c.6), never as a `repos.*` entry carrying a kind. Add a concern file only when a metadata need is concrete.

**When the "wait for instance #3" rule applies vs. when it doesn't.** Per `docs/wiki/ceremony-calibration.md`, conventions wait for the third instance before being extracted into a shared abstraction — single instances of a pattern are routinely premature to generalize. The machine-local registry itself appears to break that rule (four EM reinventions surfaced in the triggering plan's §1.2). It does not, because the rule's exception is precisely the case it surfaced: the rule prevents premature abstraction when you have *one* instance and might invent a *second* speculatively; it does NOT prevent abstraction when you already have *N≥2* instances and one of them is in active wrong-shape arrangement because the abstraction never existed. The four-reinvention pattern + the wrong-shape `wiring.env`-style accumulation was the empirical signal; the rule held perfectly. Document this distinction when proposing similar substrate-gap-driven extractions.

**Concern loader — two operational notes.**

- **`schema` is a per-file meta-key, not a queryable value.** Every concern file carries `schema = 1` at its root to declare the file-format version. The reader's `_flatten_concern` helper intentionally skips this key — `machine-local get unreal.schema` (or `<any-concern>.schema`) always returns not-found, regardless of what is written in the file. This is by design, not a loader failure. Do not file bugs when `<concern>.schema` resolves not-found.

- **A missing concern emits a fail-loud warning (not silent not-found).** If a concern is listed in `registry.toml`'s `concerns=[...]` array but neither `<concern>.toml` nor `<concern>.local.toml` can be loaded (files absent, unreadable, or empty), the reader emits a stderr warning of the form `machine-local: warning: concern '<name>' is registered in concerns=[...] but neither '<name>.toml' nor '<name>.local.toml' could be loaded ... Refresh the install or remove it from concerns.` The concern's keys resolve not-found, but the misconfiguration is surfaced, not silent. This is the correct failure mode per coordinator doctrine: detect-then-fail-loud, never detect-then-silently-ignore.

## 7. Reader Contract — Intentionally Minimal

The reader (`machine-local`) returns string values. No nested types. No per-key schemas. No built-in validation beyond TOML parse and schema version check.

This is a deliberate choice: the substrate is a flat string-typed key/value store. If your consumer needs structured values (a list of targets, a typed enum), parse the string in your consumer. The reader stays small so every language and script environment can call it without ceremony.

The reader is **read-only**. It never writes, never caches to disk, never mutates the registry. Write authority belongs to the operator, always.

### Doctrine ruling — malformed input: isolate on read, still validate on write; the two are not substitutes

**Ruling: BOTH — reader isolation AND write-time round-trip validation — but they are not substitutes for each other, and isolation is the load-bearing half.**
**Fail soft on read, loud on write.** That one line is the governing shape for this whole seam.

- **A malformed concern file degrades only its own layer.** `machine-local` warns on stderr and drops that one file — every other concern, and every other layer of the resolution chain, still resolves. This is blast-radius containment, not validation: the reader is not being asked to *understand* the malformed file, only to *survive* it. Consistent with §7's minimal-reader contract above — the reader still does no per-key schema checking; it just does not let one bad file take down unrelated concerns.
- **A malformed `registry.toml` / `registry.local.toml` stays a hard failure.** These two files ARE the root namespace — there is no sibling layer to isolate against. A soft-failing registry read would silently answer every query from a partial registry, which is worse than refusing to answer at all. The asymmetry with concern-file isolation is deliberate: concern files have an unaffected sibling to fall back to; the root registry does not.
- **Write-time round-trip validation is the complement, and is explicitly the weaker half on its own.** It protects only against writers you control — the failure that motivated this ask came from a hand-edited concern file, which no writer-side check ever sees. Read-side isolation is what actually contains that failure mode; write-side validation is what keeps `machine-local set --concern` (§5b case 3, §6) from producing a bad file in the first place. Neither one covers the other's gap: write validation doesn't see a hand-edit made outside the CLI, and read isolation doesn't stop a bad write from happening — it only stops a bad *file* from taking down its neighbors once it exists.

**Implementation.** The isolation seam (a `_load_toml_isolated` helper distinguishing "malformed, drop this layer" from "absent, treat as empty" in the per-concern resolution loop) and the round-trip write validation (`_cmd_set_concern`'s reparse-and-compare check) both live in `coordinator/templates/bin/_machine_local.py`. See the concern-loader operational notes above (§6) for the existing "missing concern → fail-loud warning" behavior this isolation seam extends to the malformed case specifically.

*Corroboration:* the requesting memo independently reached the same conclusion — reader isolation as the higher-value half, write validation as a good-but-weaker complement — offered as input to this ruling, not its basis.

## Ergonomic helpers

Three thin wrappers over `machine-local` make the registry-correct shape shorter than the hardcoded literal (Python, shell, PowerShell). All shell out to the reader CLI — they do NOT import `_machine_local.py` directly (per §8(a) and `docs/wiki/skills-corpus/dual-identity-module-hazard.md`).

**Python** — `<settings-home>/bin/claude_machine_local.py` (§4e; nothing is minted at `~/.claude/bin/claude_machine_local.py`):

```python
from claude_machine_local import repos
config_path = repos.project_rag / "subdir/file.toml"
```

Missing keys raise `AttributeError` with a remediation message. Process-local memoization amortizes the ~50ms shell-out cost.

**Shell** — source once per session:

```sh
source <settings-home>/bin/claude-machine-local.sh
echo "$REPO_PROJECT_RAG/subdir/file.py"
```

(Minted only at `<settings-home>/bin/` — nothing is minted at `~/.claude/bin/claude-machine-local.sh`. See §4e.)

Exports `$REPO_<NAME>` for every declared `repos.*` key — prefix is singular `REPO_`, not `REPOS_`. Hyphens and dots in keys both normalize to underscores (`repos.project-rag` → `REPO_PROJECT_RAG`); identifiers that fail POSIX validation are skipped with a stderr warning.

> **Ratification.** `REPO_<REPO_ID>` is the fleet's canonical env-override family for `repos.*` keys. **This helper's ambient export is the sanctioned pattern, not a violation**: the value comes live from the registry ladder at source time, so it cannot diverge from what rung 1 exists to override, and §4b's `[[ -z ]]` guard still lets an operator-pre-set value win. §4 carries the provenance-not-ambience discriminant and the historical named case (`claude-author-shim.sh.tmpl`). Legacy `*_ROOT` names (`CONTENT_ROOT`, `AGENT_KLABAUTER_ROOT`) stay readable indefinitely as permanent alias-reads — no rename, no removal schedule — but are retired from documentation; new doctrine and resolvers cite `REPO_<REPO_ID>` only.

**PowerShell** — dot-source:

```powershell
. <settings-home>/bin/claude-machine-local.ps1
"$($env:REPO_PROJECT_RAG)/subdir/file.py"
```

(Minted only at `<settings-home>/bin/` — nothing is minted at `~/.claude/bin/claude-machine-local.ps1`. See §4e.)

Same contract; OS-detects between `machine-local.cmd` (Windows) and the bash wrapper elsewhere.

Templates at `coordinator/templates/bin/` are byte-identical mirrors of these — they publish to consumer projects via the engine repo's `coordinator/bin/publish.py` alongside the reader.

## 8. Anti-patterns

**(a) Importing the registry as a Python module by absolute path.** Do not do `importlib.util.spec_from_file_location("machine_local", "/path/to/_machine_local.py")` or equivalents. Python-importable resolvers reintroduce the dual-identity failure mode: importing the same `.py` file under two different module identities yields two copies in `sys.modules` with separate state. Read `docs/wiki/skills-corpus/dual-identity-module-hazard.md` before proposing a Python-importable `machine_local` package. The correct reader contract is shell-out: `machine-local get <key>`.

**(b) Writing to machine-local from an MCP server or daemon.** The writer is the operator, always — for `registry.toml`, `registry.local.toml`, and any concern file whose lifecycle is operator-edit. An MCP server or background daemon that writes to those files is acting outside its authority. The explicit carve-out is concern files that satisfy §6's machine-generated-write-authority criterion: those have a single registered writer (e.g., `cli.py wire`) that IS the authority for that file, declared sources, and well-defined clobber semantics. The anti-pattern is unauthorized writes to operator-edited config; sanctioned writes by a registered writer to its own concern file are §6 by construction. If your tool needs to persist runtime-discovered state and you do NOT have §6's writer-pattern shape, write it somewhere under the relevant plugin's data directory instead.

The `machine-local set --concern` CLI writer (§6) is NOT an exception to this rule — it is the operator's own hands at the CLI, the same authority that hand-edits the file, just atomic and provenance-stamping. The writer-is-the-operator invariant holds; an MCP server or daemon shelling out to `set --concern` to persist runtime state would still be the §8(b) anti-pattern (the operator is not in the loop).

**(c) Adding a value that varies per-project.** Per-project state (project root, project type, enabled plugins, skill overrides) belongs in the project's `.claude/` config, not in machine-local. Machine-local is scoped to the machine, not the project; a value that changes when you switch projects is not per-machine.

**(d) Adding a value that varies per-runtime-invocation.** Values that change with each tool invocation — current binding, active corpus, daemon PID — belong in live MCP introspection. See §2 and `docs/wiki/install-playbook-rationale/plugin-identity-and-health-sentinels.md`.

**(e) Adding a value that is universal across machines.** If the value is the same on every machine the operator runs (e.g., a fixed public URL, a schema version constant, a vendor SDK that always installs to the OS-canonical location), commit it to the relevant repo. Git-tracked durability is the right primitive; no operator action needed per machine.

**(f) Putting machine-specific path values in `registry.toml` instead of `registry.local.toml`.** `registry.toml` is git-tracked and travels with the `~/.claude` repo across machines. If you bake `repos.claude_unreal_holodeck = "<drive>:/dev/example-game-workbench-repo"` into `registry.toml`, that path is wrong on every other machine the operator uses. Machine-specific values go in `registry.local.toml`, which is gitignored. See §9 for the full split rationale and the Windows-and-Mac worked example. **This stays a documented convention, not a reader-enforced constraint — see §9's 2026-08-03 doctrine ruling before proposing read-time rejection.**

**(g) Hand-writing `coordinator.machine_slug` to make a machine-keyed ceremony "work."** Machine identity auto-resolves — `cs_compute_machine` falls back to the device's own name (e.g. hostname `Machine-a` → `COMPUTERNAME=MACHINE-A`) and gets it right unaided. A ceremony that reports a machine-identity mismatch is reporting truth, not a config gap: writing a slug into the registry to silence it makes the box permanently masquerade as a machine it is not, corrupting every future ceremony, log line, and attribution on that box. This is easy to reach for because a repo can legitimately carry another machine's history (e.g. work git-migrated off a now-degraded box) — a machine-keyed ceremony inspecting those old commits really will see a mismatch. The fix there is honest resolution of *why* the mismatch exists (dated/attributed history from a different machine), never a written slug pretending the current box is that machine. `coordinator.machine_slug` is either populated by what the machine calls itself, or left unset.

## 9. Tracked Baseline + `.local` Overrides — Why and When

`~/.claude/` is git-trackable, and operators are encouraged to treat it that way (established practice on the PM's machines; documented as a recommendation for OSS adopters in the coordinator setup material). The registry composes with that:

- `registry.toml` (and any `<concern>.toml`) is **tracked** — carries the shared baseline: key declarations, `schema = 1`, the `concerns` list, and values that hold across all of the operator's machines.
- `registry.local.toml` (and `<concern>.local.toml`) is **gitignored** — carries per-machine path values. These are the values that differ across the operator's machines.

This matches the `*.local.*` precedent already established at `~/.claude/`: the (now-removed) `the (now-removed) meta-repo local-doctrine file`, `coordinator.local.md`, `settings.local.json`. The `.local` convention is consistent throughout the install tree.

**Worked example — a Windows box and a Mac.** The operator runs from a Windows machine (repos under `<drive>:/...`) and a Mac on the go (repos under `~/<repos>/...`). One git-tracked `~/.claude` repo lives on both machines. `registry.toml` is identical on both — it declares `repos.project_rag`, `repos.dronesim`, etc. as keys, sets `schema = 1`, lists `concerns`. On the Windows machine, `registry.local.toml` contains:

```toml
"repos.project_rag" = "<drive>:/project-rag"    # illustrative per-machine value
"repos.dronesim"    = "<drive>:/dev/example-sim-repo"   # illustrative per-machine value

[publish.mirrors.agent_coordinator]
path = "<drive>:/agent-coordinator"    # illustrative per-machine value
```

On the Mac, `registry.local.toml` contains:

```toml
"repos.project_rag" = "~/<repos>/project-rag"

[publish.mirrors.agent_coordinator]
path = "~/<repos>/agent-coordinator"
```

Same keys, different machine-specific values, no manual reconciliation, no merge conflicts — `.local.toml` is gitignored on both ends so it never appears in the shared history. Single-machine operators ignore the `.local` layer entirely; it is opt-in by virtue of the file simply not existing unless the operator creates it. Note that publish mirror paths follow the same `.local.toml` convention but live under `[publish.mirrors.*]` nested tables (§5c.2) rather than flat `repos.*` keys.

### Doctrine ruling — relax: the tracked/`.local` split stays a documented convention, never a read-time rejection

**Ruling: RELAX.** §8(f)'s anti-pattern statement stands, but it does NOT become a reader-enforced constraint. The `machine-local` reader never rejects a machine-specific-shaped value it finds in tracked `registry.toml`; it just resolves it, per §4's ordinary precedence chain.

**Why hard enforcement buys no correctness.** A machine-specific path baked into `registry.toml` (§8(f)'s own worked example) is *wrong on other machines*, not *unreadable on this one*. The reader has no way to tell an operator-stable path (correctly tracked) from a machine-specific one (mis-tracked) — both are syntactically valid strings. Enforcing at read time would make the reader adjudicate a convention it structurally cannot evaluate, which also contradicts §7's minimal-reader contract: "no per-key schemas, no built-in validation beyond TOML parse and schema version check."

**Why it would actively break operators.** Hard rejection would fail mid-migration for any operator moving a value from tracked to `.local` (or vice versa, per §11's untracking sweep) — the exact operators the convention exists to help. A read-time hard failure punishes the migration path more than it deters the mistake it's meant to catch.

**The §6 worked example is the convention operating correctly, cited as the positive case.** Project-rag's `wire` aggregator writes machine-specific `[env]`/`[provenance]` to the **untracked** `project_rag.local.toml`, while the **tracked** `project_rag.toml` carries only the operator-stable `[addons]` registration (enabled-flags, not a per-machine path) — see §5b case 3 and §6. No reader enforcement was needed for this to work; the writer-side discipline (declared sources, single registered writer) already keeps the split correct.

**Sanctioned future shape, if enforcement ever lands: write-time, never read-time.** A **warning** at `machine-local set` when a machine-specific-shaped value targets the tracked file is the only sanctioned enforcement shape — narrow, advisory, and at the point where the operator can act on it. A read-time hard failure is out of scope permanently, not merely deferred; do not re-open this as an oversight in a later session.

*Corroboration:* the requesting memo's own leaning independently reached the same conclusion — offered as input to this ruling, not its basis. This answers the 2026-07-15 ask that went unaddressed for three weeks.

### 9a. Registry resolution reads `registry.local.toml` by VALUE, not `registry.toml` by EXISTENCE


**A rename/migration plan cannot infer the resolver's behavior from whether `registry.toml` (tracked) *exists*.** The resolver reads `registry.local.toml` **by value**: it opens the per-machine gitignored file and resolves whatever key/value pairs are actually present there, per the §4 precedence chain (rung 3, above the tracked baseline at rung 4). Existence of the tracked file is not the signal; the *content* of the local override is. A rename or re-key of a `repos.*`/`publish.mirrors.*` entry must edit `registry.local.toml`'s value directly (e.g. via `machine-local set`) — touching or recreating `registry.toml` alone does not re-point the resolved value on a machine that already has a local override set.

This is a **misdiagnosis-prevention note**, not a new resolution rule — §4's rungs and §9's tracked/`.local` split already describe the correct mechanics; this entry exists so a future rename/migration plan doesn't re-derive the wrong premise from scratch. The same workstream also surfaced two unrelated pre-existing coordinator-tooling bugs while re-keying the registry: a `walkGlob` crash on an undefined `globPattern`, fixed with a fail-loud guard at `queryRecords()`, and a stale test exercising the pre-migration `lessons.md` format instead of the target `state/lessons/*.yaml` — noted here for provenance only; neither changes machine-local's own contract.

## 10. When NOT to Use `.local`

`.local` is specifically for values that **differ across the operator's machines** — that is the discriminator. If a value is the same on every machine the operator runs, it belongs in `registry.toml` and inherits git-tracked durability for free. Misusing `.local` for stable cross-machine values loses the version-history benefit and forces manual synchronization.

Examples of values that should NOT go in `.local`:

- A vendor SDK that always installs to the OS-canonical location (e.g., `<drive>:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v12.4` when all machines run the same Windows CUDA version) — commit to `registry.toml`.
- A publish target URL that is the same on every machine — commit to `registry.toml`.
- A schema version or well-known constant — commit to the relevant repo, not the registry at all.

The test: *"If I cloned `~/.claude` to a second machine right now, would this value be wrong there?"* If yes, `.local.toml`. If no, `registry.toml`.

## 11. Per-project State Directories Under `~/.claude/` — Inventory

-> Relocated to [`scratch-lifecycle.md`](scratch-lifecycle.md).

## 12. `plugin.mirrors` — Plugin Live-Install Tracking

-> Relocated to [`host-resilience-and-bounded-spawn.md`](host-resilience-and-bounded-spawn.md).

## Verifying Registry Health

These are the coordinator-doctor.md §3 probes P-1 through P-4. Paste them in a shell for a quick sanity check; consult [`coordinator-doctor.md`](../install-playbook-rationale/coordinator-doctor.md) for the full structured diagnostic experience (including remediation steps for each failure mode).

```bash
# Quick verify (paste in shell):
test -d "$(machine-local dir)"                          # P-1 — settings-home machine-local exists
machine-local has schema                                # P-4 — reader works + schema declared
machine-local get repos.project_rag                     # P-3 — sample working-repo key resolves
```

**Settings-home path form:** `machine-local dir` resolves the current settings-home `machine-local/` directory (§4e). Probe by that form, never by a `~/.claude/bin/machine-local` absolute path — no installer path writes `~/.claude/bin/`, so on a fresh install that file does not exist and a probe pinned to it reports a broken registry that is in fact healthy.

Note: `repos.agent_coordinator` is not a `repos.*` key — the equivalent path lives at `publish.mirrors.agent_coordinator.path`. The sample probe above uses `repos.project_rag` as a stable working-repo key. See `coordinator-doctor.md` for the full probe narrative and current remediation steps.

Bare `machine-local …` invocation works on POSIX because a forwarder shim ships in the harness-injected coordinator bin for both `machine-local` and `claude-home` (the forwarders live in the engine repo's `coordinator/bin/`).
<!-- review: code-reviewer slice2-F3 — extended to name both resolvers; workstream shipped forwarders for machine-local AND claude-home -->

If any probe fails, coordinator-doctor.md §3 has the remediation steps.

## Untracking a machine-specific value from a shared tracked file — multi-consumer + co-writer sweep

-> Relocated to [`step-zero-emitter-contract.md`](step-zero-emitter-contract.md).

## 13. Regeneratability Classification

-> Relocated to [`wiring-env-source-of-truth.md`](wiring-env-source-of-truth.md).

## 14. New-machine landing sequence

-> Relocated to [`wiring-env-source-of-truth.md`](wiring-env-source-of-truth.md).

## Harvested lessons: CLI, reader, and path-leak guards

-> Relocated to [`wiring-env-source-of-truth.md`](wiring-env-source-of-truth.md).

## Related Wikis

- `docs/wiki/install-playbook-rationale/plugin-identity-and-health-sentinels.md` — companion doctrine; defines operator-set configuration and the decay-discipline boundary. Its § Scope is the joint anchor between that wiki and this one.
- `docs/wiki/skills-corpus/dual-identity-module-hazard.md` — why the reader contract is shell-out, not import.
- `docs/wiki/install-playbook-rationale/plugin-extraction-and-distribution.md` — port-time cleanup contract (§ 11); sibling-layout is unchanged for extraction, machine-local is the runtime preference.
- `docs/wiki/cross-repo-communication/cross-repo-citation-conventions.md` — sibling-layout convention and peerless-installs; `MACHINE_LOCAL_<KEY>` is the named successor to the ad-hoc per-repo env-var opt-in (e.g., `EXAMPLE_GAME_REPO_ROOT=`).
- `docs/wiki/cross-repo-communication/doe-altitude-and-shared-infra.md` — the PM-facilitated doctrine-repo consult methodology that produced the design plan for this registry.
- `docs/wiki/cross-repo-communication.md` — PM-relay reply-memo pattern used when the doctrine-repo reply memo (Task 6 of the design plan) was dispatched to the bilateral EMs.

## Field rules

- **A config mirror across languages is held by an execution-based conformance test** (each runtime's implementation executed, outputs compared), not by a 'mirrors X' docstring, which rots in the introducing commit.
