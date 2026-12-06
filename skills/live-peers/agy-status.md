# Inspect a Coordinator workflow and local peers from Agy

Run from the submitting repository with the returned fire ID. An interactive Agy EM session carries its native session ID in `$ANTIGRAVITY_CONVERSATION_ID` (matching `Conversation ID` in `<user_information>`); a `headless-em-launch agy` child carries `$COORDINATOR_SESSION_ID`.

## Check an active or exited fire

Resolve `<settings-home>` with the 3-step cutover rule (`$COORDINATOR_SETTINGS_HOME` when set — unless it still points at `~/.coordinator-claude-settings` after `~/.agent-coordinator-settings` exists — else `~/.agent-coordinator-settings` if existing or neither exists, else `~/.coordinator-claude-settings` when the legacy directory exists alone; on POSIX, `base="${CLAUDE_HOME:-$HOME}"` resolves `new="$base/.agent-coordinator-settings"` and `legacy="$base/.coordinator-claude-settings"`).

On macOS or Linux (`zsh` / `bash`), write or reuse `.coordinator-local/fire.json` (`{"fire_id":"<fire ID>"}`) or pass JSON directly:

~~~bash
"<settings-home>/bin/coordinator-invoke" workflow.fire_status --params-file .coordinator-local/fire.json
~~~

In PowerShell on Windows (`pwsh`, where a bare `{}` is a script block — always pass `--params-file`; omit `.exe` so Windows 11 Smart App Control `forwarder_route=py` `.cmd` shims and `.exe` launchers both resolve via `PATHEXT`):

<!-- TEMPLATE: PowerShell fire_status inspection -->
~~~powershell
$base = if ($env:CLAUDE_HOME) { $env:CLAUDE_HOME } else { $HOME }
$newHome = Join-Path $base ".agent-coordinator-settings"
$legacyHome = Join-Path $base ".coordinator-claude-settings"
if (-not $env:COORDINATOR_SETTINGS_HOME -or ((Test-Path $newHome) -and ($env:COORDINATOR_SETTINGS_HOME -eq $legacyHome))) {
    $env:COORDINATOR_SETTINGS_HOME = if ((Test-Path $legacyHome) -and -not (Test-Path $newHome)) { $legacyHome } else { $newHome }
}
$paramsPath = Join-Path (Get-Location) '.coordinator-local/fire.json'
New-Item -ItemType Directory -Force (Split-Path $paramsPath) | Out-Null
@{fire_id = '<fire ID>'} | ConvertTo-Json -Compress | Set-Content -LiteralPath $paramsPath -Encoding utf8NoBOM
$fire = (& "$env:COORDINATOR_SETTINGS_HOME\bin\coordinator-invoke" workflow.fire_status --params-file $paramsPath | ConvertFrom-Json).result
$fire | Select-Object fire_id, state, exit_code, outcome, landing
if ($fire.journal_path) {
    Get-Content -LiteralPath $fire.journal_path | ForEach-Object { $_ | ConvertFrom-Json } |
        Where-Object { $_.type -eq 'event' -and $_.phase } |
        Select-Object -Last 1 at, event, phase, label
}
~~~

`workflow.fire_wait` waits until exit or timeout. If a wait times out or is interrupted, check the same `fire_id` before deciding what to do. Verify `state`, `exit_code`, `outcome`, and `commit_sha` (`landing`) together; steer mid-run changes with `workflow.revise`.

## Status line, terminal title, and local `ConversationService`

- **Status line & title:** `agy_runtime` enrollment seeds `statusLine` (`type: "command"`, `unimatrix-tui-status-launch.py <resolved-engine-root> agy`) in `~/.gemini/antigravity-cli/settings.json`, rendering your Unimatrix alias, context gauge toward compaction, session spend (`cost.total_usd` or Gemini 4 list-rate token estimate), and active workflow state. `agy -p` print mode omits `statusLine`.
- **Same-server conversation inspection:** `run_command` exports `ANTIGRAVITY_LS_ADDRESS`, `ANTIGRAVITY_CSRF_TOKEN`, `ANTIGRAVITY_CONVERSATION_ID`, and `ANTIGRAVITY_SOURCE_METADATA` (`rootConversationId`). Query `POST http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/ListConversations` (`{"pageSize": 20, "includeArchived": false}`, headers `Connect-Protocol-Version: 1` and `x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`) to list interactive top-level conversations and `state.runState` (`RUN_STATE_RUNNING` / `RUN_STATE_IDLE`). Child `invoke_subagent` conversations carry `rootConversationId != conversationId` and are omitted by default.
- **Messaging split:** Use `send_message` only for subagents spawned by your conversation; use `unimatrix-send --to <listed-name>` for every peer session (same-box or cross-box).
