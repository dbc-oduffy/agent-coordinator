# Lookup Tables vs Live State

Lookup tables (chunk-id-lookup.txt, structural-index manifests, asset registries, frontmatter indexes) are append-only snapshots of *every variant ever generated*. Live consumers carry *one* variant. "Entry exists in the lookup" is necessary but not sufficient for "this entry matches the consumer's current state."

*Lesson surface: project-rag — a downstream tool succeeded its post-condition check by finding the cited ID in the lookup table, but the live consumer carried a different variant of the same ID. The lookup confirmed fabrication-absence; it did not confirm freshness.*

## The asymmetry

A lookup table is built by accumulating outputs from many runs over time. Once an entry lands, it stays — even if the producer's contract has shifted such that a fresh run would emit a different shape. The lookup is a history of "what was ever produced," not "what is currently producible."

A live consumer reads its input from the current state of the producer. If the producer regenerated since the lookup was last updated, the consumer's input may diverge from the lookup's recorded form for the same conceptual entry.

Post-condition tests that gate on "entry exists in lookup" catch one class of bug:

- **Fabrication.** An ID that was never produced (typo, hallucinated, off-by-one). The lookup is the right witness — if it's not there, it wasn't produced.

They do NOT catch:

- **Staleness.** An ID that was produced under contract V1 but the live consumer expects contract V2. The lookup has the V1 entry; the test passes; the consumer fails downstream because the V2 reader can't parse V1's shape.

## Rule

When a test or audit relies on a lookup-table presence check, pair it with a live-consumer cross-check:

1. **Lookup check:** does the entry exist? (catches fabrication)
2. **Live-state check:** does the live producer, run now, produce the same entry shape as the lookup carries? (catches staleness)

The two checks together are the contract. Either alone is admissible only when staleness is structurally impossible (the producer is immutable, the lookup is regenerated on every run, etc.).

## The deterministic-prediction detection pattern

The Data Science Reviewer's deterministic-prediction pattern is the general detection mechanism: before re-running an expensive producer to validate a contract change, re-score existing results against the new labels. If the existing results still match the new labels, you have evidence of freshness. If they diverge, you have a label-vs-result mismatch that signals either a real shift or a stale snapshot — but you know to investigate before re-running.

This generalizes to lookup-table audits: re-evaluate the lookup's entries against the current consumer's expectations before declaring "still good." Cheap, deterministic, surfaces the staleness class that presence-checks miss.

## Which state plane does the op read? (worktree-local vs central)

Presence-vs-freshness has a sibling failure: an op that resolves entities or records from the *wrong state plane*. A producer reading its input from the **scanned worktree** returns empty — not wrong-shaped, empty — when the entities it references are **central-resident** elsewhere, and vice versa. The record exists; the live op just isn't looking at the plane where it lives.

Two instances, same shape:

- **`deliverable.rollup` resolves `state/initiatives/<id>.yaml` from the scanned worktree** (`deliverable_rollup.py:291`), but the doctrine repo's initiative entities are central-resident in the engine repo. Every correctly-populated FK rendered empty (`artifacts_matched: 1`, `advances_initiatives: []`) — proof: the same op returns the resolved edge once the entity is copied into the scanned worktree. Populating the FK does not lift recall until the op reads the plane the entity lives on.
- **`audit-roadmap.py` (via `cc_records_query`) defaults its query `--root` to `coordinator_agent_klabauter_root`**, so a locally-authored roadmap's spinoff-roadmap stubs are invisible to a bare `audit-roadmap.py <run-id>` — it reports 0 stubs / coverage-0 / "Audit 5 skipped" even with 9 valid stubs on disk. Pin `AGENT_KLABAUTER_ROOT=<repo-root>` (or `--root <repo>`) when auditing a non-agent-klabauter-resident roadmap.

Rule: before assuming substrate population activates a capability, confirm **which state plane the op resolves against** — worktree-local vs central store. A cross-entity FK, a records query, or any resolver silently picks one plane; if your data lives on the other, the op returns empty and the on-disk presence check still passes.

## Running code arbitrates over a stale wiki

When a wiki's stated path/location disagrees with where a *writer that actually runs* puts the file, trust the writer and flag the doc drift. `state-placement-law.md` and `machine-local-registry.md` said `setup/` had relocated to `<settings-home>/setup/`, but the migrate script + install-substrate write it to `~/.claude/setup/`; a failing uninstall test fixture surfaced the drift. The code that runs is authoritative — a wiki is a snapshot of intent, the writer's target is live state. Let the failing test fixture arbitrate the disagreement rather than trusting the prose.

