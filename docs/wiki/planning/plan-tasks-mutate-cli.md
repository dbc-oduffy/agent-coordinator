---
title: "plan.tasks.mutate — coordinator-plane contract for the shipped engine mutation op"
---

# `plan.tasks.mutate` — the Tier-1 typed writer for the `## Tasks` plan-spine

`plan.tasks.mutate` is the coordinator-plane contract for the shipped, registered engine op that
mutates a plan's `## Tasks` spine — the verb surface, invocation shape, and error-envelope
semantics that coordinator-side callers author against.

## What this contract is

`plan.tasks.mutate` is a **shipped, registered engine op** (`coordinator_core/ops/plan_tasks_mutate.py`,
`@register_op`) that mutates the `## Tasks` machine-parseable plan-spine — the single
` ```yaml plan-tasks ` fenced block that lives directly under a plan's `## Tasks` heading, schema
`coordinator/schemas/plan-tasks.schema.json`. This wiki is the **coordinator-plane half** of the
contract: the verb surface, invocation shape, and error-envelope semantics that coordinator-side
callers author against. It does not specify the engine's internals.

**Who consumes this contract:**

- **Callers of the read path** — read spine state the CLI mutates.
- **The Workflow-sidecar emitter** (`coordinator_core.ops.dispatch_emit`, op `dispatch.emit`) — a
  generator over the same spine, deriving its wave-map from the per-task
  `writes:`/`writes_under:`/`consumes:` spine fields (legacy `reads:` orders exactly as
  `consumes:` does); `reads_at_head:` never orders.
- **review-integrator** — **not** a consumer. The integrator does not drive this CLI; plan-spine
  findings take the `Edit` path (the scalpel apply path is retired).
- **Operator-facing docs** — document the CLI for human/agent operators.

Today, the `## Tasks` spine is ALSO mutated by free-form `Edit`/`Write` at the Tier-2 prose seam
(`canonical-artifact-shapes.md` § Warn-Not-Block) — that path remains valid; see § Tier posture
for how it coexists with (never is replaced by) this CLI.

## The core verbs

`plan.tasks.mutate` is **one op, multi-verb** — a single entrypoint dispatching on a `verb`
field in its params. Universally required: `verb`, `plan_path` (must resolve under
`<worktree>/docs/plans/`), non-`None` `repo_root`.

| Verb | Required params | Optional |
|---|---|---|
| `add-task` | `task` (dict, non-empty `id`) | — |
| `stamp` | `updates` (non-empty list of `{"id": ..., <field>: <value>, ...}` dicts) | any non-reserved field |
| `resolve` | single-row: `id` + `disposition` (`open`/`coded`/`spun_off`/`backlogged`/`wont_do`); batch: `resolves` (non-empty list of the same shape) | `disposition_ref`, `disposition_detail`, `case_against` — conditionally required per disposition |

`resolves` wins when both shapes are present; single-row is a batch of one. The verbs `set`,
`defer` and `undefer` do not exist — `stamp`'s arbitrary-field update covers all three; a caller
that wants those semantics issues `stamp` with the relevant field.

The op also carries further verbs: `reopen`, `depends-on`, `note`, `evidence-append` (params `id`,
`text`; the way a leg's evidence, live checks included, is recorded — a hand-written evidence file
is never read), `em-discharge`, `premise-record`, `clear-gate` and `observation-receipt`. They
share the invocation and envelope below; the op's parameter errors name the field set each one
accepts.

**`stamp` is one atomic `locked_rmw` transaction across the whole `updates` batch** — not N
separate transactions. The engine validates that all ids exist *before* mutating any of them; if
any id is absent, the whole transaction aborts and no row is touched.

**Reserved-field refusal.** `stamp` refuses its whole batch, pre-lock, if any entry names
`disposition` / `disposition_ref` / `disposition_detail`, offering `--verb resolve` instead.
Those three fields are `resolve`'s surface exclusively — this is what stops `stamp` being a side
door around `resolve`'s PM-approval gate.

