---
title: Test Environment Discipline
status: active
kind: doctrine-wiki
created: 2026-05-18
---

# Test Environment Discipline

Two recurrent foot-guns from project-rag that violate the hermetic-test contract in subtle ways. Both look like "making tests simpler" but actually hide real failure modes.

## Overview

A "hermetic test" assumes the test process can fully control its dependencies and environment. Two foot-guns recur:

1. `sys.executable` ≠ project's pinned interpreter when tests are launched from a wrapper or IDE; the test resolves to whichever python invoked pytest.
2. Pinning an environment variable to a degraded state ("force CPU embedding") is treating tests as a probe of "does my code still run when GPU is unavailable" — that is a separate test, not the default-hermetic one.

Neither pattern is caught by "tests pass." Both produce green CI that silently misses production-shape regressions.

**Bare pytest under a commit-capped runner** (a Job Object memory cap, or `scoped-pytest`): start it with `OPENBLAS_NUM_THREADS=1`. Otherwise every pytest process commits about 0.75 GiB of OpenBLAS thread buffers before any test runs. This is not a box-wide setting ([tripwire](../coordinator-tripwires/a-bare-pytest-under-a-commit-capped-runner-sets-openblas-num-threads.md)).

---

## 1. Resolve to the pinned venv python, not `sys.executable`

**Symptom.** Tests pass under `uv run pytest` but fail under `pytest` invoked directly; or pass on the EM's machine but fail in a sibling EM's session with a different default interpreter. Root cause: tests that spawn subprocesses with `sys.executable` get whatever python launched pytest — which may be the system python if pytest was installed there, not the venv python.

**Why this matters.** When a test spawns a subprocess (e.g. to test a CLI entrypoint, a worker process, or a serialization round-trip), the subprocess must use the same interpreter and installed packages as the test suite. `sys.executable` does not guarantee this. The venv path is deterministic; `sys.executable` is ambient.

**Fix.** Resolve the venv python explicitly at test-module or conftest scope:

```python
import os
import pathlib

# Adjust `parents[N]` to reach the project root from this file's location.
VENV_PY = (
    pathlib.Path(__file__).parents[N]
    / ".venv"
    / ("Scripts" if os.name == "nt" else "bin")
    / ("python.exe" if os.name == "nt" else "python")
)
assert VENV_PY.exists(), f"venv interpreter missing: {VENV_PY}"
```

Or via a pytest fixture that asserts `sys.executable` matches the expected venv path, skipping with explanation if the project root cannot be located:

```python
import pytest, pathlib, sys

@pytest.fixture(autouse=True)
def assert_venv_python(pytestconfig):
    venv_py = pytestconfig.rootpath / ".venv" / "bin" / "python"
    if not venv_py.exists():
        pytest.skip("venv interpreter not found — skipping env-contract assertion")
    assert pathlib.Path(sys.executable).resolve() == venv_py.resolve(), (
        f"Test launched with wrong interpreter.\n"
        f"  expected: {venv_py}\n"
        f"  got:      {sys.executable}\n"
        f"Run via `uv run pytest` or activate the project venv first."
    )
```

Either way, the test articulates its environmental contract rather than silently inheriting an ambient one.

**Anti-pattern to avoid.**

```python
# BAD — inherits ambient interpreter; breaks under wrapper launchers and CI matrix mismatches
subprocess.run([sys.executable, "my_worker.py", ...])
```

---

## 2. Failure-state pin ≠ hermetic-test pragma

**Symptom.** `PROJECT_RAG_EMBED_DEVICE=cpu` set unconditionally in `conftest.py` "to make tests deterministic." This configures the system in a degraded state (CPU embedding); tests do not exercise the GPU-enabled code path that production uses. Bugs in GPU-specific paths surface only at deploy time.

**Why this matters.** "Hermetic" means the test does not depend on external state outside the test's control. A GPU is part of the test machine's contract if the production system uses one. Forcing CPU does not achieve hermeticity — it just hides GPU regressions behind a permanently green signal.

**Fix.** Distinguish two test categories explicitly:

- **Production-shape tests** — run with the default device the deployed system uses (GPU if available). These are the canonical regression net. No device override in conftest.
- **Degraded-mode tests** — run with `EMBED_DEVICE=cpu`, marked `@pytest.mark.cpu_only` (or equivalent). These verify the fallback path and are additive, not substitutes.

```python
# conftest.py — correct pattern
import pytest

def pytest_configure(config):
    config.addinivalue_line(
        "markers", "cpu_only: test exercises the CPU-only (degraded) code path"
    )

@pytest.fixture
def cpu_embed_env(monkeypatch):
    """Use explicitly in degraded-mode tests; do NOT set globally."""
    monkeypatch.setenv("PROJECT_RAG_EMBED_DEVICE", "cpu")
```

```python
# test_embed_fallback.py — degraded-mode test
@pytest.mark.cpu_only
def test_embed_works_on_cpu(cpu_embed_env):
    ...
```

The production-shape suite runs without `cpu_embed_env`. Degraded-mode tests run in both matrices; production-shape tests require the GPU matrix.

---

## 3. CI matrix contract

If CI runs a CPU-only matrix and a GPU matrix, the test suite SHOULD assert the shape:

- Production-shape tests: GPU matrix (required), CPU matrix (skip-with-explanation acceptable, silent-passing is not).
- Degraded-mode tests: both matrices.

A skip-with-explanation is a contract signal — "this test requires GPU and was not run." A silent pass in the CPU matrix because the env-var was forced to CPU is a contract violation.

---

## Detection

```bash
# Tests that pin device/env-var without scoping to a marked fixture
grep -rn 'EMBED_DEVICE\|TORCH_DEVICE\|CUDA_VISIBLE_DEVICES' tests/ | grep -v '@pytest.mark'

# Tests that resolve sys.executable for subprocesses
grep -rn 'sys\.executable' tests/
```

A guard that hides the GPU sets `CUDA_VISIBLE_DEVICES="-1"`, never `""` (Windows deletes an empty
`os.environ` value, so a child without explicit `env=` sees the card), and lives in the root
`conftest.py`, since `tests/conftest.py` misses in-package `test_*.py`. Tripwire:
`A-GPU-HIDE-USES-CUDA-MINUS-ONE-NEVER-EMPTY`.

Both patterns are legitimate in narrow contexts (a `cpu_only`-marked test, or a test that intentionally probes interpreter identity). The grep surfaces candidates for review; the rule is scope annotation, not prohibition.

---

## 4. Autouse HOME-Isolation Fixtures Are Inherited by Spawned Subprocesses

*Source: L20, test-design §32. project-rag.*

A pytest autouse fixture that redirects `HOME` (or its Windows equivalent `USERPROFILE`) to a tmp directory — to isolate per-test config — is **inherited by any subprocess** the test spawns via `subprocess.run` / `Popen`. If that subprocess calls `os.environ.copy()` (the common pattern), it carries the hijacked HOME and silently uses the wrong root. The in-process path is correct, so the test **appears to pass** while the subprocess operates against substrate that doesn't exist.

This is the same class as §1 (`sys.executable` ambient-inheritance): the test's environmental contract leaks into children it does not control.