## Membership is a query, not a substring grep

A presence check via raw `grep` for a sentinel string can match a *prose mention* of the sentinel — a doc explaining the sync rule — rather than an actual synced block. Confirm consumer/registry membership through the mechanism's **own list command** (e.g. `verify-snippet-sync prior-art-check-consumption --list`), not a substring scan. The false positive is not benign: a grep-match on a BEGIN-sentinel *mention* flipped a dispatch-gate classification (thought `prior-art-checker.md` was a sync consumer → serial gate; `--list` showed it wasn't → disjoint parallel wave). Same presence-vs-truth asymmetry as the rest of this wiki, one layer down: "the string appears" is necessary but not sufficient for "this is a registered member."

## Where this surfaces in this codebase

- `chunk-id-lookup.txt` and structural-index manifests in project-RAG — append-only, every regeneration adds to the table.
- Asset registries in UE projects — `manage_asset_registry` shows every variant ever cooked into the registry, not what the editor currently has loaded.
- Frontmatter-indexed records (handoffs, plans, decisions) — `bin/query-records` reads the on-disk frontmatter, which is live; but downstream caches of those records can stale-snapshot.

## Cross-references

- [`pre-dispatch-verification.md`](../dispatching-parallel-agents/pre-dispatch-verification.md) — substrate verification at plan-write time; presence-vs-freshness is the same shape.
- [`verification-before-completion.md`](../em-operating-model/verification-before-completion.md) — "lookup says present" is not "consumer sees correct value."
- [`round-trip-contract-tests.md`](../test-design-discipline/round-trip-contract-tests.md) — at least one test must run real producer feeding real consumer; the round-trip catches the staleness class lookup-presence misses.

## 5c.3. `engine.working_repos.*` — Engine Working-Repo Discriminant

*Relocated from `machine-local-registry.md`.*

`engine.working_repos.*` answers a narrower question than either namespace above: *does THIS repo work ON the coordinator engine (klabauter) — build it, develop it, dispatch against its live source — such that it must execute the live engine-repo checkout rather than the published engine artifact?* It is a third, disjoint namespace alongside `repos.*` (§5c.1) and `publish.mirrors.*` (§5c.2), not a subset or relabeling of either.

**Purpose.** `agent-klabauter` is the published coordinator engine every consumer repo resolves. Two repos do not consume it — they *work on* it: the engine repo (the engine's own source) and the doctrine repo (the doctrine/plugin source that co-develops against it). Those two sessions must keep resolving the live engine checkout, never the published artifact, or engine changes under development would be invisible to the very repos developing them. `engine.working_repos.*` is the explicit, checkable set that makes that discrimination possible.

**Key shape.** `engine.working_repos.<repo_slug> = "<abs-path>"`, one key per engine-working repo. Currently two: one naming the engine repo, one naming the doctrine repo (see § Purpose above). The tracked `registry.toml.example` (§ machine-local template) carries only the empty-string declarations — never absolute paths, same convention as every other coordinator-owned per-machine key.

**Who writes it.** Target state: each engine-working repo's OWN installer, at install time — the installer already knows its own root (it's the repo running the install), so it writes its own key via an idempotent `machine-local set engine.working_repos.<slug> <path>` call.
Contrast with `repos.*`, whose values are the OPERATOR's knowledge of *other* repos' layout and cannot be self-written by the target repo.

