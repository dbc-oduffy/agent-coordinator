# Scout and Dispatch Discipline

Extensions to `coordinator/snippets/disk-first-done-preamble.md` (the disk-first DONE gate) and `coordinator/snippets/em-operating-doctrine.md` § How to Dispatch (fan-out is the default dispatch shape). The EM's leverage comes from orchestrating delegates, not from absorbing their output back into its own context. This wiki collects the rogue-write, scout-commit, EM-as-absorber, path-translation, and namespace-prefix discipline that keeps that leverage intact.

## When this applies

Any time the EM dispatches a scout or subagent — Tier-4 investigation, fan-out enrichment, structured-output Haiku scouts, Windows-host native-tool wrappers, and any dispatch that writes new files under iterator-style directories.

## Rules

### Scout output discipline

- **Haiku scouts in structured-output mode MUST write only to the declared output path — they MUST NOT `git add` / `git commit`.** Scout-side commits race with the EM-side post-dispatch commit and corrupt the index. The dispatch contract is: write to `<output-path>`, return `DONE: <path>`. Commits are the EM's job. [E113]

- **Quarantine rogue subagent output BEFORE inspecting.** If a subagent writes outside its declared scope (file paths not in the dispatch's `scope:` block), copy the rogue output to `tasks/quarantine/<run-id>/`, then revert the working tree, then read from quarantine. Out-of-scope writes contaminate diff-based verification — every subsequent `git diff` mixes legitimate work with rogue edits, and post-hoc filtering is unreliable once a sibling commit lands on the branch. [E116]

- **Verify scout "X is missing" / "X is present" claims via cheapest probe before acting.** Research-scout briefs frequently report absence/presence of a symbol, file, or surface. Treat as hypothesis: confirm with a one-shot `Grep` or `Read` against the cited path before the finding propagates into a plan, deletion list, or follow-up dispatch. False-absence claims are common when the scout's read window missed the file; false-presence claims appear when the scout paraphrases an adjacent symbol as the queried one.

- **Audit/spinoff-scout "KEY ARCHITECTURAL FACT" and "Opportunity" (O-series) notes are hypotheses — disk-verify the data-model claim before planning the fix.** A scout that asserts an architectural *overlap* — "X's content already lives in Y", "these two stores are the same data" — is making a data-model claim the scout could not have proven from a read window. Verify it at pickup by Reading both surfaces and their schemas + `ls`-ing the store dir, not at executor-failure. *(Canonical: a project-tracker-render-from-queue spinoff asserted the tracker's content already lived in the `state/*-backlog` per-entry YAMLs. False on disk — tracker = strategic workstreams, backlogs = tactical debt/bugs/improvements, zero overlap. A pickup premise-check turned a claimed "minimal fix" into a correctly-scoped new-store build before any plan was drafted.)*

- **A scout-pinned repro locus can be STALE while the bug CLASS is live elsewhere — verify the locus against HEAD, then re-scope to the systemic locus.** A read-only scout can name a fix-locus a concurrent/prior session already fixed, while the same bug class is still live on sibling surfaces. The executor should BLOCK on the drift rather than force-fit the named-but-already-fixed file; the EM should re-scope to the SYSTEMIC locus (e.g. one default in the shared loader) instead of N per-surface edits. *(Canonical: a named `improvement-queue.yaml` locus was already fixed; the false-positive was still live on 8 other schemas — the correct fix was one loader default, not one edit per schema.)* Verify a scout's named locus against HEAD the same way handoff premises are verified.

- **Default to named Haiku for any ≥3 parallel disk-first fan-out.** Haiku TEXT-ONLY hallucination rate is ~30% on 3-way parallel disk-first deliverables even with inlined recovery preamble (empirical: `/distill` first wave — 1 of 3 hallucinated, 1 partial). Named agents (`Agent({name: "haiku-batch1"})`) enable `SendMessage` resume on failure; anonymous parallel Haiku forces redispatch-from-scratch. Use named Haiku by default on any ≥3 parallel disk-first fan-out.

- **Stub-inventory recovery for idle Haiku scouts in long pipelines.** When a Pipeline B / Agent Teams Haiku scout idles or returns TEXT-ONLY hallucination instead of the expected on-disk deliverable, do NOT re-dispatch from scratch. Walk the expected output paths and write *stub inventories* enumerating what the scout was asked to find — even an empty stub with the headers in place lets the downstream synthesizer proceed without re-billing the whole upstream wave. Re-dispatch is a last resort after a single resume attempt via `SendMessage`.

- **Scout reachability claims require function-envelope evidence, not block-local snippets.** When a scout cites "the literal block at line N has no orphan check" or "this branch never executes," read the enclosing function envelope before trusting the claim. A guard one level up — early-return, caller-side wrapper, decorator — frequently invalidates the block-local reachability conclusion. Require scout briefs to quote the function signature + the conditional gate, not just the literal lines.

- **Peer-repo scouts during onboarding.** When a repo's README names sibling, upstream, or downstream repos, dispatch parallel Explore scouts against them BEFORE drafting the tracker or workstream specs. Cross-repo schema-vendoring contracts, consumer entrypoints, and ship-state of cited PRs only surface from the peer side. Cite peer `file:line` evidence in workstream specs; prose descriptions from the sending repo are insufficient.

- **Scout sibling-repo *plans* before planning on any cross-repo substrate — not just at onboarding.** A handoff's ground truth is routinely incomplete about substrate a sibling repo has ALREADY shipped. Before drafting a plan that sits on a cross-repo entity, dispatch a read-only scout over the sibling repos' recent plans (`docs/plans/`, handoffs, ratified schemas). One such pass caught a whole fleet-spine workstream the handoff never mentioned, a ratified-schema premise error, and a carved-out surface (cockpit read-only) that would have made a memo-ask conflict with the sibling's ratified scope. The onboarding peer-scout above is a special case of this rule; the general trigger is *"my plan rests on something another repo owns."*

- **Fix scout brief at instance #3, not per-directory classifier READMEs.** When scouts misread the same structural shape in 3 separate dispatches, fix the scout brief (e.g. the workstream-classification heuristic in `/workstream-start`) — do NOT write per-directory README files to correct the misread. Per-dir corrections decay in isolation and do not propagate to future dispatches; brief corrections compound across every future scout run.

- **Readiness / defer-recommendation scouts must name the unverified premise behind every defer.** "Defer X to follow-up" is a hypothesis about scope, not a verdict. The scout brief must surface each defer as a question with the premise inline: *"Defer Y assuming Z (unverified) — confirm before acting."* Defers without named premises age into mystery cuts; the next session re-investigates from zero.

### Worktree-isolated subagent caveats (PM-authorized override only)

Per-agent git worktrees are structurally banned fleet-wide — they degrade badly on Windows (the primary machine and audience) and don't scale to a concurrent agentic fleet. The default scout/dispatch path never creates a worktree, so the caveats below apply only inside the rare override that requires explicit PM permission via the EM; they are not something to plan around for ordinary dispatch.

- **Worktree-isolated subagents honor literal absolute Write paths.** A scout dispatched with worktree isolation that writes to an absolute path (e.g. ) lands the file in the main project tree, not the worktree. <!-- foreign-path-ok: illustrative example path shape, not an asserted location --> Either pass relative paths or expect main-tree writes; verify with `ls` post-completion. Polling the worktree dir for a file the scout wrote to an absolute path is a deadlock waiting to happen.

- **Resumed worktree agents can re-fire post-completion with hallucinated TEXT-ONLY runs.** Disk-first verification is load-bearing — a "DONE" reply from a resumed worktree agent does NOT mean the file was written this run. Always `ls -la`/size before accepting `DONE` on a resumed run. The hallucination signature is identical to the cold TEXT-ONLY case but appears in agents that wrote successfully on a prior run before being resumed.

- **Bound scout briefs by target output size, not just record count.** Sonnet scouts producing dense per-entry inline content can hit the 32k output cap before the final `Write`, leaving an empty file and a `DONE` reply. Specify the expected output shape in token-size terms — e.g. "≤30 records, one-line summaries, target ~5KB total" — and verify file size, not just existence, on the EM side. The failure mode is silent: scout reports `DONE`, disk has the path, file is empty or truncated.

- **Sonnet/Haiku scouts on bounded-enumeration tasks hallucinate IDs not in the input list** — distinct from TEXT-ONLY hallucination. When the brief is "verify each of items [A, B, C, D]" the scout may report on items [A, B, X, Y] where X/Y were not in the input. EM-direct crossover threshold for verifier tasks may be N>50 rather than the usual N>10 — the cost of post-hoc audit against the original list exceeds the dispatch savings below that bound. Mitigation: brief MUST quote the input list verbatim in a `## Items to verify` block and instruct the scout to copy each ID from that block into its output, not regenerate from memory. (project-rag-ue-addon.)

### A confined dispatch cannot see directory-scoped invariants, and will sincerely report their absence

A dispatched agent's test invocations are confined to file/node-id precision — it may not pass a directory argument. That confinement is correct, but it has a consequence worth naming: an executor structurally cannot observe any invariant that only a directory-scoped run evaluates — a pinned registry manifest, a cross-module parity test, a collection-time conftest assertion. Its green result is real but narrower than it sounds.

This is not executor-specific. In one session it fired four times across three roles: an executor reported no pinned allowlist existed when one did, two code-reviewers with no Bash execution hand-traced a P1 rather than running it, and a review-integrator inherited the gap. Every one of them correctly disclosed the substitution — the failure shape is not a careless agent, it is a sincere, well-evidenced report of an absence the reporter had no instrument to detect.

**Practice.** When a dispatched agent's AC names a directory-breadth test command and the agent substitutes a file-scoped one (it will say so — the guard instructs the substitution), the EM runs the directory-scoped form before committing. Treat a reviewer's hand-traced finding the same way: reproduce it before acting on it or reporting it upward as fact. Do not close the AC on the executor's narrower run, and do not use a human-only override key to widen the executor's own scope — the confinement is doing its job.

**Corollary for briefs.** Naming the directory-scoped command in an AC does not make the executor able to run it. If an invariant matters, either verify it EM-side or give the executor the specific node-id that pins it.

### Agent fit — tool surface beats description prose

- **Agent description prose describes calibration, not a hard capability fence.** Reading a domain agent's description as a contract for "what it can do" produces routing errors when the description trails the tool surface. The load-bearing fit check is the agent's actual `tools:` list (and, for MCP-backed agents, the MCP server's tool inventory). Description prose is useful for prioritization and tone-setting; routing decisions must Read the tool list. When in doubt, the central routing table — not domain agent prose — owns the capability map.

### Cross-task dependencies in multi-step briefs

- **Dispatch-brief task ordering must be explicit when later tasks reference earlier-task outputs.** Briefs that say "do A and B" without naming the dependency invite parallel-dispatch attempts that race on a shared output. Sequence tasks explicitly; name the output file each later task depends on; for pipeline briefs, write the dependency graph at the top: `Task 2 reads <output of Task 1>; do not start until Task 1 reports DONE`. Same rule appears in `coordinator/docs/wiki/dispatching-parallel-agents/pre-dispatch-verification.md` — this wiki carries the canonical worked pattern.

### Investigation output template — separate findings from recommendations

- **Readiness scouts: name the unverified premise behind every defer recommendation.** When a readiness scout returns PARTIAL and proposes deferring a deliverable (e.g. "ship as FALLBACK, defer ACCEPT to fork-plan"), the defer rationale carries an unverified premise the scout couldn't probe — typically a dependency availability or build-cost assumption. Surface that premise as an explicit question so the PM can challenge it with domain knowledge the scout lacks. A scout that bakes an unverified premise into a recommendation hides the decision the PM actually needs to make. *(Canonical: tc-1 readiness scout deferred to FALLBACK based on assumed source-only distribution; PM had UE source path and GitHub Releases knowledge; 30 min of follow-up probing flipped the verdict to ACCEPT-with-version-pin.)*

- **Investigation scouts must separate FINDINGS (what is) from RECOMMENDATIONS (what to do).** The CLAUDE.md out-of-scope block ("Do NOT modify files, commit, or push. Read-only.") prevents the scout from acting, but does not prevent the scout from emitting recommendation-shaped text the EM then reads as authority. Require the brief's output template to carry the two sections under explicit headings — `## Findings` and `## Recommendations` — so the EM can act on the former and weigh the latter as opinion, not contract.

### Liveness-filter a backlog BEFORE fanning out per-item triage scouts

- **When triaging a plan/artifact backlog against a new boundary or rule, filter by liveness (shipped vs unshipped) BEFORE dispatching per-item classification scouts.** Scouts classify by what an artifact PROPOSES, not by whether it still matters — so an unfiltered sweep over a backlog that is dominated by already-shipped history burns tokens producing a mostly-moot worklist. Pre-filter to the live subset, then fan out. Prefer a going-forward standing lens over a one-time historical sweep, and surface the candidate count + the mostly-shipped caveat to the PM *before* spending on an unbounded "sweep the backlog" ask.

### EM-as-orchestrator, not absorber

- **Infrastructure-failure recovery is redispatch territory, not EM-absorbs-the-work.** When a subagent fails on a transient cause — subagent timeout, billing gate, 1M-tail error, runtime stall — the right move is to redispatch (or `SendMessage` to resume — see `coordinator/docs/wiki/dispatching-parallel-agents.md` § Zero-Tool-Use Returns — Read `tool_uses`, Don't Infer From `idleReason` for the resume-vs-redispatch discriminator). The EM's job is orchestration; absorbing mechanical work to "just finish it" bloats EM context, breaks the leverage model, and silently shifts cost from cheap delegate tokens onto the EM's scarce context budget. If the work is genuinely small enough that dispatch overhead exceeds the work itself, that judgment belongs at plan time, not as a post-failure rescue. [E111]

### Namespace prefix audit before scaffolding

- **Before adding a new top-level namespace under an iterator-style directory (`tasks/`, `agents/`, `skills/`), grep existing prefix conventions and reuse.** Speculative-new namespaces fragment greppability for no gain — the next session looking for "the X stuff" greps the established prefix, misses the new namespace, and either duplicates work or builds on stale assumptions. If the new work is conceptually a sibling of an existing prefix, extend the prefix; only branch a new namespace when a grep-and-Read pass confirms genuine non-overlap. [E39]

### Windows path translation in dispatch context

- **Native Windows executables called from MSYS / Git Bash need path translation.** Use a  form, not `/c/path`. <!-- foreign-path-ok: illustrating the native-vs-MSYS path shape distinction, not an asserted location --> The MSYS shell will translate `/c/...` arguments for some calls and silently pass-through for others, depending on argument position and tool — the failure mode is `file not found` against a path that exists. Fix: use `cygpath -w "$path"` to convert before the call, or set `MSYS_NO_PATHCONV=1` for the affected invocation. Dispatches that hand a path to a scout running a native exe (e.g. UE-Cmd, MSBuild, native git on Windows) carry this hazard. [E115]

## Related

## find-and-patch waves — separate fact-finding from fix-application

For find-and-patch waves, separate fact-finding from fix-application — do not dispatch a single Sonnet executor to do both. Scout wave: dispatcher produces an inventory file on disk (paths, line numbers, current state). Fix wave: each executor reads the inventory as its brief substrate and applies fixes to its slice. Combining both in one agent produces lower-quality inventories, misses sites, and makes the fix wave harder to recover when an executor crashes mid-way. Apply: any "find all X and fix them" work → dedicate wave 1 to inventory-on-disk, wave 2 to fix-from-inventory.

### Executor write-surface and plan-body discipline

- **Dispatch briefs to subagents must NOT instruct the executor to write to the plan body — the executor's write surface is the sidecar, not the plan.** If the deliverable is plan-body content (a finding block, a substrate amendment, a ledger entry), have the executor return the text in its DONE reply and the EM Edit-appends it. Instructing an executor to write to the plan body triggers `coordinator/hooks/scripts/preuse-write-dispatch.py` (PreToolUse hook; dispatches to  write-guard); an executor that works around the hook (e.g. by writing a Python helper that performs the insert) leaves a transient rogue artifact and still violates doctrine. The hook is the rule, not an obstacle.

  **Empirical basis (deep-research-workdir C0).** Brief told the read-only investigation executor to "append `## C0 finding` block to the plan body." The hook correctly blocked it; the executor worked around via a Python helper, leaving a transient `c0_insert.py` in the flight dir. Correct shape: executor returns the `## C0 finding` block in its DONE reply; EM Edit-appends.

- **Executor out-of-scope pragmatic adds: accept + name in commit, do not revert for spec purity.** When a small-remit executor encounters a real obstacle and adds a minimal out-of-scope helper to clear it (e.g. a test-isolation env-var in the production CLI), reverting the addition to preserve spec purity wastes the work and the obstacle returns on the next dispatch. The right shape: accept the addition, name it explicitly in the commit message body, and note whether the original spec was over-tight. Reversion is correct only when the addition changes observable behavior in a way the PM has not authorized.

  **Empirical basis (structured-queue C5).** C5 added `QUEUE_APPEND_OUTPUT_ROOT` env-var to `coordinator-queue-append` for hermetic tmpdir testing — explicitly banned by the C5 negative-spec but necessary to satisfy C5's own AC. Reverting would have meant either C5 shipped untested or C4 needed re-dispatch. Accepting + naming in the commit body preserved both test coverage and audit trail.

  **Distinguishing "do not change behavior" (hard) from "minimize surface" (preferred-but-revisable).** OOS negative-specs in skill docs should use the first form only for genuinely behavior-visible changes; "minimize surface" is the appropriate framing for ergonomic scope limits that a pragmatic add can permissibly cross when blocked.

## Related

- `coordinator/snippets/disk-first-done-preamble.md` — the parent doctrine on disk-as-signal, TEXT-ONLY recovery, write fallback.
- Out-of-scope block requirement and destructive-action prohibition for autonomous-write skills — no heading in `coordinator/snippets/em-operating-doctrine.md` carries this rule today. (Haiku billing-gate carve-out and the Opus-only 1M-context tier now live in `dispatching-parallel-agents.md` § Haiku Subagents Do NOT Inherit.)
- `tiered-context-loading.md` — Tier-4 dispatch rationale rule and exceptions.
- `scoped-safety-commits.md` — how EM-side commits coexist with sibling work on a shared branch (related: scout-side commits violate this).
- `pre-dispatch-verification.md` — substrate verification before authoring a dispatch brief.

## MCP/RPC Verb Plans Need a Producer-Side Dispatcher AC Before Any Smoke AC

**For any plan whose intent is "port verb X" or "expose Y as MCP/RPC/IPC," the AC table must include a producer-side dispatcher route AC BEFORE any smoke AC.** TS-side verb registration proves the verb is callable from the client; it does NOT prove the server has a route. These are two independent facts — both must be in the AC table.

**Minimum AC set for a new MCP verb:**

1. `grep:<verb>@<module>/RegisterHandlers` (or equivalent registration surface) — proves the producer registered it.
2. `grep:<verb>@<module>/ProcessRequest` (or equivalent dispatch surface) — proves the producer can route it.
3. Smoke AC (end-to-end call from client) — proves the full chain.

Ordering is load-bearing: smoke ACs require the server to run; a missing-dispatcher gap causes the smoke to fail for a reason orthogonal to the implementation. Without the producer-side ACs, four pickup sessions can chain on the missing seam without HEAD-verifying the C++ dispatch path, each diagnosing downstream symptoms while the root cause is the missing route. (observed empirically: 4 pickup sessions missed the gap; smoke ACs were the first to detect it.)

**Sister to the verifier-surface naming rule (§ Dispatch-Gate Taxonomy → "Name BOTH the producer surface AND the verifier surface") — both are "what does the AC actually verify?" disciplines.**

## Plan's Own Narrative Chunking Primes Execution Ordering — Recheck Gate-Types Before Dispatch

**Reading the dispatch-gate doctrine does NOT equal applying it — the plan's narrative chunking (written for human readers) silently primes execution-phase ordering at dispatch time.** Before dispatching, recheck: of the gates you imposed, which are file-write overlap, output-consumption (content), or contract-change — and which are theme / phase / cluster? Strip everything that is not a real gate. Output-consumption gates *verification*, NOT *authoring* (see § Dispatch-Gate Taxonomy → Author vs. verify). When the plan author and the executor are the same Claude session, the narrative chunking written FOR HUMAN READERS can carry more weight than the gate-taxonomy doctrine the EM just read.

In one case, embed-pipeline-hardening Phase 1.5 walked the dispatch-gate graph and concluded "5 strictly-serial dispatches; zero parallel lanes." Honest re-read after PM challenge found the actual graph was 8 dispatches across 5 waves with 3 concurrent Wave-1 lanes — *execution* gates (C5 needs C2+C3 live) had been conflated with *authoring* gates (C2-audit needs nothing from C1 to be written). A gate-kind enum column on the Phase 1.6 ledger is a candidate mechanical enforcement; the doctrine alone is not the floor.

## Verification

After agents return:

1. **Review each summary** - Understand what changed
2. **Check for conflicts** - Did agents edit same code?
3. **EM runs the full suite, once** - Tier-U, gated on a live authorization grant (see § Test-Breadth Ladder). This is the EM's integration step, not something any dispatched agent does.
4. **Spot check** - Agents can make systematic errors

## Multi-Tool Wiring Is N Executors With Sidecar-Then-Merge, Not One Bundled Executor

**Even when each per-tool delta is 1-2 lines in the same aggregator file, bundling all tools into one executor violates small-remit-and-many** (each tool's wiring is its own judgment; a same-rule transform is the exception, § Chunk by 5-10 min sizing). The shared aggregator file is NOT a reason to bundle — it is a reason to put the merge step at the EM seam. Fan out N producers each writing a per-tool sidecar (the snippet + a short rationale); EM serially merges them into the shared aggregator file in one commit.

**Pattern:** for any fan-out where each chunk registers into a shared aggregator (a registry, a router whitelist, a `handler-map.ts`, a `switch` block), the file-overlap on the aggregator does NOT force a single bundled executor — it forces the merge step to the EM, not into one chunk. The correct shape is: N parallel per-tool sidecar executors → EM collects sidecars → EM authors the aggregator merge commit in one scoped step.

**Why this matters at runtime, not just at dispatch:** a shared-dispatcher fan-out where each chunk registers into the SAME aggregator/router/whitelist creates a second hazard beyond write-overlap — each executor may verify only their own registration entry, not the full dispatch chain. Verify each registration end-to-end (entry point → dispatcher forward → backing handler reachability) at EM-merge, not per-executor. (observed empirically.)

## stub-lay + slot-anchor pattern for file-overlapped parallel fan-out

Stub-lay before parallel fan-out turns file-overlapped chunks into write-disjoint parallel slots. Before dispatching executors that all write to the same large file: author placeholder stubs (empty section headers, stub function skeletons) for each executor's target zone — now each executor fills its own pre-existing slot and never needs to restructure the file. This converts a serial-gate (file-overlap) into a parallel-safe dispatch. Apply: whenever a fan-out plan lists ">1 executor writing to the same file," insert a stub-lay step before the fan-out.

## Hand-Enumerated Fan-Out File Lists Miss Files — Derive From Glob, Assert Coverage

**When fanning out per-file, derive the work-list mechanically (ls/glob) and assert coverage (every file in the glob appears in exactly one dispatch chunk), OR land a standing invariant test that fails on any uncovered item. Hand-typed batch lists are a coverage-gap generator.**

The failure mode: when batching ~N files across waves by hand, 1-2 files silently slip out of every batch. No error signal fires — the missing files simply never get a dispatch, and the coverage gap is invisible until a standing parity test runs against the full directory. (observed empirically: two files slipped out of both batch waves; a standing parity test caught them.)

**Structural alternative:** generate every dispatch row FROM the glob output so coverage is total by construction. `fan-out-dispatch.py` with a glob-derived TSV spec closes this gap on the compiler side; the standing invariant test closes it on the verification side. Pick at least one.

## fan-out wave sizing by file count not alpha-halving

Size fan-out waves by file-count-per-executor (~30–40 files, ~5–10 min), not by a coarse alphabetical halving. Alpha-halving produces uneven work distribution when file complexity is non-uniform. Rule: count total files, divide by 30–40 to get wave width, then assign by natural clustering (module/directory boundary), not alpha range.

## sh+ps1 lockstep dispatches chronically under-budgeted — pre-split at ledger time

Shell-script + Windows lockstep dispatches (`.sh` leg + `.ps1` leg of the same operation) are chronically under-budgeted when coalesced into one executor. Pre-split at ledger time: separate executor row per leg, label them `<feature>-posix` and `<feature>-windows`. At-ceiling estimates (≥12 min) on a lockstep dispatch are a mandatory re-split signal.

## DAG-driven dispatch — fire unblocked chunks immediately not at wave-boundary

DAG-driven dispatch beats wave-shape: fire any chunk the moment its dispatch-graph predecessors land, rather than waiting for all sibling-wave-mates to complete. "Wave" is documentation shorthand for a cohort of simultaneously-unblocked tasks — not a synchronization barrier. Apply: after each executor returns, check the dependency graph and dispatch any newly-unblocked chunk immediately rather than waiting for the full wave to land.

## Wave-map granularity must equal actual dispatch granularity

Splitting wave-map entries for budget visibility then collapsing them to a single executor is theater — the wave-map must mirror the actual dispatch count one-for-one. If the wave-map says N chunks, dispatch N executors. A wave-map entry that never becomes an actual dispatch is a planning artifact that misleads future EM sessions reading the record.

## Fan-out aggression matches plan substrate enrichment — disjoint-write-targets is the wave-width count

When a plan has named write-targets, wave width equals the count of disjoint write-targets — not "a manageable number of chunks." Chunk-sizing failures surface as runtime tripwires (>15 min per executor). Apply: count plan-named write-targets; if they are disjoint (no two executors write the same file), that count IS the fan-out width.

## Chunk by 5-10 min sizing, not adaptation-similarity

Grouping disjoint-write files by how similar they look (all "same type of change") inverts the small-remit-and-many HARD RULE. One executor per disjoint file when each file's change needs its own judgment. Apply: adaptation-similarity is NOT a dispatch coherence criterion — only file-overlap and output-consumption create coherence requirements.

**Exception — A-SAME-RULE-TRANSFORM-OVER-N-FILES-IS-ONE-ROW.** When N files take the SAME deterministic transform (one rule, one detector, one rename, one mechanical rewrite whose correctness does not vary per file), the work is ONE row, or one script the row runs, never N rows. Disjoint writes license width; they do not require it. Split by file only when the per-file change needs per-file judgment. Each extra row costs one executor's fixed overhead, about 0.3 of a code reviewer, and one more inter-row seam; an abs-path sweep over one deterministic detector became 11 rows for that cost. A row of this shape is sized by its script, not by its file count.

## Cross-tool-consistency ACs are merge-time verification, not author-time bundling

When a doctrinal shift applies the same shape across N independent files (an exception-verdict reclassification, a taxonomy rename, a registry-field migration), the temptation is to author one chunk with a "cross-tool consistency" AC covering all N. **Cross-tool consistency is a verification property at merge, not an authoring property at ledger time** — the disjoint-write-targets expansion (§ Fan-out aggression matches plan substrate enrichment) applies regardless of the unifying AC. Bundling a transform that needs per-file judgment produces the slowest chunk in the wave (one executor sweeping N files) and hides doctrinal-shift fallout (e.g. stale assertions in sibling tests) until merge, when the bundle is too late to re-split. Apply: each file whose change needs its own judgment gets its own chunk; a deterministic same-rule transform is one row or one script (§ Chunk by 5-10 min sizing, Exception); the cross-tool consistency claim is verified at merge by the EM against the union of shipped chunks, not asserted as a single executor's AC. (observed empirically: a bundled 6-production + 2-new-test + 1-e2e chunk became the slowest in its wave and surfaced 5 stale e2e assertions only after a sibling chunk hit them.)

## wave-map est-min at ceiling is a re-split signal, not a pass

A wave-map `est-min` at or near the 15-min hard ceiling is a mandatory re-split signal. At-ceiling estimates always run over — the executor hits the ceiling and leaves work incomplete. Apply: if any wave-map entry shows `est-min ≥ 12`, split the entry before dispatching; never dispatch an at-ceiling chunk as-is.

**Validation floors must derive from emission shape, not author intuition.** Dispatch briefs that gate executor completion on `≥N items emitted` invite false-negatives when the floor is set from "feels about right" rather than from the actual emission path. Before setting a count floor: trace the emission path end-to-end and pick the number from the actual cardinality of what flows through — not the feeling of "should be a lot." A floor derived from the wrong emitter level (e.g. class bodies when the pipeline emits one dict per class, not one entry per field) produces a false-fail even when the executor is correct. (observed empirically.)

## Memo/Docs Chunks Are Verification-Gated, Not Authoring-Gated

A memo describing shipped work plus its lockstep wiki update *feel* like "after everything" deliverables — the prose narrates a fait accompli, so the chunks tend to be serialized to the tail of the wave map. This is the gate-taxonomy specialization of § Dispatch-Gate Taxonomy → Author vs. verify, restated for docs/memo chunks because the failure mode keeps recurring: the prose-tense of the deliverable ("memo announcing the shipped fix") gets read as a runtime gate, not as an authoring property.

**The AUTHORING of memo and wiki chunks can run concurrently with the code chunks they describe, provided the interface they cite is pinned in the plan body.** Only the VERIFICATION step (post-execution check that the shipped surface matches the doc claim — symbol names, signatures, file paths, behaviour) is genuinely serial. Treat `output-consumption-runtime` as a verification gate, not an authoring gate, unless the runtime artifact must literally exist for the document to render (e.g. a wiki that embeds generated output, a memo whose body quotes a build log).

*Empirical motivation.* daemon-perf C12 (memo) and C13 (wiki lockstep) were serialized in the original ledger because the prose narrated shipped work. In practice they could have run in parallel with Wave 3's code chunks once the interface shapes were pinned in the plan body; only the final merge-point verification was a real serial gate. (observed empirically.)

## Fan-out prompt hygiene — deliverable-only constraint phrasing

Fan-out prompts (especially Haiku inventory dispatches) carry a deliverable-only constraint as a single phrasing rule: "Produce <artifact at <path>>. Out-of-scope: everything else." The constraint must name the artifact and its disk path, never the negative space alone.

Empirically, inventory prompts framed as "do NOT do X, Y, Z" produce TEXT-ONLY dumps at 2-3× the rate of prompts framed as "produce <artifact>". Haiku-on-write tasks confabulate the artifact when the constraint reads as a list of prohibitions rather than a single positive deliverable. The phrasing is enforced in the producer skill (fan-out-dispatch.py templates), not in per-call EM judgment.

## Synthesizer / integrator discipline — read-in-full before append

Mirror of the writing-plans rule applied to dispatch synthesizers: before any ADD_SECTION op, the synthesizer Reads the target wiki in full and emits per-nugget NEW / ALREADY-COVERED / SUPERSEDES-EXISTING dispositions. The S4 sprint surfaced 8/N already-covered entries appended blindly — the failure produces guide drift, not new knowledge.

