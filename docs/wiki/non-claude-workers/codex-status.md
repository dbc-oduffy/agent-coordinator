# Codex status surfaces

For a missing Unimatrix alias, check the native footer, the thread title and the
installed hook's last refresh. The companion row also reports context and cost.

| Surface | What to look for |
|---|---|
| Native footer | Built-in items selected in `[tui].status_line`. A verified profile includes `thread-name`, `model-with-reasoning` and `context-used`. |
| Native thread title | Exact registered routing alias plus estimated lifetime API-equivalent cost; `+` marks incomplete coverage |
| Companion full row | Alias, observed model, effort, context gauge, and estimated lifetime API-equivalent cost, with incomplete coverage shown |

The footer uses supported built-in items; this implementation does not add an arbitrary native cost
widget. The existing installer owns reversible footer configuration. The title refresh runs on
`Stop`, `SubagentStop`, and `PostCompact`, so it is event-driven rather than a continuously updated
display. Before changing a title, it checks the loaded app-server namespace, actual thread UUID and
repository, and durably preserves the original task title. A missing exact registered route alias
does not become a guessed name. See engine source `coordinator/bin/unimatrix-install.py`
(`_status_profile`, `seed_codex_status_line`), `coordinator_core/codex_status/render.py`
(`NATIVE_FOOTER`, `registered_alias`, `render`), and `coordinator_core/codex_status/hook.py`
(`EVENTS`, `status_title`, `apply_title`).

## Where the Unimatrix name shows, and its limit

On a verified profile, both `[tui].status_line` and
`[tui].terminal_title` contain `thread-name`. The footer also has user-selected items.
The lifecycle hook writes the registered alias into the thread name. Check the last
refresh for the session UUID, then inspect the visible footer or terminal tab to verify
what the client rendered. A configured item alone establishes neither rendering nor delivery.

After `/new`, use `/status` to read the new thread UUID. Complete a turn, then match
the footer alias to that UUID in the ready peer roster; the previous alias leaves the ready
roster. The post-turn alias check establishes peer registration only.

