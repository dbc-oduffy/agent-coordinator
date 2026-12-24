---
title: Test-driven development
created: 2026-05-06
type: doctrine
related:
  - global-doctrine/CLAUDE.md § Implementation Standards — Extensions
  - docs/wiki/test-design-discipline.md
  - docs/wiki/em-operating-model/verification-before-completion.md
---

# Test-Driven Development

## Overview

Write the test first. Watch it fail. Write minimal code to pass.

**Core principle:** If you didn't watch the test fail, you don't know if it tests the right thing.

**The substance matters more than the ritual.** Watching the test fail, writing the minimal code to pass — those are what produce the design pressure. A test that "happens to be first" but wasn't watched fail isn't doing TDD's work.

## Two loops: inner red-green, outer plan review

Test-driven development at this project runs at two altitudes:

- **Inner loop (this wiki, rest of the document):** per-function red-green-refactor. The executor writes the failing test, watches it fail, writes minimal code to pass, refactors. Production code follows a failing test.
- **Outer loop — plan review:** the plan declares its acceptance criteria; the Staff Engineer (or any named reviewer) reads the AC section as part of plan review, applying a test-scrutiny lens to assess whether the stated criteria are specific and testable. There is no automated enforcement at the merge boundary — the outer loop is a design-time lens, not a runtime gate.

The two loops reinforce each other: clean inner-loop work produces the evidence the reviewer examines at the outer loop. Any inner-loop discipline lost to sunk-cost rationalization (a skipped test, a weakened assertion) will surface at `/workstream-complete` — `code-reviewer` runs on the diff and flags weak tests, dead code, and missing coverage before the work lands. **Test-first applies at both altitudes** — acceptance criteria are specified before implementation at the outer loop, and individual tests are written before their code at the inner loop.

## When to Use

**Always:** new features, bug fixes, refactoring, behavior changes.

**Exceptions (ask the PM):** throwaway prototypes, generated code, configuration files.

If "skip TDD just this once" is the line in your head, that's a signal worth listening to — it's the sunk-cost or shortcut instinct making its case. The TDD path is usually faster than debugging from the testing-after artifact later; let the test lead and the design pressure stays where it pays off.

## The Iron Law

> The shorthand stays "Iron Law" because the substance is iron-clad — production code follows a failing test. The framing below leads with the better path rather than an imperative; `code-reviewer` on the diff at `/workstream-complete` and `/handoff` is the structural backstop — it flags weak tests, dead code, and missing coverage before the diff lands.

**Production code follows a failing test.** That's the practice. Watching the test fail first is what proves it tests the right thing — and writing the test first against an empty implementation is what gives you the *design pressure* (the test as the first consumer of the API) that's the actual point of TDD.

**Sunk-cost is the real moment of choice — and the warning is preserved by design.** If you've already written code before the test, you have a genuine incentive to keep it: hours feel spent, the shape looks plausible, the reference is right there. That's exactly the moment when re-deriving from a test is the cleanest path:

- Code adapted from a pre-written reference is testing-after wearing testing-first's coat. The reference primes you toward the implementation you already wrote, not the design the test would have asked for.
- Re-derivation usually takes less time than expected — the hours stayed in your head; the typing is the small part.
- The design pressure (the test as the first consumer) is what you came here for. You only get it against an empty implementation.

The cleanest path is: close the reference, write the failing test against nothing, watch it fail, write minimal code to pass. The structural backstop for any inner-loop discipline lost here is `code-reviewer` on the diff at `/workstream-complete` and `/handoff` — skipped or weakened tests surface at that review before the work is declared done.

## Red-Green-Refactor

```dot
digraph tdd_cycle {
    rankdir=LR;
    red [label="RED\nWrite failing test", shape=box, style=filled, fillcolor="#ffcccc"];
    verify_red [label="Verify fails\ncorrectly", shape=diamond];
    green [label="GREEN\nMinimal code", shape=box, style=filled, fillcolor="#ccffcc"];
    verify_green [label="Verify passes", shape=diamond];
    refactor [label="REFACTOR\nClean up", shape=box, style=filled, fillcolor="#ccccff"];

    red -> verify_red -> green [label="yes"];
    verify_red -> red [label="wrong\nfailure"];
    green -> verify_green -> refactor [label="yes"];
    verify_green -> green [label="no"];
    refactor -> verify_green [label="stay\ngreen"];
}
```

### RED — Write Failing Test

One minimal test, one behavior, clear name, real code (no mocks unless unavoidable).

<Good>

```typescript
test('retries failed operations 3 times', async () => {
  let attempts = 0;
  const operation = () => {
    attempts++;
    if (attempts < 3) throw new Error('fail');
    return 'success';
  };
  const result = await retryOperation(operation);
  expect(result).toBe('success');
  expect(attempts).toBe(3);
});
```

</Good>

<Bad>

```typescript
test('retry works', async () => {
  const mock = jest.fn().mockRejectedValueOnce(...).mockResolvedValueOnce('success');
  await retryOperation(mock);
  expect(mock).toHaveBeenCalledTimes(3);
});
// Vague name, tests mock not code
```

</Bad>

### Verify RED — Watch It Fail (MANDATORY)

```bash
npm test path/to/test.test.ts
```

Confirm: test fails (not errors), failure message expected, fails because feature missing (not typos). Test passes? You're testing existing behavior — fix the test. Test errors? Fix the error and re-run until it fails correctly.

**A still-red test after the plan's stated fix is evidence the plan under-scoped, not a test to weaken.** Land the failing case in its own commit before applying the plan's specified fix, and treat the case as a falsifier of the plan's diagnosis, not just of the code: if it stays red after the fix as written, the plan missed scope. (Case: a plan asserted that routing through a canonicalization helper would unify two ingest paths; it didn't — the paths partitioned on an unrelated field, and closing the gap took unplanned lines beyond what the plan specified. The `it.fails` case, landed first and in its own commit, is what surfaced this instead of it being absorbed as "the fix needed a bit more work.")

### GREEN — Minimal Code

Simplest code to pass the test. Don't add features, refactor other code, or "improve" beyond the test.

```typescript
async function retryOperation<T>(fn: () => Promise<T>): Promise<T> {
  for (let i = 0; i < 3; i++) {
    try { return await fn(); }
    catch (e) { if (i === 2) throw e; }
  }
  throw new Error('unreachable');
}
```

Don't pre-add `options?: { maxRetries?, backoff?, onRetry? }` — YAGNI.

### Verify GREEN (MANDATORY)

