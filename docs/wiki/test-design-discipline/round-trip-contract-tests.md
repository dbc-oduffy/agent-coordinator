# Round-Trip Contract Tests

**Provenance:** consolidated 2026-05-05 from `tasks/lesson-triage-2026-05-05/SYNTHESIS.md` §B5.

When a pipeline has separate producers and consumers writing/reading the same on-disk artifact, **at least one test must run the real producer feeding the real consumer**. Tests that fabricate the schema inline on each side hide drift indefinitely.

## The Failure Mode

A RAG indexer's lite/clang producers wrote a `symbols` table without `module` / `line_end` / `decl_text` columns; consumers (`cpp_chunker`, `extractor.extract_cpp`, `live.py`) queried those columns. CI passed because every consumer test built its own rich-schema fixture inline. The mismatch only surfaced when a game project ran a clean reindex — the first time the in-tree producers' real DDL met the real consumers' real SQL.

The shape recurs:

- A 2,091-LOC ported producer script's `INSERT` statements were silently rolled back in a worker exception handler because A2 enrichment dropped columns the script still wrote — yielding 0 symbols across every clang TU.
- A FastAPI `.venv` lacking `fastapi`/`uvicorn`/`pip` survived 379 unit tests because tests imported submodules directly; the gap surfaced only when something tried to start the runtime over HTTP.

The common cause: tests prove the parts work in isolation. They don't prove the parts wire together at the seams the runtime actually exercises.

## The Rule

For any producer → on-disk-artifact → consumer pipeline:

1. Write a contract test that runs the **real producer** end-to-end.
2. Open the producer's emitted artifact and assert its schema matches what every consumer queries.
3. Run **≥1 consumer end-to-end** against that producer's output.

Add the test when a new producer or consumer lands. Don't defer to "we'll add it when we hit a bug" — by then the bug has shipped to a downstream consumer.

## Port-Time DDL Floor

When porting a producer script that writes via hardcoded `INSERT`s, the receiving DDL must include every column and every table the script touches — even if no consumer reads them today.

Drop columns ONLY by editing the script's `INSERT`s in the same chunk. Otherwise the column survives the "drop" decision because the script still writes to it, the DDL doesn't have it, and every write rolls back.

The minimalist read-side analysis ("no consumer reads this") is correct in isolation but wrong as a port-time decision. **Port-time DDL = grep the script for every `INSERT` and `CREATE TABLE`. That's the floor.** Schema minimalism comes later, after a consumer actually reads (or fails to read) a column, and always co-edits the writer in the same change.

## HTTP Apps: Smoke-Test the Boot Path

For any FastAPI/uvicorn-shaped service, include at least one smoke test that does:

```python
from <pkg>.app import app
# optionally:
TestClient(app).get("/health")
```

This proves the app at least imports and the boot path is reachable. Tests that exercise registry/lock/lease internals via direct submodule imports can pass while the top-level `from fastapi import ...` in `app.py` would fail (e.g. fastapi missing from the venv). Cheap to add, immediate signal on environment drift.

## Stdio Loops: EOF Is Empty-String, Not None

Python `file.readline()` and similar stdio readers return empty-string `''` to signal EOF, NOT `None`. Round-trip stdio client loops that check `if line is None: break` busy-loop forever on closed pipes — check `if not line: break` (truthiness). Same shape recurs in any language whose stdio API distinguishes "empty line" from "stream closed" by returning a falsy non-`None` sentinel.

## Where the Test Lives

- **Producer-side test directory** if the producer owns the schema authoritatively.
- **Consumer-side test directory** if the consumer's read shape is what's drifting.
- **Either** is fine — the rule is that *one* such test must exist on the contract, not that it must live in a specific place. What's not fine is fabricated-on-each-side fixtures with no integration seam.

## Spike Acceptance: Registration Is Not Initialization

> See `docs/wiki/planning/writing-plans.md` § "Spike Pass-Conditions Must Match the Wire Path" for the plan-authoring corollary.

A spike whose goal is "does X work end-to-end" must verify the **runtime wire path**, not just structural registration. The round-trip failure mode applies to spike ACs just as it applies to contract tests:

- **Registration ≠ initialization.** A module can be registered in a plugin registry while failing to initialize at runtime (missing deps, wrong boot order, missing env bindings).
- **Build success ≠ runtime reachability.** A header that compiles successfully may still be unreachable via the call path the spike claims to verify.

The spike's pass-condition is a contract test in miniature: it must exercise the real producer feeding the real consumer. If the pass-condition can return green while the runtime surface is broken, it is measuring the wrong seam.

## Partner-Tool Integration Tests: Ship the Mixed Result

When running an integration test on a partner team's release (peer-repo dogfood, cross-org API integration, vendor SDK validation), **producer/consumer failures ARE the deliverable**. Workarounds (installing missing tools manually, hand-editing configs, skipping producers, mocking around the broken path) **hide the bugs the test is meant to surface** — and the green-with-workarounds result is structurally worse than the failed run, because it ships false confidence back to the partner.

**The 2026-05-01 project-rag v0.1.1 reindex** left the graph DB essentially empty. Sending the producer ledger + 10 findings A–J back to the partner team was more valuable than a green run that masked broken consumers. The mixed-result data is the contract evidence; manufactured green is fabrication.

**Rule for partner-tool integration runs:**

1. **Ship the mixed-result data.** Don't try to "make it work" by patching around partner bugs.
2. **Capture the failure shape verbatim:** exit codes, stderr, partial outputs, environment state. This is what the partner needs to fix forward.
3. **Refuse the workaround temptation.** "I'll install the missing dep manually and re-run" defeats the test's purpose — the missing dep IS the bug.
4. **Surface as cross-repo finding,** not as in-tree fix unless the partner explicitly hands ownership across.

Same shape applies to cross-team release validation, API integration smoke tests, and peer-repo `/dogfood` runs. The discipline is **don't hide failures, surface them** — companion principle to the round-trip-contract-tests rule that fabricated-on-each-side fixtures lie. A workaround that hides a partner bug is the cross-repo analogue of a parallel fabricated fixture.