**Regeneratability.** `idempotent-regeneratable` is the target class for the whole namespace — NOT `session-accumulated-must-survive-crash` like `repos.*`. For `agent_klabauter`, this holds today: re-running its installer regenerates the value with no human input and no state loss, because the installer is authoritative about its own root by construction. For `content_root`, this now also holds: every session's SessionStart hook re-derives and, if needed, rewrites the key from this repo's own `__file__`-resolved root, so a wiped registry or a fresh clone self-heals on the next session with no human input (gated on the repo-root sentinel, see above). This is the same reasoning class as `coordinator.python` (rewritten by `ensure_venv`), not the class as `repos.*` (which encodes operator knowledge of someone else's layout and has no self-writer).

**Consumer.** Engine resolution — `coordinator/hooks/scripts/_engine_root.py`'s `resolve_agent_klabauter_root_with_class()`. `_resolve_published_engine()` has a producer — it reads `repos.agent_klabauter`, written at install time by the published mirror's own installer (`scripts/setup.py::register_agent_klabauter_root()`) — so on any machine where that key is registered and healthy the published engine answers right after rung 0 (`COORDINATOR_ENGINE_ROOT`, which may name only a stamped published engine). On a machine with no `repos.agent_klabauter` registration the ladder is `unresolved` (`(None, "unresolved")`); no rung resolves the engine's authoring working tree, and engine-invoking entrypoints fail loudly with `agent-klabauter` fetch instructions.

**The working-repo gate is not a ladder input.** A healthy registered published engine answers
right after rung 0, whether or not the repo is in `engine.working_repos.*` and whether or not
`engine.target` is readable; `engine.target` (a SEPARATE key, not part of this namespace — see the
engine plane's own targeting contract) only selects the provenance (`published-target` vs
`published-no-target`). No override selects the engine's authoring working tree on such a box.

**Why not `repos.*`?** See the disambiguation note at the top of §5c.1 — `repos.*` is sibling-repo discovery (broad, ~19 keys on a reference machine, mostly consumer repos), not the engine-working set (narrow, exactly 2). A design that reads `repos.*` membership as "works on the engine" produces false positives for every consumer repo. See `docs/wiki/coordinator-tripwires/` for the incident.

**Schema authorship.** Per §5a's ruling (the "Schema authorship" bullet, line ~324) that shared key-namespace schema — what keys exist and what they mean — is coordinator-team-owned, this namespace (its key shape, meaning, and regeneratability class) is authored here in the doctrine repo, the doctrine plane — even though its writers are engine-resident and doctrine-repo-resident installers, and its consumer is currently unimplemented.

### assert-empty runs from the doctrine seat

The engine's assert-empty check enumerates peers through resolve_roots, which lists lesson-producing repos. The doctrine repo is the central target, so it is not listed as its own peer. Run from the engine repo, the checked list omits the doctrine repo, and an empty checked list reads as false reassurance. Run it from the doctrine repo, where the engine and rag are both peers and both checked. A non-empty peer plane makes the check FAIL with the peer root and count, and the stop is correct. Do not drain the union expecting clean. One peer held 85 stranded entries, older than anything in the two planes first examined.
<!-- distilled: batch-2-009-01 -->

## 5c.4. Role-key indirection — a value that names another registry key

*Relocated from `machine-local-registry.md`.*

Every namespace above stores a **path**. A key may instead store a **registry key**, resolving in two hops: role key → `repos.<that key>` → filesystem path. First instance: the engine's `tracker.holder_repo = "example_store_repo"`, which names `repos.delphi_store`, not a path.

```toml
tracker.holder_repo = "example_store_repo"    # names a repos.<key>, NOT a path
```

**Use it when the value is a role assignment, not a location.** "Which repo holds the tracker?" and "where is that repo?" are two questions; storing the answer as a path fuses them, duplicates a location already under registry management, and reduces repo identity to a string comparison. The indirection keeps identity checkable and leaves one source of truth for the path.

**Contract for any key of this shape:**

- **Name it `<concern>.<role>_repo`.** The `_repo` suffix is the declaration that the value is a `repos.<key>`; a reader that sees a path there has a mis-set key, not a variant form.
- **Target an enumerated family.** The named key must exist in `repos.*`. That bounds the resolvable set to the registry's own enumeration — the same admission bound wire-supplied targeting cannot satisfy, which is why a raw path in this position is not merely redundant but a widened boundary.
- **Operator-set only, never auto-seeded.** Auto-seeding picks the role-holder on the operator's behalf — the one decision the key exists to make explicit. (Distinct from `engine.working_repos.*`, §5c.3, which a repo's own installer self-writes because it is authoritative about its own root; no writer is authoritative about who holds a role.)
- **Fail loud on an unresolvable target.** A role key naming a `repos.<key>` that is absent is an operational failure (`2`), not a clean absence (`1`) — §4.1.
- **Env override comes free.** `MACHINE_LOCAL_<KEY>` (§4) resolves the role key with both hops intact. Do not add a bespoke absolute-path env var alongside it: a one-line export that bypasses both hops is an ungated route around the boundary the key exists to hold.

**Keep the key under the concern that owns the role, not a `roles.*` family.** This registry namespaces by the question a key answers (§5c.1/5c.2/5c.3), and a role has no reader in common with other repos' roles — a shared family would bag unrelated keys behind a name that describes their shape rather than their subject. The pattern is a value shape; it is not a namespace.

## 5c.5. Publish-mirror channels — a branch on the mirror clone, never a registry key

