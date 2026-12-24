---
kind: wiki
title: Roadmap Stub Numbering — Dependency-Order Invariant
status: active
created: 2026-06-28
tags: [roadmap-numbering, roadmap-planning, dependency-order]
---


<!-- Purpose: States the stub-numbering invariant for coordinator roadmaps, enumerates the
enforcement surfaces (audit gate + authoring helper), documents the sibling audit-roadmap.py
coverage/concurrency audits and their authoring gotchas, and scopes the gate's guarantee honestly
(what edges it checks, what prose/ceremony it does not). Consumed by:
skills/roadmap-planning/SKILL.md (Step 2.1.5 + Phase 2 exit gate), spinoff-handoffs.md § Wave vs sprint. -->

# Roadmap Stub Numbering — Dependency-Order Invariant

Stub numbers in a coordinator roadmap (`<slug>-N`) are a **topological linearization** of the `blocks`/`blocked_by` dependency DAG. This note states the invariant, enumerates the enforcement surfaces, and scopes the gate's guarantee honestly.

## The Invariant

For every dependency edge `A blocked_by B` in the roadmap:

1. **Number order:** `number(B) < number(A)` — a lower stub number never depends on a higher one.
2. **Execution-slot order (strict):** `(sprint(B), wave(B)) <_lex (sprint(A), wave(A))` — the `(sprint, wave)` execution slot is **strictly** dependency-monotone. A dependency and its dependent in the **same** `(sprint, wave)` slot is itself a violation, because `blocked_by` is a hard ship-first gate and wave members dispatch concurrently with file-disjoint scope by construction.
3. **No cycles:** a DAG cycle fails loud (`RoadmapCycleError`). A cycle is an authoring bug to surface — never linearize around it.

**Wave is sprint-LOCAL.** `wave: N` within sprint 2 is a later execution slot than `wave: N` within sprint 1. The dependency-monotone rule applies to the full lexicographic `(sprint, wave)` tuple, not to bare wave number.

**Why it matters.** Every human and EM reading a STUB-INDEX reasonably assumes `<slug>-N` never depends on `<slug>-M` for `M > N`. A scheduler or pickup-EM running stubs in numeric order that encounters an unsatisfied dependency either stalls or — worse — collides with a live peer executing the real owner, as in the originating `ccos-6 blocked_by ccos-4` incident.

## What Counts as a `blocked_by` Edge (and What Doesn't)

The invariant only linearizes edges that genuinely exist, so mis-declaring one corrupts the numbering. Over-declaring `blocked_by` inverts the failure mode of a missing edge: it over-serializes the critical path and invites a factually-wrong `gate_dependency` rationale.

- A **hard `blocked_by`** edge means *B must ship before A can start* — a ship-first gate, and the only thing Audit 5 orders around.
- **File-overlap on DISJOINT fields/keys** — two stubs editing the same file but different keys (e.g. one edits a JSON enum, another a different enum in the same schema) — is **merge-coordination, not a dependency.** Record it as a **Soft-seams** entry, never a `blocked_by`. File-overlap gates concurrent WAVE dispatch (two stubs can't be typed into one file at once), NOT sequential stub-pickup order.
- When you do write a `gate_dependency` rationale, name the ACTUAL shared surface. "Shared status-enum" is wrong if the gating cluster touches `deployment_state`, not `status` — the Director of Engineering caught exactly this inversion, where a soft file-overlap seam had been encoded as a hard `blocked_by` with a mislabelled rationale.

## Enforcement Surfaces

Three surfaces provide defense-in-depth:

| Surface | Role |
|---|---|
| the engine repo's `coordinator/bin/audit-roadmap.py` **Audit 5** | Fail-loud verification gate — exits 1 naming every offending edge; runs at Phase 2 close; blocks the close on any violation, unresolved edge, or cycle (its stdout phrases this as "Phase 3 dispatch is blocked" — engine-repo-resident wording for the same verdict) |
| the engine repo's `coordinator_core.roadmap.graph` — `topoNumber` | Constructs the topological linearization (Kahn's algorithm + longest-path-depth wave assignment) for a given nodes+edges input; wave = `depth + 1` within a single sprint; deterministic tie-break within a topo layer |
| the engine repo's `coordinator_core.roadmap.graph` — `checkDependencyOrder` | Verifies strict `(sprint, wave) <_lex` monotonicity over DECLARED edges; reports violations, unresolved edges (edges to stub_ids outside the provided set), and cycles as distinct classes; missing `sprint` field on either endpoint is a fail-loud own violation class, never silently coerced |
| the engine repo's `coordinator/bin/roadmap-number-stubs` | Authoring helper CLI — input: provisional-label dependency list; output: `label → (stub_id N, sprint, wave)` mapping the author transcribes into frontmatter. **Constructive for single-sprint linearization** (`wave = depth + 1`); for multi-sprint roadmaps, emits the topological order as a basis for author-assigned sprint values, and Audit 5 verifies the resulting `(sprint, wave)` monotonicity. `--check <run-id>` mode runs `checkDependencyOrder` over authored stubs on disk |

### `audit-roadmap.py` Beyond Audit 5 — Coverage and Concurrency Audits

Audit 5 is the numbering gate proper, but two sibling `audit-roadmap.py` audits gate the *reconciliation table* and *wave concurrency*, and each has a silent-failure trap the author must author around.

**Audit 1 — stub-coverage.** Counts `KEEP` + `MERGE` verdicts in the reconciliation table and asserts the count equals stubs on disk. Two traps produce a false `stub-coverage mismatch`:

