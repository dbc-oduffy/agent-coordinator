---
segment_id: shared-corpus
route: shared
class: protected
order: 790
---

## Branch B — Pre-write substrate verification

_Condition: a plan doc is the right artifact; verify substrate BEFORE drafting the body._

### B.0 — Problem-shape confirmation (the doubt-check)

_Runs first; the always-on floor catching the case where Branch A's `/shape` offer was declined or skipped._

- **Read `gates.substrate.problem_set`** → cite the path.
- _Concurrent-session pre-flight done?_ (BEFORE scouts or reviewer dispatch) → **Read `gates.substrate.concurrent_preflight`** — one disk/git collision op. A hit is a PM-surface decision.
- _Scope-path staleness re-check — at B.0 AND again immediately before the Exit's write-time commit?_ → `git log --since='<session start>' --oneline -- <each scope path>` plus a re-read of every `file:line` citation. **Cite a peer repo's SHA as `<repo>@<sha>`** (`gates.substrate.peer_sha_lint`).
- _Seven-dimension confidence checklist green?_ (no-duplicate / no-fabrication / architecture-compatible / official-docs-read / reference-impl-seen / root-cause-known / fix-locus discrimination) → All green → Branch C; any red → investigation Tier 1–3 or PM.
- Sizing L/XL (`estimate.tshirt`; never `spec-dispatch`) → read the atlas (`writing-plans.md` § Codebase Research); record `atlas_consult` (advisory).
- _Eighth dimension — unproven mechanism gate: does this plan rest on a mechanism not proven viable?_ **A TYPED LOOP-BACK-TO-DERISK.** **Consume `premise_unproven` off the object** (M/L/XL/XXL); `true` is RED. **Detent absent** (S/XS, express lane): read the object's `premise`; only `executed` is GREEN. Treat bare `read` as RED (mechanism read but never run; `coordinator:spike` is the discharge); it clears only when `premise.spike_verdict` carries `viable` for this exact mechanism. **RED:** trampoline to `coordinator:spike` HERE, before Branch C, carrying `trampoline: true` (`coordinator/skills/spike/SKILL.md` § The `plan⇄spike` back-edge); on `viable`, re-enter Branch B with only the eighth dimension flipped; **`not-viable`** goes to `coordinator:shape` / PM.
- _Verified-scope collapse — does Branch B's own verification show the ask is materially smaller than what was sized?_ **A TYPED LOOP-BACK to `coordinator:sizing` (the `plan⇄sizing` back-edge)**, only when seven dimensions and the eighth are green, the drafted `scope:` list is ≤2 files (count it), no new abstraction, an existing test surface, no scope path crossing a repo root: invoke `coordinator:sizing` with `--probe-signal collapse` and the findings as `--scout-evidence`; resume per the returned route, once per pass.
- _Fix-locus discrimination — is this the right layer to fix the bug?_ → **Green:** the upper-layer registry/dispatch/extension site is named by `file:line` AND a concrete reason patching it is wrong; otherwise Tier 1–3.
- _File paths / framework names / helper APIs / test harness / cited counts verified against disk?_ → Run the check inline; drift → fix substrate first.
- Single external-tool BEHAVIORAL fact → **route it through a `docs-checker`/citation pass**.
- _Plan changes existing code (replaces/edits/removes a symbol it assumes present)?_ → **Grep the symbol-to-replace at plan-write time**; absent or changed → re-investigate. Edit scoped to a function the production path may not call → **STEP-0 caller-grep** (internal: trace a production caller or registration; public API: specify the external consumer invocation before and after).
- Transitional default (`X=None`) cut later → **verify positional vs keyword** call sites; a positional hit means the chunk removing `X` pins a keyword-rebind in the same edit.
- _Plan reverses a prior teardown / re-introduces a removed pattern?_ → Negative-search `state/lessons/` and the wiki for the central nouns plus prohibition vocabulary.
- Native-code (C++/UE/Rust) plan → Add 2–3 in-tree `file:line` citations to the dispatch brief, and declare `row_build_gate` frontmatter (`[{when: {change_kind, surface_glob}, command}]`).
- Plan renumbers or rekeys a published API (constants, error codes, route numbers, step indices) → the reverse-reference scan greps ≥3 shapes per value.
- _Plan adds a new dispatch / handler / op / job to a surface with registered entries?_ → Use the table/registry pattern. _Plan ports / mirrors / adapts a feature from a peer repo?_ → **Default to host-registration over parallel-surface.**

