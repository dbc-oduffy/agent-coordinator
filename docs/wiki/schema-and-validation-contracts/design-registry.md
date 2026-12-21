---
title: "Design Registry — Instance, Entry Shape, Subset Grammar, Glob Grammar, Satisfaction, Reason Codes"
kind: wiki
audience: coordinator-em
created: 2026-10-16
last-updated: 2026-10-16
system: design-registry
---

# Design Registry

A design registry maps a repo's source files to the design board that draws them and to the board's
harvest record. A plan that touches a registered file cannot omit the design: the write leg refuses
it unless the plan cites the entry's harvest record or carries a ratified `design-deviation`. The
canvas-harvest gate judges a plan only when it cites a board URL; the registry makes the uncited
case visible. This page is the contract that `_design_registry_gate` (stdlib module), the write leg
(`guard-canvas-citation-needs-harvest.py`), the premise-checker, plan-reviewer and senior-front-end
lenses, the recipe and the tripwires build against. Schema id: `design-registry/1`.

## Instance

The registry is one file in the consuming repo, resolved against the repo root.

- Default path: `docs/design/registry.yaml`.
- Override: the `coordinator.local.md` frontmatter scalar `design_registry_path` (repo-relative).
- The file absent at the resolved path, whether the path came from the default or the key, is a
  no-op: the leg judges nothing.
- A key that names a path escaping the repo root is `registry-unparseable`.

## `registry.yaml`

```yaml
# TEMPLATE
schema: design-registry/1
entries:
  - id: settings                       # unique within the file
    board: https://claude.ai/artifact/<id>
    artboards: [route-settings-390, route-settings-1440, route-settings-3840]
    harvest: docs/design/<slug>/harvest/
    sources:
      - "src/app/settings/page.tsx"
      - "src/components/settings/**"
    status: designed                   # designed | partial | implemented | deviated
    ratification: null                 # repo-relative path to an existing file; required when deviated
    tranche: "2"                       # optional, ignored by the gate
    web_gate: in place                 # optional, ignored by the gate
```

| Field | Required | Meaning |
|---|---|---|
| `schema` | yes | `design-registry/1` |
| `entries` | yes | block list of entry mappings |
| `id` | yes | unique within the file |
| `board` | yes | the artifact URL shape the canvas gate matches (`claude.ai/artifact/<id>`), ending at the id: no trailing `/`, query or fragment. Stored normalised to the matched URL, the form the canvas gate's write-leg judgment takes |
| `artboards` | yes (>=1) | artboard names on the board |
| `harvest` | yes | repo-relative path of the harvest record directory (`docs/design/<slug>/harvest/`), per `canvas-harvest-record.md` |
| `sources` | yes, may be `[]` | globs over repo-relative paths: the page plus the component dirs it renders. `[]` records a board no source renders yet; it intersects nothing |
| `status` | yes | `designed`, `partial`, `implemented` or `deviated` |
| `ratification` | when `deviated` | repo-relative path to an existing file carrying the PM's ratification |

Unknown keys are ignored.

### Status semantics

- `designed`: the board is registered and not implemented. No reviewer reads registration as delivery.
  A delivery that diverges without a PM ratification stays `designed`.
- `partial`: some of the harvest's decisions are delivered, not all. Never read as done.
- `implemented`: the delivered UI is claimed to conform to the harvest.
- `deviated`: delivery departs from the harvest on a PM ratification; `ratification` names the file. A
  `deviated` entry with no `ratification` makes the registry `registry-unparseable`.

Only the consuming repo flips `status`, by an edit.

## YAML subset

A stdlib reader parses a subset; anything outside it is `registry-unparseable`.

- A top-level mapping. `entries` is a block list of mappings.
- Values are plain, single-quoted or double-quoted scalars, `null`, flow lists `[a, b]`, or block
  lists of scalars.
- `#` comments are allowed.
- Anchors, multi-line scalars and deeper nesting are not.

## Glob grammar

Globs match repo-relative POSIX paths, case-sensitively, after `\` becomes `/` on both sides.

- A `**` segment matches zero or more whole segments.
- `*` matches any run of characters within one segment.
- `?` matches one character other than `/`.
- Every other character is literal, `[ ] ( ) { }` included: Next.js route groups `(dashboard)` and
  dynamic segments `[decisionId]` are real path characters.

## Touched files

The touched files of a plan are every `writes:` entry and every `writes_under:` prefix in the plan's
`yaml plan-tasks` fenced block, read from the text after the write, with `\` normalised to `/`. A plan
with no such block declares no touched files and the gate does not judge it; the premise-checker and
plan-reviewer lenses catch that case, matching the plan's file scope and not only `writes:`.

A `writes_under` prefix P intersects a glob when the glob's literal head (the text before its first
wildcard) starts with P, or when P starts with that head.

## Satisfaction

Per intersected entry E, one of two forms satisfies the gate.

(a) **Harvest citation.** The plan text names `<E.harvest without trailing slash>/harvest.json`, and
the canvas gate's write-leg judgment of `E.board` over the same text passes. The leg calls that
judgment whether or not the plan cites the board URL; it re-implements none of the record checks.

(b) **Ratified deviation.** The plan text carries a `design-deviation` fenced block with an item for E
whose `ratified_by` resolves to an existing file under the repo root:

```yaml
# TEMPLATE
- entry: settings
  ratified_by: <repo-relative file carrying the PM's ratification>   # e.g. a ruling, decision, handoff or sizing
  departs: one sentence naming what departs from the harvest