The title hook has no `hooks.json` entry of its own: the `hooks.json` in the Codex home
(`$CODEX_HOME`, default `.codex` under the user's home) routes `Stop`, `SubagentStop` and `PostCompact` to `coordinator-host-session.py`, which calls
`coordinator_core/host_hooks/codex_lifecycle.py` `handle`, which runs `codex_status.hook.handle`
(failures swallowed). Check the lifecycle entries with the interpreter recorded in their
commands. Run `<python> <engine checkout>/coordinator/bin/unimatrix-install.py
--enroll-runtime --check --hosts codex --plugin-root <plugin root>`. The published
installer resolves the engine when the hook omits `--engine-root`. A different interpreter
path can report hook drift even when the scripts and event arguments match. Verify the
managed peer block in `AGENTS.md` in the Codex home separately.
`hooks=current` can coexist with `peer_doctrine=stale`. The peer check compares
the managed block with the template and paths rendered for the selected plugin
root. Use that same root for enrollment and the follow-up check. A switch from
a source checkout to a released plugin changes the managed skill paths.
Pass `--plugin-root` explicitly when repeating standalone enrollment. Default resolution can change the advertised catalog or
peer guidance before it reports that the source is missing, including when the
Content-root pointer names a flat published checkout. Rerun with the selected
Coordinator root to restore the catalog, then check the advertised catalog
and peer guidance again.
For identity while troubleshooting, use `unimatrix-send --list` or the session-start banner.

For the shared status line, the installer sets `[tui].status_line` to
`["thread-name"]`. The title hook supplies the shared fields through that item.
The installer saves the previous footer in `.coordinator-status-line.json`
beside `config.toml`. On uninstall it restores the saved value while the footer
still matches the managed value. If the operator customized the footer after
enrollment, uninstall keeps the new value and reports `retained-customized`.

Check the installed engine’s last refresh for the affected hook session:

```sh
cat "${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/state/codex-status/${CODEX_SESSION_ID}.last-refresh.json"
```

Read the event, timestamp, `updated`, `reason` and `title` together. A normal
`Stop` can record `updated: true` with a title beginning with `unregistered`. The engine
has then written the title successfully. In that case, trace the registered alias supplied to the status snapshot for the same
session UUID. A failed write instead records a reason for investigating the loaded
thread or app-server connection. Check the actual footer and probe the displayed
address when verifying a repair.

### First-turn verification

A fresh TUI can sit at its initial prompt with no alias or registration record. Submitting
the first input fires `SessionStart`; the startup banner, the peer row and the footer then
display the same alias, and the refresh record reports `updated: true` for that event.
Receiving a message at the displayed address requires its own probe.

## Context and cost mean what was observed

The native footer uses the context items selected in the Codex profile. The companion
row can show observed model-window utilization when usage and window size are present.
It can show room before automatic compaction when the matching threshold and usage
counter are also available. For example, with 30% of the window used and a total
compaction limit at 80% of the window, 50% remains before compaction. At or above
the limit it shows 0% remaining. Label the two measurements separately.

The workflow title suffix is for active Coordinator runs. Use the exact fire receipt
for the exit and reason of a completed or failed run. If a title still displays a
terminal run, compare the fire receipt with the latest `Stop` refresh and
`.last-workflow-progress.json` for the same session. A successful refresh that keeps
the terminal label identifies a status-selection issue.

The installed engine resolves the limit from the observed session,
profile configuration, and applicable version-matched model data. Inspect the snapshot’s
`before_compact_percent`, `auto_compact_token_limit`, and `context_basis` when
diagnosing the displayed percentage. The observed window utilization is the latest
observed tokens used divided by the model window size. The compaction threshold is
needed only for compaction-relative figures. If the bar is empty while the accounting
cache contains both `used` and `window`, include those values when reporting a missing
display. See `coordinator_core/codex_status/__main__.py`
(`_auto_compact_limit`, `_snapshot_locked`) and `coordinator_core/codex_status/render.py`.

Cost is an estimate at last-known API-equivalent list rates, not an invoice or a subscription charge.
Unknown models or unsupported pricing tiers remain unpriced; absence of a known rate is not zero
cost. Rate provenance is reported by the snapshot, but a provenance field alone does not establish
that a price has just been verified. See `coordinator_core/usage/price_table.py` (`RATE_PROVENANCE`,
`estimate_usd`) and `coordinator_core/codex_status/model.py` (`observe_usage`, `summary`).

Lifetime accounting retains observed closed-child history and deduplicates inherited fork history.
Children count only through observed ownership: `SubagentStop` binds the child's actual transcript
identity, while workflow usage needs actual child/parent identities and request joins from its
producer. A parent's UUID is not a substitute child identity. Unknown or unrelated ownership is
excluded with a warning. Where native and workflow records overlap without a reliable join, the
per-thread maximum is explicitly a **lower-bound estimate**. Missing descendants, unpriced events,
unfinished backlog, or incomplete subagent/workflow coverage must remain visible. A journal's
existence does not prove complete workflow coverage. See `coordinator_core/codex_status/collect.py`
(`bind_subagent_stop`, `advance`, `registered_paths`), `coordinator_core/codex_status/model.py`
(`descendants`, `summary`), and `coordinator_core/codex_status/__main__.py` (`_snapshot_locked`).

## Today versus the required default

Today, a footer can show `unregistered` before the registered alias is supplied, and `unknown`
for compaction headroom when no total compaction limit is supplied.

If the registered name is visible but replies fail, run the installed peer-list command in
the Fleet peers section of your `AGENTS.md`. Check for the exact destination. If it is
absent, report the displayed alias, thread UUID and roster result to the router owner.
If it is listed, send a nonce to the listed peer and have it return that nonce over
Unimatrix to your displayed alias. Record which address received each leg. When the
Codex peers share an app server, native thread messaging can carry the diagnosis while
the Unimatrix route is being repaired.

The required default is installer-owned and automatic: after normal installation a bare
`codex` shows the surfaces above with no per-session `/statusline`, opt-in flag or hand-built
payload. That default is a requirement, not shipped behavior. The optional staged model, effort and
engine-run fields, the `unknown` versus observed-zero rule, partial `+` cost, exact registered
alias and automatic-companion fallback are likewise not claimed to be shown by any renderer.

## Check a workflow while Codex is open

If you only have the native Codex session ID, list the repository's recorded runs
and filter to that exact ID. From the submitting repository on macOS or Linux:

```sh
session_id='<native Codex session ID>'
params=$(jq -nc --arg repo_root "$PWD" '{repo_root: $repo_root}')
if inventory=$(coordinator-invoke workflow_runs.list "$params"); then
    printf '%s\n' "$inventory" |
        jq -e --arg session "$session_id" '[.result.records[] | select(.session_id == $session) | {run_id, stage, status, outcome}]'
else
    printf '%s\n' "$inventory" >&2
    false
fi
```

In PowerShell, from the same repository:

```powershell
$sessionId = '<native Codex session ID>'
$params = @{repo_root = (Get-Location).Path} | ConvertTo-Json -Compress
$response = coordinator-invoke workflow_runs.list $params 2>&1
if ($LASTEXITCODE -ne 0) { throw ($response -join [Environment]::NewLine) }
$json = ($response | Where-Object { $_ -is [string] }) -join [Environment]::NewLine
$inventory = (ConvertFrom-Json -InputObject $json -ErrorAction Stop).result
if ($null -eq $inventory.records) { throw 'Workflow inventory is unavailable' }
$inventory.records | Where-Object { $_.session_id -ceq $sessionId } |
    Select-Object run_id, stage, status, outcome
```

`workflow_runs.list` is a repository inventory. The filter above runs in your
shell and narrows the displayed rows. The
inventory returns run IDs and recorded stages. Use the exact fire ID from the
submit receipt for executor status. The installed inventory can omit the optional
execution identifiers. Legacy rows without
a fire binding remain incomplete for any action that requires an exact fire.

### Read an exact fire

Run this in the submitting repository with the fire ID from the submit receipt.
The launcher can exit 1 both for a found, failed workflow and for an unknown fire.
Keep stdout and inspect the exact fire result before interpreting the exit code.
Match the returned `run_id`, `repo_root` and `caller_session_id` to the submit
receipt or the repository inventory before acting on a fire. A native Workflow
launch may have no engine fire ID. Use its native launch receipt in that case.

In PowerShell:

```powershell
$fireId = '<fire ID from submit>'
$params = @{fire_id = $fireId} | ConvertTo-Json -Compress
$lookup = & {
    $PSNativeCommandUseErrorActionPreference = $false
    $stdout = coordinator-invoke workflow.fire_status $params
    @{body = $stdout -join "`n"; exitCode = $LASTEXITCODE}
}
$envelope = ConvertFrom-Json -InputObject $lookup.body -AsHashtable -ErrorAction Stop
$fire = $envelope['result']
if ($null -eq $fire -or $fire['fire_id'] -cne $fireId -or $fire['found'] -eq $false -or !$fire['state']) {
    throw "Could not read fire $fireId (CLI exit $($lookup.exitCode)). $($lookup.body)"
}
$fire = [pscustomobject]$fire
$fire | Select-Object fire_id, run_id, repo_root, caller_session_id, state, exit_code, outcome, landing
if ($fire.journal_path) {
    Get-Content -LiteralPath $fire.journal_path | ForEach-Object { $_ | ConvertFrom-Json } |
        Where-Object { $_.type -eq 'event' -and $_.phase } |
        Select-Object -Last 1 at, event, phase, label
}
```

On macOS or Linux, with `jq`:

```sh
fire_id='<fire ID>'
params=$(jq -nc --arg fire_id "$fire_id" '{fire_id: $fire_id}')
lookup_exit=0
fire=$(coordinator-invoke workflow.fire_status "$params") || lookup_exit=$?
if ! printf '%s\n' "$fire" | jq -e --arg id "$fire_id" '
    .result | .fire_id == $id and .found != false and (.state | type == "string")
