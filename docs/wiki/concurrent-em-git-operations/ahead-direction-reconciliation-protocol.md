# AHEAD-Direction Reconciliation Protocol

The protocol for what an AHEAD schema-drift state obliges an EM to do, how long it may stand, and who closes it.

> An AHEAD state is the normal consequence of the producer moving — not a defect. This wiki
> names what it obliges, how long it may stand, and who closes it. Vocabulary without protocol
> is a gap we shipped and only found by inspection; this closes it.


## The vocabulary already exists; the protocol didn't

That machinery answers "has the producer moved?" It has never answered the three questions that
actually govern what to do about it: what does AHEAD oblige, how long may it stand, who closes
it. Nobody had written that down; the answer is below.

## 1. AHEAD is legitimate, not breakage

Treating every drift as a fire teaches people to suppress the signal — silence the drift-watch
alert, stop looking at `schema_drift_watch` output, or worse, hold the producer's bump hostage to
an unbounded consumer round-trip. **A producer moving ahead of a vendored pin is the expected
shape of a live contract, not an incident.** This premise is why the rest of this protocol reads
the way it does: every clause below exists to make running ahead *safe*, not to make it *rare*.

## 2. What it obliges — declaration, and it ends there

The producer's entire duty at bump time is to **declare** the bump and its CLASS. That duty is
already shipped, not aspirational: a standing entry under `state/cross-repo-commitments/`
records the standing commitment, and `coordinator/tests/test_vendored_schema_version_parity.py`
is the commit-time gate that enforces it mechanically (parameterized over every schema vendored
downstream by the engine, consuming the engine's own drift-watch direction verdict rather than
re-deriving parity on this repo's side).

The producer does **not** wait for the consumer to re-vendor, does not block its own bump on
consumer acknowledgment, and does not chase the consumer to confirm receipt. Declaration
discharges the producer's obligation completely. Anything past that — a "ready to read?"
handshake, a courtesy stall until the consumer widens — is the mutual-deference standoff in a
different costume; see `cross-repo-handshake-doctrine.md` § Acceptance-readiness vs.
branch-position, which names the identical pathology one layer up (branch-position vs.
readiness) and the courtesy-stall-memo tell that marks it.

## 3. How long it may stand — bounded by CLASS, via a trigger, not a clock

The bump classes in use — `top-level-array-additive`, `nested-field-additive`, `major` — carry
different reconciliation windows:

| Class | Window |
| --- | --- |
| `top-level-array-additive` | Re-vendor at convenience. No due trigger. |
| `nested-field-additive` | Re-vendor at convenience. No due trigger. |
| `major` (breaking) | Re-vendor **before the consumer's next write against that record shape.** |

**A trigger beats a deadline here.** A calendar SLA on a seam that may go quiet for weeks — no
schema bump, no consumer write, nothing happening on either side — produces theatre: a due date
ticks past on a debt nobody is actually blocked on, generating a false-urgent alert or, worse,
training the operator to ignore the alert class entirely. "Before your next write against that
shape" is self-enforcing instead: it is silent for exactly as long as the seam is quiet, and it
fires precisely when correctness starts to actually depend on the reconciliation — never earlier,
never later. This is the same reasoning `cross-repo-handshake-doctrine.md`'s bump-class carve-outs
already apply to *whether* a bump is holding; this protocol applies the same class-discriminated
logic to *how long the resulting AHEAD state may persist* once it exists.

## 4. Who closes it — the consumer, and only the consumer

**The pin is the consumer's.** The producer emitted a new shape; the consumer's vendored copy —
its own file, its own version string, its own re-vendor commit — is what actually needs to change
for the AHEAD state to close. The producer physically cannot flip a version string it does not
own in a repo it does not own.

This is not a policy choice, it is a structural fact, and it has a corollary worth stating
explicitly: **a producer that blocks on AHEAD-state closure is blocking on something outside its
control.** That is precisely the unbounded round-trip this protocol exists to abolish (§ 1-2
above). The producer declares and moves on; closure is entirely, unavoidably, the consumer's
move.

## 5. The debt must be visible — that's what makes running ahead safe

An **undeclared** AHEAD state is the actual failure mode. The AHEAD state itself is not a problem
— running silently ahead of a consumer's knowledge that it's happening is.


## 6. Escape hatch — an unclosable AHEAD state escalates to the PM

Because closure is consumer-only (§ 4), an AHEAD state whose consumer is unresponsive, gone, or
otherwise unable to act does not simply stand forever as ambient debt. Standing debt with no
available closer is not a permanent condition this protocol tolerates silently — it is a PM call.
Surface it rather than let it age out unbounded.

## Where the mechanism runs — noted, not settled here

The engine repo offered to host any mechanical stand-down/notice **emitter** for this protocol inside its
own engine, under its own decision record. This repo's position: that is very likely the right home for the mechanism —
the emitter is engine-shaped work (an op that reads state and fires a notice), and the engine's
own decision series is where mechanism-hosting decisions like this belong. But the **protocol** — the six sections above
— had to be authored first, on the producer side that was asked for it; where the mechanism
subsequently runs is the easier half of this problem and is left open for that follow-on
decision, not resolved by this wiki.

## Cross-references

- [`cross-repo-handshake-doctrine.md`](../cross-repo-communication/cross-repo-handshake-doctrine.md) § Acceptance-readiness vs. branch-position — the standing-general anti-deadlock doctrine (mutual-deference standoff, courtesy-stall-memo tell, bilateral sequencing by bump class) that § 2 and § 3 above specialize for the AHEAD-state case specifically.
- [`schema-version-gate.md`](../schema-and-validation-contracts/schema-version-gate.md) — the wire-format mechanics (`x-schema-version` / `schema_version`, major-only gating) that DIRECTION computation and the bump-CLASS table above both key off.
- `coordinator/docs/wiki/cross-repo-communication.md` — the messaging primitive (memo declaration) the § 2 declaration duty rides on.

## SC-DR-021 — A claim may be self-reported, but only of writes that ACTUALLY happened; an intended `surface:` is not a claim

*Relocated from `scoped-safety-commits.md`.*

**Ruling (doctrine, doctrine plane): `T` denotes a claim, not a detection — the touch hook is one producer of
claim events, never the definition of one. A second producer is therefore legitimate, and one has
landed. But the line that matters is drawn *inside* claim-space, not at its edge: a producer may
report paths it actually wrote, and may never report paths it intends to write. A dispatch-time
declaration sourced from a plan chunk's `surface:` list is NOT a real `T`, and the self-facing rule
at § Component 1 correctly refuses it.**


### The question as asked, and why it was the wrong cut

A sibling plane asked whether a set of paths, declared by a dispatching session *before* the work
is committed and sourced from provenance that session already holds, constitutes a "real `T`" for
the self-facing rule — or whether that invariant admits nothing that did not arrive through the
touch hook. The motivating defect: the fleet's only dispatchable committer denied on its
characteristic workload, four independent reports.

Framed that way the question has no good answer, because it bundles three different populations
under one verdict. Split them and each resolves cleanly:

| Population | Reaches a claim? | Verdict |
|---|---|---|
| **(a)** Engine-op writes routed through the dispatch chokepoint | Yes — self-reported | Already legitimate; seam landed |
| **(b)** A pre-declared, `surface:`-shaped intended set | No | **Refused** — see below |
| **(c)** Raw Bash/heredoc writes in an agent's own session | No | **Refused** — the ratified permanent limit, unchanged |

**The reported reproduction is (c). The proposed fix is shaped for (b). What had already landed
covers (a).** Nothing in the request addressed the population its own controlled experiment
demonstrated. Naming that mismatch is most of the value of this record.

### Why (a) is legitimate — `T` is a claim, not a detection

The touch hook produces claim events; it does not define them. `T <path>` asserts "this session
claims this path," and nothing in the event-log format ties that assertion to a tool-call
observation. Verified against the engine as written, not as wished: a self-report contract is live
at the process-level dispatch chokepoint, reuses the existing `touch()` primitive verbatim rather
than inlining a second dialect, writes only into the caller's own log, is repo-contained to the
caller's own worktree, files-only, and fail-open. **This is a clarification of existing semantics,
not a semantic change needing migration.**

This does not reopen the Bash-write limit. § Component 1's negative-spec forbids two specific
things — widening the hook matcher, and closing the gap by *write-time attribution*. A chokepoint
self-report is neither. The distinction that makes it sound: attribution *infers authorship of an
observed effect* and can therefore be raced (a post-hoc mtime or `git status` delta cannot tell "my
Bash wrote this" from "a peer wrote it during my Bash call"). A handler reporting what it wrote
infers nothing and samples no disk state — it knows, because it did it.

### Why (b) is refused — and the reason is not the invariant

The tempting refusal is "the self-facing rule holds absolutely." That is not the reason, and
resting on it would be wrong: (a) already crosses that line legitimately.

The real reason is that **a declaration and the real write set legitimately diverge** — a handler
that intended N paths writes M of them, or writes a different path on a fallback branch. Three
independent arguments converge:

1. **It breaks the safety argument the landed contract rests on.** That contract is justified on
   the ground that a wrong declaration can only *withhold* a path from other live sessions, never
   falsely *grant* one. That holds only because declarations are of actual writes. Under (b), a
   declared path a peer actually wrote **is** a false grant — the one outcome the safety argument
   asserts is impossible.
2. **Nothing catches it.** The actually-wrote rule is unenforceable at the recording site by
   construction — the validator cannot know what a handler really wrote, only what it claims, and
   an existence check passes for any pre-existing file. Handler discipline is the only thing
   holding the line, and (b) removes it.
3. **A live reader breaks.** At least one hook reads the log as plain membership ("did this session
   touch X"), filtered to plan and sizing paths — exactly the paths a chunk's `surface:` list
   names. Under (a) that reader's exposure is unchanged; under (b) it reads intent as action.

> **Rule.** A self-reported claim must name paths **actually written by the reporting call**.
> An intended surface, a plan chunk's `surface:` list, or any pre-declaration of work not yet done
> is not a claim and must never be recorded as one. This is the same discipline  Ruling 2
> applies to pathspecs, one layer down: provenance means *what happened*, never *what was planned*.

**Negative-spec.**  Ruling 2 permits a *pathspec* to be carried from a plan chunk's
`surface:` list. That is not license to record the same list as a claim. A pathspec is checked
against a scope computed from claims; sourcing both sides from one declaration makes the check
compare a statement to itself.

### Residual populations, named rather than resolved

Two are outside both the hook matcher and the landed self-report contract, and neither is the
ratified Bash-write limit — they are artifacts of the contract's own shape, and are not resolved
here:

- **(d1) Deletions and renames.** The recording path requires an existing regular file, so a
  deleted path can never be self-reported. This repo's queue-closure convention is `git mv` to
  `archive/<queue>/<YYYY-MM>/` — every closure leaves an unclaimed dirty deletion at the sink,
  permanently and by construction. Sister to § Rename pathspec must include both sides.
- **(d2) Cross-repo engine writes.** An engine op writing into this repo's central root is
  deliberately skipped by the sibling's containment fix — correctly, since a session id is a
  repo-local namespace key and a cross-repo claim can steal a live native session's file. The
  sibling names orphan adoption as this side's remedy for that residual; the same week, the
  request above proposed forbidding it. **That contradiction is real, is this plane's to settle,
  and was not the question asked.** Routed onward by memo rather than decided in passing.

Also unresolved and worth stating plainly: a dispatched executor's own Bash writes reach neither
the session log nor the agent-keyed log. That is the population the dispatchable committer most
often faces, and it is (c) — ratified, permanent, not pending.

### What this ruling does NOT do

It does not widen the hook matcher, does not reopen the sibling's ratification of the Bash-write
gap, does not mint an override path, and does not touch 's structural floor or
's scoped-commit default. It does not relax the live-peer case: a path claimed by a live
peer denies, declared or not. And it does not license orphan adoption as a default — that path is
shipped and gated, and its gate emptying the orphan set under an agent-race overlap is the gate
failing *closed*, which is an argument for it rather than against.

Greppable token: `A-CLAIM-IS-WHAT-YOU-WROTE-NOT-WHAT-YOU-PLANNED`. Registered in
`coordinator/docs/wiki/coordinator-tripwires/`.

---

## SC-DR-022 — Orphan adoption is an operator's answer to a refusal, never an agent's default; the (d2) residual resolves in the adoption direction

**Ruling (doctrine, doctrine plane), the two halves separately:**

1. **Yes** — a cross-repo engine write left unclaimed at a sink the engine deliberately refuses to
   claim into is **legitimately adopted with `--include-orphans`**, by an operator, on the *named
   paths the refusal itself enumerated*, after the refusal has happened. 's residual (d2)
   therefore resolves in `ipc.py`'s direction: that comment names the correct remedy.
2. **No** — a **dispatchable commit agent may never pass `--include-orphans` itself**, in any
   invocation. Not as a default, and not as its own response to a refusal it received. An agent
   that meets an orphan denial **stops and reports it**; the EM disposes it.


### What actually bounds the adoption — the operator, not the flag

The sibling's framing was *default posture vs. deliberate response to a specific refusal*, and that
distinction is right but under-specified: it locates the bound in **when** the flag is passed. The
bound is not temporal. It is **who knows the paths are theirs.**

`--include-orphans` adopts paths the scope computation could not attribute. Nothing in the
mechanism can verify the adopter authored them — that is precisely why they are orphans. What makes
a bounded adoption safe is a fact living outside the mechanism entirely: *the operator was there,
and knows what it just wrote.* An enumerated deny message supplies the **candidate list**; it never
supplies that knowledge. So the flag is safe exactly when the party passing it holds independent
provenance for every named path, and unsafe otherwise — regardless of whether a refusal preceded it.

That is why half 2 is a flat prohibition rather than "the agent may adopt after a refusal too." A
dispatched committer holds no such provenance by construction: it receives a pathspec, it did not
author the files, and its entire design (§ Pathspec provenance,  Ruling 2) rests on
provenance arriving *with the brief* rather than being derived on the spot. An agent adopting an
orphan is deriving scope from a denial — the sweeping defect one level removed, laundered through a
compliant committer. The refusal is the whole signal it was dispatched to surface.

**Corollary, and it is the operative one:** a deny message that advertises re-invocation with
`include_orphans: true` is an offer addressed to an **operator**. An agent reading that sentence
must treat it as information to relay, not an instruction it is entitled to follow. The advertising
text is not authorization.

### Verified properties this ruling rests on

Read from the engine as written, not as assumed, against the commit route that preceded
`ceremony.commit_v2` and against `ops/session/safe_commit_offer.py`. The current route for both is
`coordinator_core/git/commit.py` :: `commit_paths` — re-verify a property there before leaning on it:

- **Adoption never relaxes the live-peer case.** `include_orphans` threads to
  `assert_paths_in_session_scope(allow_orphans=…)`, which denies a live-peer-claimed path
  regardless. A mixed pathspec with even one peer-claimed path denies whole, and makes no offer.
  Half 1 therefore cannot become a route to committing a peer's work.
- **The offer is orphan-only and enumerated.** The re-invocation suffix appears only when *every*
  denied path is an unclaimed orphan — so the "named paths" half 1 permits are named by the engine,
  not assembled by the adopter.
- **The gate fails closed under ambiguity.** An agent-race overlap empties `orphans` outright, and
  a session failing the positive-evidence check gets `include_orphans ignored`. Both deny. As
   already recorded: that is an argument *for* the mechanism, not against it — a mechanism
  that refuses when the tree is ambiguous is the design, and rejecting it on those grounds while
  proposing a channel that *grants* under the same ambiguity is the incentive inversion   warns about.

### Half 2's enforcement — named as a gap, closed the same day

**As first recorded, half 2 had no structural clamp**: the subagent-commit guard *mirrored* the
invocation's own `--include-orphans` opt-in rather than forcing it false (a prior hard-coded `True`
had permitted what the sink refused, and mirroring was the fix for that). So the prohibition rested
on `coordinator/agents/git-commit-agent.md` and this record, and nothing else. That gap was named
here rather than assumed away, and surfaced to the sibling plane as an open question.

**It is now closed structurally** (landed on the engine plane): the agent leg passes
`allow_orphans=False` unconditionally, and `include_orphans` refuses at its own leg with prose
telling the agent to relay rather than re-invoke. The discriminator was already in hand — that leg
only ever runs for a dispatched subagent, gating on the harness-supplied, non-cooperative
`agent_id`.

**Why the provenance framing is what made it enforceable, and this is the transferable part:**
*"did the caller author these bytes"* has a structural answer at that seam. *"is this a considered
response rather than a default posture"* does not — it is a fact about intent, unavailable to any
guard. A rule stated in terms a mechanism cannot evaluate stays prose forever. Locating the bound
in provenance is what turned this one into a two-line clamp.

The agent-side prohibition stays regardless: defence in depth, and the prompt is what makes the
refusal legible to the agent rather than arriving as an unexplained denial.

### What this ruling does NOT do

It does not reopen the retirement of always-on adoption of unclaimed dirt — that stays retired, and
half 2 is the sharper edge of that same retirement rather than an exception to it. It does not
reopen the ratified Bash-write limit. It does not widen the hook matcher, mint an operator override, or touch
's structural floor. It does not make adoption a *routine* step: an operator meeting an
orphan denial should first ask why the path carries no claim — 's (d1)/(d2) name two
structural producers, and a denial outside those is a signal worth reading before it is adopted.

Greppable token: `ADOPTION-IS-AN-OPERATORS-ANSWER-NOT-AN-AGENTS-DEFAULT`. Registered in
`coordinator/docs/wiki/coordinator-tripwires/`.

## SC-DR-023 — The unscoped-tree-operation guard: scope predicate, false-positive boundary, and the deny/advisory split; and the deploy-window contradiction resolved through it

**Ruling (doctrine, doctrine plane).** This record extends §  (whole-tree `git stash` is
destructive against every live peer) to the full verb class that discards or rewrites worktree
state: `git stash` (pathspec-less), `git checkout --`, `git restore`, `git reset`. `git commit` is
NOT in this class — § , §  and §  already rule commit scope, and
`OFFER-PATHSPEC-DIVERGENCE` plus Checks 6/7 already guard it live; this record cites those and
rules none of them again.

### Half 1 — the guard

**Scope predicate.** The guard's oracle is the acting session's own claimed paths, never a
tree-wide read. A tree-wide predicate measures who is mid-keystroke, not who is correct: three
`tsc --noEmit` runs five minutes apart on one shared tree produced three disjoint error sets.

**The false-positive boundary.** A gate that fires on a healthy state trains the operator to reach
for the override and then blocks the emergency that needed it — measured twice in one evening in
the reporting repo, once on this class and once on an unrelated deploy-preflight guard. The guard
must let through: any path-scoped form whose named paths are entirely the acting session's own
claimed paths. It fires (deny or advisory, per the split below) only on: a whole-tree form with no
pathspec, or a path-scoped form naming a path another live session holds.

**Staged-but-uncommitted is a peer mid-commit and is left entirely alone.** No form in this class
touches a path with staged-but-uncommitted content; that state is the one the peer is actively
resolving.

**What the guard cannot catch, stated so its docs never imply coverage it lacks.** Guards catch
acts; they do not catch work that was never verified. A file left uncommitted and unowned while
the tree moves under it has no act for this guard to intercept — that is an omission, not a
tree-operation, and no member of this verb class is the fix for it.

**The deny/advisory split.** Per § , the discriminator is whether the oracle is
self-contained (evaluated purely over the command's own content, no live state) or reads live
state (the claim plane, session registries):

- **Whole-tree form — DENY-FROM-DAY-ONE.** `git stash` / `git stash push` with no pathspec,
  `git checkout -- .`, `git restore .`, `git reset --hard` are decided by the command string
  alone — a self-contained oracle — so they ship denied without the §  Phase-5 soak.
- **Path-scoped form on a path another session holds — ADVISORY.** Deciding "another session
  holds this path" requires the claim plane, which is live state and not self-contained, so this
  leg is soak-gated per §  and ships advisory, not deny.
- **Path-scoped form on the acting session's own claimed paths — let through.** This is the false-
  positive boundary above, with the § The hunk limit caveat carried forward: no other holder does
  not mean no other writer — a Bash-written file records no claim (§ Component 2) and is invisible
  to the claim-plane check either way.

### Half 2 — the deploy-window contradiction

This repo tells sessions to commit each chunk immediately so a sweep cannot take their work
(§ Concurrent-executor commit absorption and neighboring sections). A separate rule has told a
sibling repo not to deploy during that same window, and a legitimate, gate-passing, PM-cleared
deploy still shipped three other sessions' deliberately-held work, because the deploy published
the live worktree rather than a committed ref. Neither rule loses:

- **Commit-to-protect stands, unnarrowed by a deploy clause.** Its existing sites are correct and
  gain nothing here beyond reaching § The hunk limit (commit your hunks, not a file that carries a
  peer's) — no site in this class ever grows a deploy carve-out.
- **A deploy that publishes the shared worktree is in this record's verb class**: it acts on every
  peer's uncommitted work exactly as a pathspec-less `git stash` does. Doctrine requires it publish
  a named committed ref, or a snapshot scoped to the acting session's own claimed paths — never the
  live tree. The fault the incident exposed is what the deploy reads, not when it runs.
- **"Do not deploy during the window" is not a rule this page states and is not written here.** How a sibling
  repo configures its own deploy trigger is theirs to own; this record states only what a
  worktree-publishing deploy must read.

## SC-DR-024 — Audit every SANCTIONED bypass caller, not just the guard: warn-on-stderr before an irreversible sweep is theatre

A sanctioned blanket sweep set the internal bypass marker to skip the very block-blanket hook built to stop unauthorized whole-tree staging, then guarded itself only with a non-blocking stderr warning when its blanket stage overlapped a live sibling's `touched.txt` — so the authorized path silently absorbed a concurrent sibling's in-flight files, exactly the class of hazard the hook exists to prevent.

**Rule.** When you build a guard against an unsafe operation, audit every SANCTIONED caller that bypasses the guard — the carve-out is where the hazard re-enters, and the guard's own coverage says nothing about it. A warning printed to stderr right before an irreversible sweep is theatre (see also ): the foreign files commit regardless of whether anyone reads the warning. Turn the foreign-overlap computation into an actual **exclusion** (subtract live-sibling-claimed paths from the staged set before staging), not a log line emitted after the decision to sweep is already made.

**Subtlety.** The same ownership-enumeration helper can be safe in one calling path and unsafe in another: safe where a downstream re-subtraction still runs (the scoped-commit path), unsafe where the subtract IS the only correction (the terminal blanket-sweep path). Parameterize the helper per path-type — do not assume a helper that is safe for one caller is safe for every caller that shares it.


## `cherry-pick --continue` commits the whole index

`git cherry-pick --continue` commits everything staged, including files a concurrent session
staged. Check `git diff --cached --name-only` before continuing. A pick across diverged branches is
a semantic re-derivation of the change, not a byte transplant — review it as new code.

## Untrack-but-keep needs a pathspec-free commit

`git rm --cached <f>` followed by a scoped `git commit -- <f>` commits the working-tree file —
re-adding it — instead of the staged deletion. Commit an untrack with no pathspec, after checking
the index holds only that change.

## Committing only your hunk in a file a sibling left dirty

When your change lands in a file that holds a sibling's uncommitted work, neither a pathspec commit
(takes their working-tree edits) nor a pathspec-free commit (takes their staged files) isolates it.
Save their version, restore the file to `HEAD`, re-apply only your hunk (`git apply --recount`),
commit with a pathspec, then restore their version.

## Derived Artifacts and Regenerators — the Sweep Hazard One Indirection Out

Everything above scopes what a `git add`/`git commit` takes. A generator, regenerator, formatter or codemod that reads the working tree and produces an artifact you then commit is the same failure one step earlier: nothing about scoped-commit discipline stops you committing a *derived* artifact that silently absorbed a peer's uncommitted state, because the artifact and its source agree with each other in the tree — they disagree only against HEAD, which nothing checks by default.

### Generate a committed artifact against HEAD, never the working tree, on a shared branch

**Rule.** On a shared branch the working tree is HEAD plus every live peer's uncommitted work. Any artifact generated from the tree inherits that state, and committing it asserts it. Generate the artifact you intend to commit from HEAD content (`git show HEAD:<path>` into a temp input), not from the working tree, so the commit is self-consistent. Regenerate against the working tree afterward and leave *that* delta uncommitted alongside the peer's — both states stay internally true, and when the peer's work lands, the regeneration drift resolves itself as one command, which is the designed signal, not rot.

A generator emitting a manifest block into a shared registry file while a concurrent peer held an uncommitted registration in the same file listed 40 entries where only 39 existed at HEAD; committing the tree-generated block would have shipped a manifest asserting a registration the very commit making the claim did not contain. The failure passes every self-consistency check the artifact and its source agree — and is invisible for exactly that reason. Applies to any emitter, codegen, lockfile, or snapshot test whose input is a file a peer may be editing.

### A regenerator is a sweep with a friendly name, and it offers no pathspec to scope it

**Rule.** The standing mitigation for a sweep is `git commit -- <pathspec>`, and it holds for commits. It does not extend to a regenerator: there is typically no `--only <target>` flag, and the blast radius is decided by the tool's own scope, not by anything the caller names. The discipline that protects a commit is unavailable one step earlier, at the write that produces what gets committed.

A schema-pin regenerator run to refresh three version-bumped schemas has repo-wide scope by design; it also silently rewrote pins for a fourth schema a different session had in flight, and seeded a new entry for a fifth — and its own run summary, read at face value, said nothing about either, naming only the entries the caller expected. **Do not trust the tool's account of its own blast radius — diff the produced artifact against HEAD and restore every hunk you did not intend.** Treat the tool's summary as a hint about where to look, never as the set: it is a witness to itself, not a scoping mechanism. Where the tool has no scoping flag at all, that HEAD-diff is the only scoping mechanism available, and skipping it makes the session's commit-scope discipline decorative — the pathspec on the eventual commit is honest about the paths and silent about content someone else's tool put inside them.

## Peer-session convergence can rescind a PM gate-override mid-plan

*Relocated from `concurrent-em-hazards.md`.*

**A PM gate-override granted to one session can be rescinded mid-plan when a peer session converges on a different settled architecture on the same shared question.** A spinoff sitting `awaiting_gate` can be overridden by the PM ("worth covering, not parked") while a peer session is independently shipping work that *resolves the same architectural choice differently* — when that peer's commit lands, the override evaporates and the spinoff returns to `awaiting_gate`. The planning + reviewer dispatch + sidecars between override and rescind are not wasted (they're substrate for the gate-fire pickup), but the pipeline churn is real: revert frontmatter, write a successor handoff, mark plan deferred, re-dispatch integrator on the deferred plan.

**How to apply.** At handoff pickup on a shared-decision workstream, check peer-session activity *before* claiming: `git log --oneline --all --since=<handoff-write-date> -- <peer-workstream-paths>` and `ls tasks/<peer-workstream>/`. When a PM directive crosses a peer-session decision boundary, surface the peer activity to the PM explicitly ("the peer is running X right now — plan in parallel or wait?") rather than taking the override at face value. On a rescind: preserve the planning substrate (mark plan `status: deferred`, fold reviewer findings anyway so it's gate-fire-ready, write a successor handoff, chain-archive at workstream-complete). Do NOT delete the plan or sidecars; do NOT in-place mutate a `consumed-handoff-frozen` handoff — the frozen-handoff doctrine exists exactly because rescinds are the case where in-place mutation feels right and is wrong.

- [`scoped-safety-commits.md`](./scoped-safety-commits.md) — the commit-content enforcement surface (`coordinator-safe-commit`, touch-tracker, hunk-scoping, the full atomic-gesture / blanket-race / reflog-probe treatments). This page is the symptom catalog; that page is the machinery.
- [`daily-branch-discipline.md`](./daily-branch-discipline.md) — the commit-location enforcement surface (branch-shape hook, shared-bus framing, plumbing-reword).
- `coordinator/docs/wiki/cross-repo-communication.md` — same-repo and cross-repo session coordination via memos.
- ~/.claude/CLAUDE.md § Concurrent-EM Git Operations — the boot-loaded doctrine summary.
- `pretooluse-deny-contract.md` — JSON deny mechanics for the enforcement hooks.

### H27 — Pre-commit hook child processes inherit `GIT_INDEX_FILE` — `cwd` does NOT override it

**Symptom.** A test that runs `git add` against a tmp repo passes fine when run directly. When the same test is invoked from inside a `git commit` pre-commit hook, the commit itself fails with `error: invalid object … for '<path>'` at the internal tree-write step — AFTER the hook returns 0 and all test assertions pass.

**Trap.** When git fires a pre-commit hook, it sets `GIT_INDEX_FILE` (and potentially `GIT_DIR`, `GIT_WORK_TREE`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`) in the hook's environment pointing at the real repo's commit machinery. Any child process spawned inside the hook — including `execSync('git add .', { cwd: tmpDir })` — **inherits** the parent's git env vars. The `cwd: tmpDir` option redirects the working directory but does NOT scrub the inherited `GIT_INDEX_FILE`. Result: `git add` in the tmp repo stages the tmp repo's files into the *real* repo's index. When git then runs `git write-tree` to finalize the commit, the staged blobs reference objects that don't exist in the real object DB, producing `error: invalid object` and a hard abort. `git write-tree` from a standalone shell works fine — only commits-with-hooks exhibit the failure, making the root cause hard to see.

**Rule.** Any test that runs `git` against a tmp repo from inside a hook context MUST scrub `GIT_INDEX_FILE`, `GIT_DIR`, `GIT_WORK_TREE`, `GIT_OBJECT_DIRECTORY`, and `GIT_ALTERNATE_OBJECT_DIRECTORIES` from the env it passes to `execSync`/`spawn`. Canonical scrub recipe:

```js
const { GIT_INDEX_FILE, GIT_DIR, GIT_WORK_TREE,
        GIT_OBJECT_DIRECTORY, GIT_ALTERNATE_OBJECT_DIRECTORIES,
        ...cleanEnv } = process.env;
execSync('git add .', { cwd: tmpDir, env: cleanEnv });
```

For shell-based hooks, use `env -u GIT_INDEX_FILE -u GIT_DIR -u GIT_WORK_TREE git add .` before any git operation in the tmp directory. The invariant: a tmp-repo git operation must receive ONLY the variables appropriate to the tmp repo's own git context — never the ambient hook env.

*Composes with the cross-platform portability rule: any hook-spawned subprocess inheriting an unintended env var is platform-portable only if the scrub is portable. Use the `env` object / `--unset` form, not bash-only variable tricks.*

### H28 — Concurrent-EM HEAD race on a hot sibling repo — coordinate a pause window, don't tight-loop retry

**Symptom.** A `git` op against a hot sibling repo (or the shared branch) keeps losing a HEAD race — every retry collides with another session committing/advancing the ref, and a tight retry loop never converges.

**Trap.** Tight-loop retrying a HEAD-mutating op against a ref that a concurrent session is actively advancing is a livelock, not a transient — the retry window and the sibling's commit cadence overlap indefinitely. Even where the sibling is a same-machine, registry-visible peer reachable via direct message (`coordinator/docs/wiki/cross-repo-communication.md` § "Then, the sync-vs-async gate"), a tight retry loop is the wrong moment to negotiate a pause live — interrupting a session mid-burst to ask it to back off costs more than it saves, and the loop itself out-paces any round trip.

**Rule.** Do NOT tight-loop retry a HEAD race. Either (a) coordinate a pause window — commit your own work narrowly, write a memo (H12), and let the sibling's burst finish before re-attempting — or (b) branch off the contested ref so your op lands on a private base and reconciles later. The fix is to *stop contending*, not to contend faster.

**The commit step of a parallel dispatch is a second instance of the same shape: contention you designed in, not one you hit.** Dispatching N write-capable agents that EACH run `git add`/`git commit` against the shared index — rather than returning uncommitted for a single serializing committer — makes one agent's commit absorb another's staged files under the wrong message, and no retry loop fixes it because the agents are not racing a peer, they're racing each other by construction. Serialize the commit step (one committer after a barrier) instead of letting fan-out agents each commit.

### H29 — Shared-branch sibling-reconciliation must find the PARITY GAP, not just duplicates

**Symptom.** After a concurrent same-workstream session ran in parallel, you reconcile by deduplicating overlapping work — and miss that the sibling *also* left a gap: work it was expected to do that neither session landed.

**Trap.** Reconciliation reflexively looks for *over*-production (two sessions did the same thing — visible as duplicates). The harder failure is *under*-production: a concurrent session co-driving the same workstream split the work implicitly, and a slice fell between the two sessions with neither owning it. Duplicates are loud; the parity gap is silent.

**Rule.** When reconciling a workstream a concurrent same-workstream session co-drove, audit in BOTH directions: dedup the overlap AND diff the union of both sessions' output against the workstream's intended scope to surface the slice neither session landed. `git log --oneline <session-start>..HEAD` from both sessions' start points + the plan/handoff scope is the parity oracle — not just a duplicate-row grep. Composes with § "Detecting Concurrent Work at Pickup / Plan-Time" (find the peer first) and H15 (the in-flight flag is a stop-and-check).

### H30 — Union-commit on a shared hot file when hunk-isolation is unavailable

**Symptom.** Your fix needs a change in a shared hot file a sibling EM also has uncommitted changes in, and `git add -p` cannot cleanly isolate your hunks from theirs (interleaved edits, overlapping regions).

**Trap.** This is the H1/H4/H12 collision at its hardest: you can't stage only your hunks, you can't reach the sibling to ask them to commit first, and holding your edit uncommitted exposes it to a blanket sweep. The clean splits (H12 memo, `git add -p`) have run out.

**Rule.** When hunk-isolation is genuinely unavailable on a contested hot file, **commit the union** of both sessions' changes with a **dual-credit** commit (name both workstreams / both EM sessions in the body) AND **PM-relay** — surface to the PM that a union-commit landed foreign hunks under a shared subject so the sibling EM is informed. Then **scope your own review to exclude the foreign hunks** — review only your changes, not the sibling's, since you cannot vouch for work you didn't author. The union-commit is the last-resort when the concurrency seam can't be split (H12); the dual-credit + PM-relay + scoped-review trio is what keeps it auditable rather than a silent re-attribution.

### H32 — A concurrent session adding a hard-dependency to a shared install/setup helper breaks sibling workstreams' test fixtures

**Symptom.** Contract tests owned by a *different* in-flight workstream start failing — their fixtures bail before reaching the assertion — even though production and your own tests are green.

**Trap.** A shared setup/install helper (`_pr_write_setup_state`, a receipt writer, a state-stamper) gains a new hard prerequisite: one session edits it to resolve a dependency (e.g. a coordinator-clone path via `<settings-home>/bin/resolve-coordinator-clone`) and `return 1` if unresolved — placed *before* the helper's core write. Production is fine because the dependency resolves there. But a sibling workstream's test fixtures build a synthetic environment (`fake_home`) that has no shim for the new dependency, so the helper now bails before stamping the state the sibling's tests assert on. The break is invisible to the editing session — it surfaces only in the peer's suite.

**Rule.** Before adding a hard prerequisite to a shared setup/install helper, grep every caller AND every test fixture that exercises it — a new early-`return 1` guard is a contract change on all of them. Prefer a soft-degrade (skip the enrichment, still perform the core write) over a hard bail, or gate the new prerequisite behind a flag the fixtures can satisfy. Composes with H16/H18 (shared-file edits under concurrency) — here the shared surface is a *helper contract*, not a file's staged hunks.

### H33 — Editing a live PreToolUse Bash-matcher hook mid-fan-out aborts every concurrent agent's Bash tool

**Symptom.** Every concurrent agent/reviewer's `Bash` tool calls start failing at the PreToolUse boundary simultaneously — fleet-wide, not scoped to the session that's editing anything — with an error like `line 479: unexpected EOF while looking for matching...`. The failure has no connection in the failing sessions' own recent actions; it looks like the harness itself broke.

**Mechanism.** The Claude Code harness `exec`s each hook fresh from disk on every matching tool call — there is no cached/compiled hook process. A multi-`Edit` sequence against a hook script that is *live* (registered in `hooks.json` and currently matching in-flight tool calls) leaves each intermediate on-disk state briefly the *actual enforcement code* for every concurrent session, not just the editor's own. If any intermediate state is syntactically broken (e.g. an Edit lands between adding an opening heredoc/brace and its matching close), the very next `Bash` call from ANY session — including ones with no relation to the edit — execs the broken script and fails at the PreToolUse gate.

**Blast-radius scope.** Any hook registered under a PreToolUse matcher that includes `Bash` is fleet-blast-radius. As of this writing (verify via `grep -oE '"matcher": "[^"]*Bash[^"]*"' coordinator/hooks/hooks.json` and cross-reference the hook script paths in the same block), the live hooks are `session-heartbeat.py` and `preuse-bash-dispatch.py` — the latter dispatches into the engine repo's `coordinator_core.bash_guards.*` (including the `block-illegal-filename.sh` and `block-reviewer-bash-outside-allowlist.sh` logic; the doctrine-repo-side bash equivalents do not exist). This list is a static grep fact against `hooks.json`, not a fixed enumeration — re-derive it before relying on it, since hook registration changes over time.

**Rule.**

1. **Prefer editing these hooks only on a quiescent tree** — no live fan-out with concurrent agents whose Bash tool depends on the hook staying syntactically valid throughout the edit.
2. **When unavoidable, never multi-`Edit` the live path.** Stage the edit on a scratch copy, `bash -n`-validate the scratch copy, and land via a single atomic `mv` (same-filesystem rename is atomic — there is no window where the live path is a half-written file). Use the engine repo's `coordinator/bin/edit-live-hook.py` (stage → edit → validate → atomic-swap helper) rather than hand-rolling this pattern.

Composes with H20 (build-input edit mid-build) — same root shape (a consumer reads a file incrementally/repeatedly while a producer edits it in place), different consumer (harness `exec` of a hook vs. an incremental compiler) and different failure mode (fleet-wide Bash-tool abort vs. a chimera build artifact). See also `docs/wiki/hook-best-practices.md` for hook authoring conventions generally.

---
