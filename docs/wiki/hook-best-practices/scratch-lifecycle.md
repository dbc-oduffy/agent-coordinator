# Scratch Lifecycle for Skill-Emitted Working Notes

Skills that emit working-notes scratch (`/distill` → `state/scratch/artifact-distillation/<date>-pass<N>/`, `/bug-blitz` → `tasks/scratch/bug-sweep/<date>-<time>/`, etc.) must self-clean on success. Post-ship dirty files in `tasks/scratch/<skill>/` show up as untracked in the next session and read as noise to a fresh EM. Tracking them in git is a two-step (commit-then-delete) anti-pattern.

*Post-ship dirty scratch files surface as untracked noise once the real outputs (archived specs, deleted scaffolds, wiki updates) have already shipped. Tracking scratch then deleting it one commit later is obvious post-hoc noise. PM call: scratch artifacts are not useful post-ship.*

**Scope: working notes only.** A record a tracked file cites, or one a later session needs to read what a run decided, is not scratch; it is written to its tracked home from the start. See [`../scratch-and-temp-hygiene.md` § Durable versus ephemeral](../scratch-and-temp-hygiene.md).

## Two acceptable patterns

### Pattern A — emitting skill self-cleans on success

```
Phase N (final, after canonical outputs are committed):
  - rm -rf tasks/scratch/<skill>/<run-id>/
  - git add tasks/scratch/   # if anything was committed; usually no-op
  - log: "Scratch cleaned: <run-id>"
```

The skill's last act is to delete its own working directory. Canonical outputs (the wiki edits, the queue closures, the archive entries, the doc updates) are already committed; the scratch was load-bearing only during the run. Deletion is unconditional on success; on failure the scratch is preserved for diagnosis (and the next run's first act is to inspect it).

### Pattern B — gitignored scratch + breadcrumb

```
.gitignore: tasks/scratch/
Skill writes a one-line receipt:
  tasks/scratch/<skill>/<date>-receipt.txt
  "<skill> run <date> at <time>; outputs: <commit-sha-list>"
```

The scratch directory is never tracked. A small receipt at a stable path provides "yes this skill ran today" provenance without dragging the working notes into git. The receipt is itself optional — `git log --grep '<skill>(...)'` is usually a better provenance trail.

## Anti-patterns

- **Tracking scratch.** Working notes go into a commit, then the next session deletes them as obvious noise. The two-step is pure ceremony.
- **Leaving scratch around "in case it's useful."** It almost never is. The conclusions that were useful are already in the canonical outputs (wiki, queue, archive). The notes that led to those conclusions are not load-bearing once the conclusion has shipped.
- **Conditional clean.** "Delete scratch only if the run was clean / only if no errors / only if PM approves." The conditional is rarely satisfied, scratch accumulates, the next session sees a dirty tree. Make cleanup unconditional on success.
- **`.gitignore` `!`-negations to re-include a file under an already-excluded parent.** Git does not re-descend into an excluded directory to honor a child `!`-negation; the negation silently no-ops and the file stays untracked. When you need to force-track one specific file inside an otherwise-ignored dir, use `git add -f <path>` (or un-ignore the parent and re-ignore the siblings explicitly) — not a `!sub/dir/file` negation chain. *Source: queue, project-rag.*

## When scratch IS useful post-ship

Two narrow cases:

1. **Diagnostic artifacts for a failed run.** If the skill failed and the scratch carries diagnostic state, preserving it is correct — the next session's first act is to read it. But "failed" is a structural verdict, not "the EM had to think harder than expected."
2. **Cross-session ledgers that the skill itself reads on next run.** A `tasks/scratch/<skill>/last-run.json` carrying state the next run needs (e.g. "items skipped last time because they were blocked") is legitimate — but at that point it is not scratch, it is the skill's persistent state, and should live somewhere greppable (`tasks/<skill>/state.json`, frontmatter on a tracked file).

Anything that is neither of those is post-ship noise.

## Where this surfaces in this codebase

- `state/scratch/artifact-distillation/<date>-pass<N>/` — `/distill` working notes.
- `tasks/scratch/bug-sweep/<date>-<time>/` — `/bug-blitz` and `/bug-sweep` working notes.
- `tasks/learn-lessons-<date>/` — `/learn-lessons` routing artifacts. (Borderline: the routing manifest is sometimes useful as audit trail for a central-mode run; the per-repo scout records are pure scratch.)