```

## Reason codes

The first match per entry wins, and the registry-level code comes first. Each message names the entry
id and its remedy, and ends with a pointer to this page.

| Code | Fires when | Remedy |
|---|---|---|
| `registry-unparseable` | the registry is present and malformed, an entry is invalid, a `deviated` entry has no `ratification`, or the key escapes the root; fires only when the plan declares at least one touched file | repair the registry |
| `design-not-cited` | a touched file intersects entry E and the plan satisfies neither form | cite `<harvest>/harvest.json`, or carry a ratified `design-deviation` for E |
| `design-harvest-refused` | the plan names E's `harvest.json` and the canvas gate's write-leg judgment of `E.board` refuses; the message carries the canvas gate's own code | fix the record per `canvas-harvest-record.md` |
| `deviation-unratified` | a `design-deviation` item for E has a `ratified_by` that does not resolve to an existing file | name the file carrying the PM's ratification |

There is no override flag, environment variable or allowlist. An absent registry is the only no-op.

## Obligations a lens checks, not the gate

- A plan that intersects a registered entry declares `front-end` in `review_signals`, so
  execute-review dispatches senior-front-end.
- An entry whose `status` is `designed` or `partial` is not implemented; one with `sources: []` has no
  source at all, and is surfaced as unbuilt.
- Registration is never read as delivery.

## Module API

`coordinator/hooks/scripts/_design_registry_gate.py`, stdlib only.

| Symbol | Contract |
|---|---|
| `SCHEMA_ID` | `"design-registry/1"` |
| `WIKI_ANCHOR` | this page's repo path |
| `DEFAULT_PATH` | `"docs/design/registry.yaml"` |
| `LOCAL_KEY` | `"design_registry_path"` |
| `registry_path(repo_root) -> Path` | where this repo's registry is |
| `load(repo_root) -> tuple[list \| None, str \| None]` | entries, or None when absent, plus the error code |
| `plan_writes(text) -> list[str]` | the touched files |
| `deviations(text) -> list[dict]` | items of every `design-deviation` fence |
| `matches(glob, path) -> bool` | whether the glob covers the path |
| `check(text, repo_root) -> list[Refusal]` | `Refusal` is a NamedTuple `(entry, code, message)` |

## Mapping a route table

A repo that keeps a design route table (route slug, source file, artboards, board link) maps its
columns to entries as follows. Every board link on this page is the `<id>` placeholder.

| Table column | Entry key |
|---|---|
| Slug (route), State or Treatment | `id` (the slug) |
| Source file | `sources`, plus the component dirs the route renders |
| Artboards | `artboards`: by convention `route-<slug>-{390,1440,3840}`; auth-state and gating-treatment rows list theirs explicitly |
| Link | `board` |
| Tranche, Web gate | `tranche`, `web_gate`, ignored by the gate |
| (board's harvest dir) | `harvest` |

**Route row** (`/settings`, source `src/app/settings/page.tsx`, tranche 2, slug `settings`, web gate
`in place`). The layout lives in `src/components/settings/*`, so the entry's `sources` carry both:

```yaml
# TEMPLATE
- id: settings
  board: https://claude.ai/artifact/<id>
  artboards: [route-settings-390, route-settings-1440, route-settings-3840]
  harvest: docs/design/<slug>/harvest/
  sources:
    - "src/app/settings/page.tsx"
    - "src/components/settings/**"
  status: designed
  tranche: "2"
  web_gate: in place
```

A dynamic route keeps its brackets and route groups keep their parentheses, literally:
`src/app/(dashboard)/exec/decisions/[decisionId]/page.tsx`.

**Auth-state row** (Sign-in; two source files, explicit artboards):

```yaml
# TEMPLATE
- id: auth-sign-in
  board: https://claude.ai/artifact/<id>
  artboards: [auth-sign-in-390, auth-sign-in-1440, auth-sign-in-3840]
  harvest: docs/design/<slug>/harvest/
  sources:
    - "src/app/login/page.tsx"
    - "src/components/auth/auth-verification-error.tsx"
  status: designed
  tranche: "1a"
  web_gate: none
```

**Gating-treatment row** (Disabled in place among siblings):

```yaml
# TEMPLATE
- id: gate-in-place
  board: https://claude.ai/artifact/<id>
  artboards: [gate-in-place-390, gate-in-place-1440, gate-in-place-3840]
  harvest: docs/design/<slug>/harvest/
  sources:
    - "src/components/ui/disabled-control.tsx"
  status: designed
  tranche: "1b"
```

Rows that share one board share its `board` and `harvest`; each keeps its own `id`, `sources` and
`artboards`. The consuming repo owns its instance.

## Never a stall

The gate reads local files, calls nothing over the network, waits on nothing and retries nothing. A
refusal names its code and remedy. There is no override flag, environment variable or allowlist.