- **Verdict must sit in the 3rd pipe-delimited column.** Audit 1 anchors `KEEP`/`MERGE` to the 3rd table cell; a 2-column `| Cluster | Verdict |` layout silently counts 0 verdicts → false `stub-coverage mismatch: N stubs, 0 expected`. Use `| # | Cluster | Verdict | Rationale |` (verdict in col 3) — the roadmap-planning template shows this 3-column shape for exactly this reason.
- **A C0 design-spine cluster realized AS the OVERVIEW produces no stub.** Listing it `KEEP` causes an off-by-one coverage FAIL. Give C0 a distinct verdict token — **`OVERVIEW`** — that the `KEEP` regex won't match (matching the mcollab-roadmap convention where C0 is simply not a counted verdict row). Honest, not audit-gaming: C0's disposition genuinely differs from a stub-producing KEEP.

**Audit 2 — ready_to_fire uniqueness.** Enforces ≤1 `ready_to_fire` stub per `(roadmap_id, sprint, wave)` slot. Genuinely-parallel independent starters (`blocked_by: []`) therefore each need a **DISTINCT wave number** — NOT all wave 1 — which superficially conflicts with the "5 parallel stubs = 1 wave × 5 parallel" mental model. This is where `topoNumber`'s *deterministic tie-break within a topo layer* earns its keep: same-depth (independent) starters share the `wave = depth + 1` floor but are spread across distinct waves to satisfy Audit 2. Concurrency is preserved because `/mise-en-place` filters `ready_to_fire` across the whole SPRINT (not per-wave), so distinct-wave starters still fire together. For independent starters the wave number is a **pickup-staging slot**; it is a hard ordering gate only where `blocked_by` edges exist (Audit 5 strict monotonicity).

**The numbering helper is a convenience, not a validator — hand-verify before transcribing.** `roadmap-number-stubs.js`'s raw topo output can place two independent DAG roots in the same `(sprint, wave)` slot (failing Audit 2's ≤1-`ready_to_fire`-per-slot rule above), and separately can co-locate stubs in the same wave that share a scope file (failing the pre-fan-out file-disjoint gate — see § What Counts as a `blocked_by` Edge for the file-overlap-as-soft-seam distinction). Before transcribing helper output into frontmatter: give each `ready_to_fire` root its own wave, and serialize same-wave stubs that share any scope file into distinct waves.

## Scope Honesty — What the Gate Can and Cannot Catch

The gate **enforces ordering over DECLARED `blocked_by` edges** and catches late-edge inversions at re-audit. It **cannot discover an undeclared or missing dependency** — a dependency that was never expressed as a `blocked_by` edge in stub frontmatter is invisible to the gate.

The originating incident (`ccos-6 blocked_by ccos-4` ordering gap) involved a **missing** edge (the dependency was implicit in the design but never declared), not a mis-ordered declared one. The gate would not have caught it. **Discovering undeclared/missing dependencies remains a human and OVERVIEW-review responsibility** — the gate is a structural backstop for authored edges, not a substitute for deliberate dependency analysis at roadmap-authoring time.

**Prose labels are equally invisible to the gate.** `audit-roadmap.py` and `lint-frontmatter` verify the `blocks`/`blocked_by` graph EDGES — never the prose stub-id↔cluster labels an author writes into stub bodies. When Phase 2 stub authoring is fanned out to N agents that each see only their own cluster, those prose cross-references drift: agents conflate cluster-number with stub-number whenever the mapping is not 1:1 (e.g. C7=pcli-03, C3=pcli-04). The edges stay correct while the prose points a context-less downstream EM at the wrong sibling stub. Observed on `pcli-2026-07-09` — four stubs (pcli-01/03/06/07) carried scrambled sibling descriptions, and backtick-wrapped refs evaded both the stub-set reviewer's grep and the first fix pass, requiring a full grep-sweep of every `<slug>-0N (Cn …)` pairing against the canonical map to clear. **Mitigation:** hand every fan-out agent the canonical cluster↔stub map, and grep-sweep the prose labels against it as a Phase 2 exit step — the audits will not do it for you.

## Roadmap Stubs Are Plan-Seeds, Not `/mise-en-place` Candidates

A `kind: spinoff-roadmap` stub is a **plan-SEED**, not a reviewed plan. Its ceremony ladder is `stub → /pickup → coordinator:plan → review → execute`. `/mise-en-place` explicitly excludes plan-as-you-go work and waves that produce decisions other waves depend on (`mise-en-place.md` line 14); a stub opening with a probe or a contested fork — e.g. a DANGER probe that can invalidate a PM decision — is the textbook not-ready-for-mise case. Plan+review each stub first, and run `/mise-en-place` only over the resulting reviewed plan-chunks — never over raw stubs. `roadmap-planning` authors stubs and stops; it never picks its own stubs back up, and never runs `coordinator:plan` or `/mise-en-place` over them. Plan+review each stub first, in the session that picks it up, and run `/mise-en-place` only over the resulting reviewed plan-chunks.

## Forward-Looking Only

Existing roadmaps are **not renumbered** when the invariant is adopted. Renumbering breaks every in-flight handoff, claim, and commit reference that uses the original stub codes. The authoring helper and audit gate apply to roadmaps authored or re-gated after this invariant was introduced.

## See Also