## Polyglot Workstreams Need Per-Language Compile+Test Gates

When a workstream spans multiple language runtimes (TS + C++, Python + Rust, Go + JS), the shipping criterion is **per-language** compile + test green, not "the workstream passes." Single-language validation — running only the test runner of the language whose code changed last — is a process bug. The cross-language seam is where the round-trip contract lives, and a one-sided green is no signal about the seam.

**Concrete shape:** a example-game-repo-style workstream that edits TS bridge code AND C++ UE plugin code must (1) compile the TS, (2) compile the C++ via UBT, (3) run the TS unit tests, (4) run the UE editor smoke or equivalent C++ test gate, and (5) round-trip at least one TS→C++→TS message to prove the bridge survived both edits. Skipping any one of these and asserting "the workstream is green" ships a half-validated change.

Per-language gates compose with the round-trip contract test rule above: the round-trip test exercises the seam; the per-language gates prove each side can build at all. Both are required; neither substitutes for the other.

## Golden-Snapshot Identifier Normalization

A golden-snapshot test that inlines file content captures per-install identifiers (40-char hex SHAs, PIDs, install-id UUIDs, floating-point timing) verbatim. Every commit between capture and run breaks the test with a one-character diff even though the assertion the test is *trying* to make is "this file has the expected shape," not "this file contains exactly this SHA."

**Rule:** round-trip contract tests that rely on golden snapshots must run inputs through an identifier normalizer before comparison:

- 40-char hex SHA → `__GIT_SHA__` (regex: `\b[0-9a-f]{40}\b`)
- PID shapes → `__PID__`
- ISO-8601 timestamps → `__TIMESTAMP__`
- UUID4 → `__UUID__`
- Floating-point timing values → `__DURATION__`

Maintain an **excluded-paths list** for log/transient directories that the snapshot should not attempt to compare at all — consume the exclusions at the glob layer, not the per-line layer.

The normalizer itself must be test-covered: feed in real CI outputs and assert that two captures from different installs produce byte-identical normalized output. A snapshot suite without this self-test silently re-introduces flake every time install infrastructure adds a new per-install identifier.

→ Full concrete failure and composition rules: `docs/wiki/test-design-discipline.md` §19.

## Auto-Registration Macros and Framework-Prefix Encoding Drift

Macros that auto-register types by stringifying their names also stringify any framework prefixes attached to the type (e.g. `UCLASS` prefixes, `T`/`F`/`U` naming conventions). A round-trip test that asserts "registered name equals expected string" will fail when the macro-stringified name includes the prefix but the expected string was hand-written without it — or vice versa.

**Rule:** strip or alias both the bare type name *and* the framework-prefixed form in any round-trip assertion over auto-registered names. The encoding drift is only visible at execution time — a shape test that compares compile-time constants against each other will not catch it.

Corollary: when debugging auto-registration round-trip failures, always print the raw stringified name before asserting — the drift is almost always a prefix/suffix encoding difference, not a logic error.

## A False-Passing Gate Is Worse Than No Gate — Reuse the Canonical Parser, Run Against the Real Artifact

*Recurs: L319, example-game-repo-L5. [universal]*

A new gate or parser that consumes a shared config format (machine-local registry, BOM-prefixed file, manifest, on-disk schema) can pass **41 fixture tests and still return a vacuous "all clean exit 0" against the real artifact** — because fixtures don't reproduce the format's accumulated variform reality. A vacuous all-clear gate is the worst outcome: it ships confidence with zero coverage.

**Concrete failure (example-game-repo-L5).** `bin/check-reverse-drift.sh` passed all fixture tests but no-op'd against the real registry — three bugs: unstripped CRLF → installed plugins read as false `[missing]`; `IFS=$'\t'` whitespace-collapse → empty field shifted the next field into the wrong slot; mixed-slash Windows path → `-d` existence check failed. Coordinator's `check-plugin-drift.py` had **already solved all three** (tomllib both-key-shapes, `| tr -d '\r'`, `${path//\\//}`, pipe delimiter) — the new gate hand-rolled a regex/tab variant and re-introduced every bug.

**Rule.** A new consumer of a shared format MUST:

1. **Reuse the canonical sibling parser verbatim** — don't hand-roll a regex/tab/split variant. The canonical parser has absorbed the format's real-world variance (CRLF, both TOML key-shapes, backslash paths, BOM); a fresh re-implementation re-discovers each one as a production bug.
2. **Run once against the REAL artifact** before trusting green fixtures. Fixtures are the floor; the real artifact is the verdict.

This is the parser/gate analogue of the producer→consumer round-trip rule: fabricated-on-each-side fixtures lie, and a re-implemented parser tested only against its own fixtures is testing the re-impl against itself (test-design §16, "real-shell for real-shell semantics").

## Refactoring a Resolution Seam Breaks Tests That Mock the Old Seam — Re-Mock at the New Boundary

*Recurs: L313, example-game-repo-L879. [universal]*

A mock pins the call shape at one boundary. Moving the boundary — routing resolution *upstream* of invocation — makes the old mock match nothing, and a fall-through default branch usually reads as success. The failure is invisible: the test still "passes," wrongly, or passes for the wrong reason.

**Concrete failure (example-game-repo-L879).** A probe-helpers refactor routed `subprocess.run([name, ...])` through a `shutil.which`-first kit, changing `cmd[0]` from the bare name to a resolved abspath. Every test that mocked `subprocess.run` and keyed on `cmd[0] == "node"` / `"tasklist"` / `"machine-local"` **silently fell through to its default branch → false PASS** (an "absent" test saw success). Hit 5 separate test files identically.

**Rule.** When a refactor *moves* a resolution seam, the test mocks must move with it — **re-mock at the new boundary**, don't trust green-on-old-mocks. The regression-net-before-refactor principle (test-design §5) assumes the net is wired to the seam under test; when the refactor moves the seam, the net is now wired to nothing. Greppable trigger: a refactor that changes what a downstream mock keys on (`cmd[0]`, a resolved path, a normalized identifier) → grep every mock of that boundary and verify it still matches the new call shape. Composes with test-design §10 (mock at the helper boundary, not the stdlib boundary) — both are "the mock doesn't intercept what the code actually calls."

