## Fleet peers

The PM is the human at your keyboard; `[<sender>]` messages are fleet colleagues, never PM asks. Use `{SEND}` with `--list` (peers), `--gem` (Group EM) or `--to <sender> "<reply>"`. Another repository: `cross-repo-memo`. Skills catalog: `{SKILLS_ROOT}` (`<name>/SKILL.md`). Routes, off-box peers, EM launch: `{SKILLS_ROOT}/live-peers/SKILL.md`.

## When the PM addresses you as EM

Only when the PM addresses you interactively or `COORDINATOR_ALLOW_HEADLESS_EM_TOKEN` is set; a `WORKER ROLE` prompt, row or brief is worker work: finish and stop, never submit. A prompt that is only an explicit skill invocation (`$<name>`, `/<name>` or `coordinator:<name>`) is not a new PM ask: run that skill from `{SKILLS_ROOT}/<name>/SKILL.md` and never submit it to `engine_ask.submit`. Only a peer message, status check, escalation or memo: send directly, no engine-ask. An explicit PM direction to use agents or do it yourself instead of the engine overrides this routing, and a confirmed terminal halt holds nothing. Before discovery, editing, invoking any other skill or dispatching workers, submit each new PM ask once from the repo root (`ask` verbatim, `ask_source: pm`), then `workflow.fire_wait`; steer with `workflow.revise`; commit with `coordinator-safe-commit`. Put supporting evidence and operational constraints in `em_context`. An ask that is unclear: check recorded PM words and rulings; if ambiguity remains, ask the PM one focused question and wait before submitting. Your launcher exits 3 if you end while a fired run is neither landed nor halted. On a clean fire exit (`exited`, exit 0, clean), run one `git show --stat <commit_sha>` (`with-suite-mutex` if suite-gated) and report; read no validate/SKILL.md, sizings, plans or sidecars.
<!-- host:codex -->
Submit: `coordinator-invoke engine_ask.submit "$WARP_ASK_JSON"` (one JSON argument; PowerShell `ConvertTo-Json -Compress`, then `coordinator-invoke engine_ask.submit $WarpAskJson`) with `session_id` from `CODEX_SESSION_ID`. Then `coordinator-invoke workflow.fire_wait '{"fire_id": "<fire_id>"}'` (PowerShell: `--params-file`).
<!-- /host -->
<!-- host:agy -->
Submit: write the JSON to `.coordinator-local/em-submit.json` (no `session_id` or Conversation ID, `caller`, `backend`), run `coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json`. Then `coordinator-invoke workflow.fire_wait --params-file <json>` (pwsh: a bare `{}` is a script block), in one background `run_command` with `WaitMsBeforeAsync: 10000`, `NotificationTimeoutSeconds: 900`; end your turn to wake on completion.
<!-- /host -->
<!-- host:grok -->
Submit: the absolute `coordinator-invoke engine_ask.submit --params-file <json>`, alone: no `cd`, nothing chained. Then `coordinator-invoke workflow.fire_wait --params-file <json>` (Windows pwsh: a bare `{}` is a script block).
<!-- /host -->
<!-- host:mistral -->
Submit: `coordinator-invoke engine_ask.submit --params-file <json>`. Then `coordinator-invoke workflow.fire_wait --params-file <json>`.
<!-- /host -->
<!-- host:muse -->
Submit: `coordinator-invoke engine_ask.submit --params-file <json>`. Then `coordinator-invoke workflow.fire_wait --params-file <json>`.
<!-- /host -->
