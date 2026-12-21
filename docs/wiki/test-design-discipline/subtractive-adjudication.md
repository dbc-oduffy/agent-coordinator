---
title: Subtractive adjudication
created: 2026-09-07
type: doctrine
related:
  - coordinator/agents/subtractive-adjudicator.md
  - coordinator/agents/overengineering-reviewer.md
  - coordinator/docs/wiki/reviewer-pipeline/review-integration-doctrine.md
  - coordinator/skills/spinoff/SKILL.md
---

# Subtractive Adjudication

Rationale, worked verdicts, and the code-side enforcement spec behind
`agents/subtractive-adjudicator.md`. The agent file states the rules; this page carries the
argument and the examples.

## Why a seat exists whose default question is subtraction

The loop is structurally additive at every station. A reviewer's cheapest output is a finding; the
reviewer-applies-own-findings contract is *apply everything*, filtering having happened upstream; and the run's
terminal gates ask whether work is ready to go in. `plan-blitz` SKILL.md states the asymmetry as a
deliberate design choice — gating review on the EM makes addressing a finding cost effort and
ignoring it cost nothing, so review fires by default. That inversion is right for *getting* review
and is exactly what accretes across a wide run.

`overengineering-reviewer` is the fleet's only subtractive voice and is scoped to one question — is
this code too much for the question it answers — over the diff, at review time. Nothing at the end
of a run asks what should come back out of what the review layer itself added.

The adjudicator is that seat, and it is scoped as narrowly as Kira is. Kira is kept from becoming a
second general reviewer by a domain boundary and a self-test. The adjudicator is kept from it by an
address space: it can only name things the review layer produced.

## The authority boundary is structural, not remembered

No verdict may target anything but reviewer-applied additions, and that is not enforced by
asking the agent to remember it.

Every verdict the agent returns carries a `candidateId` and no other target field — no path, no
line, no symbol, no chunk, no sha. What a verdict *reaches* — the spine chunk for a
`spinoff-to-cap`, the commit range for a `kill-and-revert` — the landing resolves from that id and
the files the ledger records the applied change touched. The **revocation candidate ledger** the phase
computes is the entire address space, built from review-layer artifacts only: every finding whose
`## Findings Ledger` row for this run's sha range is `applied` or `deferred`, keyed
`<sidecar-stem>#finding-N`. Executor-built code has no finding id, so no verdict against it has a
spelling. The landing then joins each returned `candidateId` back against the emitted ledger and
drops the unmatched.

Two properties fall out, and both matter more than the prose:

- A future edit that widens the agent's prompt cannot widen its authority. Authority is the ledger.
- A ledger built from the wrong source — the run diff, an executor report — would widen it
  silently. So the ledger's *source* is the thing to guard in review, not the agent's wording.

The precedent generalised here is `workflows/plan-blitz.mjs`'s wave verdict: the last reviewer's
`plan.readiness_verdict` reply, read from the accumulated disk trail rather than the agents' in-band summaries, whose
PIVOT-overrides-`ready` reconciliation happens in the caller, over structured review output the
wave already holds — because a rule only a prompt enforces is discharged by nobody, least of all by
the one reader with a standing incentive to break it.

## Where the enforcement must live

The agent contract is inert without these. They belong in the phase that dispatches the
adjudicator, in the landing that consumes its return value — never in the brief.

1. **Ledger construction.** Build the candidate set from findings-ledger rows and reviewer
   sidecars for this run's sha range only. Stamp each candidate with `costRank`, computed by the
   size of the applied change, so the ranking is the code's and not the agent's — and with the
   finding's own `severity`, read from its sidecar entry. Rule 5 reads that severity; a ledger that
   does not carry it leaves rule 5 with no input, and the two steps disagree about what a candidate
   is.
2. **Id join.** Drop any `revoke`/`accept` whose `candidateId` is not in the emitted set; record it
   as `rejected: unknown-candidate` rather than discarding it silently. This is the boundary.
3. **Coverage gate — the null-result cost.** A candidate with no verdict is `unadjudicated`, never
   accepted. Any `unadjudicated` makes the phase result `INCOMPLETE`, and the run's terminal verdict
   line may not read `COMPLETE` while an adjudication is incomplete. Coverage is computed against
   the ledger, not asked of the agent.
4. **Accept attestation.** Reject an `accept` on a `costRank` 1-3 candidate with no `whyKept`, and
   an all-`accept` return with no `nullResultAttestation`. Schema-level, so the cheapest return is
   not also the shortest.
5. **Blocking-finding remit gate, keyed per finding.** A `revoke` over a candidate whose **own**
   `severity` is `P0` or `P1` applies where its `postReviewEvidence` names evidence that
   post-dates the review; with no such field it is refused as `rejected: re-review` and recorded,
   the `rejected: unknown-candidate` shape. Key on the finding's own severity, never on the
   reviewer's verdict over the whole review — that verdict says nothing about the nitpick beside
   the blocker. **Key on the value, never on presence:** `review-findings-body-contract` gives
   every finding a severity, so a gate reading "severity is set" holds every candidate — the
   review-level bug relocated, not removed. `P2` and `nit` are not blocking and need no
   `postReviewEvidence`. See § Vote, not veto.
6. **`spinoff-to-cap` never chains.** Resolve the spine chunk from the candidate's touched files.
   The return value has no dispatchable field and the runner must not re-queue on it. The verdict
   writes a spinoff *proposal* and sets the run's cap; minting is the PM's, afterwards.
