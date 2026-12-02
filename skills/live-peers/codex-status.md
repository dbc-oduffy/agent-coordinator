# Inspect a Coordinator workflow from Codex

Use the fire ID returned by submission. From the repository where you submitted it, run this in PowerShell:

~~~powershell
$params = @{fire_id = '<fire ID>'} | ConvertTo-Json -Compress
$fire = (coordinator-invoke workflow.fire_status $params | ConvertFrom-Json).result
$fire | Select-Object fire_id, state, exit_code, outcome, landing
if ($fire.journal_path) {
    Get-Content -LiteralPath $fire.journal_path | ForEach-Object { $_ | ConvertFrom-Json } |
        Where-Object { $_.type -eq 'event' -and $_.phase } |
        Select-Object -Last 1 at, event, phase, label
}
~~~

Use the last phase to see what the driver was doing. For a terminal result, read the exit code and outcome together. For a code delivery, inspect the reported landing. A failed run can have a final journal entry recording completion of its failure handler.

The Codex footer can show the registered peer alias through the built-in thread-name item. After starting a new thread, complete a turn and compare the displayed alias with the ready peer roster. Use the fire status command for workflow progress even when the footer shows that Codex itself is working.