**`add-task` duplicate `id` is a fail-loud error, not a silent no-op** — an explicit
id-membership test, not post-mutation schema validation.

**A late `add-task` row checks open rows first and declares `depends_on`**
(`A-LATE-PLAN-ROW-CHECKS-OPEN-ROWS-AND-DECLARES-DEPENDS-ON`). After a halt (`workflow.revise`, then
`add-task`): (1) read the plan's open rows; if one already registers the requirement, `stamp` that
row instead of adding a duplicate. (2) A new row declares `depends_on` (object form, `chunk` +
`gate_kind`) on every row that creates or edits a path it writes; without the edge the engine may
run it first, as a late row editing a file can run ahead of the row creating it.

## Invocation

```
python3 -m coordinator_core.invoke plan.tasks.mutate '<params-json>' --repo <path>
```

via the generic op-dispatch entrypoint `coordinator_core/invoke/__main__.py` — the same
entrypoint `handoff.transition` rides — plus a `--params-file` transport for larger param
payloads. `plan.tasks.mutate` is a registered op on the engine's op-dispatch registry, exactly
like `handoff.transition`.

`<params-json>` carries the verb and its arguments per the verb table above. The real caller
path is the shipped CLIs, which live in the engine's `coordinator/bin/`:

- `plan-tasks-resolve`
- `plan-tasks-stamp`
- both call `cc_invoke.route_mutation(op, params, repo_root, legacy_fn)` from
  `coordinator/bin/lib/cc_invoke.py`

PATH exposure is via generated forwarders in the settings home's `bin/`
(`plan-tasks-{resolve,grouping-digest}`), which resolve the engine's `coordinator/bin/` and exec
the CLI.

**There is no `plan-tasks-add-task` CLI.** Shipped bin surface: `plan-tasks-resolve`,
`plan-tasks-stamp`, `plan-tasks-grouping-digest.py` (+ `.cmd` siblings). `add-task` is invoked
through the generic entrypoint.

## Error-envelope contract

Two shapes, and the failure shape carries `error`, not `message`:

**Success:**

```json
{"exit_code": 0, "applied": true, "message": "<human-readable text>"}
```

(a `warnings` list is present only when non-empty: it names a pre-existing schema-invalid row
this call did not touch.)

**Failure:**

```json
{"exit_code": 1, "applied": false, "error": "<human-readable text>"}
```

Only exit codes 0 and 1 come from this op.

**The failure shape carries its human-readable text under the `error` key, NOT `message`.**
This is the single most important gotcha in the contract — a caller that reads `message`
unconditionally will get `None`/`KeyError` on every failure path.

**Coordinator callers gate on `exit_code == 0 && applied == true`.** Any non-zero exit is a
hard error the caller must surface, never swallow — read the human-readable text from `error`
on that path, from `message` on the success path.

### Abort taxonomy — every abort is zero-write

An abort raises inside the mutate closure, is caught at the verb boundary, and is converted to
the failure envelope. The aborting conditions:

- Unknown row id (`stamp`, `resolve`).
- Malformed spine: more than one fence, or a fence not adjacent to `## Tasks`.
- Absent spine. **`add-task` differs** — it synthesizes the section.
- Body not a YAML list.
- Schema-invalid result row.
- Duplicate id within one `updates` batch.
- Duplicate id on `add-task` — an explicit id-membership test, NOT post-mutation schema validation.
- Missing plan file.
- Lock timeout.
- Path escapes `docs/plans/` — a dedicated exception, raised pre-lock rather than overloaded onto
  the abort type.

This predictability is a property callers may rely on to distinguish failure modes rather than
treating every failure as an opaque bail-out. No current caller does.

## Idempotency — `applied == true` does not mean a write happened

`stamp` performs no equality check at the handler: it assigns `row[field] = value`
unconditionally and sets `applied = True` regardless. The no-write happens one layer down, in
`coordinator_core/locked_write.py`'s `locked_rmw`: byte-identical `new_text` returns without
writing (no mtime churn).

