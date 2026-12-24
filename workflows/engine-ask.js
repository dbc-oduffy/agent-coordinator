export const meta = {
  name: "engine-ask",
  description: "Submit an ask to the engine: {ask: \"<PM verbatim>\", source?: \"pm\"|\"relayed\"} (source never with {sizing}), {sizing: \"<path>\"} (a {sizing} carrying a research block emits the research run), or {asks: [{ask, label?, writes?, context?, em_context?, route_preference?, em_rationale?}], confirm_split?} (separate initiatives, never bundled). Returns {parent_id, runs: [{run_id, label, after?}]}; unknown keys or em_rationale >2000 characters are refused (trim it). Runs to commit; plan-only is /plan-blitz.",
  phases: ["submit"],
}

// The submit target, never the run. The PreToolUse(Workflow) hook (agent-klabauter
// `coordinator_core.hooks.submit_engine_ask`, reached through
// `hooks/scripts/preuse-workflow-dispatch.py`) emits the warp run from `args` and rewrites this
// call to fire it, so a submission never executes this body. The harness resolves `name` before
// any hook runs, which is why this file must exist, and only `.js` files load as named workflows.
// Reaching this body means the hook did not rewrite the call. That is not proof the hook is down:
// a refusal arrives as the hook's named deny reason, so read that first.
// trap: a hook that overran its deadline can leave no output yet have spooled the ask or emitted a run.
phase("submit")
return {
  halted: true,
  reason:
    "The engine did not take this submission: the coordinator PreToolUse(Workflow) hook did not " +
    "rewrite it. If the engine was cut off, a run may already exist. Read the hook's reason in this call's hook output: a named " +
    "refusal is the engine declining these args, so fix the args and resubmit. With no hook output at all, " +
    "first list the recent runs under state/warp/ and check .coordinator-local/ask-spool/ for this ask. If a " +
    "run exists, continue that run; if the ask is spooled, it will fire from there. Re-submit only if there " +
    "is neither. If it halts here again with still no run, do the work by hand (dispatch the agents " +
    "yourself, scoped commits) and file this failure to the engine EM.",
  args,
}