7. **`kill-and-revert` fails safe.** Derive the range from the candidate's touched files, and revert
   automatically only where it is wholly inside this run's own wave-commit ledger and no later
   commit touches those paths; otherwise halt the run for a person with the range named. An
   unattended run reverting commits it cannot prove are its own is the irreversible-harm class,
   where a hard block is correct.

## The durable record

Every verdict lands in `state/mise-inventory/<run-id>-adjudication.md`, beside the run's own
inventory and keyed by the same `run_id`, so a later session that resolves the run resolves its
adjudication with it. It carries every candidate — revoked, accepted, refused, unadjudicated — with
reasons, plus any spinoff proposals and the null-result attestation. A verdict that reached no file
did not happen.

## Worked verdicts

**`revoke`.** A reviewer raised a `nitpick` asking that a helper's docstring name every caller. The
reviewer applied it, and the run's later waves added two more callers, so the docstring is already
wrong. Candidate `staff-eng-c3#finding-7`, disposition `applied`. Verdict `revoke` — the addition
created a surface that goes stale on the run's own subsequent work, which is worse than the absence
it replaced. Note the shape: the argument is about the *addition*, not about the code it annotates.
Note the evidence too — the two callers are the run's own later work, so this revoke stays in remit
even if the reviewer had marked the finding blocking. A revoke arguing the docstring rule was a bad
call in the first place cites nothing later than the review and is refused as `rejected: re-review`.

**`spinoff-to-cap`.** A chunk shipped a config axis with one live value because a reviewer's finding
asked for extensibility, and the reviewer converted it inline. The right answer is neither
patching the axis nor reverting the finding: the surface should be re-derived from the requirement.
Verdict `spinoff-to-cap` on the candidate, `slug: single-value-config-axis`, one-line topic; the
landing resolves the chunk. The run caps here; the spinoff is a proposal the PM authorizes with
`/spinoff <slug>`, and nothing in this run consumes it.

**`kill-and-revert`.** A reviewer applied a finding that widened a guard's matcher, and the
widened matcher now permits a shape the guard exists to refuse. The applied change's commits are this
run's own wave commits, untouched since. Verdict `kill-and-revert` on the candidate with one
sentence of danger; the landing derives the range. This is the verdict for *harm*, not for regret —
a change that is merely unwanted is a `revoke`.

**`accept` — a real one.** Candidate `overengineering-reviewer-c2#finding-1`, `costRank` 1: Kira
flagged a duplicated validation helper and the reviewer collapsed it into one call site,
touching four files. The temptation is to revoke on the grounds that a large integrated change late
in a run is risk. Verdict `accept`. `whyKept`: the duplication was the thing two later chunks in
this same run both edited, so the collapse is what kept their edits from diverging — undoing it now
re-splits a surface the run has already converged. That is what an accept costs: the reason it
earns its place, against the candidate the code ranked most worth removing.

## Vote, not veto

**Reviewers hold a vote over the run's final shape, and the gate keys on the finding, not on the
review.** A `revoke` over a blocking finding applies where it cites evidence post-dating the
review; one that cannot is refused as out-of-remit.

**Why the key is the finding's own mark.** A reviewer verdict is a claim about a review, and a
review carries findings of every severity: the worked case is a `BLOCKED` return with 11 findings,
11 applicable, 0 escalated, where a review-level key puts eleven candidates — nitpicks included —
behind one gate none of them earned. The ledger already stamps per-finding severity beside the
review verdict, so the correct key is in the record either way. It is the same axis
the convergence sampling rule states one gate over: sample on
applicability, never on verdict severity. A mechanism keyed on the very axis its sibling
gate rules out is a defect regardless of which way this one resolves.

**Why a vote and not a veto.** The adjudicator's own contract already forbids what a veto would
protect against — *a judgment you can only justify by re-reviewing the work is not yours*. Every
revoke that survives that contract rests on evidence that did not exist at review time, so it is
not an overrule; it reports that the run moved. No reviewer holds a veto over the future.

**Why not defer.** A held verdict is evidence of what the adjudicator wanted to do and never of
whether doing it would have been right, because the counterfactual is never run — the measurement
cannot answer the question it is collected for. It also accumulates to never: an ordinary `/mise`
run's ledger is empty and the phase records `NO-CANDIDATES` without dispatching, so a hold bites
only on runs chained behind a blitz.

**Why refuse rather than hold.** The boundary lives in the address space, not in the prompt. A
revoke that cannot name post-review evidence has nowhere to spell one, and the landing drops it by
the same join that drops an unknown `candidateId` — one construction, one field over.

## Verdict set

Four verdicts, closed: `revoke`, `spinoff-to-cap`, `kill-and-revert`, `accept`. The verdict object
carries a `candidateId` and no file, path, line or symbol target. The agent is read-only and is
not a general reviewer. A `revoke` over a P0/P1 candidate needs `postReviewEvidence`.

An adjudicator revoke is a vote, not a veto; the adjudicator verdict set is closed.

## Ordering, and what it composes with

The pass runs after the review waves and before the run's terminal report — after Kira's verdicts
and the reviewers' findings ledgers are on disk, before the exhaustion check renders
`COMPLETE`/`CONTINUANCE`.

It does not replace `plan-blitz`'s per-wave op verdict. That verdict runs per wave, is forward-looking, and
its address space is batons and plans: is this ready to go in. The adjudicator runs once at the
exit, is backward-looking, and its address space is the run's own findings: what should come out.
In a chained ceremony both run, at different times, over different objects.
