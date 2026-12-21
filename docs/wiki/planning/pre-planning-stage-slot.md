# Pre-planning stage slot

The pre-planning stage slot is a stage a downstream plugin fills when it is installed. It runs after
sizing and before plan-author. The coordinator names the slot and its contract; the plugin declares
the occupant, so the slot is absent when no plugin fills it.

## First occupant

`game-dev:ue-corpus-checker`, from the example-game-repo plugin. Its agent file lives in that plugin, named here and
never copied; the engine wiring that runs it lives in the engine.

**Trigger:** example-game-repo installed and a UE project. A repo that declares itself UE runs the stage at any
sizing; `min_sizing` does not apply to it.

**Order:** after sizing, before plan-author. It runs beside docs-checker
([does it work](../reviewer-pipeline/docs-checker-pre-review.md)),
[prior-art-checker](../reviewer-pipeline/prior-art-checker.md) and the Game Dev Reviewer (`game-dev:staff-game-dev`). Their
roles are unchanged and are never merged into it.

## Mandate

Answer "how do we handle X" from research and best practice, not from API names or headers alone. The
checker makes extremely active use of project-rag semantic search (`project_semantic_search`), targeting
the ue-addon corpora, cheatsheets and knowledge base over project-rag, not the ue-addon code. Internet
search is a backup.

## Output

`corpus-basis.md`, the contract artifact. plan-author consumes and cites it; the plan reviewer checks
the plan against it.

## UE reference index admission

Record the target project's engine version and the served reference index version independently in
`corpus-basis.md`. Admit a healthy UE 5.8 reference index for a UE 5.6.x target. A minor-version
difference alone does not make the index stale.

Check version-sensitive conclusions against target source and the 5.6→5.7 and 5.7→5.8
version-difference references. Use the upgrade notes, `corpus/guides/cross-version-compat.md`,
and the deprecated/removed API table in `corpus/guides/ue-domain-knowledge.md`.

Record the supporting evidence and any target limitations in the basis. Keep version-sensitive
conclusions without target evidence open in the basis and the plan. Apply the existing
[availability](#fail-closed) and [knowledge-gap](#insufficient-knowledge) rules.

## Insufficient knowledge

When the corpus cannot answer a best-practice question, the stage halts the run with cause
`knowledge_gap`. The verdict is
derived from `corpus-basis.md`'s fields, never the agent's judgement: INSUFFICIENT exactly when a
decision is `confidence: low` or a `research_commissions` row exists. The plugin's validator rejects
a mismatched verdict (the plugin's own corpus-basis contract). ue-addon commissions
research to close the gap durably (internet, NotebookLM, and so on) and the run proceeds once the gap is
patched. The rule is
`UE-HOW-DO-WE-HANDLE-X-IS-ANSWERED-FROM-RESEARCH-NEVER-MEMORY`: a "how do we handle X" answer comes from research, never from memory.

A project-rag miss on a UE fact is recorded and the task continues.

That rule covers a tool outage or a single-fact miss, recorded as a gap while the task continues. A checker that
ran and recorded a miss differs from one that could not run: the first yields `corpus-basis.md` and the
run continues unless the verdict is INSUFFICIENT; the second halts the run (see
[Fail-closed](#fail-closed)). A best-practice knowledge gap halts and is commissioned.

## Injection

The slot is filled the way the Game Dev Reviewer is injected as the UE plan reviewer: by an installed plugin's own
declaration, the shape set by the plugin review-signal overlay. With no plugin, or
no matching declaration, the stage is absent and the run is unchanged, as the unreal signal degrades.
A plugin may also have its reviewer re-check the same research targets in plan review; that is the
plugin's call.

### Declaration

A plugin ships `<plugin>/pre-planning-stage.json`, a sibling of `review-signals.json`. Schema:
`coordinator/schemas/plugin-pre-planning-stage.schema.json`.

| Field | Meaning |
|---|---|
| `selects` | the stage agent, in the declaring plugin's own namespace (`<plugin>:<agent>`) |
| `model` | optional; defaults to `opus` |
| `min_sizing` | t-shirt floor (`XS` to `XXL`); a sizing below it skips the stage, except for a repo that declares itself UE, which ignores it |
| `research_items_any_size` | optional boolean, default false; true also runs the stage for a research item the plugin's triggers match, at any size, ignoring `min_sizing` |
| `write_triggers` | when a plan's `writes:` engage the stage; the overlay's trigger kinds: `ue-territory`, `path-segment`, `path-suffix`, `repo-holds`, `ancestor-holds` |

### Mandatory scope

The slot is mandatory, not advisory, when a plugin fills it: for a building run at `min_sizing` or
larger (at any size for a repo that declares itself UE), and at any size for a research item the plugin's triggers match when `research_items_any_size`
is true. A research item has no spine `writes:`, so its triggers match against the repo (`ue-territory`,
`repo-holds`, `ancestor-holds`) and the paths its sizing cites. The stage's whole job is to find
material of use in the plugin's corpus early and to flag where the corpus is thin.

### Resolver contract (engine)

- **Scan roots:** as the overlay scanner: `installed_plugins.json`, `$COORDINATOR_PLUGIN_ROOTS`, `--plugin-root`.
- **Inputs:** the plan's spine `writes:` (a research item: the repo and the sizing's cited paths) and the sizing's `estimate.tshirt`.
- **Output:** every selected `<plugin>:<agent>` whose trigger matches the writes and whose sizing is at or
  above `min_sizing` (or the item is research and `research_items_any_size` is true; or the repo declares
  itself UE, which ignores `min_sizing`). Every matching declaration runs and none replaces another. A
  `selects` whose plugin part is not the declaring plugin is invalid (the schema cannot see the plugin
  name; the resolver enforces it). An invalid declaration is skipped and named in an issues list; the
  resolver never raises. No plugin or no matching declaration: the output is empty and the run is unchanged.
- **Selected agent not installed:** the selection is kept with `missing=true`; it is never dropped.

### Fail-closed

A matched, selected agent that cannot run halts the stage with kind `research_belt`. No skip,
warning-only result or fallback replaces the halt. The cause tells the cases apart:

| Cause | Meaning |
|---|---|
| `agent_missing` | the selected agent is not installed (`missing=true`) |
| `agent_failed` | the agent started and did not finish |
| `output_missing` | the agent finished without writing `corpus-basis.md` |
| `output_malformed` | the output fails the plugin's validator |
| `knowledge_gap` | the INSUFFICIENT verdict of Insufficient knowledge |

The halt applies only to a matched declaration; a project with no plugin or no matching declaration is
never blocked. The end-of-run research check, a later stage a plugin may fill, halts on its own causes.

## Carrot

The stage also emits `research-found-material.json` (schema `coordinator/schemas/research-found-material.schema.json`),
the machine-readable sibling of `corpus-basis.md`, from the same lookups. `corpus-basis.md` stays the
plan-author and plan-reviewer contract; the JSON is what the engine injects into later agents' briefs as
material already found in the named tool, and what the end-of-run research check
(`coordinator/schemas/plugin-end-of-run-research-check.schema.json`) reads. Neither replaces the other.

Each `thin_corpus` row routes to its `owner` as a flag and never aborts on its own; the INSUFFICIENT abort
stays as derived in Insufficient knowledge.
