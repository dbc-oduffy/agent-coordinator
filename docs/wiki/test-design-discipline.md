---
provenance:
  - distilled: 2026-11-13
    run_id: 2026-11-13-11h40
---

# Test Design Discipline


Tests prove what they assert and only what they assert. The patterns below are recurring failure modes where green tests masked real bugs — or where iteration on flaky tests sent debugging in the wrong direction.

## Posture: Proportional Test-Running


Proportionality has two axes: *which tests run* (blast radius) and *who is allowed to run them* (invocation authority). The test-breadth ladder below is the spine for the second axis; items 1-4 remain the rule for the first.

**Read the authority axis as load rationing, not permission distribution.** What the ladder rations is spawns on a shared box — a full suite lands its whole spawn volume on a tree every live peer session is also working in, a machine-wide event rather than a verification step (`CLAUDE.md § Build & Test`). **Cite that volume from the measurement, never from memory:** `python3 coordinator/tests/_spawn_budget.py` is zero-spawn and prints the current count against the ratchet's budget. A remembered figure decays silently and has been wrong here by a factor of three. Two misreadings follow from reading it as a permission table, and both end in the same place: **"allowed to X only" is a ceiling, never a licence** — that the EM is the one actor permitted to invoke Tier F/U says nothing about whether this run is worth the machine, and "the EM owns this check" assigns the *decision*, not a standing warrant to run. And when the load is the objection, **delegating does not answer it**: a subagent's run spends the same spawns on the same box, so it moves the load rather than removing it. The grant is about the spawn, not about who holds the shell — which is why it does not travel down a dispatch (§ Corollaries).

**The test-breadth ladder — three tiers.**

- **Tier T — targeted.** A path-scoped invocation naming specific test files, directories, or node-ids that the caller authored or touched (e.g. `pytest tests/test_parser.py`). Allowed to **everyone, including subagents**. Both halves of that definition bind: **the ceiling is relevance, not breadth.** A directory argument naming 1,500 tests the caller never touched is not a large Tier-T run, it is a run the rule never permitted — and a *large* run is not thereby Tier U, because breadth is deliberately not a tier term (a test-count threshold is unverifiable without collecting, unavailable on a zero-spawn hot path, and miscalibrated by absolute counts). Enforcement of the relevance half is asymmetric by caller: **for a subagent, Tier T is file-and-node-id precision — a directory argument is refused**, with the refusal naming that agent's own touched test files as the command to run instead; the top-level EM keeps directory-level Tier T unchanged. A `path::test_name` node-id is always permitted regardless of what the caller touched — it is bounded to one test by construction, which is what keeps pre-existing-failure verification (re-running *the one failing test* you did not author) legal. An agent that has touched nothing yet may still run files and node-ids; it does not fall back to the session-level touched set, which belongs to the EM and to other agents. The collateral a narrower run might miss is the EM's suite-grade confirmation at the wave boundary to catch — not a licence for the agent to widen its own breadth.
- **Tier F — fast tier.** The repo's configured fast-test command, **when that command is itself path-scoped** (names specific test files, directories, or node-ids). Allowed to the **top-level EM only**, and only under a live authorization grant — an explicit PM grant, or the implicit grant held by one of the three ceremonies enumerated below (§ The Three Implicit-Grant Ceremonies), the same session-scoped token Tier U consumes; subagents MUST NOT invoke it regardless. **The fast-test command must be a single command**, not a stopgap: multi-step validation belongs in a wrapper script that accumulates exit codes explicitly, since `&&` short-circuits and silently skips later runners on an early failure. Independently of that, a chained fast-test command (`a && b`, `a; b`, a pipe) is also denied as Tier U today — an invocation guard's configured-command equality check compares the whole configured string against per-segment argv, so a multi-segment value can never match. Don't reshape the prompt to dodge the guard; configure the fast-test command as a single command.
- **Tier U — full suite.** The repo's configured full-suite command, **or any unscoped runner invocation — including a command read from the fast-test config key.** Tier is a property of the invocation's shape, not of the config key it was read from: a fast-test command that names no test-file, directory, or node-id scope is Tier U regardless of which key it was declared under. **Marker filtering is not scope** — a `-m '<expr>'` predicate does not make an otherwise-unscoped invocation Tier F, because it is unverifiable without collecting (`-m 'not cadence'` and `-m 'not nonexistent'` are indistinguishable to the classifier) and because counting it would give every Tier-U gate a one-token bypass. A repo whose fast-test command is unscoped has no reachable Tier F, and has two honest exits: scope the command, **or** — when the fast/full axis genuinely is not path-shaped (a marker-based split over a fast-collecting suite, say) — declare an explicit "unscoped, and here's why" reason in the repo's own test-config frontmatter. That declaration is **not a grant**: it discharges the *unscoped-shape* refusal for exactly the literal resolved fast-test command invoked by the top-level EM, leaves subagents at Tier T, authorizes no full-suite command, and does not lift the concurrency prohibition. **The declaration also does not satisfy the Tier-F grant requirement** — that discharge is scoped to the ungated-Tier-F regime the tiered-invocation-authority amendment ends. A repo carrying the declaration still needs a live grant to invoke its fast tier; the declaration answers *is this command's shape acceptable*, never *is this caller authorized*. It is also **never read by the shape classifier** — a classifier that returned F because a repo declared an exemption would reinstate the exact config-key laundering this design closes off. Undeclared and unscoped is still a refusal. Declaring the same *scoped* command under both the fast-test and full-suite config keys is fine and stays Tier F. Allowed to the **top-level EM only**, and only under a live authorization grant — an explicit PM grant, or the implicit grant held by one of the three ceremonies enumerated below.

**A repo must declare its fast tier's breadth; an undeclared breadth is refused, not assumed
benign.** The three tiers above assume the classifier can form an opinion on a command's shape —
scoped or unscoped. It cannot always: an opaque wrapper invocation (a project script name, a
package-manager task alias) carries no path, node-id, or marker token the classifier recognises
as either shape, and produces zero classifier matches. Treating that silence as "safe to run" was
itself a fail-open hole in the authority layer — a fleet audit across the repos carrying a
`coordinator.local.md` found three quarters of them never actually reached tier classification at
all, declaring either an opaque wrapper the classifier couldn't parse or no `fast_test_cmd`
whatsoever.
The fix is a companion `coordinator.local.md` frontmatter key, `fast_tier_shape`, with exactly two
legal values — `scoped` (the repo asserts its `fast_test_cmd` is path-scoped, for cases the
classifier's own shape-sniffing can't independently confirm) or `unscoped` (the repo's fast tier
genuinely runs full breadth, pairing with the `fast_tier_unscoped_reason` exit above). Any other
value, or the key's absence, means refuse — the resolver does not guess at an unclassified
command's breadth and does not run it. A repo fixes this once, by declaring, rather than by an
operator remembering to audit a wrapper's internals on every invocation.

**Rollout note.** Once the tiered-invocation amendment lands engine-side, every EM session in
every repo carrying a `coordinator.local.md` needs a live grant to run Tier F, not only Tier U (Tier F grant gating).

**A declared-unscoped fast tier does NOT exempt a repo from that grant, and the reason is not
obvious.** Classify the command your ceremony actually executes, not the one your
`coordinator.local.md` declares. `/validate` and `/workday-complete` step-1 both append the
changed-test-path set to the configured `fast_test_cmd` before handing it to the gate, and the
declaration check is an exact-equality match — an appended-path command is a superset, so it does
not match the declaration and the R6 `fast_tier_unscoped_reason` exit does not cover it. The bare
command can therefore classify Tier U and be R6-discharged while the diff-scoped command those two
surfaces really run classifies **Tier F** and refuses absent a grant. Measured in the control-plane
engine repo, the first repo to hit this:

```
bare        -> [('U', 'python -m pytest')]                       -> proceeds (R6-discharged)
diff-scoped -> [('F', "the repo's configured fast_test_cmd")]    -> refuses (no grant)
```

The trap bites exactly the repos whose bare fast tier looks exempt. If your repo declares an
unscoped fast tier and you concluded from that alone that the grant does not reach you, re-check
against the diff-scoped form.

### The Three Implicit-Grant Ceremonies

Exactly three ceremonies **hold** an **implicit test-invocation grant** — a single session-scoped
grant now covering **both Tier F and Tier U** (Tier F grant gating) — no PM ask needed when a Tier-F or Tier-U run occurs on their path: **`/workday-complete`**, **`/workweek-complete`**, **`/merging-to-main`**. These three, and only these three. Holding the grant is distinct from *writing* a token: **`/merging-to-main`** and **`/workweek-complete`** both write one, because both genuinely run Tier U. `/workweek-complete` writes its token at Step 0.9, ahead of two downstream Tier-U consumers: its own Step 2 `node "$CLAUDE_PLUGIN_ROOT/tests/plugin-ecosystem/run.js"` (an unscoped runner invocation — Tier U under the tier ladder's disjunctive definition regardless of how it is reached, distinct from that same step's separately-scoped `fast_test_cmd` resolution), and Step 8's dispatch of `/parallel-code-review`, whose Test-Output Capture step runs the full suite and gates that run on a live `tier-u-grant-cli check` (`skills/parallel-code-review/SKILL.md` § Test-Output Capture). **`/workday-complete` remains the one ceremony of the three that holds the grant but writes no token today** — its test step really is `fast_test_cmd` (Tier F) only, executed inside the control-plane engine's `workday_complete` assembler as a `directives[]` entry, a process-boundary case invisible to `PreToolUse(Bash)`, so no Tier-F grant check fires on that path yet either. Having `/workday-complete` write its own token was considered and **deliberately dropped** (PM decision: `/workday-complete` writes no grant token) rather than left pending on that seam being gated. This is the settled end state: the ceremony writes no token and its fast run rides the implicit grant it already holds. Do not read this paragraph as describing a change still on its way. The load-bearing hazard that motivates withholding the write there is unchanged: a session-scoped grant with no expiry would otherwise silently authorize unrelated Tier-U runs for the rest of the session — do not "helpfully" re-add a token write to `/workday-complete` without first confirming its ceremony has grown an actual unscoped Tier-U invocation to justify it. `/workstream-complete` is deliberately NOT among the three grant-holders — it is a cheap, no-build ceremony that stays test-free by PM decision (see `workstream-complete-review.md` § Cost profile); execution of the full tier is pushed to `/workweek-complete` (the ceremony that actually runs Tier U), not to `/workday-complete` (which holds the grant but never invokes it, per above). Any other cadence point that wants a Tier-F or Tier-U run needs an explicit PM grant, not an assumed one. Other documents citing this list should cite this section (`test-design-discipline.md § The Three Implicit-Grant Ceremonies`) rather than re-enumerating it.