The skill-author convention: name the scratch path under `tasks/scratch/<skill>/<run-id>/` so a single `.gitignore` rule and a single cleanup convention cover them all.

## Deep-research workdir — documented exception to the tasks/scratch/<skill>/<run-id>/ rule

<!-- Review: Slice B reviewer F7 — added former path note for reader continuity -->
This path was formerly `tasks/scratch/deep-research-teams/{run-id}/`; it was relocated to remove it from the filesystem-hygiene tooling kill-zone.

Deep-research pipelines (A/B/C/D) are an explicit exception to the standard `tasks/scratch/<skill>/<run-id>/` convention. Their in-flight working directory lives at `docs/research/{run-id}-{topic-slug}-workdir/`, not under `tasks/scratch/`.

**The `-workdir/` suffix is the load-bearing distinguishing token** between in-flight (`docs/research/{run-id}-{topic-slug}-workdir/`, gitignored) and shipped (`docs/research/archive/{date}-{topic-slug}/`, tracked). Both live under `docs/research/` deliberately, to give reviewers a single mental anchor for the lifecycle. The eventual archive step is an atomic `mv` of the workdir into `archive/` (single-filesystem precondition).

**Why the exception:** the existing convention frames `tasks/scratch/<skill>/<run-id>/` as enabling *"a single `.gitignore` rule and a single cleanup convention cover them all"* (quoting § Where this surfaces in this codebase above). The unified-convention benefit is real — but filesystem-hygiene tooling (`/distill` Phase 8b, `/update-docs` Phase 8b, `/cruft-sweep`) sweeps `tasks/` aggressively. In-flight specialist files can be deleted from `tasks/scratch/deep-research-teams/{run-id}/` while the synthesizer is still reading them — a structural risk that overrides the single-convention benefit for this one skill.

**Do not refactor the exception back to the common pattern without re-litigating the kill-zone risk.** A future reader noticing the asymmetry should reach for the plan (RD-1 rationale) before "cleaning it up."


## Adjacent doctrine — provisioned subagent sidecars are a different mechanism, same principle

This wiki governs *skill-emitted working-notes scratch* — a skill's own scratch dir, self-cleaned by the emitting skill at the end of its own run (Pattern A/B above). It does NOT govern *provisioned subagent sidecars* under `state/subagent-share/` (review-findings, staff-eng-review, assessment, run-report sidecars — the plan-pipeline lens sidecars live at `.coordinator-local/plan-sidecars/` and are UNREAPED BY DESIGN) — those are a cross-session artifact type with their own typed, cadence-wired reaper (`bin/reap-stale-subagent-sidecars.py`, engine-resident), gated on session liveness AND/OR an age floor rather than same-skill self-clean. See `state-placement-law.md § Delete-by-Convention Reap Doctrine` for that rule — it generalizes this wiki's core principle ("content already folded into a durable artifact is noise once shipped") to the provisioned-sidecar case.

## Cross-references

- [`cleanup-sweep-hazards.md`](../bug-blitz-residue/cleanup-sweep-hazards.md) — sibling failure modes for cleanup operations.
- [`writing-skills.md`](../skills-corpus/writing-skills.md) — when writing a new skill that emits scratch, name the cleanup phase explicitly.
- [`scoped-safety-commits.md`](../concurrent-em-git-operations/scoped-safety-commits.md) — explicit-path commits keep scratch out of unrelated commits even when it does end up tracked.
- [`state-placement-law.md § Delete-by-Convention Reap Doctrine`](./state-placement-law.md) — the parallel reap rule for provisioned `state/subagent-share/` sidecars.

## 5c.8. Cross-box storage roots — one tracked record, found with `locate`

*Relocated from `machine-local-registry.md`.*

A root visible from more than one box is a row in `docs/fleet/storage-roots.toml`, found with
`machine-local locate <root>`. A box-local data dir stays a store (§5c.7). Tripwire:
`A-DATA-STORE-OUTSIDE-A-REPO-IS-FOUND-BY-NAME-NEVER-BY-DRIVE-SCAN`.

- **Tracked record.** It travels with each box's `git pull`; its header comment pins the schema
  (`kind` path or url; `box` a `box.id` value or `nas`; `path`/`url`; `purpose`; a `mounts` map for
  `nas` roots). Boxes are named by the `box.id` key, never a hostname. The record path is machine-local
  key `storage_registry.path`, else `<~/.claude/.content-root>/docs/fleet/storage-roots.toml`.
