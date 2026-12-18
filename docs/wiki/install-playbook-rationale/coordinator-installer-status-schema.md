---
title: Coordinator installer — status report row schema
created: 2026-05-19
kind: wiki
spec_backlink_arch: "2026-05-19-coordinator-installer-redesign.md § D4 (lives in meta-repo docs/plans/; not bundled with the plugin)"
spec_backlink_impl: "2026-05-19-coordinator-installer-redesign-implementation.md § C4 (lives in meta-repo docs/plans/; not bundled with the plugin)"
---

# Coordinator installer — status report row schema

Purpose: document the stable producer-side contract for `/coordinator:install`'s status-report
table so that example-game-repo-callable wrappers (and any other consumer that parses the rendered
output) can pin against a known enumeration. Column names and value strings are
**append-only** across coordinator versions — see § Stability contract below.

---

## Column set

The status table has exactly two columns:

| Column header (literal) | Role |
|-------------------------|------|
| `Check` | Identifies the check by a short, stable identifier string (left column) |
| `Status` | Reports the result of that check using the value vocabulary below (right column) |

Consumers match rows with: `<identifier> .* <status-value>` (regex on the rendered Markdown
table line).

---

## Check identifiers

Every row that `/coordinator:install` currently emits, plus the three new rows introduced
by the installer redesign (marked **new**):

| Identifier | Display label in table | What it checks |
|---|---|---|
| `git_repo` | Git repository | Whether the current directory is inside a git repo (`git rev-parse --is-inside-work-tree`) |
| `agent_teams_env` | Agent Teams env var | Retired flag; the step reports it as not to be set |
| `scc` | Code stats (scc) | Whether the `scc` binary is on `$PATH` (optional capability) |
| `deep_research` | Deep research plugin | Whether the deep-research plugin is registered (optional capability) |
| `notebooklm` | NotebookLM (Pipeline D) | Whether the notebooklm MCP server is reachable (optional capability) |
| `global_claude_md_import` | Global CLAUDE.md import | Whether the project `CLAUDE.md` imports `~/.claude/CLAUDE.md` |
| `meta_repo_doctrine` | Meta-repo the (now-removed) meta-repo local-doctrine file | Whether `the (now-removed) meta-repo local-doctrine file` exists and is non-empty |
| `claude_git_tracking` | `~/.claude` git tracking | Whether `~/.claude` is a tracked git repo |
| `coordinator_local_md` | coordinator.local.md | Whether a `coordinator.local.md` exists in the project root |
| `percolation` | Percolation | Percolation target count and configuration state (`n/a` if not a percolation source) |
| `project_scaffolding` | Project scaffolding | Directive to run `/repo-setup` — always a fixed prose value, not a computed status |
| `operator_identity` | Operator identity | **new** — Whether `~/.claude/coordinator-identity.yaml` exists with a parseable `version: 1` + `operator_name` field |
| `non_interactive_contract` | Non-interactive contract | **new** — Under `--non-interactive`, each prompt site's annotation (`skip-with-note` / `default-with-warning` / `fail-loud`); surfaces which defaults were applied |
| `render_template_helper` | Render-template helper | **new** — Whether `render-template.py` is present and executable in the coordinator plugin directory |
| `persona_customization` | Persona customization | Whether persona names were customized or kept at defaults under this run |
| `coordinator_whoami` | `coordinator_whoami` package | **Retired** — the `coordinator_whoami` package does not exist. This identifier is preserved per the append-only stability contract; no installer path emits it. |
| `brew_present` | Homebrew presence (macOS) | **macOS only** — Whether Homebrew is installed at `/opt/homebrew/bin/brew` (Apple Silicon) or `/usr/local/bin/brew` (Intel). Pure read; no `--check-only` divergence. Values: `ready` / `failed (Homebrew not installed)`. |
| `brew_bash_installed` | brew bash ≥ 4.3 (macOS) | **macOS only** — Whether a brew-managed bash ≥ 4.3 is present. Values: `ready (<version> at <path>)` / `failed (declined)` / `failed (brew install bash error: <stderr tail>)` / `would write (offer-B)` (last variant under `--check-only`). |
| `shellenv_block` | Login-shell shellenv block (macOS) | **macOS only** — Whether the marker-guarded brew shellenv block is present and active in the user's login rc. Values: `ready (already present in <rc-path>)` / `ready (appended to <rc-path>)` / `ready (sentinel present — eval status unprobed in check-only mode)` / `failed (declined)` / `failed (rc not writable: <rc-path>)` / `failed (rc parent dir not writable: <dir>)` / `failed (append failed mid-write — inspect <rc-path> for partial sentinel)` / `failed (append succeeded but sentinel absent — inspect <rc-path>)` / `failed (sentinel present, eval not active — inspect <rc-path>)` / `would write (offer-C, target: <rc-path>)` (last variant under `--check-only`). |
| `bash_version` | Bash version (PATH-resolved) | Whether the PATH-resolved bash meets the ≥ 4.3 floor required by coordinator scripts. Values: `ready (<version> at <path>)` / `failed (no bash on PATH)` / `failed (<version> below 4.3 nameref floor)` / `failed (<version> — bash ≥ 4.3 required)`. |

