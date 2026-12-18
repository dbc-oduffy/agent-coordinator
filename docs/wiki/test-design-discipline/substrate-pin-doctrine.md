---
title: Substrate-Pin Doctrine
status: active
kind: doctrine-wiki
created: 2026-05-18
provenance:
  - distilled: 2026-11-13
    run_id: 2026-11-13-11h40
---

# Substrate-Pin Doctrine

Both index/source AND version must be locked — index-only or version-only pins fail silently under alternate resolvers.

## Overview

A substrate-pin (the specific version of a dependency AND the registry it came from) needs defense-in-depth. `uv` honors `[tool.uv.sources]`, but a stray `pip install` or sibling tool ignores it and resolves against PyPI's mirror, silently downgrading to a CPU wheel when the project requires CUDA — or substituting a different ABI build. The pin is only as strong as its weakest reachable resolver.

## The Failure Mode

**Observed at project-rag:** six silent torch downgrades from CUDA to CPU wheels in seven days.

`[tool.uv.sources]` pinned torch to the CUDA-12 index. Despite this, torch silently downgraded to PyPI's CPU wheel repeatedly because:

- A `pip install -e .` call (CI helper) bypassed uv-sources entirely.
- A `pip install -U <unrelated>` triggered re-resolution and pulled the CPU wheel.
- A constraints file from a sibling repo lacked the local-version suffix.

Each downgrade silently broke embedding tests — no exception, no loud failure, just CPU-speed runtime where GPU was expected. The fix that finally held: PEP 440 local-version pin (`torch==2.4.0+cu124`). After this change, bare `pip install torch` fails with "no matching distribution" instead of silently substituting.

## The Doctrine

**A substrate pin must specify BOTH index AND version.** Use all applicable layers for substrate-sensitive deps:

### Layer 1 — PEP 440 Local-Version Pin (strongest)

```toml
# pyproject.toml
dependencies = [
    "torch==2.4.0+cu124",
]
```

Makes any resolver that cannot find the exact local-version fail-loud rather than silently substitute. This is the only layer that catches `pip install -U` re-resolution.

### Layer 2 — `[tool.uv.sources]`

```toml
# pyproject.toml
[tool.uv.sources]
torch = { index = "pytorch-cuda" }

[[tool.uv.index]]
name = "pytorch-cuda"
url = "https://download.pytorch.org/whl/cu124"
explicit = true
```

Covers uv-native callers. Fails open against `pip` and sibling tools — necessary but not sufficient.

### Layer 3 — `constraints.txt` with Explicit Index URL

```text
# constraints.txt
--index-url https://download.pytorch.org/whl/cu124
torch==2.4.0+cu124
```

Covers `pip` callers when passed via `pip install -c constraints.txt`. Only effective if the index URL is in the same constraints file — omitting it lets pip use its default resolver and ignore the version's local suffix as unresolvable.

### Layer 4 — Lockfile

```bash
uv lock   # generates uv.lock
```

`uv.lock`, `requirements.lock`, `poetry.lock` — covers reproducible installs. Fails open against `pip install -U` when invoked without the lockfile.

### Defense-in-Depth Pyramid

```
fail-loud for any resolver  →  PEP 440 local-version pin  (==X.Y.Z+local)
default resolver coverage   →  [tool.uv.sources] + constraints.txt
reproducible installs       →  lockfile (uv.lock / poetry.lock)
```

Use ALL three levels for substrate-sensitive deps. No single layer is sufficient.

## Detection

Find substrate pins that lack a local-version suffix (should return empty for substrate-sensitive deps):

```bash
grep -E '^[a-zA-Z_-]+ ?==[0-9]+\.[0-9]+\.[0-9]+ *$' \
    pyproject.toml requirements*.txt constraints*.txt
```

A non-empty result for a CUDA wheel or ABI-sensitive binary dep is a misconfiguration — the pin will fail silently under alternate resolvers.

## Auditing a Suspect Environment

```bash
# Verify which torch variant is actually installed
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
# Expected on CUDA install: 2.4.0+cu124 True
# CPU downgrade signature: 2.4.0 False  (no local-version suffix)

# Confirm the installed wheel's index of origin
pip show torch | grep -i location
uv pip show torch
```

## Scope — When This Applies

This is overkill for ordinary deps. Apply substrate-pin doctrine to:

| Category | Examples | Risk |
|---|---|---|
| CUDA / ROCm wheels | torch, torchvision, cupy | CPU substitute is PyPI default; high probability of silent downgrade |
| ABI-sensitive binaries | numpy, scipy with non-default BLAS | Wrong BLAS backend silently degrades performance or produces wrong results |
| Vendored hashes | Any dep with `--hash=` in constraints | Already pinned by hash; document explicitly if skipping local-version layer |