#### Handback — a ceremony's grant is scoped to the ceremony, not the session

**Status, stated first so nothing below is misread as live behaviour: this is the agreed contract,
not yet the implementation.** The mechanism exists (`tier-u-grant-cli revoke`, exit 0 whether or not
a grant existed) and has **zero callers**. Emitting the calls is the control-plane engine's work, at
the ceremony assembler seams; asked 2026-08-04. Until that lands, a ceremony-minted grant still
lives for the rest of the session. Do not write anything that claims otherwise.

**The contract.** A ceremony that mints a grant hands it back when the ceremony ends. The window is
the ceremony, not the session.

**The handback is guarded, and the guard is the load-bearing part.** `revoke` is unconditional
within a session — it unlinks whatever grant the session holds, regardless of who minted it. So a
bare revoke-at-end would silently destroy an explicit PM grant that happened to be live. The
handback therefore reads the record first and hands back **only** a grant that was minted by a
ceremony (`granted_by == "ceremony"`) **and** names this ceremony (`ceremony == "<this one>"`).
Anything else is left alone. **An explicit PM grant is never revoked by a ceremony** — it was
granted deliberately at a wider scope than any one ceremony, and a ceremony eating it would make
the PM re-grant for reasons they never see.

That guard is expressible with the CLI as it stands — the record carries both fields, and
`tier-u-grant-cli read` prints it — so this needs no schema change and no token-shape change.

**Nesting resolves under the guard rather than needing a special case.** `/workweek-complete` Step
16 invokes `/merging-to-main`, which mints its own grant at its open; there is one grant file per
session, so the nested write replaces the outer one. The nested ceremony's handback then matches and
fires; the outer ceremony's handback finds no matching grant and correctly does nothing. Both of
`/workweek-complete`'s Tier-U consumers (Step 2, Step 8) fire before Step 16, so nothing downstream
of the nested handback needs the grant.

**`/workday-complete` is asymmetric on purpose.** It mints nothing today, so it hands nothing back —
a revoke there could only ever destroy a grant another actor minted, which is exactly what the guard
exists to prevent. Whether that ceremony should gain a grant write of its own is a live,
separately-sized question, and it is NOT settled by this section: it reverses a PM decision: `/workday-complete` writes no grant token,
and that standing prohibition still binds until re-amended on the record.

**Why this is written here and not in the ceremony bodies.** These three grant writes are prose
instructions today — the engine emits none of them — which means "auto-grant" is currently something
the operator remembers rather than something the system does. Restating the handback as three more
prose instructions would reproduce that defect, so the contract is stated once, here, and the
ceremonies cite it.

Corollaries: subagents get exactly one rung — Tier T. A dispatch brief must never contain a Tier-F or Tier-U command, and **a live grant does not travel down a dispatch** — it authorizes a load the machine can absorb once, not the same load re-spent by a delegate. An EM told the run is too expensive and answering by dispatching it has not honored the objection; it has hidden the spawns behind an agent boundary. Concurrent suite runs are forbidden outright regardless of tier — see `test-environment-discipline.md` §6 (shared-tree concurrent edits produce fake assertion failures on HEAD-correct constants; §5 covers a narrower, more severe variant — native access violations that abort the pytest process outright).