**Total: 20 rows** (11 pre-redesign + 3 new + 1 persona-customization row + 1 retired, unemitted coordinator_whoami row + 3 brew bash / shellenv rows + 1 bash_version row).

---

## Status value vocabulary

The `Status` column uses only values from this enumeration. Any value not in this list is a
bug in the producer.

| Value | Semantics |
|---|---|
| `ready` | The check passed — the component is present, configured, and functional. |
| `rebuilt` | The coordinator venv was absent or broken; `coordinator_core.install.ensure_venv` rebuilt it and the component is now functional. Its sole emitter is the `coordinator_whoami` row (§ Check identifiers), which is retired and unemitted; the value is preserved in this vocabulary per the append-only stability contract. This is a successful outcome (not a failure) — the component is healthy after the rebuild. |
| `missing` | The check failed because an expected file, binary, or configuration item does not exist. |
| `not_configured` | The component exists but is incomplete or has no usable configuration (e.g. env var present but empty, file exists but required fields absent). |
| `not_a_repo` | Specific to `git_repo`: the current directory is not inside any git repository. |
| `skipped (non-interactive default)` | Under `--non-interactive`, a prompt site with a `default-with-warning` annotation was reached; the documented default was applied without prompting. The value is the literal string `skipped (non-interactive default)`, including the parenthetical. |
| `failed` | The check ran but produced an error (e.g. a command exited non-zero for an unexpected reason, or a file was unparseable). |
| `not_applicable` | The check does not apply to this installation context (e.g. `percolation` on a repo that is not a percolation source). |
| `would write` | Under `--check-only`, indicates what would be created without the flag. Used for `operator_identity`, `meta_repo_doctrine`, and similar rows that write files. Not emitted in normal (mutating) mode. |
| `not_invoked` | For `non_interactive_contract`: the `--non-interactive` flag was not passed; the row is informational (no prompt-fallback behavior occurred). |
| `applied (skipped: N, defaulted: M, failed: 0)` | For `non_interactive_contract`: the `--non-interactive` flag was active; the parenthetical is a per-site outcome summary — `skipped` is the count of `skip-with-note` callsites, `defaulted` is the count of `default-with-warning` callsites, `failed` is the count of `fail-loud` callsites that fired. |

---

## Stability contract

The schema above is **append-only** across coordinator versions:

- **Adding a new identifier row is allowed** at any time without a version bump. Consumers that
  don't know the new identifier simply won't match it — acceptable degradation.
- **Renaming an existing identifier is a breaking change.** Old consumers will stop matching
  the renamed row. Requires a coordinator major version bump and a migration note.
- **Removing an existing identifier is a breaking change** by the same logic.
- **Adding a new Status value is allowed** without a version bump; consumers that pin against
  only the documented subset are unaffected.
