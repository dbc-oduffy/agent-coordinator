# Integration Test At the Schema Boundary

**Provenance:** `example-game-workbench-repo` — MCP tool registration drift.

For any tool/RPC/endpoint where **registration** and **handler** are separate code paths, the integration test must exercise the wire end-to-end. Unit tests against the handler alone bypass the seam where the bug lives.

## The Failure Shape

MCP tool registration has two orthogonal surfaces:

1. **Registration / published schema** — the tool name, input shape, and description advertised to the client.
2. **Handler routing** — the server-side dispatch from incoming request to the function that does the work.

Both can be green individually while the wire is broken. The client sends a request matching schema V1; the server routes to handler V2; the request errors silently or succeeds with wrong semantics. A unit test that imports the handler and calls it with hand-built inputs proves the handler works in isolation — nothing about whether *that handler* is what the client actually reaches.

The shape generalises to any advertise-then-dispatch split: gRPC service registration vs. method impl, OpenAPI spec vs. route handler, plugin manifest vs. callback.

## The Rule

For any tool/RPC/endpoint with separate registration and handler surfaces, **at least one test must**:

1. Serialize a request matching the **published schema** (as the client would see it).
2. Dispatch it through the **real registration/routing layer** (no test-only shortcut wiring).
3. Hit the **real handler**.
4. Deserialize the response and assert on it.

The integration test sits at the **schema boundary**, not the handler boundary. If the test imports the handler directly, it has skipped the seam it was supposed to cover. Add when a new tool/endpoint lands — defer and a downstream consumer hits the bug first.

## Where This Surfaces

- **MCP tool servers** — `@tool` registration vs. handler dispatch table drift.
- **gRPC / Connect** — generated stub registration vs. method impl signature drift.
- **OpenAPI / FastAPI / Express** — route decorator path/method vs. handler param shape.
- **Plugin manifests** — declared command name vs. exported callback.
- **Message bus consumers** — topic subscription vs. consumer schema-version expectation.

Diagnostic when something breaks: client-side error mentions a field the server log never sees, or handler logs an arg shape the client claims it never sent. Both sides "look right" because each was tested against its own fabricated counterpart.

## YAML Implicit Typing Is a Schema-Boundary Trap — Quote Scalars or the Loader Types Them Before the Validator Sees a String

A distinct advertise-vs-parse seam lives between a YAML frontmatter loader and a JSON-Schema validator. **PyYAML (YAML 1.1 implicit typing) coerces unquoted scalars before the schema ever sees them** — an ISO date `created: 2026-06-26` becomes a `datetime.date`, an all-digit run `commits: [44605404]` becomes an `int`, `version: 1.0` becomes a `float`, `enabled: yes` becomes a `bool`. A JSON-Schema field declared `{type: string, format: date}` then fails on EVERY artifact with `"... is not of type 'string'"`, because the loader typed the value out of `str` before validation ran.

**Rule:** when validating YAML frontmatter against a string-typed JSON Schema, either (a) quote the scalar in the source (`created: "2026-06-26"`), (b) load with a loader/typing discipline that preserves strings for the affected keys, or (c) coerce known-string fields back to `str` between load and validate. This is the same registration-vs-handler shape as the rest of this wiki: the producer (the YAML author) and the consumer (the JSON-Schema validator) disagree about the type at the boundary, and each looks right in isolation. Test it end-to-end — load a real frontmatter block through the real loader and run the real schema — never assert the schema against a hand-built Python dict where the strings are already strings (that fabricates the counterpart and hides the coercion).

*Source: 2026-06, frontmatter-schema validation.*

## The In-Repo Validator Is a Keyword Subset — an Unimplemented Keyword Silently Under-Validates at the Write-Time Hook

A third advertise-vs-enforce seam lives between a JSON Schema and the **in-repo validator that the write-time hook actually runs**. `coordinator/bin/lib/schema.js` implements only a *subset* of JSON Schema keywords. When a schema reaches for a keyword `schema.js` doesn't handle, the constraint is not enforced — it is silently *skipped*, and the instance PASSES. Concretely: `strategic-self-description.schema.json` used `oneOf`+`const` to build the DEC-5 CTA security boundary; `schema.js` had no `oneOf`/`const` handling, so the frontmatter hook (`validate-frontmatter-schema.js`, which validates via `schema.js`) PASSED a malformed-CTA instance that an external `jsonschema` `Draft202012Validator` correctly REJECTED. The security boundary was unenforced on write — a false green.

**Rule:** an external-validator PASS is *not* evidence the in-repo hook enforces the same constraint. The producer here is the schema author (reaching for an expressive keyword); the consumer is the runtime hook's cut-down validator — and they disagree about which keywords are load-bearing. When a schema uses any keyword beyond the primitive `type`/`required`/`properties` core — `oneOf`, `allOf`, `anyOf`, `const`, `if/then`, `pattern`, `format`, `additionalProperties` — confirm `schema.js` implements it before trusting the write-time hook to enforce it; otherwise the boundary must be enforced by a code check, not by the schema alone. Test end-to-end through the **real hook's validator**, never against an external validator that implements a richer keyword set than the one the hook actually runs.

*Source: strategic-self-description schema.*