1. **Selection by blast radius.** A small change runs *focused* tests (touched modules' own tests) + *impact-based* selection (tests plausibly affected) — NOT the full suite. The everyday runner is the impact subset — Tier T (or Tier F for the EM at a cadence point), never Tier U.
2. **Full/regression suite = cadence points only** (`/workweek-complete`, `/merging-to-main` — see § The Three Implicit-Grant Ceremonies above; `/workday-complete` holds the same implicit grant but its own test step is `fast_test_cmd`, Tier F only, with no Tier-U invocation on its path today) — explicitly NOT per-change or pre-commit, and explicitly NOT `/workstream-complete` (cheap and test-free by PM decision) or `/validate` (resolves `fast_test_cmd`; when the resolved command is scoped it is Tier F and now requires a live session-scoped grant before `/validate` invokes it — absent that grant `/validate` refuses, and `/validate` itself never writes one; where the resolved command is unscoped and the repo has not declared `fast_tier_unscoped_reason`, `/validate` refuses rather than running the full tier ungated. Either refusal names the same exits: scope the command, declare the unscoped reason (unscoped case only), ask the PM for a session grant, or use a granted ceremony — see § Tier F grant gating). N=0 at those gates is unchanged; this changes *when* the full run fires, not the pass bar. The full run is Tier U: EM-invoked, grant-gated, never a subagent action.
3. **Commits are quick-saves — never test-gated.** Running the fast tier "before committing" is a non-sequitur on a shared review-buffer branch — commits there are quick-saves, not release gates. Save freely.
4. **Cap parallelism at the cores the box has idle.** The worker count is COMPUTED at invocation (root `conftest.py`, `_worker_cap`): the physical cores minus the 1-minute load, two always kept free, down to one on a busy box; where no load average exists (Windows) it is `max(1, physical*3//4)`. The machine-local key `test.xdist_workers` lowers it further. A run without `-n` distributes by default at lowered CPU priority; a run naming only files gets at most `max(4, files)` workers; `-n 0`, `--pdb`, `--trace`, `-s`, `--collect-only` and node-id-only runs stay in-process. A repo without that hook passes `-n <N>`. It is NOT a static `addopts` literal (pytest-xdist has no percentage/expression syntax; only integer literals are valid as static `addopts` values on a shared concurrent-EM box — `-n auto` uses 100% of cores and is antisocial here). Never let `-n auto` be the *effective* worker count on a shared box — always pass `-n <N>` explicitly at invocation (the CLI value overrides `addopts`).

See the "Targeted tests during fix-loops" bullet (~§95) for the fix-loop/gate split; §97 for why going sequential is the wrong lever; `concurrent-em-hazards.md` (~line 384, "full-suite spins during concurrent EM activity are unstable signal") for the shared-box rationale.

### Verify once and trust it — no stacked reruns or background waiters at close

A verification run — a test suite, an acceptance-oracle check, any invocation that spawns
subprocesses (`npx bats` spins up Node per call) — runs **once, in the foreground, and is
trusted.** Repeated reruns "to characterize" a result, plus background until-loop waiter shells
left stacked behind them, compound into RAM holds that drag or destabilize a shared box (specimen:
an acceptance-oracle close at `/workstream-complete` piled ~64 node/bash processes this
way). **A single non-reproduced failure on a shared, moving tree is noise pending reproduction** —
that session's intermittent failure was pre-existing and cwd-dependent, not a regression, and five
reruns to "characterize" it was itself the over-investment the first failure's own detail already
answered. Chase a suspected flake only with a named reason to believe it is real **and**
reproducible, and reproduce it with one additional foreground run, never a rerun loop.

### "Full suite green" is not a plan acceptance criterion — write ACs against the scoped tier

**PM ruling, verbatim:** *"I don't like 'all tests must be green' as a plan item."* Struck from a
ratified plan at execution time, with the grant the AC would have required declined in the same
breath. Two reasons this is the wrong AC shape, and the first is now mechanical under the ladder
above: (1) since both Tier F and Tier U require a live session-scoped grant, a plan carrying a
whole-repo run as an AC manufactures a PM interrupt at the worst possible moment — after every
chunk has landed and the plan is otherwise closeable. (2) It over-claims: a plan is answerable for
the surfaces it touched, not for the health of every unrelated test in the repo, and a red suite
from a peer's concurrent work would block a plan that broke nothing.

**How to apply.** Name the specific test files covering the surfaces the plan changes — a green
targeted (Tier T) run is sufficient evidence to commit. If a plan genuinely needs whole-repo
evidence, that belongs at a ceremony gate (`/workstream-complete`, `/merging-to-main`) where the PM
is already in the loop, not as a plan AC. When an already-ratified plan carries a whole-suite AC,
strike it on the record with the PM's ruling rather than silently skipping it — a skipped AC and a
struck AC read identically six weeks later, and only one of them is honest.

*Source: promoted from auto-memory at workstream-complete; corroborated the same day by a plan
chunk that closed its own scoped AC (three named schema test files) green without incident while
the plan's whole-suite run was declined for lack of a grant.*

## 1. Spike Pass-Conditions Must Match the Actual Wire Path

A spike that confirms "subsystem registration succeeds" or "object lookup returns non-null" doesn't prove the subsystem's outbound code path is functional — early-return guards (`IsRunningCommandlet`, `IsRunningClientOnly`, `IsRunningDedicatedServer`) commonly leave a subsystem registered-but-half-initialized.

**Frame spike acceptance as "send a message and observe its arrival on the other side," not "look up the object and check non-null."**

A spike that confirmed `GEditor->GetEditorSubsystem<X>()` reachable failed to catch that `ConnectionManager.IsValid()` was false in commandlet mode — costing one full smoke-run cycle to surface what a round-trip pass-condition would have caught immediately.

## 2. Grep-Guard Tests Must Avoid the Forbidden Token in Their Own Source

A test that greps the handler file for `"UCableComponent"` and asserts absent will fail when the handler's own negative-spec docstring lists `# - Use UCableComponent (forbidden)` for human readers — the test's own forbidden-token sentinel fires on legitimate negative-spec mentions.

**Defense (belt-and-suspenders, neither alone is sufficient):**

1. **Runtime-assemble** the forbidden token: `FORBIDDEN = "UCable" + "Component"` so it never appears literally in the test source.
2. **Strip docstrings/comments** in the test's scanner so legitimate negative-spec mentions don't fire the guard.

Applies to any anti-pattern lint test in any language.

## 3. LIKE-Pattern AC Tables Mask Separator/Normalization Bugs

`LIKE '%suffix%'` predicates don't care about separator characters in the prefix — three live consumers can be silently broken on path comparison while the customer-sim AC table passes clean.

**Rule:** AC tables for any artifact carrying paths must include at least:

- One **full-path-equality** assertion (`= 'exact/path/here'`).
- One **read-time-consumer-output** assertion (live-source, live-signature, drift-detection populated) — not only LIKE-shaped queries.

LIKE is fine as one of several predicates. It is not fine as the only predicate.

## 4. Test Scenarios Cover Code Paths, Not Entity Names

For parameterised entry points: name scenarios after the **code path**, not the entity. Require at least one entity per uncovered placeholder/transport.

A test suite organized by entity (one test per game class, one per service, one per table) leaves placeholders and transports silently uncovered. A suite organized by code path forces the design question "which entity exercises this branch?" and surfaces gaps as missing test fixtures rather than missing assertions.

## 5. Land Regression-Net Tests BEFORE the Refactor That Depends on Them

When planning a wave touching 5+ files of similar shape, ask: "is there a test net that lets me verify byte-stability after?"

If no, **build the net first.** Investment compounds across all downstream refactors. Building the net post-hoc means proving correctness without baseline — which empirically devolves into "the diff looks right" and one-by-one regression chasing as failures surface days later.

## 6. Exit Codes That "Mean Failure" May Be Truthful Contract Reports

When a batch job returns a non-success exit code, **read the handler's exit-code contract before diagnosing a crash**, GC teardown bug, or RHI shutdown issue. A handler that returns 30 (TerminalData) when ANY item failed is correct *if* the AC table predicted some items would fail.

**Concrete failure:** state-tree-headless workstream wasted a full session diagnosing a "teardown crash" that didn't exist — handler was truthfully reporting C3's AC-expected `COLOR_NAME_COLOR_MISMATCH`. Before adding `TStrongObjectPtr` roots / GC traces / RHI-shutdown theories, read the handler's exit-code line and ask: "is this the contract reporting truthfully?"

**Fix shape:** encode AC expectations in the input data (`expected_failure: true` in the manifest item), not in a separate harness layer. Handler then distinguishes expected from unexpected failures and gates exit code on unexpected-only.

## 7. Iteration-Debugging Signal Is Failure-Mode Shift, Not Failure Count

When iterating fixes against a noisy test suite, comparing the *count* of failures across runs can mask real progress.

`postfix5` and `postfix6` of the recipe-smoke suite both reported "3 failed" but the failures were structurally different: afterAll-hook timeouts + `READINESS_TIMEOUT` cascade vs. clean per-handler MCP request timeouts. The count held steady; the failure *class* shifted from harness-defect to handler-defect — which is the harness fix succeeding.

**How to apply:** for any iterative fix loop against a flaky suite, compare run N+1's failure messages line-by-line against run N's, classify each by root-cause family, and only declare regression if a *new failure class* appears.

## 8. Contract Change → Grep ALL Assertions Over the Contract

When landing a code change that alters the runtime contract of a function (retry semantics, return shape, error type, sleep durations), grep the existing test suite for assertions ON that contract — not just ON that function — and update any test still encoding the old shape, even if it's outside the immediate WS scope.

**Concrete failure:** WS-4 introduced a 3-attempt respawn-with-backoff loop that sleeps `[1, 2]s` between attempts on `ConnectError`. The pre-existing test `test_connect_error_path_unchanged` asserted "VRAM backoff sleeps `(1, 2, 4)` must NOT appear on a ConnectError path" — written to lock down the *old* (no-retry) contract. After WS-4 landed, that assertion silently became wrong: the 1s/2s sleeps now DO appear by design. The targeted per-WS pytest invocations passed because none ran the affected test module; only a broader sweep caught it.

**Rule:** after validating a contract-changing WS via its own targeted tests, run the closest-adjacent test modules (anything that imports the changed module) before declaring done. For sleep/retry semantics specifically, grep for `sleep` + the function name, not just the function name.

## 9. Vacuous-Pass Risks: Anchor Path Inputs Outside the Test's Own Cwd

A test that calls into production code with `Path(".")` (or any cwd-relative root) passes by accident: it's scanning the test runner's working directory, not the asset under test. The assertion can be structurally satisfied by completely unrelated files that happen to live wherever pytest was invoked from.

**Rule:** test inputs that represent a "scan root" or "project root" must be a tmp_path fixture, a baked-in test-data directory, or an explicit absolute path under the repo. `Path(".")`, `Path.cwd()`, and bare relative paths in test bodies are forbidden — they make the assertion silently dependent on invocation directory.

A grep-guard for `Path("\.")` and `Path\.cwd\(\)` in `tests/` catches the common shapes; both belt-and-suspenders rules from §2 apply if the lint test itself must reference the forbidden token.

## 10. Mock at the Helper Boundary, Not the Stdlib Boundary

Patching standard-library entry points one level below where the production code calls them lets the production code reach the real layer through a sibling API and bypass the patch silently.

- **`importlib.import_module` patches leak through `importlib.resources.files()`.** A test that patches `importlib.import_module` to inject a fake module never intercepts code that resolves the same package via `importlib.resources`. The patched call returns a stub; the unpatched sibling resolves the real package and the test passes against unintended bytes.
- **Network-layer mocks leak through real subprocess spawns.** A pytest fixture that mocks `urllib`/`httpx`/`requests` does not stop a child process the production code spawns from making real network calls. The spawn itself is the leak surface — the network mock applies to the parent's address space only.

**Rule:** mock at the *helper boundary your code calls*, not at the stdlib boundary one level below. If the production code calls `our_module.load_resource(name)`, patch `our_module.load_resource`. If it calls `our_module.spawn_worker(cmd)`, patch `our_module.spawn_worker`. Patching `importlib.*`, `subprocess.*`, or `urllib.*` directly is a code smell — every sibling API in that stdlib module is now an escape hatch the test does not cover.

A test fixture that does not own a thin helper layer over the stdlib should add one before adding more patches.

**The same shape recurs one level up: a fake/mock that re-implements the code-under-test's own logic is structurally blind to bugs in that logic.** Connector tests whose fake transport rebuilt the client's own URL-path templates could only ever reproduce a bug in that templating, never catch one — a Confluence v2 `/wiki` double-prefix 404 shipped because every test drove such a fake and none exercised the real client's URL-building. When a bug slips a suite, check whether the test exercises the real construction seam or a parallel reimplementation of it; a fake that shares the author's assumptions is no more independent than mocking the boundary one level too deep.

## 11. Smoke Fixtures Must Clear the Agent's Pre-Flight Gates

When the rule under test is downstream of a pre-flight gate (size threshold, schema validator, format check), the smoke fixture must satisfy the gate. Otherwise the smoke validates the gate's rejection path, not the rule.

**Concrete failure:** a smoke-test fixture for an agent with a 1KB size pre-flight came in at 200 bytes. The pre-flight rejected it before the rule ever ran; the smoke "passed" because the rejection was the expected error class for malformed input. The actual rule under test was never exercised.

**Rule:** when authoring a smoke fixture for an agent or pipeline with pre-flight gates, list the gates in the fixture's docstring and confirm each one is cleared. If the rule under test *is* a pre-flight gate, the fixture must vary on inputs that exercise both sides of the gate, not just the failure side.

## 12. Regression Gates on Synthetic Baselines Are Worse Than No Gate

A regression gate that bootstraps from an all-zero, all-empty, or otherwise degenerate baseline returns false reassurance: any non-degenerate measurement looks like an improvement, and any actual regression is hidden under "still better than zero."

**Rule:** any regression-gate harness must detect synthetic/degenerate baselines (all-zero arrays, empty datasets, single-sample populations) and emit a *warning* verdict, never a pass. Pass requires a real baseline with non-trivial variance. The gate should refuse to run rather than ratify a meaningless comparison.

This composes with §1: a gate's pass-condition must be the actual signal, not a structural property the degenerate baseline already satisfies.

## 13. Buffer-and-Decide Beats State Machines for Line-Shape Data

Parsing line-shape data (log lines, CSV, key:value tuples) with a state machine is brittle — state-transition tables drift as input vocabulary widens, and each new line variant forces a fresh state plus transitions from every existing state into it. Prefer buffer-the-frame-then-decide patterns: read the full logical record into a buffer, then run a single classifier on the buffered content. State machines for line shapes are a 2010s anti-pattern; modern parsers buffer the frame and dispatch once.

## 14. Cumulative-Sweep Validation Closes Cluster-Closure Verdicts

A test cluster that runs green in isolation is not green for shipping. Sibling-test pollution (shared `sys.modules` state, namespace-package shadowing, fixture leak, autouse side-effects, monkey-patch teardown order) only surfaces under the full collection — the same modules imported in a different test-discovery order can swap green for red.

**Rule:** a cluster is not closed on its own targeted invocation — the cumulative sweep (the full test-suite path the CI gate uses) is the verdict, the targeted invocation is only a debugging tool. Applies to any test runner that maintains shared global state across collection (pytest, jest, vitest, go test with cached compilation, ctest). "Green in `pytest tests/feature_x/`" is hypothesis; "green in the full pytest invocation the CI runs" is signal — and that signal-grade run is Tier U (§ Posture: Proportional Test-Running): the top-level EM's grant-gated gate run, not something the cluster's own author fires to self-certify. An agent closing a cluster reports its targeted green and defers the sweep verdict to that gate run.

This composes with §8 — a contract change can pass per-WS targeted tests and fail the cumulative sweep when an unrelated module imports the changed contract.

**Isolation is a failure mode, not a virtue, and it recurs across unrelated failure shapes.** Six failures in one session shared a single signature: a real check, running in conditions that quietly excluded the failure it existed to catch — tmp-dir isolation that made both the correct and reverted relpath direction return the same value; a regression test that passed alone and broke collection in the real suite; a discriminator filter that dropped every record and rendered a valid-looking empty section; an assertion satisfied by boilerplate; a schema loader that advertised a two-entry vocabulary instead of erroring on zero; a reviewer agent that could not scaffold and so returned no findings, indistinguishable from clean code. Before trusting green, ask what the check could NOT have observed — run it in the configuration it will actually face (both file orders, both relpath directions, the real PATH), and prefer a loud failure to a plausible degraded result.

## 15. Sibling-Surface Parity Tests Catch Capability Divergence at Design Time

When a system has parallel surfaces — sibling MCP tools, sibling CLI subcommands, sibling API endpoints, sibling handler classes — capability divergence between them is a predictable bug class. One sibling gains a flag, validation rule, or output field; the others drift behind silently. Manual audits catch it eventually; parity tests catch it at design time.

**Rule:** for any N-sibling surface, write at least one **parity test** that asserts the N siblings expose the same capability set on a chosen axis (flags, output keys, error classes, validation rules). The test enumerates siblings dynamically (registry walk, glob, introspection) rather than hardcoding the list — a new sibling missing the capability fails the test on the day it lands, not three sprints later.

Parity tests are cheap relative to the bugs they prevent. Default-on for any registry of ≥3 sibling surfaces.

## 16. Real-Shell Tests for Real-Shell Semantics

A Python (or any host-language) re-implementation of shell parsing logic structurally cannot reproduce shell-language bugs — quoting, expansion order, IFS handling, glob semantics, signal propagation, exit-code masking through pipelines. A test suite that asserts "our parser matches what bash would do" by re-implementing bash's rules in Python is testing the re-implementation against itself.

**Rule:** when the production code's correctness depends on real shell behavior (process spawning, pipelines, redirection, env-var inheritance, signal handling), include at least one test that invokes the real shell — `bash -c '...'`, `pwsh -Command '...'`, etc. — and asserts on the observed result. Re-implementations are fine as fast-path unit tests, but the integration gate must touch the real interpreter.

Same logic applies to any other "we re-implemented the rules" pattern: JSON-Schema validators, regex engines, glob matchers — the canonical implementation is the gate, the re-impl is a convenience.

## 17. Name-Promises-Behavior vs Docstring-Admits-Shape-Only

A test named `test_handler_rejects_invalid_payload` whose docstring says "this verifies the handler accepts the payload structure" is a failing test masquerading as passing. The name promises behavior coverage; the docstring admits the test only checks structural shape, not the named behavior. Future readers grep the name, see green, and trust the named behavior is covered when it isn't.

**Rule:** a test's name and docstring must agree on what is verified. If a test only confirms input shape (typecheck, schema-fit, parse-success), name it `test_handler_accepts_payload_shape`, not `test_handler_rejects_invalid_payload`. EM-side recipe during code review: grep for tests whose docstring contains "shape only", "does not exercise", "stops short of", "structure not behavior" — the docstring is admitting a gap; the name probably isn't. Either rename or write the missing behavior assertion.

This composes with §1 (spike pass-conditions must match the wire path) and §11 (smoke fixtures must clear pre-flight gates) — all three are failure modes where a green test does not exercise the claimed behavior.

**The name/body version of the same gap: a test whose NAME correctly enumerates every input shape a spec requires, but whose BODY only constructs a subset of them, reads as coverage it does not provide.** A test named for three shapes built the first, then passed it through a helper that wrapped it in an envelope before calling the function under test — so the test exercised the second shape twice and the third never, while the implementation's parameter was typed to accept only the wrapped shape. Both the implementing and test-authoring executor reported that acceptance criterion PASS; neither lied, because each checked the artifact visible to them and the test name asserted coverage the test body did not provide. A drifted test name is worse than absent coverage because it is counted as evidence — catch it by re-reading the AC's own enumeration against what the test body actually constructs and what the function signature actually accepts, not by trusting the name.

## 18. Test Data Degeneracy Is Not a Checker Bug

When a structural-test checker (overlap detector, schema validator, dedupe scanner) fires on test inputs that *are* degenerate by construction — synthetic fixtures with intentionally overlapping rows, fixtures shared across joinery cases — the bug is not in the checker. The checker is reporting truthfully against degenerate input.

**Rule:** before refactoring a checker that fires on test data, inspect the fixture. If the fixture is degenerate (intentionally overlapping for test purposes, shared across joinery cases, hand-rolled to exercise a corner case), fix the input or extend the checker's whitelist — don't relax the checker's signal. Composes with §6 (truthful exit-code contracts): the checker is the analogue of the exit-code-reporting handler.

## 19. Golden-Snapshot Suites Need Identifier Normalization

A golden-snapshot test that inlines file content captures per-install identifiers — git SHAs, PIDs, timestamps, install-id UUIDs — verbatim. Every commit between capture-time and run-time breaks the test until the normalizer covers the identifier shape, even though the assertion the test is *trying* to make is "this file has the expected shape," not "this file contains exactly this SHA."

**Concrete failure:** an umbrella golden inlined a plugin's version-file content unnormalized. An install script writes `git rev-parse HEAD` into the version file at install time. The next ordinary commit moved HEAD; the test that had been GREEN at capture-time was RED at next-commit-time with a one-character diff in the recorded hash. The file's *presence and 40-char-hex shape* are the install end-state contract — the *specific SHA* is per-install ephemera.

**Rule:** golden-snapshot suites must run inputs through an identifier normalizer before comparison. Standard patterns:

- 40-char hex SHA → `__GIT_SHA__` (regex: `\b[0-9a-f]{40}\b`)
- PID shapes → `__PID__`
- ISO-8601 timestamps → `__TIMESTAMP__`
- UUID4 → `__UUID__`
- Floating-point timing values → `__DURATION__`

Maintain an excluded-paths list for log/transient directories that the snapshot should not even attempt to compare — `_normalize_string` consumes those at the glob layer, not the per-line layer.

The normalizer is itself test-covered: feed in real CI outputs and assert that two captures from different installs produce byte-identical normalized output. A snapshot suite without this self-test silently re-introduces flake every time install infrastructure adds a new per-install identifier.

Composes with §1 (snapshot pass-condition must match the contract — *shape*, not *exact bytes*) and §8 (contract change → grep all assertions over the contract — installer changes ripple through every golden the installer touched).

## 20. Swappable-Sink Indirection Needs a Wire-Up Integration Test

A logging/event/metric sink with swappable indirection (`_log_fn = default_log; def log(...): _log_fn(...)`) lets tests inject a recording sink to assert the shape of what got logged. The architectural intent is good — production code stays decoupled from concrete sinks. The trap: synthesis-shape tests pass whether or not any caller actually calls the indirection. The test swaps the sink at the indirection's own boundary; the production path that should call through the indirection never does, and the test never notices.

**Concrete failure:** a silent-fallback hardening workstream introduced `_log_fn` as a swappable sink for `__embed_sidecar_fallback_event__` ledger rows. The wire-up call from the fallback path was never added — `_log_fn` had no callers in production code. Tests passed by patching `_log_fn` directly and asserting the patch's recorder. The bug surfaced four days later when a bucket-c rescue grep found zero ledger rows in real runs.

**Rule:** any swappable-sink design needs at least one **wire-up integration test** that drives the production code path end-to-end (real entry point, real argument shape) and asserts the recorder saw the call. The sink-shape unit test is the floor; the wire-up integration is the ceiling. If the only test that exercises the sink is one that patches the sink itself, the indirection is functionally inert and the test is asserting against its own patch.

Greppable smell during code review: a test that imports `_log_fn` (or the equivalent indirection variable) directly and patches it. That test alone does not prove production code calls through. Pair with a test that runs the public-API caller and asserts the indirection fired.

Composes with §10 (mock at helper boundary not stdlib): both are "patch-the-wrong-layer" failure modes — §10 patches too deep, §20 patches the swap point so the production wire-up is bypassed entirely.

## 21. Swappable-Sink Shape Tests Must Be Paired With Wire-Up Integration Tests

(This is a deeper framing of §20 for cases where the swap point is a module-level variable, not a class attribute. The principle generalizes.)

A swappable-sink hook (`_log_fn`, `_emit_fn`, `_record_fn`) is functionally inert if no production caller ever invokes it. Synthesis-shape tests pass either way — they patch the swap point directly, assert the patch recorded the call, and never exercise the production code path that is supposed to invoke the indirection. Existing tests patching the sink as the swap point will pass even when the production wire path is broken.

**Rule:** pair every sink-shape test with at least one integration test that (1) enters through the real public-API entry point, (2) drives the production code path end-to-end with real argument shapes, and (3) asserts the recording sink saw the expected call. "The only test that exercises this sink patches the sink itself" is the smell. Greppable review signal: a test file that imports `_log_fn` (or equivalent) directly without also importing the public entry point that calls through it.

Composes with §10 (mock at the helper boundary, not the stdlib boundary) and §20 (swappable-sink indirection needs a wire-up integration test).

## 22. Leakage Tests and Coverage-Floor Goldens Are Complementary Lenses

**Leakage can pass vacuously when the upstream detector emits nothing.** An engulfing ERROR node drops the scope entirely, leaving nothing to overlap with the forbidden span — so 15/15 leakage tests pass green while goldens silently encode 0-reflection across the same regions. The vacuous-pass mechanism: zero scopes → zero overlaps → zero leakage → green. The golden catches it by asserting the producer actually populates the contract.

Either lens alone is a false signal for overlay/refiner correctness:

- **Leakage-only:** an ERROR-overlap leakage test can pass vacuously when the upstream detector returns no scopes in the affected region — zero emissions, zero leakage, green. No detector, no problem — but the coverage gap is invisible.
- **Golden-only:** a coverage-floor golden pins pre-fix broken behaviour as the baseline. A golden captured before a bug is fixed treats the bug as the correct output; the gate passes until someone re-captures.

**Rule:** for any overlay or refiner component, instrument *both* lenses. The leakage test proves the overlay does not emit in regions it should not touch; the golden proves the overlay emits correctly in regions it should touch. Only with both does green carry signal.

## 23. Install-Validation Must Assert Exact Plugin ID-Sets, Not Just Absence of Errors

A hookimpl that silently swallows `ImportError` at registration time masks packaging gaps. The hookimpl registers (or appears to), the test that checks "registration didn't raise" passes, and the missing dependency never surfaces until a downstream call attempts to use the plugin.

**Rule:** install-validation tests must:

1. Run from a **clean editable install** (`pip install -e .` in a fresh venv), not a path-hacked test runner.
2. Assert the **exact set of registered plugin IDs** — not just "no exception raised." A missing plugin produces a smaller-than-expected id-set, which a set-equality assertion catches; "no exception" does not.

Fail-soft `ImportError` catches in hookimpl bodies are the common vector. When auditing a plugin registry, grep for `except ImportError: pass` or `except ImportError: return` patterns in hookimpl entry points.

**Shipped-in-code does not equal enabled, and the live host is the only validator that proves the difference.** An integration or plugin can pass every unit test and still be silently non-functional in the real host — a `.lsp.json`/`.mcp.json` validator can reject a shape the unit tests happily accepted, because the unit tests never round-trip the artifact through the host's own loader. For any agent-facing integration deliverable, the closing acceptance MUST exercise the real host surface (reload/restart the host, then observe) in addition to unit tests, not instead of the exact-ID-set check above — a passing set-equality assertion and a functioning plugin are two different claims, and only the second is proven by driving the actual host.

## 24. Heavy-Boot CLIs Warrant Unit-Shape Integration Tests, Not Subprocess Shape

When a CLI has a heavy collaborator that dominates startup time (database initialization, model loading, MCP server bootstrap), subprocess-based integration tests are slow, flaky, and environment-sensitive — they also fail to isolate which component caused a failure.

**Rule:** for heavy-boot CLIs, write integration tests that mock the heavy collaborator at its boundary and invoke the CLI's internal entry point directly (not via subprocess). This is faster, deterministic, and exercises the same surface the subprocess test would exercise — the CLI's argument parsing, routing, and output formatting — without paying the startup cost.

Shape: `mock.patch("module.HeavyCollaborator")` + call the CLI's `main()` directly + assert stdout/stderr/return-code. Subprocess shape is appropriate only when the test's *goal* is specifically to verify the process launch path (e.g., entrypoint script resolution, shebang handling, exit-code propagation through shell).

## 25. `xfail` Markers Absorb Test-Infra Exceptions Silently

A test marked `@pytest.mark.xfail` will show as `xfail` (expected failure, green-adjacent) for *any* exception — including test-infrastructure exceptions (import failures, fixture teardown errors, conftest bugs) that have nothing to do with the cited failure mode. The marker is consuming failures you don't own.

**Rule:** before trusting the green-adjacent state of an `xfail` test, verify the cited failure mode is actually what's producing the `xfail` result:

1. Run with `--runxfail` to surface the raw exception.
2. Confirm the exception class and message match the documented failure mode.
3. If the exception is from test infrastructure (not from the production code under test), fix the infrastructure before trusting the xfail classification.

Corollary: `xfail(strict=True)` is safer — it becomes `xpass` (unexpected pass, red) when the test starts succeeding, forcing re-evaluation. Plain `xfail` stays silent on both "still broken as expected" and "broken for wrong reason."

*See also: `cross-platform-ci-discipline.md` — marker conventions for local cross-platform validation: `cross_repo_fix_locus` deselection and hardware-gated skip-with-explanation. §25's named-marker-over-xfail rationale is the portability anchor for that wiki's test-marking primitives.*

## 26. "Pre-Existing Failure" Framing Is Provisional When a Recent Gate Could Have Created It

 A failure that appears "pre-existing at baseline" may have been *created by* a recently-introduced validation gate — the gate now lives at baseline, so failures it produces inherit the baseline's age. Attribution by file-age or grep-on-failure-string finds the test, not the cause.

**Rule:** before accepting "pre-existing failure" as a reason to defer or suppress, grep `git log --oneline -- <test-file>` and `git log --oneline -S '<gate-symbol>'` for gate-introduction commits within the suspect window. If a new gate landed adjacent to the failure's first appearance, the failure was *created by* the gate addition, not inherited. Fix the gate alignment, do not defer the failure.

## 27. Source-Level Tripwires Beat Empirical Timing Probes for Async Regression Nets

**`inspect.getsource()` substring assertions are the robust shape for "use this idiom at this call site."** Async timing probes fail when upstream `await` yield points let a sentinel fire before the blocking call starts — making the test pass under both broken and fixed code. The source-level tripwire is mechanical and deterministic: assert that `asyncio.to_thread(self._spawn_and_poll)` appears in the source AND that `= self._spawn_and_poll()` does not. If the call shape regresses, the grep fails immediately without any timing dependency.

Async timing tests have too many yield-point escape hatches. A test that "blocks the event loop for >N ms" can be defeated by adding a single `await asyncio.sleep(0)` in the middle of a sync block, or by the test environment's clock resolution being too coarse to catch the regression.

**The robust shape is a source-level tripwire:** grep the async-handler code for `time.sleep`, blocking `requests.*` calls, sync `open()` of files above threshold, `subprocess.run` without `asyncio.to_thread`, etc. — fail at static-analysis time, not at flaky test-time.

Empirical timing tests are belt-and-suspenders, not the primary contract. If both exist, the timing test supplements the tripwire; it does not replace it.

**Generalizes:** for any property best stated structurally — no sync call inside async, no allocation in a hot loop, no global state in a pure function — the source-level grep IS the primary regression net. When you find yourself writing a timing-based or sampling-based probe to enforce a structural invariant, stop and ask whether a static grep on the production source would enforce the same invariant deterministically.


## 28. Awk `\b` Word-Boundary is Not POSIX-Portable — Silent Literal-Match Failure

 Pruner Rules 5/6/7 used `\b(FIXED|...)\b` in awk to match closure keywords as whole words. Tests against em-dash-bounded fixtures passed; tests against bracketed-status fixtures and real files failed silently. Git Bash gawk treats `\b` as either a literal backspace match or a no-op depending on dialect — neither is a word boundary.

**Rule:** any awk regex using `\b`, `\<`, `\>`, `\d`, `\s`, `\w` is non-portable. Substitute POSIX character classes (`[[:alnum:]]`, `[[:space:]]`) or explicit boundary char classes:

- `\b(KEYWORD)\b` → `(^|[^A-Za-z0-9_])(KEYWORD)([^A-Za-z0-9_]|$)`
- `\b(KEYWORD)$` is OK — `$` is already a non-word anchor.
- `\d` → `[0-9]`; `\s` → `[[:space:]]`; `\w` → `[A-Za-z0-9_]`.

**Greppable signature:** `awk ... /\\b/` in any `bin/*.sh`. The failure mode is silent — the regex compiles but matches the wrong substring set. Adjacent: bash `[[ =~ ]]` with extglob is also a portability minefield; prefer explicit anchors over relying on shell-extension regex flags.

## 29. `mktemp` Filenames Defeat Basename-Allowlist Guards in Tests

 A dry-run sweep used `mktemp /tmp/probe.bug-backlog.md.XXXXXX` to stage test copies for an allowlisted pruner. The pruner refused every copy because its allowlist matches `$(basename "$INPUT")` against exact strings (`bug-backlog.md`, `coordinator-improvement-queue.md`) — `probe.bug-backlog.md.x030` is not a match. Sweep showed 0 deltas across 10 fixtures while I assumed the new rules just hadn't fired yet.

**Rule:** any test or sweep that exercises a path-allowlisted script must preserve the basename exactly, not suffix-mangle it via `mktemp`. The correct shape is per-file subdir:

```bash
case_dir=$(mktemp -d /tmp/sweep.XXXXXX)/case$i
mkdir -p "$case_dir"
cp "$src" "$case_dir/$(basename "$src")"
```

**Greppable signature:** `mktemp .../<allowlisted-name>.XXXXXX` in any sweep/test script. Adjacent: test fixtures with random-suffix file extensions that defeat MIME-type detection have the same shape — the discriminator the script uses (basename, extension, MIME) must round-trip through the fixture's filename strategy.

## 30. Slow Tests Masquerading as Unit Tests Blow Up Default Suites

 Default `pytest` (or jest, or `node --test`) MUST run only fast unit tests. Any test that shells out to a real script, does heavy `importlib`, hits real network or non-tmpfs filesystem, or sleeps > 100ms requires an explicit `@pytest.mark.slow` / `@pytest.mark.integration` (or framework equivalent) AND a default-exclusion mechanism (`addopts = "-m 'not slow'"`, jest `testPathIgnorePatterns`, node:test `{ skip: process.env.FAST === '1' }`).

**Empirical anchor.** A cross-repo sweep found 200+ unmarked offenders across 10 repos; docstring-promised timings are author intent, not measured truth, so verify with `--durations=20`.

**Threshold heuristic.** Any test > 1 s wall-clock, or any test whose body invokes:

- `subprocess.run` / `os.system` / `execSync` / `spawnSync` / `child_process`
- `importlib.import_module(<heavy-pkg>)` (heavy tree imported at collection)
- real network: `fetch('http`, `requests.get('http`, `urllib.request`, raw `socket`
- real filesystem I/O on non-tmpfs (NOT `tmp_path` / `tempfile.NamedTemporaryFile`)
- `time.sleep > 0.1` / `setTimeout > 100`

… is **presumed slow** until proven otherwise.

**Greppable signatures:**

- pytest: `subprocess.run(...)` or `importlib.import_module(<heavy>)` in a `test_*.py` without `pytestmark = pytest.mark.slow` or per-test `@pytest.mark.slow|integration`.
- conftest / pyproject with no `addopts` AND no marker-based default exclusion.
- jest config without `testPathIgnorePatterns` for `tests/integration/**`.
- node:test files with `execSync` / `spawnSync` and no `{ skip: process.env.FAST === '1' }` guard.

**Config posture pattern (correct shape):**

```toml
[tool.pytest.ini_options]
addopts = "-m 'not slow and not integration'"
markers = [
    "slow: marks slow tests",
    "integration: marks integration tests",
]
```

**Adjacent (Item 24).** Heavy-boot CLIs warrant unit-shape integration tests, not subprocess shape. When a test shells out to a CLI just to assert its argparse surface, the right refactor is import-and-call. Marker placement is the cheap reversible fix; refactor is the real fix.

### The fast tier (`fast_test_cmd`) is a pure in-memory core

`fast_test_cmd` runs a fixed, deterministic set of pure in-memory tests (domain logic, schemas, architectural boundaries, smoke-critical gates), never a diff-scoped `related`/`--changed` query over an uncategorized suite: that fans out to every DB, emulator, browser and corpus test a shared-module edit reaches, and runs almost nothing on a docs-only commit. One repo's change-driven tier held the machine-wide suite mutex for 40+ minutes; recategorized into a fixed core it ran 231 files in 5.8s.

- **Pure:** no DB or emulator harness, `jsdom`, `child_process`, or corpus-wide disk walk.
- **Short per-test timeout:** one shared constant (5s in the reference repo); no per-test override above it.
- **One tier each:** every test is in exactly one of fast or full, from one shared glob list; the full tier excludes exactly the fast list, so an unfiltered run neither drops nor repeats a file.
- **Guard test:** a test inside the fast tier enforces all three (disjoint and exhaustive partition, config wiring, purity and timeout scan).

## 31. Tests Must Assert Positively, Not Just Survive

 A test whose only effective check is that the function-under-test did not raise — no `assert`, no `pytest.raises`, no `pytest.fail`, no `self.assertX` — passes even if the FUT becomes `def fut(...): pass`. The "did not raise" property carries zero signal once the FUT is silently a no-op; future refactors can gut the function and every such test stays green.

**Rule:** every test must have at least one assertion that would FAIL if the function-under-test were replaced with `def fut(...): pass`. Apply the test at write-time:

> *"If the FUT became `def fut(...): pass`, would this test still pass?"* If yes, no signal — either add the positive assertion (return-value comparison, observable side-effect, captured-arg check) or delete the test.

**Legitimate exemptions** (these genuinely retain signal under the strict standard):

- **Mock-call oracles** — `mock.assert_called_once()` / `assert_not_called()` IS the positive assertion. A FUT-becomes-`pass` would fail `assert_called_once`; spurious-call regressions would fail `assert_not_called`.
- **Domain-type contracts** — `isinstance(result, <DomainClass>)` where the class is a named domain type (not `dict`/`list`/`int` returned by a function always typed that way). FUT-becomes-`pass` returns `None`, isinstance fails.
- **Immutability contracts** — `isinstance(x, frozenset)` / `isinstance(x, tuple)` when the test name or docstring explicitly says "must be frozenset/tuple — prevents accidental in-place extension".
- **Helper-asserts-internally** — the test body calls a helper like `_assert_envelope_shape(...)` that contains real assertions inside. Verify the helper, not the caller.
- **Paired with active sibling** — an idempotency / no-op test sits in a class where a sibling test exercises the FUT positively. Cite the sibling's file:line in a comment.
- **Smoke imports** — `def test_smoke_import(): from x import y` — import-not-raising IS the signal for the file's module-load contract.
- **`xfail`-marker contracts** — `@pytest.mark.xfail(strict=True)` body whose call raises is verified via the marker; `strict=False` is weak — any exception (including test infra bugs per §25) produces `xfail`. Acceptable only when the body explicitly names the known-limit in a comment AND `xpass` surfacing is acceptable evidence when the limit is fixed.
- **Deferred placeholders** — `pytest.skip("AC-X deferred to Chunk N")` or `assert True, "deferred"` — only legitimate if the deferral is actively tracked in a plan doc, not orphaned.

**Greppable signatures** for an audit pass:

- `# (should|must|does|will) not raise` followed by the FUT call and end-of-function.
- Test docstring says "passes through" / "silent when X" / "is no-op when Y" / "is idempotent" — verify the body isn't bare-call-no-assert.
- Final statement of the test body is a call to the FUT with no following assert (AST-detectable).
- `assert isinstance(result, (dict|list|int|str|float))` as the ONLY assertion, where the FUT's type annotation already promises that return type.

**Composes with §17** (Name-Promises-Behavior vs Docstring-Admits-Shape-Only): rule 17 catches name/docstring disagreement; this rule catches body/contract disagreement. A test can pass rule 17 (name and docstring agree on "is silent when X") and still fail this rule (body has no signal that the silence-branch was actually taken).

**Empirical anchor.** An AST scout flagged 236 candidates across 106 test files in a repo's `tests/` tree. After filter pass (helpers-that-assert-internally, contract-no-op-by-design) and triage under the strict standard, 9 real positive-signal gaps surfaced. Two of the proposed fixes had factually-wrong premises (audit conflated dedup-correctness with None-handling-graceful; audit thought regex matched when it didn't) — the executor's verify-before-edit pass caught both, illustrating that even a careful audit benefits from a literal "run the regex / check the hash" pre-flight before declaring positive-assertion shape.