Do NOT apply to pure-Python deps, optional extras, or dev tools — the overhead exceeds the risk.

## Anti-Patterns

- **Index-only pin** (`[tool.uv.sources]` without local-version): uv-native callers are covered; any `pip` call silently downgrades.
- **Version-only pin** (`torch==2.4.0` without `+cu124`): PyPI resolves to the CPU wheel because local-version suffix is absent.
- **Constraints file without `--index-url`**: `pip install -c constraints.txt torch==2.4.0+cu124` fails with "no matching distribution" against PyPI — the local-version suffix blocks the substitution but the index isn't provided either. Both must appear together.
- **`pip install -U` in CI without lockfile gate**: re-resolution bypasses all source pins; lockfile check should gate this.

## Inspect the substrate before writing the spec
<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-2-030 -->

A spec that names a JSON shape, config key, or resolver behavior must be written after inspecting the real substrate (the actual files, index, or installed artifact), not from memory of how it should look. The same defense-in-depth instinct applies to pins: verify what is installed, not what is declared. Captured as a lesson in `state/lessons.md` from the Codex reviewer opt-in work.

## Prose-substrate emission gaps
<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-12-017 -->

Downstream consumers of the fleet's prose substrate (frontmatter, lessons, review trails) only see what emitters write. A 2026-07 Example-Studio store survey found three gaps:

1. `week-changelog` files carry zero frontmatter fleet-wide, the highest-leverage fix and a doctrine-repo template change.
2. UE lessons are under-emitted.
3. One game repo had 41 decisions with zero lessons and no review trail.

Absence of a field in a consumer is first an emitter gap, not a consumer bug.

## Related

- → `docs/wiki/doctrine-authoring/implementation-standards-by-domain.md` § Python
- → project-rag wiki: `cpu-torch-install-trap.md` (site-specific install history)

<!-- Sections 137-178, Field rules and Tiers below were relocated from test-design-discipline.md (formerly lines 1601-2075); section numbers are the parent page's. -->

## 137. A Test Asserting Only That a Producer Accumulated Something Cannot See a Missing Branch

A test can prove a change was made and still go green for the bug's whole life, because it asserts
about **the change** — a thing was generated, a clause was added — and never about the **resulting
behaviour**: what the corpus now contains, what the message now says. One instance proved a
doctrine-surface generator deterministic and round-tripping against a *synthesized fixture*; every
assertion was about the generator, none read the committed corpus, so a committed index could drift
arbitrarily far from the body files beside it with the whole suite green — six tripwires were on
disk and absent from the index agents read. A second instance: an advisory that *appends* a
checkpoint clause to existing text was tested only for the appended clause being **present**, so it
stayed green through the entire life of a defect where the pre-existing recommendation it was
appending to was never removed, and the message urged two contradictory things at once.

**The trap lives wherever a code path builds text incrementally rather than choosing between
texts** — any producer that *accumulates* rather than *selects*: a generated index that gains rows,
an advisory that gains clauses, a payload that gains keys. The addition is visible to the test and
the stale remainder is not. Message composition is exactly where "assert the clause is present"
feels sufficient and isn't, because nothing about appending prompts you to ask what you appended it
to. This is worse than no test: absent coverage invites someone to check by hand; present-and-green
coverage is a standing claim that checking is unnecessary, so the defect survives exactly as long as
anyone trusts the suite — indefinitely, because trusting it is what the suite is for.

**Rule.** For any accumulating producer, assert absence in one direction and presence in the other —
a single-direction test returns the same verdict for a working branch and a missing one, which is
precisely why it stays green through the bug's whole life. For a generator, read the real committed
output, not a synthesized fixture — a fixture-based suite can stay green over an unindexed entry for
weeks that a same-day read of the live corpus catches on its first run. Sweep other producers by the
same shape — anything that composes a message from conditions, or a cache/index that only ever
grows — and check whether their suites assert presence alone.

## 138. An Enumerated Test Registry Is Blind by Construction — Pair It With a Coverage-of-the-Coverage Gate

A fast-tier or full-tier registry that names tests by an explicit list (module basenames, `(path,
runner)` pairs, a hardcoded suite manifest) can only ever be wrong in the direction of the list —
it has no way to notice a test-shaped file that was never added to it, because absence from an
enumerated list produces no signal at all. The registry's own "registered path still exists" check
(§108) catches a stale entry pointing at a deleted file; it does nothing for the mirror-image
failure, a new or surviving test file that nothing enumerates. This same gap surfaced twice, two
days apart, on the identical mechanism — the second occurrence with no intervening fix is itself
evidence that naming the registry's stale-entry check once is not enough to close it.

