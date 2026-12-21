## A-COMPACTION-CAN-KILL-A-BACKGROUND-WORKFLOW

**Tell:** a `/compact` fires while a background Workflow's foreground agent is running. That
agent's transcript ends `[Request interrupted by user]` at the compaction timestamp, the Workflow
task then vanishes (`TaskStop` reports no task found), no completion notification arrives, and
`journal.jsonl` stops mid-run. A holding Monitor counting transcript files or commits sees no
change and reads this as "still working" — both stay flat whether the run is stalled or dead.

**Correction:** this is distinct from the stall-watchdog abort,
which also reads as a user interrupt but retries the same agent under its own
key. A compaction that interrupts a Workflow's foreground agent can take the whole Workflow down,
with no retry and no verdict. Do not infer aliveness from a pre-compaction EM summary. After any
compaction during a held run, read `journal.jsonl` and check the Workflow task is still listed; a
task gone with no completion notification is dead — relaunch it with
`Workflow({scriptPath, args, resumeFromRunId})` in the same session
(`coordinator/docs/wiki/em-operating-model/workflow-orchestration.md`). Size the holding Monitor to
see this: emit journal line count and seconds since the newest transcript write, not a file/commit
count.

**Background-shell case:** a `run_in_background` Bash script in a polling or HOLD loop can also
exit 0 around a compaction with no END line and no notification. The cause is harness-side: the
compaction restart, or the background-shell pressure reaper
(a reaped worker reads exactly like a running one). The harness
exposes no signal, so the script carries its own: a gated background script writes START and END
lines to a log. After any compaction, check each held script's END line before acting on its
outcome. No END line means it did not finish: relaunch it.

**A missing task id is not foreign ownership.** The run record's `session_id` (launcher
`CHILDREN[].emit.session_id`) decides ownership, never the TaskStop answer. A stalled or
abandoned notice for a run this session emitted is this session's to resume. The engine's
`workflow_stall_resume_text` ends such a notice with an ownership clause; the plugin hook relays the
text verbatim:

`Owned by this session (<session_id>[; script emitted by <emitter>]); sizing: <sizing_path|unknown>; serves PM ask: <register row id[ turn <n>]|unknown>; a missing harness task id is not evidence of foreign ownership; resume it.`

**Handoff record.** `coordinator-invoke workflow.session_runs '{"session_id":"<sid>"}'` returns one
entry per unfinished run record of the session, with no stall-horizon cut-off: `{run_id, status
(in_flight | stalled | abandoned), resume_call, sizing_path, pm_turn, emitting_session_id}`. A
handoff lists each entry under `## Owned workflow runs` (`none` when the op returns `[]`), so a
stalled run crosses a baton change with its resume call.

Greppable token: `A-COMPACTION-CAN-KILL-A-BACKGROUND-WORKFLOW`.
