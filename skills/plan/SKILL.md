---
name: plan
description: PM planning trigger, decision-weight multi-file/cross-system/reversed prior. Size first if unsized
description-budget: 260
version: 1.0.0
prerequisite:
  - agent:prior-art-checker
  - skill:coordinator:review
allowed-tools: ["Read","Write","Edit","Bash","Grep","Glob","Agent","Skill","AskUserQuestion","TaskCreate","TaskUpdate","TaskGet","TaskList"]
---

# coordinator:plan

**Trigger:** work carrying decision weight (multi-file, new abstraction, cross-system, scaffolds agents/skills, reverses a prior decision) OR the PM typed *"write a plan"* / *"break this down"*.

**Not for:** SKILL.md authoring (`plugin-dev:skill-development`); plan review (`coordinator:review`). **A new skill/agent scaffold is Branch B, not architectural-tier**, which needs one of four positive criteria: cross-system-irreversible, multi-stakeholder, security/privacy boundary, naming-collision-with-product-policy.

The engine resolves the route first; Branches B-C and the Exit terminals come from `plan-assemble brief` (segments: `coordinator/skills/plan/residue/`). Executor BLOCKED on drift → `references/executor-blocked.md`; drafting going sideways → `references/mid-plan-friction.md`.

**Dispatch authorization — invoking this skill IS the request.** Its dispatches are constitutive steps, so a harness line permitting dispatch "unless the user requested it" is satisfied here, not overridden. The rule attaches to skill entry and dissolves no PM-authored gate: keyword-gated skills gate entry, and every gate a skill names for itself still binds (per-session cross-repo-commit assent, ask-before-external-action, any other this skill's own body names). Tripwire: `UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`.

---

## Branch A — Triage: should I plan, and at what altitude?

Consult `coordinator/docs/wiki/planning/record-corpus-consultation.md` first.

- _An incoming sizing-object is present?_ (the EM is picking up a sizing-routed baton citing one) → **Conform, don't gate** — per its `route`; the D5 shape-entry gate still wins.
  → **Fresh inbound, any route the engine carries** (`dispatch`, `spec-dispatch`, `plan`) → `Workflow({name: "coordinator:engine-ask", args: {sizing: "<path>"}})`, the single submission. **Engine refusal** → cite `intent`, `estimate`, `appetite` in B.0's restatement, then **Branch B**. **Via the return edge** → **Branch C**.
  → **`route: spec-dispatch` is the S lane** (`scope_mode: spec-dispatch`; light terminal). **OWES** full Branch B, the concurrent-session pre-flight, the cross-plan conflict scan, the pre-dispatch `plan-reviewer` pass, both `scaffold-plan` points. **SKIPS** Branch C and the Opus plan review. **NEVER skips** scoped-commit discipline or ask-before-external-action.
  → **`route: shape` / `roadmap` / `pm-decision`** → **plan is not the room**: route to `coordinator:shape` or `coordinator:roadmap-planning`, or surface the choice.
  → **plan requires a sizing-object and trampolines back without one.**
- _No sizing-object, and this ask has not been through the lobby — **whatever its provenance**?_ → **STOP. Do not enter Branch B. Invoke `coordinator:sizing` directly**; never ask permission to size. On return: **`plan`** → Branch B; **`spec-dispatch`** → Branch B at S-lane weight; **`dispatch`** → submit `engine-ask`; **`shape`/`roadmap`** → the named room; **`pm-decision`** → surface the exits.
  - **Anti-gaming.** Satisfied only by an artifact on disk in `state/sizings/` citing this ask (`A-BATON-IS-NOT-A-SIZING-ARTIFACT`).
  - **Carve-outs — exactly two, no more.** (1) A continuation whose baton **cites** routed work (a resolving `sizing_object`, or a plan via `origin_plan_id`/`plan_ids`/`deliverable_id`); every citation must resolve. (2) The express lane never reaches `plan`.
- _Trivial?_ (single-file change, no new abstraction, scope obvious) → Submit it (`Workflow({name: "coordinator:engine-ask", args: {sizing: "<path>"}})`). No plan doc. _Implementation-only ambiguity?_ (choosing between two valid shapes mid-typing) → Harness Plan tool inline.
- _PM has set a session axiom?_ (a directive naming the work, not a question about it) → plan it, no re-litigating; **Branch B**.
- _PM-handed pickup whose handoff prescribes a plan?_ → **Already authorized; do NOT ask "want me to plan?".** A T3 spinoff *fork* stays separately PM-gated. **Branch B**.
- _PM in exploration mode, problem-shape unconverged, or the EM detects it is guessing at the problem?_ → Propose `coordinator:shape` **before** plan.
- _Cross-repo work whose shared contract is itself the unknown, even when a handoff says "ready to execute" / "XS"?_ → **Invoke `coordinator:plan` anyway.** **Branch B.** A *memo* (one ask) does not escalate. A multi-wave plan that sends a memo re-reads it at each wave boundary (`A-MULTI-WAVE-PLAN-NEVER-RE-READS-ITS-OWN-SENT-MEMOS`).
- _Non-trivial (default)?_ (multi-file, new abstraction, cross-system, scaffolds an agent/skill, reverses prior teardown, touches shared schema) → **Branch B** over the COMPLETE problem set; ADR, lineage and docs chunks go under a non-empty `## Distill pass`, not execution-wave rows.
- _Architectural-tier?_ (the four positive criteria above) → surface to PM: *"this looks architectural — propose `/staff-session`, want me to draft the brief?"* Wait.

---

## Exit — Route-Selected Terminal

_Condition: body drafted and saved to the scaffold's path; the inbound sizing route selects the terminal._

`DELIVERY-MEANS-IT-RAN-END-TO-END` (`wiki/planning/wiring-table.md`): a plan with a runtime seam declares `wiring:` (wired, not_built, blocked, off_route; `built_path`, `runs_evidence`, `consumes`, `produces`); each `produces` names its consumer and the delivering row's `acceptance:` the LIVE-PATH RUN command, else the plan is refused.

**The plan file MUST be produced and committed via `scaffold-plan`, not hand-authored.**

**Point 1 — scaffold.** `& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-doc-new.exe" --type plan --title "<title>" --sizing-object "<path-to-the-routing-sizing>"` (`${CLAUDE_PLUGIN_ROOT}/snippets/resolve-coordinator-bin.md`); `--sizing-object` is hard-refused without it and writes the reverse edge onto the cited sizing. `Read` the returned path first.

**Point 2 — commit** the moment the body is saved, *then* review, per `snippets/scoped-commit-route.md` — pathspec exactly the plan path, subject `plan(<slug>): draft`.

---

## Test Surface

Grep-assert (floor ≥2, 1 = gate is gone): `plan requires a sizing-object and trampolines back without one` in this file.