**Rule.** An enumerated registry needs a second, independent gate that walks the actual test tree
(glob, not the registry's own list) and asserts every test-shaped file is named by one tier or the
other — the "coverage of the coverage" check. A registry that only validates its own entries can be
100% internally consistent and still blind to everything it never learned about. Pair enumeration
with this gate at registration time, not as an afterthought once a real omission is found in
production.

Composes with §108 (deletion and porting are two-surface operations against the same registries) —
this is the complementary direction: additions the registry never learned about, not deletions it
failed to drop.

## 139. A Retirement Can Silently Repoint a Git-Forensic Test at the Wrong Commit

A test can depend on its subject via git history, invisibly to any grep for sourcing. Deleting a
file adds a SECOND commit matching any `git log -S<symbol>` pickaxe search — the introduction
commit and the deletion commit both touch the symbol. Because `git log` is newest-first, an
unordered first-match silently flips from the INTRODUCTION commit (what the test meant to pin) to
the DELETION commit (an unrelated fact) — and the test stays green throughout, asserting the wrong
thing.

**Rule.** Any test that resolves a commit via `git log -S`/`-G` pickaxe search must pin ordering
explicitly — `--reverse` plus capture-then-slice — rather than a `head -1` pipe over default
newest-first output. A retirement (deleting or moving the pinned subject) is exactly the event that
introduces the second match, so treat any deletion of a git-forensically-tested symbol as a trigger
to re-verify the pickaxe test still resolves the commit it was written to resolve.

## 140. A Wiring Test Must Exercise Resolution, Not Grep the Source For It

A test asserting that a require/import string APPEARS in source is a textual-presence tautology —
the same shape §108 retires at test-suite-retirement time, one level up, here caught live rather
than at deletion. Such a test stays green over a genuinely broken wire, because a string match
proves nothing about whether the resolution it names actually succeeds. A dead `require(...)` call
sat unexercised for weeks under exactly this test shape.

**Rule.** Exercise the require/import and assert the exported symbol is callable — or better, assert
the end-to-end side effect the wiring exists to produce. Corollary: a bare `catch`/`except` around a
best-effort require must distinguish "module absent by design" from "wrong path or broken export,"
and emit a diagnostic for the latter — a silent catch turns the one signal that would have caught
this into nothing. Composes with §20/§21 (a swappable-sink shape test must be paired with a wire-up
integration test) and §108 (a test whose entire assertion is that a construct exists earns no
survival at retirement).

## 141. Module-Pinned Tests Do Not Travel With Re-Implemented Logic, and a Parity Harness Frozen Before a Late Fix Is Blind to It

A regression test can be correctly written, pass, and still fail to prevent the regression it was
written for — if the logic it exercises is later re-implemented under a new module or function name
rather than edited in place. The original test keeps asserting against the ORIGINAL module, which
still behaves correctly; it says nothing about the replacement, so a re-port can silently revert the
exact decision the test was written to pin, and CI stays green throughout. Concrete instance: a
commit fixed a ceremony gate to be advisory-only on a concurrent-EM shared branch and added a test
pinning that behavior in the original module. Ten days later a separate commit re-implemented the
same gate as a native port in a NEW module, this time BLOCKING on the identical condition, with no
test asserting the advisory-only behavior in the new module and no citation of the fix it silently
reverted — and a sibling session hit the exact incident a second time via the new code path.

**The companion failure: a parity harness reconstructed from a frozen oracle only covers what that
oracle asserted AT FREEZE TIME.** When a parity suite is built by reconstructing a deleted or frozen
oracle's golden assertions, any fix landed on the porting source AFTER the oracle was frozen but
BEFORE the reconstruction executes falls in a blind interval the mechanism has no way to know about,
by construction, not by oversight. In the same incident chain, a Python-only fix to the gate's
blocking behavior landed on the source module AFTER the bash oracle it was later ported from had
already been frozen as a behavior reference — so the fix was never part of the golden set the parity
harness reconstructs, and the harness passing gave false confidence that class of regression was
covered.

**Rule.** A porting or re-implementation checklist must ask "what does the SOURCE module's test suite
assert" as a first-class input, not just "what does the source module's code do" — a behavior-only
port is precisely the shape where this gap opens, because it deliberately does not carry the old
module's tests forward with it. When a parity harness is built by reconstructing a frozen artifact's
assertions, explicitly diff the porting source's OWN fix/commit history for anything landed after the
freeze date and before port time — those fixes are structurally invisible to the reconstruction and
must be added as new assertions, never assumed covered. Composes with §56 (source-migrate without
test-migrate leaves an import wall) and §64 (source-location-assertion tests are a distinct
regression class from deleted-path failures) — both are shapes of "the old test doesn't know the
subject moved," this is the shape where it doesn't know the subject was rebuilt.

## 142. A Test That Asserts a Field Exists Cannot See That It Holds the Wrong Shape

Presence assertions are the weakest form of coverage and are systematically blind to format,
encoding, and truncation divergence. A repair verb shipped with 13 passing tests and a format
defect: it stored a caller-supplied sha verbatim instead of truncating to the field's 8-char
contract, because none of its 13 tests asserted the stored value's LENGTH — only that the field was
present. This is the identical shape to any `assert "field:" in content` substring-only assertion —
the pattern that let a 40-vs-8-char divergence go undetected long enough to mis-stamp roughly 30% of
a corpus the repair verb was built to fix.

**A length check alone is also insufficient.** Eight characters of the WRONG commit passes a length
check exactly as easily as eight characters of the right one — repairing this exact defect required
verifying both the stored value's length AND that `git rev-parse <stored>` resolved to the intended
full sha, not either check alone.

**Rule.** When writing a test for a field with a format contract, assert the shape (length, encoding,
pattern) explicitly — and when the field is a reference into another system (a sha, an id, a path),
assert it RESOLVES to the intended target, not merely that it is well-formed. A presence-only or
shape-only assertion is a lesser standard almost indistinguishable from no test at all.

## 143. A `tmp_path` Fixture Only Ever Builds Absolute Paths, So the Input Form Callers Actually Type Goes Untested

A test fixture that constructs inputs in one canonical form cannot see the input forms real callers
use. pytest's `tmp_path` yields absolute, fully-resolved paths — so a suite built on it exercises
exactly one shape of the input space, no matter how many cases it enumerates. This bites hardest on
code that normalizes or resolves its input before acting — guards, validators, path handlers, URL
parsers, anything with an expansion or canonicalization step — because the normalization is
precisely what the fixture has already done for you, so the tests enter downstream of the step most
likely to be wrong. The tell is a verification claim that outruns its fixture: "verified end to end"
asserted on a suite whose inputs were all machine-constructed.

**Concrete failure.** A destructive-`rm` guard shipped with 11 green regression tests and an explicit
end-to-end verification claim, while `rm -rf ~/.claude` — the literal command that had destroyed a
live install — was still ALLOWED through the real hook. Every test built its target via `tmp_path`,
which yields only absolute paths, so the guard's target loop was never exercised with a
home-relative token; `os.path.exists("~/.claude")` is `False`, and the loop skipped before any guard
leg ran.

**Rule.** For any function taking user- or agent-authored input, pin at least one case per input
SPELLING, not just per behavior — for paths that means a raw tilde, a shell variable, a relative
segment, and a trailing slash, expressed as literal strings rather than fixture output. Reproduce
through the real entrypoint (the actual hook payload, the actual CLI argv) at least once, because
that is the only path that carries the input in the form a caller supplies it. When a test suite and
a real invocation disagree, the fixture is the first suspect.

## 144. A Green Suite Proves the Fixture, Not the Caller — Assert the Shape the Real Caller Supplies

A test suite goes green over a production path that cannot work whenever the test asserts against a
fixture shape the real caller never supplies. Four instances in one session shared it: a hook op
joined its state dir onto a `repo_root` that the IPC layer supplies as the `.git` dir, while eleven
tests handed it a worktree-root-shaped `tmp_path`; an executor called a private commit helper
directly, so a compare-and-swap guard living one level up never fired on the new path and no test
asserted it fires FOR THAT BRANCH; a red test's stray final assertion referenced out-of-scope names
and passed only because an earlier `TypeError` short-circuited before reaching it. The one caught in
seconds was the one whose test asserted the operator-visible string the caller actually reads.

**Rule.** For seam-crossing code (a dispatch seam, a hook payload, CLI argv, an IPC boundary), at
least one test must construct its input the way the real caller does, and a guard that must fire on
a specific branch must be asserted firing ON THAT BRANCH, not merely existing. Distinct from §33
(fixture substitutes the implementation) and §63 (fixture mismatches layout or caller mode): here the
wiring and the mode are both right and the payload SHAPE is the author guessing the caller.

## 145. Hoisting a Call Out of a Per-Item Loop Deletes the Loop's Implicit Empty-Collection Guard

A per-peer scoring call made inside a `for target_items in items` loop was hoisted to one batched
call above the loop — correct, and verified live. What it silently removed was the guard nobody
wrote down: a `for` body does not execute when the collection is empty, so the old shape never
called the scoring function on the reconcile-only path (`items=[]`, `config=None`). Hoisted, it
always calls it — and the callee dereferenced `config.targets` eagerly, so the only
operator-reachable path gained a new `AttributeError`. The new tests added for the hoist passed a
real config object, never the `None` the CLI actually sends, so they could not have caught it.

**Rule.** When moving a call out of a loop, the empty-input case is a NEW code path that did not
exist before, and it must be tested with the production arguments — including whatever falsy or
`None` value the real caller sends on the path that previously short-circuited via the empty loop.

## 146. Type-Unsound Test Code Passes at Runtime and Hides a Permanently-Dead Field

Type-unsound constructs in test code pass pytest while hiding defects a type checker would catch
instantly. Observed shapes in one session: `getattr(obj, "field", None)` reaching a field absent
from a FROZEN dataclass — returns `None` unconditionally, forever, so the feature was inert and no
test could catch it; `SimpleNamespace` standing in for the typed object under test, accepting
whatever attributes the test happens to set regardless of the real class's shape; and chained
subscripts through `Optional` at two levels (`envelope.payload.extra_metadata` where both are
`Optional`), silently tolerating a `None` at either hop. Every one passed pytest.

**Rule.** Test fixtures for typed objects should construct the real typed class, not a
`SimpleNamespace` stand-in, and a `getattr(..., default)` against a frozen/typed object is a smell —
if the attribute is real, access it directly and let `AttributeError` surface a genuinely-missing
field instead of silently defaulting. Run a type checker over test code, not just production code,
where the project has one; it catches exactly this class of dead-field defect that pytest's dynamic
typing lets through clean.

## 147. A Test Can Pass Without Ever Exercising the Guard It Names — Mutation-Check the Guard, Don't Read the Test

Four separate tests in one session named a guard, passed, and proved nothing about it. (a) A
missing-credentials test asserted `excinfo.value is not None` — true of every exception ever raised,
so the arm it named was never distinguished from any other failure. (b) An absent-dependency test
asserted the `ImportError` path, and flipped verdict the moment the package was actually installed in
the interpreter — it had been testing the environment, not the guard. (c) An expired-auth test
constructed a transport error carrying a `provider_code`, a shape only one of the client's three call
paths actually produces; the other two wrap in a blanket `except Exception ... from e` that sets no
code, so the guard was green while a session expiring mid-run told the operator to check something
unrelated instead of the actual remedy. (d) Four loud-path `TypeError` guards were covered by a
single test that passed via Python's own "argument of type X is not iterable" — all four guards
could have been deleted with the suite still green. In every case the test's name, docstring, and
assertion all referred to the guard; only the mechanism did not.

**Rule.** Don't trust a test's name or docstring as evidence the guard fires — mutation-check it:
comment out or invert the guard under test and confirm the test goes red for that reason. A test that
stays green with the guard deleted was never testing the guard.

## 148. A Test That Keeps Breaking for Boring Reasons Wants Strengthening, Not Retuning

When a test keeps failing for boring reasons, the reflex is to update the number it asserts. That is
the wrong move, and it is how a control quietly becomes a rubber stamp: each update teaches you the
failure is noise, and the version that finally catches something real gets its number bumped too, by
a tired person at the end of a long change.

The right move is to ask what the test was *for*, and rewrite it as an invariant that cannot break
for the boring reason. A literal count breaks whenever the corpus grows. An invariant over a
predicate — every landed record satisfies the rule the manifest claims — does not, and it fails only
when something is genuinely wrong.

**Worked example.** A census test asserted a hardcoded count and broke on three routine pulls. It was
rewritten into an invariant to stop the noise. Hours later a retention predicate changed under
records that had ALREADY landed, and the invariant caught it — a class of defect no reading pass had
found and that the count version could never have detected, because the count was still right. That
was a property of the shape chosen, not foresight about what it would catch.

**Rule.** "This test keeps breaking for boring reasons" is a signal to strengthen it, not to retune
it. The strengthened version costs one rewrite and buys a detector for defects nobody predicted. The
retuned version costs nothing today and quietly stops being a control. Related to §55 (fossilized
count assertions hide drift): a test whose number you keep updating is on its way to becoming exactly
that — present, passing, and unable to fail for the reason it exists.

## 149. A Deselected Tier Is an Untested Subsystem

A default tier that deselects `-m slow` (or any host-gated marker) can hide an entire broken
subsystem: nothing it owns ever runs, and the default run stays green. Every marker the default
tier deselects needs a named gate that runs it explicitly — the acceptance gate for the work that
touches it, and a scheduled lane otherwise. A marker with no lane that selects it is a deletion
with extra steps.

## 150. An Injectable Seam Leaves the Real Default Untested

Injecting a reader/clock/filesystem seam makes the logic testable and leaves the *default*
implementation — the one production runs — out of every test. A stdlib call that does not exist
on the floor interpreter (`Path.is_dir(follow_symlinks=)` is 3.13+) ships green that way. Keep one
smoke test that runs the default seam, on the floor interpreter.

## 151. Resolver Tests Need the Override-Unset Case

A resolver with an override (env var, flag, config key) and a computed default needs a test with
the override **unset**. Fixtures that always set the override exercise only the passthrough; the
computed default — the path every fresh machine takes — never runs.

## 152. Run Each Acceptance Test in Isolation Once

The full suite can pass on state another test left behind. Run each acceptance test alone (`pytest
path::test`, `vitest -t`) at least once — that is how an oracle runs it. Give each test its own
store (a per-test `:memory:` DB, a fresh `tmp_path`) rather than relying on run order.

## 153. A Move-Not-Rewrite Regression Test Must Call the Moved Symbol

When a function is moved verbatim, "tests still green" proves only that *some* test passed. Grep
which test reaches the moved symbol through the real import/source chain; a same-named adapter or
sibling that the test actually calls proves nothing about the move.

## 154. A New Cache Layer Joins the Isolation Fixture

Adding a cache in front of an existing one means the test-isolation fixture must reset **both**.
Resetting only the original layer leaks state between tests through the new one, and the leak
shows up as order-dependent failures far from the change.

## 155. Closing a Test-Execution Orphan Surfaces Old Reds

Wiring a never-run test leg (a shell-test discovery leg, an orphaned suite) into a gate runs those
tests for the first time, and some will be red for reasons unrelated to the current work. Run the
new leg during execution, not at close; fix-locus-discriminate each red; fix or skip-guard it in
the same workstream rather than leaving the gate red.

## 156. Retiring a Shell-Consumed Flag Needs a File-Contract Test

When an env var or CLI flag consumed by shell scripts is retired, `bash -n` and Python unit tests
cannot see a later reconcile that re-introduces it. Add a grep-based test over the shell consumers
asserting the dead name is absent.

## 157. Full-Corpus Emitters Disable the Interactive Default Limit

A query helper with an interactive default cap (e.g. 50 records) silently truncates a full-corpus
emitter once the corpus outgrows the cap — dormant until growth. Every source query in an emitter
that claims the whole corpus passes the explicit no-limit option, and a test seeds more rows than
the default cap.

## 158. Never Round-Trip CR Through a Text-Mode Pipe

`subprocess.run(..., text=True)` applies universal-newline translation, so CR-bearing output is
rewritten before the test sees it. Assert on a CR-free proxy (byte length, a sentinel), or capture
bytes.

## 159. Validate an External-Store Parser Against a Real Instance

Code that parses an external or opaque store (a mail database, OS metadata, an export format)
needs one pass against a real instance, checked against an independent oracle. A unit, epoch, or
encoding assumption is self-consistent with every fixture built from it.

## 160. Two Renderings of One Order Call One Function

When a human-readable list and a machine-consumed index render the same ordering, both call one
ordering function, and a test asserts the two outputs agree. Two implementations drift silently.

## 161. Gate on Executability, Not Presence

A tool that is installed but broken (`--version` works, real commands crash) turns
`shutil.which()`-gated tests into run-to-run flakes. Gate on a cached `<tool>_usable()` probe that
runs a trivial real operation and returns False on any failure, kept in a shared test helper.

## 162. Fix the Production Shape, Not the Test Payload

When a test trips an external constraint (query grammar, API arity), fix production to emit the
accepted shape and assert through the production function with consumer-shaped input. Rebuilding
the expected payload by hand in the test masks the production defect.

## 163. Run Config-Driven Scrubbers Over the Real Config

A mapping/redaction mechanism test proves the mechanism, not the operator's mapping: case and
enumeration gaps in the real config survive it. Any scrub that backs a data-boundary guarantee gets
a close-out pass that runs the real config over real artifacts.

## 164. A HEAD-Diff Verification Goes Vacuous When Its Own Commit Lands

A "bytes preserved" test that diffs against `HEAD` becomes new-versus-new the moment the conversion
commit lands. Pin the pre-conversion sha as a constant, and run the check before committing.

## 165. Contract-Change Reds Are Reconciled, Not Fixed

When a chunk deliberately changes a contract, tests encoding the old contract go red as expected.
For each, ask whether the assertion describes the behavior that was deliberately changed: if so,
rewrite it to the new contract (ideally as a regression net for it); if not, it is a real
regression.

## 166. A Live-Corpus Golden Cannot See Dropped Rules

A golden built from today's valid corpus stays green when a validator rewrite drops a rule (it gets
greener) and when a migration rejects edge cases the corpus happens not to contain. Gate a validator
change on three things: golden preserved, a negative corpus still rejected, unit tests green.

