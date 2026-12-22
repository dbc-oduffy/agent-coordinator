---
name: plan
description: Draft or resume decision-weight plans for engine-routed work.
description-budget: 260
version: 1.0.0
prerequisite:
  - agent:prior-art-checker
  - skill:coordinator:review
allowed-tools: ["Read","Write","Edit","Bash","Grep","Glob","Agent","Skill","AskUserQuestion","TaskCreate","TaskUpdate","TaskGet","TaskList"]
---

# coordinator:plan

**Trigger:** the engine routes work to planning or the PM explicitly asks to draft a plan. Apply Branch A before drafting.

**Not for:** SKILL.md authoring (`plugin-dev:skill-development`); plan review (`coordinator:review`). **A new skill/agent scaffold is Branch B, not architectural-tier**, which needs one of four positive criteria: cross-system-irreversible, multi-stakeholder, security/privacy boundary, naming-collision-with-product-policy.

The engine resolves the route first; Branches B-C and the Exit terminals come from `plan-assemble brief` (segments: `coordinator/skills/plan/residue/`). Executor BLOCKED on drift → `references/executor-blocked.md`; drafting going sideways → `references/mid-plan-friction.md`.

**Dispatch authorization — invoking this skill IS the request.** Its dispatches are constitutive steps, so a harness line permitting dispatch "unless the user requested it" is satisfied here, not overridden. The rule attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (per-session cross-repo-commit assent (general-work and Group EM sessions are exempt), ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

---

## Branch A — Triage: should I plan, and at what altitude?

**Arrival split.** Resume a live fire or existing plan through its recorded route.

- _New work, including confident XS, sizing-only or research-only?_ → Follow the warp-ask entry and receipt instructions in the loaded peer block under [When the PM addresses you as EM](../../templates/unimatrix/peer-doctrine.md#when-the-pm-addresses-you-as-em).
- _An incoming sizing-object is present?_ → Conform to its `route`. The D5 shape-entry gate still wins.
  → Continue an unstarted `dispatch`, `spec-dispatch` or `plan` via its existing sizing. In Claude Code use `Workflow({name: "coordinator:engine-ask", args: {sizing: "<path>"}})`. **Engine refusal** → reconcile the same run and follow its remedy. If recovery authorizes local drafting after confirming no live fire, cite `intent`, `estimate`, `appetite` in B.0, then **Branch B**. **Via the return edge** → **Branch C**.
  → **`route: spec-dispatch` is the S lane** (`scope_mode: spec-dispatch`; light terminal). **OWES** full Branch B, the concurrent-session pre-flight, the cross-plan conflict scan, the pre-dispatch `plan-reviewer` pass, both `scaffold-plan` points. **SKIPS** Branch C and the Opus plan review. **NEVER skips** scoped-commit discipline or ask-before-external-action.
  → **`route: shape` / `roadmap` / `pm-decision`** → **plan is not the room**: route to `coordinator:shape` or `coordinator:roadmap-planning`, or surface the choice.
  - **Routed continuations.** The baton must cite a `sizing_object` or a plan via `origin_plan_id`/`plan_ids`/`deliverable_id`. Every citation must resolve. Drafting requires routed sizing on disk (`A-BATON-IS-NOT-A-SIZING-ARTIFACT`).
- _Routed work with implementation-only ambiguity?_ → Harness Plan tool inline.
- _Routed plan with a PM session axiom?_ (a directive naming the work, not a question about it) → **Branch B** without re-litigating.
- _Routed PM-handed pickup whose handoff prescribes a plan?_ → **Already authorized; do NOT ask "want me to plan?".** A T3 spinoff *fork* stays separately PM-gated. **Branch B**.
- _Routed work where the PM is in exploration mode, problem-shape is unconverged, or the EM detects it is guessing at the problem?_ → Propose `coordinator:shape` **before** plan.
- _Routed cross-repo plan whose shared contract is itself the unknown, even when a handoff says "ready to execute" / "XS"?_ → **Branch B.** A *memo* (one ask) does not escalate. A multi-wave plan that sends a memo re-reads it at each wave boundary (`A-MULTI-WAVE-PLAN-NEVER-RE-READS-ITS-OWN-SENT-MEMOS`).
- _Non-trivial routed plan?_ (multi-file, new abstraction, cross-system, scaffolds an agent/skill, reverses prior teardown, touches shared schema) → **Branch B** over the COMPLETE problem set; ADR, lineage and docs chunks go under a non-empty `## Distill pass`, not execution-wave rows.
- _Architectural-tier?_ (the four positive criteria above) → surface to PM: *"this looks architectural — propose `/staff-session`, want me to draft the brief?"* Wait.

Consult `coordinator/docs/wiki/planning/record-corpus-consultation.md` before drafting.

---

## Exit — Route-Selected Terminal

_Condition: body drafted and saved to the scaffold's path; the inbound sizing route selects the terminal._

`DELIVERY-MEANS-IT-RAN-END-TO-END` (`wiki/planning/wiring-table.md`): a plan with a runtime seam declares `wiring:` (wired, not_built, blocked, off_route; `built_path`, `runs_evidence`, `consumes`, `produces`); each `produces` names its consumer and the delivering row's `acceptance:` the LIVE-PATH RUN command, else the plan is refused.

For late rows (`A-LATE-PLAN-ROW-CHECKS-OPEN-ROWS-AND-DECLARES-DEPENDS-ON`): `stamp` an open row that already registers the requirement instead of adding one; a new row declares `depends_on` (`chunk`, `gate_kind`) on every row editing a path it writes.

**The plan file MUST be produced and committed via `scaffold-plan`, not hand-authored.**

**Point 1 — scaffold.** `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-doc-new.exe" --type plan --title "<title>" --sizing-object "<path-to-the-routing-sizing>"` (`${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`); `--sizing-object` is hard-refused without it and writes the reverse edge onto the cited sizing. `Read` the returned path first.

**Point 2 — commit** the moment the body is saved, *then* review, per `snippets/scoped-commit-route.md` — pathspec exactly the plan path, subject `plan(<slug>): draft`.

---

## Test Surface

`test_plan_sizing_trampoline_gate.py` checks first-branch intake, the submit target and scaffold `--sizing-object`.