Cutting an item from the complete problem set MUST become a spine row with a closed disposition (spun off, backlogged, ruled out) and a real disposition detail — never a silent drop.

- _Spine rows and the prime exit criterion testable + time framed for agents, not humans?_ → Each a binary pass/fail check.
- A "we'll add X later" / scope-trim / YAGNI argument → **always surface to PM**, never EM-unilateral. YAGNI is a product call. A "soon = now" deferral → ship it here or get explicit PM disposition: **both** `case_against` **and** a non-vacuous `disposition_detail`.
- _Each chunk has an identified test surface?_ — a set-containment check: the named test paths must be a subset of that chunk's own scope paths (Tier T). **The surface MUST be Tier T**; the fast tier or full suite is malformed (Tier F/U is **EM-owned at the wave boundary**).
- _Plan will hand off to an executor agent?_ **Always:** apply the standard hard-constraints block (explicit file scope, no commits, no out-of-scope edits, no fallback escape hatches) — confirm via `gates.composition.hard_constraints_block`. File-overlap risk → **Read `gates.composition.chunk_overlap`**.
- _A single chunk would hand ONE executor multiple independent deliverables?_ (check it as a pairwise intersection over each deliverable's own write-target file list; an empty intersection between any two is the fan-out signal) → **Decompose into N chunks at plan-write time.** Only three justifications keep them together: (a) genuine write-overlap — then a *sequence* of small dispatches; (b) an unpinnable shared interface; (c) N files taking the SAME deterministic transform: one row or script (`A-SAME-RULE-TRANSFORM-OVER-N-FILES-IS-ONE-ROW`). **A shared read-only source and a pinned import contract are NOT serialization reasons** — both are `reads_at_head:`. Chunks ~5-10 min, 15 min ceiling. **`writes:` is REQUIRED on every non-deferred row** (`deferred: true` exempt); **`depends_on:` only where the author imposes a gate the write graph cannot compute** (`skills/execute-plan/SKILL.md` Phase 1.6).
- **Read `gates.composition.path_rename_or_move`** → **Schedule a post-execution `doc-link-checker` dispatch as the closeout chunk** only when you grep the repo for inbound links to each moved path (`grep -rn "<old-path>" --include=*.md`) and the residual after `validate-references` coverage is non-empty; `writes:` lists BOTH old and new paths as plain strings (no globs); executor moves are plain `mv`.
- A row that creates or modifies a module directory's barrel file (e.g. `index.ts`) declares that path in its own `writes:`.
- **Read `gates.composition.cross_plan_conflict`** before dispatch (mandatory); fold findings into `## Cross-plan coordination`: each sibling plan touched, what assumption it carries, and whether this plan amends / defers to / supersedes it. No hits → write the section with `scanned — no overlapping file scope, seam citations, or ownership-frontmatter claims`.
- _A chunk authoring a handoff, spinoff, or workstream-complete artifact?_ — grep the drafted chunk headings/bodies for authoring verbs against those three artifact names → **Reject the chunk:** it launders the PM gate through plan approval. Use commit-and-stop or `/workday-complete`.
- _Plan brief contains code blocks the executor will consume?_ — a fenced-block lint: every fenced block in the chunk body must carry a `TEMPLATE` (adapts) or `VERBATIM` (copies as-is) marker comment directly above it. Unmarked pseudocode-shaped bash gets faithfully transcribed into broken shell.

→ **Do not ask the PM whether to proceed to whichever terminal the route selected.** Review altitude: the plan route has a named Opus persona; an accepted XL adds a Sonnet `plan-reviewer` first. The `spec-dispatch` pre-dispatch `plan-reviewer` pass does not replace `code-reviewer`: its mandatory scoped `code-reviewer` pass over the executor's diff still binds.

**The light terminal:** (1) and a reduced (2) run; (3)–(5) are replaced by cross-plan-scan-then-dispatch.