## 167. Red at Done-Time: Diff Against the Session-Start Baseline

When the gate is red at the end of a session, re-run the same selection at the pristine
session-start commit. A failure present at both is pre-existing — record it, with its baseline; a
failure that passes at baseline and fails at HEAD is yours. A subagent's "pre-existing, not mine" is
hypothesis until this check runs (swap the pre-change file in with `git show <sha>^:<file>`).

## 168. A Test Found Red Incidentally Is Not Automatically the Oracle

For a red test the current work does not own, neither the test nor the code is presumed right.
Read the contract at the last green commit (`git show <sha>:<file>`) and find the commit that
introduced the conflict (`git log -S<token> -- <file>`); the documented intent of each side decides
which one is stale.

## 169. A Net Whose Cases All Clamp Does Not Discriminate

If every case in a regression net drives the system into the same floor or ceiling, a reverted
implementation passes it. Add cases where the varied input actually determines the return value.

## 170. Guard the Rename in a Swap, and Test the Failure

(See also implementation-standards-by-domain.md on atomic swaps.) Every delete-then-rename swap gets
a regression test that forces the rename to fail and asserts the build-aside copy survives and the
failure is reported.

## 171. A Graceful-Skip Gate Must Re-Arm Itself

A drift or freshness gate that skips while an upstream dependency is unpublished must still probe
the live source on the skip path, and emit a distinct loud signal when the dependency appears. A
cached "absent" result makes the gate permanently silent.

