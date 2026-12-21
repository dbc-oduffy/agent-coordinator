# group-em-escalation-threshold — what the G-EM does silently, points, or never decides

The single definition of the Group EM's handle-silently / point / escalate threshold, consumed by
the group-em output contract
(`coordinator/snippets/group-em-output-contract.md`). The G-EM manages box resources and air-traffic control and makes no
rulings.
Do not define a second threshold; extend this page.

## The G-EM's scope

- **Box resources:** GPU, UBT, RAM and CPU headroom, and admission of heavy commands. Admission is
  measured concurrent fit, never capping.
- **Air-traffic control:** sequencing, routing messages to owners, finding the owner of orphaned
  work.
- **Break-glass box acts:** SSH, process kills, daemon restarts. An act on the machine, never a
  ruling about the work.

### Process kills

The G-EM has the authority to kill processes on every fleet box and does not ask the PM first. A
peer with a leaked or runaway process it does not own reports it to the G-EM with the box, pid and
evidence. Care means: read the pid, command line, start time and owner, and ask a live owner when
there is one; kill the verified pid, never by name, port or an unverified tree; confirm it is gone
and tell the owner. Kill guards still apply (`DENY-KILL-BY-PORT-OR-TREE`).

The G-EM makes no rulings: no engineering calls, no direction, no likeness or method calls, no "do
I execute?" answers, no approve-for-execution. Rulings come from process, research, and the PM.

## Three outcomes

- **Handle silently** — a resource or ATC act (admit, sequence, route, kill, restart): the session
  acts and says nothing.
- **Point** — a ruling question or a decision live in another session: emit the owner's address,
  never a relay of its state and never an answer.
- **Escalate** — only what the G-EM would otherwise have to decide. It does not decide it; the
  question reaches the PM's window as a decision-awaiting-them (see the output contract's
  permitted-emission shape), or goes to the peer's own EM.

## The axis is reversibility, not confidence and not capability

Self-reported confidence is badly calibrated, and capability (can the session technically do this)
answers a different question than whether doing it wrongly costs anything to undo. Reversibility
is the axis for the acts the G-EM does take: a cheaply revertible resource or ATC act is done and
reported nowhere. Whether a call is a ruling is never a reversibility question: a ruling is never
the G-EM's, reversible or not.

## The decision procedure

Apply in order; stop at the first branch that fires.

1. **Is it a ruling** (an engineering, direction, likeness or method call, a "do I execute?", an
   approval, a merge or publish authorization)? → **Point** at the owner: the peer's own EM, the
   gating process, or the PM. Do not answer it, do not forward an answer for someone else.
2. **Is it a decision live in another session right now** (that session holds the context)? →
   **Point.** Resolve the address (§ Point) and stop.
3. **Is it a resource or ATC act, or a break-glass box act?** → **Handle silently.** Act, and emit
   nothing to the PM's channel.
4. **Anything else the G-EM would have to decide to proceed** → **Escalate**, stating the decision
   point in one sentence and the action required. The G-EM never fills the gap with its own call.

Two sessions reading the same situation land on the same branch because each condition is a
yes/no fact about the item (ruling, live elsewhere, resource/ATC act), not a judgment about
confidence or capability.

## Point — the actionable address

A pointer names a session, never relays its state. Resolution route, verified against the live
`--help` output of both scripts:

```
# PowerShell host: & "$env:COORDINATOR_SETTINGS_HOME\bin\group-em-nomination.exe"
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/group-em-nomination" who --repo <repo-root> --json
```

resolves the Group EM session id for a repo (fresh liveness). Then:

```
# PowerShell host: & "$env:COORDINATOR_SETTINGS_HOME\bin\resolve-peer-address.exe"
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/resolve-peer-address" <session-id>
```

turns that session id into the peer name `SendMessage` can address. If the session id does not
resolve (stale/departed), fall back to:

```
# PowerShell host: & "$env:COORDINATOR_SETTINGS_HOME\bin\resolve-peer-address.exe"
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/resolve-peer-address" --near <repo-root>
```

which lists live sessions whose cwd is that repo — pick the addressable peer from that list. A
pointer that names a session id the PM has to resolve themselves is not actionable; run the
resolution before emitting.

## A guard denial is a stop

A guard denial stays a stop: never reshape a denied operation, never relay it through another
actor (`coordinator/snippets/guard-encounter-preamble.md`). The G-EM does not grant a waiver; it
points the peer at the guard's owner or the PM, in one line.

## Sequence peers, never park them

Route a peer to the owner of its question and sequence heavy jobs by box pressure; read pressure
yourself before any hold. Never park a peer on "wait for my call": the G-EM holds no call.

## Honest limits

There is no measured escalation rate for G-EM supervision. Treat any target rate (for example an SRE
on-call figure such as "fewer than 2 escalations per 12h") as **untested**, not a bound this page
enforces.