- **Renaming or removing an existing Status value is a breaking change.** Any consumer pinning
  that value will silently misfire. Requires a version bump.

The coordinator plugin does not currently carry a formal semver contract, but the convention is:
breaking schema changes increment the first component of the plugin version in `package.json`
(or equivalent manifest). Non-breaking additions are patch-level.

---

## Consumer guidance

Example-game-repo wrappers (`scripts/example_game_repo_setup.sh`, `scripts/example_game_repo_setup.ps1`) and any other
caller that parses the status table should:

1. **Match by identifier + value:** use a regex of the form `\|\s*<identifier>\s*\|.*\|\s*<status-value>\s*\|`
   (or an equivalent grep on the rendered output line).
2. **Pin only against documented values.** Any value not in the vocabulary above is unstable
   and may change without notice. If you observe an undocumented value, file a bug against
   this wiki.
3. **Treat unknown identifiers as informational.** A row your parser doesn't recognise is a
   new check added after your consumer was written — log it, don't error.
4. **`skipped (non-interactive default)` is a compound token.** Match it as a literal string
   (including the parenthetical) rather than splitting on whitespace.
5. **`not_applicable` is not a failure.** Do not gate install success on a `ready` value for
   optional checks (`scc`, `deep_research`, `notebooklm`, `percolation`).
6. **`applied (skipped: N, defaulted: M, failed: 0)` is a compound token for `non_interactive_contract`.**
   Match it with a regex that tolerates varying numeric values, e.g. `applied \(skipped: \d+, defaulted: \d+, failed: \d+\)`.
   A `failed` count greater than 0 indicates at least one `fail-loud` callsite fired — treat this as an install error.
   Analogous to the `skipped (non-interactive default)` guidance in item 4: match the whole parenthetical as a unit.

---

## Provenance

- Architecture decision: `2026-05-19-coordinator-installer-redesign.md` under `docs/plans/` § D4 (per-callsite annotation contract; `--non-interactive` controls only `AskUserQuestion` fallback; `--check-only` is a strict superset)
- Producer code: `commands/install.md` § 4. Status Report

---

## chain-preinstall phase — sanctioned pre-restart full-install seam


> Minted at the DAG root (agent-coordinator). This section
> is the canonical vocabulary every leg in the install chain honors; the section name is the
> cross-repo-converged phase name.

### Phase name and rationale

`chain-preinstall` is minted top-down at the DAG root, mirroring the same pattern as
`seed-install-spinoff` — a cross-repo-converged phase name every leg honors to avoid
bottom-up variant drift. The installer for each repo in the chain invokes its own setup
script with `--phase chain-preinstall` to perform synchronous script-level install work
**before** the single MCP/skill-registration restart that transitions to the durable
coordinator session.

### Valid-when consent predicate

`--phase chain-preinstall` is **valid-when** a non-empty chain-walk consent token
(`$COORDINATOR_CHAIN_PREINSTALL_CONSENT`, minted by the operator-run install skill at the pre-restart
question and propagated through the chain walk) is present in the environment — i.e. inside
a consented chain walk, not a bare agent-direct invocation.

**Three auth layers** govern agent-mode invocation of any setup script. Downstream
implementors must not conflate them:

1. **Repo-scoped run-mode env var** (`EXAMPLE_GAME_REPO_RUN_MODE=agent` / `COORDINATOR_RUN_MODE=agent`
   — see § Dual-mode script UX Step (a)) — detected at the top of the script to distinguish
   agent context from human-interactive context.
2. **Override-flag pair** (`override_flags.skip_dep_check` + `override_flags.accept_hallucination_risk`,
   per the upstream manifest, see § Walker composition) — the explicit acknowledgment that the
   agent accepts missing-dep risk.