Test passes, other tests still pass, output pristine. Test fails? Fix code, not test. Other tests fail? Fix now.

### REFACTOR

After green: remove duplication, improve names, extract helpers. Keep tests green. Don't add behavior.

### Repeat

Next failing test for the next feature.

## Good Tests

| Quality | Good | Bad |
|---------|------|-----|
| Minimal | One thing. "and" in name? Split it. | `test('validates email and domain and whitespace')` |
| Clear | Name describes behavior | `test('test1')` |
| Shows intent | Demonstrates desired API | Obscures what code should do |

When testing behaviour around a doctrine snippet, do not regex or pin the snippet's prose; take parameters from the contract file. A fixture built from a real excerpt is committed as synthetic data, with no real path, id, username, run id or commit hash from the source.

_Source dated 2026-10-27; not checked against current code._

## Why Order Matters

**Tests-after pass immediately**, which proves nothing — might test the wrong thing, the implementation rather than behavior, or miss edge cases. Test-first forces you to see the test fail, proving it tests something.

**Tests-after answer "what does this do?"** Tests-first answer "what should this do?" Tests-after are biased by your implementation. Tests-first force edge case discovery before implementing.

## Common Rationalizations

| Excuse | Reality |
|--------|---------|
| "Too simple to test" | Simple code breaks. Test takes 30 seconds. |
| "I'll test after" | Tests passing immediately prove nothing. |
| "Already manually tested" | Ad-hoc ≠ systematic. No record, can't re-run. |
| "Deleting X hours is wasteful" | The hours stayed in your head — re-derivation usually takes less than expected, and the design pressure you'd lose is what you came here for. |
| "Keep as reference, write tests first" | When the reference is open, you'll adapt it; the design loop you wanted runs against an empty implementation, not a finished one. Closing the reference is the cleanest path. |
| "Test hard = design unclear" | Listen to the test. Hard to test = hard to use. |
| "TDD will slow me down" | TDD is faster than debugging. |
| "Existing code has no tests" | You're improving it. Add tests now. |

## Signals to re-derive from the test

These are the moments where TDD's value is highest — when something is tempting you toward testing-after. None of them are failures of character; they're predictable instincts the design exists to absorb:

- Code before test, or tests added "later"
- Test passes immediately on first run (no failing-test phase)
- Can't explain why a test failed
- Rationalizations: "just this once," "keep as reference," "adapt existing code," "already spent X hours," "TDD is dogmatic — I'm being pragmatic," "this is different because..."

When one of these fires, the cleanest path is to re-derive from the test: write the failing test against an empty implementation, watch it fail, write minimal code to pass. The re-derivation is usually less work than debugging from the testing-after artifact later, and it puts the design pressure back where it earns its keep. If inner-loop discipline slips, `code-reviewer` on the diff at `/workstream-complete` and `/handoff` is the backstop — it flags weak tests and missing coverage before the work lands.

## Example: Bug Fix

**Bug:** empty email accepted.

**RED**

```typescript
test('rejects empty email', async () => {
  const result = await submitForm({ email: '' });
  expect(result.error).toBe('Email required');
});
```

`FAIL: expected 'Email required', got undefined` ✓

**GREEN**

```typescript
function submitForm(data: FormData) {
  if (!data.email?.trim()) return { error: 'Email required' };
  // ...
}
```

`PASS` ✓

## Verification Checklist

Before marking work complete:

- [ ] Every new function/method has a test
- [ ] Watched each test fail before implementing
- [ ] Each test failed for expected reason (feature missing, not typo)
- [ ] Wrote minimal code to pass
- [ ] All tests pass; output pristine
- [ ] Tests use real code (mocks only if unavoidable)
- [ ] Edge cases and errors covered

Can't check all boxes? You skipped TDD. Start over.

## When Stuck

| Problem | Solution |
|---------|----------|
| Don't know how to test | Write the wished-for API. Write the assertion first. Ask the PM. |
| Test too complicated | Design too complicated. Simplify interface. |
| Must mock everything | Code too coupled. Use dependency injection. |
| Test setup huge | Extract helpers. Still complex? Simplify design. |

## Test-Plan Execution as Bug-Finding Tool

**Test-plan execution surfaces bugs faster than the eventual tests do.** The act of asking "what real behavior does this assert?" against a real shell/script forces blind spots into view — bugs surface during test-writing (as executor blockers) rather than when CI runs green tests post-ship. Across a 9-workstream install-script test plan, 6 production bugs were surfaced during test-writing, not via the eventual green tests.

Conclusion: a test plan IS a bug-finding tool from the moment drafting begins, not just a specification for what tests to write later. (Source: project-rag L47) → `test-design-discipline.md` §44 (bound every run), §36 (60-second reproducer before re-firing).

## Test-Plan Drafting as Bug Discovery

Drafting the test plan often surfaces bugs faster than the tests themselves do. The act of enumerating *what should be tested* forces a walk of the actual surface: the producer's outputs, the consumer's expected shapes, the edge cases the code claims to handle. Each enumerated case is a hypothesis the plan author must reconcile against real code — and that reconciliation step is where latent bugs surface.

**Pattern:** when authoring a test plan, treat the plan-draft pass as the first verification gate. Read the code each enumerated test would exercise; bugs found at plan-draft time are an order of magnitude cheaper to fix than bugs found at test-execution time, because the plan author still holds full context.

**Apply when:** drafting an AC table, writing a regression-net plan for a refactor, or scoping a contract test for a new producer/consumer seam. The drafting pass is not bureaucracy — it's the cheapest empirical pass available.

## Debugging Integration

Bug found? Write failing test reproducing it. Follow TDD cycle. Test proves fix and prevents regression. Never fix bugs without a test.

## The TDD signature

The clean signature of TDD work: every production change has a test that failed first, the failure was watched, the minimal code passed it. When the inner loop runs cleanly, the diff-review at `/workstream-complete` is a confirmation, not a correction — the two altitudes are designed to reinforce each other.

```
Production code → test exists and failed first
```

Throwaway prototypes and generated-code exceptions are scoped in § When to Use; they carry no stigma when the PM agrees they fit the exception shape.

---

# Testing Anti-Patterns

**Load this reference when:** writing or changing tests, adding mocks, or tempted to add test-only methods to production code.

## Overview

Tests must verify real behavior, not mock behavior. Mocks are a means to isolate, not the thing being tested.

**Core principle:** Test what the code does, not what the mocks do.

**Following strict TDD prevents these anti-patterns.**

## The Iron Laws

```
1. NEVER test mock behavior
2. NEVER add test-only methods to production classes
3. NEVER mock without understanding dependencies
```