## 172. A Machine-Consumed Command's stdout Holds Only the Value

A command consumed as `var=$(cmd)` writes exactly the machine value to stdout; summaries and
progress go to stderr. Tests that read the command's output file miss stdout pollution — assert
stdout purity on the capture path.

## 173. A Regression Net That Goes Red on Your Own Diff Is a Stop Signal

A net that flips red within the session that changed its subject is investigated before shipping,
never waved as flaky. The failure it guards against is the one about to ship.

## 174. A Strangler's Parity Oracle Is the Original Tool

When an op reimplements an existing tool, prove parity by running both over a shared adversarial
fixture set and diffing. An executor's "full parity" claim is not evidence. When a caller in one
language is armed onto a transport implemented in another, keep one parity test that drives both
implementations, or the hand-ported failure ladder drifts.

## 175. Retiring a Transport Retires Its Contract Tests First

Contract tests for a retired daemon or socket transport hang rather than fail once the entrypoint is
a stub — they block on readiness polls. Delete those tests, then their orphaned fixtures, as part of
the retirement.

## 176. An End-to-End Acceptance Test Drives the Production Entry Point

An acceptance test labelled end-to-end calls the entry point production calls, in its default form,
after the real build step that produces its input. A test that hand-builds that input and calls an
inner stage directly proves the stage, not the requirement.