## 32. Observed vs. Inferred in Evidence Prose

**Tree-sitter ERROR-byte coverage is meaningless without locus context.** Report as `(percentage, where-relative-to-consumer-query)`, never as a bare percentage. An ERROR-byte rate that sounds fatal (e.g. 24.7% on a UPROPERTY macro fixture) can be irrelevant when the errors are confined to macro argument lists while top-level structural boundaries — the only thing the consumer queries — survive intact. Bare-percentage reporting inverts signal: high-sounding numbers trigger false alarm; low-sounding numbers grant false confidence. Always pair the rate with "do these ERRORs intersect the consumer's actual query surface?"

**Distinguish observed-outcome from inferred-mechanism in evidence prose — be explicit about which claims are observed (exit code, stderr, RSS) vs. inferred (kernel primitive, root cause).**

A test verdict may be correct while the evidence file's prose explanation of *why* misframes the mechanism. The AC verdict doesn't change, but the next reader can't tell observation from inference and may act on the inferred part when it's wrong. Frame as: *observed: X. inferred: Y because Z.* When only one half is available, name the missing half explicitly.

**Rule:** evidence-file prose must separate the observed signal (what an instrument measured) from the inferred mechanism (why you believe that happened). When the inference is uncertain, say so. A confident-sounding mechanism with no observed anchor is a wishful-thinking trap.