- **Read verb.** `machine-local locate <root>` prints `name<TAB>box<TAB>path<TAB>reachable` and exits 0;
  1 for an unknown root; 2 on operational failure (§4.1), such as a missing record. `--list` prints
  every root. It never writes, moves or syncs data.
- **Reachability is from the calling box only**, by `os.path.exists`: `true`/`false` for a root on this
  box; for a `nas` root, the `mounts` entry for this box's `box.id`; `false` for a root on another box;
  `unprobed` for a `url` root; `unknown` for every path root while `box.id` is unset (stderr names
  `machine-local set box.id <name>`). No network probe, no mount automation.

## 5c.9. `paths.scratch_root` — the per-box root for throwaway scratch

`paths.scratch_root` names a directory on this box for throwaway output. It is per box and lives in
`registry.local.toml`; an operator sets it with `machine-local set paths.scratch_root <dir>`. Tripwire:
`SCRATCH-RESOLVES-THROUGH-PATHS-SCRATCH-ROOT`.

- **Layout.** `<paths.scratch_root>/<repo dir name>/<tool-or-stage>/<run-id|date>/`.
- **Fallback.** Key unset, empty, unreadable, or its target absent: `<repo>/scratch/<tool-or-stage>/<run-id|date>/`.
  Scratch is the one root class that falls back rather than refusing (see
  `a-hardcoded-data-root-is-not-exempt-under-an-escape-token`).
- **What goes there.** Throwaway, TEMP-class files only. Never a store (§5c.7), never anything a
  later stage or session reads back; that stays in the repo.
- **Resolver.** `scratch_dir(repo, tool, run_id)` in `coordinator/hooks/scripts/_scratch_root.py` reads the key
  in-process (never the CLI), creates the leaf dirs, and never creates the root itself.

## 5c.10. `paths.build_root` — the per-box root for self-replacing outputs

Builds, cooks, texture bakes and index work dirs: `<paths.build_root>/<repo dir name>/<output>/`. Each new
output replaces the prior in place and is never deleted after use; the owner-mark sweep and scratch CI test
do not cover it. One-shot output stays under §5c.9. The key's default and resolution belong to the engine,
not this doctrine; no `get` result is assumed. Tripwire: `SELF-REPLACING-OUTPUTS-GO-TO-PATHS-BUILD-ROOT`.

## 5c.11. `paths.durable_root` — the per-box root for large kept files

