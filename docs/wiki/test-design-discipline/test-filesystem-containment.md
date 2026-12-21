---
title: Test Filesystem Containment
status: active
kind: doctrine-wiki
---

# Test Filesystem Containment

A fleet pytest session must not leave new entries outside the repo and its scratch. The guard is the pytest plugin `coordinator_core.testing.fs_containment`, shipped through the agent-klabauter engine and registered by repos that adopt it. This page is the contract the plugin and every adopter build against.

**A test never creates anything outside its repo.** A path meant to "not exist" (`fake`, `nonexistent`, `definitely/...`, `tmp`) is rooted under `tmp_path`, never relative to cwd or absolute — the code under test will create it. **A non-test process** that must write outside its repo (a publish round's staging dir) writes one named, bounded entry and removes it on exit, success or failure. The static fleet sweep is `coordinator/bin/fleet-test-write-scan.py`; this guard is its runtime complement. The scanner rates a POSIX-absolute literal (`/repo`, `/fake/root`) that reaches a write sink as high (`drive-root-write`), because on Windows it resolves to the current drive root; predicate- or assert-only uses are not flagged.

## Module

`coordinator_core.testing.fs_containment`. Stdlib plus pytest only; no `coordinator_core` imports, so a repo without `coordinator_core` can load it by file path.

## Mechanism

An autouse per-test fixture snapshots each watched root at depth 1 with `os.listdir` before and after each test. In teardown it fails the test with `pytest.fail(..., pytrace=False)`, naming the test's nodeid and every gained entry. Cost: two `listdir` calls per watched root per test, no recursive walk. It runs in the parent process, so writes by subprocesses that finish inside the test are caught.

Prior art in the engine:

- `coordinator_core/conftest.py` `_no_new_live_session_hub_entries` -- the snapshot-diff shape this generalises.
- `coordinator_core/testing/home_sandbox.py` -- the sanctioned way for a test to touch a home.
- `coordinator_core/testing/state_write_audit.py` -- its negative spec is why there is no standing audit hook.

## Watched roots

| Root | Derivation |
|---|---|
| Real home | `Path.home()` captured once at `pytest_configure`, before any test sandboxes `HOME`/`USERPROFILE` |
| Repo root's parent | `Path(config.rootpath).parent` |

Both are derived at runtime, resolved, and deduplicated by `pathlib` comparison; no path is hardcoded and no string-prefix comparison is used. A root that cannot be listed is skipped with a warning.

Windows: `Path.home()` reads `USERPROFILE` there, not `HOME`. The capture at configure time is what pins the real profile; a later read inside a test that has set either variable would watch the sandbox instead.

## Sanctioned roots

Writes under these never count:

- The repo tree, including its gitignored scratch.
- The fleet Temp subtree, `<gettempdir()>/coordinator/`. The plugin sets pytest's basetemp to `<gettempdir()>/coordinator/<repo>/pytest/`, so `tmp_path` lands there. A write anywhere else in system Temp, `pytest-of-<user>` included, is a containment violation.

"Scratch" is read as the repo's scratch plus pytest's ephemeral basetemp. Forbidding `tmp_path` fleet-wide would rewrite thousands of tests for no gain. Basetemp cleans itself up: a controller-only, trylast `pytest_sessionfinish` deletes the basetemp the plugin minted when the session exits 0 or 5. A failing run keeps its dir with a `.coordinator-kept-failing` marker, newest 3 marked runs per repo. An explicit `--basetemp` is never deleted, and an xdist worker never deletes. `coordinator_core.ops.fleet.pytest_basetemp_sweep` clears `<pid>-<hex>` run dirs whose pid is dead and that carry no marker. A root that is itself sanctioned (for example a home that contains the repo) is not watched for entries that lead into the repo tree.

## Failure semantics

- Bar: a **new depth-1 entry** in a watched root between a test's setup and teardown. Writes deep inside pre-existing directories (for example under `~/.claude`) are out of scope; the live-corpus guards cover that class.
- The failing test is the one whose teardown observed the gain. The message lists nodeid, root, and each gained entry name.
- The guard never deletes outside the basetemp it minted. A new entry in `~` could be the user's.
- Entries that vanish during a test are ignored; only gains fail.

A `.dotnet` left in the run-temp root by a passing run (a PowerShell-spawning test's first-run cache) is an advisory that names the creating test and leaves the exit status alone. Any other leftover still forces rc=1.

## No escape hatch

There is no marker, option, or env var that exempts a test. A test that truly needs the real home writes into a sandbox: `coordinator_core.testing.home_sandbox.sandbox_home` over `tmp_path`.

Do not satisfy the guard by redirecting `HOME` fleet-wide: an autouse HOME fixture is inherited by spawned subprocesses and breaks them (see [Test Environment Discipline](test-environment-discipline.md) section 4), and it moves strays rather than detecting them. Do not install a standing `sys.addaudithook`: PEP 578 hooks cannot be removed, tax every `open()`, and miss subprocess writes.

## Registration

Register through `pytest_plugins` in the root conftest, or `-p` on the command line.

```python
# conftest.py (repo with coordinator_core importable)
pytest_plugins = ["coordinator_core.testing.fs_containment"]
```

Never re-export hook names from conftest (`from ... import pytest_sessionfinish`): a second by-name re-export silently shadows an existing one, and a root conftest may already re-export `pytest_sessionfinish` from `orphan_reaper`.

### File-path load form

A repo without `coordinator_core` resolves the agent-klabauter root and loads the module by file path. This is a first-class registration form, not a fallback.

1. Resolve the root: `machine-local get repos.agent_klabauter` (confirm the key with `machine-local keys | grep '^repos\.'`), or the repo's own engine-root resolver.
2. Load `<root>/coordinator_core/testing/fs_containment.py` with `importlib.util.spec_from_file_location`, register it in `sys.modules` under `coordinator_core.testing.fs_containment`, then register that module object as a plugin from the conftest's `pytest_configure` (`config.pluginmanager.register(module, name=...)`).
3. Root unresolvable or file absent: emit a pytest warning naming the missing guard. Never fail silently; never hard-fail collection for an absent sibling checkout.

The module must stay importable without its package siblings for this form to work.

## Windows per-drive cwd

Windows keeps one cwd per drive. `monkeypatch.chdir(tmp_path)` with `tmp_path` on `C:` moves only `C:`'s cwd, so a drive-relative path on another drive (`D:foo`, which bash produces when it strips the backslash from a `D:` path) still resolves under that drive's cwd, usually inside the repo. A test that exercises a drive- or cwd-relative path builds it on `tmp_path`'s own drive (`f"{tmp_path.drive}{tail}"`), or runs with a basetemp on the repo's drive, outside git. A "nothing escaped" assertion also diffs the repo tree (`git status --porcelain` before and after), because this guard does not watch inside the repo.

## Known limits

- **Writes inside the repo tree are not watched.** The roots are the home and the repo's parent at depth 1; a stray under the repo shows only in `git status` (see Windows per-drive cwd).

- **Peer-process false positives.** Another process on the box (a concurrent session, an editor, an updater) can create a top-level entry in `~` during a test's window; the guard blames the test. If measured to be real, the remedy is a stable-marker ambient allowlist, never a dot-prefix blanket exemption: a test could create a dot-entry in the home directory.
- **xdist attribution.** Under `pytest-xdist` a stray from worker A can surface in worker B's teardown, because both snapshot the same roots. The failure is real; its named nodeid may not be the producer. Rerun the named test alone, or serially, to attribute.
- **Pre-existing strays are invisible.** The guard sees only new entries, so a stray left by an earlier run masks its own producer. List the watched roots before a sweep.
- **Depth 1 only** (see Failure semantics).

## Related

- [Test Environment Discipline](test-environment-discipline.md) -- section 4, HOME-isolation fixtures and subprocesses.
- [Test Design Discipline](../test-design-discipline.md)
