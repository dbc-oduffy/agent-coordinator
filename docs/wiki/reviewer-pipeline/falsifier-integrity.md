---
title: Falsifier integrity
description: Why the instrument that reports success gets its own static reader, what that reader may see, and the construction tells that catch a falsifier lying about what it verified.
created: 2026-09-07
---

# Falsifier integrity

A hands-off run has no human who disbelieves a green. Its falsifier is the only signal, so a
falsifier that cannot report red converts from an annoyance somebody catches into the run's
authoritative verdict.

An audit of our own hands-off baton chains classified about 8 percent of continuations as
`INSTR-BROKEN` — the verifier itself was wrong. It is a qualitative read
across about 150 handoff bodies, sufficient to rank a taxonomy and not to four significant figures,
and the audit says so. The audit calls the class **pre-detectable**: the defects are readable in the
instrument without running it. That is what makes a static review tractable at all.


## The blinding decision

`coordinator/agents/exit-criterion-falsifier.md` § What You Are Given — and What You Are Never
Given is a denial list, and that prompt states outright that the denial list is the mechanism. The
instrument sees the prime exit criterion's statement and the repo. It never sees the AC table,
chunk bodies, or the task spine.

**The conflict.** A reviewer given the ACs so it can judge whether the falsifier aims at the right
thing has re-opened the channel the denial list exists to close. *"It is a different agent"* is not
a defence: the review's findings go back to the instrument, so the finding is the carrier. An
un-blinding one indirection removed is still an un-blinding, and it is worse than the direct kind
because nothing in the instrument's own prompt records that it happened.

**The decision: NARROWING, taken.** This is a narrowing recorded as a decision, not a design that
reconciled the two.

> **The input-subset invariant.** A review whose findings may be fed back to an instrument must
> see no more than that instrument was allowed to see.

The reviewer's input set is the falsifier's own permitted inputs plus the falsifier's own report.
Blinding survives by construction rather than by convention: a reader that never saw an AC cannot
leak one, however its findings are applied.

### What the narrowing gives up

**Aim relative to the plan's ACs and spine** — *is this instrument pointed at what the plan
actually promised* — is not catchable under this invariant and is not claimed. It stays with the EM
who owns the criterion's wording, and with the first-chunk re-check: a FALSE baseline proves only that the criterion does not hold
today, not that the instrument could recognise it holding, and only an implementation supplies
the third thing, the fit between instrument and a world neither document contained.

### What it does not give up

The falsifier's output contract already carries `expected_when_true` — the aim, stated from the
criterion's own words (`exit-criterion-falsifier.md § What You Produce`). Aim **relative to the
criterion** is therefore inside the input set and is reviewed in full. Only aim **relative to the
ACs** is surrendered.

That is a much smaller loss than the open item assumed, and it is the reason the fallback is a
defensible design rather than a shrug. It is also why the invariant runs the same direction as the
other cheap-and-composable-beats-expensive-and-irreversible calls: un-blinding to catch
aim defects is irreversible in practice, because no later edit can prove an instrument was not
shaped by a finding it already received.

## Why a separate reader, and why it is not un-blinded

The cheaper shape is a self-check appended to `exit-criterion-falsifier`'s own prompt. It is
rejected on one ground: an instrument is not an independent reader of itself, and the author of a
matcher is the person least able to see that its scope is wider than its claim. The delivered shape
— a separate reader holding the same denial list — is the cheapest shape that is still independent.

`coordinator/agents/exit-criterion-falsifier.md` is unchanged by this work. Its inputs are not
widened; no field is added to its output contract.

## The four tells

Each of (a)-(d) is decidable from `{criterion statement, falsifier record, repo}` — the reviewer's
blinded input set. Each names the token the reviewer reports.

### (a) `SCOPE-WIDER-THAN-CLAIM`

**Tell.** The criterion's own words bound a region — a symbol, a function, a file region, a record
kind, a branch. `how`'s matcher operates over a strictly wider region and never narrows to the
bounded one. It then passes by construction: the wider region contains something that matches
whatever the claim is about.

