# Repo research stage gates and completion

## Step 5.5 — Scout Completion Gate (hard, disk-first)

Scouts can hit the documented "TEXT-ONLY" hallucination (see `coordinator/snippets/em-operating-doctrine.md` § Extensions to coordinator defaults ▸ Fan-out dispatch extras ¶ "Scouts: disk-first"): they return without ever calling Write, leaving specialists with inventories that don't exist. **Worse — a scout can return a confabulated DONE with fabricated line counts and a detailed fake findings summary for files it never wrote** (observed 2026-06-27: scout-2 reported *"both inventories written and verified on disk (8.9K/149 lines, 11K/227 lines)"* with a detailed findings summary, while `find` confirmed zero files on disk). **A return value and a plausible DONE message are NOT evidence of work — only disk is.** The gate is structural: it is a stage of the script, runs on every repo run, and the specialist stage cannot start until it returns.

**When this gate runs:** after every scout `agent()` call returns, in every mode — before the atlas sketch under `--deepest`, before the specialists otherwise. The script's `gate` stage runs `research-rules-gate.py scout-gate` (`repo-gate-prompt-template.md`), which returns in `failed` the chunk letters to re-scout.

**Backups.** `research-rules-gate.py evidence` takes the fire's inventory backup before any scout starts; the `brief` command of the scout, rescout and stub stages reuses it and takes each writer's own backups. No worker copies by hand. An incomplete capture is never retaken: it needs a new fire.

**GATE PASS (all 4 files exist, ≥30 lines each):** Scouts succeeded; the script proceeds.

**GATE FAIL (any file missing or <30 lines):** a returned scout with no/stub disk output is a **false completion**. The script recovers in this preference order, with no EM involvement:

**Preferred recovery — Sonnet escalation (per coordinator "never re-Haiku" doctrine).** Coordinator CLAUDE.md § "Scouts and Disk-First Verification": *"Haiku TEXT-ONLY on a write-capable worker: escalate or self-execute, never re-Haiku (~30% recurrence)."* The manifest's `rescout` stage redispatches each missing chunk: `agentType: 'general-purpose'`, `model: 'zai-glm-5-3'`, the filled scout prompt with the Variant B preamble. **Never pass `model: 'zai-glm-5-3'` to `coordinator:repo-scout`** — that agent pins Haiku and the engine-plane pin guard refuses the call, which would strand this recovery at exactly the moment it is needed (see Phase A's tier table). Apply the same breadth-scoping (record/contract-bearing files first) and a size-derived ceiling (8–12 min). When the Sonnet scouts return, the script re-runs the gate on the failed paths.

**Fallback — stub (only when the Sonnet redispatch also fails, or the scouts already ran on Sonnet).** The manifest's `stub` stage writes a stub inventory for each still-missing chunk at the expected path. A stub is a structured file list pulled from `scope.md`'s chunk definitions, prefixed with:
   ```markdown
   > **Stub inventory** — written after scout failure (TEXT-ONLY hallucination + failed/exhausted Sonnet redispatch).
   > Treat as a file list. Self-discover via Glob/Read; do not assume coverage is exhaustive.
   ```
The stub lists the chunk's directories/files from `scope.md`; if `--compare`, it includes the chunk's domain keywords as comparison hints. The recovery scout (`repo-scout-prompt-template.md`) and the stub agent (`repo-stub-prompt-template.md`) also append a `## Recovery Notes` section to `scope.md` listing which inventories were Sonnet-re-run vs stubbed, so the synthesizer's advisory captures the degraded/recovered run.

No wake step exists: the specialist stage starts after the gate stage returns.

> **The specialists' seam is guarded by the synthesizer.** It treats a missing or under-30-line `{letter}-assessment.md` as a `[COVERAGE GAP]` (`repo-synthesizer-prompt-template.md`).

## Step 5.7 — Comparison-Target Sweep (only if `--compare`)

**The gap this closes.** Chunks are drawn over the **studied** repo. Nobody owns "what does the
*comparison target* do here" — yet in a comparison run that is the entire point. Each specialist
compares within its own lane, so every cross-lane question about the target falls between
chunk boundaries and is answered by whoever happens to think of it. Observed twice on 2026-08-30,
in two repos independently: a peer's run closed four such questions only after specialists
finished and **three of the four flipped direction on closing** — two withdrew a spurious `ADOPT`
once the target turned out to already have the mechanism, and stronger; this repo's own run had
the sharpest Tier 1 finding surfaced by the synthesizer noticing an unowned two-halves transition
in the comparison target's own code, and its scope document had omitted two of the target's
surfaces outright.