Large files that are kept: `<paths.durable_root>/<repo folder name>/<purpose>/`. An operator sets it with
`machine-local set paths.durable_root <dir>`. A `stores.<name>.path` key for that data wins. With
`paths.durable_root` unset or its folder missing, a writer refuses and names the key; it never falls back to
scratch or build. Setup, the registry key, doctor, the resolver, cleaners and delete guards are the engine's.
The scratch, build, durable and tools roots share one parent folder per box or drive; a new kind of output gets a
new key here. See [the homes](../scratch-and-temp-hygiene.md#the-homes).

## 5c.12. `paths.tools_root` — the per-box root for installed tools

Installed tools and the weights they download: `<paths.tools_root>/<tool>/`. No cleaner, sweep or ceremony ever removes
an entry; its owner does. Unset or its folder missing: a writer refuses and names the key, as for
`paths.durable_root`. The registry key, doctor, inventory, delete guards and setup are the engine's; until the box's
installed engine knows the key, nothing moves in.

## 5c.13. `paths.reference_corpora_root` — reference clones of public repos

project-rag owns this key; its readers are project-rag's `project_rag_core/reference_corpus.py` and the UE addon's
`examples_band.py`. It holds the clones project-rag lists, `<paths.reference_corpora_root>/<clone>/`; the
addon's coverage test fails on a folder there with no entry. Any other clone already under
`repos.<name>` needs nothing more, since the registry refuses one folder under both; otherwise it is registered as
`external_workspaces.<name>` and found by that key
(`coordinator-tripwires/an-external-clone-or-store-is-registered-before-use.md`). Unset: a reader refuses and names the key.

## 11. Per-project State Directories Under the Settings Home — Inventory

*Relocated from `machine-local-registry.md`.*

Machine-local handles operator-set config (key-value, TOML, reader-mediated). The orthogonal substrate is **per-project state directories** under `<settings home>/<project>/` (`~/.agent-coordinator-settings/<project>/`) — bespoke paths each project owns for runtime artifacts (PID files, lockfiles, status JSON, install logs, sentinels) that aren't shaped like key-value config. Two substrates, one canonical root.

**Doctrine (upstream):** The §1.2 namespace-scalability critique of `~/.project-rag/` (per the doctrine-repo reply memo) is content-agnostic. State directories do NOT get a top-level carve-out — `~/.<project>/` is the anti-pattern whether the contents are config or state. State lives under `<settings home>/<project>/`, which a `~/.claude` reset does not touch. XDG's `STATE_HOME` vs `CONFIG_HOME` split informs sub-path naming inside the namespace, not separate top-level dirs.

**Registered namespaces:**

| Namespace | Owner | Contents | Notes |
|---|---|---|---|
| `~/.agent-coordinator-settings/` | coordinator | **Settings home** — durable coordinator substrate: `machine-local/` (TOML registry), `bin/` (resolver family), `.coordinator-venv/`, `settings-manifest.md` (`setup/` stays at `~/.claude/setup/` — intentionally NOT migrated by the one-time settings-home migration) | A top-level FS namespace, sibling to `~/.claude`. Redirectable via `COORDINATOR_SETTINGS_HOME` env var; sandbox-safe via `CLAUDE_HOME`. See §4e for the full resolution ladder. |
| `~/.claude/example-game-repo/` | example-game-workbench-repo | Legacy lane: install-status.json, install-logs/, setup-state.json; **imminent:** watchdog/status.json, chain-walk-*.json (migrating from `~/.<peer-repo>/`) | Collapses the dual-namespace split (`~/.<peer-repo>/` + `~/.claude/example-game-repo/`). `install-status.json` and `chain-walk-*.json` live under `<settings home>/example-game-repo/` (`agent-install-contract.md` § Relocation boundary); the rest stays until example-game-repo moves it. See `example-game-workbench-repo/state/memos/2026-05-19-doe-question-example-game-repo-namespace-collapse.md` (grandfathered pre-cutoff memo) |
| `<settings home>/project-rag/` | project-rag host | host runtime state, served indexes | `~/.claude/project-rag/` and `~/.project-rag/` are older lanes; what is left there stays until project-rag moves it |
| `~/.claude/machine-local/` | coordinator | **Transitional compat symlink only** — realpath-symlink → `~/.agent-coordinator-settings/machine-local/`. Retained for consumers that read the old absolute path; removed at phase-2 gated tail. **Actual content lives at `~/.agent-coordinator-settings/machine-local/`.** | Maintainer-altitude: claiming this top-level dir is unchanged; it is now a symlink pointer. |
| `~/.claude/plugins/<plugin>/data/` | each plugin | addon-owned on-disk state | Plugin-addressed; orthogonal to top-level project dirs |
| `~/.claude/.coordinator-venv/` | agent-coordinator | **RELOCATED** to `~/.agent-coordinator-settings/.coordinator-venv/`. This path is the legacy location; the actual venv now lives in the settings home. `coordinator.python` registry key points to the new location. | Legacy path removed after venv rebuild confirms healthy. If you see this path, run `/coordinator:install` Phase 3 to rebuild at the settings home. |

**Adding a new FS namespace `<settings home>/<project>/`.** This is a maintainer-altitude call: claiming a directory there is an FS-namespace claim that other projects might collide with, and the §1.2 critique of `~/.<project>/` accretion is what this row exists to prevent. Register here in the same commit that creates the directory on disk; PM-authorized.

**Distinct from — adding a TOML key or table inside the registry.** Adding a new key in `registry.local.toml`, opening a new dotted namespace (`mything.*`), or even authoring a new concern file under §6 criteria is NOT maintainer-altitude. See §5a (authorship vs. value-writing) and §5b (the cheap path for adding values). The FS-namespace gate here is about *new top-level directories on disk*, not about *content inside the registry's existing namespace*.

**Retiring `~/.<project>/` top-level dirs.** When a project still owns a `~/.<project>/` top-level namespace, migrate to `<settings home>/<project>/` and register here. The same holds for a `~/.claude/<project>/` directory. The owner ships the move; nobody else moves a live one. Operator-visible path migration; one release of relocation logic. The `~/.project-rag/wiring.env` retirement (PM-handled, downstream of this registry shipping) is the worked precedent.