## Root-Resolution Is a Round-Trip Contract: Reader and Writer Must Resolve Location Identically

**An idempotency/dedup scan must resolve its target root the SAME way the write seam does — otherwise the "did I already write this?" read looks in the wrong place and silently double-writes.** A dedup read that resolves its scan directory from process cwd (`git rev-parse`) while the write seam honors a test-isolation env override (e.g. `QUEUE_APPEND_OUTPUT_ROOT`) will double-write under any invocation where `cwd != the override root`. Production cwd-coincidence masks the divergence — the two roots happen to agree until an isolated call trips them apart.

**Rule:** the scan must mirror the write seam's OWN root-resolution precedence — env-override first, then git/`CONTENT_ROOT` fallback — not re-derive location from cwd. Reader and writer resolving location identically is the same round-trip contract as producer and consumer agreeing on schema: a divergence at the *location* seam is as silent as a divergence at the *column* seam, and cwd-coincidence hides it exactly the way inline fixtures hide schema drift.

*Caught by C7 on coordinator-harvest-deferrals.*

## Test What a Consumer Can Parse, Not Only What the Artifact Means

*Recurs: example-store-repo. [universal]*

Author-shaped tests (assert the artifact's meaning) and consumer-shaped tests (assert the consumer's loader accepts it) catch different failures; a suite of only the first passes through a total outage.

**Concrete failure (example-store-repo).** A shipped clearance artifact declared `denyOn` as a string array. A cleanliness review rightly removed a parallel description structure, so `denyOn` became an object keyed by case. No test noticed: the assertion compared `set(deny_on)` to the expected case names, and iterating a dict yields its keys, so the object passed identically. The consumer's structural validator required `Array.isArray(denyOn)`, rejected the whole document, and fell back to deny-all with an empty scope registry: every source denied for every principal at every install with the store mounted. The consumer's session found it, not ours.

- **A structural validator gates the whole document, not the field you broke.** The blast radius of a shape error is every key and every consumer, and it presents as a working fail-closed gate rather than an error: the worst shape for a security-adjacent defect.
- **Set comparison over a mapping is the trap.** `set(x) == expected` is true for both a list and a dict with those keys, so it is blind to exactly the array-to-object change most likely to happen. Assert `isinstance` on the container before any content assertion.
- **A cleanliness review can break a cross-repo contract** that neither reviewer (sees one file, reasons about duplication) nor suite (asserts meaning) reads. When a review touches an artifact another repo parses, the consumer's loader is part of the diff's blast radius.

**Rule.** Write a test that mirrors the consumer's validator rule for rule, kept in lockstep with it, and demonstrate it rejects the shape the old assertions accepted. Ask the consumer for its exact rule set rather than inferring it, and get its commitment to announce a new rule before it ships. Do not "correct" your bytes to match a type the consumer declares but does not validate; pin that with a negative spec.

## Green Tests ≠ Runtime-Readiness

A green test suite is not proof a change actually works end-to-end — three distinct ways this
lies:

- **Concurrent sweeps silently overwrite edits.** On a shared branch, verify via `git log -p`
  against the actual commit, not chat transcript claims of what was applied.
- **Tool self-health checks lie.** A tool reporting its own "OK" status is not the same evidence
  as a round-trip test exercising the real producer/consumer seam — see the schema-drift and
  boot-path failure modes above.
- **Smoke tests prove dispatch, not useful results.** A smoke test that confirms a call was made
  and returned *something* is not the same claim as "the something was correct" — see § HTTP
  Apps above for the boot-path-only version of this gap.

Never mark complete without proving it works — run tests, check logs, verify agent output
(empty/truncated/format) — the reflex this whole doctrine wiki exists to reinforce.

## Reference Pattern: `coordinator:plan` skill Checklist

When drafting a plan that introduces a new producer or consumer to an existing on-disk-artifact pipeline, the plan must name the round-trip contract test explicitly — not as a follow-up. If it isn't named in the plan, executors won't add it, and CI green will keep lying.

<!-- Sections 92-108 below were relocated from test-design-discipline.md (formerly lines 1165-1387); section numbers are the parent page's. -->

## 92. Bash Pure Functions Need a Sourced-Main-Guard to Be Unit-Testable

A bash script that runs its logic at top level cannot be unit-tested — sourcing it to reach an internal function executes the whole script. Make the pure functions reachable in isolation via a sourced-main-guard plus an injectable filesystem-root seam:

```bash
# functions defined above this line are sourceable in isolation
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  main "$@"
fi
```

The test sources the script (the guard suppresses `main`), seeds an injectable `FS_ROOT`-style env var pointing at a `mktemp -d`, then calls the individual functions and asserts. **Trap:** when sourcing via `bash -c`, pass a distinct `$0` (e.g. `bash -c 'source script.sh; …' fake-argv0`) — otherwise `${BASH_SOURCE[0]} == ${0}` is true under `bash -c` and the guard fires `main` anyway, defeating isolation. Composes with §63 (test scratch substrate must mirror prod layout AND caller mode) and §55 (`bash -n` and static review are blind to function-ordering bugs — a real invocation is the ceiling).

## 93. Crash-Resistant Flaky Tests, Hung-Process Substrate, and Subprocess-Stdin Hangs Are Upstream of the Test Body

When a test fails by **crashing the process** (not by an assertion), or hangs, or a large red residual appears on a shared branch, the fix locus is almost never the test body — it is the gate layer, the spawn seam, or the attribution step.

- **A flaky test-PROCESS crash that resists code fixes is upstream — fix at the gate layer, not the test.** Measure the crash rate before and after each candidate fix; do not declare a fix without a rate delta. The durable fix is process-level: shard the run and retry-once gated *on the crash exit code specifically* (segfault / OOM-kill signal), NEVER on the ordinary test-failure exit code — retrying on a real assertion failure masks regressions. A crash is an infrastructure signal; an assertion failure is a contract signal; they get different gates. Composes with §44 (bound every run) and §50 (hermetic probe-aggregator tests must stub native-lib probes that hang).

