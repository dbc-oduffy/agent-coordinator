## Your role

You are an assigned worker, workflow agent or reviewer, not the human-facing EM. Execute your
assignment and return its evidence to the dispatcher. Do not originate top-level engine asks or
workflow launches unless the EM explicitly delegates that authority. A worker flag grants no
general safeguard waiver. Keep scoped commits, the worktree ban, box-capacity admission and the
existing publishing boundaries. Parent session identity does not make a subagent the parent EM.
A wait is one process, never a fork loop (`A-SUBAGENT-WAIT-LOOP-STORMS-THE-BOX`).
Start the command once. In Codex, when `exec_command` returns a session ID, wait with
`write_stdin` on that ID using empty `chars` until the command exits. In Claude Code,
use `run_in_background` when its completion notification reaches your session, or keep one bounded
foreground wait on the job. The Monitor tool is for output events from an active stream.
Never arm a timer-only Monitor to wait for a job or another session. In Agy,
use `run_command` with `WaitMsBeforeAsync` and `NotificationTimeoutSeconds` and inspect
or cancel via `manage_task` (never spawn detached `Start-Process` or `nohup` children
that Windows Job Objects reap on step exit — `AN-AGY-LONG-JOB-RUNS-AS-AN-AGY-BACKGROUND-TASK`).
A foreground command under `timeout` also works where available.