3. **`$COORDINATOR_CHAIN_PREINSTALL_CONSENT` consent token** — introduced **alongside**, not instead of,
   layers (1) and (2). This token is the redirect guard specific to consented chain walks:
   its non-empty presence proves the operator-run install skill set it during this chain walk.
   It is a redirect guard at the **same trust altitude** as the override-flag pair, NOT a
   capability token and NOT validated against the live session — presence is the only check.

**Token source.** The token carries the chain-walk session id — the same UUID the visited-set
protocol already propagates as `$SESSION_ID` (→ § Visited-set protocol; template substitution
variable `$SESSION_ID` at the constructed-prompt template). Token value equals `$SESSION_ID`;
a distinct value buys nothing while presence is the only check.

**Token honesty and freshness.** The install skill MUST mint `$COORDINATOR_CHAIN_PREINSTALL_CONSENT`
fresh at top-level walk start and MUST NOT inherit a value already present in the environment
(overwrite or fail-loud, never trust an inherited value). This mirrors the visited-set
stale-cleanup lifecycle (→ § Visited-set protocol → Lifecycle / Stale-cleanup): a
leaked or stale consent token from a prior session is not a valid grant for a new walk.

**Orthogonality.** The consent token and the override-flag pair are orthogonal: the override
pair means "I accept missing deps"; the consent token means "the operator authorized this
chain walk." A consented chain walk passes both.

### Three invariants