- `skills/roadmap-planning/SKILL.md` — Step 2.1.5 (dependency-order numbering step), Step 2.4 (wave assignment rationale), Phase 2 exit gate (Audit 5 required green before the stubs are handed forward), the 3-column reconciliation-table template (Audit 1), and § After Phase 2 (why there is no execution phase).
- `spinoff-handoffs.md` § Wave vs sprint — wave is sprint-LOCAL; the `(sprint, wave)` tuple is the correct dependency-monotone comparand.
- `mise-en-place.md` line 14 — exclusion of plan-as-you-go / decision-producing waves that makes raw spinoff-roadmap stubs ineligible for `/mise-en-place`.

## Roadmap and Cross-Repo Plan Hazards

These apply when a plan is part of a multi-stub roadmap or moves work between repos.

**Single-consumer audit-spike work folds into Phase 0 of the implementation plan, not a separate roadmap stub.** When a roadmap-shaped audit/spike has exactly one downstream consumer (the implementation workstream that uses its findings), the audit is not a peer stub — it's the first phase of that consumer. Separate-stub framing introduces handoff overhead, stale-findings risk between stubs, and review duplication for no integration benefit. Roadmap-shape heuristic: count consumers. ≥2 consumers → standalone audit stub justified; 1 consumer → fold into Phase 0 of that consumer's plan.

**Cross-repo MOVE between repos = audit residual at the source.** When a plan moves a stub/component/feature from repo A to repo B, the destination often only needs *part* of the original scope. The residual in repo A is not auto-deleted by the MOVE — audit what stays behind and decide explicitly: keep / delete / migrate. Silent MOVE without source-residual audit leaves orphaned scaffolding (configs, hooks, references, dead helpers) at the origin that survive every subsequent grep as "still in use somewhere," gating future cleanups.

**Verify a roadmap stub's INPUT contract against the SHIPPED producer at pickup, not the stub's OVERVIEW-era assumption — and don't pre-assert a reviewer's ruling before the review runs.** Two compound rules from the same failure shape:

(1) *Stub input contract vs. shipped producer:* A roadmap stub's stated input contract is OVERVIEW-era hypothesis; the disk is truth. At stub pickup, grep+read the SHIPPED producer's schema/output and reconcile the stub's input assumption against it before planning. A stub that says "C3 receives the raw pin type" when the shipped producer actually hands a pre-resolved (and lossy) `CppTypeRef` makes every AC for that stub unsatisfiable as written. Fix-forward means reading the committed producer first; the disk wins over the stub's framing.

(2) *Never pre-assert a reviewer's ruling:* Do not write "<reviewer> confirms X" in a plan body until that reviewer has actually ruled. Leave it pending: "the Staff Engineer ratification pending — see §Q-N." Pre-asserting a review outcome that hasn't happened inverts the review's purpose and precludes the reviewer from ruling independently.

Sister to "existence ≠ fit" and `§ Verifying Handoff Premises` (broken-today claims need HEAD verification).

**"Copy from upstream" rows mis-classify ~25% of the time — read every such file at its landed SHA before executing.** Plan-stub-vs-landed-disk drift is structural on cross-repo plans: "Copy from X verbatim" is the provisional assumption, not the execution contract. Before the executor runs, read each "Copy from X" file at its actual landed SHA and classify freshly (extend / text-adapt / upstream-specific-replace). The 1-in-4 mis-rate means a provisionally-correct plan will ship wrong code for roughly one file in four without this step.

**Cross-plan amendment discipline: body-edit, not wiki audit-trail.** When a PM-ratified decision in plan A supersedes a decision in plan B on the same branch, grep-and-amend plan B's body in one coordinated commit — a wiki audit-trail entry alone leaves downstream executor briefs on the stale doctrine. Enumerate every surface that carries the superseded claim (sub-decision body, risk row, convergence timeout, wave steps, AC rows) and update them in-place; a single missed surface ships an executor brief that contradicts the ratification.

**Cross-plan amendments need a structural pointer, not just a body breadcrumb — `amendments:` frontmatter list as the durable seam.** When plan A amends a live peer plan B (especially during concurrent EM sessions where plan B is mid-execution), body-prose markers ("**Amended YYYY-MM-DD by <slug>:** …") have real concurrency risk (a peer rebase or mid-chunk recompose can clobber the prose region) AND no programmatic consumer (nothing greps for them). Add an `amendments:` frontmatter list to the parent plan (and its DR if applicable) with one entry per amendment — durable structural pointer, future tooling can enumerate, single well-defined frontmatter region less likely to collide with in-flight body edits. Keep a body-prose marker as a redundant reader-facing breadcrumb. Same shape on DRs: same-day clarification that does NOT change the decision → edit-in-place + `amendments:` frontmatter list (shape A); ≥1-day-later amendment → follow-up DR with `related: [<parent-DR-id>]` (shape B).

## Porting Patterns Carries Source Tokens

When a plan ports logic from a reference implementation (another repo, upstream project, earlier version), the executor inherits env-specific tokens: command names, flag names, path shapes, import aliases, and routing-table entries that were valid in the SOURCE environment but may be wrong or absent in the TARGET. Before dispatching: enumerate all env-specific tokens in the ported block and verify each against the target repo's live state (file tree, routing table, `pyproject.toml`, `package.json`, etc.). A porting plan that doesn't name this verification step is incomplete.

## Consumer Enumeration Before Deleting or Retiring a Shared Artifact

**Trust the grep, not the plan's own enumerated consumer list, before finalizing a delete-chunk's file scope.** A plan chunk that deletes a shared artifact (a JSON/data file, a generated module, a retired code path) must independently grep every importer before finalizing scope — the plan's own stated consumer list is a hypothesis, not an oracle. Empirically, a chunk planned to delete a shared JSON data file listing only one panel as consumer; a second module also imported it and would have broken the build had the import grep not caught it before the delete landed.

