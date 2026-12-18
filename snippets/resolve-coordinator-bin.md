# Resolve coordinator CLIs

### Precedence ladder

Installed launchers by absolute path. No settings home: Rung N. Else Shape W (PowerShell), an existing `_mkb_bin` in its POSIX fence, or Shape A/B. No launcher: Plugin-local.

### Shape A / Shape B — POSIX

`"${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/<cli>" <args>`

Extensionless name; one line in a fence.

### Shape W — PowerShell

    if (-not $env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME = Join-Path ($env:CLAUDE_HOME ?? $HOME) ".agent-coordinator-settings" }
    & "$env:COORDINATOR_SETTINGS_HOME\bin\<cli>.exe" <args>

Both lines per call.
Do not reach for a `.cmd` sibling. Only claude-home, coordinator-settings-home, example-game-repo-control, machine-local, platform-localize, resolve-coordinator-clone have one.

### Shape C — reviewer

EM supplies the resolved launcher path.

### Mistral Vibe and Agy hosts

Use the host shape.

### Plugin-local

Run plugin `bin/<cli>.py` via `CLAUDE_PLUGIN_ROOT` or a valid `.content-root`; stop if unresolved. Publishers: `machine-local get repos.agent_klabauter` (key `repos.agent_klabauter`).

### CLIs with no launcher

Plugin-local or engine entry.

### The door

Installed launcher.

### Rung N — ephemeral POSIX

    PYTHONSAFEPATH=1 PYTHONPATH=<engine-root> python3 -m coordinator_core.invoke <op> '<params>' [--repo <repo-root>]
## Portability

POSIX ladder; an empty `_content_root` refuses. Resolve `_py`; PowerShell spells `python`.

    _sh=${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}
    _content_root=${COORDINATOR_ENGINE_ROOT:-$(cat "$_sh/machine-local/.content-root" 2>/dev/null || cat "${CLAUDE_HOME:-$HOME}/.claude/.content-root" 2>/dev/null)}
    [ -n "$_content_root" ] && [ -d "$_content_root/coordinator" ] || { echo "unresolved plugin root" >&2; exit 1; }
    _py=$(command -v python3 || command -v python) || exit 1
    "$_py" "${CLAUDE_PLUGIN_ROOT:-$_content_root/coordinator}/bin/<cli>.py" …