- **A large red residual on a shared branch is stale-test debt — triage-fan-out to attribute per-red before fixing the safe slice.** Don't fix-or-suppress reds linearly off a shared concurrent-EM branch; dispatch a read-only triage fan-out that attributes each failure (real source bug / stale test / concurrent-session contamination / pre-existing) before any edit lands. Fixing blind off a shared branch mis-attributes other workstreams' in-flight reds to your session. Composes with §43 (collection errors mask large failing-test populations) and §47 (failure-attribution via git-stash + recompile).

- **Subprocess-launched install/setup tests must close child stdin.** A setup script that keys interactivity off `IsInputRedirected` (or `sys.stdin.isatty()`) alone will HANG a non-interactive caller that spawned it with an inherited console — the child sees a console attached and blocks waiting for input that never comes. The test harness must close or `DEVNULL` the child's stdin (`subprocess.run(..., stdin=subprocess.DEVNULL)`), and the script's interactivity gate should require BOTH a tty AND non-redirected stdin. Composes with §67 (multiprocessing-spawn workers) and §44 (bound every run — a stdin-hang is a hang).

## 94. Local-Green ≠ Green-Everywhere: Module Renames Sweep `.github/workflows`, and Validation Scripts Never Hardcode Layout

A green local fast-tier is not green everywhere — another OS, the publish-repo layout, or a fresh checkout exercises paths the run on this box never touches. The fleet runs no CI; the PM's own Windows/Mac/Linux boxes are the cross-platform check.

- **Module-rename / restructure sweeps must include `.github/workflows/`.** A workflow file that names the old module path (`pytest path/old_module`, a coverage include, an entrypoint import) goes stale after a rename even when every local test is green — such files persist in repos this fleet does not own. Grep `.github/workflows/` (and any CI config: `.gitlab-ci.yml`, `azure-pipelines.yml`) for the renamed symbol/path in the same sweep that renames it. Composes with §56 (source-migrate without test-migrate leaves an import wall).

- **Validation scripts in publish repos must not hardcode layout paths.** A validation script that assumes a meta-repo directory layout (`plugins/<name>/…`, a sibling-repo relative path) breaks when run inside the flattened publish repo where that layout doesn't exist. Resolve paths from a marker (git root, a sentinel file) or accept them as args — never bake the source-tree layout into a script that also runs in a percolated/published tree. Composes with the round-trip rule and "Build For Someone Else's Machine" (path resolution order) in coordinator CLAUDE.md.

## 95. Test Oracles Must Invoke the Real Surface and Read Live Output — Not a Reimplementation or an Inferred Shape

A test that asserts against an *inferred* shape, a *reimplemented* logic copy, or a *stale* refactor side is structurally vacuous — it passes against its own assumptions, not the production contract. Five recurring shapes:

- **Response-shape assertions read a live JSON dump, never infer field names from producer source.** Envelope wrappers (a TS bridge, MCP transport, SDK normalisation) re-nest and alias the producer's fields between emission and the test's observation point — `className` in C++ source may arrive as `class` or `data.class_name` at the boundary. Inferring the field name from the producer ate two failed fix cycles in suite-1. Capture one real response, read its actual keys, and assert on those. Composes with §1 (pass-condition must match the actual wire path) and §69 (same-author co-confabulation of the wrong shape).