**i. INSTALL ≠ INDEX.** `chain-preinstall` performs synchronous capability install only
(fetch, wire, validate — the "Install" sub-step in the install/provision/orient axis).
It MUST NOT trigger slow provisioning (e.g. project-rag's ~1-hour index build); provisioning
stays background post-restart. → § Provision sub-axis.

**ii. Consent satisfied once, up front.** The valid-when predicate above. The seam coexists
with exit 92 by being chain-context-gated (via `$COORDINATOR_CHAIN_PREINSTALL_CONSENT`), not a blanket
bypass. See § Phase-level gate / exit-92 interaction below.

**iii. Durable tracking preserved.** A heavy-install leg's `chain-preinstall` WRITES its
install-status receipt — it is a real install. Therefore `chain-preinstall` is
**stateful-by-contract** and is **NOT** in the read-only carve-out table (→ § Dual-mode
script UX → Read-only flag carve-out). Contrast `seed-install-spinoff`, which is read-only
by contract and is in the carve-out. A no-op leg (coordinator/DR) simply has nothing to
write and exits 0 harmlessly — it does not earn a per-leg carve-out exception; see
§ Carve-out resolution below.

### Phase-level gate / exit-92 interaction

**ANY leg honoring `--phase chain-preinstall`** — no-op or heavy — MUST route past the
read-only carve-out to the agent-direct/token gate:

- **In agent-mode WITHOUT `$COORDINATOR_CHAIN_PREINSTALL_CONSENT`** (and without the override pair) →
  the agent-direct guard fires (exit 92-equivalent), **NOT** silent-proceed. This gate is
  uniform across all legs (phase-level) — a no-op leg gates identically with an empty body
  after the gate.
- **Token present** (non-empty `$COORDINATOR_CHAIN_PREINSTALL_CONSENT`), **or override-flag pair present,
  or non-agent mode** → run the body → exit 0.

This is the sentence that prevents a downstream implementor from accidentally building a
blanket bypass. A no-op body (coordinator/DR) still routes through the gate; it simply
executes nothing after passing. (→ § Walker composition `:286-288` for agent-mode invocation
composition rules.)

The gate is **phase-level**, not body-level. The no-op legs exit 0 after the gate in the
same way a heavy body would — but both route through the gate first.

### Carve-out resolution

`chain-preinstall` is stateful-by-contract and is **NOT** in the read-only carve-out (→
§ Dual-mode script UX → Read-only flag carve-out `--phase <name>` row). The authority text
governing carve-out membership is stated there: carve-out membership is determined by the
phase's contract-level statefulness declaration, NOT by per-leg body behavior. A phase
declared stateful-by-contract (e.g. chain-preinstall) is never in the carve-out, even at
legs whose bodies happen to write nothing (coordinator/DR no-ops). Otherwise the same phase
would carry different guard behavior per-leg — a detect-then-silently-diverge footgun.

Scripts MUST NOT list `chain-preinstall` in the read-only flag allowlist comment block
alongside `seed-install-spinoff`. The allowlist comment must remain honest about what is
and is not read-only.

### Negative-spec

**chain-preinstall MUST NOT itself dispatch subagents or recurse the dep chain** — recursion
is the walker's job, already completed before any chain-preinstall fires. Each leg's
`chain-preinstall` is a flat synchronous shell operation.

On non-zero exit, a heavy-install `chain-preinstall` surfaces an **actionable-stop** exit
code and **halts the chain** — never an interactive pre-restart repair loop. The chain-walker
classifies the non-zero exit the same way it classifies exit 11/12 (→ § Exit-code handling):
surface remediation, halt the walk.

### Downstream-repo guidance

This subsection is the "teach the other side in a wiki" half of the `chain-preinstall`
contract (per `coordinator/docs/wiki/cross-repo-communication.md` § When lifting a cross-repo primitive). A
heavy-install leg implements `chain-preinstall` as follows:

1. **Gate on token** (per § Phase-level gate / exit-92 interaction): check
   `$COORDINATOR_CHAIN_PREINSTALL_CONSENT` (or the override pair) in agent mode before doing anything
   else; exit 92 if absent and in agent mode.
2. **Run script-install**: execute the synchronous install body (fetch, wire, validate).
3. **Write install-status receipt**: record the install outcome in the repo's install-status
   ledger (→ § JSON Schema for install-status.json).
4. **MUST NOT trigger provision**: slow work (indexes, corpus builds, long compiles) stays
   background post-restart (→ § Provision sub-axis).

**Three implementor obligations for a heavy-install `chain-preinstall` body:**

1. **Fully non-interactive.** Consume the consent token in lieu of any interactive prompt.
   Never block on stdin — the chain-walk context has no TTY at the preinstall stage. The
   consent token IS the operator's authorization; do not re-prompt.
2. **Bounded synchronous output.** Long compiler/index streams belong to background provision,
   not the synchronous pre-restart body. INSTALL ≠ INDEX applied to OUTPUT, not just timing —
   project-rag specifically: the ~1-hour index stream stays background; the preinstall body
   must complete with bounded output before the chain advances.
3. **Fail-fast with an actionable-stop exit code.** Never an interactive repair loop. On
   failure, emit a one-line remediation and exit non-zero so the chain-walker can halt and
   surface the stop (→ § Exit-code handling).

**coordinator is a no-op.** Coordinator is the DAG root with no Python/binary install phases
(deep-research is folded into the coordinator plugin bundle — not a separate leg — and carries no
`chain-preinstall` of its own; see § the deep-research callout above). Coordinator's leg implements
`chain-preinstall` as a gate + explanatory no-op body + exit 0.

### Contract-version note

The contract-version table (→ § Versioning) is untouched by this phase. Minting a `--phase`
value is additive script behavior with no schema surface — `chain-preinstall` appears in no
manifest JSON and in no schema `$defs`. No reader-widen-first sequencing is required and no
version bump is needed.

---

## Runtime vs. test-time validation

**Runtime** (Phase 0 manifest read in the standalone script): uses stdlib Python `json` module only. Validates structure shape minimally — presence of required top-level fields. No `jsonschema` import at runtime; `jsonschema` is NOT a runtime dependency.

**Test-time** (each conforming repo's `test_agent_install_contract.py` or equivalent): uses `jsonschema` to validate that repo's `agent-install-manifest.json` against its `agent-install-manifest.schema.json`. The `jsonschema` library is acceptable as a test-only dependency. The contract test also verifies that this doc's referenced semantics match the schema file's actual constraints (versions accepted, required fields, additive-only property changes between v1 and v2).

### JSON Schema for install-status.json

Each conforming repo's install-status ledger (e.g. `<settings-home>/example-game-repo/install-status.json` in example-game-repo; see § Visited-set protocol for the `<settings-home>` definition) is validated at read time by any consumer that imports it (doctor probes, recovery scripts). The validation uses JSON Schema Draft 2020-12.

**Strict unknown-property rejection.** Consumers MUST reject install-status.json objects with unknown top-level or phase-level properties loudly (raise / exit non-zero with a schema-violation message) rather than silently ignoring them. Silent-skip on unknown shapes masks schema drift across repo versions.

**Schema location:** Each repo stores its install-status schema at `docs/install/install-status.schema.json`. The repo's contract test verifies that the schema `$id` matches the file path; divergence fails CI.

**Draft 2020-12 gotcha — sibling_dir_exists then-block:** JSON Schema Draft 2020-12 has a known behavior difference from Draft 07 in `if`/`then`/`else` evaluation when `additionalProperties` is in the then-block. Verify schema behavior against the 2020-12 spec if extending the schema with conditional branches.

---

## v2 → v3 migration playbook


For consumers and upstreams adopting v3, the per-repo mechanical steps are:

1. **Reader-widen** (per repo, one commit): change the manifest reader's version check from `version in {1, 2}` to `version in {1, 2, 3}` (both the `.sh` and `.ps1` readers — the PowerShell sibling is a separate edit site).
2. **Schema mirror** (per repo bumping its OWN manifest): widen the `agent_install_contract_version` enum in `agent-install-manifest.schema.json` from `[1, 2]` to `[1, 2, 3]`. Add the optional `system_prerequisites` array to `properties` (already defined in coordinator's schema). Preserve `additionalProperties: false`. (A repo that only *reads* coordinator's v3 but does not bump its own manifest widens only its reader, not its schema enum.)
3. **Manifest bump** (per repo bumping its OWN contract): flip the literal `agent_install_contract_version: 2` to `3`. Populate `system_prerequisites` with the ENV-PREREQ-PROBE entries for that repo's machine-level requirements.
4. **Walker/contract-test update** (per repo): update the contract test to assert a v3 manifest validates; assert `system_prerequisites` is optional + forward-compatible (a v2-shaped manifest with no `system_prerequisites` still passes under the v3 schema).

**Sequencing — two valid strategies for closing the deployment-skew window.** The hazard is a v3 manifest meeting a `{1,2}`-only reader (a consumer's chain-walk breaks). There are two doctrine-valid ways to avoid it:

- **Reader-widen-first (the default / OSS posture).** Widen every consumer's reader to `{1,2,3}` and confirm green, THEN flip the producer literal, in lockstep. This is the correct posture when the repos are independently controlled / released — no single operator can guarantee a synchronized cutover. See §Reader-widen-first sequencing. **This remains the documented default and applies to any future v3→v4 bump.**
- **Simultaneous-merge cutover.** When one operator controls every repo in the chain, widening all consumer readers AND flipping the producer literal in a single PM-coordinated merge wave closes the skew window structurally — no intermediate state ever ships where a vN manifest meets an `{1,2,...,N-1}`-only reader, because nothing is on `main` until everything is. **This strategy is only safe under single-operator control of the full chain; it is not a substitute for reader-widen-first in the OSS distribution, where consumers upgrade independently.**

---

## Historical migration note

This contract's ecosystem-wide canonical home is `agent-coordinator` (the chain root), migrated
from its original `example-game-workbench-repo` (chain leaf) home, bilaterally co-developed with
`project-rag-ue-addon`.

- This file in the upstream doctrine repo (`coordinator/docs/wiki/install-playbook-rationale/agent-install-contract.md`) is the single canonical source; `~/.claude/plugins/agent-coordinator/coordinator/docs/wiki/install-playbook-rationale/agent-install-contract.md` is its published mirror (propagated outward via the engine repo's `coordinator/bin/publish.py` to consumer projects).
- `example-game-workbench-repo/docs/wiki/install-playbook-rationale/agent-install-contract.md` becomes a one-line pointer redirect to this file.
- `project-rag-ue-addon` and other consumers (`project-rag`, `deep-research-claude`) cite this file rather than mirroring it.
- Per-repo `docs/install/agent-install-manifest.schema.json` files **stay in each repo** — the schema is the per-repo implementation of this contract; this doc is the contract spec. Moving schemas would change every `$id` URL and is deferred until a third consumer makes the duplication pressure obvious (current state: example-game-repo + addon are the only two repos with schemas).
- Doctrine for cross-repo doc moves of this shape: `coordinator/docs/wiki/cross-repo-communication.md` in the upstream doctrine repo § Doctrine seeding vs. code/install-surface change.

---

## DirectDep fields (schema v2)

**`override_flags`** (upstream-authored, array of strings): CLI flags the upstream's install
script requires to run in agent mode. The chain-walker reads these from each upstream's
manifest and appends them verbatim after `--i-am-agent`. **Do NOT hard-code** — upstream
spellings differ (e.g., `--accept-corpus-poisoning-risk` ≠ `--accept-hallucination-risk`).
Exit codes 92/93 from an upstream script typically mean `override_flags` are missing or wrong
(invocation bugs), not install failures.

**`consumer_install_args`** (consumer-authored, array of strings, optional, v2+): Per-dep
args the consumer (example-game-repo) wants the upstream's setup invoked with. The walker composes
`<script> <consumer_install_args…> --i-am-agent <override_flags…>`. Added v2; optional and
forward-compatible; no `consumer_install_args` needed today for the addon wrapper invocation
(wrapper self-resolves UE version and corpus tag).

**Schema version:** `agent_install_contract_version` field. Reader accepts `{1, 2, 3}` range
(reader-widen before literal flip).

### CONTRACT-VERSION STATUS (self-serve — no ack needed)

> Cross-repo readers: this block is the source of truth for coordinator's contract-version
> posture. Grep `CONTRACT-VERSION STATUS` rather than pinging for an ack.

| What | Value | Since |
|---|---|---|
| Emitted manifest literal (`docs/install/agent-install-manifest.json`) | **3** | 2026-06-23 fleet-wide simultaneous-merge cutover (C7 of plan `2026-06-23-coordinator-root-system-prerequisites.md`) — flipped in lockstep with all consumer reader-widens |
| Reader-accepted range (`scripts/lib/manifest_reader.{sh,ps1}`) | **{1, 2, 3}** | reader-widen 2026-06-23 (`.sh` C6; `.ps1` C7 — C6 missed the PowerShell sibling) |
| Schema enum (`docs/install/agent-install-manifest.schema.json`) | **{1, 2, 3}** | schema-widen 2026-06-23 (C6) |
| Lockstep with addon | **v3** — coordinator literal 3; addon reader widened to {1,2,3} (vendor-bump + reader-widen dispatched via cross-repo memo, merged in the same wave) | 2026-06-23 |
| v3 cross-repo reader-widen status | **closed via simultaneous merge** — deep-research (central-owned) widened in-tree; example-game-repo / project-rag / project-rag-ue-addon reader-widens dispatched via memo + PM relay and merged in the same coordinated wave | 2026-06-23 |

**No-coordination doctrine.** The dep-chain is unidirectional: example-game-repo *consumes* the addon
manifest; the addon never reads ours. The v2→v3 flip landed via the simultaneous-merge cutover
(§v2→v3 migration playbook) — no intermediate state shipped a v3 manifest against a `{1,2}`-only
reader. Re-open contact only if a KeepBlank clean-consumer smoke run surfaces an
invocation-composition gap.

**Exit-code taxonomy for dep-chain walk:**

- `0` success, `1` generic failure, `2` repo-shape mismatch, `11` missing system dep,
  `12` uv missing → actionable install stops.
- `92` / `93` → invocation bugs (wrong flags); fix `override_flags` in upstream manifest.
- `94` git-auth unverified → actionable-stop (semi-hard gate).