**The import grep must cover dynamic imports and test files, not just static imports of the source path.** A static-import grep (`import X from`) misses `await import(...)` / dynamic-import consumers, and misses tests that reach the retired path indirectly (an un-injected pipeline test that exercised the real path only once it stopped being mocked). Before any cutover/deletion plan's consumer-repoint chunks are considered complete, enumerate: (a) every dynamic-import consumer a static grep misses, and (b) every TEST file that reaches the real path being retired — not just the source callers.

## Cross-Repo Port Checklist

- **Import against the host's published API surface**, not against what a peer addon already
  imports. A peer's de-facto import of a host internal is not a contract; the host's published
  surface is.
- **Switching a shell-out to a sibling-owned interpreter is per call site.** A sibling's venv
  carries only the sibling's dependencies. For each call site, run the target module under the new
  interpreter and check it both imports and produces full output — a find-replace across sites
  proves nothing.
- **A plan's "Source" column cites the live producer's artifact**, captured by running the
  producer, not a scout's inferred map of what it emits. Inferred maps get top-level keys wrong.

## Schema Rules Against Existing Artifacts

- **A new required field or cross-field rule on a shared schema** invalidates every existing
  fixture and live artifact of the old shape. Before shipping, grep test fixtures and validate the
  live corpus against the tightened schema; plan substrate checks and coverage checkers do not do
  this for you.
- **A schema for artifacts that already exist** sets `required` to the intersection of what the
  existing population carries; richness belongs to the producer, not the validator. Requiring
  fields legacy artifacts lack recreates a write-guard that fights every edit.
- **A conformance pass spans definition, instances, and tests.** Tightening `required` or an enum
  breaks instances and old-shape tests; validate mirror-source schema copies with a real
  JSON-Schema validator, not by eye.
- **Ownership follows dependency locality.** A precedent like "the consumer shells the producer's
  verify entry" transfers its shape, not its dependency graph — re-derive who owns the op from
  which repo the dependencies actually live in.

**Derive a status predicate from the schema enum, not from what is on disk.** A liveness predicate over roadmap or goal records classifies every value in the kind's schema `status.enum` as live, terminal or intermediate-not-live. An unrecognised value refuses and never defaults to live. A disk census is narrower than the schema: a predicate bound to it would refuse on `achieved`, a goal's normal success state. The roadmap schema also declares two vocabularies on one field, so the predicate must say explicitly whether it reconciles them or refuses to span them.

_Source dated 2026-09-07; only its names were checked against current code._

## Verify-Before-Prescribe Rules

- **Grep a field's declared type before prescribing a rewrite of its value.** A generated enum or
  literal-union field is welded: rewriting it requires opening the upstream enum first. A free
  string is not.
- **"X moved/renamed/changed in vN" is checked against both versions' actual trees.** Source-tree
  scouting mis-frames pre-existing latent bugs as version divergence.
- **A thesis "pattern X causes behavior Y" is verified across every corpus instance of X.** Fixing
  only the obvious loci contradicts the thesis.
- **A shared monotonic counter (a version, a count, a route number) on a concurrent branch is
  computed from disk at integration.** The AC asserts the delta and a range, not a literal another
  session will have bumped.
- **A scout's reading of structure is hypothesis.** Scouts normalize what they read (nested YAML
  rendered as flow maps, one branch traced as the whole behavior). When a plan rests on structure,
  parse the raw artifact or run a planted fixture.

## Plan-Write Checks Against Reality

- **A ratified filter predicate is checked against real data at plan-write.** "Exclude PRIVATE"
  can empty the feature when the emitting repo is itself private. Run the predicate over the actual
  population, and reconcile again at execute time.
- **A pilot spans every routing axis.** A pilot chosen on one axis (glob-only) misses the others
  (kind-keyed routing) and the failures surface at full rollout.
- **Check a sketched mechanism against every AC.** A substrate investigation's mechanism can be
  subtly wrong (an AND gate where an AC needs an authoritative override).
- **"Nothing exposes X" is a coverage hypothesis.** Grep the producing surface (dispatch table,
  registry, handlers) for each named primitive before drafting a greenfield chunk.
- **A cross-repo contract change greps the consumer's vendored copy** (version and the specific
  field) at plan time; the consumer may already have moved.
- **A protective guard names the exact protected path, never its parent.** A guard specified as
  "`$HOME`" when it protects `~/.claude` breaks every legitimate operation under `$HOME`.
- **A teardown's wiring map greps the subsystem's whole vocabulary** — concept names, schema
  columns, env vars, decision topics — not only its executable's filename.
- **Prefer a completeness invariant to an existence check.** A simplification that only checks
  "something is there" can miss the exact failure it must catch (first-writer-wins).
- **A schema for a shapeless population sharing a glob with a typed one** gets a more-specific-glob
  permissive container (`required` empty, `additionalProperties` open) — not a strict schema, which
  forces grandfathering churn, and not a glob exclusion, which `applies_to` cannot express.

## Substrate Reading Discipline