## Anti-Pattern 1: Testing Mock Behavior

**The violation:**

```typescript
// ❌ BAD: Testing that the mock exists
test('renders sidebar', () => {
  render(<Page />);
  expect(screen.getByTestId('sidebar-mock')).toBeInTheDocument();
});
```

**Why this is wrong:**

- You're verifying the mock works, not that the component works
- Test passes when mock is present, fails when it's not
- Tells you nothing about real behavior

**The PM's correction:** "Are we testing the behavior of a mock?"

**The fix:**

```typescript
// ✅ GOOD: Test real component or don't mock it
test('renders sidebar', () => {
  render(<Page />);  // Don't mock sidebar
  expect(screen.getByRole('navigation')).toBeInTheDocument();
});

// OR if sidebar must be mocked for isolation:
// Don't assert on the mock - test Page's behavior with sidebar present
```

### Gate Function

```
BEFORE asserting on any mock element:
  Ask: "Am I testing real component behavior or just mock existence?"

  IF testing mock existence:
    STOP - Delete the assertion or unmock the component

  Test real behavior instead
```

## Anti-Pattern 2: Test-Only Methods in Production

**The violation:**

```typescript
// ❌ BAD: destroy() only used in tests
class Session {
  async destroy() {  // Looks like production API!
    await this._workspaceManager?.destroyWorkspace(this.id);
    // ... cleanup
  }
}

// In tests
afterEach(() => session.destroy());
```

**Why this is wrong:**

- Production class polluted with test-only code
- Dangerous if accidentally called in production
- Violates YAGNI and separation of concerns
- Confuses object lifecycle with entity lifecycle

**The fix:**

```typescript
// ✅ GOOD: Test utilities handle test cleanup
// Session has no destroy() - it's stateless in production

// In test-utils/
export async function cleanupSession(session: Session) {
  const workspace = session.getWorkspaceInfo();
  if (workspace) {
    await workspaceManager.destroyWorkspace(workspace.id);
  }
}

// In tests
afterEach(() => cleanupSession(session));
```

### Gate Function

```
BEFORE adding any method to production class:
  Ask: "Is this only used by tests?"

  IF yes:
    STOP - Don't add it
    Put it in test utilities instead

  Ask: "Does this class own this resource's lifecycle?"

  IF no:
    STOP - Wrong class for this method
```

## Anti-Pattern 3: Mocking Without Understanding

**The violation:**

```typescript
// ❌ BAD: Mock breaks test logic
test('detects duplicate server', () => {
  // Mock prevents config write that test depends on!
  vi.mock('ToolCatalog', () => ({
    discoverAndCacheTools: vi.fn().mockResolvedValue(undefined)
  }));

  await addServer(config);
  await addServer(config);  // Should throw - but won't!
});
```

**Why this is wrong:**

- Mocked method had side effect test depended on (writing config)
- Over-mocking to "be safe" breaks actual behavior
- Test passes for wrong reason or fails mysteriously

**The fix:**

```typescript
// ✅ GOOD: Mock at correct level
test('detects duplicate server', () => {
  // Mock the slow part, preserve behavior test needs
  vi.mock('MCPServerManager'); // Just mock slow server startup

  await addServer(config);  // Config written
  await addServer(config);  // Duplicate detected ✓
});
```

### Gate Function

```
BEFORE mocking any method:
  STOP - Don't mock yet

  1. Ask: "What side effects does the real method have?"
  2. Ask: "Does this test depend on any of those side effects?"
  3. Ask: "Do I fully understand what this test needs?"

  IF depends on side effects:
    Mock at lower level (the actual slow/external operation)
    OR use test doubles that preserve necessary behavior
    NOT the high-level method the test depends on

  IF unsure what test depends on:
    Run test with real implementation FIRST
    Observe what actually needs to happen
    THEN add minimal mocking at the right level

  Red flags:
    - "I'll mock this to be safe"
    - "This might be slow, better mock it"
    - Mocking without understanding the dependency chain
```

## Anti-Pattern 4: Incomplete Mocks

**The violation:**

```typescript
// ❌ BAD: Partial mock - only fields you think you need
const mockResponse = {
  status: 'success',
  data: { userId: '123', name: 'Alice' }
  // Missing: metadata that downstream code uses
};

// Later: breaks when code accesses response.metadata.requestId
```

**Why this is wrong:**

- **Partial mocks hide structural assumptions** - You only mocked fields you know about
- **Downstream code may depend on fields you didn't include** - Silent failures
- **Tests pass but integration fails** - Mock incomplete, real API complete
- **False confidence** - Test proves nothing about real behavior

**The Iron Rule:** Mock the COMPLETE data structure as it exists in reality, not just fields your immediate test uses.

**The fix:**

```typescript
// ✅ GOOD: Mirror real API completeness
const mockResponse = {
  status: 'success',
  data: { userId: '123', name: 'Alice' },
  metadata: { requestId: 'req-789', timestamp: 1234567890 }
  // All fields real API returns
};
```

### Gate Function

```
BEFORE creating mock responses:
  Check: "What fields does the real API response contain?"

  Actions:
    1. Examine actual API response from docs/examples
    2. Include ALL fields system might consume downstream
    3. Verify mock matches real response schema completely

  Critical:
    If you're creating a mock, you must understand the ENTIRE structure
    Partial mocks fail silently when code depends on omitted fields

  If uncertain: Include all documented fields
```

## Anti-Pattern 5: Integration Tests as Afterthought

**The violation:**

```
✅ Implementation complete
❌ No tests written
"Ready for testing"
```

**Why this is wrong:**

- Testing is part of implementation, not optional follow-up
- TDD would have caught this
- Can't claim complete without tests

**The fix:**

```
TDD cycle:
1. Write failing test
2. Implement to pass
3. Refactor
4. THEN claim complete
```

## When Mocks Become Too Complex

**Warning signs:**

- Mock setup longer than test logic
- Mocking everything to make test pass
- Mocks missing methods real components have
- Test breaks when mock changes

**The PM's question:** "Do we need to be using a mock here?"

**Consider:** Integration tests with real components often simpler than complex mocks

## TDD Prevents These Anti-Patterns

**Why TDD helps:**

1. **Write test first** → Forces you to think about what you're actually testing
2. **Watch it fail** → Confirms test tests real behavior, not mocks
3. **Minimal implementation** → No test-only methods creep in
4. **Real dependencies** → You see what the test actually needs before mocking

**If you're testing mock behavior, you violated TDD** - you added mocks without watching test fail against real code first.