A publish **channel** is the mirror clone's checked-out **branch**. No
`publish.mirrors.<key>.channel` field and no `engine.*` selection key exists — that absence in
§5c.2 is deliberate, not a gap. The ladder resolves a path and stores no ref (`_engine_root.py:640-646`,
`:620-623`), and its zero-spawn mandate means it could not verify one.

`repos.agent_klabauter` therefore pins a **location, never a revision**: checking the mirror out
on another branch switches every session on the machine to those bits at once. Intended under
whole-machine dogfooding; not per-session opt-outable.

Two consequences:

- That clone is usually also `publish.mirrors.agent_klabauter.path` (distinct keys, same directory
  — `_engine_root.py:404-412`), so checking it out to receive a publish also flips every consumer.
  Only the publish path asserts the expected ref; the resolver never will.
- A branch missing `coordinator_core/`, or a clone caught mid-checkout, fails the rung: the box
  degrades to `unresolved`; no rung falls back to the engine's authoring working tree. Publish-time
  refusal covers that door; a manual checkout or promotion race does not. Put it on the list when a
  session is unexpectedly resolving no engine.

Declare a required ref as `publish.mirrors.<key>.track_ref` (§12's name, one vocabulary; absent
follows the HEAD of the source branch being percolated, never a fixed `main`). Read by publish and diagnostics, never by the ladder. Channel
metadata must not move to a `publish.toml` concern file — F6 in §5c.2 explains what that drops.
Render the word as **branch** in banners; "channel" is already a comms term here.

## 5c. Coordinator-owned Keys — Reference

*Relocated from `machine-local-registry.md`.*

Keys authored by coordinator infrastructure (not user-set). These are registered in tracked `registry.toml` as empty-value declarations; per-machine values are written to `registry.local.toml` by the named script.

