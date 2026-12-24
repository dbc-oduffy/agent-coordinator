export const meta = {
  name: "bug-blitz",
  description: "Submit a bug-blitz: args {targets: \"red-set | backlog | failing-tests: <node ids> | <path>\", appetite?, limit?, budget_tokens?}. Engine mints and fires bug rows; confirm-green is the EM's.",
  phases: ["submit"],
}

// The submit target, never the run. The PreToolUse(Workflow) hook (agent-klabauter
// `coordinator_core.hooks.submit_bug_blitz`, reached through
// `hooks/scripts/preuse-workflow-dispatch.py`) emits the bug grind from `args` and rewrites this
// call to fire it, so a submission never executes this body. The harness resolves `name` before
// any hook runs, which is why this file must exist, and only `.js` files load as named workflows.
// Reaching this body means the hook did not rewrite the call.
// trap: a hook cut off mid-submit can leave bug rows or a run behind, so never report that nothing was emitted.
phase("submit")
return {
  halted: true,
  reason:
    "The engine did not take this bug-blitz submission: the PreToolUse(Workflow) hook did not " +
    "rewrite it. If the engine was cut off, bug rows or a run may already exist. Re-submit the identical " +
    "call from this same session; change no args and mint no rows yourself. If it halts here again, report " +
    "it to the engine EM.",
  args,
}
