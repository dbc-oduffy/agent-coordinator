# Project-Type Declaration Contract

**Purpose.** The verdict contract of `check-project-type`, the one checker that install, repo-setup, new-project, setup verify and the fleet walk call to compare a repo's declared `project_type` with its Unreal Engine markers. The checker is shipped from the engine into `coordinator/bin/check-project-type.py`; this page is the interface it implements and the surfaces cite.

## Verdicts

| Verdict | Condition | Default action |
|---|---|---|
| `ok` | Declaration and markers agree, or no markers and a declaration is present | none |
| `missing` | No UE markers and `declared_ue` is None | refuse; print the seed command |
| `seedable` | UE markers and `declared_ue` is None | refuse; print the seed command |
| `conflict` | UE markers and `declared_ue` is False, or a legacy non-UE value (see below) | refuse; print the hint |

Mapping, evaluated in order, on `declared = coordinator_core.ue_project_detection.declared_ue(root)` and `markers = ue_markers(root)`:

1. `markers` and `declared is None` is `seedable`.
2. `markers` and `declared is False` is `conflict`.
3. no `markers` and `declared is None` is `missing`.
4. otherwise `ok` (this includes `declared is True`, whatever markers say; an existing `unreal` or `unreal-engine` value is `ok` and is never rewritten).

`declared_ue` is the only declaration reader: it reads the root `coordinator.local.md` only, and returns True when `project_type` or a `project_subtypes` entry is `unreal` or `unreal-engine`, False for any other declaration, None when undeclared. The checker carries no second frontmatter parser.

**Legacy values.** A declared `project_type` outside the canonical set `{general, game-dev, web-dev, data-science}` and other than `unreal` and `unreal-engine` (the known legacy values are `meta` and `web`; mapping step 4 keeps `unreal` and `unreal-engine` `ok`) is `conflict` with `reason: legacy-value` and the migration hint `map to {general, game-dev, web-dev, data-science}`, whatever the markers. The value is read through the engine module that owns the frontmatter reader; the engine exposes the raw value there rather than parsing in the checker. `--apply` never rewrites a legacy value: the mapping is a human choice.

## UE markers

`ue_markers(root)` is every `*.uproject` at `<root>` or exactly one directory level below (`<root>/*/*.uproject`), excluding a path for which `coordinator_core.ue_project_detection.is_skipped_path(<repo-relative path>)` is True (a `tests` or `fixtures` directory segment). Pathlib glob only; no shell, no subprocess. The first marker's repo-relative path is reported as `marker`.

## CLI

```
check-project-type <root> [--apply] [--fleet]
```

- `<root>`: one repo root. Omitted only with `--fleet`.
- `--fleet`: walk every machine-local `repos.<slug>` root (flat keys; registry read from `COORDINATOR_SETTINGS_HOME`, tracked baseline then overlay, overlay wins; a nested `[repos]` table is an error), the walk shape of `check-projectragignore-fleet-drift.py` (`_load_repo_roots`). A slug whose root is not a directory reports `norepo` and is not drift.
- `--apply`: write the repair below for `seedable` and `missing`; every other verdict is left untouched. `conflict` is reported with a hint and never rewritten. `--fleet --apply` applies per repo and never touches `norepo` or `conflict`.
- `--json`: emit the JSON below on stdout. Without it, one human line per repo: `<verdict>  <slug-or-root>: <reason>` plus the command line to run.

## Repairs

- `seedable` (markers, undeclared): write `project_type: game-dev` and `project_subtypes: [unreal]`. Canonical; read as UE by `declared_ue`.
- `missing` (no markers, undeclared): write `project_type: general`.
- `conflict` (markers with `declared_ue` False, or a legacy value): no repair. The checker reports a hint and never rewrites a declared value; the fix is a human edit.

The write targets the root `coordinator.local.md` (the file `declared_ue` reads, created if absent), preserves the file's line endings and every other key, and lands through a temp file plus `os.replace` in the same directory. After a repair the checker re-runs the verdict and reports it as `after`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | every checked repo is `ok` (or `norepo`), including after `--apply` repaired it |
| 1 | at least one repo is `missing`, `seedable` or `conflict` after the run (always so without `--apply`, and always so for `conflict`) |
| 2 | usage or environment error: unknown flag, no `<root>` without `--fleet`, root not a directory, registry unreadable, `declared_ue` import failure |

A surface treats exit 1 as refuse-with-repair-command-or-hint and exit 2 as an error to show, never as a pass.

## JSON shape

Single root:

```json
{
  "root": "<path>",
  "verdict": "ok|missing|seedable|conflict",
  "declared_ue": true,
  "declared_type": "game-dev",
  "markers": ["Game/Game.uproject"],
  "reason": "markers-undeclared|markers-declared-non-ue|no-markers-undeclared|legacy-value|consistent",
  "repair": {"command": "check-project-type <root> --apply", "writes": {"project_type": "game-dev", "project_subtypes": ["unreal"]}},
  "applied": false,
  "after": null
}
```

`repair` is null for `ok` and for every `conflict` (a conflict carries `hint` instead). `applied` is true when `--apply` wrote; `after` then holds the re-run verdict string. `declared_ue` is true, false or null; `declared_type` is the raw `project_type` string or null.

Fleet (`--fleet`):

```json
{
  "repos": [{"slug": "<slug>", "root": "<path>", "verdict": "ok|missing|seedable|conflict|norepo", "...": "single-root fields"}],
  "counts": {"ok": 0, "missing": 0, "seedable": 0, "conflict": 0, "norepo": 0, "repaired": 0}
}
```

`repos` is sorted by slug. `repaired` counts repos whose `after` verdict is `ok` after `--apply`; a fleet report line reads `<repos total> repos, <repaired> repaired, <conflict> conflicts`.

## Surface rules

- install, repo-setup, setup verify run `check-project-type <root>` on the default path. `conflict` stops the surface and prints the checker's hint; it is never a prompt. repo-setup returns it as `needs_attention` (`coordinator/skills/repo-setup/lanes/CONTRACT.md`, already-onboarded no-op rule: a genuine conflict is a disposition, not a failure). `seedable` and `missing` are seeded by the surface through `--apply`.
- new-project reports the verdict repo-setup returns and never calls the checker itself.
- The fleet check is `check-project-type --fleet`, report first, then `--fleet --apply`.

## `project_rag_repo` declaration

A top-level frontmatter scalar beside `project_type`: the exact `repos.<key>` project-rag answers for this clone when a call carries no `repo=`. Absent is the default (project-rag resolves the `origin` remote). Set only by hand; no surface stamps it.

## Related

- `coordinator/bin/check-projectragignore-fleet-drift.py`: the fleet-walk shape.
- `coordinator/hooks/scripts/_ue_repo_kind.py`: `is_ue_repo`, the launch-notice reader. The root `coordinator.local.md` declaration decides (the same `unreal`/`unreal-engine` reading as `declared_ue`); with no declaration a root `.uproject` decides.
- `coordinator/lib/ue_review_signal.py`: `declares_unreal_engine`, the declaration-only reader for review signals, which delegates to `declared_ue`.