**Fix.** Add a `@pytest.mark.real_home` escape-hatch marker and have the autouse fixture skip the HOME redirect for tests whose subject explicitly spans a subprocess boundary into real `~/.claude/bin` substrate:

```python
@pytest.fixture(autouse=True)
def _isolate_home(request, monkeypatch, tmp_path):
    if request.node.get_closest_marker("real_home"):
        return  # subprocess needs the real HOME substrate
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
```

**Module-import-time capture corollary (L199).** If a module captures an env var at *import time* (`_ROOT = os.environ["HOME"]` at module scope), a per-test autouse `monkeypatch.setenv` runs too late — the value is already bound. The autouse fixture must ALSO `monkeypatch.setattr` the captured module attribute, not just the env var. Greppable smell: module-level `os.environ[...]` / `os.getenv(...)` assignments outside a function body.

## 5. Native-Backed Stores (Chroma / SQLite / LMDB) Segfault In-Process Under Concurrent Writes — Isolate Reads in a Subprocess

*Recurs: ragaddon-L8, ragaddon-L427. [universal]*

A test that opens a large native-backed store **in-process** while another session holds the write lock races into a native access violation (Windows `0xC0000005` in chromadb's Rust layer) that **aborts the entire pytest process with a raw stack dump**. A native crash cannot be caught with `try/except` — the interpreter is gone before any Python handler runs. On a multi-session machine (e.g. ~15 concurrent EM sessions, RAM-saturated) this is not rare; it is the expected outcome.

**Concrete failures.**

- *ragaddon-L8:* `test_corpus_chunks_carry_provenance_module` opened the 3.6GB `chroma.sqlite3` directly while the corpus-extraction session was mid-write — native access violation, raw stack dump, pytest aborted.
- *ragaddon-L427:* the fix commit subprocess-isolated the ONE test that fired but left `test_embedding_model_parity.py:87` doing the identical unguarded open — a still-live landmine for the next full `pytest tests/`. **A point-fix on the test that happened to crash is not a fix.**

**Rule.**

1. **Isolate the entire class of live-store reads in a subprocess** (e.g. `tests/_read_corpus_provenance.py`), not one test at a time. The parent interprets a crash returncode as an actionable fail — "store written concurrently (dev) or corrupt (CI)" — never as a segfault that takes the suite down.
2. **Grep every test for the open primitives** (`PersistentClient`, `_evs_dir`, `resolve_addon_data_root`, raw `sqlite3.connect` on the canonical store path) and route all of them through the subprocess reader. The discriminator is "reads a large native-backed store on a multi-session machine," not "the test that crashed today."
3. **Pair with a heavy-workstream lock** serializing pytest against pipeline/embedding writes, and cap concurrent sessions.

This composes with the round-trip subprocess interpreter rule (§1): the subprocess must use the pinned venv python, and its crash returncode is the contract signal.

## 6. Concurrent-Shared-Tree Edits Produce Fake Assertion Failures on HEAD-Correct Constants

*Source: ragaddon-L8 (second failure mode).*

On a machine where multiple sessions share one working tree, a test can read a source file **mid-edit** — transiently in a partial state — and assert against a constant that HEAD already defines correctly. The failure is a concurrency artifact, not a defect.

**Concrete failure.** A run reported a *fake* "invalid 'blueprint' value" assertion: the shared tree had `provenance_module.py` transiently in a 4-value `_VALID_MODULES` state during a concurrent edit, even though HEAD already had all 14 values (committed days earlier).

**Rule.** Treat a transient assertion failure on a shared-tree-derived constant as **suspect until re-verified against `git show HEAD:<file>`**. Don't triage it as a code defect or "fix" the constant. This is the runtime mechanics behind test-design §38 (stale-bytecode flake) — same root (shared/transient on-disk state), different surface (live edit vs. stale `.pyc`).

## 7. Clean-Shell Smoke After Every Production-Artifact Commit

*Source: L214, L177.*

Fixture-substitution test isolation can mask production-state drift: a fixture that swaps a real implementation in "at test time" makes the test green while the **on-disk artifact under test IS the stub** (test-design §33). Likewise, symmetric hookspec wiring can have test invocations that exercise a code path no production caller reaches — test green, production wire-path dead (composes with test-design §20/§21).

**Rule.** After committing a production artifact (a hookspec wiring, a config-format consumer, an installed script, a plugin registration), run a **smoke from a clean shell** — fresh process, no test fixtures, no path hacks — that drives the real entry point. Grep for *non-test production callers* of any symmetric pair you ship: test invocations don't prove production wiring. The clean-shell smoke is the analogue of round-trip's "real producer feeding real consumer" at the install boundary.

## 8. Partner-Tool Integration Tests: Ship the Mixed-Result Data, Don't Try to Make It Green

*Source: example-sim-repo `state/lessons/` (L12, central-promoted). [universal]*

When running an integration test against a partner team's or upstream tool's release, **producer/consumer failures are the deliverable** — they are the reason the test run exists. Workarounds that make the test appear to pass (installing a missing tool on the fly, editing a config to skip a failing producer, commenting out broken consumers) hide the exact bugs the test was designed to surface.

**Rule.** When a partner-tool integration run produces a mixed result — some producers/consumers pass, others fail — ship the full producer ledger and findings back to the partner team unmodified. A green run achieved by masking failures is less valuable than a partial-green run that names every failing seam precisely. Concrete failure mode: the 2026-05-01 project-rag v0.1.1 reindex left `graph.db` essentially empty; suppressing the producer errors to reach a "clean" run would have hidden the root cause entirely.

**How to apply.** Write integration test runs to output a machine-readable ledger (pass/fail per producer/consumer, with error summaries). Deliver the ledger even — especially — when it is mixed. The partner team needs the signal, not a polished green dashboard.

## 9. Don't Combine "Purge Cache" with "First Untested Run"

*Source: example-sim-repo `state/lessons/` (L14, central-promoted). [universal]*

A clean-state flag that wipes downstream artifacts (vector store, collection, derived data cache, build intermediates) **before** a producer/consumer chain has been verified to rebuild correctly turns any pipeline failure into a net regression: the previously-working state is gone, and the new state was never proven. This is the test-environment analog of the "don't destroy your backup before the restore is verified" principle.

**Rule.** When using a `--purge`, `--clean`, or equivalent flag on a pipeline whose rebuild path is unproven in the current environment, run WITHOUT the flag first to verify the full rebuild succeeds end-to-end. Only purge after a non-purge run has produced a known-good rebuilt state. Concrete failure mode: a retrieval-index rebuild uses `--purge` to match a handoff's framing of "start from a clean state"; a consumer schema mismatch then means nothing rebuilds the vector store, and `semantic_search` and `blended_query` go from working to broken — a net regression, even though the prior state was usable.

**Exception.** Purge is safe before a first-ever run (no prior state to lose) or when you have an independent backup of the prior state that can be restored on failure.

## 10. Large Red Residual After a Week of Landed Refactors Is Stale-Test Debt — Triage Before Fixing

*Source: cross-repo learn-lessons. [universal]*

When a long-lived shared branch suddenly shows a large red residual (100+ failing tests) after a week of landed refactors, the instinct is to read it as the current session's live work breaking. It usually isn't. Most of those reds are **stale-test debt from refactors that already shipped** — stale `mock.patch` targets, deleted-module import paths, removed-kwarg fixtures and goldens — not regressions the active workstream introduced. The reds inherit the branch's age the same way a gate-created "pre-existing failure" does (test-design §26): the refactor landed, the test's assumptions lagged, and the failure sat there.

**Sampling two reds and extrapolating mislabels the whole bucket.** Two stale-patch-target reds make the residual look like "concurrent session broke everything"; two genuine-bug reds make it look "all live work." Neither sample is representative of a heterogeneous residual.

**Rule.** Before fixing a large red residual on a refactor-heavy shared branch, **triage by attribution, not by sampling.** Dispatch read-only triage workers to classify *each* red into a bucket — `{stale-patch-target / stale-path / stale-fixture / hygiene-gap / concurrent-active / genuine-bug}` — with a fix-locus and a `safe-now` flag per entry. Then fix only the safe slice and commit per-wave; surface `genuine-bug` and `concurrent-active` separately rather than folding them into the bulk sweep. *Empirical anchor:* a "97 concurrent reds" first impression triaged to ~91 fixable stale-debt entries + 6 not-ours — the bulk was landed-refactor lag, not the concurrent session's live work. Composes with test-design §26 ("pre-existing failure" is provisional — a recently-landed refactor can have created it), §43 (collection errors + slow-marking mask large populations — fix collection first, then attribute), and §56 (source-migrate without test-migrate leaves an import wall — a major stale-path source).

## scope="session" autouse fixture bleeds global state into every later file

A `scope="session"` autouse fixture that mutates global state (`sys.modules`, `os.environ`) restores only at session END — it bleeds into every later file in the session. A later test then trips on the leaked state. Use `scope="module"` for global-state mutators. Also: a test driving real lifespan must pin ALL env knobs via monkeypatch, not inherit ambient state. Apply: audit `scope="session"` fixtures that mutate global state and downgrade to `scope="module"`.

## repro Windows daemon spawn bugs under production parent context (nohup/detached) not foreground bash

Test-environment console does not equal production-environment console for child-process spawn flags. A Windows daemon bug that only manifests in production (hidden console, no stdin) may not reproduce in a foreground bash test. Always repro Windows daemon spawn bugs under production parent context: use `nohup`, `START /B`, or a fully-detached spawn wrapper to replicate the real launch conditions. Apply: any Windows daemon spawn-flag bug investigation must include a repro under production parent context before concluding the fix works.

## 11. Tests Writing to a Real User-Config Path Must Isolate via ENV Vars, Not Just Function Patch — xdist-Fragile

*Source: project-rag-ue-addon L149. [universal]*

A test that patches a config-dir resolver function (`claude_home_dir()`, `get_config_root()`, etc.) to return a `tmp_path` looks hermetic — but under `pytest-xdist` parallel workers, an unpatched code path can bypass the function patch and write into the operator's live home dir. The function patch is applied in one worker's address space; another code path (or the same path re-imported before the patch) reaches the real dir.

**Concrete failure (project-rag-ue-addon).** `register-plugin` tests patched `claude_home_dir()`, but under xdist workers they intermittently wrote test fixtures into the operator's live `~/.claude/settings.json`, silently corrupting plugin-enable state mid-session.

**Rule.** For any test that exercises code resolving+writing a home/config dir, use `monkeypatch.setenv` on the underlying env vars (`CLAUDE_HOME`, `HOME`, `USERPROFILE`) to point at `tmp_path` as belt-and-suspenders **in addition to** patching the resolver function. An unpatched code path under concurrency can bypass the function patch and reach the real home.

**The smell is: a test writes to a real dotfile dir at all.** Any test that, under any execution path (even a path the author didn't intend), could reach `~/.claude/` or `~/` for writes is a reliability hazard in a concurrent suite.

Composes with §4 (autouse HOME-isolation fixtures are inherited by spawned subprocesses — the env-var isolation is the complement to the function-patch layer, not a substitute) and §1 (resolve to the pinned venv python, not `sys.executable` — same class of ambient-inheritance foot-gun).

## 12. An Isolation Lever Silently Deprecated to a No-Op Turns an "Isolated" Test Into One That REUSES and POLLUTES the Dev Environment

*Source: project-rag. [universal]*

A test that passes an isolation flag to a script/installer — `-UseVenvFallback` "to create a `.venv` inside the temp dir so no dev env is perturbed" (its docstring's promise) — becomes silently non-isolating when that flag has been deprecated to a no-op somewhere in the production code. The installer then targets `$RepoRoot/.venv` = the **dev** venv (which has editable-installed packages), so the "isolated" test reuses and mutates the developer's real environment while still reading green.

**Rule.** An isolation lever (a `--tmp`/`--fallback`/`--isolated` flag, an env var, a fixture) is only load-bearing while the production code honors it. When a test's isolation depends on such a lever, **assert the isolation actually happened** — check the resolved target path is under `tmp_path`, not the repo/dev root — rather than trusting the flag by name. A flag deprecated to a no-op is invisible at the call site; the assertion that the isolation landed is the guard. Composes with §11 (tests writing a real user-config path must isolate via ENV vars, not just a function patch) and §5 (native-store reads on a multi-session machine).

## 13. A Gate That Shells a Script by Bare Path Exec-Fails (126) on a Non-Executable File — Interpret, Don't Exec

*Source: project-rag, 2026-06. [universal]*

A test/gate/wrapper that runs a script by bare path on a command line (`bash -c "path/to/run.sh …"`, or `path/to/run.sh` directly) is an **exec** attempt: if the script is `-rw-r--r--` (not `+x`) — the common state for a checked-in helper — the exec fails with `Permission denied`, exit **126**, and the gate reads a false RED that has nothing to do with the script's logic.

**Rule.** To run a script whose executable bit you don't control, **interpret** it explicitly — `bash path/to/run.sh` / `sh path/to/run.sh` — never invoke it by bare path. Exit 126 on a script invocation is an exec/permission artifact, not a script failure; check the file mode before diagnosing the script. Composes with test-design-discipline.md §58 (`bash -n` failure does not prove a shipped script is broken) and §55 (a real run is the control-flow ceiling; a syntax/exec check is not).

## 14. A Shared Lazy-Launched Service Needs Per-Test Root Isolation and Per-Connect Token Reads

*Source: coordinator_core contract tests.*

Contract tests that talk to a single machine-global, lazy-launched service (a daemon, a multiplex socket broker) inherit two coupled foot-guns. Both read green until a concurrent or respawn race exposes them.

**Per-test service-root isolation.** When every test shares one lazy-launched service and the reaper only fires under a set env knob (`_reap_lazy_core` reaps only when `COORDINATOR_SVC_ROOT` is set), a stale or skewed service leaks across tests → flaky cross-test contention. **Rule.** Any test using a shared external service pins a *fresh* isolated service root per test — a fixture that sets a unique `COORDINATOR_SVC_ROOT`, passes it into each subprocess via `env=`, and reaps it on teardown. This is the service-lifecycle analogue of §11 (isolate via env vars, not just a function patch).

**Per-connect token reads — never cache.** A global-multiplex service that rotates its per-repo token *unconditionally on every (re)start* (writing the endpoint sentinel BEFORE the token) makes any token read at fixture setup go stale on the next respawn, and a read fired the instant the socket appears may race an absent token. **Rule.** Test clients call `read_token(repo)` fresh on *each connect*, inside the readiness-retry loop — never once at setup, never pre-provisioned test-side via `write_tokens` (a plan that pre-provisions is wrong; the Staff Engineer F1).

**Socket-path length.** `COORDINATOR_SVC_ROOT` (or any AF_UNIX socket root) must be a short `/tmp` path, not a pytest `tmp_path` — macOS caps `sun_path` at 103 bytes and a deep pytest temp dir silently overruns it.

## 15. Retiring a Transport Without Deleting Its Contract Tests HANGS the Suite

*Source: coordinator_core transport migration.*

When a daemon/socket transport is retired — its entrypoint becomes an exit-1 stub — the old contract tests do **not** fail fast. They block on a socket-ready poll that never resolves and hang the entire suite, turning it un-runnable rather than red. A green→hang transition is worse than a green→red one: no failure line points at the cause.

**Rule.** A migration that retires a transport must sweep and delete its daemon-era tests and fixtures *as part of the same change* — order: tests first, then the now-orphaned fixtures. Grep for every poller of the retired socket/entrypoint, not just the tests that name it directly. Composes with §5 (a hang/native-crash is a distinct failure surface from an assertion) — a poll-forever hang, like a segfault, produces no catchable Python exception.

## 16. Wiring a Test Gate Over Relocated Code Surfaces Latent Reds — Quarantine + Spinoff, Not Silent Fix

*Source: W4.2 coordinator→doctrine-repo relocation. [universal]*

When a code relocation carries source but leaves its test-gate wiring behind, the orphaned suites accumulate invisible committed-vs-source drift. Wiring them into a `fast_test_cmd` gate surfaces N pre-existing reds, not the 1 the plan assumed (this incident: 1 assumed → 5 actual). This is the gate-creation cousin of §10 (a large red residual is usually landed-refactor stale-debt, not the active session's work) — but the disposition differs because you are *introducing* the gate, not triaging an existing residual.

**Rule.** Quarantine each surfaced red — skip-with-named-reason + a bug-backlog entry — ship the gate green-on-known-state, and fork a spinoff to fix the quarantined slice. Do **not** silently fix contract surfaces inline (collision risk with concurrent work on the relocated code), and do **not** hollow the gate to green without tracking. The gate's value is that it now *sees* the drift; the fix is a separate, tracked workstream.

---

## 17. A Test That Reads Ambient State Changes What It Asserts Without a Diff, and Stays Green

*Specimen: `bin/pull_market_intel.py` (example-store-repo).*

When production code starts reading the working tree, the filesystem, the clock or the environment earlier in its flow, every test downstream of that read silently changes subject. The test's text does not move, its name does not move, nothing appears in the diff. It begins asserting a different proposition and passes.

**Concrete failure.** Three long-standing tests asserted an argv rule: `--hash-basis-changed` with no `--hash-basis-cause` must exit 2. Adding a pending-marker queue made `main()` read `market-intel/pending-hash-basis-marker.json` BEFORE those guards ran, so the tests stopped asserting the argv contract and started asserting that this repo happened to hold no queued cause on disk. None changed and none failed. They went red hours later, in an unrelated commit, when a real cause was queued for the first time.

**Rule.** Pin ambient state explicitly in any test whose subject is a pure rule: run it against an empty `tmp_path` data root, a frozen clock and a monkeypatched environment. When production gains a new ambient read, add a test that asserts its effect on the same guards deliberately, so the dependence is stated rather than incidental. Greppable trigger: a diff that moves or adds a filesystem, clock or env read ahead of an existing guard, so grep the tests of that entrypoint for ones that pin none of the three. This is a claim a TEST makes gone stale by a change elsewhere, distinct from claims a human or agent makes unchecked. Composes with §11 (isolate via env vars) and §12 (assert the isolation landed).

## Related

- `docs/wiki/test-design-discipline.md` — broader test discipline (fixture hygiene, assertion granularity, round-trip contract tests); §32–33 (HOME-isolation, fixture-substitution), §38 (stale-bytecode flake), §44 (bound every run), §91 (fast-tier-without-xdist strip only -n/--dist), §97 (never disable xdist for "determinism")
- `docs/wiki/test-design-discipline/round-trip-contract-tests.md` — producer/consumer seam tests; native-store subprocess reads use the pinned venv interpreter (§1)
- `docs/wiki/test-design-discipline/substrate-pin-doctrine.md` — CPU-vs-GPU wheel-pin enforcement at install time; paired concern with the device-pin foot-gun above

## Field rules

- **Run a full suite once, bounded, captured to a file.** Bound workers, redirect to the scratchpad, and answer follow-ups by grepping the capture; repeated unbounded runs exhaust the box.
- **A blind gate is louder than a red one.** Distinguish "collection aborted, nothing ran" from "tests ran and failed" when surfacing a validate exit code.

<!-- Sections 32-68 below were relocated from test-design-discipline.md (formerly lines 688-946); section numbers are the parent page's. -->

## 32. Autouse HOME-Isolation Fixtures Break Subprocess Tests

A pytest autouse fixture like `_isolate_test_home` that redirects `HOME` (or its Windows equivalent) in the test process will be inherited by any subprocess spawned via `subprocess.run` / `Popen` — and if that subprocess calls `os.environ.copy()`, it picks up the hijacked directory. The test appears to pass (the in-process path is correct) while the subprocess silently uses a wrong root. Defense: add a `@pytest.mark.real_home` escape-hatch marker and skip the fixture for tests whose subject path explicitly spans a subprocess boundary. See the module-import-time capture corollary and the `monkeypatch.setattr` fix pattern: `test-environment-discipline.md` §4.

**Belt-and-suspenders for any test exercising code that resolves+writes a home/config dir: `monkeypatch.setenv` the underlying env vars (`HOME`/`USERPROFILE`/the app's own root var) in addition to patching the resolver function.** An unpatched code path under `xdist` concurrency can bypass the function patch entirely and reach the real dotfile dir — the resolver patch covers the call the author had in mind, the env-var patch covers every other caller that reads the var directly. A test that writes to a real dotfile dir at all, under any patching strategy, is the smell worth chasing down.

## 33. Fixture-Substitution Masking Production Drift

 When a test fixture substitutes a real implementation for a stub "at test time" to make the test green, the on-disk artifact under test IS the stub — not the real impl. The test is green because the fixture swaps in the thing the stub was supposed to be; production uses the stub and is broken. Fix: the on-disk artifact must BE the real implementation; the fixture must not substitute it. If substitution is genuinely needed (e.g. costly external), the test contract must degrade gracefully without asserting on the real code path. 
**Prefer a real-data subset over a synthetic minimal fixture for at least one test case per chunker.** Synthetic fixtures pass by construction — they exercise the code path the author intended, not the shapes production data actually produces (encoding edge cases, oversized rows, schema-drifted historical data). Keep synthetics for boundary cases (empty, oversized); use real-data subsets where the file format is stable. 
**A fixture's defaults must be self-consistent across its own fields, not faithful to an illustrative memo example.** A contract memo's example can pair fields in a combination that never occurs in real data; copying it verbatim as a fixture default embeds the inconsistency. Assert internal consistency at authoring time: `path ↔ mount_root ↔ mount_class` must agree; if the memo example is a didactic sketch, don't inherit its contrived combinations. Sibling to the cross-repo-contract-is-hypothesis rule (`coordinator/docs/wiki/cross-repo-communication.md`). 
**A stub whose signature accepts a discriminator it does not branch on is not isolation, it is a global disable.** A regression test meant to prove that dependency X resolves only via a new env-var ladder stubbed a shared sibling resolver as `lambda name: None` — the stub ignores `name`, so it blanks resolution for EVERY dependency, not just X. An unrelated dependency Y then fell through to a co-located default that happened to exist on the author's machine, and the test passed for a reason with nothing to do with the ladder under test — it would have raised in CI on Y's leg instead. Scope the stub to the slug under test and delegate everything else to the real implementation, and neutralize any ambient config root (search-roots/autodiscovery files) the resolver consults, not just the env vars.

## 34. Never Mark a Guard or Contract Test `@pytest.mark.slow`

 A guard test, tripwire test, or contract test marked `pytest.mark.slow` is deselected from the default `-m "not slow"` run. The guard is invisible to CI while the bug it guards against ships. Rule: guard tests, tripwire tests, and cross-contract tests are NEVER marked `slow` regardless of actual runtime. If runtime genuinely must be gated, extract the slow work to a helper and keep the guard assertion in an un-marked test that drives the entrypoint at minimal cost. 
**Verify the gate is actually SELECTED under the default config — green-when-force-selected is not green-when-shipped.** ** An acceptance-gate test that passes only under `-m ''` (force-select everything) but carries a default-deselected marker is a **vacuous gate**: it never runs in the path CI and `/validate` actually take, so it can never go red on a real regression. When landing a new gate/acceptance test, confirm it appears in the *default* collection — `pytest --collect-only` (no `-m` override) must list it — not merely that it passes when explicitly selected. A gate green only under `-m ''` is the same failure as a `slow`-marked guard: present in the tree, absent from the verdict.

## 35. Mechanical AST-Walk Guards for "Every X Must Call Y" Contracts

 "Every plugin module must call `register()`" and similar structural contracts enforced only by docstring-convention are not contracts — they're suggestions that decay silently. Convert them to CI-enforced rules via AST-walk: parse the module tree, assert the required call is present. This is two dozen lines of Python, catches entire missing-call classes at commit time, and turns a docstring convention into a failing test. Applies to any "all X must Y" structural invariant you'd otherwise enforce by review comment. 
## 36. Build a 60-Second Reproducer Before Re-Firing a 30-Minute Job

 When a long-running job (build, full test suite, slow smoke) fails, resist re-firing it to see if the fix works. Build the smallest reproducer that exercises the same code path in under 60 seconds. Iterate on the reproducer until the fix is confirmed, then fire the long job once for final validation. The iteration radius must match the actual change radius — if you changed one function, a 30-minute full build is not the right feedback loop. When the long job is the full test suite, this composes with the ladder (§ Posture: Proportional Test-Running): the reproducer loop runs at Tier T regardless of who is iterating, and the single final-validation Tier-U spin is the EM's to fire, not the agent doing the reproducer iteration. 
## 37. Never `git commit` Inside a Hook Smoke Test on an Auto-Push Branch

 A git-hook smoke test that calls `git commit` inside the working repo (even on a "test" branch) will trigger auto-push hooks on branches with auto-push configured — pushing phantom test commits to the remote. Fix: initialize a throwaway scratch repo via `git init` in a `tempfile.mkdtemp()` / `tmpdir` and run all hook invocations there. The smoke test should never touch the real repo's commit history. 
## 38. Multi-Test Failure Cluster May Be Stale-Bytecode Flake

 When several unrelated tests fail together — especially after a file rename, module move, or branch switch — suspect stale `.pyc` files in `__pycache__` before triaging each failure individually. The bytecode mismatch causes import errors that look like real failures. Defense: `find . -type d -name __pycache__ | xargs rm -rf && find . -name "*.pyc" -delete` before re-running in isolation. If the failures disappear after the cache clear, the root cause was bytecode flake, not a regression. 
The runtime mechanics of stale-bytecode flake — plus the concurrent-shared-tree variant where a transient mid-edit file state produces a *fake* assertion failure on a constant HEAD already defines correctly — live in `docs/wiki/test-design-discipline/test-environment-discipline.md` §6. Cross-link, don't duplicate.

## 39. Graceful-Skip on a Missing Fixture Is a Hollow Pass — Make the Load-Bearing Assertion Unskippable

A test that `pytest.skip()`s — or silently early-returns — when its core fixture isn't loadable reports **green while proving nothing**. The skip converts a behavioral gate into a no-op that still reads as Success. Worse than red: red is signal, green-via-skip is anti-signal — a future reader greps the name, sees green, and trusts coverage that never ran.

**Concrete failures.**

- *:* an MFC cross-band exporter test "passed" by skipping when an engine `UMaterialFunction` (`CheapContrast`) wasn't loadable in the bare test project — the `cross_band_reference` assertion (AC5) never ran. Swapping to an in-memory engine-transient `UMaterialFunction` made the assertion always execute and **immediately surfaced a latent test bug** (wrong JSON key `type` vs `class`) the skip had hidden.
- *L67 (hollow-pass probes):* assertions left unreachable by a wire-shape bug are dead infrastructure — the probe reports green because the assertion line is never hit.

**Rule.** A load-bearing assertion must be deterministic and unskippable. If the real fixture is genuinely unavailable (heavy engine asset, external service), **synthesize an in-memory/transient stand-in that drives the same code path** rather than skipping. "Green" must mean *the assertion that matters ran and passed* — never *nothing errored*.

**Positive-control corollary (L67).** A regression test for a forbidden condition must include a positive control that exercises the forbidden condition and confirms the test would have caught it. A guard with no positive control can be silently unreachable (wire-shape bug, wrong mock boundary) and still report green. Compose with §31 (assert positively) and §20/§21 (wire-up integration for swappable sinks).

**Live-substrate integration surfaces drift that mocks reproduce.** Unit-test mocks encode the substrate's shape *as the author believed it was* — they reproduce the believed contract, so they pass even when the real substrate has drifted. At least one test must run against the live substrate (real DB, real index, real sibling-repo artifact) to catch drift the mock can't see. When the live substrate is genuinely unreachable, *skip-with-a-named-reason* (substrate-reachability-skip) rather than fall back to the mock and report green — a mock-fallback green is a hollow pass per §39. The skip is honest signal ("not verified here"); the silent mock-fallback is anti-signal.

## 40. Wide-Surface Tripwire Tests Must Assert Their Own Scan Width

A tripwire that scans a wide surface — "no test in `tests/` references `Path.cwd()`", "every handler file is free of `UCableComponent`", "all N sibling registries expose flag X" — silently becomes a no-op if its capture set shrinks to zero. A glob that stops matching, a directory rename, or a collection-shape drift makes `for item in captured: assert ...` pass **vacuously over an empty set**.

**Rule.** Any test that asserts a property *over a captured set* must first assert the **set is the expected size**:

```python
captured = scan_all_handlers()
assert len(captured) >= EXPECTED_MIN, f"scan captured {len(captured)}, expected ≥{EXPECTED_MIN} — glob drifted"
for item in captured:
    assert not forbidden(item)
```

Without the width assertion, capture-shape drift makes the tripwire silently no-op while reading green. This is the wide-surface variant of §31's vacuous-pass standard and §39's positive control.

**Parse-failure variant — an extraction that can't parse an in-repo surface must FAIL, not SKIP.** When a guard's assertion is driven by extracting a set from an in-repo surface via a *form-specific* regex, a benign change to that surface's form silently voids the guard. The wsc wire-contract test extracted the SKILL's D-5 jq key set via regex; when the SKILL was corrected from jq object-shorthand (`{sid,...}`) to the explicit form (`{sid:$sid,...}`), the regex stopped matching, the assertion emitted SKIP, and ~11 assertions silently stopped running while the test still exited 0 (`12 passed, 1 skipped`). **A guard that stops guarding without failing reads as green coverage.** SKIP is the correct disposition ONLY for a legitimately-absent *external* dep (an engine-repo seam not present — the substrate-reachability-skip of §39); an in-repo surface that is *present but unparseable* is a TEST DEFECT and must FAIL loud. The assertion-count floor above is the mechanism: assert `len(extracted) >= EXPECTED_MIN` so silent degradation trips the exit condition instead of masquerading as a skip. 
## 41. A Test That Passes Because of the Bug Will Fail When the Bug Is Fixed — That Failure Is Signal

A test written against buggy behavior locks the bug in as the contract. When the bug is fixed, the test goes red — and the reflex to `xfail`/revert/"adjust the assertion to match" re-buries the fix. The red is the fix succeeding, not a regression.

**Rule.** When a test fails immediately after a fix lands, **read the cited code and the test's original intent before reverting or `xfail`-ing**. Ask: "did this test pass *because of* the condition I just fixed?" If yes, the test was encoding the bug — rewrite the assertion to the correct contract, don't suppress the failure. Migration seams are the recurring locus: a shipped migration leaves consumer-side bugs at the seam (runtime ContextVar shape, symbol-port shape) that the old test silently tolerated.

**The sharper failure mode is a test that asserts the implementation back to ITSELF — it pins the defect in place rather than merely tolerating it.** Three shapes in one session: a sidecar fixture carried a field commented `# deliberately never read`, making an AC-mandated omission read as considered; a spine test asserted a stability gate is never called and no sidecar written on an extraction-floor failure — the exact inverted-conditioning defect under fix; two pipeline wiring tests mocked opposite halves of the one interaction that crashed, so neither could see it. The tell is a test whose expected value was derived from reading the implementation rather than the spec. Ask of any passing test: would this fail if the code were wrong in the way the spec forbids? Mocking both sides of an interaction tests neither.

Composes with §8 (contract change → grep all assertions over the contract) and §26 ("pre-existing failure" framing is provisional when a recent gate could have created it).

## 42. Guard-Exemption / Suppression Fixtures Must Reproduce the Suppressed Condition

A test that verifies "the guard does NOT halt when exemption X is wired" passes **whether or not the exemption is actually wired** — unless the fixture also reproduces the *condition the guard fires on*. With no triggering condition present, the no-halt assertion is vacuously true: the guard had nothing to halt on, exemption or not.

**Rule.** An exemption/suppression test must (1) reproduce the condition that *would* trip the guard, then (2) assert the exemption suppresses the halt. Pair it with a sibling negative test: same condition, no exemption, guard *does* halt. Only the pair proves the exemption is load-bearing.

**Drive the entrypoint, run on a dirty tree (L262).** A guard fronting loader code must be exercised by *driving the entrypoint* (subprocess or direct call), not by a syntactic rename-tripwire grep — those can be pre-existing-red from unrelated drift and give false attribution. Run guard tests on the dirty tree before the fix to confirm they're green-for-the-right-reason.

## 43. Collection Errors + Slow-Marking Mask Large Failing-Test Populations — Validate With the FULL Run

Two independent masks compound: (a) pytest **stops at a module's collection error** before running any test underneath it — a test that can't collect reports zero signal, strictly worse than red; (b) `addopts = -m 'not slow'` **deselects an entire tier by default**. Together they let a rotting suite look healthy in routine runs.

**Concrete failure :** the doctor suite reported "1 known collection error." Fixing the retired-path import that blocked collection uncovered 10 latent assertion failures frozen in pre-W6 vocabulary; the default `-m 'not slow'` had been hiding the bulk of the rest — **34 real failures total, all masked.**

**Rule.** Before declaring a suite healthy: (1) **fix collection errors first** — they hide everything beneath them; (2) validate with the **full run including slow/integration** (`pytest -m '' ` or the explicit superset), not the default-filtered run. The default-filtered green is a debugging convenience; the full-run green is the verdict. Composes with §14 (cumulative-sweep validation) and §34 (never slow-mark a guard — a guard buried under `-m 'not slow'` ships invisibly).

## 44. Bound Every Test Run; Never Run a Surface Containing a Known-Hang to "Verify"

Broad "verify everything" runs maximize the chance of including a slow or hanging test, and quiet output (`-q`, `| tail`, buffered pipes) gives zero progress signal until the end — a buffered run with no output is **not evidence of progress**, it is indistinguishable from a hang.

**Concrete failures.**

- *:* re-ran the full slow install suite to verify a workstream; that surface includes a known-outstanding hang (`cli-session-restart`), and with buffered `-q` + no timeout it ran blind for ~30 min.
- *:* verifying one merge test, spawned six overlapping pytest/diagnostic shells with `| tail` (buffers until exit → looked empty = "hung"), chained blocked sleeps, scheduled redundant wakeups — degrading the terminal so the PM couldn't run anything either. This is the self-monitor-for-loops antipattern in test clothing.

**Rule.**

1. **Scope the run to files under change**; deselect/avoid known-hang tests explicitly.
2. **Hard wall-clock bound on every run** — Bash `timeout`, `pytest-timeout`. No exceptions.
3. `| tail` and pipes buffer until process exit — **empty output ≠ hung**. Don't react to silence.
4. **One launch, then wait** for the harness completion notification. Do not fire parallel runs, sleep-poll, or re-launch on a slow/backgrounded test.
5. **Two failed clean attempts = stop and reassess**, don't escalate parallelism. If in-session execution is unreliable, offer the PM `! <cmd>` or hand off with the test written-but-flagged-unverified.

## 45. Shared-Fixture Defaults Must Be Self-Consistent, Not Memo-Faithful

A contract memo's *illustrative* example payload can pair fields in a combination that never occurs in real data — the author meant it as a sketch, not a literal constraint. Copying that example verbatim as a shared-fixture **default** embeds the inconsistency, and assertions over the fixture then record states that can't exist.

**Concrete failure:** a seam memo example paired `class_identity=/Script/Engine.MaterialFunction` with `mount_class=engine_plugin` (a contrived illustration). Copied as the fixture default, it produced a `/Game/`-path-under-`engine_plugin` mismatch, making a "canonical round-trips to engine" assertion record a path that can't occur in real data.

**Rule.** A shared-fixture default must agree **across its own fields** (e.g. `path ↔ mount_root ↔ mount_class`). The memo example is illustrative; the fixture is a contract — different correctness bars. Validate internal consistency of fixture defaults at authoring time; don't inherit a memo's didactic inconsistencies. Sibling to the cross-repo-contract-is-hypothesis rule (`coordinator/docs/wiki/cross-repo-communication.md`).

## 46. Build-Config Is a Coverage Axis — "X/X Pass" Doesn't Prove the AC When the Matrix Omits Gate Variants

A green "37/37 tests pass" proves nothing about an AC when the test matrix only exercises one value of a gating build flag. The PR2-B refactor passed 37/37 with `IKRig=1`; the Staff Engineer caught an `IKRig=0` violation that the matrix never ran — the AC spanned both flag values, the suite covered one.

**Rule.** When code branches on a build-config flag, feature toggle, or compile-time gate, the test matrix must exercise **both sides of every gate the AC spans** — not just the default-on configuration. "All tests pass" is a per-configuration claim; an AC that crosses configurations needs per-configuration evidence. Enumerate gate variants at test-design time and assert the matrix covers each. Composes with §1 (pass-condition must match the actual wire path) — a flag-gated branch is a wire path the default config never touches.

## 47. Failure-Attribution via git-stash + Recompile Beats Mental Attribution

When a test fails after a refactor and you can't tell whether the decomposition broke it or it was pre-broken, the empirical 3-step — **stash the change, recompile, re-run** — is cheaper and more reliable than reasoning about it. The stash isolates the change's contribution; if the test still fails on the stashed (pre-change) tree, the failure is pre-existing, not yours. Reach for stash-recompile-rerun before building a mental model of which edit broke which assertion. Composes with §26 ("pre-existing failure" framing is provisional — verify against the gate-introduction commit, not file age).

## 48. Failure-Artifact Output Dirs Must Be Gitignored — `git check-ignore -v` Is the Contract

Tests that write reproducer output, failure dumps, or diff artifacts on failure will commit those artifacts if their output dir is tracked — `tasks/` is tracked by default, so a test dumping under `tasks/` leaks artifacts into the repo. Co-locate the reproducer-output dir with the test and gitignore it explicitly. The contract verification is `git check-ignore -v <path>` — a non-zero exit means the path is NOT ignored and the artifact will commit. Add the check to the test's own setup or a guard test, not just a reviewer's memory.

## 49. Broad `except sqlite3.Error: log.debug` Swallows Schema-Drift INSERT Failures Silently

A blanket `except sqlite3.Error: log.debug(...)` around a write swallows schema-drift failures (column added to the row but not the table, CHECK-constraint rejection, type mismatch) at DEBUG level where no one sees them — the INSERT silently no-ops and the test passes because nothing raised. This is the §31 vacuous-pass standard in exception-handling clothing: the swallowed error is exactly the signal the test should assert on.

**Rule.** Narrow the except to the specific recoverable error class, or log at `warning`/`error` so drift surfaces. A test exercising a write path must assert the row landed (read-back), not merely that the call didn't raise — `log.debug`-swallowed failures are invisible to "did not raise" assertions. Composes with §31 (assert positively) and §23 (assert exact result-sets, not absence of errors).

## 50. Hermetic Probe-Aggregator Tests Must Stub Native-Lib / `platform.*` Probes

A test that drives a probe-aggregator (doctor, health-check, capability-scanner) end-to-end will execute every real probe — including ones that call native libraries or `platform.*`. On Python 3.13 / Windows, `platform.system()` (and siblings that reach WMI) can **hang** on a thrashed host, wedging the whole test run with no output. The aggregator test is not hermetic if any sub-probe touches the OS/native layer.

**Rule.** Hermetic probe-aggregator tests must stub the native-lib / `platform.*` / WMI-touching probes at their boundary so the test exercises only aggregation logic, not the host. Always run such tests under a hard `--timeout` (`pytest-timeout`) so a hang produces a **stack dump** identifying the wedged probe rather than a silent stall. Composes with §32 (mock at the helper boundary, not the stdlib), §44 (bound every run; never run a known-hang surface to verify), and §24 (heavy-collaborator boundary mocking).

**When a test "hangs," reach for `pytest --timeout=N` for the stack dump before blaming the environment.** The WMI hang on Python 3.13 / Windows (`_probe_libclang → cdll.LoadLibrary → platform.system() → _wmi_query`) is Windows-wide and not specific to any single addon — if a probe-aggregator test stalls, a timed stack dump is the fastest locus-identifier. 
## 52. Structural-Guard Allowlists Key on Stable Markers, Never `file:line`

A structural guard that maintains exemptions keyed by `"<relpath>:<lineno>"` drifts silently on any shared concurrent-EM branch — an edit in one workstream shifts line numbers in another's files, silently turning an allowlisted call into a false-positive violation. The breakage is invisible until the gate runs, and the gate then mis-attributes it to whoever's session happens to run next. The drift compounds *because* coordinator doctrine puts multiple concurrent EM sessions on one shared daily branch.

**Rule.** Structural-guard allowlists (spawn-site guards, lint exemptions, approved-pattern registries, AST/grep enumerators) MUST key on a **stable marker** — a fully-qualified symbol/function name, or an in-source sentinel comment/decorator the guard greps for in-place — never `file:line`. Line numbers are not identity on a shared branch.

The preferred sentinel-comment shape: `# guard-allow: <rule-id> <rationale>` on the line the guard would otherwise flag, with the guard reading the sentinel in-place. Rationale lives next to the code and travels with it under refactor; concurrent edits cannot drift the keying because the key IS the code-adjacent comment, not a line number. Composes with §5 (regression-net tests land before the refactor that depends on them) — a sentinel-keyed allowlist is itself a small regression net that survives the next refactor for free.

## 51. A New Consumer of a Shared Config Format Must Reuse the Canonical Parser and Run Against the Real Artifact

**A gate/parser that false-passes is worse than no gate — reuse the canonical sibling parser and run it against the REAL shared artifact before trusting green fixtures.**

 A new `bin/check-reverse-drift.sh` passed 41 fixture tests but returned a vacuous "all clean exit 0" against the real machine-local registry — three bugs: unstripped CRLF → installed plugins false `[missing]`; `IFS=$'\t'` whitespace-collapse → empty `propagation_mode` shifted `live_path` into the mode field; mixed-slash Windows `live_path` → `-d` check fails. The coordinator's `check-plugin-drift.py` had already solved all three (tomllib both-key-shapes, `| tr -d '\r'`, `${path//\\//}`, pipe delimiter).

**Rule.** A new consumer of a shared config format (machine-local registry, BOM, manifest, schema) must: **(a)** reuse the canonical parser verbatim rather than hand-roll a regex/tab variant, and **(b)** run once against the REAL artifact before trusting fixtures — fixtures don't reproduce the format's accumulated variform reality (CRLF, both TOML key-shapes, backslash paths). A vacuous all-clear gate is the worst outcome: it ships confidence with zero coverage. Composes with the round-trip-against-reader rule in `implementation-standards-by-domain.md` § Structured-config write primitives.

## 54. Tests Must Mirror Production Substrate Layout AND the Caller's Actual Mode

A path-resolving gate can pass flat scratch-repo tests yet be dead in the real nested layout. A schema-version-bump check invoked with a `--staged` flag returned "OK" on a staged change because its tests put the file at git-root and only exercised a different invocation mode; the real plugin nests several directories deep and the commit hook uses `--staged`.

**Rule.** Mirror production directory nesting in fixtures and test the mode the production caller actually invokes. Use `git rev-parse --show-prefix`, never a manual `${ABS#$GIT_ROOT/}` prefix-strip (breaks on Windows `the checkout root` vs MSYS `/c/`). When a hook or script has multiple invocation modes, the test suite must cover the production mode, not just the convenient one.

## 55. `bash -n` and Static Review Are Blind to Bash Function-Ordering Bugs

An executor defined `_check_venv_state` at L995 but called it from a new branch at L557 (earlier in execution order). `bash -n` passed (syntax is fine), static plan review passed (logic is fine), but the live dry-run hit `_check_venv_state: command not found` → fell through to "stale" → reinstalled every run. Bash binds a function name only after its definition line executes, not at parse time.

**Rule.** For any script edit that adds a caller earlier than a definition, the gate is a real invocation, not a read or a syntax check. `bash -n` is the syntax floor; a real run is the control-flow ceiling. The test for this class of bug is: invoke the script and observe the intended path, not just `bash -n && read`.

## 53. Structural-Grep Guards Need an Integration Counterpart That Actually Invokes the Script

**A grep that asserts "the restore line is still in the source" proves the source contains a string. It does NOT prove the script works. Pair every structural-grep guard on a non-trivial script with an integration harness that drives the script end-to-end against a synthetic sandbox.**

**Rule.** A non-trivial script with multi-leg observable side effects (file writes, git ops, network calls, subprocess invocations) needs an integration harness that:

- builds synthetic upstream/downstream state in `mktemp -d`,
- exports a full env-sandbox (`HOME`, `USERPROFILE`, `XDG_*`, `UV_CACHE_DIR`, `LOCALAPPDATA`, `APPDATA`, `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM` — not just `HOME`, because uv/git/etc default many caches under platform-specific dirs outside `$HOME`),
- drives the script unchanged (no patches, no stubs) under the sandbox,
- asserts observable effects (exit code + log content + filesystem state), not just stdout strings,
- runs in <30s so it joins the fast-test set.

The structural-grep guard is the floor; the integration harness is the ceiling. Both ship together — the grep catches when someone deletes the restore line; the harness catches when the script subtly stops working under a new Python or new uv. Sibling pattern: `bin/tests/test-check-plugin-drift-copy-install.sh` (grep) + `bin/tests/test-refresh-plugin-live-install-integration.sh` (integration).

## 67. Test Isolation Breaks at Process and Module-Global Boundaries

**conftest monkeypatches, autouse fixtures, and `with patch(...)` context managers all silently lose their scope at one of three boundaries — multiprocessing-spawn workers, module-level cache short-circuits, and concurrent `patch()` re-entry.** Each shape produces green tests that pass for the wrong reason: the patch never reached the production code path, or the cached verdict carries leaked state forward, or the second-thread patch installs itself as the "original" restore-target.

**The three boundaries, with the failure mode and the fix:**

- **`multiprocessing.Process` / `Pool` workers (spawn mode).** A Windows-spawned worker is a fresh `python.exe` that re-imports the test module from scratch — `conftest.py` is never executed there, so subprocess-popup patches, env scrubbing, and any other monkeypatch state set at collection time are absent. The worker's own subprocess calls run with default creationflags. **Fix:** the worker function itself must apply the patch (e.g. call `**no_console_creationflags()` explicitly on every `subprocess.run` inside the worker body); never rely on conftest reach. Audit pattern: grep `def .*_worker` / `multiprocessing.Process` and trace into the worker body for unsuppressed subprocess sites. 
- **Module-level verdict caches that probe-once-then-short-circuit.** Patterns like `core.torch_guard._cache`, `host_inventory`, or any `_cache: Optional[bool] = None` that's set on first call and read forever after — the first test that runs under a stub locks the cached verdict for every later test in the session. **Fix:** every probe-once-cache-global must ship with a `conftest.py` autouse fixture that resets the module global between tests, mirroring `_reset_host_inventory_cache`. The cache itself is correct as a production optimization; the test isolation gap is the missing reset hook.

- **Concurrent `with patch("mod.global", ...)` from worker threads.** Two `ThreadPoolExecutor` workers each entering `with patch(...)` on the same module global race: thread B saves the *already-installed* mock from thread A as its "original," and on context exit restores to that mock — leaving the patch live session-wide after both workers finish. **Fix:** patch ONCE in the main thread, wrapping the executor block; never `with patch()` per-worker. Symmetric to §62 (guard the destructive primitive, not the offending test).

Composes with §14 (cumulative-sweep validation surfaces sibling-test pollution) and §10 (mock at the helper boundary, not the stdlib boundary — but even a correctly-placed patch leaks across these three boundaries).

## 68. Goldens Over Third-Party Tool Output: Stamp the Version, Minor-Lock the Dep, Sweep Every Sibling

**A golden-hash net keyed on a third-party parser/formatter's output must stamp the producing tool's version into the golden AND minor-lock the dependency AND on bump regenerate every sibling golden in the same commit.** Floor-only pins (`>=0.20.0`) plus version-less goldens turn routine dependency drift into an indistinguishable-from-logic mystery — the assertion fires weeks after the upstream wheel bump and a stash-bisect is the only way to tell environmental drift from a real regression.

**Concrete failure.** The scope_detector goldens across four languages drifted hash-but-not-count against an installed tree-sitter minor version while pins were floor-only; the goldens recorded no version, so the assertion message couldn't self-classify. A separate bump that *did* rebaseline the scope_detector goldens missed the chunker symbol_id goldens (`test_ts_chunker`, `test_python_chunker`) — byte offsets shifted there too and the chunker reds surfaced weeks later as an unexplained full-suite failure.

**Rule.** For any golden capturing output from a parser/formatter (tree-sitter, prettier, black, rustfmt, any wire-format encoder):

1. **Stamp the producing tool's version set into the golden file** (e.g. a `# tool: tree-sitter==0.25.3` header) and have the assertion message self-classify: *"installed=X.Y.Z, golden=A.B.C — environmental, regenerate or pin"* vs. *"versions match, real regression"*.
2. **Minor-lock the dependency** (`~=X.Y.0` not `>=X.Y`) so a minor bump is a deliberate act paired with golden regeneration in the same commit.
3. **On every version bump, grep EVERY golden/pin keyed on that tool's output** (byte offsets, hashes, formatted text) and regenerate them all in the same commit. Fixing only the net that happened to fail leaves silent debt in the sibling nets — they'll surface as unexplained reds whenever someone re-runs them.

Composes with §19 (golden-snapshot identifier normalization) and §8 (contract change → grep ALL assertions over the contract).