## Quick Reference

| Anti-Pattern | Fix |
|--------------|-----|
| Assert on mock elements | Test real component or unmock it |
| Test-only methods in production | Move to test utilities |
| Mock without understanding | Understand dependencies first, mock minimally |
| Incomplete mocks | Mirror real API completely |
| Tests as afterthought | TDD - tests first |
| Over-complex mocks | Consider integration tests |

## Red Flags

- Assertion checks for `*-mock` test IDs
- Methods only called in test files
- Mock setup is >50% of test
- Test fails when you remove mock
- Can't explain why mock is needed
- Mocking "just to be safe"

## The Bottom Line

**Mocks are tools to isolate, not things to test.**

If TDD reveals you're testing mock behavior, you've gone wrong.

Fix: Test real behavior or question why you're mocking at all.

<!-- Sections 69-91 below were relocated from test-design-discipline.md (formerly lines 947-1164); section numbers are the parent page's. -->

## 69. Same-Author Encoders and Synthetic Fixtures Co-Confabulate the Wrong Wire Format

**When the test fixture and the production code are written from the same wrong mental model, green tests pin the author's model, not the contract.** Two shapes of this failure: (1) round-trip parser tests where the test's encoder helper and the production decoder agree on a wrong wire format and pass trivially; (2) probe/validator tests where synthetic fixtures pin the implementation's wrong understanding of the production artifact's shape.

**Both shapes are *vacuous on the conformance contract* even though every assertion passes.** A passing round-trip test does not prove wire compatibility with an external producer — it proves the encoder and decoder agree, which they trivially do if one engineer wrote both. A passing probe test against an author-written fixture does not prove the probe works on real production data — it proves the fixture and the probe share a mental model.

**Concrete failures:**

- **Wire-format co-confabulation.** A generated protobuf module shipped with off-by-one protobuf field numbers in `_parse_document` / `_parse_occurrence`. The test fixture used a hand-crafted protobuf encoder helper that emitted the SAME wrong field numbers — consistent encode/decode, 8/8 green. The defect only surfaced when the translator was pointed at real `scip-python --output` bytes: every parse returned empty symbol rows.
- **Production-artifact co-confabulation.** A BOM-variable-consumption probe compared `bom_map.get("SOME_VERSION_VAR", "")` against a project's BOM manifest, but the variable is a *shell variable name* a helper derives at runtime — never a YAML top-level key. Synthetic fixtures wrote the variable as a literal top-level key; probe found it; green. The real BOM uses a nested dotted path; probe always returned BROKEN against any real install for three weeks.

**Rule.** For any parser/serializer/probe/validator whose correctness depends on conformance with an external producer's output shape, the test substrate MUST include at least one fixture sourced from outside the author's mental model:

- **External-producer fixture for wire formats** — a committed binary blob from the real external tool, OR a small generation-script the test runs that invokes the real producer. A round-trip against a hand-written encoder is a smoke test; name it as such and add the external-producer fixture before declaring the parser done.
- **Real-artifact golden snapshot for probe/validator tests** — at least one PASS-path test loads a real production artifact (or a verbatim-captured snapshot of one), not just a synthetic fixture the same author wrote. Synthetic fixtures shape-pin the author's mental model; golden snapshots shape-pin reality.

Sharper than §24 (heavy-boot CLIs warrant unit-shape integration tests — that's about CALL-PATH realism) and §11 (smoke fixtures must clear pre-flight gates — that's about gate-passage); this rule is about *data-shape* realism. Composes with §19 (golden-snapshot identifier normalization) and §1 (spike pass-conditions must match the wire path).

## 70. Fan-Out Lanes Must Propagate Every Filter the Seed Honors; Drop-Fixes Must Assert What Survives

**Two symmetric absence-coverage gaps: (1) a fan-out/lane path added beside a filtered seed silently drops the filter contract; (2) a drop/filter regression test that only asserts the bad thing is gone can't catch over-drop.** Both are "the absence is verified, the presence isn't" — and both go green while the contract is silently broken.

**Fan-out lane filter propagation.** A blended-query entrypoint applied a user-supplied content-type filter only on the seed project lane; AD-5's later-added default-blend host lanes (`project__lane__*`) each re-filtered to their OWN content class, re-injecting other classes and violating the seed's filter contract — silently tanking NDCG@10 from 0.83 to 0.33 while the JSON verdict stayed `ok`. **Why:** when a parallel/fan-out path is bolted beside an existing one, the seed's filter/invariant contract is easy to honor on the seed and forget on the new lanes; tests written against the seed pass.

**Drop/filter regression over-drop.** A reject-malformed-node fix's test asserted "no `(`-leading symbol leaks" + a comment that the real sibling was "intentionally NOT recovered" — which masked an over-drop: the real method was fused into the same node and dropped with it. A drop guard whose test only checks the bad thing is gone never the good thing stayed cannot catch over-drop by construction.

**Rule — pair every absence assertion with a presence assertion on the same surface:**

- **Fan-out lanes.** When adding a fan-out lane beside a filtered query, grep every lane-dispatch site for the user-supplied filter args and assert they propagate (or that the lane is explicitly pruned from the filter contract). Add a regression test that a pinned filter yields ONLY the filtered class across the WHOLE fan-out, not just the seed lane. Reinforces enumerate-every-writer (Pre-Dispatch Verification § Investigation Funnel).
- **Drop / filter / dedup fixes.** Pair the negative assertion (junk absent) with a positive assertion (each legitimate neighbor still emitted, by exact identity/range — not just count). A reject fix's net that only counts what's gone never catches over-drop; what survives is half the contract.

Composes with §22 (leakage tests and coverage-floor goldens are complementary lenses — same shape at a different altitude) and §31 (tests must assert positively, not just survive).

## 71. Noisy-Suite Triage: Cumulative-Run, Don't Mass-Edit, Stub the Boundary, Watch Hook Contracts

**When a suite is noisy after a landed refactor, four discipline floors apply before any test edit lands:** run the WHOLE tier in one pass (per-cluster green ≠ full-tier green), don't mass-edit on "test rot" framing without per-cluster root-cause, stub the deterministic-subprocess boundary instead of growing timeouts, and make pytest hooks that force outcomes obey pytest's internal contracts.

