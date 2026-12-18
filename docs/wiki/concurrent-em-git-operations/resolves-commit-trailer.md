# `Resolves:` commit-trailer convention


## Producer

**This trailer now has a live producer.** From lvv-01/C4 onward, this
convention, its parser (`parse_resolves_trailer.py`), and its oracle (`rollup_derive.py`) all
shipped — but **nothing ever wrote the trailer**: zero commits in the engine repo's history carried
it, and it was absent from the engine repo's `coordinator_core/contract/
commit-trailer-producer-contract.md`. `rollup_derive` therefore returned `no-resolving-commits`
for every deliverable the engine has ever shipped, stranding every roadmap baton `in_flight`
regardless of actual completion.

The producer is the engine repo's `commit.anchors` op
(`coordinator_core/ops/commit_anchors.py`), registered in
`coordinator_core/contract/commit-trailer-producer-contract.md` § 1.1/§ 1.2b as an eighth
trailer key. It stamps `Resolves: <dlv-id>` **only at the workstream-complete / ship-handoff
ceremony's completion event** — reusing the same `deliverable_id` it already resolves for
`Deliverable-Id:` from the staged plan's frontmatter, gated on an additional signal: a staged
`archive/completed/*.md` completion entry in the same commit. An ordinary mid-flight commit
(carrying `Deliverable-Id:` alone, from a workstream's first commit onward) never emits
`Resolves:` — that conflation (workstream-membership vs. completion) is exactly the defect this
producer exists to avoid. `rollup_derive.py`'s existing exact-key join is left semantically
unchanged; this is a producer-side fix, never a consumer-side join widen.

## Purpose

A commit that completes work on a durable artifact (handoff, completion-entry,
roadmap item, or any other artifact carrying a stable ID) carries a git
trailer:

```
Resolves: <artifact-id>
```

One trailer line per resolved artifact; a single commit may carry multiple
`Resolves:` lines if it closes out more than one artifact at once:

```
Resolves: hnd-2026-07-08-abc123
Resolves: cmp-2026-07-08-def456
```

**The line must sit in the message's final paragraph, with no blank line between
it and the other trailers.** Git recognizes trailers only in the last block of the
message, so a `Resolves:` line set off as its own paragraph — above a
`Co-Authored-By:` block, say — is prose, not a trailer, and the oracle sees
nothing. Nothing warns you: the commit succeeds, the line is plainly visible in
`git log`, and `rollup-derive` answers `no-resolving-commits` as if you had never
written it. Verify with `git log -1 --format='%(trailers:key=Resolves,valueonly)'` — empty
output means the trailer did not take. The repair is a **new** commit carrying a
well-formed trailer, never an amend: `rollup-derive` unions every commit carrying
the trailer rather than reading only the newest, and on a shared branch an amend
lands on whoever committed last (§ AMEND-ON-SHARED-BRANCH in
`coordinator/docs/wiki/coordinator-tripwires/`).

This is git-native: trailers live in the commit message body, survive
rebase/cherry-pick/archival, and are queryable with stock git tooling —
`git log --grep='^Resolves: <id>$'` or the structured `%(trailers:...)`
pretty-format (see the engine repo's `coordinator/bin/parse-resolves-trailer.py`
below). No new schema field, no external index, no stored liveness/roll-up
state — the set of resolving commits for a given artifact-id is *derived* by
querying commit history on demand (the engine repo's
`coordinator/bin/rollup-derive.py`, C5).

## Sibling precedent — `Session-Id:` trailer

This convention follows the shape already shipped for the `Session-Id:` git
trailer, documented in `coordinator/docs/wiki/ceremony-calibration/workstream-complete-review.md`
<!-- Review: code-reviewer (F3, nit) — replaced the paraphrased quoted
     section title with the actual heading text, verbatim, so a
     grep-based cross-reference tool can find it. -->
§ "Session-scoped diff via `--session-id` — fixes the brightline gate on
shared-branch concurrent EM work". That trailer is
injected by a `prepare-commit-msg` hook and consumed via
`git log --grep='^Session-Id: <id>$'` inside `review-brightline-gate.py
--session-id`. The `Resolves:` trailer reuses the same shape — a plain
greppable git trailer, parsed with stock git subcommands, with no bespoke
storage.

**Zero-match semantics carry over unchanged: a vacuous pass, not a
hard-fail.** The `Session-Id:` doctrine states it explicitly:

> Zero-match semantics — fail-loud-non-blocking, NOT silent fallback. When
> `--session-id` filters to zero matching commits ... the vacuous pass is the
> calibrated shape — hard-fail would block every workstream-complete in the
> first session post-ship (no commits carry trailers yet) and re-create the
> route-around failure mode this fix exists to prevent.

The `Resolves:` trailer inherits this exactly: an artifact with **zero**
resolving commits (the normal pre-adoption state — no commit has referenced
it yet, or its lifecycle hasn't reached a resolving commit) is a vacuous pass,
not an error. The engine repo's `coordinator/bin/rollup-derive.py` (C5) surfaces this as its own
explicit `no-resolving-commits` token — never collapsed into a `not-shipped`
verdict, for the identical reason the `Session-Id:` gate never collapses
zero-match into "gate failed": treating "no commits reference this yet" as
"confirmed not done" is a correctness bug, not a conservative default.

### Zero *match* stays quiet; zero *join* goes loud

The vacuous-pass rule above governs a closer that resolved its inputs fine and then found no
resolving commits. It never governed a closer that could not resolve its inputs at all — that case
was reported as success too, which is what let one defect be rediscovered by hand by four separate
EMs on four separate days. The engine repo's closers now separate the two:

- **Join resolved, zero resolving commits** — unchanged. Vacuous pass, `no-resolving-commits`,
  exit 0. The Session-Id reasoning above is untouched.
- **Zero candidates** — the caller supplied artifacts that carry no roadmap-origin linkage at all
  (a memo-sourced plan with no `roadmap_id` is the common one). Genuinely nothing to do. Quiet,
  exit 0, flagged `no_candidates: true`.
- **Unjoinable inputs** — a named artifact carries join keys that resolve to nothing. Not "nothing
  to close"; "I could not read what you gave me." Loud, exit 1, naming the artifact and every key
  looked for.

**The discriminator is artifact contents, never which caller invoked the closer.** `pairs_resolved
== 0` on its own does not tell the two zero cases apart — an early framing that a per-target closer
has no zero-candidates case was wrong at the ceremony seam, where `post_commit_tail` calls
`close_origin_stub` for every plan a close-out touches, non-roadmap plans included. `pairs_resolved
> 0` with `closed == 0` remains a legitimate quiet success throughout.

Two things a reader gets wrong here. **The token did not move**: `no-resolving-commits` continues to
mean the quiet thing, so a consumer must never infer the loud case from it, and the four-token
contract registered in `DIRECTORY_GUIDE.md` and cited by `canonical-artifact-shapes.md` is
unchanged. **The moving axis is the exit code, not the verdict**: the Session-Id precedent forbids
collapsing zero-match into a failure *verdict* and says nothing about exit codes, so this narrows
the contract without reversing that precedent.
`verification-discipline.md` records the neighbouring defect in this family (the reaper inheriting
`promote-shipped-in-flight-stubs.py`'s fail-open `best_ct=-1` idiom); this runs opposite to it.

## Querying

Prefer git's structured trailer pretty-format over ad-hoc grep/sed when you
need the actual artifact-ID values (not just a yes/no match):

```bash
git log --format='%(trailers:key=Resolves,valueonly)' <commit>
```

This requires git ≥ ~2.15 (the release that added the `%(trailers:...)`
pretty-format token). See the engine repo's `coordinator/bin/parse-resolves-trailer.py`
for the canonical parser, which pins this version floor and documents the fallback
path (`git interpret-trailers --parse`) for the same commit range.

For an existence check only (does *any* commit resolve this artifact), plain
`git log --all --grep='Resolves: <artifact-id>'` requires no version floor beyond
ordinary `--grep` support — but **it is not equivalent to what the oracle sees, and
the gap is a trap.** `--grep` matches the whole message as text; `rollup-derive`
keeps only candidates whose *parsed* trailer value matches exactly. A malformed
trailer (§ Purpose) matches the grep and fails the parse, so grep-says-yes /
oracle-says-`no-resolving-commits` is a real and reachable disagreement — and it
means your commit is malformed, never that the oracle is broken. When the two
disagree, believe the `%(trailers:...)` read.

## Negative-spec

- Do **not** store a resolved/liveness/roll-up-state field on the artifact's
  own schema record as a substitute for this trailer — the trailer is the
  durable link; any derived status field the artifact schema carries (e.g. a
  terminal `deployment_state`) is *stamped from* a `rollup-derive.py`
  derivation, never treated as the source of truth itself
  (`canonical-artifact-shapes.md`).
- Do **not** treat a `Resolves:` match found once as permanently valid — a
  resolving commit can leave `origin/main` (history rewrite, branch
  deletion); re-derive on every query rather than caching a prior result.
- Do **not** hard-fail on zero matching commits — see § Zero-match semantics
  above. Do **not** read that as licence to stay quiet when the *join itself*
  failed and no commit was ever queried — see § Zero *match* stays quiet;
  zero *join* goes loud.

## Sibling precedent — `Deliverable-Id:` trailer

A third member of this family, alongside `Resolves:` and `Session-Id:` — same
git-trailer shape, distinct join key. The three do not overlap in what they
name:

- **`Resolves:`** marks *completion* of a durable artifact (a handoff,
  completion-entry, or roadmap item reaches a terminal state because of this
  commit).
- **`Session-Id:`** marks *who committed* — the coordinator session that ran
  `git commit`, independent of what the commit was for.
- **`Deliverable-Id:`** marks *workstream membership* — which deliverable
  (`dlv-...`) this commit belongs to, independent of which session typed it.

`Deliverable-Id:` is produced by the engine repo's
`coordinator/bin/coordinator-prepare-commit-msg`, which reads
`<git-dir>/coordinator-sessions/<sid>/session-shape.json` and stamps
`pickup.deliverable_id` (written at claim time by
`coordinator_core/archive_stamp.py::_record_pickup_best_effort` →
`coordinator_core/ops/session/record_pickup.py`) as the trailer value,
alongside `Session-Id:`. Both trailers share the same omit-rather-than-guess
discipline: a resolved session-id that fails UUID-shape validation omits
`Session-Id:` entirely, and since `Deliverable-Id:` resolution is keyed off
that same session-id, it is skipped too — a missing trailer is
coverage-neutral, a wrong one mis-attributes. The field is documented on the
schema at `coordinator/schemas/session-shape.schema.json`
(`pickup.deliverable_id` / `pickup_history[].deliverable_id`), pattern
`^dlv-[0-9a-zA-Z][0-9a-zA-Z-]*$`.

**Why it exists.** `Session-Id:` alone conflated "who ran `git commit`" with
"what work the commit was" — a session that spun off a baton and also shipped
unrelated work donated all of it to the spinoff's coverage attribution,
penalising exactly the behaviour the fleet wants to reward. Reported
independently by project-rag (8 commits with zero file overlap with the
workstream) and example-cockpit-repo.

**Consumer.** `coordinator_core/coverage.py`'s `_derive_dag_chain_set` Step 3.
For a chain-mode node whose handoff carries a `deliverable_id`, the node's
segment is the union of:

1. commits stamped with a matching `Deliverable-Id:` trailer, and
2. commits matching the node's `Session-Id:` that carry **no**
   `Deliverable-Id:` trailer at all (the legacy-history fallback).

Nodes without a `deliverable_id` keep the plain `Session-Id:`-only segment,
byte-identical to prior behaviour.

**Forward-only — read this before trusting an old chain's verdict.** Leg (2)
above means every commit made before this trailer shipped, and every commit
made since by a session/workstream that never adopted `deliverable_id`, stays
attributed exactly as it was under the old Session-Id-only rule. The fix
stops the gate from acquiring *new* false positives; it does not retroactively
re-attribute or clear old ones. An old chain's coverage verdict is no more or
less trustworthy after this trailer shipped than it was before.

**Attribution follows the work, not the typist.** A commit stamped with a
matching `Deliverable-Id:` is attributed to that workstream even when a
different session's `Session-Id:` is on the same commit — this is the
corrective the fix exists to make, not an edge case of it.

## Cross-references

- the engine repo's `coordinator_core/ops/commit_anchors.py` — the producer: stamps
  `Resolves: <dlv-id>` at the completion event, gated on a staged `archive/completed/*.md` entry.
- the engine repo's `coordinator_core/contract/commit-trailer-producer-contract.md` § 1.1/§ 1.2b —
  the registry entry for this key, alongside `Deliverable-Id:`'s membership-grain sibling row.
- `coordinator/docs/wiki/ceremony-calibration/workstream-complete-review.md` — sibling
  `Session-Id:` trailer convention and its zero-match semantics (cited
  above).
- the engine repo's `coordinator/bin/parse-resolves-trailer.py` — the parser this
  convention specifies.
- the engine repo's `coordinator/bin/rollup-derive.py` — the roll-up-derivation primitive that
  consumes the parser's output alongside `check-shipped-on-main.py` (C5).
- `coordinator/docs/wiki/schema-and-validation-contracts/canonical-artifact-shapes.md` § lvv-01 — the
  stable-ID table (`hnd-`/`cmp-`/`pln-`/`dlv-` prefixes and their mint seam)
  whose IDs populate the `<artifact-id>` this trailer names, plus the
  ID-companion ancestry fields (`predecessor_id`/`origin_handoff_id`) this
  cluster added alongside the trailer.
- `coordinator/schemas/session-shape.schema.json` — `pickup.deliverable_id` /
  `pickup_history[].deliverable_id`, the source field the `Deliverable-Id:`
  trailer is stamped from.
- the engine repo's `coordinator/bin/coordinator-prepare-commit-msg` — the
  producer of both `Session-Id:` and `Deliverable-Id:`.
- the engine repo's `coordinator_core/coverage.py`'s `_derive_dag_chain_set` —
  the consumer of `Deliverable-Id:` for DAG-mode segment attribution.

## SC-DR-019 — Exposure Under a Refusal Is Duration × Dirty-Set; Shrink the Set, and Make the Pathspec Prove Its Provenance

*Relocated from `scoped-safety-commits.md`.*

**Ruling (doctrine, doctrine plane): a scoped-commit refusal is per-path, not per-commit. A session honoring
a refusal commits the uncontested remainder immediately and waits holding only the contested
path. Separately: a pathspec must be provenance-bearing, not merely well-formed — and an ordinary
commit that stages a live peer's claimed path emits a derived attribution trailer.**

Every other absorption entry on this page is keyed to a sweeping **mechanism** — `git add -A`,
`--blanket`, the pre-commit-failure retry window, a pathspec staging a whole contested file — and
every remedy is addressed to the sweeper. This record is the first entry keyed to a **duration**,
and the duration is prescribed by a guard doing its job.


### The reported shape

A scoped commit correctly refused one file because a live peer held a claim on it.
Sibling doctrine's response to that refusal is to wait, and explicitly not to reach for an
override key. The session waited, correctly, with four finished chunks uncommitted. Two peer
sessions committed during the wait; the four chunks landed inside their commits. Neither
absorbing commit used a blanket form or hit a pre-commit-failure window — both carried
well-formed explicit pathspecs and read, from the outside, as ordinary tidy scoped commits.

The reported framing was that honoring the refusal is what created the window, and that an
override would have avoided the absorption — the wrong incentive to leave standing.

### Ruling 1 — the refusal is per-path; exposure is duration × dirty-set

That framing is one factor short. Absorption exposure under a refusal is **wait duration × size of
the dirty set left sitting**. A waiting session cannot shorten the duration — the guard owns that,
and correctly. It *can* shrink the set, and in the reported incident it was holding four chunks'
worth of uncontested paths hostage to one contested file.

> **Rule.** On a scoped-commit refusal, commit the uncontested remainder immediately, then wait
> holding only the contested path(s). Do not sit on a whole dirty tree because one path is
> refused. Reducing the exposed set is always available, never requires an override, and does not
> weaken the guard by a single path.

**Negative-spec.** This is not license to hand-split the contested file —  stands, and
there is no correct way to split a contested file by hand. The split is *between* paths, never
within one.

**Corollary for the refusing surface (engine-plane).** This rule is mechanical only if the refusal
names the contested paths individually. A refusal that rejects the whole invocation without a
per-path breakdown forces the waiting session to re-derive the split by hand, which is the
friction that makes sitting-on-everything the path of least resistance. Per-path refusal reporting
is the engine's surface, not this one; routed onward by memo.

**Landed engine-side** (`coordinator_core/ops/session/scope_report.py` ::
`assert_paths_in_session_scope`, engine plane). The refusal had been returning
on the *first* denied path; it now enumerates every denied path with its own classification, names
the uncontested remainder as a directly re-invocable pathspec, says so in words when that
remainder is empty, and caps both lists at 25 with an explicit `(+N more)`. The
`"path outside session %s scope: %r (%s)"` prefix is unchanged, so pinned matchers still fire.
Cite this corollary as satisfied, not as an open dependency — "commit the uncontested remainder,
then wait holding only the contested path" is mechanical now, with the remainder handed to the
waiter rather than reconstructed by hand.

### Ruling 2 — a pathspec must be provenance-bearing, not merely well-formed

The consult asked whether a scoped commit should have to prove its pathspec's *provenance* rather
than its *shape*, observing that this page's rules check form and nothing checks provenance.

**Half right, and the correction relocates the problem.** This page carried no normative
provenance rule — that gap is real and closes here. But the *mechanism* has existed since
Component 1: `.git/coordinator-sessions/<sid>/touched.txt` is precisely the executor-touched-set
oracle, and Check 5 (`check_validate_commit`) fires whenever `staged ⊄ MY_SCOPE`, naming the
foreign paths and the likely owning session.

Run the reported incident against it: the swept paths were claimed in the *waiting* session's
`touched.txt`, so they are claimed by that session and absent from the sweeper's own touch list.
`staged ⊄ MY_SCOPE` fires on both absorbing commits, at commit time, before either landed.

> **It warned.** The default posture is warn-only, and the sibling plane has now ratified that it
> stays (ruled sibling-side 2026-08-03 — an outage teaches operators to reach for override keys,
> which costs more than the sweep it prevents).

So the precise statement is: **pathspec provenance is checked; under warn-only it is checked and
disregarded.** The window a compliant waiter is exposed in is not a missing check — it is the
check's advisory posture, which is a ratified choice on both planes. That reframes the incentive
question too: honoring the refusal created the window, but a warning that fired and was ignored is
what let something enter it. Different owners, different fixes.

The rule made textual, because a rule that exists only as a code path is one nobody can cite in
review:

> **Rule.** A pathspec must be **provenance-bearing** — carried from an executor's touched-files
> set — never assembled by surveying the dirty tree. Form-checking a pathspec (explicit,
> non-blanket, no `-A`) verifies shape only; a well-formed pathspec sourced from `git status` is
> the sweeping harm laundered into a compliant-looking commit.
>
> A plan chunk's `surface:` list is **not** provenance: it states intent, not what was written, and
> is unenforceable at the recording site — a wrong declaration would falsely *grant* a path rather
> than merely withhold one. See `A-CLAIM-IS-WHAT-YOU-WROTE-NOT-WHAT-YOU-PLANNED` in
> `coordinator/docs/wiki/coordinator-tripwires/`.

This already binds fleet EMs via `snippets/em-operating-doctrine.md`; it belongs here so it is
greppable at the point of use. ** is its nearest neighbour** and reached the same
conclusion from the other end — Check 7's exemption exists precisely because it assumed the
provenance signal was absent while Check 6 was already computing it.

### Ruling 3 — the attribution trailer belongs on ordinary commits, and must be derived

§ Pause-snapshot attribution trailer has the right shape and the wrong trigger:
`Substrate-changes-attribution:` is **author-supplied**, fires only on PM-directed pause-snapshots,
and asks the author to reconstruct attribution — which is exactly what failed in the incident that
produced it, where three EMs each surveyed and disclaimed authorship of the same ~940L.

The cheap complement needs no author cooperation and no new data, because Check 5 already computes
it. At commit time, for each staged path claimed by a **live peer's** `touched.txt`, emit:

```
Absorbed-peer-claims:
  <contested/path.py>: session <peer-session-id> (claimed, live)
```

Properties that make it the right trade: **derived, not authored** — no reconstruction, so it
cannot be laundered by narrative prose; it fires on **ordinary** commits, which is where the
reported absorption happened, not only on pause-snapshots; it turns "read commits one at a time,
after the fact" into `git log --grep='Absorbed-peer-claims'`, runnable by the absorbed session on
wake; and it is **compatible with warn-only by construction**, recording rather than blocking, so
it costs the ratified posture nothing.

**Implementation is the engine's** (`coordinator_core`, alongside Check 5's existing owner
resolution) — this doctrine-plane record is the ruling that implementation should read, in the pattern. This repo carries no copy of that module to edit.

### What this ruling does NOT do

It does not weaken any guard, does not mint an override path, and does not reopen the strict-mode
posture — an override that *rewards* the sweeping behaviour is worse than the absorption, and
accepting that reasoning for the sibling-side warn-only ruling while refusing it here would be
incoherent. 's
structural floor and 's scoped-commit default are untouched.

Greppable token: `REFUSAL-EXPOSURE-IS-DURATION-TIMES-SET`. Registered in
`coordinator/docs/wiki/coordinator-tripwires/`.

---

## SC-DR-020 — A positional pathspec on `git commit` is explicit scope; the `--` separator is disambiguation, not the guarantee

**Status:** ratified 2026-08-04 (EM engineering remit — a guard-consistency correctness ruling, not
a change to the scoped-commit default). Raised by a sibling-repo EM alongside the C7 deny-inversion
fix; the two are the same defect at opposite polarity.

**The question asked.** `_bt_commit_has_explicit_pathspec` counts `-- <paths>`, `--only`/`-o`, and
`--pathspec-from-file` as scope, but **not** a bare positional pathspec — so `git commit a.py -m x`
draws an advisory. Verified live on git 2.54.0: with `a.py` and a peer's `b.txt` both staged,
`git commit a.py -m x` lands `a.py` alone and leaves `b.txt` staged, identically to `--only`. Was
the advisory-on-anything-but-`--` behaviour deliberate pedagogy to keep one spelling canonical?

**Ruling: no — count it. Positional pathspec is explicit scope.** `git commit a.py -m x` and
`git commit -m x -- a.py` are not two forms with different safety properties; they are the *same
operation*. `--` is git's revision/path disambiguation token. It disambiguates; it does not scope.
Treating its presence as the load-bearing signal is the identical mistake the sibling engine just
fixed in the `git add` half of the compound-shape deny, where the escalation fired **only** on
`git add -- a.py` and fell through to advisory on `git add a.py` — the common spelling, and the one
that actually swept. Same token, same false weight, opposite polarity: there it gated a deny, here
it gates a suppression. A guard whose verdict turns on a disambiguation token is reading syntax
where it means to read semantics.

**Pedagogy is not the guard's job here, and this shape does it harm.**  ratifies
`git add -- <paths> && git commit -m "<subject>" -- <paths>` as the canonical spelling and that
stands unchanged — it is enforced by prose, by what skill bodies and dispatch prompts emit, and by
`ceremony.commit_v2` being the preferred path. An advisory that fires on a form already
proven safe is not teaching the canonical spelling; it is spending the operator's attention on a
non-hazard. Warning-blindness is not a hypothetical cost on this surface — the fleet-wide
measurement above records 6197 warn lines, 98.1% of them correct-but-unactionable, and a sweep got
through anyway. Do not add a 6198th on a commit that was already scoped.

**Bounds — what must keep firing.**

- **`--include` / `-i` keeps firing, unconditionally.** It is the near-neighbour and it is genuinely
  *not* self-scoped: it merges the named paths into the existing staged content and commits both.
  This ruling must not be read as widening to it.
- **A bare `git commit` with no path operands keeps firing** (). Absence of operands is
  the unscoped signal; that is unchanged.
- **`--pathspec-from-file` keeps failing open** — the predicate cannot read the pathspec, so it
  neither denies nor suppresses on it.
- **Parse conservatively; ambiguity fails open to advisory, never to suppression.** Count an
  operand as a pathspec only after option-argument consumption resolves cleanly. An operand that
  could be a revision, or one trailing an option the parser does not recognize (and therefore
  cannot know consumes a value), yields *no* suppression. The asymmetry is deliberate: a spurious
  advisory costs attention, a spurious suppression costs a peer's work.

**This does not widen the  hazard.** A positional pathspec reads the **worktree**, exactly
as `-- <paths>` does — so under index/worktree divergence for the named paths it destroys deliberate
staging in precisely the same way, and the tree-from-paths form (`ceremony.commit_v2`) remains
the answer for that case. Counting it as scope inherits that hazard unchanged rather than enlarging
it, which is the correct outcome: same operation, same treatment, one rule instead of two.

**Implementation is the engine's** (`coordinator_core/bash_guards`, `_bt_commit_has_explicit_pathspec`)
— this doctrine-plane record is the ruling that implementation should read, in the  pattern. This repo
carries no copy of that module to edit. The escalation oracle needs rows in the *unseparated*
spelling for both halves of the compound shape; every existing row using the separator form is why
the `git add` gap went uncovered, and the same blind spot exists here until positional-form rows
are added.

### What this ruling does NOT do

It does not change the scoped-commit default (), does not touch 's structural
floor (`git add -A` / `.` / `-u` stay hard-denied — absence of path operands still means unscoped),
does not reopen the strict-mode posture, and does not mint an override path. It narrows exactly one
thing: which spellings of a genuinely self-scoped commit the advisory should stop warning about.

Greppable token: `SEPARATOR-IS-DISAMBIGUATION-NOT-SCOPE`. Registered in
`coordinator/docs/wiki/coordinator-tripwires/`.

---