**Detection.** Name the region the criterion bounds. Name the region `how` reads. Compare. `read ⊋
claim` fires this tell.

**Worked example.** A classifier that discharged an acceptance criterion was laundering coverage
gaps: it matched its marker against the whole file text, so it shadowed its own failure bucket.
The check laundered the gap it existed to find.

**The same comparison, other direction.** `read ⊊ claim` is the mirror defect and the same
computation catches it: a `*.py`-only grep once silently left 14
files `UNEXAMINED`. It yields false negatives rather than passes-by-
construction, so it is reported under the same token with the direction named.

**Discriminator** against the declaration-level falsifier (one that establishes a claim about
behaviour by reading declarations, an enum line or a phase title):
that one reads the right *region* at the wrong *depth* — declarations standing in for behaviour.
This one reads the wrong region at any depth.

### (b) `CANNOT-PRODUCE-A-RED-RESULT`

**Tell.** No world exists in which `how` yields the criterion's negation.

**Detection**, three sub-shapes:

1. `expected_when_true` and `baseline_output` are not distinguishable — the instrument's two poles
   have collapsed, so no output tells them apart.
2. `how` runs against a fixture whose scale cannot exercise the property the criterion is about.
3. `how` constructs its own input in a way that guarantees the match.

**Worked examples.** A measurement ran against a one-entry fixture index (real: 37,334 entries),
so the dominant cost was invisible at n=1 by construction — sub-shape 2, and the phrase *by
construction* is the author naming the defect while shipping it. Sub-shape 3 is the
token-injecting falsifier under (d), below.

**The other pole.** An instrument that cannot go *green* is the same defect facing the other way,
and it is already documented: a FALSE baseline establishes that the criterion does not hold today
and says nothing about whether the instrument could recognise it holding.
The reviewer reports both directions under this token.

### (c) `WRONG-DENOMINATOR`

**Tell.** `how` produces a count, ratio, or coverage figure whose population is not the population
the criterion's words name.

**Detection.** If `how`'s output is a count or a ratio, the record must name the population and how
it was enumerated, and that enumerator's scope must equal the criterion's. An unnamed denominator
is the tell on its own — a figure whose population nobody stated cannot be checked against the
claim.

**Worked example.** A scale figure was measured on a corpus 90x the size of the real one.

### (d) `VERDICT-NOT-WIRED-TO-EXIT-PATH`

**Stated intent-free, which is what makes it cheap.** *The instrument computes a pass/fail value
that no branch of its exit or report path consumes.* Nothing in that sentence refers to what a
given falsifier is for — which is precisely why one detector serves three consumers and why it is
affordable on every plan.

**Detection.** A dataflow question over `how`'s text: locate the assignments producing a verdict
value; locate the exit path (exit status, the reported verdict line, the printed conclusion); if no
path runs from the former to the latter, fire.

**Instances — unverified peer relay.** Two relayed peer reports, not our own measurements, and
cited that way wherever they are used:

- A plan's falsifier injects a token into its own fixture and goes green regardless, while the
  primitive it claims to verify can never fire.
- A release-gates falsifier computes a shim verdict it never feeds into its exit code.


Two repos arrived at the same tell independently, within a day of the baton-chain measurement. That
convergence is why the check is stated intent-free rather than per-falsifier.

## More construction tells, wider in scope than the blinded reviewer's input set

(e), (f) and (g) below are the same class of defect — a construction property that makes a "green"
meaningless before anything is ever run — but neither is decidable from the reviewer's narrow
`{criterion, falsifier record, repo}` input alone, and neither is wired to
`instrument-can-report-red.py`'s shared surface. They belong on this page because they are the
same *shape* of finding at authoring time: ask what else would make this pass, and whether the
thing that was "verified" is the thing that will actually run.

### (e) `VERIFIED-AGAINST-A-PROXY`