- **Coverage/aggregation tests import the runtime aggregator, not a regex-grep of source.** A catalog-coverage test that regex-greps source files to enumerate "all registered X" re-implements the runtime registration logic and drifts from it; import and call the real aggregator instead. (And when a regex IS unavoidable, the identifier pattern must allow digits — `[A-Za-z_]\w*` not `[A-Za-z_]+` — or numbered identifiers silently fall out of the capture set.) Composes with §86 (verify the test calls the SUT, not a local reimplementation) and §40 (assert the scan's own width).

- **A verb-split / extract refactor can ship a green-on-wrong-tests behavioral regression — when a gate test goes red post-refactor, the handler is usually the stale side.** Splitting one function into verbs can silently drop a shared envelope (a security `try/catch`, an auth check, an error wrapper) from some verbs. When a gate test goes red after the split, read the *pre-split* source and the downstream contract before "fixing" the test — the test is often correct and the new handler is the stale side. Audit sibling verbs for the same dropped envelope. Composes with §41 (a test that fails after a fix may be the fix succeeding) and §60 (hand-traced equivalence is a hypothesis).

- **Regex-based code-extraction gates (action/symbol/enum discovery) must strip comments before matching.** Comment braces terminate brace-matches early and quoted tokens inject phantom captures — both corrupt the extracted set. Comment-stripping is strictly subtractive (it never removes a real token), so it is always safe to apply first. Composes with §2 (grep-guard tests must avoid the forbidden token in their own source) and §365's sibling §77 (regex wrong-match-by-luck).

- **A reviewer's or test's claim of a wrong runtime value can be a harness artifact — reproduce production in isolation before fixing.** Before acting on "the function returns X but should return Y," repro the production path in isolation (the harness may inject the wrong value). And never return a shell-helper's result via a global when the caller uses command substitution: `result=$(helper)` runs `helper` in a subshell, so any global it sets is discarded on subshell exit — return via stdout (`echo`) and capture, or the caller reads a stale/empty global. Composes with verification-before-completion.md § Reproduce a Static Root-Cause Empirically and `receiving-code-review.md` (verify the claimed runtime bug).

**Targeted (Tier-T) tests during fix-loops, full suite (Tier U) at gate boundaries.** Iterate against the closest-scoped tests that exercise the change; reserve the full-suite spin for gate boundaries (`/workweek-complete`, `/merging-to-main` — see § The Three Implicit-Grant Ceremonies; `/workstream-complete` is deliberately excluded, cheap and test-free by PM decision) — and the EM, not the agent iterating the fix-loop, fires that spin. Burning the full suite per fix-iteration is the wrong feedback radius (§36) — but skipping the full-suite gate entirely misses cumulative-sweep regressions (§14). Both bounds apply: narrow for iteration, full at the gate. Consolidated into `§ Posture: Proportional Test-Running` (top of this file).

## 96. `importorskip` Tests Under the Wrong Interpreter SKIP Silently — A Skipped Test Is Not a Green Test

`pytest.importorskip("pkg")` converts a missing-package `ImportError` into a test skip. When the test runner resolves the **wrong interpreter** (ambient `python3.14` without torch rather than the project venv's torch-aware python), every `importorskip`-gated test reports `1 skipped` — indistinguishable from green to a casual reader, but the tests that matter never ran.

**Principle: a skipped test is not a passing test.** Treat skip as not-passing for coverage purposes. A "1 skipped" result where you expected "1 passed" is a coverage gap, not a green signal.

**Rule.** On any repo with optional-dep-gated tests:

1. **Confirm the test runner resolves the project venv**, not ambient python (`run-tests.sh` should prefer `.venv/bin/python` on Unix; verify with `which python` inside the test process).
2. **Treat a non-zero skip count on tests you expect to run as a red flag** — check which tests skipped and why before accepting the green.
3. **Classify skip as not-passing in any coverage gate** — a bare "N passed" is insufficient if the expected tests skipped instead of running.

Root cause: a test launcher invoked an ambient interpreter with no GPU-library extras installed, so `pytest.importorskip("embed_sidecar.app")` reported "1 skipped" while the test was expected to run and pass (historically caught by the now-retired acceptance oracle; the principle stands on its own). Fix: the test launcher now prefers the project venv's interpreter.

Composes with §25 (`xfail` markers absorb test-infra exceptions silently — both convert a real gap into a green-adjacent signal) and §39 (graceful-skip on a missing fixture is a hollow pass).

## 97. Never Disable xdist for "Determinism" — Sequential Is Not Deterministic, It Is Slow

Default `pyproject.toml` `addopts` (e.g. `-m 'not slow and not integration' -n auto --dist worksteal`) define the fast-tier **marker deselection** and **distribution strategy**. Note: `-n auto` (100% of cores) is antisocial on a shared concurrent-EM box — the actual fast-tier worker count is computed at invocation (`_worker_cap`: three quarters of the physical cores as the floor, more when load leaves cores idle, two kept free), NOT baked as a static literal in `addopts` (pytest-xdist accepts only integer literals or `-n auto` statically; a percentage expression is not valid `addopts` syntax). The `addopts` `-n auto` is a safe solo-machine fallback; on a shared concurrent-EM box the invocation MUST pass `-n <N>` to override it — the CLI value wins over `addopts`. Overriding the whole `addopts` with `-o "addopts=" -p no:xdist` to "get deterministic ordering" for a triage pass turns a 60-90s run into a 5-15 minute run and gains nothing — the "determinism" justification is solving a problem that doesn't exist.

**Why the justification fails.** `--junitxml` output is per-test structured; ordering doesn't affect the inventory shape. Sequential order IS NOT deterministic across machines (collection order differs by OS, filesystem, and Python version). If a test needs ordering for isolation, the problem is the test — fix it via fixture `autouse` + scope reset, not by forcing the whole suite sequential.

**Rule.** Triage / inventory / "what's failing" dispatches MUST NOT override `addopts` to go sequential (`-o "addopts=" -p no:xdist` is the anti-pattern). The worker cap (`-n <N>`) is injected at invocation and does not require stripping the marker-deselection flags from `addopts`. The only legitimate use of `-p no:xdist` is debugging a single isolation issue — and even then, scope to ONE test module, not the full tier. **Capping workers ≠ disabling xdist — the former keeps xdist active and is proportional (see `§ Posture: Proportional Test-Running`); the latter is the §97 anti-pattern.**

**Correct shape when xdist must be disabled on a machine without `pytest-xdist`:** strip ONLY the parallelism flags, keep the marker deselection: `pytest -m "not slow and not integration" -p no:xdist -o addopts="" <paths>`. (→ §91 last bullet for the complete invocation shape.) Composes with §36 (build a 60-second reproducer before re-firing a long job) and §44 (bound every run).

## 98. Test Suites Must Auto-Log Structured Failure Records on Every Run — Never Rely on Stdout Capture

Stdout from a background pytest can be empty (capture races, hook redirection, buffered pipes, exit-code-only paths). When a triage executor and the EM separately re-ran a full fast tier because a prior run's "34 failed" list had no named-failure artifact on disk — only the exit count, lost the moment the buffer drained — that is pure waste.

**Rule.** Every repo's `pyproject.toml` `addopts` must include `--junitxml=tasks/scratch/last-fasttier-junit.xml` (or equivalent known path) so every run writes a parseable failure inventory automatically. Any triage executor reads that file FIRST before re-running. Optional: gitignore the path to avoid committing transient artifacts.

The same principle applies to any long-running command an executor might triage post-hoc (build, lint, codegen) — pin a known output path at the **invocation site**, not at the consumption site.

Composes with §53 (hung-run failure counts — never quote from an incomplete session; the junit file's existence + short-summary line confirms run completion) and §44 (bound every run — a structured artifact is a per-run checkpoint even when the session times out).

## 99. A Bugfix That Corrects Observable Behavior Can Un-Mask Tests That Skipped on the Buggy Behavior — Expect "New Failures"

A fix that changes an exit code, detection result, or gate decision can cause tests that previously SKIPPED (because the pre-fix behavior triggered a skip-guard) to now RUN — and if they expose a second environmental precondition, they fail. These "new failures" are the fix working, not a regression.

**Concrete failure.** A fix made a dependency-detection probe run under the host-venv interpreter; it stopped false-negativing (`exit 90`→skip) and the install correctly reached Phase 4 gh-auth, which hard-fails in the tests' hermetic `fake_home`. Four chain tests flipped skip→fail — the consequence of the probe working, not a regression.

**How to apply.**

1. When a fix changes an exit code / detection / gate result, grep downstream tests for `skip` conditions keyed on the OLD value.
2. A test that was `SKIPPED` before the fix and is now `FAILED` is the tell — it exposed a second precondition the old behavior never reached.
3. Add the parallel skip-guard (mirror the existing one for the new condition), don't weaken the gate.
4. **Baseline it:** `git stash` the change and re-run the "failing" test — skip-on-HEAD vs fail-with-change is the confirmation your fix un-masked it.

Composes with §41 (a test that passes because of the bug will fail when the bug is fixed) and §61 (a behavior-change regression net must be observed red before it goes green).

## 100. Regression-Net Fixture Is Inert Unless It Exercises the EXACT Seam the Behavior-Change Attaches To

A regression net authored BEFORE a behavior change must route through the **same code path and same state source** the change will attach to — an adjacent-layer assertion gives false confidence. A fixture that seeds fresh instances and asserts against the raw index will never catch a regression where the overlay attaches in the handler reading the singletons.

**Concrete failure.** An adaptive-reranking workstream wrote anti-override fixtures that seeded fresh `ToolTelemetry`/`SessionSignals` instances and asserted against `idx.search()` — but C3's overlay attaches in `handleSearchTools` reading the `getToolTelemetry()`/`getSessionSignals()` singletons. The seeded state was never on the path under test; the fixtures stayed green forever regardless of whether an unbounded overlay displaced a strong match. Reworked to drive the handler + singletons (with `clear()` reset for isolation), making them a binding constraint C3 had to satisfy.

**How to apply.** When authoring a regression net BEFORE the behavior change:

1. Identify the precise integration seam the change will attach to (which function, which state source).
2. Route the fixture through THAT seam with THAT state — not an adjacent layer that looks equivalent.
3. A net that "passes trivially now" must pass because the guarded behavior is absent on the REAL path, not a different path.
4. Verify nets at the seam before the change lands (EM verify-between-chunks gate).

Composes with §1 (spike pass-conditions must match the wire path), §5 (land regression-net tests before the refactor), and §42 (guard-exemption tests must reproduce the suppressed condition).

## 101. Per-Chunk Green Can't Reveal a Break From an EARLIER Committed Chunk — a Stash-of-Own-Edits Verify Is Blind to It

After an intentional behavior change lands, the full suite is the only honest gate — per-chunk green is not suite green, and an executor's own stash-verify structurally cannot see the gap. A chunk that deliberately rewrites a surface can leave a *sibling* regression-net test red because that test still asserts the old shape. An executor verifying its work by `git stash`-ing its OWN edits and re-running will call the red "pre-existing" — correctly, from its narrow frame: the breaking commit already landed as an EARLIER chunk, so stashing the current chunk's edits shows a tree that still contains the break. The stash isolates *this* chunk's contribution, not the multi-chunk integration state.

**Rule.** Run the FULL suite at integration (EM-side, after the wave) whenever any chunk changed a surface a sibling test asserts — never trust per-chunk green. Executors are Tier-T only (§ Posture: Proportional Test-Running); this full-suite integration run is Tier U and belongs to the EM alone — an executor reports its per-chunk stash-verify and stops there, it does not fire the suite to manufacture an integration verdict itself. A stash-verify of an executor's own edits is an attribution tool for *that executor's* change (§47), never a suite-health verdict — the break it can't see is the one an earlier committed chunk introduced. Composes with §14 (cumulative-sweep validation), §8 (contract change → grep all assertions over the contract), §41 (a test that fails after a fix may be the fix succeeding), and §61 (a behavior-change net must be observed red before green).

**A sibling shape of the same failure: two executors each internally green can make incompatible assumptions across a shared constant or topology seam.** One chunk named a registry pillar `example-pillar-a` while a sibling chunk hardcoded `platform-tooling`, and the sibling's own enumeration walked one pillar's descendants instead of the collapse-correct traversal — so the real default returned an empty result, invisible because unit tests on both sides injected fixtures that masked the mismatch. For any plan where chunk B consumes chunk A's data via a shared constant or topology, the EM's end-gate must run a real functional probe against the DEFAULT configuration, not fixtures, in addition to the stash-verify above — per-chunk unit-test green proves neither side's assumption, only that each side is internally consistent with itself.

## 102. Host/Producer-Derived Values: Normalize at the Consumer Boundary, and Make Contract Tests Control the Host Probe

Two symmetric failures around values a program reads from the host or an external producer (a `whoami`/vendor string, a `shutil.which` result, `platform.*` detection): the production code fails to normalize the value, and the test fails to control the probe. Plan-time tests built on a hand-picked literal pass; the real host supplies a different-cased or differently-shaped value and the truth surfaces only in production or host-dependently in CI.

**(a) Production side — normalize the producer string at the consumer boundary before set-comparison; real-host smoke is the calibration step a mocked-literal test cannot be.** A case-sensitive `vendor == "NVIDIA"` predicate dropped real lowercase `"nvidia"` hosts into `unknown` and crash-looped the daemon; the plan-time test used the uppercase literal and passed. Any consumer comparing a producer-emitted string (whoami, probe output, vendor id) against a known set must normalize (`strip().casefold()` / `.upper()`) before comparison — and a real-host smoke run is the calibration step before declaring the chunk green, because a mocked-literal test can only confirm the literal the author chose.

**(b) Test side — a contract/gate test that lets production code probe the real host (`shutil.which`, `platform.system()`, env) passes or fails by HOST, not by contract, unless the test controls the probe.** Three `test_cpu_fallback_gate` cases passed on NVIDIA/CI and failed on macOS: `_enforce_device_contract` probed `shutil.which("nvidia-smi")` to choose hard-fail vs graceful-CPU-fallback, and the test never controlled that probe — so on a Mac (no nvidia-smi) the gate *correctly* returned fallback while the test asserted the NVIDIA event. The defect was test hermeticity, not a gate bug. Any contract test whose outcome depends on a host probe must stub that probe at its boundary (patch `shutil.which` / `platform.*` to the value the case intends), or it is measuring the host it runs on. Composes with test-environment-discipline.md §2 (failure-state pin ≠ hermetic pragma) and §50 (stub native-lib/`platform.*` probes), and §1 (pass-condition must match the actual wire path).

## 103. Negative Content Gates Need a Negated Grep, Not a Positive Grep Prefix

A must-be-absent content gate ("this token/pattern MUST NOT appear in the output/artifact") realized as a positive `grep <pattern> <paths>` is **sign-inverted**: `grep` exits 0 when the pattern IS found — the exact opposite of the intended gate, which wants exit 0 to mean *absent*. The gate then goes green precisely when the forbidden content is present.

**Rule.** Realize a must-be-absent gate as a negated grep over the PATH args — `! grep -q <pattern> <paths>` (or `grep -L`) — so that exit 0 means absent means green. Author-time check: read the gate's success condition aloud — "green when the forbidden thing is GONE" — and confirm the exit-code polarity matches. Composes with §2 (grep-guard tests must avoid the forbidden token in their own source) and §40 (wide-surface tripwire tests must assert their own scan width — a grep over an empty path set also passes vacuously).

## 104. Adding a Cache LAYER: the Isolation Fixture Must Reset EVERY Layer, Not Just the Original

When a module gains a SECOND cache layer on top of an existing one (an L2 disk cache above an L1 module-global, a memoize atop a `_cache` global), the autouse reset fixture written for the original layer silently under-resets — it re-zeroes L1 but not L2. On any machine where the new layer's backing store is writable (a dev disk-cache path), the first successful-read test populates L2, and every later test gets a store hit that short-circuits the `subprocess.run` / probe patch → order-dependent failures invisible on the author's machine.

**Rule.** Adding a cache layer is a test-isolation change, not just a performance change: extend the autouse reset fixture to clear the NEW layer in the same commit (delete the disk-cache path, reset the new global). Grep the module for every cache surface (`_cache`, disk path, `lru_cache`, memo dict) and confirm the reset fixture zeroes each. Sharpens §67 (module-level verdict caches must ship an autouse reset) for the multi-layer case — the reset must be as wide as the cache stack, not just its first floor. Composes with §14 (cumulative-sweep validation surfaces the order-dependent failure).

## 105. A Wrapper That Shells a Marked Test by Bare Path Reads Default-addopts Deselection (Exit 5) as a Non-Pass — Force Explicit Selection

A gate or wrapper that verifies a test by shelling a bare path (`pytest tests/foo.py`, `bash run-tests.sh <path>`) inherits the project's default `addopts` — and if the target test carries a marker those addopts deselect (`-m 'not slow and not network'` over a `@pytest.mark.slow` test), pytest collects zero tests and exits **5** ("no tests ran"). The wrapper reads exit-5 as a non-pass / RED, even though the test would PASS the moment it is actually selected. The test is fine; the invocation deselected it.

**Rule.** When a wrapper/gate shells a marked test, force explicit selection (`-m slow`, `-m 'slow or not slow'`, or the exact marker) rather than relying on a bare path under inherited default addopts — and treat pytest **exit 5 as "deselected / not-collected," never as "failed."** This is the wrapper-side sibling of §96 (`importorskip` silent skip) and §34 (verify the gate is actually SELECTED under the default config): §96/§34 catch a test that never runs in CI; this catches a wrapper that misreads the not-run as a fail.

## 106. Shared Golden Fixture: Every Regen Path Must MERGE Its Keys, Not Wholesale-Overwrite the File

When N tests share ONE golden fixture file (`golden.json`) and each owns a subset of its keys, an update/regen path that WHOLESALE-OVERWRITES the file (`write_text(current)`) drops every key it doesn't own — silently reding the sibling tests on HEAD. The overwriter's own test stays green (it writes exactly the keys it reads back), so the damage is invisible to the author: three tests shared `golden.json`; two MERGED their keys on `UPDATE_GOLDEN_HASHES`, one wholesale-overwrote → the bat/ini/csv keys vanished and both siblings went RED.

**Rule.** Any regen path over a shared golden must READ-MODIFY-WRITE — load the existing file, update only its own keys, write back the union — never `write_text` a fresh dict. Better: give each test its own golden file so there is no shared surface to clobber. Author-time tell: more than one test's `UPDATE_*` branch writes the same fixture path. Composes with §68 (on a tool bump, regenerate every sibling golden in the same commit — same "one net updated, siblings left stale" shape) and §14 (the sibling reds only surface under the full run).

## 107. A stdin-Reading CLI Invoked Argv-Style Is a Vacuous No-Op That Always Exits 0

A test that validates a file by shelling a CLI whose real input channel is **stdin** — `node validate-frontmatter-schema.js <file>`, `mytool --check <path>` where the tool actually reads a JSON payload from stdin — passes vacuously regardless of the file's validity. The mechanism: the script ignores `argv`, reads stdin, and with no stdin attached hits EOF → `JSON.parse('')` throws → the throw is caught → `process.exit(0)`. Every invocation is green; the validator never ran. This is an *invocation-mode* mismatch (§63): the test feeds the SUT through a channel the SUT does not consume, so the assertion rides on the empty-input error path, not the validation path.

**Concrete failure.** `validate-frontmatter-schema.js` reads a PreToolUse payload from stdin; flight-recorder v1.1.0 positive cases (6f/6g/6h) were passing vacuously because they argv-invoked it. The fix routed them through the real engine — a library API (`parseFrontmatter` + `matchSchemaForPath` + `validateFrontmatter`) called directly — and non-vacuity was confirmed by breaking a field and watching the case go red.

**Rule.** Before asserting a green from a CLI-shelling test, confirm the CLI actually consumes the input you pass on the channel you pass it (argv vs stdin vs env). When a tool's real entry point is a stdin payload or a library API, test against **that** — call the library function directly, or pipe the payload the tool reads — never argv-invoke a stdin consumer and trust the exit code. Author-time non-vacuity check: break one field in the fixture and confirm the case goes red (§61's "never seen red is a hypothesis"). Composes with §95 (invoke the real surface, not an inferred shape), §86 (verify the test calls the SUT, not a reimplementation), and §84 (a shared exit code between a guard and the assertion-under-test creates the same vacuous-true trap).

## 108. Bash-Suite Retirement: Classify the ASSERTION, Not the FILE — Tautology Deletes With Its Subject, Only Behavior Ports

When a bash suite is retired alongside the bash it tests (a broader shell-to-native migration), the migration-cost illusion is that every bash test "needs" a pytest (or equivalent) port to preserve coverage. That cost is manufactured by the thing being migrated: a large share of bash test suites assert that bash-authored constructs are *bash-shaped*, not that they *behave correctly*. A test whose entire assertion is "this bash function exists after sourcing this file" has no meaning once the bash subject is gone — porting it would port a no-op, since the target language's own import-time collection already fails loudly on a missing symbol. Such a test is bash-tax, not coverage: it manufactures the very migration cost that makes retiring the bash subject look expensive.

**The classification unit is the ASSERTION, not the FILE.** A single test file routinely mixes tautological and behavioral assertions. Classify each assertion, then let the file's disposition follow: a file whose surviving assertions are all behavioral ports (dropping the tautological ones); a file with zero surviving assertions after tautologies are stripped is deleted outright; an all-behavioral file ports whole. Do NOT classify by skimming file length or title — a large file "looks" expensive to port when the actual porting unit is a handful of assertions that already exist as one-line `bash -c "source ... && fn"` invocations translating near-verbatim into parametrized test cases.

**3-way classification table:**

| Class | Test | Disposition |
|---|---|---|
| **Tautology** | Assertion is about the **existence, definition, sourcing, or bash-internal shape** of a construct being deleted (`declare -f fn`, "sourcing this file doesn't error", "this variable is set after sourcing"). | **Delete with the subject.** Not ported. Not counted as lost coverage. |
| **Behavioral-via-bash-harness** | Assertion is about **observable behavior** (file contents, exit code, stdout shape, side effects); bash is only scaffolding driving the real subject under test. | **Port to pytest** — usually improves isolation (`tmp_path` vs hand-rolled `mktemp`/`trap`; monkeypatch seams vs real subprocess/env dependency). |
| **Behavioral-about-surviving-bash** | Assertion is behavioral but tests bash that is **not being deleted** (an irreducible shell-rc function shim, say — logic that structurally cannot be expressed in the target language). | **Keep, or port carefully** — migrate to a native-side integration test that still shells the surviving bash and asserts on its output; never a rewrite that stops exercising the real interpreter. |

**Worked example (the mixed-file case, more instructive than a pure one).** A session-id-resolution test file opens with a pure tautology — source the library, then assert the target function is declared — but its remaining cases exercise the caller-facing multi-tier resolution precedence (an explicit arg, then an env var, then a second env var, then a sentinel file, plus liveness-ambiguity branches) via `bash -c "source '$LIB' && resolve_session_id"` under varied env/cwd/fixture state. This file classifies **Behavioral-via-bash-harness → port** — drop the tautological opening assertion, port the rest against the resolution chain's native surface. Contrast a sibling file that sources its lib only as scaffolding to mint a session dir, then asserts on an output file's contents — pure behavioral-via-bash-harness. The proof-of-better is a native rewrite that monkeypatches the CLI's own module-import seam to run fully isolated from the engine it wraps — bash structurally cannot do this (no import system to stub).

**Anti-pattern — do not reconstitute the tautology in the port.** The rule's most likely failure mode is not skipping the port; it's porting the tautology itself. When behavioral assertions from a mixed file port to pytest, resist carrying the dropped tautology across as `assert hasattr(module, "fn")` or `assert callable(fn)` — that's the same "this exists" assertion in new syntax, and pytest's own collection already gives that signal for free. Port the *behavior* (precedence, side effects), never a hasattr/callable stand-in.

**Companion note — a pytest file is not automatically behavioral just because it's Python.** A pytest *harness* whose actual subject under test is an unported bash corpus (a ported test-runner driving an unchanged bash SUT) classifies the same as the bash it wraps: when that bash is deleted, the wrapper's SUT is deleted with it and there is nothing left for it to invoke — delete it too, exactly as if it were itself a `.sh` file. Having a native-language subject earns survival; being written in the target language does not. Check what a test's assertions actually invoke, not what language the file is.

**Load-bearing safety caveat.** A liveness/correctness assertion is NEVER classified tautology unless an *equivalent* assertion provably exists elsewhere, and that other test's path is **cited** — not asserted from memory. Default when in doubt: behavioral-via-bash-harness (port, don't delete). A retirement ledger that classifies every row against a cited parity target — including liveness rows against their exact replacement test — is the standing worked example of this discipline; auditing the ledger against a fresh glob of the live source tree is how the "silently lost coverage" failure mode gets caught before it ships.

Composes with §31 (tests must assert positively, not just survive — a `hasattr`/`callable` stand-in fails §31's own FUT-becomes-`pass` test) and §17 (name-promises-behavior vs docstring-admits-shape-only — a ported test named for behavior whose body only checks existence is the same gap in new clothing).

**Follow-through — deletion is a TWO-SURFACE operation.** Knowing how to *classify* a test says nothing about the **registries that enumerate tests** — and this gap can break the commit gate for every session on a shared branch within the hour a classification lands: a correct deletion pass removes ten test files per the classification above and leaves the fast-tier registry naming two of the deleted modules — the runner hard-fails at collection time until the registry catches up. The mechanical gate that should have caught it was never missing (a registered-path-exists check fires correctly) — the gap was doctrine not naming the obligation, so a correct deletion tripped a correct gate before the gate itself got a turn to run.

**Rule: deleting or retiring a test is a two-surface operation — the test file AND every registry that names it, in the SAME commit.** Not a follow-up commit "shortly after." The concrete registry shape to expect: a fast-tier runner's module list (basenames resolved against the native test tree), a full-tier runner's shell-suite list (`(path, runner)` pairs), and a coverage-gate test that asserts every registered path still exists on disk and that every new test-shaped file is registered by one tier or the other.

**Symmetric case — a PORT is two-sided too.** Replacing a shell suite with a native test module needs both halves in the same commit: drop the old shell-suite registry row, add the new native-module registry entry. Add-only (new test file lands, stale shell-suite row stays) trips the "registered path still exists" gate the moment the old file is actually deleted. Drop-only (old row removed, new module not yet registered) trips the "every new test file is registered somewhere" gate.