**Concrete failure:** in experiments-1d runs r40 and r1 the "e2e" test built the graph DB by hand
and called the edge extractor directly, skipping the real reindex. Every reviewer passed it. The
production path (default call after a real reindex) was never exercised, and the requirement it
named was unmet.

**Rule:** the executor writes the acceptance test through the production entry point; the reviewer
names a test that substitutes a fixture for that path as not meeting the requirement. A fixture
may feed a unit test of the stage (see § 1, § 20); it never stands in for the e2e. Tripwire:
`coordinator-tripwires/a-fixture-substituted-for-the-production-entry-is-not-an-e2e-test.md`.

## 177. An Acceptance Criterion Must Be Dischargeable by Your Own Work

Ask of each acceptance criterion: can this team discharge it by working, or does it need an external actor (a third party's data changing, another team's release) to act? A criterion in the second class is malformed. Rewrite it to assert the property your software guarantees, not an observable state of the world. Check criteria against each other, not only against the design: a guard-style AC ("an unchanged upstream writes exactly one snapshot") and a volume-style AC ("the store holds two or more snapshots") over one surface contradict unless the world moves between pulls.

**Concrete failure:** a snapshot-retention plan carried both ACs above. Completion hinged on a competitor's data changing, and the contradiction passed eng-director review, two pre-flight sidecars and the PM gate because each AC read as correct alone.