**Net contract: stamping a field to the value it already holds returns
`{"exit_code": 0, "applied": true}` while touching neither content nor mtime.** Pinned by the
op's `test_stamp_no_op_no_write`.

**A caller needing to distinguish a real write from a no-op cannot use `applied` for that — it
must re-read the row itself.**

## Tier posture (LOAD-BEARING)

`plan.tasks.mutate` is a **Tier-1 typed seam that sits ALONGSIDE** the existing Tier-2
warn-only hand-edit path documented in
`coordinator/docs/wiki/schema-and-validation-contracts/canonical-artifact-shapes.md § Warn-Not-Block Enforcement Posture`. It
is an **additional, stricter** writer — never a replacement gate.

**Hand-edits to `## Tasks` remain valid and warn-only.** The Tier-2 `validate-frontmatter-schema.js`
hook still governs free-form `Write`/`Edit`/`MultiEdit` on the spine: default WARN
(`additionalContext`, never `permissionDecision: deny`), the write proceeds, the agent sees the
gripe. `plan.tasks.mutate` does not change that behavior for hand-edits, and it does not
supersede it. **No future EM may treat hand-edits to the spine as blocked or deprecated on the
strength of this CLI existing.** This instantiates `canonical-artifact-shapes.md`'s two-tier
model on a new artifact; it does not introduce a new posture.

## Authorization: per-row bool vs plan-level grouping

Closing a row (`resolve` to a CLOSED disposition — `spun_off`/`backlogged`/`wont_do`) is a scope
decision, and the CLI's own authorization check is keyed off which kind of plan the row lives on —
not off the `stamp` verb, which merely writes a field:

- **LEGACY plan** (frontmatter carries no `grouping_approvals` key at all): `resolve` checks the
  row's own `pm_approved is not True` and refuses the write otherwise. This is the original
  per-row bool, read-tolerated exactly as it always worked — unchanged, not weakened. Its refusal
  is subject to the honesty rule below: it names the field and what stamping it asserts.
- **GOVERNED plan** (frontmatter carries a `grouping_approvals` key — bare presence is the whole
  discriminator, no version conjunct): `resolve` never consults the row's own `pm_approved` field.
  It derives the row's grouping from the disposition it is about to write (`do` = `open`/`coded`,
  `defer` = `spun_off`/`backlogged`, `ruled_out` = `wont_do`), reads that grouping's block in the
  plan-document frontmatter, and refuses unless the block reads `status: approved` **and** its
  digest matches a fresh recomputation over the membership this write would produce. A `stamp`
  call setting `pm_approved: true` on a governed plan's row changes nothing about whether that row
  can close — the field is simply not part of the governed predicate. Ratifying a cut on a governed
  plan is a plan-document-level act, not a per-row `stamp`.

**Why the offer is gone — and where that reasoning stops.** A bypass offer would let `resolve`'s
refusal hand over its own remedy as a literal command:
`--verb stamp --updates '[{"id": "<id>", "pm_approved": true}]'` — letting the same agent the gate
is meant to constrain satisfy it unilaterally, one command later. No such offer exists. On a
**GOVERNED** plan `resolve`'s refusal names the
grouping and its current status and says to go get the PM's assent — it prints no command, because
no command from inside the session can grant a PM's assent. A gate whose refusal message prints its
own bypass is a gate with its key taped to the door; removing the print does not weaken the gate,
it removes the escape hatch.