## Handoff/Spinoff Lineage Is a Write-Time Schema Boundary — Reachability and Scope Must Be Validated Where the Baton Is Written, Not Discovered Later

The handoff/spinoff continuity backbone has the same advertise-vs-enforce shape as a schema
validator: a handoff/spinoff document *declares* a lineage pointer (predecessor, origin,
`shipped_in`), and the continuity graph *consumes* that pointer later to reconstruct history.
If the write-time check only validates document shape (fields present, types correct) and not
**lineage reachability**, a document can pass validation while pointing at a target that never
existed or has since gone out of scope — a false green identical in kind to a schema that
validates syntax but not semantics.

**Rule:** validate lineage reachability **at write time**, git-history-aware, across both
`state/` and `archive/` locations (a handoff can reference either), and across the batch-sweep
path as well as the single-write path — not just the common case. Two enforcement postures:

- **Deny-always** for a target that is provably never-existed (no commit ever created it) — this
  is a hard reject, not a warning.
- **Carve-out** for legitimate foreign-baton references (same-repo-only) — a lineage pointer
  crossing repo boundaries is out of scope for this reachability check and must not be silently
  accepted as if it were validated.

A lineage/continuity-graph corruption discovered sessions later, once other work has built on
the bad pointer, is strictly more expensive to unwind than a write-time rejection. Treat lineage
reachability as load-bearing as the document schema itself, and test it end-to-end against the
real write-time hook — not a hand-built graph where the reachable/unreachable cases are already
known-good.

### Scoping-Keyword Holes Are the Same Failure Shape, One Level Down

Even with reachability enforced, a narrower version of the same gap can persist in the
**scoping keywords** that qualify a lineage pointer: `shipped_in`, `origin_*` fields, and
pattern-keyword scoping used to bound which lineage entries a given handoff is allowed to claim.
If the write-time validator checks that these fields are *present and well-typed* but not that
their *values are consistent with the declared scope*, a document can silently absorb lineage
that belongs to a different scope — the corruption is smaller in surface area than a fully
unreachable target, but identical in mechanism: the schema/consumer boundary trusts a value the
producer was never actually constrained to get right. Close scoping-keyword holes with the same
discipline as the primitive type/required checks — don't treat "the keyword exists" as a proxy
for "the keyword's value is in scope."

*Source: coordinator handoff/spinoff continuity hardening.*

## When Both Halves Are Correct and Separately Tested, the Suite Certifies a Join That Does Not Exist

A sharper version of the registration-vs-handler split: two defects in one producer/consumer
pipeline where the producer was correct, the consumer was correct, **both had passing unit
tests**, and the data still never crossed — because nothing tested the join field itself, and
the join was exactly where the two sides disagreed.

Case 1: a coverage-manifest constructor was a pure function with its own green unit tests; the
production call site simply never passed it the tokens those tests assumed. Function green, call
site wrong, nothing between them under test. Case 2: a producer wrote entity-first claims with
`repo=""` exactly as its governing decision record specified; the consumer's reader filtered on
`project_refs` membership exactly as its own docstring specified. Both were right about their own
contract, but they didn't share a join field — every claim the producer wrote was structurally
unreadable by the consumer, and the read came back empty.

**Why the suite can't see it:** a unit test constructs its own inputs, which is the point of a
unit test — but it makes the test and the real production caller two independent callers of the
same function, and only one of them is under test. Green proves the function honors the contract
its *own tests* assume; it proves nothing about whether the real caller assumes the same
contract. Both sides can be individually, provably correct while disagreeing, and the more
thoroughly each half is tested in isolation, the more confident the green looks.

**The tell is a loud one:** the run reports success in the operator's own terms — exit 0, a
per-leg summary claiming full coverage — because every component that could have objected was,
individually, working. Nothing anywhere asserts that the numbers actually reached the far end.

**Rule:** for any capability crossing a producer/consumer seam, the acceptance evidence is the
artifact read off disk (or off the wire) at the *far* end — never a passing suite, and never a
green log line at the near end. Name the field the two sides actually join on and ask whether
either side has ever seen the other's real value for it, not a value its own test constructed.
This is distinct from a check that is merely weak (aimed at a cheaper property than the one it's
credited with) — here every instrument on both sides is strong and correct, and none of them is
pointed at the gap between the two.

## Cross-References

- [`round-trip-contract-tests`](./round-trip-contract-tests.md) — sister rule for producer → on-disk-artifact → consumer pipelines. The schema-boundary rule is the RPC/tool analogue of the on-disk contract test.
- [`test-design-discipline`](../test-design-discipline.md) — broader test-shape guidance, including the "green unit tests aren't runtime readiness" line that this rule sharpens for the registration-vs-handler split.

<!-- Sections 109-136 below were relocated from test-design-discipline.md (formerly lines 1388-1600); section numbers are the parent page's. -->

## 109. A Hand-Rolled Harness's Own `_fail()` Must Raise, and the File Must Be Collectible

<!-- spec-backlink: run 2026-08-06-14h38, nugget c7-056 -->