| Key | Writer | Consumer | Meaning |
|---|---|---|---|
| `coordinator.python` | operator, or `coordinator_core.install.ensure_venv` when the value needs repair | direct consumers of the resolution contract below (`COORDINATOR_PYTHON` env / registry / PATH — no shared lib since `lib/resolve-python.sh`'s retirement in the bash-kill campaign) | Absolute path to the **general** coordinator interpreter on this machine — the one an operator deliberately chooses. `ensure_venv` writes it only when it is unset, already names the venv python, carries the doubled `/.claude/.claude/` marker, or fails interpreter validation; a healthy value naming anything else survives an install run untouched. Hand-setting it is therefore supported, and is the seam that makes the venv retirement reachable. |
| `coordinator.whoami_python` | — RETIRED — | — | Retired along with `coordinator_whoami`. A value under this key in a live registry is inert; safe to leave or clear, never re-provisioned. |
| `coordinator.whoami_src` | — RETIRED — | — | Retired along with `coordinator_whoami`. Its value names `<settings-home>/coordinator-whoami/`, which holds no package — never a probe candidate or a PYTHONPATH entry. A consumer wanting host GPU inventory shells out to `coordinator/bin/host-gpu-probe.py`; host RAM is read from the OS. Safe to clear. |
| `coordinator.machine_slug` | `coordinator:install` (eager seed); `/workday-start` Step 0 (lazy self-heal) | `coordinator_core.machine_resolver` (`compute_machine`; de-bash campaign, unit "daily-branch" — `coordinator-daily-branch.sh` retired) | The canonical machine token used in daily branch names (`work/{machine}/{date}`). Classification: `idempotent-regeneratable` — seeded from `cs_compute_machine_live` (hostname-derived) at a known-good moment; re-seeded by `/workday-start` on any pre-seed install. Drift vs. live hostname is surfaced by `/workday-start` Step 0 (detect-then-fail-loud, not silent overwrite). Never inherit from an existing branch name or substrate label — see `docs/wiki/concurrent-em-git-operations/daily-branch-discipline.md § Machine-token derivation`. |
| `coordinator.contributor_slug` | `coordinator:install` (silent absent-only eager seed); `/workday-start` Step 0 (lazy self-heal) | `coordinator_core.machine_resolver` (`compute_contributor` / `compute_contributor_live`; de-bash campaign, unit "daily-branch" — `coordinator-daily-branch.sh` retired) | **SCOPE (read this before building on the key):** a BRANCH-NAMING and shard token, structurally mirroring `coordinator.machine_slug`'s `{machine}` axis. It is NOT the human-identity axis. The identity axis is engine-subject and lives in the engine repo: `coordinator_core.person_resolver.resolve_operating_person()`, surfaced as the `human_owner`/`human_assignee`/`human_claimant` contract fields and authored at the creation and claim doors. the engine repo explicitly forbids extending `compute_contributor` into identity use — it "slugs an email for branch naming, joined to nothing, never reaches frontmatter" and is "NOT this axis's value space" (`coordinator_core/person_resolver.py` § Anti-scope, `archive_stamp.py:1825-1828`). Note the two resolvers disagree by design: this one falls back to `"unknown"`, while the identity axis writes NO field when unresolvable (DEC-41). Do not join them. **Resolver precedence (four-tier, most-specific first):** (1) `$COORDINATOR_CONTRIBUTOR` env escape valve (persisting it is discouraged — it silently masks registry-key drift detection, exactly like `$COORDINATOR_MACHINE`, see §4 above); (2) `coordinator.contributor_slug` registry key (canonical); (3) sanitized git `user.email` local-part (seed source only); (4) `"unknown"`. **Charset:** resolved slugs MUST match `^[a-z0-9][a-z0-9-]*$` — enforced by the same bash port of the `_memo_filename` sanitize idiom used elsewhere (`cross-repo-memo:868-870`: lowercase → collapse non-`[a-z0-9-]` runs to a single dash → collapse consecutive dashes → strip leading/trailing dashes). **Fleet-unique onboarding note:** slugs must be unique across the collaborator fleet; uniqueness is operator-set and drift-surfaced (not enforced structurally) — collision likelihood is LOW per the ratified risk table (`tasks/multi-collaborator-support/D0-ownership-model-RATIFIED.md`), and a collision surfaces via `/workday-start` Step 0's detect-then-fail-loud drift comparator, never a silent pick. **Seed-source demotion / PII note:** git `user.email` is a seed source ONLY — it is PII-bearing (drops the `@domain` half before sanitizing, local-part only) and is never promoted to the canonical key; the registry value, once seeded or operator-set, is authoritative and `user.email` is not re-consulted except as the live/drift comparator. Classification: `idempotent-regeneratable` — seeded from `cs_compute_contributor_live` at a known-good moment (silent, absent-only, never a canonical overwrite); re-derivable with no state loss. **Caveat vs. `machine_slug`:** unlike `machine_slug` (purely hostname-derived, re-derives to the *same* value on every clean re-seed), `contributor_slug`'s seed source is git `user.email`, which can change over the contributor's lifetime — regeneration after key loss recovers the value as of the *current* seed-time email, not necessarily the value that was lost, if the operator's email changed between loss and re-seed. See for the full resolver/seed lifecycle. |

**`coordinator.python` resolution contract.** The coordinator Python resolves in this order: (1) `COORDINATOR_PYTHON` env var (test override), (2) `machine-local get coordinator.python` (registry pin), (3) existing PATH Python as a fallback. Callers apply the order directly; there is no FLOOR shim to source. A stale or broken pin (the path in the registry fails to resolve to a working interpreter) fails loud with a remediation pointing at `coordinator_core.install.ensure_venv` (invoked via `install-substrate.py`). This key names the system interpreter fleet-wide — no venv pointer, split or otherwise; see `docs/wiki/portability/fleet-shared-python-environment.md`. One predicate in `ensure_venv` drives both the mutating write and the `check_only` verdict, so a dry-run cannot drift from a real run.

Tier (3) is the only tier a `hooks.json` `command` field can reach: the harness resolves `command`
before any coordinator code runs, so there is no seam to read `COORDINATOR_PYTHON` or invoke
`machine-local get` ahead of the `CreateProcess` spawn — every hook registration lands on
PATH-fallback unavoidably, not by choice. Tiers (1) and (2) are unchanged and remain the
resolution path for every caller that can reach them; this is not PATH-first promoted over the
registry pin generally. Nor is a token a way out: an unexpanded placeholder literalizes rather
than erroring, so naming one in `command` would spawn a nonexistent executable on every host, and
an absolute path cannot be baked into what is committed plugin source.

Tier (3) therefore carries hooks on two install-surface guarantees, both owned by the installer
(the engine repo) rather than by this contract: a real interpreter — never a WindowsApps App
Execution Alias stub — sits ahead of `%LOCALAPPDATA%\Microsoft\WindowsApps` on PATH, and that
interpreter carries the hook path's third-party dependencies. The second is load-bearing because
the site-packages injector is retired: hook-path imports resolve from whichever interpreter the
bare name lands on, so *which* one answers matters here in a way it does not for tiers (1) and
(2) (`HOOK-PATH-DEPS-LIVE-ON-THE-MACHINE-INTERPRETER`).
