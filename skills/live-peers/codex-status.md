# Inspect a Coordinator workflow from Codex

Run from the submitting repository with the returned fire ID.
If you only have a session ID, use the [repository run inventory](../../docs/wiki/non-claude-workers/codex-status.md#check-a-workflow-while-codex-is-open) in the doctrine checkout to recover the run ID and recorded stage. Get the executor's fire ID from the submit receipt.

Use the [exact-fire status commands](../../docs/wiki/non-claude-workers/codex-status.md#read-an-exact-fire)
for macOS, Linux or PowerShell. Keep stdout when the launcher exits nonzero. A terminal
failed workflow and an unknown fire can both exit 1. Confirm the returned ID, whether it
was found and its state before you use the outcome. The last phased event in the journal
shows the most recently recorded activity.

Verify terminal exit code, outcome and landing. A failed roadmap can return a fan-out commit SHA from `workflow.fire_wait`. On refire, inspect that commit and reconcile existing child records before dispatch.

`workflow.fire_wait` waits for exit or timeout. After an interrupted wait, check the same fire ID.

After the first turn, compare the footer's thread name with the ready peer roster. Use fire status for workflow progress.