**The legacy branch is an honesty layer, not a mechanism layer, and its refusal must say so.**
On a legacy plan `pm_approved` is a per-row boolean inside the agent's own reach — one `stamp`
call away — so "there is deliberately no command that satisfies this from inside the session" is
false there, and a refusal asserting it removes the field's *discoverability* while leaving its
*availability* untouched. The whole yield of that falsehood falls on the honest party: an EM
holding a real PM ruling reads impossibility and takes a divergence, leaving a row reading `open`
that the PM closed. **A legacy-branch refusal therefore names `pm_approved` and states what
recording it asserts** — that the PM ratified this specific cut, on the record — so
self-certification is a lie an agent has to tell rather than a door it cannot find. That assertion
sentence leads; the field (and any trampoline over it) may be named after it, never instead of it.
The governed contract keeps the mechanism-layer protection the digest gives it; legacy plans get
the same protection at the honesty layer, which is the strongest thing a self-settable field can
carry. Retiring the legacy branch entirely — migrating legacy plans onto `grouping_approvals` so
the governed contract is the only contract — remains the eventual direction, but no scope cut is
blocked waiting for it, and touching a legacy plan forces no migration.


## Pinned decisions

- `add-task` duplicate-id is a fail-loud error, never a silent no-op.
- Multi-id `stamp` is one atomic `locked_rmw` transaction, never N separate transactions.
- `plan.tasks.mutate` is a registered op on the engine's op-dispatch registry, the same registry
  `handoff.transition` lives on — not a standalone script.

## Companion doctrine — the shared parser-locate invariant

`coordinator/docs/wiki/planning/writing-plans.md § Machine-Parseable Task Spine` is the authoring-side
companion doctrine to the engine's fenced-block locator — both document the
**same parser-locate invariant**: exactly one fenced code block with info-string
` ```yaml plan-tasks ` directly under the `## Tasks` heading; zero blocks or more than one is a
defined error. `writing-plans.md` documents this from the authoring side (how an EM writes a
compliant spine, what `plan-coverage-checker` and the deferred-harvest CLI each do on a
zero/multi-block violation); the engine's locator enforces the same locate-rule from the mutation
side. A reader who lands on either doc should be pointed at the other.

### Locate-rule fail-open traps any implementation must avoid

The parser-locate invariant is easy to state and easy to implement **fail-open**. Two bugs found in `coordinator-harvest-deferrals` are the canonical traps — any block locator over this spine must not reproduce them, because on this surface a mislocate does not just warn, it **silently drops rows the harvest exists to preserve**. The harvest's own eligibility predicate splits by plan kind: on a LEGACY plan (no `grouping_approvals` block) it is the bool pair named below, `deferred:true && pm_approved:true`, read-tolerated exactly as before; on a GOVERNED plan it reads the approved `defer` grouping's digest instead, because a per-row bool carries no PM provenance on a governed plan at all. The traps below are stated in the legacy vocabulary they were found in — the locate bug is identical either way, since both predicates read the same fenced block:

1. **Literal-fence miscount (comment collision).** Counting occurrences of the literal string `` ```yaml plan-tasks `` matches BOTH the real column-0 fence AND the `## Tasks` plan-template guidance comment that quotes the fence syntax in prose — yielding a false `>1 block` count and skipping the harvest at exit 0. Anchor the block detector to **column-0 fences** (`^```yaml plan-tasks$`) or strip HTML comments before counting.
2. **Prose-intro skip.** Locating the spine only when the fence sits *directly* under `## Tasks` (blank lines / HTML comments tolerated, prose not) trips the "non-blank content between heading and fence" guard on a plan with an intro paragraph between the heading and the fence — a common, `plan-coverage-checker`-accepted authoring shape — and skips with a warn + exit 0. Tolerate intro prose (or fail **loud**, never fail-open) when the fence is present-but-not-adjacent. A deferral-carrying plan in that shape would drop rows silently.

The unifying rule: on the deferral-harvest path a locate ambiguity is a **fail-loud** condition, never a warn-and-skip — the whole point of the harvest is to be the fail-closed backstop against dropped PM-approved deferrals.

## Negative-spec

- **Do not** treat this CLI as replacing or deprecating Tier-2 hand-edits — see § Tier posture.
- **Do not** read `message` on the failure envelope path — the failure shape's text is under
  `error` (§ Error-envelope contract).
- **Do not** gate re-apply-safety logic on `applied` alone — it cannot distinguish a real write
  from a no-op (§ Idempotency).
