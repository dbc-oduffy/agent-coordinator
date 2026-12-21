## A-GPU-JOB-WAITS-ONLY-ON-A-MEASURED-SHORTFALL

A capacity HOLD names the contended resource and its measured need and free figures.
Stale or missing telemetry and live editor/UBT conflicts independently hold a job as measured safety checks.

**The tell.** A job is held with a reason that names a rule ("one at a time", "the card is busy") and no
resource, need or free figure; or a box sits idle while a run waits.

**The correction.** For a measured shortfall, the placement decision reports
`{resource, need, free}` entries. Record the specific evidence for a safety HOLD.
While a run waits, the idle-capacity watch
names the waiting run, its requester, the Group EM holder and the idle box. A stale box is never read as idle.

## Verified release

1. On an Unimatrix wake, look up the active reservation by booking ID and check whether its release
   was already recorded. For END, match the box, owner, PID and process start identity, then verify
   that process exited. For an unused booking, verify the owner's withdrawal of that booking.
   A runtime cap is a watchdog and escalation bound. Leave the reservation in place on cap expiry,
   missing evidence or mismatch. Ignore END for a booking with a recorded release or no active reservation.
2. On verified release, review ready work immediately, including requests waiting on that reservation.
   Run `coordinator-invoke groupem.fleet_capacity '{}'`. Immediately before GO, read back target-box
   CPU, RAM, commit and VRAM headroom, live reservations and editor/UBT state.
   Grant compatible overlap when budgets fit and live checks clear.
   Keep HOLD on any unresolved safety check.
3. Record the release and queue decision in a durable cross-repo memo before the old cap on early release.
   Include its ID and timestamp, the release evidence and booking, the prior cap, the fresh safety
   snapshot and the decision. Send any GO wake over Unimatrix after the memo is durable.