- **Read the enclosing docstring and negative-spec, not just the cited line.** A cited line ("no
  authorization gate here") can sit twenty lines below a "handlers MUST NOT write" rule.
- **When a migration changes what an identity resolves to, grep the assertion about where it
  lives**, not every occurrence of the name; fixtures using the still-valid name are not stale.
- **Before a load-bearing cross-repo chunk, read the sibling's actual contract.** A decision
  adjudicated from the host's architecture alone can be reversed by the sibling's frozen producer
  contract.
- **Draw facade-chunk boundaries from the real caller enumeration**, and map each caller's noun
  (which directory or store it touches) individually rather than by family grouping.
- **A cross-repo contract block follows the producer's conventions and the writer's emitted
  form** (casing, key names, scalar types, identity qualification) — not a consumer's local
  scaffolding, even scaffolding built ahead of the contract.
- **Name schema fields by capability from day one.** A field named after one workflow leaks that
  vocabulary into a general schema; mechanical coverage checks cannot judge naming generality.
- **A vendored-content sha pin and its bundle bytes advance together.** Advancing the pin without
  re-copying leaves a pin naming content that is not on disk; add a byte-identity leg to the
  drift check.

## Re-Export Shim Blast Radius Before Deleting a Vendored Constant

Deleting a constant (or any symbol) from a module requires grepping not just direct importers but ALSO any re-export shim sites — lines with `# noqa: F401` or `__all__` entries that back-compat-re-export the symbol from a transitional shim module. These lines do not show up as "uses" in a naive grep for the symbol name; they show up only when you grep the shim file's body for the constant name. Miss a shim, and consuming code that imports via the shim breaks silently at runtime.

**A re-export shim preserves IMPORTS but not `mock.patch` targets when a symbol's consumer moves.** A module-extraction refactor that leaves a back-compat re-export shim keeps `from old.mod import sym` working — but a test that does `mock.patch("old.mod.sym")` (or `patch.object(alias, "sym")`, or a `mod.sym = …` reset) still patches the *old* binding, while the consumer that moved now reads the symbol from its *new* home. The patch silently no-ops: the test goes green against an un-patched code path. Before any module-extraction / symbol-move refactor, enumerate every `patch("…")`, `patch.object(…, "…")`, and `mod.sym =` reset site for the moved symbol — the import grep does not surface them, and the failure is silent-green. Chain-end (combined-surface) review is the net.

## AC gate degraded to static-analysis: document which direction each half covers

**When a runtime verification gate falls back to static-analysis grep, document the asymmetry explicitly — which direction does the runtime dump cover vs. the grep? Don't mark the AC fully passed if only one half is verified.**

A fallback to static analysis is often correct given substrate constraints (commandlet mode skips certain initializers, hardware ceiling doesn't bind in CI), but the asymmetry must be named. The successor stub's scope becomes clear from the gap: what would prove the other half?

## Asymmetric-defaults framing produces sharper decision documents

**Declare per-layer defaults with explicit override conditions ("KEEP X unless evidence demonstrates Y") rather than balanced surveys — specialists then look for evidence to override defaults rather than justify positions.**
**Why:** A LightRAG synthesis reached "PORT-PATTERNS, single track" cleanly because a DISQUALIFYING verdict tripped a pre-declared override condition. A balanced frame would have produced a "both have merit" table.
**How to apply:** before dispatching research or architecture specialists, write the scope document as `KEEP <default> UNLESS <override condition>`. Asymmetry forces evidence to do work; symmetry invites hedge-anchored synthesis.

## Post-review plan edits need a body sweep, not just a patch

**When a reviewer finding renames a section header, resequences chunks, or restructures a scope, grep the rest of the plan for the old framing after applying the finding — don't trust the reviewer's own pass to surface all residual instances.**
**Why:** A the Staff Engineer sequencing finding was applied to the Sequencing block, but the plan body still said "phase 1 / phase 2" — the enricher inherited the phase split from body text and surfaced it as an open question, requiring the EM to fold a step back in mid-stub.
**How to apply:** after applying any structural reviewer finding (sequencing, scoping, decomposition, rename), grep the plan body for the old terminology and sweep — the reviewer's remit is "apply this finding," not "audit the plan for residual implications."

## Durability Assertions Must Cover ALL Writers of a File

A durability assertion like "this file is never overwritten by X" is only meaningful if X is the ONLY writer. If multiple code paths write the file, single-source coverage is a silently-false durability claim — the un-asserted writer can overwrite at any time. Before writing a durability assertion, grep ALL write-direction patterns (open-for-write, rename-to, shutil.move, os.replace) for the target path. If multiple writers exist, the assertion must cover all of them or be scoped narrower.

## Vocabulary Substitution Must Be Cross-Checked Against Authoritative Glossary

A plan brief that instructs mass-rename of vocabulary tokens (e.g. "rename `foo` → `bar` everywhere") must cross-check the NEW tokens against `CONTEXT.md` or the authoritative glossary BEFORE dispatch. A vocabulary substitution that introduces a non-canonical synonym — or conflicts with an existing term — ships the wrong vocabulary into every file it touches. The check takes one grep and prevents a second sweep to undo the damage.

## Threshold-Table Reachability — Test the Floor Before Shipping

A tier/threshold table that classifies by an "any-criterion-matches" rule with a `>= 0` floor on any criterion silently collapses tier reachability: a `>= 0` floor is satisfied by every input, so any tier resting on it becomes unreachable or swallows the tier below it. When a plan ships a threshold table (severity tiers, confidence bands, score buckets), every non-floor tier's criteria MUST be strictly `>` the floor on each criterion separately — and the plan must include a floor-reachability test: construct the boundary input for each tier and assert it lands in the intended tier, not a neighbor. Don't ship a threshold table whose tiers were never exercised at their boundaries. (This is the same "detect-then-silently-pick is a footgun" failure shape as an unreachable tier — see `coordinator/snippets/deletion-list-hygiene.md` for a related instance.)

## Preference-Order Over Co-Equal Framing — Name the Asymmetry

Doctrine (or a plan's resolution rule) that frames two sources as "co-equal rules" often masks an asymmetric *preference*. When one source is primary and the other a fallback — registry-primary / sibling-fallback, flag-then-env-then-marker-discovery, lockfile-then-floor — say so as an explicit ordered preference. Co-equal framing leaves the consumer to detect-then-silently-pick, and a silently-wrong pick (CPU vs GPU substrate, stale vs fresh registry) surfaces as a downstream mystery rather than a loud resolution error. The plan must state the order and the tiebreak, not present the sources as interchangeable. (This is the same "detect-then-silently-pick is a footgun" failure shape applied to doctrine sourcing rather than runtime resolution.)

## Closure-Gate Circularity — Gate-Condition Must Not Name Its Own Closure-Action

Before shipping any "blocked on X" / "gated on Y" / "closes when Z" language, check the gate-condition against the closure-action for circularity. A gate whose condition names the very work it gates on is tautological — it can never fire (the condition is the action) or it fires vacuously (the action trivially satisfies its own condition). The check: write the gate-condition and the closure-action side by side; if the action *is* the condition (or trivially produces it), the gate is decorative. Re-anchor the condition to an *independent* observable (a PR URL, a flag flip, a downstream test going green) that is not produced by the gated work itself. (A circular gate is appetite-hedging disguised as a dependency.)

## Retirement Premise-Pass — Identify the Real Consumer

**A module's reason-to-exist may be a third party's need — verify the actual consumer before a "field Y now retires module X" deletion.** "Retire X because Y replaces it" plans conflate X's apparent purpose with its actual consumer. The retirement premise-pass must identify X's REAL consumer (grep what actually depends on its runtime behavior), not assume it serves the consolidation's own call sites. Empirically: a WMI-safe `is_windows` field was meant to retire a `platform_shim.py` module, but the shim actually pre-warmed a cached platform check for a *third-party* library's own import-time system call — not the host's own checks. A field covering the host's checks does nothing for the third-party library's internal call; deleting the shim would re-expose a live hang. Bonus: the shim's own cache-warming entry point had zero production callers — the mitigation wasn't even wired.

## Plan-Doc Drift — Re-walk Enumerations After Inter-Plan Decision Deltas

**Plan-doc framing drifts from shipped execution reality; downstream substrate audits catch what upstream reviews miss.** A plan document's stated move-set, deletion list, or ID enumeration can drift from what the executor actually ships — especially when intermediate decisions (polarity reclassifications, follow-up corrections) happen between plan-write and execution.

**Rule:** when polarity, scope, or ID-set decisions land after plan-write but before execution, re-walk every count and enumeration in the plan against the decision delta. The grep tripwire: a plan that mentions a count more than 2× without an audit-trail note explaining the count's evolution is at risk. Pair plan frontmatter `verification_evidence` blocks with "as-of-shipped" snapshots citing the actual shipped commit, not the plan's pre-decision framing.

2026-05-14 example: `§AC-4.2` listed 9 producers as the move-set; R2 polarity audit had reclassified 4 (kept in host) but missed `engine_cvars.py`; the PR-W1c executor independently converged on the correct 6+2 reality. Addon-EM substrate audit caught the drift via correction memo. Without the cross-repo audit, a future re-read of the plan would have asserted the wrong gate shape.

## Gate on the Discriminating Signal, Not the Coarse Aggregate

When a plan gates downstream behavior on a status, color, or rollup that aggregates multiple underlying conditions, gate on the *discriminating* sub-signal instead — the coarse aggregate fires on cases that need opposite handling. **Worked example:** a fresh-state offer was gated on `AMBER`, but `AMBER` fires both on never-indexed (INFO — the offer is correct) *and* on half-indexed-WARN (a real problem the offer would paper over). The fix gates the offer on the never-indexed INFO branch specifically, not the AMBER color. At plan-write time, for any gate keyed on an aggregate: enumerate every underlying condition the aggregate rolls up, and confirm they all want the same downstream action. If they diverge, gate on the discriminating branch.

## Invokable Skill/Command Names Can Collide With Evolving Platform Vocabulary

Empirically, a `coordinator:fan-out` skill collided within days of shipping when "fan out" became native Claude Code dispatch vocabulary, forcing a skill→methodology demotion. A command verb that is also a platform primitive is a latent collision.

## pre-plan substrate check must include today-dated plans and recent git log

Substrate check before invoking `coordinator:plan` must include `git log --since=today` AND `ls docs/plans/<today's-date>*`. Without this check, two concurrent sessions can independently plan the same work. Apply: this check must fire before Branch B scouts, not after.

**`source_memo:` cross-check — for a plan that actions a cross-repo memo.** Filename + `git log` collision detection misses the case where two sessions route plans from the *same memo* under different slugs — two sessions can realize the same accepted memo because nothing cross-checked `source_memo` at plan-write time. When the plan carries (or will carry) a `source_memo:` frontmatter pointer, additionally grep every plan for a sibling citing the same memo basename — `grep -l "source_memo:.*<memo-basename>" docs/plans/*.md` plus a body-mention fallback — and surface any hit to the PM before drafting. This fires in the same Branch B.0 pre-flight as the filename/`git log` checks, before scout/reviewer dispatch. **Residual:** catches plan-routed collisions only; commit-only / `inline` realizations leave no plan carrying `source_memo:` and are instead guarded by the memo claim-lock at pickup time plus the archived `realized_by` claim-of-record.

**Key the collision grep on the shared `deliverable_id` / predecessor-spinoff path, not `source_memo` alone.** One deliverable can be entered via N batons — a cross-repo memo, a spinoff handoff, a plain predecessor handoff — and `source_memo` is only one of them. A Branch B.0 grep keyed solely on `source_memo:.*<memo-basename>` misses the case where the peer session picked up the *spinoff* (a different `source_memo`, or none) for the same deliverable. Extend the pre-flight to ALSO grep every plan for the shared `deliverable_id` and the shared `predecessor_handoff` / spinoff path — not just the memo basename. Root: the deliverable identity is the invariant across batons; the memo is not. Empirical case: two sessions realized the same `dlv-*` deliverable — one via the spinoff handoff directly, one via a re-sent memo — and the memo-only grep let the collision slip to prior-art-check time, after a full plan + two sidecars were already authored.

## regression-net-before-refactor must plan test-env injection mechanism

A regression-net-before-refactor plan must declare the test-env injection mechanism alongside the test, not leave it for mid-execution discovery. For hardcoded→discovered refactors, the injection mechanism (e.g., env var, monkeypatch, fixture override) must be specified in the plan before the executor brief is written. A mid-execution BLOCKED on "how do I inject the test value?" is a plan-authoring failure. Apply: for any refactor plan, add a "test-env injection: <mechanism>" line to each chunk that writes tests.

## Defense-in-Depth Framing — Deliberate Overlap, Not Necessary-and-Sufficient

Defense-in-depth contracts are "deliberate overlap" — NOT "necessary AND sufficient." The framing "necessary AND sufficient" implies orthogonality that layered defenses rarely have and invites future layer-removal ("we already cover that"). The correct framing is "compose with deliberate overlap." Apply: when documenting layered defenses (multiple validators, schema + runtime check + test), describe them as "deliberately overlapping" rather than "necessary AND sufficient."

## Couple Two Halves at the Test, Never at Runtime

When a producer's output must stay consistent with a downstream artifact (a policy, partition, or mapping file), do not plan a write-time assertion in the producer's write path. "Assert it at write time" reads as rigour and is fragility: it makes the producer depend on the downstream artifact being complete, so a stale or incomplete policy file stops data landing. That inverts the responsibilities (the store records what the source says; the policy artifact decides who sees it), and a policy gap becomes a data-loss event, unrecoverable when the upstream corpus cannot be re-pulled. It also puts a downstream artifact's completeness on the producer's critical path, the coupling both sides' anti-scope sections usually exist to prevent.

**Rule:** plan a reconciliation TEST instead. It reads both sides and asserts the set relationship (every distinct key the producer can emit has a row in the consuming artifact). It fails loudly on exactly the condition the write-time check would catch, at a cadence gate rather than in the ingest path, and it cannot block a write. Case: a registry ticket table gaining a project-key column against a partition artifact mapping keys to buckets; a missing partition row is a fail-closed hole that surfaces as a quiet wrong answer, and a test is the someone looking.

## Sizing from inside an investigation under-counts execution scope 2-3x

Scope numbers derived from inside an investigation or spike systematically under-count execution cost by 2-3×. Investigation-resolved scope reflects the planner's mental model, not the executor's cost. Apply 2× multiplier to any scope estimate that came from a spike, OR dispatch a scope-scout before writing the plan. Apply: never take a spike-derived "it's just N files" estimate at face value; budget for 2× to 3× actual.

## AC criteria drift from what executors write — reconcile at execute-time

Plan-pre-named AC criteria drift from what executors actually write. Reconcile AC criteria at execute-time Phase 1 (before dispatching) by grepping the actual test file or deliverable path for the expected content. Apply: always confirm AC criteria are satisfied on disk before treating them as done.

**Rule (Branch C skill-scaffold checklist item):** when naming a new invokable skill/command, prefer a collision-free verb and re-check against current platform primitives at the time of authoring. Platform vocabulary evolves post-ship — a name collision that didn't exist at creation may appear at any future Claude Code release. The only resilient defense is to avoid platform-verb-shaped names at the outset.

## Load-bearing numeric ceilings must declare a growth model or fixed-ceiling justification

**Rule (Branch C checklist item):** when a plan introduces a numeric ceiling — RSS budget, capacity cap, timeout, retry count, allocation limit — it must declare EITHER (a) the growth model (inputs + function shape + recalibration trigger) OR (b) the architectural reason a fixed ceiling is correct here (physical hardware limit, protocol constant, user-facing UX bound). A bare integer constant in a ceiling position with no declared rationale is a P1 by default.

The Staff Engineer's review lens checks for this at plan-review time. (Empirically, two independent ceilings surfaced the same defect class within weeks of each other — the recurrence is what promoted this from a nitpick to a standing rule.)

## VERBATIM / Spelling-Lock Blocks Must Carve Out Standard Capitalization

When an executor brief locks the spelling of a token or phrase ("write `my-service-name` exactly, do not paraphrase"), the lock over-applies if it forbids the executor from capitalizing the token at sentence-start or in a heading. A spelling-lock is about *token identity*, not *casing*: the brief MUST carve out standard English capitalization (sentence-initial, title-case headings) so the executor isn't forced to write a lowercase token mid-prose where grammar demands a capital. State the lock as "preserve this exact token, applying normal capitalization at sentence boundaries" rather than a flat verbatim mandate.

## Cluster decomposition — group by space-adjacency, not plan-capacity

When breaking a multi-entry corpus (lessons batch, audit findings, retrofit list) into plans, the grouping axis is **space-adjacency** — shared problem-space, solution-space, or codebase region. NOT plan-capacity (how many entries fit). NOT chronology. NOT severity bucket.

Heuristic: the EM holds one mental model per plan. Two entries belong in the same plan when reasoning about one requires loading the same context as reasoning about the other. Empirically calibrated at the 2026-05-27 Pass-2 C-Bucket fresh-run: 34 code-surface entries decomposed cleanly into 7 clusters (+ 2 held condition-gated). One mega-plan failed (EM context overflow); one-plan-per-entry failed (no reuse of substrate reads).

Condition-gated holdouts are a legitimate fourth outcome, distinct from backlog-hedging: an entry is held when its dispatch is gated on an observable not yet present (an in-flight refactor, a pending review, a missing reproduction). Gate criteria must be calendarable.

## Synthesizer discipline — read-in-full before append

Plan synthesizers and reviewers applying their own findings read the target wiki in full before writing. The 2026-05-27 Pass-2 S1/S4 sprints both surfaced a recurring failure mode: 6/N (S1) and 8/N (S4) of assigned entries were ALREADY-COVERED by a morning sprint. Appending without reading produces guide drift — each cycle subtly rewords existing prose and the wiki bloats without new information.

**Rule.** Before any ADD_SECTION / UPDATE_SECTION op, the synthesizer Reads the target wiki in full and emits a per-nugget disposition: NEW / ALREADY-COVERED / SUPERSEDES-EXISTING. Phase 2 outputs include disposition manifests for exactly this reason — coverage contract is enforced at the seam, not after the fact.

## Execution Handoff

<!-- Review: code-reviewer — this section restated the authorization convention, hashing recipe,
     and write-bar nearly verbatim from the doctrine wiki (~70 lines), the exact drift risk
     `plan-execute-session-split.md`'s own § Pinned Conventions warns against for consumer
     surfaces. Trimmed to a cite; the two-option decision list is kept because it's pedagogically
     useful in-context. -->

**Default: a fresh/parallel session executes the plan, not this one.** After the plan is reviewed
(or review is explicitly skipped), the EM writes an execution handoff via `/handoff` and stops —
writing (or a successor picking up) the baton is itself the authorization, so no separate PM
"approve execution" exchange gates it. A fresh session picks it up and runs `/execute-plan`, which
mints the authorization-of-record from its own invocation. See
`coordinator/docs/wiki/planning/plan-execute-session-split.md` for
the full rule, the authorization-stamp fields, the canonical hashing recipe (content-binding via
`execution_authorized_sha`), the write-bar, and the two sanctioned exceptions (`/autonomous`,
token-economics carve-out) — this file does not re-derive that mechanism detail.

**"Plan reviewed and saved to `docs/plans/<filename>.md`. Execution options:**

**1. Parallel Session (default)** - `/handoff` for a fresh session to run `/execute-plan`, which
mints `execution_authorized_*` on the plan from its own invocation — batch execution with
checkpoints, full context budget

**2. Executor-Driven (this session, carve-out)** - I dispatch Executor agents per task following
`docs/wiki/dispatching-parallel-agents/delegate-execution.md`, code review via `/review-code` between tasks, fast iteration — the
token-economics carve-out, permitted ONLY when ALL of the following countable bounds hold: (a) NO
auto-compaction has occurred in this session yet, AND (b) the plan's task-spine is ≤ 3 tasks
(single-phase plans qualify), AND (c) the EM logs the carve-out to the flight recorder with the
measured plan-size + compaction-count. "Feels fine" / unmeasured judgment is explicitly disallowed —
if any of (a)-(c) fails, default to Parallel Session (handoff). This carve-out is ENFORCED (not just
documented) at `/execute-plan`'s session-freshness gate — see `skills/execute-plan/SKILL.md` Phase 1
step 3. See `coordinator/docs/wiki/planning/plan-execute-session-split.md` for the full rule.

**Which approach?"**

**If Parallel Session chosen (default):**

- Write an execution handoff via `/handoff`; stop
- New session picks it up via `/pickup` and uses `/execute-plan`, which mints the plan frontmatter
  `execution_authorized_by`/`execution_authorized_at` from that invocation

**If Executor-Driven chosen (carve-out):**

- Follow `docs/wiki/dispatching-parallel-agents/delegate-execution.md` to dispatch Executor agents
- Stay in this session
- Fresh Executor agent per task + code review via `/review-code`

## Doctrine-Prose Change AC Pattern

**Rule:** for a plan whose deliverable is a doctrine change (a wiki section, a CLAUDE.md rule, a skill-body amendment) with no executable harness, anchor ACs to the specific text invariants the doctrine ships — the doctrine text IS the deliverable. Do not author behavior-fixture AC criteria for a change that ships no executable surface.

For any real I/O side-effect the doctrine change triggers (e.g., a foldering migration, a renamed script), include an AC criterion that can be verified against the file-system contract. Runtime behavior with no harness belongs in reviewer-judgment criteria, marked as such.

**Why:** the 2026-06-18 /distill reshape plan's ACs initially named behavior fixtures that have no test rig — the distill pipeline isn't fixture-tested. The honest, verifiable criteria were the specific invariant text in the shipped docs plus a real regression script for the 102-file foldering migration.

**Shape:** doctrine-change plan AC table has:

- Criteria for the specific text invariants the doctrine ships (verifiable by grep)
- Criteria for concrete filesystem side-effects the change introduces (verifiable by script)
- Reviewer-judgment criteria for runtime behavior or semantic quality assessments