**Tell.** A spec's join, fingerprint, or reproduction was verified against a stand-in for the real
data or the real tree shape — a throwaway repo, a one-line pseudocode join, a hand-picked fixture —
and the proxy differs from production in the one dimension that decides whether the check even
constructs. Depth of reasoning around the spec does not help; the defect sits inside the part that
was "verified."

**Detection.** Before trusting a spec's check, run its join or its reproduction against the real
corpus once and count the hits. If the count is absurd (near-zero, or near-total), the spec is
wrong — cheap to find before a green test suite forms around it. For a reproduction specifically,
check that its directory/tree shape matches the deployed one: `git status` collapses untracked
entries to the shallowest untracked directory, so a fingerprint reproduced at repo root (`new.txt`)
can silently fail to match the same fingerprint at a real nested path
(`outbox/sent/<memo>.md`) — the flat proxy never exercises the collapse the nested case
depends on.

**Worked example.** A tracking guard's join-key leg asserted `sent/<topic>.md` is tracked at HEAD
for every ledger row — reads as obviously correct, and the ledger records no sender-side path field
at all: `<topic>` doesn't map to a filename by any consistent rule, so the leg would have reported
about an eighth of all rows as false orphans with the few real ones indistinguishable inside
them — a check that fires constantly and means nothing, worse than one that under-fires. Shipped
instead: derive the set from git history directly (a path git once tracked under `sent/` and does
not have now is either relocated or lost, and nothing else) — sound, self-contained, and it
catches every real one. The same spec's phantom-fingerprint reproduction was pasted in with a verified
transcript and still failed for the reason above: it ran flat, production is nested.

**Rule.** A reproduction is evidence about the shape it ran in, not the shape you deploy into.
Two minutes spent running a spec's join against the real corpus, once, before implementing it, is
the entire saving.

### (f) `WOULD-PASS-EVEN-IF-THE-MECHANISM-NEVER-RAN`

**Tell.** The check goes green both when the property it claims to test holds, and when the
mechanism under test never ran at all — command-not-found, an unreachable module, a probe answered
before it reaches the code path, a dead port, streams merged so a line could have been eaten. It
reads as coverage and is not, because it is measuring availability of a result rather than the
behaviour the result is supposed to be about.

**Detection.** Ask what else would make this pass. If "the mechanism never ran" or "the subject is
not the kind of thing this tests" are among the answers, the check is not about its stated
subject. For a timing loop specifically: a fast failure times exactly like a fast success (a
`ModuleNotFoundError` measured at 73ms sat next to a real reading and looked like it refuted a
peer's result; a real success below the clock's resolution reads the same as nothing having run) —
a timing loop without a verified-succeeding control leg measures nothing.

**Worked examples.** A grant-expiry test back-dated `granted_at` past the writer's own tolerance so
no file was ever written, and compared an absent read to an absent read — always green, never once
exercising an expired grant, through a full review and a criterion falsifier, and it was the sole
evidence for a safety property asserted to a peer repo. A fail-open HTTP hook probe's dead-port leg
alone proves nothing: an unregistered hook and a hook that fails open produce identical transcripts,
and only a live-server control leg beside it carries the finding. A regression probe verified with
`--help` passed on patched and unpatched code alike, because `--help` is served before the buggy
`parse_args()` call is ever reached. An identity-leak assertion (the rendered citation must not
contain the account name) also passes when the resolved path falls outside the collapse domain and
renders absolute, so pin it with a non-vacuity assertion that the render actually collapsed.

**Rule, and how it extends past checks.** For a parity or regression test: pin a failing leg
**in the test itself** — assert the pre-fix shape is red, in-suite, beside the assertion that the
post-fix shape is green — never perform the failing-leg check once at authoring time and trust it
stays true. Assert per case, not on a sample: two probes disagreeing with each other means a sample
of one certifies whichever you happened to pick. The class is wider than tests: a manufactured
"design property" can be a defect wearing a correct-sounding explanation nobody questioned because
the story already fit, and a guard that is present, registered, and reviewed can still never be
consulted (a PreToolUse hook failing open silently on connection refusal disarms every guard behind
it, with no denial, no stderr line, no envelope field). What catches all of these is not care or
review — several had passed review — it is declining to take somebody else's word and re-running
the claim yourself.