**(a) Per-cluster green ≠ full-tier green; `--collect-only* **Rule:** after any subsystem retirement / large refactor, the whole tier in one pass — the EM's Tier-U gate run (§ Posture: Proportional Test-Running) — is what "closed" means; per-cluster green from the agents doing the refactor is not itself a closure claim. `--collect-only` catches `ImportError` (§56) but not count-assertion fossils (§55) or parity-guard reds. Extends §14 (cumulative-sweep validation).

**(b) "Test rot" is a hypothesis until per-cluster root-cause confirms it.** Mass-editing tests on inherited "test rot" framing buries the real source bugs the gates were catching. ** **Rule:** gate-shaped tests (enum sync, count parity, "X is NEW") exist to catch source drift; relaxing them on "test rot" framing hides exactly what they surface. Triage per cluster — separate real source bugs from genuine stale tests — before any mass edit. Composes with §60 (hand-traced refactor-equivalence is hypothesis).

**(c) Stub the deterministic-subprocess boundary; don't grow the timeout.** A test that spawns a real binary to read a deterministic fixture is both flaky and slow — under concurrent load, sporadic timeouts return None, fall back to a default, and the assertion never sees the bad value (12 silent "DID NOT RAISE" false-passes, invisible in isolation). ** **Rule:** patch the external-process seam for tests reading deterministic fixtures; reserve real-subprocess tests for integration tiers. Direct application of §10 (mock at the helper boundary, not the stdlib boundary) to the deterministic-fixture-via-binary case.

**(d) `pytest_runtest_makereport` hooks that force `outcome="skipped"` MUST set `longrepr` to a `(path, lineno, reason)` 3-tuple, never a bare string.** A bare string crashes the WHOLE session with an INTERNALERROR (not just the one test), because pytest's verbose skip-reason path (`_get_raw_skip_reason`) does `assert isinstance(report.longrepr, tuple)`. ** **Rule:** when forcing-skip in a makereport hook, build `report.longrepr = (item.location[0], (item.location[1] or 0) + 1, f"Skipped: {reason}")`. Verify with a standalone reproducer under `-v`, since the crash is an INTERNALERROR with no failing-test name to point at. Composes with §25 (`xfail` markers absorb test-infra exceptions silently — same shape: the hook layer eats signal the test layer should surface).

## 72. Additive Shape-Tolerance Is the Tell That Grammar Is What's Missing

When a parser accumulates N successive additive shape-tolerance fixes (each closing one author-shape per workstream, each missing the next), the structural fix is to define the grammar — reject non-conforming input with a diagnostic that names the canonical shapes — not to add another tolerance pass.

**Rule:** when a parser surface has more than two "known limitation" comments or shape-tolerance clauses, stop adding cases. Define the grammar explicitly: enumerate the accepted shapes, reject everything else with an instructive diagnostic naming all canonical shapes and the rewrite. The count of `# known limitation` or `# author writes X instead of Y` comments is the metric — four is too many; two is a warning.

**Self-test fixture coverage:** the test fixture must explicitly cover every shape authors actually write (including the shapes previously marked "known limitation" and excluded from the test scope). A fixture that deliberately anti-scopes a known author-shape has an unclosed correctness contract.

## 73. `tmp_path` Fixture Green Is Not Real-Corpus Evidence for Mechanical-Prune Scripts

Mechanical prune/sweep/cruft scripts whose AC tests use small `tmp_path` fixtures (a handful of files) can pass 51/51 tests while timing out at 60s on the first real-corpus invocation. The expensive operation (e.g., `du -sk` per session directory) is irrelevant on a 3-file fixture and dominates on hundreds of session dirs × thousands of files each.

**Rule:** when shipping a mechanical-prune script whose AC tests use fixtures, include a real-corpus smoke step in the dogfood closeout — not only fixture tests — AND state the corpus-scale assumption in the AC table (e.g., `tested at corpus-size ≤ N items; real corpus has M items, performance unverified`). The AC smoke step should invoke the script against the actual target corpus with a time cap.

Reinforces "Green tests ≠ runtime-readiness" (coordinator CLAUDE.md) — tests prove dispatch, not useful performance. 
## 74. Collection-Time `ImportError` Hides a Cascade; Plan for the Unmasked Drift Behind It

**A single-line `ImportError` at pytest collection time suppresses every test in the file — and the moment the import resolves, the latent drift those tests would have caught surfaces in a cluster.** When `tests/install/test_control_doctor_probes.py` was unblocked from a stale legacy-shim symbol, 5 latent failures appeared at once — test-side mockpatch predicates and 3 remediation-string constants that a rename + a seeding-cutover migration had each silently drifted while the ImportError held the lights off.

**Discipline.** When you find a collection-time `ImportError`, do NOT estimate the fix as "one line." Plan for the unmasked cascade: every test in that file has been effectively dark, and each may carry its own drift. Budget for the second wave; surface the cascade size to the PM after the import-fix lands rather than recursing silently into open-ended scope. Composes with §43 (collection errors mask large failing-test populations) and §56 (source-migrate without test-migrate leaves an import wall). 
**Triage the unmask as upstream-tail, not fix-defect — and use the failure shape to discriminate.** The same shape applies to a whole-suite load crash (one top-level `require`/import throws → NO test runs at all); fixing it makes previously-unreachable tests execute for the first time. Their failures are usually *stale-surface unmasking* from an upstream change (a consolidation that voided a test's premise), NOT defects in your fix. **Discriminator:** a **content assertion** failing ("must reference X", wrong constant, wrong key) points at a stale expectation or a drifted producer — trace to the producer (a live hook probing a vestige path was the real locus in one case), not your retarget; a **path / not-found** failure points at *your* retarget. Budget an explicit AC-style triage pass for the unmask rather than counting the new reds as regressions. Composes with §99 (a bugfix that un-masks skipped tests — "expect new failures") and §41 (a test that fails after a fix may be the fix succeeding). 
## 75. Audit-Walker Scope Variables Are Load-Bearing — Extend the Class, Not Just the Instance

**An AST/grep audit-walker that catches N-1 of N classes silently launders the Nth as "no leaks here."** A regression-net gate's `_PRODUCTION_TREES` (or its `file-glob` / allowlist analog) is the gate's contract surface; when the gate fires on a newly-discovered instance in an un-walked directory, the fix is to extend the scope variable, not just to patch the one offending file. Five unsuppressed `nvidia-smi` console-popup spawns shipped for weeks under `bin/` + `eval/` because the audit-walker's production-trees list named only `project_rag_ue_addon/`, `_scripts/`, `mcp_server/`.

**Discipline.** When a regression-net gate fires on a new instance, ALWAYS audit the gate's scope variable (production-tree list, file-glob, allowlist) before fixing only the named instance. Cross-repo scout the sibling that already adopted the pattern — a stronger structural variant may be worth porting (one sibling's test suite enforces spawn-wrapper *routing*, not just flag presence). Composes with §40 (wide-surface tripwire tests must assert their own scan width).