## 53. Hung-Run Failure Counts — Never Quote From an Incomplete Session

**A failure count from a hung test run is the visible tip, not the total.** pytest writes junit only at `pytest_sessionfinish`; a single mid-run hang (e.g. `pytest-timeout`'s thread method can't unwind a C-blocked thread) wedges the session and kills every result after the wedge point. Quoting that count as "N failures" and acting on it produces false fixes and a false-green claim.

**Concrete failure.** A predecessor handoff said "~6 residual fast-tier failures." A hang-isolating batched runner found ~430 failures + 8 hang batches across ~7700 tests — the predecessor's run had hung at 24% and never reached the other 76%.

**Rule.** Before quoting a fast-tier failure count: confirm the run reached session end (junit file exists AND short summary line printed). When it didn't, get the inventory via batched runs — one batch = one pytest subprocess with an OS-level timeout; per-batch junit survives even when the batch hangs. Treat any "N failures so far" from a hung run as ≥N, not =N, in handoffs and decisions. Composes with §44 (bound every run; never run a known-hang surface to verify).

## 54. Class-Level Pytest Markers Over-Include When Methods Don't Share Substrate Need

A `pytestmark = pytest.mark.slow` (or any marker) applied at the class level applies to every method in the class. When class methods don't share the substrate that earns the marker — some methods are fast/unit, others genuinely hit subprocess/network/heavy-load — the blanket marker either excludes fast methods from default runs (marker is `not slow`), or fails to protect slow methods from default inclusion. The marker granularity must match the substrate granularity.