### (g) `ORACLE-AND-FALSIFIER-DIFFER-IN-ARGUMENTS`

**Tell.** `how` invokes the acceptance oracle with a different argv than the criterion, or none,
relying on defaults. **Rule.** `how` uses the identical argv
(`A-REMEDY-ROUTES-TO-AN-AGENT-ALLOWED-TO-RUN-IT`). Sharing the argv does not share authorship:
the falsifier stays blinded to the ACs and the spine.

## What the shared surface must answer

Tell (d) is **one** callable surface with three consumers — this review, the pre-review premise
check (`coordinator/agents/premise-checker.md`, question class 4), and the blitz-convergence
corpus. It is `coordinator/bin/instrument-can-report-red.py`, authored separately and
consumed here. This review implements no dataflow walk of its own.

Its contract, as landed: `verdict_reaches_exit(source, filename)`, or the CLI over file paths with
`--json`. One `ast` pass, stdlib only, zero subprocess, and it never executes the instrument it
reads. Its verdicts, most severe first: `UNCHECKABLE`, `NO_EXIT_PATH`, `CONSTANT_EXIT`,
`SEALED_EXIT`, `ARMED`.

**How it reaches the reviewer: as a brief field, not as an instruction to go compute it.** The
phase runs it and passes `can_report_red_report`, naming the on-disk JSON — the shape
`A-COMPUTED-ARTIFACT-REACHES-A-REVIEWER-AS-A-BRIEF-FIELD-NOT-AGENT-PROSE` establishes and this
seam extends rather than re-invents. It is also what keeps the reviewer `read-only`: a reader that
could run the instrument it is judging would, and the verdict would then rest on one run instead of
on construction.

One of its own limits is load-bearing for how the reviewer reports:

- **A computed value that only reaches a log is not a verdict this surface claims on.** A script
  may legitimately compute a boolean it merely logs, so the surface reports only the shapes where
  the status provably cannot move — and a finding that resolved CLEAR on every real instrument it
  saw is a finding that trains readers to skip the ones that do not.
- **It reads Python.** An instrument in another language, or a described manual check, yields
  `UNCHECKABLE` or has no code to walk at all. Neither is a defect for that reason; the reviewer
  reports `UNREVIEWABLE` or `N/A` and names which.

## Where the review runs

**`/mise-en-place` § Pre-Dispatch Verification**, one dispatch per plan-sourced item whose
frontmatter carries `prime_exit_criterion.falsifier`.

It is **not** an entry-gate predicate: agent judgment does not belong in a set of boolean disk
queries.
The class was moved, not cut.

Pre-Dispatch Verification is already a per-item, static, pre-queue agent pass that annotates or
drops items before Phase 2 sequences them. This is the same shape aimed at a different question, so
it is an amendment to an existing phase rather than a new one. Phase 6 is too late: a construction
defect found after the run has trusted the green is a post-mortem.

**Inputs the phase marshals** — the reviewer never opens the plan:

| field | source |
|---|---|
| `criterion` | `prime_exit_criterion.statement`, verbatim |
| `how` | `prime_exit_criterion.falsifier.how`, verbatim |
| `baseline_output` | `prime_exit_criterion.falsifier.baseline_output`, verbatim and untrimmed |
| `expected_when_true` | `prime_exit_criterion.falsifier.expected_when_true`, verbatim |
| `baseline_ref` | `prime_exit_criterion.falsifier.baseline_ref` |
| `can_report_red_report` | on-disk JSON path — the phase runs `"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/instrument-can-report-red" --json` (PowerShell: `& "$env:COORDINATOR_SETTINGS_HOME\bin\instrument-can-report-red.exe"`, same arguments) over the instrument and passes the path, never the instruction |
| repo root | the tree the instrument reads |

