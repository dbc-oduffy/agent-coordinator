`coordinator-doc-new` scaffolds the frontmatter (`bin/lint-frontmatter --list-schemas`); never hand-author it. `stub_id` is `<slug>-<NN>`, globally unique; `loe` is M|L|XL; `deployment_state` is `awaiting_gate` (needs ≥1 of `blocked_by` / `gate_notes`) or `ready_to_fire`; `summary` ≤120 chars.

- **Lifecycle-set, never authored here:** `pickup_ready`, `shipped_in`.
- **Fill at authoring time** (never in `predecessor`): `origin_session:` (`$CLAUDE_CODE_SESSION_ID`, `$CODEX_SESSION_ID`, `$ANTIGRAVITY_CONVERSATION_ID`, `$VIBE_SESSION_ID`, or `$COORDINATOR_SESSION_ID`, else `null`); `origin_handoff:` (path of the active pickup baton, else `null`; it MUST resolve in `state/handoffs/`, `archive/handoffs/`, or git history, unsure → `null`; an unresolvable value is hard-denied and locks the stub); `origin_plan_id:` (`pln-…` else `null`); `origin_goal_id:` (an **array** of `goal-…` ids even for one, else `null`).
- **`wave:` is a concurrency-gate primitive, NOT a sprint synonym**; never use it for time-boxing.
- **Hard gates → `blocked_by:`; advisory prose → `gate_notes:`.** `gate_dependency:` and `blocking_notes:` are deprecated: never author new values.
- **`## Soft seams`** is required in every stub body: one-line bullets naming the peer workstream/PR/stub and overlap. `scope:` is the HARD declaration.
- Stub-dedup: dedup by `git mv` to `archive/` with a `.DUPLICATE-FROM-BULK-COMMIT.md` suffix, never `git rm`.