**Rule.** Before applying a class-level marker, ask: do ALL methods in this class share the same substrate need? If outlier methods exist — one method hits a real subprocess, the other is a pure-unit assertion — promote the outliers out of the class or use per-method markers. A class-level marker is correct only when the substrate need is genuinely class-wide (e.g. every method calls the same heavy fixture). Composes with §30 (slow-marking discipline) and §34 (never slow-mark a guard test).

## 55. Fossilized Count Assertions Hide Drift

An assertion of the form `assert len(results) == 37` (or `expected: 37` in a golden) hardcodes a count that was accurate when the test was written but has no mechanism to stay accurate as the system evolves. When the count drifts, the test fails — but worse, when the system contracts (fewer results than expected), the test might not even be exercised meaningfully. The literal encodes an author's snapshot, not a semantic invariant.

**Rule.** Replace literal `expected N` count assertions with self-consistency invariants that read the system's own source of truth: `assert len(results) == len(list(registry.all()))`, or `assert all(r in known_set for r in results)`, or `assert set(results) == expected_set` where `expected_set` is derived dynamically from the registry, not hardcoded. Retain a floor assertion (`assert len(results) >= 1`) to prevent vacuous-pass over empty sets (§40). A hardcoded count is a snapshot; a self-consistency check is a contract.