**Rule:** state the criteria as "a real invocation lands a conforming artifact" and "a changed upstream appends while preserving history"; both are testable today. When a criterion will not close, before reporting it "blocked", ask what the blocked framing lets you avoid verifying. Here every dedup test covered the no-op branch and none covered the append branch, the one that makes the artifact a time-series. Three tests for it took minutes and passed first try: the code was right, the confidence was unearned. Composes with § 176.

## 178. An Acceptance Criterion That Tests a Proxy Fails in Both Directions

An AC whose check and named property have come apart rejects correct code and accepts wrong code at once, and neither failure is visible from inside the AC: each reads as satisfied.

**Concrete failure:** one plan, two ACs by one author. AC1 required a stdlib-only generator, checked by `grep -E "google|boto|requests|gcloud|firebase" <file>` returning no hits. Grep matches prose as well as code: the executor's docstring said no cloud CLI may be invoked, the word "gcloud" tripped the file's own gate, and the executor reworded the docstring to pass. The AC penalised documenting the constraint it existed to enforce; the property was import purity, the proxy was token absence. AC5 required `schema_versions_present` in "ascending order", a word a lexicographic sort satisfies. The code sorted lexicographically, so with the live series at 3.9.0 the next bump, 3.10.0, would sort ahead of 3.4.0, in the field meant to make schema drift legible to a sibling differ. Only a reviewer caught it; "ascending" was true of the broken behaviour.