## 76. Unconditional `pytest.skip()` Masquerading As Conditional Coverage Survives Forever

**Every `pytest.skip()` in a test body MUST be preceded by a runtime check whose negation is the assertion path.** A C0 parity-by-example test landed as `def test_…(): pytest.skip("dist/ not built — covered post-vitest-build")` with no conditional — building the dist did NOTHING because there was no `if dist.exists(): assert(…)` arm after the skip. A reader sees "5 tests / 1 skipped with a documented reason" and assumes coverage exists conditionally; the coverage never existed.

**Discipline.** A test that ONLY skips, never runs, is either an unimplemented stub (delete and TODO it) or unconditionally out-of-scope (delete and document elsewhere). Detection grep: `grep -B 2 'pytest\.skip' <test_file>` — if the line immediately above is not a runtime check, the skip is a stub. Sharper variant of §39 (graceful-skip on a missing fixture is a hollow pass). 
## 77. Regex Wrong-Match-By-Luck — Audit Sibling Tests Sharing the Same Regex Shape

**"It passes" ≠ "it's checking what it claims to check."** `test_step0_section_has_conditional_gate_language` failed because regex `r"## Step 0.*?(?=\n## |\Z)"` (DOTALL, no MULTILINE, no `^` anchor) matched a 57-char inline backtick reference at position 8221 instead of the real `## Step 0` heading at position 11422. The sibling test using the same regex was PASSING — but only because the 57-char wrong-match happened not to contain any of its forbidden phrases. The sibling would have silently broken the day someone added "always fires" to the prose.

**Discipline.** When fixing a regex test failure, scan the file for sibling tests sharing the same regex shape and audit them too. A latent same-class bug fixed preemptively is the saved-future-debug-session this rule is about. Composes with §31 (assert positively) and §17 (name-promises-behavior vs docstring-admits-shape-only). 
## 78. `xfail(strict=False)` Sentinels Can Never Announce Their Own Fix

**`strict=False` suppresses BOTH failure AND xpass loudness; the test becomes pure documentation, not a sentinel.** A placeholder marked `xfail(strict=False)` "as a future-xpass signal that the limit has been addressed" can NEVER announce its own fix — when the limit clears, the test silently passes as `xfail` and no one sees the signal.

**Discipline.** If you genuinely want a "limit-fixed" signal, use `xfail(strict=True)` so xpass loudly fails the suite when the limit clears, forcing re-evaluation. Otherwise delete the placeholder and re-author a positive contract test when the limit actually gets addressed — don't carry a forever-silent xfail. Tightens §25 (`xfail` markers absorb test-infra exceptions silently) and §31's `xfail`-contract exemption: `strict=False` is the weak shape; `strict=True` is the load-bearing one. 
## 79. Autouse "Mock by Default Unless Marked" Inverts the Safe Polarity

**Any autouse fixture that mocks production primitives must be opt-IN, not opt-out.** `tests/conftest.py`'s autouse `_mock_torch_for_lifespan` patched `_acquire_lock` / `_release_lock` to no-ops UNLESS `@pytest.mark.real_pid_lock` was present. Tests that exercised the real lock primitive never had the marker — so they "passed" against mock no-ops for weeks, then started failing once the production code grew assertions the mocks fail to satisfy. A forgotten opt-out marker means the test runs against a fake, not a clean failure.

**Discipline.** Autouse fixtures that mock production primitives must EITHER (a) be opt-in (the test declares it wants the mock), OR (b) ship a lint that fails loudly when a test asserts on the real primitive's behavior without the opt-out marker. Negative-mark / opt-out leakage is the recurring shape — same class as the `requires_embed_sidecar` regression. Composes with §10 (mock at the helper boundary, not the stdlib boundary) and §54 (class-level pytest markers over-include when methods don't share substrate need). 
## 80. Same-Module Callers Bypass the Façade-As-Test-Surface Contract

**The "patch via doctor façade" doctrine works only for INDIRECT consumers that lazy-import via the façade — SAME-MODULE callers bind the local symbol at module-load and never look at the façade.** Six tests in a doctor-resolution test module failed deterministically only when a live background daemon ran on the host: a helper in a `_shared.py` module called a daemon-PID resolver and `psutil.Process` via same-module lookup, so a patch on the package's façade re-export had no effect on `_shared`'s internal call sites — the unpatched original reached the real psutil call on the live daemon pid.

**Discipline.** When extracting helpers into a `_shared`-style module, the test-patch surface is that module's namespace, not the façade. Either (a) retarget tests to `_shared.<symbol>`, or (b) inside the source module rebind the same-module reference via `sys.modules[__name__].<symbol>` so `monkeypatch.setattr(_shared, …)` takes effect. The "disk-state-dep, not order-dep" tell: the failure is deterministic when a real fixture (live daemon, real file) exists and gone when it doesn't — that's the unpatched original reaching real state. Composes with §10 (patch the helper boundary) and §66 (enumerate all mock-patch shapes before moving a symbol whose consumers move). 
## 81. Router-Side Dispatch Gates Silently Narrow Stage-Level Self-Gates

**When a router-side dispatch gate restricts entry to a chained-stage pipeline, each stage's self-gate is effectively unreachable for the suppressed cases — and unit tests on the class bypass the router by instantiating directly.** Chunk 3 wired `_post_fusion_rerankers` inside `if query_intent in ("discovery", "symbol"):`. Chunk 4's `CrowdingSuppressionReranker` was appended to the same list and inherited the narrower gate, even though its spec said suppression should fire on `{discovery, ambiguous, None}` and the class self-no-ops on `"symbol"`. Unit tests with `intent="ambiguous"` all passed because the class did the right thing — but production never instantiated it on ambiguous queries.

**Discipline.** When reviewing or writing a post-stage pipeline where each stage self-gates on intent, verify the router-side dispatch gate matches the UNION of all stages' active intent sets — not the intersection or the first stage's set. Add at least one integration test per stage exercising a "stage should run on intent X" case where the router gate is the only place X-handling can be observed. Generalizes to any chained-stage architecture: pre-fusion rerankers, post-fusion rerankers, IDP chains, authority tiebreakers — anywhere a list of stages is built inside a conditional, the conditional must be the union of each stage's run-condition. Composes with §1 (spike pass-conditions must match the wire path) and §70 (fan-out lanes must propagate every filter the seed honors). 
## 82. PATH Stubs Don't Reach Non-PATH Primitives — Symmetric Env-Var Gates Close the Gap