## 56. Source-Migrate Without Test-Migrate Leaves Import Wall

When a source module is migrated (moved, renamed, restructured) without co-migrating its test suite, the tests accumulate `ImportError` failures that mask real test results. The collected-count delta is the falsification: if migrating the source caused `pytest --collect-only` to go from N to M<N collected tests, M–N tests are invisibly broken at import time, not because the code regressed but because the test's imports lag the source.

**Rule.** Co-migrate the regression net in the same commit as the source migration. Verify with `pytest --collect-only` before and after — a count drop signals import failures, not test removals. Never declare "module migrated" when the test's collected count dropped relative to the pre-migration baseline. Composes with §43 (collection errors mask large failing-test populations). See also `cleanup-sweep-hazards.md` §21 (producer-rename sweep bucket 1).

**When a plan itself splits behavior chunks from a downstream test-authoring chunk, the test chunk's brief must NAME the full set of existing test files the behavior chunks invalidate, not just require new tests.** A test-authoring chunk that only authors new coverage while a sibling behavior chunk quietly breaks existing test files leaves those files stale exactly the way an unmigrated import does — one session updated 2 of ~5 affected files, and a partial mock hid a suite-load break that masked 4 more failures until the EM's end-gate. Co-migration is a planning obligation as much as an authoring one: enumerate the broken tests at plan time, and the test chunk owns updating every one of them, not just the ones its own diff touched.

## 66. Enumerate ALL Mock-Patch Shapes Before Moving a Symbol Whose Consumers Move

When a module-extraction refactor moves a symbol AND its consumers, every test that patches that symbol points at a target string that just became stale — and a stale `mock.patch` target fails **silent-green**: the patch resolves a path that still imports cleanly, so it never raises, but it monkeypatches the *old* binding while production now calls through the *new* one. The test passes while testing nothing.

**Rule.** Before a module-extraction or symbol-move refactor, grep the test tree for **all three patch shapes** over the moving symbol, not just `patch("mod.sym")`:

- `patch("mod.sym")` / `patch("mod.Cls.method")` — string-target patches (most common, most brittle to moves).
- `patch.object(alias, "sym")` — object-target patches via an imported alias (the alias binding may now point at the wrong module).
- `mod.sym = fake` / `monkeypatch.setattr(mod, "sym", ...)` — direct attribute resets.

Update every site to the symbol's new home, then confirm at the targeted (Tier-T) scope and defer the full-suite confirmation to the EM's next gate run. A stale patch does not announce itself — the chain-end review (full-suite run + a spot-check that the patched call actually intercepts the production path, §20/§21) is the net that catches the silent-green; that full-suite run is Tier U (§ Posture: Proportional Test-Running). Composes with §10 (patch the helper boundary, not the stdlib boundary) and §56 (co-migrate the regression net). See also `cleanup-sweep-hazards.md` §21.

## 57. Drift-Guard Test Must Read Source-of-Truth, Not Re-Type the Value

A test written to guard against drift in a constant or configuration value (`assert TIMEOUT == 30`) re-types the value the guard is supposed to track. When the source-of-truth changes and the constant is updated, the test must be updated separately — and if it isn't, the guard stays green while the constant drifts. Worse: a test that asserts a literal can be "made green" by changing the literal in the test, defeating the guard.

**Rule.** A drift-guard test must READ the artifact it guards: `assert TIMEOUT == parse_config("timeout_seconds")`, or `assert SCHEMA_VERSION == read_version_file()`, or `assert FIELD_LIST == introspect_schema().column_names`. The test must fail if and only if the source-of-truth and the derived constant diverge — not if someone edits the test's own expected value. The source-of-truth artifact is the single point of truth; the test reads it.

**The same failure recurs one layer up: a size/parity guard that reads a stale publish duplicate instead of the SSOT.** A `docs.md` line-ceiling test passed because it read the stale `plugin/` copy while the authoritative package copy was already over ceiling — the guard was reading *a* copy, just not the one that mattered. Point every guard at the artifact that is actually shipped, not a duplicate that happens to satisfy its file-path pattern; treat a guard that only starts firing after a repoint as evidence it was silently not-guarding, not as a new regression the repoint introduced.

## 58. `bash -n` Failure Does NOT Prove a Shipped Script Is Broken

`bash -n <script>` parses for syntax errors but does NOT execute. Bash parses top-to-bottom; an early-exit code path means a syntax error in a later function body may never be reached at runtime. `bash -n` failure on a script does NOT prove the script is broken in practice — the error line may be in a branch that the script's actual code paths never enter.

Conversely, `bash -n`-clean does NOT prove the script runs correctly — it only proves it parses. A script can pass `bash -n` and fail at runtime due to unset variables, missing dependencies, or logic errors that only surface on execution.

**Rule.** Confirm real-vs-artifact by exercising the actual code path, not by running `bash -n`. When `bash -n` fires on a multi-function script, check whether the error line is reachable from any real invocation — if the function is dead code or only called in a branch that short-circuits before the error line, `bash -n` is a false alarm. For a newly-edited script, prove a region clean by confirming the error line shifts by exactly `delta_lines` between HEAD and the worktree version (line-number drift is the `bash -n` signal for "edit is in this region").

## 59. Paired NDCG Delta Is Valid on Stale Index When Both Arms Share the Index State

An internally-controlled paired NDCG delta (A/B measurement where both arms use the same index state) is valid even on a stale index — the stale-index degradation affects both arms equally, so the delta measures only the change being evaluated. Gate cross-repo replies on index freshness only when absolute thresholds are load-bearing (e.g. "retrieval quality meets ≥0.6 NDCG"), not for paired deltas that measure relative improvement.

**Rule.** Distinguish paired deltas (both arms see the same substrate → index freshness is irrelevant to the delta) from absolute measurements (one arm vs. a fixed threshold → freshness matters). A reviewer who blocks a paired-delta result on "stale index" is confusing relative and absolute measurement contexts. When the goal is "does change X improve retrieval?" both arms should use the same stale index — refreshing the index before one arm invalidates the pairing.

## 60. Hand-Traced Refactor-Equivalence Is a Hypothesis — Run the Regression Suite

When refactoring for equivalence ("this is the same logic, just restructured"), the claim is an assertion — not an observation. Partial-input cases, null/empty guards, boundary conditions, and error paths are exactly where "equivalent" code paths diverge. A hand-trace of the happy path does not cover the full contract.

**Rule.** Before asserting equivalence to the PM, run the regression suite that pins the old behavior. If no suite exists, build a set of snapshot assertions first (the behavioral baseline), then land the refactor. "Equivalent by inspection" with no test evidence is a hypothesis the PM cannot verify and a claim that will be disproved by the next edge-case bug report. Composes with §5 (land regression-net tests before the refactor) and §41 (a test that passes because of the bug).

## 61. A Behavior-Change Regression Net Must Be Observed Red Before It Goes Green

A test added alongside a behavior change that is only ever observed *passing* proves nothing about the change — it may be green because the change works, or green because the assertion never targeted the changed path. The proof the net is load-bearing is watching it **fail on the pre-change tree, then pass on the post-change tree** (red→green).

**Rule.** When landing a behavior change with its regression net, run the new test against the tree *without* the change (stash the change, or check out the parent) and confirm it goes **red for the right reason**, then apply the change and confirm green. A net never seen red is a hypothesis, not evidence — it can be vacuously passing (§31), targeting the wrong wire path (§1), or already-green-without-the-fix. Composes with §41 (a test that passes because of the bug), §47 (stash-recompile-rerun for attribution), and §60 (hand-traced equivalence is a hypothesis — run the suite).

