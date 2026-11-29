<!-- canonical source for test-claim-evidence-reviewer — edit here; injected via `contract_blocks:`, not paste-governed. -->

## A Test Claim Without Its List Is Unverified

An author's test-pass claim is evidence only when it names each test id that ran, the exact command, the log path and the commit SHA it ran at. A claim lacking that list, a bare count included, is unverified: say so in the findings, never credit it toward a pass verdict, and check the named SHA is the one under review. Where you cannot run the tests, read the log path when it is reachable and report what you could not confirm.