**Test fixtures that stub `powershell.exe` / `python` / `bash` via PATH shadowing are silently bypassed by production code that calls non-PATH primitives — Windows built-in cmdlets (`Get-CimInstance Win32_Process`), raw `subprocess.Popen` against an absolute interpreter, or any non-PATH invocation.** A `.ps1` duplicate-instance reaper that used `Get-CimInstance` was untouched by PATH stubs; a post-Wave-5 PowerShell→Python rewrite that called real `$PYTHON` directly was equally invisible.

**Discipline.** When a production code path calls a Windows built-in cmdlet, an absolute interpreter, or any non-PATH primitive, add a symmetric test-mode env-var gate (e.g. `PROJECT_RAG_TEST_SKIP_DUPLICATE_REAP=1`, `PROJECT_RAG_SUPERVISOR_LAUNCH_DISABLE=1`) the fixture can set; production paths never set them. PATH-shadowing is one tool in the box; symmetric env-var gates are the complement for primitives PATH can't reach. Composes with §10 (mock at the helper boundary) and §54 (mirror production substrate layout AND caller mode). 
## 83. Orphan Sibling Markers Shadow a New Positive-Tier Lint's Coverage Signal

**When introducing a new positive-opt-in tier marker into a project with registered markers, any pre-existing positive-tier marker whose docstring matches the new mark's rubric becomes orphan dual-vocabulary — the lint doesn't recognize the sibling so its members count as violations, but a literal seed/coverage-gap sweep won't find them either because they're already "marked" by the orphan.** AC4 lint for a new `sufficient` tier reported 8971 unmarked test IDs; the W2 sweep against the timing seed yielded only 5 marks. The 187-test breakthrough came from migrating an orphan sibling marker (`pytest.mark.unit`, "pure-Python helper tests — no subprocess invocations", same intent as `sufficient`) → `pytest.mark.sufficient` across 20 install files.

**Discipline.** When introducing a new positive-tier mark in a project with registered markers (pyproject `markers = […]`), grep all existing markers for ones whose docstring matches the new mark's rubric. Migrate them in the same commit as the new mark, OR register them as sister-of-new-mark in the lint vocabulary. Don't ship the new mark + lint without auditing for orphans — the lint's violation count is misleading until the orphans are reconciled. Composes with §34 (never slow-mark a guard test) and §54 (class-level markers over-include). 
## 84. A CLI Safety Guard Sharing Its Exit Code With the Assertion-Under-Test Creates a Vacuous-True Trap

**When a guard precedes an asserted-against codepath AND shares its exit code, the assertion is satisfied for the wrong reason on environment-dependent hosts.** A CLI test module had three tests calling `main(…)` without `--no-daemon-check`. On hosts where a background daemon was alive on its usual local port, the daemon-detection guard exited 1 BEFORE the backup-or-skip safety floor ran. Two tests failed visibly (expected rc=0, got rc=1 from the guard). One PASSED vacuously — it expected rc=1 from the backup-floor but got rc=1 from the daemon guard the test wasn't even exercising.

**Discipline.** Tests of a downstream contract MUST bypass earlier guards (here: `--no-daemon-check`); the guards have their own tests. When authoring a new CLI test, scan upstream of the assertion for guards with the same exit code; bypass them or rebind their preconditions. Composes with §31 (assert positively, not just survive), §41 (a test that passes because of the bug), and §42 (guard-exemption tests must reproduce the suppressed condition). 
## 85. Version-Count Assertions Are Brittle Under Concurrent Additive Doctrine

**A test that asserts `LITERAL_VERSION == N` or `len(_Verdict.__args__) == N` breaks the moment a sibling workstream lands an additive bump between authoring and verification.** The load-bearing claim of such a test is "my change is present," not "the exact count is K" — but the literal-equality shape encodes the latter, so any concurrent additive convergence (a feature, not a hazard) breaks it.

**Discipline.** Make version/count assertions floor-based (`>= N`) or presence-based (`"foo" in literal`). Reserve literal-equality only when the count is a genuine load-bearing invariant — a sentinel, an exhaustive enum the system audits against. Empirical anchor: daemon-perf C1 (verdict count 25→26) + C2 (`ADDON_PROTOCOL_VERSION` 20→21) both broke this way within 4 hours of concurrent additive activity. Composes with §55 (fossilized count assertions hide drift) — that rule covers the snapshot-vs-self-consistency framing; this rule covers the concurrent-doctrine specialization. 
## 86. Executor Tests Can Be Vacuous — Verify They Call the SUT, Not a Local Reimplementation

**A green executor-written test does NOT prove the function under test is exercised — the test may be invoking a local reimplementation inlined into the test body, with the real production symbol never touched.** A C4 executor delivered AC4/AC5 tests that passed 16-green while testing a local copy of `fitness`, never the real function — plus a non-functional embedding cache whose docstring claimed once-per-process caching while the implementation re-embedded every call. Both passed CI and both lied about what they covered.