A hand-rolled test harness (bespoke `_fail()`/`_check()` helpers instead of `assert` or a framework's raise-on-failure primitive) is only as good as its own failure path. The harness for `block-workflow-unmodeled-agent` had a `_fail()` that printed a message and continued rather than raising — so all 20 assertions in the file ran to completion and reported clean regardless of outcome. Compounding it, the file was named `*.test.py` rather than `test_*.py`/`*_test.py`, so pytest's default collection never picked it up either — the harness was invisible to the suite AND vacuous when run directly.

**Rule:** any hand-rolled harness helper that stands in for `assert` must raise (or otherwise abort the run) on failure, never print-and-continue — verify this by intentionally breaking one assertion and confirming the run reports failure, not just by reading the helper's source. Independently, confirm the file is actually collected by the configured test runner (pytest's default `test_*.py`/`*_test.py` glob, or the project's equivalent) — a harness that is both self-vacuous and uncollected fails silently on two independent axes at once, and fixing only one still leaves zero real coverage.

Composes with §31 (tests must assert positively, not just survive) and §14 (cumulative-sweep validation closes cluster-closure verdicts) — a harness invisible to collection never reaches either targeted or full-sweep signal.

## 110. A Command-Matching Predicate Is a Grammar Assumption — Fixture Every Grammar the Fleet Drives

**Anything matching command *text* — a guard regex, a hook's tokenizer, a policy allowlist — assumes a shell grammar, and no linter sees it.** ShellCheck and portability review scan shell we *write*; this is shell we *match*, and `r"rm -rf"` is portable Python.

Fixtures spelled in the grammar the matcher already understands cannot fail in the direction of the defect, so the suite goes green independent of coverage. A guard layer of 100 test files and 559 POSIX-idiom fixtures, carrying one PowerShell mention, misses `Remove-Item -Recurse -Force` at full green.

**Rule.** Every command-matching predicate carries at least one fixture in each grammar the fleet drives (POSIX and PowerShell), enforced by a suite-level check that fails when a predicate has fixtures in only one. The check is what survives; a per-guard obligation nobody enforces decays to whichever grammar the last author thought in.

**Assert the differential, not two independent verdicts** — independent assertions let a second-grammar fixture be added and quietly pinned to `allow`. A deny-on-match predicate denies one spelling iff it denies the other. A **default-deny allowlist inverts**: a benign command in the other grammar must ALLOW, since an allowlist fired against an unparsed grammar denies everything and confines the agent to nothing. Direction is per-predicate; backwards pins the defect.

The grammar case of §69 (same-author encoders and synthetic fixtures co-confabulate the wrong wire format) — the fixture and the code share one mind. Composes with §41: a differential added while a predicate is still single-grammar is expected red, and that red is the coverage signal.

**The same grammar-blindness shows up in a fixture keyed against a production stopped using.** A dedup keyed on `session_id` was tested against an archived ledger grammar that carries a full UUID, and passed — while every live handoff uses the current one-line-append grammar, which carries only a 4-12 hex abbreviation the comparison could never match, so the fix was inert exactly where it shipped. When a parser accepts more than one grammar, pick the fixture by what production WRITES today, not by whichever shape is easiest to hand-author; if both grammars are live, the test owes a case per grammar. The tell is a passing test for a fix whose defect you can still reproduce by hand.

## 111. Hook and Git-Fixture Tests Are In-Process by Default; a Subprocess Needs a Physics Justification


The motivating incident: `coordinator/tests` reached an estimated ~4,429 spawns across 98 modules and 122 git call sites, spawning once per parametrized case where one spawn per behaviour would have done — enough to crash live EM sessions sharing the machine. A prior correction excised 79 modules under PM direction; this plan restored their coverage spawn-free. The corpus now measures ~353 estimated spawns against a 354 budget, with zero fixture-construction git call sites outside a single named two-module allowance (see `coordinator/tests/_spawn_budget.py`).

That result holds only as long as the practice below is the default, not a one-time cleanup:

- **Hooks are tested in-process.** `coordinator/tests/_guard_harness.py`'s `invoke_guard` calls the guard's Python entrypoint directly and returns exit status, stdout, stderr, and envelope — an in-process rewrite need not drop any assertion channel a subprocess invocation used to give you. Reach for it before reaching for `subprocess.run([...guard script...])`.
- **Git *state* for a fixture is built as plain files**, via `coordinator/tests/_fake_git.py` — no `git init`/`add`/`commit` subprocess per test case. It also writes real committed history when a test genuinely needs one (`commit_files`), and that history is verified against `git fsck` so the shortcut is never mistaken for a source of undetected corruption.
- **Git *history* is read via `coordinator/tests/_git_history.py`** — a read-only, allowlisted (`log`, `rev-parse`, `show`) wrapper. Reading history is not fixture construction and does not need the plain-files treatment; it needs the allowlist so a read-only call site can never widen into a state-mutating one by accident.
- **Tracked-file enumeration parses `.git/index` directly** via `coordinator/tests/fixtures/hook-message-sweeps/population_scan.py`, rather than shelling `git ls-files` — verified equal to `git ls-files` output at 90/90 before it replaced the subprocess call sites that used it.
- **In-process by default.** Hook and git fixture tests run in-process unless the test's subject is the process boundary.
<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-24-091 -->
- **A subprocess inside a test needs a physics justification: the process boundary IS the thing under test.** Never convenience, never "it's simpler to shell out here." Volume is never physics either — spawning once per parametrized case where one spawn per *behaviour* would do is exactly the pattern that produced the incident this section documents.

Composes with §44 (bound every test run; never run a surface containing a known-hang "to verify") and §30 (slow tests masquerading as unit tests blow up default suites) — an unbounded subprocess count is a slow-suite defect with a machine-wide blast radius, not just a per-test one.

## 112. Frozen-Snapshot Assertions Rot Into False Coverage — Derive Expectations Live

Three independent instances surfaced in one day: a coverage gate reported COVERED from a frozen trail record spanning commits no reviewer could actually read; a cross-platform invocability gate checked only a frozen 120-file manifest snapshot, so 25 entrypoints added later were silently never checked; a test asserted a hardcoded 45-consumer count captured at write time, drifted to 31, and sat red-unnoticed. The common shape: an assertion pinned to a point-in-time enumeration reads as coverage while checking nothing current.

**Rule.** Gates and tests must derive their expectation set live — glob, sentinel-grep, structural properties — or cross-check the snapshot against a live derivation. A hand-frozen list, count, or range is acceptable only when the freeze itself IS the assertion (a migration-cohort pin, say), and that must say so in a comment. See §117 for the complementary case, where a frozen allowlist is the deliberate carve-out rather than the rot.

## 113. Golden/Fixture Hazards Invisible to Name-Based Sweeps — Corpus Location and Skip-Vacuous-Green

A filename sweep for `golden`/`fixture`/`snapshot` cannot see two failure shapes in the corpus itself. First: a suite parametrized over a corpus living in an untracked or machine-local location (a live repo's own `.git/`, say) is green-forever on the author's box and collects zero tests on a fresh clone or CI — the hazard is where the corpus **lives**, not what the fixture is named. Cheap residual check: `grep -l '\.git/'` over the test tree, then confirm each hit is a `mktemp`/`git init` sandbox rather than a live-repo dependency. Second: a fully-populated corpus can still pass vacuously when every entry skips or early-continues internally — count-of-entries-**reaching-a-real-assertion** is the stricter pin than count-of-entries.

**Rule.** When auditing a test corpus, don't stop at confirming the fixture files exist and are named right — confirm where they live (tracked vs. machine-local) and confirm the count of entries that actually execute an assertion, not just the count of entries enumerated. Composes with §112 (pin a term that does not derive from the corpus under change) and §14 (cumulative-sweep validation).

## 114. Exempt Test Data by Verified Non-Executability, Never by Directory Name

A bash-exclusion gate's `/fixtures/` substring marker silently exempted executable runner scripts that merely sat under a directory named `fixtures/` — a location-based data exemption rots into a blind spot the moment something executable lands in that directory. The fix keeps only content-verified rules: a `.expected` suffix, or a shebang contract verified at test time.

**Rule.** An exemption from a test-data or content gate must assert a **property of the file** — a verified suffix, a verified shebang, a verified non-executable bit — never the file's address (a directory name, a path substring). A location-based exemption is exactly as trustworthy as the assumption that nothing executable will ever be placed at that location, which nothing enforces.

## 115. A Case the Corpus Structurally Cannot Exercise Is Not Coverage — Label the Probe Synthetic

A parity sweep needed a case addressed to a repo this hub cannot structurally address inward — every real artifact here is addressed inward, so no such case can exist in the live corpus. The case was exercised against a synthetic file written outside the working tree and graded PASS — correctly, but only because the report said "synthetic-only" instead of folding it into the coverage count.

**Rule.** When a corpus cannot produce a case by construction, say so next to the grade. An unlabelled synthetic pass reads as real-world coverage the corpus never had; label the probe synthetic at the point it is reported, not just in a comment upstream of the report.

## 116. Green Unit Tests on Functions the Integration Never Calls Are False Confidence

An assembler passed 43 unit tests, but its `brief()` entrypoint never called the `compute_*` functions those tests exercised — dead code shipped green. The unit tests were correct about the functions in isolation; they said nothing about whether the integration wires those functions in at all.

**Rule.** Unit-test the WIRING (the end-to-end entrypoint's actual output), not just the leaf functions it is supposed to call. A dogfood or integration pass is the only net that catches unwired-but-tested code — a green leaf-function suite cannot distinguish "correctly called" from "never called." This is the general form of §20/§21 (a swappable-sink indirection needs a wire-up integration test): the sink case is one instance of a broader pattern, and any set of leaf functions an entrypoint is *supposed* to call needs the same wire-up check, sink or not.

## 117. A Deliberately-Frozen Allowlist Has Two Write Targets

An OSS publish allowlist was guarded by a frozenset asserted equal to two wiki rows — a deliberate freeze added after the seed silently drifted from 8 to 200 files. A reviewed, PM-stamped plan named three allowlist rows as its write targets and omitted the guard, so the chunk as specified would have landed red; it was caught only by grepping the config's git history at execute-time reconcile.

**Rule.** This is the complement of §112 (frozen-snapshot assertions rot): where the freeze IS the assertion — a deliberate carve-out, not rot — the freeze itself becomes a second write target that plan-authoring must enumerate. When a plan's write target is a config file, grep that file's recent history for a paired guard before pinning the chunk's write-files; an intentional freeze does not announce itself from the config side.

## 118. Make Two Co-Authored Surfaces Assert Against Each Other, in Both Directions

A wiki write-owner table and a JSON schema were authored by two concurrent chunks in the same wave. One chunk added a schema field the other's table had no row for — the classic silent divergence that surfaces months later as a reader's confusion. It failed loudly the same minute instead, because a third chunk asserted a both-directions setdiff between the table's field column and the schema's properties.

**Rule.** When two chunks jointly define one contract across two files, spend a third chunk on an assertion that the two agree — it converts a coordination hazard into a red test that pays out on its first run rather than someday. Prefer a setdiff in **both** directions; one-way coverage misses the extra-row case.

## 119. A Gate That Cries Wolf Fails the Same Way as a Gate That Lies

Three coverage-gate defects split evenly: two reported false COVERED (unreviewed code behind a green signal), one reported false UNCOVERED on every spinoff. The second reads as safely conservative and is not — a permanently amber gate gets overridden by reflex, and an override habit protects nothing.

**Rule.** When fixing or reviewing a gate, state both failure directions in the brief. A reviewer told only "do not let it pass bad input" will happily make the gate unusable in the other direction, and a gate nobody trusts is functionally the same as a gate that lies.

## 120. An Acceptance Oracle That Varies One Axis Cannot See the Other Axis Move

A differential oracle loaded an evaluator at two commits and diffed per-baton verdicts across five repos, returning a clean PASS — zero unattributable deltas — while a live over-clearing defect existed in the same corpus. The reason is structural, not a bug in the oracle: it varied the EVALUATOR against a FIXED corpus, and the defect came from the CORPUS moving under a fixed evaluator — a migration rewrote prose gates out of the field the evaluator keys dominance on and into a field documented as inert. No number of evaluator commits could have surfaced that.

**Rule.** When building any differential or A/B oracle, enumerate what is held fixed and ask what happens if THAT moves. If the pinned thing can change in production — a corpus, a config, a schema, a fixture set — it needs its own axis, or the report must state the blind spot in the verdict so a reader cannot mistake a scoped PASS for an unscoped one. A differential check silently defines its blind spot as whatever it holds fixed.

## 121. An End-to-End Test Can Pass Through a Different Code Path Than the One It Names

A test that drives a whole pipeline and asserts only the final verdict cannot tell you WHICH branch produced that verdict. A commit-reality evaluator routed to an ordinary candidate-matching path whenever the ship commit's subject shared enough derived tokens with the handoff's scope — silently bypassing the explicit-ship-claim function the test was meant to cover. The test would have passed with that function's fix entirely reverted: a false green in the regression net, not merely a weak test.

**Rule.** When an end-to-end test exists to pin ONE branch of a multi-signal function, assert something only that branch emits — an evidence string, a marker constant — in addition to the outcome. Verify by spying on the target function or by mutation: if the test still passes with the fix reverted, it is not testing the fix. Telling future authors to choose non-colliding vocabulary is not a remedy — it is discharged by the author remembering, and it takes only two authors in one session to demonstrate how well that works. Composes with §1 (spike pass-conditions must match the actual wire path).

## 122. Semantic-Assertion Tests Cannot Catch Serialization-Fidelity Loss — Assert on Raw Text

A writer that parses a structured block, mutates a field, and re-serializes the whole block will silently destroy comments, block-scalar formatting, and quoting. Tests that re-parse the written file and assert on field VALUES pass under that defect by construction — the values are exactly what survives. A round-trip destroyed hundreds of lines of a real document and auto-pushed it, exit 0, with every writer test green, because every one re-parsed and checked disposition fields; a sibling test asserted only dump-to-dump stability, which also passes under the bug by construction.

**Rule.** Where a round-trip is a design risk, the regression net must be textual — line counts, verbatim comment survival, block-scalar markers still present — not values re-derived from a re-parse. A stability test (dump→dump byte-identical) is not a substitute for a fidelity test (source→dump). When reviewing or authoring any writer that reads a fenced/structured block and writes the file back, ask what the test asserts ON; if every assertion routes through a re-parse, the fidelity net is missing regardless of test count.

## 123. Two Components Each Correct by Their Own Spec Can Be Jointly Break-Class

A corpus migration moved human prose gates out of one field and into another, exactly as its own translation rules required. A downstream resolver keyed prose-dominance on the first field only and documented the second as "inert by construction" — also exactly as specified. Each component passed its own tests. Together they cleared a baton whose only gate was a real, unresolved blocker. No fixture caught it because no fixture spans two components' specs, and a differential oracle covering the same corpus missed it because the defect lived in the seam rather than in either side. It was found only by reading two independent reports against each other and refusing to accept that one's PASS explained the other's red-flag number.

**Rule.** When two artifacts change in one session and one writes a field the other reads, stop and ask what the reader does with the writer's new output — do not infer safety from both sides being green. Treat contradictory signals from two reports as a finding to reconcile, never as one report explaining the other away; the reconciliation is where seam defects surface. A seam defect between two individually-correct, individually-tested components needs a fixture that spans both specs, or a cross-check of independent reports against each other — neither side's own green carries any information about the seam.

## 124. A Guard That Measures a Reconstruction of the Payload Reports Safety It Never Checked

A budget test summed raw source content and read green while the real emitted JSON envelope was already over the limit. The guard measured a re-derivation of what it assumed the payload would contain, not the artifact that actually crosses the channel.

**Rule.** Assert on the ACTUAL artifact that crosses the channel — invoke the thing and measure its output — never on a re-derivation of what you think it will contain. A vacuously-passing budget or size guard is worse than no guard, because it reports safety it never checked.

## 125. Put the Preservation Audit in Different Hands From the Deletion, and Check Distinctness Not Count

A restructure deleted a provenance comment outright; the raw grep count still read the same total because another comment had been duplicated into two files, backfilling the vacated slot. A count-only gate passed it. An independent auditor — a different agent from the one that did the deleting — caught both the loss and the masking.

**Rule.** Assert DISTINCT items against a pre-extraction inventory, never a count against one. And never let the agent that removed content certify that nothing was lost — the preservation audit belongs in different hands from the deletion, or a duplicated item can silently backfill a deleted one's slot under a count-only check.

## 126. Verify a Gate Actually Enforces Before Speccing a Fix to It

A gate that prints HALT is not necessarily a gate that halts. A review-coverage gate computed a mechanically-trustworthy verdict and then relied entirely on an EM reading the word HALT and choosing to stop — no op, hook, write guard, or dependency edge consumed its nonzero exit. A spinoff handoff spent over a hundred lines on solution shapes for the gate's permanent UNCOVERED tail before anyone asked whether the thing being fixed was load-bearing at all; it was not.

**Rule.** Before speccing a fix to any gate, guard, hook, or check, spend one command establishing whether it structurally enforces — grep for a consumer of its exit code, a dependency edge from the gated action, a hook registration, or a write guard. Trace the exit code to a consumer, or find there is none, before enumerating solution shapes. An advisory oracle and a hard gate have different failure modes and deserve different fixes: an oracle's defect is signal quality, a lock's defect is blast radius.

## 127. A Test That Constructs Its Own Input Cannot Detect That the Real Producer Is Broken

A hand-built fixture validates the SHAPE of a record; it says nothing about whether anything on the real path ever produces that shape. Observed twice in one session across two unrelated subsystems: a contract entity gained a required field, with a test asserting a dict missing that field fails validation — the test passed, but the real producer that builds those records was in a different module, was never touched, and never set the key, so every real emission was schema-non-compliant while the test proving the field was required was the same test that made it look covered. Separately, a citation checker's exclusion set was tested by calling the exclusion predicate directly on untruncated literal strings — every exclusion test passed, but the extractor that feeds the predicate truncated its input first, so end-to-end the exclusions did not apply at all. Both were caught by a reviewer reading code, not by a suite.

**Rule.** When adding a REQUIRED field to a record, or a filter that another component feeds, the acceptance test must run the real producer end-to-end and validate its actual output — not construct the record itself. For a contract field, assert that a record built by the production collector round-trips through validation; for a predicate, assert through the extractor that feeds it, in the real input format, not by calling the predicate directly. Keep the unit tests too — they localize the failure — but never let a hand-built fixture be the ONLY coverage of a seam, and never cite a green fixture-based suite as evidence a field is emitted; check the producer. This is distinct from §86 (a test invoking a local reimplementation instead of the real function): here the function under test is real, the gap is that nothing verifies the *producer feeding it* actually constructs the shape the fixture assumes.

**The gap is sharpest when the SAME author writes the code and the test in one pass, for a boundary the author does not control.** A suite authored beside its implementation cannot witness a wrong assumption about an external contract — it inherits the assumption and reports green, with real assertions and real coverage of the fabricated shape, and zero coverage of whether that shape is what the runtime actually delivers. The tell is a test that BUILDS the input it asserts on for a hook payload, a webhook body, a tool-call envelope, or an API response fixture — coverage of a fabricated shape is worth nothing at that seam. The discharge is one live probe, not more unit cases: drive the real surface with a real payload and assert the observable side effect. Concrete instance: a hook latch read `tool_input["command"]` for the Skill tool, whose real input schema is `{skill, args}` — `"command"` belongs to a different tool entirely — and the mechanism was inert in production while its author-matched tests stayed green throughout; only executing the hook with a real `{"skill": ...}` payload surfaced that it never latched.

## 128. A Version Bump Can Silently Disarm the Boundary Test That Guards It

A test whose fixture hardcodes "one past the current version" as its out-of-range value stops testing anything the moment the real version reaches that number. Bumping a schema's major version can make a sibling repo's hardcoded "newer than the schema major" fixture equal to the schema's own new major, so the gate it named goes unexercised — and it still passes, because a no-op assertion passes. Nothing fails loudly; the test just quietly stops being a test.

**Rule.** Boundary tests that encode an absolute version rather than a relative offset decay into no-ops on the exact change they exist to guard. When bumping a version that any gate compares against, grep the test corpus for the literal new version string before landing. A hit inside a fixture that means "out of range" is a disarmed test — re-anchor it (bump the fixture, or derive it from the schema at runtime) in the same commit as the bump.

## 129. Probe a Guard Against the READ Side's Matching Semantics, Not the Guard's Own Spelling

A sentinel-gated guard has two halves that must agree on what counts as the same file: the write guard that refuses to create the sentinel, and the read check that decides the sentinel is present. Probing only the write guard, using the exact name the guard's own source spells, confirms the case the author already had in mind and nothing else. Two bypasses survived exactly that probe set: case variance round-tripped into a live override because the write guard compared basenames case-sensitively while the read side used a case-insensitive filesystem check; a symlinked write reached the real sentinel because one hook resolved its target and its sibling did not, though both called the same shared helper. Both were found by a reviewer enumerating evasions against the read side, not by the probes, and not by 46 passing tests.

**Rule.** Before trusting a sentinel-gated guard, read the code that consults the sentinel's presence and enumerate what IT treats as the same path — case folding, symlink resolution, normalization, filesystem behaviour — then probe each of those forms against the write guard. The read side is where the actual grant happens, so its matching semantics define the real attack surface; a guard and its reader that disagree about identity is a hole that no test of either half alone will show. Where two guards share a helper, verify each call site actually inherits the hardening rather than assuming the factoring delivered it.

## 130. A Case-Collision Fixture Written Through the Filesystem Silently Collapses on macOS/Windows — Build Through the Git Index

A red-case fixture for a case-collision detector created `Readme.md` then `readme.md` via ordinary file writes; the authoring host's case-insensitive filesystem collapsed them into one file. The fixture could never fail, so the detector it was meant to prove was never actually tested — green, with zero real coverage.

**Rule.** Build the fixture through the git INDEX rather than the filesystem: `git hash-object -w` to create the blobs, then `git update-index --add --cacheinfo <mode>,<sha>,<path>` for each casing. The index has no case-folding, so both entries exist regardless of host filesystem semantics, and a detector enumerating via `git ls-files` sees exactly what it would see on a case-sensitive CI box. This generalizes past case-collisions to any fixture whose subject is a filesystem property the authoring host does not share — symlinks, the exec bit, reserved device names, over-MAX_PATH paths — where the filesystem refuses or silently normalizes what the fixture needs. Any fixture asserting a filesystem-level property must first assert the fixture MATERIALIZED (count the entries, check the mode) before asserting the detector's verdict on it; if the property cannot exist on the authoring host, construct it in the git index instead of on disk.

## 131. A Conjunct on an Undeclared Field Makes a Gate Unreachable, Not Wrong

A governance predicate was implemented as "has-approval-block AND schema-version-at-or-above-floor," reading the version from the artifact's own frontmatter. Measured against the live corpus, zero of the repo's plans carried that field at all, and the schema that actually matched those plans didn't declare the property. The predicate returned false for every artifact in the repo, including ones that should have been governed — the write-guard's deny never fired, the check no-opped, and the mechanism it existed to replace kept running unchallenged. Worse than shipping no gate: a reader cannot distinguish "governed and passing" from "governance never turned on." Neither repo's suite could see it, because every fixture on both sides set the version explicitly, so the conjunct was satisfiable in test and unsatisfiable in life. The same shape recurred as a mutual-exclusivity test over a guard pair that passes when NEITHER sibling fires — a new corpus payload for a new branch proves nothing on its own, and an unwired branch goes green.

**Rule.** When a gate's predicate conjoins a condition on a field, measure how many artifacts in the LIVE CORPUS carry that field before trusting any test result about the gate — a passing suite proves the branch works when reached, never that it is reachable. Prefer a single-bit discriminator and treat an added required conjunct as a reachability risk to be justified, not free safety. Pair any "at most one of N handlers fires" assertion with a positive assertion that the specific handler DOES fire, or a dead branch is indistinguishable from a correct one.

**The same unreachability shows up one layer earlier, gating on OPTIONAL input rather than an undeclared field.** A gate guarded on an optional/nullable parameter self-skips in production the moment no real caller happens to supply that input — "the gate exists and its function is unit-tested" is false comfort, because an optional-input guard converts "gate present" into "gate dormant" the instant wiring is incomplete. For any gate guarded on optional or nullable input, add a test that exercises the END-TO-END CLI/production invocation path, not just the gate function with the input hand-supplied, and grep every real caller to confirm at least one actually passes it.

## 132. A Gate Can Report Green Without Ever Implementing the Criterion That Made It the Gate

A plan folded eight hook processes into two, gated by a golden differential harness driving a payload corpus through both the legacy scripts and the new engine and asserting they agree. The plan named one property as the gate's whole point: the legacy path can emit a deny AND coexisting advisories for one payload, while the folded engine emits at most one envelope, so the harness had to MEASURE which advisory gets dropped per payload rather than assume the loss away. The harness ran green at 34 passing, correctly refused a retirement while guards still diverged, and the registrations were retired on its authority. Partitioned review later found the named property had never been implemented: every row drove exactly one legacy script against the full engine, a shape that can never construct the SET a real multi-process dispatch emits, so no row could have measured a collapse. The harness was a real differential and a real gate — it tested a different, easier property than the one its own spec named, and "34 passed" could not distinguish the two. A second instance in the same session: when the cutover deleted the legacy scripts, the harness lost its comparison leg and degraded to skipping most of its rows, still exiting green.

**Rule.** A passing suite answers "did the assertions I wrote hold," never "are the assertions I wrote the ones I promised." Where an acceptance criterion is stated as a specific property (a SET comparison, an exact count, a named behavior), verify mechanically that the harness's own rows exercise that property — count what each row actually invokes or measures — rather than trusting the harness's designation as "the gate." A harness that has demonstrably blocked something once reads as trustworthy in general; that inference does not hold for the specific criterion nobody checked.

## 133. When Optimizing a Safety Mechanism, the Benchmark Must Assert the Deny Still Fires

Profiling a bash-guard hook turned up an apparently excellent win — skipping Python's `site` import cut a large fraction of the call's latency, reproducible and stable. It was a silent fail-open: with the site directory unreachable, a dependency failed to import, the guard engine raised, and the hook's deliberate fail-open exception handler returned ALLOW instead of the correct DENY. The timing number was real — the hook genuinely ran faster, because it had stopped doing anything — and every repeated measurement would have kept confirming the "improvement."

**Rule.** A performance benchmark measures how long something took and nothing else; for a guard, hook, validator, or any check whose success case is silence, that is exactly backwards — the fastest possible implementation is the one that does nothing, and it is indistinguishable from a well-optimized one on the only axis being measured. Pair every latency measurement of a safety mechanism with a verdict-parity check (run the must-deny set and confirm it still denies), not the timing method alone. A slower number prompts investigation; a faster number is accepted and shipped, and the optimizer is actively looking for the largest delta available — which disabling the mechanism produces.

## 134. An Unrun Guard Hides Its Own Defects, and the First Run Is a Bug-Finding Event

Several tripwire guards were provisioned into a tests directory that the repo's configured fast-tier runner does not collect — files present, listable, invoked by nothing. An audit would have found well-written tripwires and concluded the class was covered. Relocating them into the directory the runner actually collects made them run for the first time, and the first run immediately failed: an unbounded drive-letter pattern had no boundary before the letter, so it matched the "s" in `https://` as a one-letter Windows drive and every tracked URL in the repo reported as a foreign-platform path. The same unbounded pattern was live in a deny hook that deliberately advertises no override — so it would have denied any legitimate write carrying an `https://` endpoint, with no in-harness recovery.

**Rule.** Provisioning and registration are separate acts, and only the first is visible — a guard copied into place has a filename, a docstring, and passing tests when run by hand, so the gap between existing and running is invisible to any review that doesn't specifically check which runner collects it. Provision a guard where the configured runner already collects it rather than adding a registration step that can drift. Where no existing runner can reach the location, add a meta-check that reads the runner's own configuration and fails if a guard tree sits outside the collected scope, and verify that meta-check bites by planting a misplaced file. Treat the first real run of any newly-wired guard as a bug hunt, not a formality — and test every deny-guard on its passing side too, asserting it stays silent on legitimate input that resembles what it blocks, since the untested half is the one that wedges people.

## 135. Green Tests After a Scripted Test-File Edit Can Mean the Assertions Were Deleted

A test file is the one place where a passing suite is not evidence the edit was correct — removing coverage always makes the suite greener, never redder. A scripted edit that locates its endpoint structurally (slicing from a start marker to the next blank line) can silently swallow assertions that happen to sit inside the guessed span; the suite stays green throughout, because a deleted assertion cannot fail. Diffing catches this; running the suite does not.

**Rule.** After any scripted or multi-line edit to a test file, read the diff for REMOVED lines before trusting a green run — `git diff -- <file> | grep '^-'` is the cheap check. Prefer anchored replacement of an exact known string over slicing to a structurally-guessed endpoint; if a span-to-endpoint edit is unavoidable, assert the expected line-count delta as part of the edit.

## 136. A Red Test May Be Red on Purpose — Read the Marker Before the Number

A failing assertion carries a number and a marker, and the number is the half that looks like
evidence. Three non-defects were each reported as a blocker before the marker was checked:
`@pytest.mark.designed_red` on a brightline-ceiling test ("601ms against a 500ms ceiling") was
reported as a budget breach — the test is decorated `designed_red`, its own class docstring says
the AC is unmet as specified, the failure output IS the worklist, and it goes green only when the
shape changes, not when someone tunes it; it had been red on purpose for days. A git-call scaling
test failed once and passed on the very next run under `pytest-randomly` — a single run was reported
as "a per-row git spawn that crept in" before a second run showed it was noise. A table of rows a
sibling repo's move had left behind was called stale residue driving nothing — the rows were live,
applied to every target the store publishes, and kept a private repo name out of an OSS mirror;
deleting them would have leaked it.

**Rule.** The number answers "what was measured." The marker answers "is this failure news." Only
the second licenses a report. In a corpus that deliberately keeps standing-red evidence
(`designed_red`, `xfail`, shrink-only baselines, `known_red_count`), a red test is not prima facie a
regression. Read the decorator and the class docstring before the assertion line; run a suspect
failure twice before calling it a regression; and for anything a publish transform or a relocation
touched, verify the current wiring rather than the historical fact you remember.