' >/dev/null; then
    printf 'Could not read fire %s (CLI exit %s)\n' "$fire_id" "$lookup_exit" >&2
    printf '%s\n' "$fire" >&2
    exit 1
fi
printf '%s\n' "$fire" | jq '.result | {fire_id, run_id, repo_root, caller_session_id, state, exit_code, outcome, landing}'
journal=$(printf '%s\n' "$fire" | jq -r '.result.journal_path // empty')
if [ -n "$journal" ] && [ -r "$journal" ]; then
    jq -c 'select(.type == "event" and .phase) | {at, event, phase, label}' "$journal" | tail -n 1
fi
```

A found failed fire returns a terminal record and CLI exit 1; an unrecognized fire ID returns
`found=false`, no workflow state, and CLI exit 1. Both examples retain stdout and distinguish
these results. A failed fire's `run_id` and `caller_session_id` match the run ID and session in
the repository inventory; the same lookup from a different repository returns `found=false`. The
inventory row itself can have no outcome. Older builds exited 0 for a found failed fire, so read
the workflow outcome from the result rather than the exit code alone.

`workflow.fire_wait` also exits 1 for a failed fire and returns its terminal JSON. The wait
command writes the final result as one JSON line on stdout and stage events to stderr; capture the
streams separately. JSON-RPC errors also use one stdout line, though older revisions can format
that envelope across several lines. Pass `--stream` to `coordinator-invoke` before
`workflow.fire_wait` to put stage events on stdout before the final result. The terminal result
and exit code are the same in both modes.

On some builds the default wait can put stage events on stdout before the final result. For a
single terminal status read on those builds, use `workflow.fire_status` with the exact fire ID. If
you need to wait, retain stdout and parse the final result separately from preceding stage events.

On older builds, a headless terminal receipt can retain the launch time in
`status_checked_at_iso`. If it disagrees with the numeric `status_checked_at` epoch, use the epoch
and verify the final phase against the journal; newer builds derive the ISO value on read. To
verify live freshness, take two status reads from the same running fire and compare the epoch and
ISO timestamp on each read.

If the live response has no stage, the last phased event in the exact fire's journal shows the
most recently recorded activity; both live timestamps can agree while the status stage is null.

Use the refreshed `outcome` and `exit_code` for the verdict. A failed planning run can end its
journal with `failed` followed by `completed` while its status still reports `exited`, exit code 1,
outcome `failed`, and an empty landing. The automatic display of engine stage changes in the
native footer remains unverified.

## Slim catalog

A Codex session carries only the skills in `coordinator/skills/codex-core-skills.txt`; the rest are read on demand.

## Acceptance evidence

After normal installation, launch bare `codex` from an ordinary project directory and
complete one normal turn. Record the independently registered messaging ID for the same
session and the text rendered in the native footer at the turn boundary. Require the exact
ID in the footer when the prompt returns and check that the displayed destination resolves
for sends. Record the Codex and installed engine versions with both observations.

For a missing footer or ID, trace the effective profile's `[tui].status_line`, the
lifecycle event that reaches the installed engine, the UUID of the loaded thread, the
title write and the rendered footer in that order. Record the first failing step and
repeat the same check after installing the owner-released repair.

Verify published capability and installed configuration separately from source review. Read-only
thread metadata establishes neither a successful title write nor rendered footer pixels. Acceptance
needs the actual native surface, exact routable alias, observed model/effort/context, and matching
snapshot evidence; full-spend acceptance additionally needs legitimate child/workflow records and
their joins. Keep unsupported context thresholds and incomplete coverage explicit.