**Rule:** write the AC as the PROPERTY, then ask two questions. What would make the check pass while the property is false? What would make the property hold while the check fails? An answer to either means the check is a proxy. Scope a token-grep to the construct that carries the property (`^\s*(import|from)\s` for imports, not the whole file). Never let an ordering word ("ascending", "sorted", "latest") stand in for a comparator: state the comparator and pin an example the wrong one gets wrong (`3.4.0 < 3.9.0 < 3.10.0`). A criterion that punishes documenting its own constraint is the loudest signal that you tested the proxy. Composes with § 2 (the same prose-versus-code hazard seen from a test's own source) and § 177 (ACs whose discharge depends on an external actor).

## Field rules

- **A regression net proves itself fail-pre, not only pass-post.** Run the new test against the pre-fix file (`git show <fix>~1:<path>` into place, run, confirm red, restore); a test that is green both ways guards nothing.
- **The authoritative green is the full suite.** Per-cluster runs are necessary, not sufficient: cross-file contract lints live in other clusters and only the full pass sees them.
- **A platform-conditional fallback chain needs a test that forces each branch** — make the primary raise its real error (e.g. `FileNotFoundError` for an absent `ss`) — or a live run on the target platform. Mocked happy-path tests never reach the fallback.
- **Mock a boundary's output, not a copy of the code that builds the request.** A fake that reimplements the SUT's own construction (URL templates, payload shape) reproduces its bugs and cannot catch them.
- **Exactly one sentinel test pins the current schema version; every feature test asserts a floor** at the version its feature shipped in. Exact-equality pins scattered across files all go red on every bump.
- **Confirm a negative-test decoy has the property under test before trusting the negative.** `bash -c 'sleep N # pattern'` execs bare `sleep`, voiding the pattern.
- **A guard's walk scope follows the import edge it protects.** Extend the walk in the same slice that widens the blast radius, and prove the extension with a revert-verified bite test.
- **A behaviour-preserving delegation pins a golden value from the pre-move implementation.** Property tests (determinism, invariance) pass while the digest changes.
- **Tests of gitignore behaviour build a throwaway repo in `tmp_path` and assert both polarities.** `git check-ignore` does not report tracked files, so a checked-in fixture cannot be both.
- **A test writes only under `tmp_path` or the sandbox helper; a test that leaves a new entry outside the repo and its scratch fails.** Contract: `coordinator/docs/wiki/test-design-discipline/test-filesystem-containment.md`.
- **A guard, net, or gate is not accepted until it has gone red.** Plant a synthetic instance on the least-covered axis (or stub the guard), confirm the failure, restore, and record the red output.
- **A zero-latency test double cannot express an intermediate-state guarantee.** Delay the double and assert the in-between.
- **Guard and hook suites cover the wire path,** not only `check()` directly; at least one test goes through the dispatcher.
- **Show an assertion can still fail before reading green as behaviour-preserving.** Print the comparison set's cardinality — zero is a defect report — and probe the primitive directly.
- **A test of timeout or slice-cap logic must make the real read path wait longer than the cap.** A fake server that always answers within the per-line slice never exercises the cap, so the test goes green while the cap is broken; keep one fake silent past the slice and assert the cap fires.

## Tiers

- **Ceremony tier:** the `ceremony_test_cmds` trees (`coordinator.local.md`) run at ceremony gates, never in the fast or full tier; ~258 s; grant-gated, no standing exemption (`tier-u-grant-cli check`); each `known_red_count` is shrink-only.
- **The executable test-runner surface lives in the engine repo, not here.**
- **`.test.js` files under `coordinator/tests/` are not in `fast_test_cmd`** — pytest doesn't collect `.js`; they run at ceremony gates.
