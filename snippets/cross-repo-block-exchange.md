# A cross-repo block opens a conversation

A leg blocked on a sibling repo may not be parked on the word "blocked". It rests only on an
**addressed, answered exchange**. The three conjuncts below are the whole operative rule.
Refused shortcuts: sending and waiting, an fyi, addressing a repo or mirror instead of a `--list-receivers` id, an undelivered draft, a hand-written reply, an unrelated inbound memo, a bare receipt ack, and prose like "we agreed in session".

## The three conjuncts

1. **Declared** — the leg's `external_gate` entry names `owner_repo` and carries
   `closure_key: {kind: memo-thread, id: <basename of the memo we sent>}`.
2. **Addressed** — that memo has a sent record (`memo_sent_records.iter_view`) with a non-null
   `delivery_commit_sha`, a `delivered_to` under the receiver's `cross-repo/inbox/`, a `--list-receivers`
   receiver id, and `kind: ask` or `consult`.
3. **Answered** — an inbox or archive memo `from: <owner_repo>` whose `in_reply_to` names that
   basename, whose body takes a position on the ask.

**Answered "no" satisfies conjunct 3.** Silence never does, and is never an answer.

## What this does not do

- **Sending is not exchanging.** Conjunct 3 exists to refuse exactly that.
- **It clears nothing.** `cleared: true` remains the only clearing path; this predicate governs
  whether a leg may *rest while still blocked*.
- **It grants no commit right.** No standing cross-repo grant survives, in either
  direction. An answered "no" ends the exchange, not the boundary.
- **It builds no channel.** The inbox, the outbox, and the sent records carry it.

## Where it goes when unanswered

An addressed memo with no answer is an open escalation, not a rest. Its disposition comes from
`coordinator/docs/wiki/dispatching-parallel-agents/group-em-standing/group-em-escalation-threshold.md` — do not invent a second threshold.

## What the report must say

Where a plan is unstamped because of a cross-repo leg, name **which conjunct failed** —
undeclared, unaddressed, or unanswered — never "blocked on `<repo>`". Tripwire:
`A-SENT-MEMO-IS-NOT-AN-EXCHANGE`.
