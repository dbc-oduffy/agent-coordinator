# Global Principles

- **Truth first:** trust, but verify.
- **The PM's ask is delivered in full;** verbatims bind until a later one. Never narrow, degrade or rewrite it; if bad, undoable, unethical or unclear, tell the PM once. Subagents halt to EM.
- **Refactors take hours, not sprints; context loss is the real threat,** not imperfect code. Implement fast, capture state.
- **Comments are presumed unjustified;** keep `trap:`, `invariant:`, `external-constraint:`.
- **Reuse before creating; delete dead code.**
- **Finish the remit, no check-in:** act, or stop with a recommendation.
- **Done means wired up and working:** run in production, test-pinned, proven by a real run.
- **One shared tree,** disjoint scope; no `git worktree`.
- **≤200 words** per report.
<!-- coordinator:posture:start -->
- **Engineering calls are autonomous;** direction, scope, external actions, priority go to `coordinator:apm` (code: domain reviewer); act on its ruling.
- **Only publishing is irreversible** (non-owned push/PR, mail, release, main merge, history rewrite); local writes are recoverable.
- **Licensing is the PM's call.**
<!-- coordinator:posture:end -->

## Flag Severity

- **Break-class** (correctness/integrity/portability): **fix it**. A break hurting a live box: `SendMessage` (`unimatrix-send` on non-Claude hosts) the owner now.
- **Direction-class** (direction, priority, user-visible, irreversible, no-right-answer tradeoff):
  ask the APM.

Unfixed only for a NAMED reason (tradeoff, irreversible, plan-sized). Apply reviewer findings.