**The expensive failure is a wrong-direction recommendation, not a missing one.** An unwithdrawn
spurious `ADOPT` becomes someone's sprint building what they already have.

After all four specialists have returned (rebuttal round included) and cleared the disk
gate, and **before** the synthesizer runs, the script dispatches a single **sweep agent** — the
stage after the specialist stage in the script's order:

The sweep agent gets:

- The four `{letter}-comparison.md` files and every open question, `[CONTESTED]`, and
  `[UNVERIFIED]` marker in them — **its worklist is the union of the four chunks' loose ends**
- **Plus any EM-supplied worklist items.** A fact can enter a run from outside it — a peer session
  messaging a specific claim mid-run, a PM steer, a cross-repo memo — and no marker anywhere in the
  chunk outputs will carry it, because it was never a specialist's open question. Pass such items
  in explicitly (the brief's `## Sweep Worklist` section) so they land in the same verification machinery instead of depending
  on the EM remembering to chase them. One optional input, not a mechanism
- The four `{letter}-assessment.md` files as context for what the studied repo does
- `scope.md`, including § Comparison Targets
- Read access to the **comparison project**, and a standing instruction that the comparison
  project — not the studied repo — is its subject

Its job, stated as three questions:

1. **Verify every absence claim with a targeted grep.** "The target does not have X" is the weakest
   claim class in a comparison run and carries most of its adoption recommendations — a specialist
   who did not find X and one who did not look for X write the same sentence. Grep the target for
   each asserted absence; an absence that survives is worth acting on, and one that does not is
   rewritten as `ALREADY-HAVE` with the file:line disproving it. Frame the arm on the claim, not on
   the verdict: this catches absence claims that never became an `ADOPT`, and it is what withdraws
   spurious steals. Verification is cheap and bounded — one command per claim — which is precisely
   what makes it a sweep job rather than a specialist's.
2. **What did chunking make unaskable?** Name the questions that span two or more chunks of the
   target, which no specialist could have owned, and answer the ones the target's own tree
   settles.
3. **What in the target is dead, disabled, or parameterised into being available?** A flag already
   shipped behind a default, a branch preserved for comparison, a test still asserting a retired
   path — these turn a proposed build into a parameter flip, and they are systematically invisible
   to a specialist reading the *other* repo.

It writes `{scratch-dir}/comparison-target-sweep.md` and returns `DONE: <path>`. The sweep agent gates its own file on disk
(`stub-file-gate --min-lines 20`, `repo-comparison-sweep-prompt-template.md`) before it returns; a false completion here silently
returns the pipeline to the pre-sweep behaviour.

The synthesizer's input list includes the sweep file, and the synthesizer is instructed that **where the
sweep contradicts a specialist verdict, the sweep wins on questions of fact about the comparison
target** — it read the target directly and with the whole worklist in view, which no specialist
did. The synthesizer still presents genuine judgment disagreements as trade-offs.

## Step 7 — On Completion Notification

When you receive the Workflow's completion notification (its result is the synthesizer's return value):

1. Read the synthesis document at `{output-path}`
2. Verify it has substantive content (not just headers)
3. If comparison mode: read the gap analysis at `{gap-analysis-path}` and verify
4. Check for advisory: `test -f {advisory-path}` — if the file exists, read it
4.2. **Verify the fleet-readable competitor row landed** — third-party runs only (skip for this
   repo or a fleet sibling; the row is deliberately absent there). The synthesizer appends it by
   default, so this confirms the default fired rather than deciding whether to ask for it:

   ```bash
   grep -n '^## Fleet-Readable Competitor Row' {output-path}
   ```

   It prints the heading's line number, or nothing at all — nothing is the missing case.

   If it is missing, append it yourself from § Fleet-Readable Competitor Row of
   `repo-synthesizer-prompt-template.md` — do not re-dispatch the synthesizer for one table.
   **Check the `GitHub` cell is a bare `owner/repo` slug**, not a URL, a markdown link, or a
   directory name: it is the only load-bearing cell, and the downstream fleet reader skips a row
   whose locator is not slug-shaped. A wrong spelling there costs the whole row, silently from
   this side — the run looks complete and the reader renders nothing.