**Discipline.** On every executor return, spot-read each new test to confirm it actually invokes the real symbol (monkeypatch the substrate seams, call the production import — not a function defined in the test file or the test's setup). For performance-claiming code paths (caches, batching, lazy init), verify the path is exercised, not just asserted-about — read the implementation alongside the test before accepting `DONE`. Composes with §10 (mock at the helper boundary), §31 (assert positively), and §80 (same-module callers bypass the façade — the test-patch surface mismatch in the same shape, but author-side: the test author defined a local copy instead of routing through the real call). 
## 87. Orphan-Dependency Disambiguation Before Attributing a CVE

A `pip-audit` / `npm audit` / equivalent CVE hit on a shared environment is not, by itself, evidence that a specific repo introduced or depends on the flagged package. The package may be an **orphan** — installed by a meta-repo dev tool (the audit utility itself, a CLI installer, a lint runner) and unreferenced by any repo under audit. Attributing the CVE to the repo's dependency surface without disambiguation produces false-positive disposition burden and false-negative coverage on the real consumer.

**Rule.** Before attributing a CVE to a repo, confirm a parent in the dependency tree:

```
pipdeptree -r -p <package>      # Python
npm ls <package>                # Node
cargo tree --invert -p <package> # Rust
```

If reverse-resolution returns no parent rooted in the repo's runtime tree, the package is an orphan to that repo — attribute the CVE to the actual installer (often the audit tool itself, or a meta-repo dev dependency), not the repo. The audit report for the repo records "not present in runtime tree; orphan from `<actual-installer>`," not "deferred" or "false positive."

*Worked example:* `cryptography 46.0.5` flagged in a shared dev env; `pipdeptree -r -p cryptography` returned no parent inside the repo's own `pyproject.toml`. Root cause: `pip-audit` itself (meta-repo dev dependency) pulled `cryptography` transitively. Correct disposition: out-of-scope for that repo's CVE surface; track on the meta-repo dev-tool surface.

Composes with §49 (silent schema-drift swallowing) — both are "the gate reports a finding that doesn't belong where it was reported" failure modes; the disambiguation step is what distinguishes a real finding from an attribution artifact.

## 88. Content-Class Enumeration Must Glob ALL Files — Extension Globs Miss Extensionless CLIs

**A static-grep or detector that enumerates a class defined by CONTENT or ROLE (shebang presence, trampoline marker, hook-ness) must glob ALL files, not filter by file extension.** Extension globs silently drop every extensionless member of the class.

**Rule:** when a guard enumerates a class defined by content or role, enumerate ALL files and filter by the content predicate — never pre-filter by extension. Separately, verify a detector with a **positive fixture**: inject the violation into a real member of the class and confirm the detector fires. A clean-tree exit-0 alone does not prove the detector covers the class — it only proves the class is currently clean.

**Empirical basis:** a shebang-flip guard script globbed `"${BIN_DIR}"/*.py` in both full and `--staged` modes. The protected trampoline CLIs that are EXTENSIONLESS (`cross-repo-memo`, `coordinator-lesson-promote`, `coordinator-queue-append`, `install-sentinel-write`) were never scanned — the check passed clean even with a flipped shebang on the most-regressed files. Caught at EM-verify by temp-flipping a real CLI's shebang and running the check, NOT by the executor's own "exits 0 on clean tree" check.

## 89. Hook-Emission Reachability: A Block Below an Early-Exit Gate Only Runs on the Non-Exiting Path

**A SessionStart-hook block placed below an early-exit gate (`exit 0`, `return`, early `exec`) never runs on the gated path.** Its actual firing cadence is not "every session" — it is "every session where the early-exit did NOT fire."

**Rule:** when a hook emits a banner, notice, or nudge, trace the control flow to every early `exit` / `return` above the emission site before claiming the cadence. A block's position relative to early-exit gates IS its cadence. Verify with a fixture that exercises the gated path, not just the fall-through.

**Empirical basis:** a repomap freshness banner lived at the bottom of an orientation script, below the orientation-cache block that `exit 0`s in all branches when a cache exists. The banner only ran on cache-ABSENT startup (the rare case) — on the common warm-cache session it never fired. Review caught it; an assertion that the in-place path-fix would deliver the banner "for free" to a downstream consumer was false.

## 90. `producer | grep -q` Under `set -o pipefail` Is a Flaky-FAIL SIGPIPE Race — Capture-Then-Grep

**Piping a multi-line producer into an early-exit consumer (`grep -q`, `head`, `tail -1`) under `set -o pipefail` is a race condition.** `grep -q` exits on first match and closes the pipe; the producer takes SIGPIPE writing its remaining lines; with `pipefail` the pipeline's exit code becomes the producer's SIGPIPE death (non-zero), masking the match and reporting FAIL.

**Rule:** never pipe a multi-line producer into `grep -q` / `head` / any early-exit consumer under `set -o pipefail`. Instead, capture-then-grep:

```bash
out="$(producer)"
grep -q X <<<"$out"
```

The producer runs to completion (no SIGPIPE); grep operates on the captured string.

**Empirical basis :** a chain-preinstall C4 test oracle `bash setup.sh --phase-list | grep -q chain-preinstall` flaked — a DIFFERENT leg failed each run while a direct `--phase-list | grep` always passed. Cause: `grep -q` exited on first match, SIGPIPE killed the producer, pipefail reported the SIGPIPE non-zero as the pipeline result, masking the successful match.

## 91. Marker, Fixture-Scope, and Wrapper-Lifecycle Gaps That Silently Lose Coverage or Leak State

Four distinct mechanisms by which marker bookkeeping, fixture scope, or wrapper teardown silently drops a test from the run or bleeds state across files. Each reads green while the contract is broken.

- **Twin markers must travel together in every exclusion list.** When two markers are functionally equivalent (one a legacy alias of the other, or two names for the same substrate tier), an exclusion or selection list that names only one silently includes/excludes the wrong set. Whenever you add or rename a tier marker, grep every `-m '…'` expression, `addopts`, and CI selection string for the sibling marker and update both atomically. The single-marker edit is the silent-regression source. Composes with §83 (orphan sibling markers shadow a new positive-tier lint).

- **Session-scoped autouse fixtures that mutate global state restore only at session END.** A `@pytest.fixture(scope="session", autouse=True)` that sets `sys.modules`, `os.environ`, or any process global runs teardown once, after the *whole* session — so the mutation bleeds across every file collected after it, and a later test trips on leaked state. Use module or function scope for any fixture that mutates a global; reserve session scope for genuinely immutable setup (a built artifact, a read-only connection). Composes with §67 (test isolation breaks at module-global boundaries) and §32 (autouse HOME-isolation fixtures break subprocess tests).

- **Subprocess-drainer wrappers must JOIN their drain threads on shutdown.** A wrapper that spawns reader threads to drain a child's stdout/stderr must `.join()` them at teardown. A daemon-thread leak is invisible until `pytest-timeout` dumps thousands of stacks at the end of an otherwise-green run — the leak does not fail any single test, it degrades the whole session. Grep wrapper teardown paths for unjoined `threading.Thread(daemon=True)` drainers.

- **`pytest-xdist -n1 --dist=each` does NOT isolate per-test; verify auto-substituted mechanisms empirically.** `--dist=each` runs the whole suite once per worker, not one test per worker — it is not a per-test isolation knob. When you reach for an xdist flag to "isolate" a polluting test, confirm empirically (run it, observe the distribution) that the flag does what you assumed; xdist's load-balancing modes are easy to misread. Composes with §14 (cumulative-sweep validation) and §67 (multiprocessing-spawn workers don't run conftest).

**Fast-tier-without-xdist: strip only `-n`/`--dist`, never the marker deselection.** When building a no-parallelism fast-tier invocation, remove only the xdist flags — keep the `-m 'not slow and not integration'` deselection. Stripping the marker filter too silently pulls the slow/integration tier into the "fast" run, and the resulting broad failure set looks like a regression when it is an invocation bug. On any broad unexplained failure during fast-tier work, suspect the invocation/env before diffing source. 