**A guard commissioned as the fix for a defect class can ship carrying that class's own signature — nothing about a green test distinguishes "the bug is absent" from "the input that would expose it was never constructed."** One session produced three such checks-that-cannot-fail: a closure guard's net swept only four of the keys that actually gate judgment points, missing the one axis with a real non-empty case; a DOTALL regex shifted every table row's verdict onto the next row without erroring; a wait-condition keyed to a file the harness creates at spawn, so it fired instantly regardless of the awaited condition. All three passed and all three were never seen red. Before trusting a new guard, deliberately construct the input it exists to catch and confirm the guard fires on it — a guard whose own docstring claims it "catches the next one" has not earned that claim until it has been watched failing on a real instance of the class.

## 62. Guard the Destructive Primitive on a Shared Singleton, Not the One Offending Test

When a test suite shares a process-level singleton (a host daemon, a global connection pool, a module-level cache, a long-lived editor session), a single test that calls the singleton's **destructive primitive** (`shutdown()`, `reset()`, `kill()`, `close()`) tears it down for every sibling test that runs after it. The symptom reads as "the shared host died mid-run" or "sibling tests fail nondeterministically by collection order"; the cause is one test killing the thing everyone shares. Silencing or reordering the offending test is whack-a-mole — the next test that calls the same primitive re-opens the wound.

**Rule.** Guard the destructive primitive itself, not the test that happens to call it. Gate the teardown on an explicit opt-in signal so it only fires in the test that genuinely owns lifecycle — e.g. read `os.environ.get("PYTEST_CURRENT_TEST")` and refuse the destructive path unless the calling test is the designated lifecycle owner, or require an explicit `force=True` / dedicated fixture. The primitive becomes self-defending: any sibling that calls it incidentally is a no-op rather than a sibling-kill. Composes with §14 (cumulative-sweep validation — sibling-kill only surfaces under the full collection) and §34 (don't slow-mark the guard that protects shared state).

## 63. Test Scratch Substrate Must Mirror Prod Layout AND Caller Mode

A flat scratch repo (`mktemp -d` with files at top level) does not exercise a code path that only triggers on a **nested** directory layout — a nested-path gate bug stays green because the fixture never produces the nesting the gate is written to catch. Symmetrically, a fixture that drives the production code through a different *caller mode* than prod uses (direct function call where prod shells out, or vice versa) exercises a different wire path than the one that ships.

**Rule.** A test scratch fixture must reproduce **both** the production substrate's directory/layout shape (nesting depth, subdir structure, sibling files) **and** the production caller's invocation mode (subprocess vs. in-process, CLI args vs. kwargs, cwd-relative vs. absolute). A flat fixture for a nested-path consumer, or an in-process call for a subprocess-spawning consumer, is a vacuous-pass shape: green proves the easy layout works, not the one prod hits. Composes with §9 (anchor path inputs outside cwd), §51 (run against the REAL shared artifact), and §63's sibling in `python-subprocess-patterns.md` (conftest spawn-flag monkeypatch doesn't reach production child-spawn sites).

**"Survives a rebuild" and other integration tests must exercise the production WIRE path, not a direct handle to the same store.** A survives-a-rebuild test that wrote durable rows via a direct `openDurableStore()` handle passed green while the real `/api/info/*` route (an ATTACH bridge) silently corrupted the same rows — the direct handle had no cross-DB name ambiguity, the wire path did. When a bug lives in HOW the production path opens or threads its connection, only a test driven through that exact path (the route, the bridge, the CLI helper) catches it; default integration tests to the wire path and reserve direct-handle tests for pure unit logic.

## 64. Source-Location-Assertion Tests Are a Distinct Regression Class From Deleted-Path Failures

A runtime parity gate ("both arms behave identically", "the refactored call returns the same value") does **not** cover tests that assert on *source location* — `inspect.getsource()` substring checks, `fn.__module__` assertions, `spec_from_file_location` path checks, golden file-path manifests (§27). A symbol that moves modules can pass every runtime-parity test while every source-location-assertion test over it goes red — and that red looks identical to a deleted-path `ImportError` even though the symbol still exists and works.

**Rule.** When a refactor moves symbols across files/modules, classify the resulting test failures into two buckets before triaging: **deleted-path failures** (the symbol/path genuinely does not exist — fix the import or the path) versus **move-regressions** (the symbol still exists and behaves correctly, but a source-location assertion now points at the old home — update the assertion's expected location). Conflating them wastes a triage cycle treating a correct move as a regression. The runtime parity gate is silent on this class by construction; add a source-location sweep (`inspect.getsource` / `__module__` / loader-path assertions) to the migration checklist. Composes with §27 (source-level tripwires), §56 (source-migrate without test-migrate leaves an import wall), and `cleanup-sweep-hazards.md` §21.

## 65. Frozen A/B Env Levers in an Adopted Daemon — Zero Variance Is the False-Null Tell

An A/B experiment that toggles behavior via an environment variable assumes the lever is **re-read per run**. When the code under test is adopted into a long-lived daemon that reads the env once at boot and caches it, both "arms" of the experiment run the *same* frozen configuration — the daemon never re-reads the toggle. The measurement then reports a clean null result ("A and B are identical, no effect") that is actually a false null: the experiment never varied anything.

**Rule.** Before trusting a null/no-effect A/B result, confirm the lever actually varied across the two arms — **zero variance between arms is a false-null tell, not evidence of no effect.** For env-lever experiments against daemonized code, verify the daemon re-reads the env per run (or restart it between arms), and assert non-zero variance on the lever's observed value as a precondition of trusting the delta. Composes with §12 (regression gates on degenerate baselines), §59 (paired deltas vs. absolute thresholds), and §40 (assert the scan's own width before asserting over its contents).

**The same false-null shape shows up inside a single regression net, not just across A/B arms: a test net whose every case clamps to a floor (e.g. every worker-count case computed against a 4-core floor) does not discriminate the invariant it claims to guard, because a reverted implementation passes identically.** Discrimination in an in-test re-derivation of the arithmetic proves nothing either — the case still has to bind the SUT's actual return value. Add cases where the varied axis genuinely moves the output; a regression test that cannot fail under a reverted implementation is exercising the same zero-variance trap as a frozen A/B lever (the Staff Engineer: regression tests must vary something the SUT actually responds to).

## 67. Module-Identity Pollution Is Not Value-Cache Pollution — Autouse Resets Cannot Fix Identity

A test that passes in isolation but fails in the full suite (§14) has two structurally distinct root causes that demand different fixes, and conflating them sends the fix in the wrong direction:

- **Value-cache pollution** — a module-level singleton, cache, or `ContextVar` holds a *value* from an earlier test. Fix: an autouse reset fixture that re-zeroes the value before each test.
- **Module-identity split** — the *same* module is imported under two different names (bare `audit` vs. `project_rag_mcp.audit`), so Python builds two distinct module objects, each with its *own* `ContextVar` / singleton / cache. A write through one name is invisible through the other. This is not a stale value — it is two objects that should be one.

**An autouse value-reset cannot fix a module-identity split.** Resetting the value on object A does nothing to object B, and `sys.modules.setdefault("alias", real_module)` inside a fixture is a **no-op if the bare module was already imported earlier in suite order** — by fixture time both module objects already exist and consumers have already bound to whichever they imported first. The dual binding is fixed at import time, not run time.

**Rule.** When a full-suite-only failure traces to a shared singleton/`ContextVar`/cache, first discriminate **identity vs. value**: check whether the symbol is reachable under two import paths (`import x` and `import pkg.x`, a bare-module alias, a `sys.path` shim that exposes the same file twice). If identities differ (`id(module_a) != id(module_b)`, or two distinct objects answer the same attribute), the fix is to **collapse the dual-import seam before any test imports it** — at conftest-import time or via `sitecustomize` / a canonical alias in the package `__init__`, not via a per-test fixture. Only once identity is single does an autouse value-reset become the correct tool for the residual value-pollution. Composes with §14 (cumulative-sweep validation surfaces both classes) and §10 (patch the helper boundary — a dual-import seam is the same "two bindings, one should exist" footgun one layer up).

## Skill Reference

`docs/wiki/test-design-discipline/test-driven-development.md` should cite items 1, 2, 3, 5, 8, 9, 10, and 11 in its preflight checklist when the planned change crosses a contract or refactors >3 files of similar shape.

## Related

- `docs/wiki/test-design-discipline/oom-reproducer-strategy.md` — multi-dimension assertions for fan-out OOM reproducers (RSS + commit count + concurrent-session count + wall-clock).
- `docs/wiki/test-design-discipline/round-trip-contract-tests.md` — producer/consumer schemas need round-trip tests, not parallel fabrications.

## Relocated sections

Sections 32-178 (the second run, from "Autouse HOME-Isolation Fixtures" onward), "Field rules" and "Tiers" moved verbatim, with their original section numbers, to siblings in `docs/wiki/test-design-discipline/`:

- §32-§68 → `test-environment-discipline.md`
- §69-§91 → `test-driven-development.md`
- §92-§108 → `round-trip-contract-tests.md`
- §109-§136 → `integration-test-at-schema-boundary.md`
- §137-§178, Field rules, Tiers → `substrate-pin-doctrine.md`

## Gating on generated contracts: a red is fixed at the source

- A red contract gate means re-emit and commit, or triage. Never hand-edit generated JSON to turn it green.
- Assert that the output matches at the current contract version; do not couple the gate to a specific version number.
- A real parity divergence is fixed at the source or quarantined. Do not weaken the parity assertion to make it pass.