A plan with no `falsifier` sub-object is not reviewed and is not a finding here. Whether it should
have one is the certification bar's question, not this reader's.

**Verdict:** `SOUND` | `BROKEN` | `UNREVIEWABLE`, naming the tell. It reports; it never refuses.
A `BROKEN` item still executes: the verdict is advisory, and it withholds only the terminal
judge's self-stamp of `implemented`, sending close-out to the EM re-judge route
(`terminal-judge.md`). The falsifier feeds the judge, so a weak one discounts the judge, never the
work. The emitted Workflow is the one reviewer pass; an EM pre-pass is a second draw from a
non-deterministic reader and is not run.

## How the falsifier is specified and authored

Reasoning behind the instrument the reviewer above reads.

**Why it exists.** A plan's own falsifier read enum declarations and phase titles and went green
while the criterion it certified was defeated in classification logic it never looked at. That
declaration-level failure is the incident the rulings below answer.

- **Not the retired acceptance oracle** (PM-ruled). It differs on five axes at
  once: cardinality (one observation per plan, not per AC row), typing (EM-chosen form, no typed
  cells), chooser (the EM, not the schema), judge (a human reading a delta, not an exit code), and
  target artifact (a plan field; the AC table stays optional and ungated). Typed falsifier cells or
  a gated AC table cross the line.
- **Authorship** (PM-ruled). A dispatched Sonnet writes the falsifier; an artful
  one graduates into a test on delivery instead of being discarded.
- **Denial list.** The author gets the prime exit criterion and the tree, never the ACs,
  chunk bodies, or task spine: a falsifier derived from the ACs measures the ACs.
- **Comparison.** A hash comparison, not string equality. Normalize line endings and
  per-line trailing whitespace first; store a hash plus a short excerpt. Unequal means delta means
  PASS, so a line-ending artefact would otherwise produce a spurious green.
- **Promotion is an outcome, not a gate.** `promotion: not-applicable` with a reason is
  accepted; promotability never gates the stamp.
- **The escape hatch.** A named value, never `falsifier: optional`, kept distinct from the
  size carve-out: two doors out of one obligation is how a required falsifier becomes optional.

## Operator-only falsifiers

Some falsifiers cannot run unattended by design: a billable smoke that needs a human at a real
terminal, a hardware act, a third-party console. No judge can observe them, so without a declared
route the criterion reads `indeterminate` forever and the plan never leaves `executing`.

**Declare it at plan time:** `prime_exit_criterion.falsifier.mode: operator` (absent means
`automated`). A mode set after execution is a retrofit and does not qualify.

**Close it with an attestation:** `prime_exit_criterion.operator_attestation`:

| Field | Value |
|---|---|
| `artifact` | repo-relative path to a committed audit record of the run |
| `attested_by` | session id that recorded it |
| `verdict` | `pass` \| `fail` |
| `ran_against` | commit SHA the run exercised; must resolve to a commit |

`review-stamp` treats `indeterminate` as `met` only when the mode is declared `operator`, the
artifact resolves to a committed file, and `verdict` is `pass`. Every other case refuses as before.
The attestation substitutes for the judge's observation, never for the blinded falsifier's
authorship or for delivery reverify.

## Known limits, recorded as owed

- **The review is declaration-level.** It establishes what the instrument's text does. Whether a
  dispatched reviewer applies its own tells is behaviour, discharged the first time the phase runs
  against a real plan.
- **Tell (b) sub-shape 1 would be sharper with a `red_world` field** in the falsifier's output
  contract — the world in which `how` yields the negation, named by its author. Today the reviewer
  infers it from `expected_when_true` and `baseline_output`. Adding the field widens the
  instrument's *output* (not its inputs), so it does not breach the invariant, but it is a change
  to a contract outside this review's scope. Recorded as open, unowned.