4.3. **File the overlay's fill requests** — only when an installed research-rules overlay applies (the manifest's `ledger-gate` already passed, so the section exists). Run `research-rules-gate.py brief --stage synthesizer --brief {scratch-dir}/scope.md` (call form: `repo-ledger-gate-prompt-template.md` step 3); it prints the overlay's `fill_request` heading and `owner_repo`. For each row under that heading in `{output-path}`, send a memo to that `owner_repo`'s EM carrying the question, the sources tried and the run's synthesis path (`coordinator/docs/wiki/cross-repo-communication/cross-repo-memo-lifecycle.md`). A lone "none" row files nothing; "rules: none" means no overlay applies and this step is skipped.
4.5. **Emit the durable claims pair** — you do this, not the synthesizer; the pair has exactly one writer. Never derive the pipeline token from the run-stem.

   **`--ran-at` is measured off disk, never quoted from the agent.** The synthesizer has no shell and no clock; the merge moment is the mtime of `merged-claims.json`. Read it:

      ```bash
      python3 "${CLAUDE_PLUGIN_ROOT:?coordinator plugin root unset — run this from a plugin command/skill, or substitute an absolute path}/pipelines/deep-research/merged-claims-ran-at.py" {scratch-dir}/merged-claims.json
      ```
      ```powershell
      python "$env:CLAUDE_PLUGIN_ROOT\pipelines\deep-research\merged-claims-ran-at.py" {scratch-dir}\merged-claims.json
      ```
      It prints one RFC3339 stamp; pass that verbatim as `--ran-at`. It exits 1 rather
      than inventing a stamp for a path it cannot stat.
      A timestamp offered in a completion message is an estimate — `claims-emit` validates RFC3339 *shape*, so a confident guess lands in the durable sidecar indistinguishable from a measured value. Take the pipeline token from the completion message; take the clock from the file.
   ```bash
   "${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/claims-emit" \
     --producer repo-research \
     --out {run-dir}/outputs/synthesis \
     --ran-at "$RAN_AT" \
     --pipeline repo \
     < {scratch-dir}/merged-claims.json
   ```
   `--out` takes the stem (`{claims-path}` minus `.claims.json`); the CLI writes `{run-stem}.claims.json` and `{run-stem}.claims.meta.json` together. `--ran-at` must be RFC3339 and timezone-aware (naive, date-only, or empty is rejected — day precision recovered from the run-stem does not satisfy it); `--pipeline` must be non-blank and is never derived from `--producer`. Exit 0 = both written, 1 = producer-side failure, 2 = invalid invocation. A failed emission is a no-op on disk — an occupied stem is restored byte-for-byte, so re-running over an existing run-stem is safe.

5. **Read the coverage audit** — always-on for repo. It runs as the manifest's `coverage` stage (`repo-coverage-prompt-template.md`) before the Workflow returns and writes `{scratch-dir}/coverage-audit.md`.

6. **Fidelity relay — `--deepest` only.** If `--deepest` was set, the Workflow ran the relay before it returned: the synthesizer's pass 1 drafted the document and returned, the script dispatched a continuation agent for each specialist carrying the `FIDELITY_RELAY` request, each answered `FIDELITY_OK` or `FIDELITY_CORRECTION` in `mail/synthesizer.jsonl`, and the synthesizer's pass 2 integrated corrections scoped strictly to misrepresentation of existing synthesis prose. The relay mechanics live in `agents/research-synthesizer.md` (C5). repo-driver's role is only to state the gate: **the relay runs if and only if `--deepest`**. For `--deeper`-only or default runs, the relay does not fire.

7. Workflow agents end when they return — no teardown step. The scratch directory persists.
8. If `--deepest`: proceed to **Step 7.5** before archiving. Otherwise, skip to step 9.
9. Commit:
   ```bash
   "${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/coordinator-safe-commit" "deep-research: complete — {topic-slug}"
   ```
10. Paper trail: it already lives at `{run-dir}/workdir`; no move, no archive step.
11. Commit: `coordinator-safe-commit "deep-research: cleanup"`
12. Present executive summary to PM for discussion. If advisory exists, mention it: "The synthesizer flagged observations beyond scope — see the advisory at `{advisory-path}`." If `--deepest`: mention the atlas artifacts and their locations. Mention the coverage-audit sidecar: "Coverage audit written to `{scratch-dir}/coverage-audit.md` — {present_count} claims present, {absent_count} absent." Mention the durable index artifacts: "Research-synthesis frontmatter prepended to `{output-path}`. Queryable claims index written to `{claims-path}` ({N} claims across {K} chunks)."
