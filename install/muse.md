<!-- GENERATED FILE: do not edit. -->

# Installing agent-coordinator with Muse Code

## Two legs, both yours

agent-coordinator is the doctrine; the coordinator engine (`agent-klabauter`) is a
**hard co-requisite** most state-mutating flows fail without. An install that stops after
leg 1 is incomplete — do not report it as done.

## What you are installing

agent-coordinator is a plugin (skills, commands, agents, hooks) that decides *what should
happen*; the Python engine does the durable work (work-state artifacts, sessions, gates).

### How this host installs it

Install the coordinator and engine from the shell. Step 1 supplies the plugin source
for this host. Step 5 configures its integration. After activation, use the shell
verifier to check the engine dependency and the host checks to verify native behavior.

### The settings home

The **settings home** contains `bin/`, `machine-local/`, the plugin copy and `state/`.
The cutover-capable engine uses `~/.agent-coordinator-settings` for fresh installs.
Existing `~/.coordinator-claude-settings` installs use the installed engine's
`python -m coordinator_core.install.settings_home_cutover check` before migration.
Run from the published engine root with its enrolled Python. Record the engine revision,
check output and exit code (0 moved with no owned blockers, 3 unmoved or neither
directory exists, 1 owned blocker or incomplete scan). Review the holder list even
when check exits 0.
Never create the destination manually. Its presence changes peer routing immediately.
In the Group EM's quiet window, resolve any reported holders and run the same module
with `apply`. Afterward require check exit 0, ready peer routes, a fresh session launch
and a warm engine response. Record the `undo --dry-run` output and retain the journal
for recovery with `undo`.
Every run rebuilds `install-receipt.json` from that run's resolution journal, so its writer
list names this run's writers. If the rebuild fails, the install prints an `[ADVISORY]` line
and the receipt on disk may be from an earlier run.

## Requirements

| Requirement | Why |
|---|---|
| `git` | Required to begin. |
| `bash` | No version floor (macOS 3.2 is fine). |
| **Python 3.11+: Homebrew `python3` on macOS** | `brew install python`; the engine puts its dependencies in `<settings-home>/engine-site`, so PEP-668 is no obstacle. No venv. Linux: the distro `python3`; Windows: python.org. Bare `python3` must resolve to it (§ Python, below). Floor 3.11 (`tomllib`). |
| `gh` | Required — clone auth and merge/release ceremonies. `gh auth login` first. No brew: § `gh` without Homebrew. |
| `jq` / `node` 18+ | Optional / ceremony-gate JS suite only. |
| **Windows only:** Smart App Control, App Execution Alias | Disable the Python App Execution Alias stubs (§ Python). Know Smart App Control's state before choosing the forwarder route: it blocks the unsigned `.exe` forwarders (§ Windows: Smart App Control). |
| NotebookLM MCP | Optional (deep-research Pipeline D); registers as `gemini-notebook-mcp`. Supported layouts and the exact registration command: § NotebookLM. The walk-through does not install or register it. |
| **The engine** | One hard dependency, not part of this clone. Installed at § Step 3, **after** the environment wiring (Step 2). |

### Linux preflight and optional tools

Start here on a fresh Linux box, before Step 1. Use the distro Python 3.11+ and install pip
explicitly: stock Debian/Ubuntu may ship neither pip nor ensurepip. Have the human approve
package changes and sudo authentication. Choose the command for the distro:

```bash
sudo apt install git python3 python3-pip
```

```bash
sudo dnf install git python3 python3-pip
```

Verify `git --version`, `python3 --version`, `command -v python3` and
`python3 -m pip --version`. Keep that resolved ambient interpreter throughout the install.
PEP-668 protects distro site-packages; engine dependencies belong in the installer's
`<settings-home>/engine-site`. Do not bypass it with global pip or introduce a runtime venv.
If provisioning is refused, preserve the failure for the engine owner.

| Tool / tier | Debian/Ubuntu | Fedora / alternative |
|---|---|---|
| `gh`, clone authentication | `sudo apt install gh` | `sudo dnf install gh`; if unavailable, use https://cli.github.com/manual/installation |
| `bash`, advisory | `sudo apt install bash` | `sudo dnf install bash` |
| `node` 18+ and `npm`, optional LSP/JS tooling | `sudo apt install nodejs npm` | `sudo dnf install nodejs npm`; check the installed Node version |
| `git-lfs`, optional | `sudo apt install git-lfs` | `sudo dnf install git-lfs` |
| `jq`, optional | `sudo apt install jq` | `sudo dnf install jq` |
| `uv`, optional LSP installer | `sudo apt install pipx`, then `pipx install uv` | `sudo dnf install pipx`, then `pipx install uv`, or https://docs.astral.sh/uv/getting-started/installation/ |
| `pwsh`, advisory | Follow https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-linux | Same; do not assume a distro package named `pwsh` |
| `scc`, 1Password CLI, optional | Use the vendors' Linux packages only when selected | Same |
| `ty`, `tsgo`, optional pinned backends | Let `python <plugin-root>/scripts/lsp_stock_plugins.py --install` consume the plugin's pins using `uv` and `npm` | Same; do not substitute latest global versions |

Run `gh auth login`, then `gh auth status`; authentication is separate from package presence.
For distro npm, `npm config set prefix "$HOME/.local"` keeps selected global tools user-owned.
Add `export PATH="$HOME/.local/bin:$PATH"` to `~/.profile` for login shells and `~/.bashrc`
for interactive Bash, then open a new terminal and verify selected tools resolve. Services
and non-interactive shells may not read these files; use the resolved interpreter and tool
paths there. Linux uses systemd user units or cron where the installer supports them, rather
than launchd or schtasks; report what the plan actually offers, never create an unrequested job.

Work from any directory, including a neutral folder outside a repository. Resolve both
clone roots to absolute paths and invoke scripts through those roots. The source clone,
installed plugin, settings home and current project are distinct; project onboarding is
a later per-project action, never a reason to scaffold the install session's current folder.

### Your host

The Muse Code CLI (`muse`) is required to begin, signed in with `muse login`. Its binary is
`%LOCALAPPDATA%\Programs\muse\muse.cmd` on Windows, which an older session's PATH may lack
(call it by full path or open a new terminal), and `~/.local/bin/muse` (unverified) on macOS and Linux.
Confirm with `muse --version` (Windows: `& "$env:LOCALAPPDATA\Programs\muse\muse.cmd" --version`).
Run the install and verifier from the shell. `muse.cmd` strips the double
quotes of a JSON string value passed to `-c`; where a command below passes one on Windows, call
the versioned `muse-bin-*.exe` beside it or escape the quotes.

### Status line parity

The shared status-line contract calls for the session's Unimatrix messaging name,
context remaining before compaction, and estimated session
spend. A field the host cannot observe shows `unknown`, never zero and never a full gauge.

**Muse Code status line: `gap` (M-9, M-10).** Muse 1.4.25 exposes no setting, flag or hook for an
external status-line command: `-c statusLine`, `status_line`, `tui.status_line`, `tui.footer` and
the neighbouring spellings each refuse the run with `unknown key: no such setting`, and neither
`muse --help` nor `muse exec --help` lists a status-line option. No installer step can seed one.

| Field | Cell | Evidence |
|---|---|---|
| Unimatrix name | `unknown` | M-9, M-10 |
| Context before compact | `unknown` | M-9, M-10 |
| Session spend | `unknown` | M-9, M-10 |

Whether Muse's own interactive TUI draws any of the three fields was not observed (the TUI was not
launched), so each is `unknown`, never zero. `muse usage` and `muse sessions --json` are separate
commands, not a status-line surface. Until Muse ships a status-line surface or the engine ships an
automatic companion, the Muse interim is the native TUI display with the fields `unknown`.

### Python — decide before installing anything

**macOS: Homebrew `python3`.** `brew install python`, and make bare `python3` (the name every hook
and forwarder spawns) resolve to `/opt/homebrew/bin/python3`. The engine installs its dependencies
into `<settings-home>/engine-site`, not the interpreter's site-packages, so Homebrew's PEP-668
marker does not block it. No venv. Apple's `/usr/bin/python3` is a Command Line Tools stub, too old:
it must never win on PATH. Check: `command -v python3` prints `/opt/homebrew/bin/python3`.

**Anything sshd or launchd spawns does not read your shell profile.** Name the interpreter by
absolute path there (`/opt/homebrew/bin/python3`), or it gets the `/usr/bin` stub.

**macOS preflight, first.** Run both commands. Proceed only if both exit 0.

```bash
git --version
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Python 3.11 or newer is required")'
```

If either command prints
"You have not agreed to the Xcode license", a human runs `sudo xcodebuild -license accept` (agents
cannot: it needs sudo); on a box with no developer tools, `xcode-select --install`.

**macOS PATH.** In `~/.zprofile` (login shells) and `~/.zshenv` (non-login shells, GUI and
launchd-spawned tools, an agent's Bash or `run_command` tool), put Homebrew and `<settings-home>/bin` first:

```bash
export PATH="/opt/homebrew/bin:${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin:$PATH"
```

A pyenv shim or version directory earlier on PATH shadows it; remove that line. On Linux, export
a `PATH` that includes `<settings-home>/bin` in the login profile your shell reads (for Bash,
the first available of `~/.bash_profile`, `~/.bash_login`, and `~/.profile`) and in
`~/.bashrc` for interactive non-login Bash. An ordinary non-interactive `bash -c` takes its
`PATH` from the launching process. On Windows, persist
`<settings-home>\bin` in the user `Path` with
`[Environment]::SetEnvironmentVariable('Path', "$HOME\.agent-coordinator-settings\bin;" + [Environment]::GetEnvironmentVariable('Path', 'User'), 'User')`
and open a fresh shell.

**Linux:** the distro `python3` (3.11+), with `git`, `pip` and `gh` from the distro. Debian and
Ubuntu, then Fedora and RHEL:

```bash
sudo apt install -y git python3 python3-pip gh
sudo dnf install -y git python3 python3-pip gh
python3 -m pip --version
gh auth status
```

`gh` missing from the distro's repositories: install it from `https://cli.github.com`, then
`gh auth login`. `gh auth status` must succeed before the clone steps.

**Windows:** python.org 3.11+, with the App Execution Alias
stubs disabled (Settings, Apps, Advanced app settings, App execution aliases), and Smart App Control
checked (§ Windows: Smart App Control).

### `gh` without Homebrew

Linux: use the distro `gh` package or the official GitHub CLI installation instructions
linked in Linux preflight, then authenticate. On macOS without brew, download the `.zip`/`.pkg` for the box's arch from
`https://github.com/cli/cli/releases/latest`, put `gh` on a PATH directory (for example
`~/.local/bin`, added to `~/.zprofile`), then `gh auth login` and `gh --version`.

### Windows

**Windows:** `python3` is by default a Microsoft Store alias stub, invisible to Git Bash. Install
a real Python (`winget install Python.Python.3.13`), put its dir before `…\WindowsApps` on PATH,
provide a `python3` (copy of `python.exe`), and start a fresh shell (`winget` edits only the
registry PATH). Git Bash keeps `bash.exe` off `PATH`; launch "Git Bash" or use the full path. Run
examples written as `bash` there; PowerShell/cmd set only `USERPROFILE`.

**PowerShell profiles.** Never build a path under Documents by hand: folder redirection moves it.
Ask the shell: `[Environment]::GetFolderPath('MyDocuments')` or `$PROFILE.CurrentUserAllHosts`.
Windows PowerShell 5.1 and PowerShell 7 are separate shells with separate profiles and separate
execution policies; check each one a profile is written into
(`powershell -NoProfile -Command Get-ExecutionPolicy -List`, then the same with `pwsh`). A
`Restricted` policy (or `AllSigned` for an unsigned profile) means that profile never loads.

### Windows: Smart App Control

Smart App Control (SAC, Windows 11) blocks unsigned executables that have no reputation, and the
engine's .exe CLI forwarders are exactly that: no signed forwarder
exists. Check the state first (0 = off, 1 = enforcing, 2 = evaluation; unreadable is treated as on):

```powershell
reg query HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy /v VerifiedAndReputablePolicyState
```

Windows installs carry one extra install question, **`forwarder_route`** (`py` | `exe`):
"Use the fast prebuilt .exe forwarders (the .py route is slower but works with Smart App Control
on)?". The answer is stored as the machine-local key `coordinator.forwarder_route`.

| Route | Speed | Smart App Control |
|---|---|---|
| `exe` | fast | needs it **off**; every forwarder launch is blocked while it is on |
| `py` | slower | works with it **on** |

The default is `exe` only when the registry reads SAC off; enforcing, evaluation or unreadable
default to `py`. A blocked launch surfaces as `WinError 4551` ("An Application Control policy has
blocked this file"), or from Git Bash as a bare `Permission denied` that is not a chmod problem.
The engine's `python3 scripts/setup.py --check` launches one forwarder and reports a blocked launch as
`FAIL [forwarder-launch]` naming SAC; an install step that hits the block reports BLOCKED:
"re-run the install and choose forwarder_route=py (works with Smart App Control on), or turn
Smart App Control off for the .exe route, then retry". `--check` fails only on the execution
policy of the PowerShell the engine uses (`pwsh` first); the other PowerShell shell warns.

**Switching routes later:** answer `forwarder_route` again in the Step 2 `--answers` document
(`{"forwarder_route":"py"}`), then re-run the engine installer and its check from a new terminal,
with the clone path from `machine-local get repos.agent_klabauter`:

```bash
python <klabauter-clone>/scripts/setup.py --i-am-agent
python <klabauter-clone>/scripts/setup.py --check
```

Turning SAC off is the human's call and is permanent for that Windows install (Windows does not
turn it back on without a reset).

### Windows: elevated runs and finishing `schtasks` later

Some optional extras need an elevated process: the Git Bash fast profile (it edits
`Git\etc\profile` under Program Files) and the `schtasks /Create` jobs (host sampler, pruner,
BoxCacheTrim). Run unelevated they report `Access is denied`, which is an advisory, not a failed
install. An agent cannot click the UAC prompt, so the human approves it:

```powershell
Start-Process -Verb RunAs -Wait -FilePath (Get-Command python).Source -ArgumentList '<absolute script path>','--install'
```

The elevated window's output is not returned: confirm from the normal shell afterwards (the
script's own `--check`, or `schtasks /Query /TN <task name>`). To finish a `schtasks` job later,
re-run the exact command the advisory printed, the same way, from an elevated terminal. Never run
the install-git-bash-fast-profile script twice blind: if its `--check` still says `ABSENT` right
after it reported `installed block`, its BEGIN/END markers are missing and a re-run would add a
second copy; report that instead.

### NotebookLM (optional)

Deep-research Pipeline D; install per the
[upstream README](https://github.com/jacob-bd/gemini-notebook-mcp-cli). The supported layouts:

- **User site of the system Python (default, no venv):** macOS Homebrew
  `python3 -m pip install --user --break-system-packages notebooklm-mcp-cli`; Linux
  distro Python (PEP-668): do not use `--user` here, use the isolated tool option below;
  Windows python.org `py -3 -m pip install --user notebooklm-mcp-cli`. The scripts land in
  the user site's `bin` (POSIX) or `Scripts` (Windows) directory.
- **Isolated tool environment:** `uv tool install notebooklm-mcp-cli` (or `pipx`). To keep the
  packages in a directory of your choice, set `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` persistently
  first and put the bin directory on the user PATH; there is no other "packages directory" option.
  This is a venv by design, kept apart from every project.

Use the absolute path to the installed `notebooklm-mcp` executable (`.exe` on Windows)
in the registration command below. Keep the tool outside project interpreters and pyenv shims.

#### Register the MCP server

```sh
muse mcp add gemini-notebook-mcp --user -e NLM_AUTH_STORAGE=file -- "<absolute path to notebooklm-mcp>"
```

#### Sign in and verify

The browser sign-in is the human's: `nlm login --storage file` (never the Keychain-backed
`protected` mode), run by absolute path or from a new terminal (§ Commands you hand the human).
Verify with `python3 "<plugin-root>/pipelines/deep-research/notebooklm/nlm-preflight.py"`
(Windows: `python "<plugin-root>/pipelines/deep-research/notebooklm/nlm-preflight.py"`).

### Commands you hand the human

A running session's PATH is fixed at its launch, so a PATH edit made during the install is
invisible to it and to any `!` command the human runs inside it. Give the human a command by
absolute path (resolve it at run time: `command -v`, `Get-Command`, `machine-local get <key>`), or
say "open a new terminal first". A tool installed off PATH (a `pip install --user` Scripts
directory, the npm global directory) needs that directory added to the user PATH, then a new
terminal.

### Reporting install friction

**"Friction: memo ..."** names inboxes that exist only on the authoring fleet. File friction as
an issue or PR on `dbc-oduffy/agent-coordinator` (`CONTRIBUTING.md`); with no network route,
write a dated friction-log markdown file in the working directory and hand its absolute path to
the human.


## Step 0 — Detect: which track?

The installer decides the track; never pick one by hand or infer it from probes of `~/.claude`.
**Cold box: complete prerequisites and Step 1 first.**
Set `CLAUDE_PLUGIN_ROOT` to the absolute plugin root (the public clone root).
POSIX: `export CLAUDE_PLUGIN_ROOT="<resolved-plugin-root>"`;
PowerShell: `$env:CLAUDE_PLUGIN_ROOT='<resolved-plugin-root>'`. This locates source files
without activating plugin hooks. Once both source roots exist, run:

```bash
python3 "<klabauter-clone>/lib/install/coordinator_install.py" --plan
```

Read `environment.track` (with `track_reason`) from the JSON.

**That engine copy is the one authoritative `coordinator_install.py`.** Run it from the
`agent-klabauter` clone for `--plan` and `--answers` alike; do not run a copy of it found under
the plugin root, even if a command text names one.


### Quick prior-install probe (non-Claude hosts)

`--plan` reads only Claude's plugin registry, so for this host first ask whether an install already
exists. Both commands are read-only:

```bash
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/machine-local" get repos.agent_klabauter
```

PowerShell: `& "$(if ($env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME } else { "$HOME\.agent-coordinator-settings" })\bin\machine-local" get repos.agent_klabauter`.
(When upgrading an existing legacy box before the § The settings home cutover, probe `.coordinator-claude-settings` instead.)
A printed engine path means a prior install registered an engine: reuse it, and let `--plan` report
the host's runtime decision (`codex_runtime`, `agy_runtime`, `grok_runtime`, `muse_runtime` or
`vibe_runtime`, each `enrol` or `skip`). No output, a missing `machine-local` or a nonzero exit
means a cold box: start at Step 1.

### Muse probe

Then `muse skills list --source user --json`: active `pickup` and `sizing` entries mean the Muse
leg was installed before; absent entries mean it was not.

### Tracks

- **`fresh`** — no coordinator plugin installed. Acquire sources in Step 1, then provision.
- **`update`** — installed; the installer performs the update itself (`plugin_update`,
  `engine_setup`, `engine_check`). `track_reason: already current` drops `plugin_update`. Skip
  source acquisition when the roots are already resolved; go to environment wiring. A Claude Code installation
  configured before 8e7aef49ad that has NotebookLM registered as `notebooklm-mcp` runs
  `nlm setup add claude-code` once; it renames the entry in place to `gemini-notebook-mcp`.
- **`repair`** — installed, not newer, engine check fails or the engine is unlocatable. Report
  `track_reason`. Keep existing resolved sources and go to environment wiring.

**First install may report `repair`** after plugin registration because engine provisioning
is incomplete. Follow the returned track and report its findings; never force `fresh` or
describe this alone as a broken prior install. No plugin/source root means start at Step 1,
not an attempt to run a nonexistent script. The installer chooses the track once available.

### Muse ignores the skip rule

The track reflects Claude's plugin registry only. On `update` and `repair`, source reuse
still leaves Step 5: the Muse leg (skills under `~/.agents/skills`, the recommended settings
merge) runs on every track, and its verifier decides, not the track.

### Who runs what

Read `track_step_runners` in the shell installer's `--plan` output. For each
`runner: human` step, give the operator its `handover` command. After the operator
chooses the install options and grants the required consent, run the installer with
`--answers <answers-file>` as described in Step 2. It executes agent-owned track steps,
including `plugin_update` when the plan assigns that step to the agent. Read each step's
result before continuing. If an update fails, report the failing command and its remedy.

### Existing home — disclosure, not routing

What `~/.claude` already holds (the installer's INHERITED rows) is disclosed, never routed on. The
install merges config rather than overwriting, so **proceed and report; do not stop**, and tell
the human afterwards what you found and did. **Stop and ask only on a genuine conflict** — a file
the install would have to *overwrite*, or coordinator infra of unestablishable provenance. Name
the file and the clash.

Setup clones or adopts the user's `group-em` and `.claude` GitHub repos without overwriting a
file, and links both homes into the repos folder (`machine-local get coordinator.repo_home`);
report each home's action line to the human.

### Installing every host on the box (all-hosts path)

One install covers every agent family on the box. Follow one playbook end to end, then add
only the other families' Step 5 legs; never re-run the shared legs or the questionnaire per
host. Every supported family is wired whether or not its CLI is on the box yet, so a family
installed later works with no rerun. A family is **detected** when its CLI answers
`--version` in the shell: `claude`, `codex`, `agy`, `grok`, `muse`, `vibe`.

**Shared legs, run once:**

1. **Sources** (Step 1a, 1b and 1e): the agent-coordinator clone and the engine clone.
2. **Environment wiring** (Step 2), with the one `--plan` and one `--answers` document.
3. **Engine** (Step 3).

**The questionnaire, asked once** (Step 2, "Ask the human once"): add one host question for
every host decision the `--plan` output carries, detected or not, to that single message,
with `enrol` as the recommended answer. The host decision ids, verbatim, are
`codex_runtime`, `agy_runtime`, `grok_runtime`, `muse_runtime` and `vibe_runtime`; each is
answered `enrol` or `skip`. An `enrol` for an absent CLI is staged by the installer and
enrolled when the CLI appears; only `skip` leaves a family unwired. Vibe's host key
is `mistral`. `--answers` takes the decision ids plus `consent` and `plan_id`; any other key
is refused. Claude Code has no decision: its leg is the plugin install of Step 1d. A
decision the `--plan` output omits means that engine revision cannot enrol the family: record
it as unavailable and still run the family's Step 5 leg.

**Host legs, one per detected family:** run each family's Step 1d where its playbook has a
plugin install (Claude Code, Grok), then its Step 5 leg, activation and verifier from its own
playbook. A family enrolled but not yet detected needs no leg now; report it as staged, not
as not-done:

- Claude Code: [Step 5 — Unimatrix cross-box messaging](claude-code.md#step-5--unimatrix-cross-box-messaging)
- Codex: [Step 5 — Configure the host](codex.md#step-5--configure-the-host)
- agy (Gemini / Antigravity): [Step 5 — Configure the host](agy.md#step-5--configure-the-host)
- Grok: [Step 5 — Unimatrix for Grok](grok.md#step-5--unimatrix-for-grok)
- Muse Code: [Step 5 — Configure the host](muse.md#step-5--configure-the-host)
- Mistral Vibe: [Step 5 — Configure the Mistral Vibe profile](mistral.md#step-5--configure-the-mistral-vibe-profile)

`claude-coordinator` runs the Claude Code leg, then launches through its shim.

**Unsupported families:** an agent family not listed above, or a listed one whose engine
revision lacks its host decision or `--host` leg, is unsupported by this path. Do not
improvise a leg or hand-write its configuration: name the family and the engine revision
under the not-done list and hand it to the engine owner.

## Step 1 — Get the sources

Host configuration adds no review gate or marketplace step. Step 1 gets the sources the later
steps run from; the host itself is configured in Step 5, after the engine.

### 1a. Clone or locate the repo

The clone provides helper scripts and the offline/dev variant. **Keep it**: the engine's
`<klabauter-clone>/scripts/setup.py` resolves agent-coordinator as a sibling at Step 3.

```bash
git clone https://github.com/dbc-oduffy/agent-coordinator.git ~/agent-coordinator
```

If a clone is already on disk, resolve it yourself — do not ask:

```bash
git -C <candidate> remote -v          # expect a dbc-oduffy/agent-coordinator remote
git -C <candidate> status --porcelain
git -C <candidate> rev-parse HEAD
```

Use the candidate with the right remote and say which. Ask only if two disagree on HEAD.

### 1b. Install the whole system — a statement, not a gate

Installing coordinator is installing a *collaboration contract, not software*: install
everything and **do not offer a choice.** Cherry-pick is unsupported (downstream repos depend on
the full infra); if the human asks for a subset unprompted, say so before proceeding.

### 1d. No host install here

There is no plugin-install command to run in this step. The host is configured in Step 5, which
needs the engine from Step 3.

### 1e. Clone the engine and register it — a clone, **not** an install

The engine is installed in Step 3, but its **clone must exist now, before Step 2**:
the environment wiring's Phase 3 bootstraps the substrate from a script inside the engine repo,
and Step 2 fails on its first command with an unset root otherwise. The order is
**sources, environment wiring, engine installation, activation, verification** (why:
`docs/wiki/install-playbook-rationale.md` § Step 3).

**Look before you clone:**

```bash
# 1. Already registered? (Use .coordinator-claude-settings only on an unmigrated legacy box.)
"${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/machine-local" \
    get repos.agent_klabauter 2>/dev/null
# Set this to the absolute coordinator clone path selected in Step 1a (e.g. "$PWD").
coordinator_clone="<absolute coordinator clone path>"
ls -d "$(dirname "$coordinator_clone")/agent-klabauter" ~/agent-klabauter 2>/dev/null
```

PowerShell:

```powershell
$settingsHome = if ($env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME } else { "$HOME\.agent-coordinator-settings" }
& "$settingsHome\bin\machine-local" get repos.agent_klabauter 2>$null
$coordinatorClone = "<absolute coordinator clone path>"   # e.g. $PWD.Path in the clone
Get-ChildItem -Directory (Join-Path (Split-Path -Parent $coordinatorClone) "agent-klabauter"), "$HOME\agent-klabauter" -ErrorAction SilentlyContinue
```

Confirm each candidate with `git -C <path> remote -v` (expect `dbc-oduffy/agent-klabauter`). One
real candidate, or several with equal `git rev-parse HEAD`: use it and say which. Ask the human
only when two real candidates disagree on HEAD.

**If none exists, clone it as a sibling of the coordinator clone** (not `~`, not the cwd):

```bash
git clone https://github.com/dbc-oduffy/agent-klabauter \
    "$(dirname "$coordinator_clone")/agent-klabauter"
```

PowerShell: `git clone https://github.com/dbc-oduffy/agent-klabauter (Join-Path (Split-Path -Parent $coordinatorClone) "agent-klabauter")`.

Register the absolute path of the engine clone you verified. An existing clone may be
anywhere on disk. If the registry already names that clone, keep the entry.

```bash
engine_clone="<absolute path of verified engine clone>"
registry="${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/machine-local"
"$registry" set repos.agent_klabauter "$engine_clone"
```

PowerShell: `& "$settingsHome\bin\machine-local" set repos.agent_klabauter "<absolute path of verified engine clone>"`
(use `.coordinator-claude-settings` only when upgrading an existing legacy box before cutover).

Read the existing channel with `"$registry" get engine.target` (PowerShell: `& "$settingsHome\bin\machine-local" get engine.target`). Preserve a configured
channel. On a fresh public installation, set the channel with `"$registry" set engine.target main`.

**Both keys, always.** Without `engine.target` the ladder does not trust the registered engine and
falls through to any sibling engine checkout it can find.

> **If `machine-local` does not exist yet** (expected on a cold box; Phase 3 deposits it, so that
> remedy is circular), hand-write the one durable route — a registry entry in
> `<settings-home>/machine-local/registry.local.toml` (`<settings-home>` is
> `${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}` on POSIX or
> `$(if ($env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME } else { "$HOME\.agent-coordinator-settings" })`
> in PowerShell; create `<settings-home>/machine-local` if absent — use `.coordinator-claude-settings`
> only when upgrading an existing legacy box before cutover, never create `.coordinator-claude-settings` on a fresh box):
>
> ```toml
> [repos]
> agent_klabauter = "<absolute path of the agent-klabauter clone>"
>
> [engine]
> target = "main"   # "candidate" on a makers' box
> ```
>
> **Do not substitute `export COORDINATOR_ENGINE_ROOT="<that path>"` for the registry entry.** It is
> process-local and cannot register a new engine, so `--answers` fails at `engine_setup`,
> `engine_deps`, `substrate` and `posture`. Verify with `python3 <plugin-root>/hooks/scripts/_engine_root.py`: it prints the
> **agent-klabauter** path and exits 0. Any other path (a sibling engine working tree) means
> `engine.target` is missing. **An exit of 2 (empty stdout, stderr names `repos.agent_klabauter`) means this
> step is missing.** Detail:
> `docs/wiki/install-playbook-rationale.md` § Step 1e.

**Do not run the engine's installer here.** Cloning and registering is all this step does.

### 1e on an existing machine: keep the engine channel

The `engine.target main` above is the cold-box default. On a machine that already has a
registered engine, `engine.target` is shared fleet routing: do not force it to `main`. Read
`machine-local get engine.target` and `git -C <klabauter-clone> branch --show-current`, report
both, and keep the existing channel.

## Step 2 — Finish the environment from the shell

Use `<klabauter-clone>/lib/install/coordinator_install.py` from the shell. Read the
orientation and decisions from `--plan`, then apply the selected `--answers`. The script
reports each step as RAN, SKIPPED, INHERITED or FAILED. It checks prerequisites, writes the machine-local registry, scaffolds
the canonical document structure and records the `setup_concluded` receipt. **Phase 3 deposits
the `machine-local` resolver** that Step 3 depends on.

### Read the plan and report effects

Set `CLAUDE_PLUGIN_ROOT` to the resolved plugin root for both calls (the public clone root),
without loading the plugin. POSIX uses
`export CLAUDE_PLUGIN_ROOT="<resolved-plugin-root>"`; PowerShell uses
`$env:CLAUDE_PLUGIN_ROOT='<resolved-plugin-root>'`.
Then invoke from any directory with absolute roots.
POSIX: `python3 "<klabauter-clone>/lib/install/coordinator_install.py" --plan`;
PowerShell: `& "<resolved-python>" "<klabauter-clone>/lib/install/coordinator_install.py" --plan`.
Show the returned orientation before asking posture and optional choices. Apply the complete
answers using the same script with `--answers <answers-file>`; never invent decision IDs.
The installer persists posture into `~/.claude/coordinator-identity.yaml`, custom text as
`posture_text`; never hand-write em-context.md.

Before consent, describe resolved files, shortcuts, clones, scaffolds and timers from the
actual plan. Relay progress and report RAN, SKIPPED, INHERITED and FAILED effects.
Missing paths/effects, silent long work or unactionable errors are engine defects to capture.
End with every unfinished step and remedy. Session banners and a first-install repair track
do not replace script results; defer normal project work until the install is ready.

### Ask the human once: posture and every optional extra

Show the plan's orientation before posture. Before `--answers`, put **one** numbered questionnaire to the human in a single message and take
the answer as one string; never answer an optional extra for them, and never drop one because a
non-interactive default would skip it. Say what each "no" leaves out:

1. **Your name** (`operator_name`): ask what name they want to be called, only when it is
   not already clear: a name stored in `coordinator-identity.yaml`, or one they stated in this
   conversation, is used as is. A git or OS account handle is not a stated name: offer it at
   most as a suggestion, never record it silently. The EM greets them by it.
2. **Posture** (offer it, never declare it; show the current value as the default and ask on
   every guided install, never inherit it silently): `precision` (close to the work), `default`
   (the PM/EM middle ground, the engineering manager acts and pushes back), or `substrate-free`
   (maximum altitude: "build me X"). In `--answers`, write the bare word
   (`precision`), never the whole option line the plan prints. Free text the human adds
   travels as `posture_text`, composed into every repo's overlay render.
3. Cross-box messaging (Unimatrix) and the Codex / agy host hooks (host CLIs first, Step 5).
4. NotebookLM deep-research (§ NotebookLM).
5. Context7 docs (it still needs a sign-in through `/mcp` after the install).
6. Git Bash fast profile and the BoxCacheTrim task (each needs an elevated run, § Windows).
7. Cloning the user's general-work repo.
8. Persona renames.
9. Optional tools: `jq`, `scc`, the 1Password CLI.
10. Windows only: `forwarder_route` (§ Windows: Smart App Control).
11. **Take off the handbrake** (`launch_handbrake`, `no` by default): ask whether they want every
    host family's launcher (Claude Code, Codex, Grok, agy, Mistral Vibe, Muse) to skip all
    permission prompts (full bypass, "YOLO mode"). `no` leaves each launcher at auto-approve
    with medium reasoning effort; `yes` launches every family in its bypass mode. Write the bare
    word (`no` or `yes`) in `--answers`.

`--answers` is one flat JSON object keyed by the plan's decision `id`s, plus a **`consent`
object** (`{"consent":{"<step id>":true}}`, shaped by `answers_shape` in the `--plan` output). A
step that needs consent and has none is SKIPPED with "consent required; re-run with
consent.<id>=true", whatever the permission mode: presumed extras are listed, not consented.

## Step 3 — Install the engine (`agent-klabauter`)

agent-coordinator and its engine are **one joint installation**. Without the engine, planning,
review and personas work; claiming handoffs, memo resolution, coverage and terminal stamping do
not. **The sequence, literally:**

### The sequence

Acquire sources and register the engine root (Step 1), provision the environment (Step 2),
then install the engine here. Only after both scripts succeed, activate in the following
stage and run the Step 4 verifier for your host.
If a cold script requires a loaded plugin, stop with its exact command, output and missing
prerequisite. Never silently activate hooks against an incomplete substrate. A clean Linux
cold run remains required before claiming this sequence runtime-verified.

### Run the engine installer

1. **Confirm the resolver is live** by absolute path (a bare `command -v machine-local` miss is
   ambiguous):
   ```bash
   "${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/machine-local" get repos.agent_klabauter
   ```
   PowerShell: `& "$(if ($env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME } else { "$HOME\.agent-coordinator-settings" })\bin\machine-local" get repos.agent_klabauter`
   (use `.coordinator-claude-settings` only on an unmigrated legacy box).
   Expect the Step 1e path. **Do not use `machine-local keys` as the check** — it prints a fatal
   malformed-registry error yet exits 0. `get` exits 2 correctly.
2. **Windows:** disable the Python App Execution Alias stubs first and check Smart App Control
   (§ Requirements, § Windows: Smart App Control). Python 3.11+.
3. **The clone already exists** (Step 1e); do not clone again.
4. **Run the agent install path**, non-interactive, through the resolved absolute clone path:
   ```bash
   python3 "<klabauter-clone>/scripts/setup.py" --i-am-agent
   ```
   (Windows: `python "<klabauter-clone>/scripts/setup.py" --i-am-agent`.) It checks dependencies
   (including the Step 2 resolver), installs, and registers the engine. Relative to the
   coordinator clone the entry point is `../agent-klabauter/scripts/setup.py` (Windows:
   `../agent-klabauter/scripts/setup.cmd`).
5. **Read that output — it is the only thing that tells you the engine installed.** Every line is
   `PASS`/`FAIL`; a non-zero exit or traceback means it did not complete.
   `python3 <klabauter-clone>/scripts/setup.py --check` covers only the CLI forwarders, door, guards,
   required `repos.*` pointers and statusline — not dependency provisioning or a
   `coordinator_core` import — so it is not the verdict.

**Do not** run `pip install .` as the engine install (it skips the dependency check and
registration), and do not pass `--skip-dep-check --accept-missing-deps-risk` (a degraded path;
the flags are a pair). The engine has no plugin surface. The human path omits `--i-am-agent`.

### Run the package installer, then the host leg

Run both installers, in this order, from the coordinator clone. The package ships the first
installer, `setup/install.py` (Windows: `setup\install.cmd`), and
`python setup/check_host_package_assets.py` fails when it is absent.

1. **Package installer**, which installs the coordinator plugins:
   ```bash
   python3 "<coordinator-clone>/setup/install.py" --non-interactive
   ```
   (Windows: `"<coordinator-clone>\setup\install.cmd" --non-interactive`.)
2. **The agent-klabauter Muse host leg**, once the package installer succeeds:
   ```bash
   python3 "<klabauter-clone>/scripts/setup.py" --i-am-agent --coordinator-root "<coordinator-clone>" --host muse --enroll-runtime
   ```
   It runs engine setup, then the Muse host leg: hooks, skills and `AGENTS.md` routing
   (Muse has no status-line surface; the three parity fields stay `unknown`).
   Verify with `python setup/check_host_integration.py --host muse`.

Stop on a non-zero exit from either installer.


## Step 4 — Activate in a fresh session

After environment wiring and engine provisioning succeed, complete Step 5 before opening a
fresh session, then start Muse through the installed `muse-coordinator` launcher (`<settings-home>/bin/muse-coordinator`) in a trusted workspace; run
the verifier below. Do not paste /coordinator:install merely to activate it.

### Run the setup verifier after activation

From a shell in the plugin root (the directory containing
`docs/install/agent-install-manifest.json`), run the installed dependency verifier and the
host-integration checker.

```bash
setup-chain-walker --check --coordinator-root "$PWD"
```

```bash
python setup/check_host_integration.py --host muse
```

PowerShell: `setup-chain-walker --check --coordinator-root $PWD.Path`, then `python setup/check_host_integration.py --host muse`.

Both checks are read-only. Exit 0 with `all deps satisfied` confirms the engine dependency;
`check_host_integration.py` confirms the Muse host leg landed (rules file, hooks, skills; Muse has no status-line surface).
For a failure, use the name and path in the output to correct the install, then repeat the check.

## Step 5 — Configure the host

Muse Code is its own host, a fifth beside Claude Code, Codex, agy and Grok. It reads skills from
`~/.agents/skills`, project rules from `AGENTS.md`, lifecycle hooks and MCP servers from its
`settings.json`, and a permission profile by name. The coordinator reaches it through
one engine-owned launcher, the **`muse-coordinator` shim**, and an installer settings merge: both are
engine work in `agent-klabauter` (issue #161) and not in this repository. This document names
them and never guesses a flag or path the engine has not published.

**The shim** is the `muse-coordinator` executable in `<settings-home>/bin` once the engine publishes
it (`muse-coordinator.exe` on Windows). The installed file is a compiled binary, not a Python
script: run `<settings-home>/bin/muse-coordinator [muse args]`, never `python muse-coordinator.py`.
An engine checkout carries the Python source `muse-coordinator.py` (python 3.11+) for development
only. It resolves the
Muse binary by the first existing of: the `MUSE_BIN` env var; `muse`, `muse.exe` or `muse.cmd` on
PATH; Windows `%LOCALAPPDATA%\Programs\muse\muse.cmd`, else `~/.local/bin/muse`. No rung found: it
exits 2 and lists the rungs on stderr. Flags it owns: `--dry-run` (alias `--print-config`) prints
JSON `{binary, rung, argv, env_delta}` and launches nothing; `--coordinator` is stripped (Muse does
not know it); `--contributor-mode off` is always forced first in argv and a caller's own
`--contributor-mode` before `--` is dropped, never stacked. Every other argument passes through
unchanged (`--permission-profile`, `--approval-mode`, `--reasoning-effort`, `-c KEY=JSON`). It sets
`COORDINATOR_AGENT_PROVIDER=muse` unless already set.

**The installer** is two commands in the engine checkout. `python coordinator/bin/unimatrix-install.py
--install --hosts muse` seeds the Muse receive hooks. The settings merge resolves only with the
engine checkout as the working directory, so the command carries the `cd` (same two lines in bash
and PowerShell):

```bash
cd "<engine clone>"
python -c "from coordinator_core.install import host_install_muse as m; print(m.apply())"
```

It is re-runnable (second run reports `current`, no write). `python scripts/setup.py --host muse` is the
route once the engine carries agent-klabauter `29c9198219`: it writes `~/.config/muse/settings.json`, and
`--check` exits non-zero on a missing or bad file. An engine without that commit refuses it with
`unknown host: 'muse'`; use the two commands above until then.

Complete the host configuration leg during installation. On the first normal Muse launch,
verify that Muse loads the installed hooks and coordinator context with no profile edits or
setup prompts in that session. If it needs manual hook wiring, retain the installer output
and record host provisioning as incomplete.

**Install the Muse CLI first, then sign in.** The CLI has no winget or npm package here; install
it by its vendor's instructions, open a new terminal, run `muse login`, and confirm
`muse --version` (Muse Code 1.4.25 was the spiked build). Binary location: Windows
`%LOCALAPPDATA%\Programs\muse\muse.cmd` (not on PATH by default), macOS and Linux
`~/.local/bin/muse` (unverified). Settings: `~/.config/muse/settings.json`
(`%USERPROFILE%\.config\muse\settings.json` on Windows).

Contributor mode is **off** unless the operator opts in: the shim passes `--contributor-mode off`
per run, and the settings merge keeps `contributor_mode_enabled` false. Coordinator sessions are
fleet-internal; contributor data-sharing is never a side effect of install or launch.

### Parity table

Each cell is `native` (Muse does it with its own surface), `adapted` (a different surface, or
installer or shim glue) or `gap` (no Muse surface found). Evidence ids M-n are the entries of
`docs/research/muse-host/2026-11-28-muse-parity-spike/synthesis.md`, observed on Windows with Muse
Code 1.4.25; macOS and Linux were not observed. No cell is asserted by analogy to another host.

| Surface | Cell | How Muse gets it | Evidence |
|---|---|---|---|
| Status line | `gap` | no setting, flag or hook for a status-line command; the three parity fields are `unknown` (§ Status line parity) | M-9, M-10 |
| Lifecycle hooks | `native` | `hooks.<Event>` handler groups in `settings.json`; `SessionStart`, `UserPromptSubmit` and `Stop` fired in a run, `PreToolUse`, `SessionEnd`, `PreCompact` and `Notification` are recognised names not yet run | M-11, M-12 |
| SessionStart operating floor | `adapted` | a `SessionStart` hook the engine installs injects it; whether the hook's `additionalContext` reaches the model is unobserved, so the floor is not called delivered until one real model run shows it | M-12, M-13 |
| Doctrine channel | `adapted` | project `AGENTS.md`, loaded only in a trusted workspace; a `CLAUDE.md` beside an `AGENTS.md` is ignored, so doctrine must be in `AGENTS.md`; the user rules file is `AGENTS.md` in the Muse config dir (`~/.config/muse/AGENTS.md`), and `~/.claude/CLAUDE.md` is reported `not read` (binary strings, M-14; not seen in a live session) | M-13, M-14 |
| Skills channel | `native` | the full user catalog under `~/.config/muse/skills`, listed by `muse skills list --source user --json` (observed live on macOS, Muse 1.4.25); `~/.agents/skills` is the Codex-shared core channel, not the Muse catalog | M-5, M-15 |
| Skills exposure (core set) | `adapted` | The spike observed `pickup` and `sizing`; see § Skills for the current installer routes | M-5, M-16 |
| Project skills (`.claude/skills`) | `adapted` | skipped as `project-skills-untrusted` until the workspace is trusted | M-15 |
| Permissions | `native` | `permissions.default_profile` `:unrestricted` plus `--approval-mode` (§ Permissions) | M-6, M-17 |
| MCP config | `native` | `muse mcp add` writes `mcpServers` in `settings.json`, or `.mcp.json` for a trusted project | M-18 |
| Peer messaging | `adapted` | on Windows `muse session-message` reports `session_messaging_unavailable` though the setting is on; on macOS/POSIX `muse sessions --json` and `muse session-message list/send` work natively (observed live, Muse 1.4.25), with Unimatrix as the off-box route | M-19 |
| Recommended settings keys | `native` | `contributor_mode_enabled`, `permissions`, `local_session_messaging.enabled`, `run.workflow_trigger_mode` and `run.subagent_delegation_mode` are accepted `settings.json` members | M-8, M-20 |
| Effort defaults | `adapted` | `model_reasoning_efforts` is a per-model map with no per-role key; the engine's per-run `--reasoning-effort` supplies EM high and executor medium | M-21 |
| Shim invocation (Windows) | `adapted` | `muse.cmd` strips JSON string quotes from `-c`; the shim calls the versioned exe or escapes the value | M-22 |

### Skills

Muse's native user-skill catalog is `~/.config/muse/skills`, listed by
`muse skills list --source user --json` (the full coordinator catalog is observed there live on
macOS). The Codex route also seeds the core set into `~/.agents/skills`; that directory is the
Codex-shared startup channel, not the Muse catalog. There is no second copy of skill bodies:
each `~/.agents/skills` exposure is a directory `~/.agents/skills/<name>` (a link, or a copy
where links are refused) beside a `<name>.coordinator-managed` marker, and the Step-0 probe
reads `muse skills list` output, never the `~/.agents/skills` directory.

**Core skills.** The Muse spike observed `pickup` and `sizing` (M-5, M-16).
The Codex seeder uses `skills/codex-core-skills.txt` for the shared startup directory.
The Muse-only installer seeds user-invocable coordinator skills and command projections
into the native Muse catalog. Check that catalog from a Muse-only profile.
`muse skills import --from claude` adds nothing: `~/.claude/skills` holds no coordinator skills
(they arrive through the plugin). Where Codex is absent, the engine installer's Muse leg
owes the same core entries and markers.

**Project skills** under `.claude/skills` load only after the workspace is trusted
(`--trust-workspace`, or trusting it in the TUI); until then `muse skills list --source project`
prints `project-skills-untrusted`. The same trust gate holds back `AGENTS.md` project rules, project
MCP servers from `.mcp.json` and agent delegation, so a coordinator session runs in a trusted
workspace.

### Permissions

Claude's `permissions.allow` and permission mode map to Muse's named permission profile and its
approval mode. The profile is **`:unrestricted`**, set as `permissions.default_profile` in
`settings.json`; the PM decision is that headless Muse EMs run under it, and an interactive
operator may override it locally. Muse refuses a profile with `Named permission profiles are
unavailable: missing field schema_version` when the settings file lacks a `schema_version` of 1; the
installer's merge writes only `permissions.default_profile`, and the Muse-written file on the
verified box carries `schema_version` 1 at the top level. `-c` cannot set the profile, so the
settings merge writes it (M-17).

```json
{"schema_version": 1, "permissions": {"default_profile": ":unrestricted"}}
```

`--approval-mode untrusted|on-request|never` is a separate axis and keeps its default
(`on-request`) unless a run states one. No blanket bypass is recommended for Muse: every flag that
disables approval or the sandbox stays unset by default, and the profile is the mechanism
(M-6, M-17). An unknown profile name fails with `Permission profile ... is unavailable`.

### Recommended settings and the merge

The installer merges these keys into `~/.config/muse/settings.json`, never clobbering a key it does
not own, is idempotent and re-runnable, and reports every key it set or changed. The merge is
engine work (`coordinator_core.install.host_install_muse.apply`); the verifier below asserts the result.

| Key | Recommended | Why | Evidence |
|---|---|---|---|
| `contributor_mode_enabled` | `false` | contributor data-sharing is never a side effect of install | M-8, M-20 |
| `permissions.default_profile` (file `schema_version` 1) | `":unrestricted"` | headless EM profile | M-17 |
| `local_session_messaging.enabled` | `true` | native peer messaging is the comms substrate | M-8, M-19, M-20 |
| `run.workflow_trigger_mode` | `"auto"` (domain `auto`, `explicit`, `off`) | native Workflow is the orchestration substrate | M-20 |
| `run.subagent_delegation_mode` | `"auto"` (domain `off`, `auto`) | native delegation | M-20 |
| `reasoning_effort` | `"high"` (installer-written) | EM-default effort | M-8, M-21 |
| `model_reasoning_efforts` | per-model map; executor `medium` | the per-model effort key; not written by the installer merge | M-8, M-21 |

**Effort.** Muse has no per-role effort key: EM high and executor medium come from the engine's tier
map as a per-run `--reasoning-effort`. The amendment states that this per-run flag overrides any
local `model_reasoning_efforts` pin; the precedence was not observed (`--reasoning-effort` is
refused with the offline provider), so the verifier asserts the pin, not the precedence.

**Unknown keys.** An unknown top-level member is named at startup, but an unknown key nested under
`run` is accepted silently, so the verifier asserts values and never relies on a startup warning.

**Seed header invariant.** Muse sets no plugin-root variable, while coordinator skills and
commands hard-code `${CLAUDE_PLUGIN_ROOT}`. The Muse leg therefore seeds
`~/.config/muse/AGENTS.md` with the header authored at
`coordinator/templates/unimatrix/muse-instructions-header.md.tmpl`, mapping
`${CLAUDE_PLUGIN_ROOT}` to the resolved plugin root and naming the skill catalog root; a Muse
install without that header silently expands skill paths to `/snippets/...` and stalls.

### Limits specific to Muse

- Hooks: only `SessionStart`, `UserPromptSubmit` and `Stop` were seen to fire. A configured Muse is
  not counted as governed until its own hooks are shown to fire in a session.
- The operating floor reaches Muse as a `SessionStart` hook's output; it is `adapted` until one real
  model run shows that output in context (M-13). Doctrine in `AGENTS.md` is the fallback channel,
  loaded only in a trusted workspace.
- Peer messaging is `gap` on Windows (M-19); a Muse EM there cannot be reached by native session
  messages, so cross-box messaging uses Unimatrix. On macOS/POSIX, `muse sessions --json` and
  `muse session-message list/send` are native (observed live, Muse 1.4.25); Unimatrix remains
  the off-box route.
- `muse config validate` checks enterprise plane documents only and `muse schema` exports the wire
  schema only; neither validates `settings.json`, which is why the verifier is a value assertion.
- Muse has no status-line surface (§ Status line parity); the three fields stay `unknown`.

### Owed on the DoE side (not in the engine merge)

The engine's settings merge and shim do not cover these three; each is a `gap` until its remedy
lands, and none is counted as delivered by this document.

| Leftover | Cell | Remedy | Evidence |
|---|---|---|---|
| Hooks wiring | `gap` | Verify that the installer provisions working `SessionStart` and `UserPromptSubmit` hooks in Muse's effective configuration. Record any missing or unresolved binding as an installer failure. | M-11, M-12 |
| Doctrine delivery | `gap` | A trusted Muse workspace reads project `AGENTS.md`. Verify that normal startup also loads the installer's managed global doctrine from `~/.config/muse/AGENTS.md`. | M-13, M-14 |
| `skills_dir` seeding | `adapted` | Muse's native catalog is `~/.config/muse/skills` (full coordinator set observed live on macOS via `muse skills list --source user --json`); `~/.agents/skills` carries only the Codex-shared core set (§ Skills) | M-5, M-16 |

### Pre-installing before the host CLI lands

Pre-prepped means the files Muse reads at startup land before the CLI does. Muse reads
`~/.agents/skills/<name>` and `~/.config/muse/settings.json` as plain files (M-5, M-8, M-17,
M-20 read them), so neither needs the CLI to be written. The engine installer's Muse leg
is the mechanism; no separate mkdir step exists, and nothing here claims the
host is governed.

- **Lands without the CLI:** one `~/.agents/skills/<name>` entry and `<name>.coordinator-managed`
  marker per coordinator skill (§ Skills), and the recommended keys merged into
  `~/.config/muse/settings.json` (§ Recommended settings and the merge): `contributor_mode_enabled`
  false, the `:unrestricted` profile, `local_session_messaging.enabled`,
  `run.workflow_trigger_mode`, `run.subagent_delegation_mode` and `reasoning_effort` `high`. The
  merge keeps every key it does not own; `schema_version` 1 is the CLI's own write (M-8).
- **Deferred until the CLI lands:** `muse login`, workspace trust (`trust.json` is Muse's own
  file), the `muse skills list --source user` check, hook firing and the verifier's live legs.
- **Completing run:** once `muse` is on PATH, re-run the engine installer's Muse leg and the
  verifier (§ Verifying your install).
- **Not observed:** how a first-launch Muse treats a settings file written before it ran; Muse was
  already installed on the spiked box. Report that as unverified, not as a pass.

## Step 6 — project-rag access (PROVISIONAL)

> **Provisional.** Untested on Muse. Owned by project-rag, whose maintainers may revise it. No
> SCIP or LSP parity is claimed for Muse: that is unassessed.

1. **Register the checkout as a project root** in the project-rag `projects.json` (under
   `<settings-home>/project-rag/`); an unregistered checkout stays ambiguous.
2. **Add a per-project MCP entry** for `http://127.0.0.1:8767/mcp` with the header
   `x-project-rag-roots: <checkout path, forward slashes>`. Muse's surface is `muse mcp add
   project-rag --url http://127.0.0.1:8767/mcp -H "x-project-rag-roots: <checkout>" --project`,
   which writes `<repository root>/.mcp.json`; `muse mcp add` refuses a name that already exists
   in the target file. Project MCP servers load only in a trusted workspace (M-15, M-18).
3. **Verify with a real call:** `project_file` with no `repo`. `no_source_resolved` and
   `peer_scan_ambiguous` are failures. Fallback: pass `repo=<key>` on tools that advertise it.

**With the host CLI absent:** `.mcp.json` is a file in the checkout, so it can be written before
`muse` lands; the live `project_file` check needs the CLI.

### Step 6 does not apply to a publish-mirror checkout

A publish-mirror checkout such as `agent-coordinator` is not enrolled in project-rag. When the
registration command prints `Skipping source registration`, that is the verdict, even if
`registry entry written` follows it. Do not treat the later line as a registration.

## Verifying your install

Don't infer coordinator is live from the absence of errors:

### This host

1. **Launched from a fresh session of this host** after the install, so the installed
   configuration is loaded.
2. **Native execution is what counts.** A successful file copy or read-only check is not proof of
   native execution. Verify actual hook discovery from inside the host session.
3. **Do not count a configured host as governed** until its own hooks are shown to fire.
   For Grok, whether `hooks/hooks.json` executes at all is unverified.

### Muse settings and fresh session

After a clean-profile install no manual `muse` configuration is needed. Assert each recommended key
as a value, never from the absence of a startup warning (an unknown nested key under `run` is
accepted silently). This read-only check exits 0 and prints `PASS` only when every key holds
(Windows: `python`; the path is `~/.config/muse/settings.json` on every OS):

```bash
python3 -c "import json,pathlib; s=json.load(open(pathlib.Path.home()/'.config'/'muse'/'settings.json')); g=lambda p: __import__('functools').reduce(lambda d,k: d.get(k) if isinstance(d,dict) else None, p.split('.'), s); want={'contributor_mode_enabled':False,'permissions.default_profile':':unrestricted','local_session_messaging.enabled':True,'run.workflow_trigger_mode':'auto','run.subagent_delegation_mode':'auto','reasoning_effort':'high'}; bad={k:g(k) for k,v in want.items() if g(k)!=v}; print('FAIL',bad) if bad else print('PASS'); raise SystemExit(1 if bad else 0)"
```

| Asserted check | Expected |
|---|---|
| `contributor_mode_enabled` | `false` (contributor mode off) |
| `permissions.default_profile` | `":unrestricted"` |
| `local_session_messaging.enabled` | `true` |
| `run.workflow_trigger_mode` | `"auto"` |
| `run.subagent_delegation_mode` | `"auto"` |
| `reasoning_effort` | `"high"` |
| `model_reasoning_efforts` | not asserted by the script above (read it by hand): the executor `medium` pin for the installed model; per-run `--reasoning-effort` from the engine overrides it (stated by the amendment, precedence not observed) |
| file `schema_version` | `1`, written by Muse itself; the installer's merge does not assert it, so read it by hand if Muse refuses the profile |

The engine asserts the same keys. The import resolves only with the engine checkout as the working
directory, so the command carries the `cd` (same two lines in bash and PowerShell):

```bash
cd "<engine clone>"
python -c "from coordinator_core.install import host_install_muse as m; print(m.verify())"
```

It prints the dotted path of each missing or wrong key, and `[]` when every key holds.

For the upgrade drift control, run installer check and apply against the same disposable
profile. Use non-object `hooks` in Muse settings. Require check to report the conflict
and apply to refuse before changing any personal or managed files.

Then, from a fresh Muse session in a trusted workspace:

1. **Launched through the shim.** Run the installed binary,
   `<settings-home>/bin/muse-coordinator --dry-run` (`muse-coordinator.exe` on Windows, or
   `muse-coordinator --dry-run` where PowerShell resolves it from `bin`). It is a binary, so do not
   run `python muse-coordinator.py`. Check the resolved native binary and that its `argv` begins with `--contributor-mode off`
   after the executable. `env_delta` sets `COORDINATOR_AGENT_PROVIDER` to `muse` if it was unset.
   Exit 2 means no binary rung resolved (§ Step 5). Start the session with the same command
   without `--dry-run`.
2. **Skills exposed.** For clean install and version-changing upgrade verification, use a
   disposable Muse-only profile with no prior Codex enrollment. Capture
   `muse skills list --source user --json` before and after public setup. Require one active
   entry for every name in the release's `skills/codex-core-skills.txt` as a minimum
   smoke check. Resolve each linked `SKILL.md` to the release and compare its bytes.
   For copied entries, verify rewritten asset links against that release. Codex enrollment can seed
   the shared user skills directory and mask a Muse-only install fault.
3. **Hooks fire.** Provoke a `SessionStart` or `UserPromptSubmit` hook and see its effect; do not
   count a configured Muse as governed until then.
4. **Doctrine and floor present.** Ask the session which role it holds; an answer that cannot name
   it means `AGENTS.md` or the `SessionStart` output was not loaded (§ Limits specific to Muse).
5. **Peer messaging.** On macOS and Linux, `muse session-message list --json` must not report
   `session_messaging_unavailable`. On the observed Windows build it reported that gap with
   `local_session_messaging.enabled` set. Check `muse sessions --json` while the native process
   is live. If the session or its runtime record is missing, record registration as blocked.
   On an installed repair, match the native session ID to its independently observed peer
   before sending a challenge. Confirm receipt in Muse and a matching reply at the sending peer.




## Failure modes

- **`muse` is command not found on Windows.** The binary is
  `%LOCALAPPDATA%\Programs\muse\muse.cmd` and is not on PATH by default; call it by full path or
  add that directory to the user PATH and open a new terminal.
- **`refusing run: not valid JSON (quote strings ...)`.** `muse.cmd` stripped the quotes of a `-c`
  string value; call the versioned exe beside it or escape the quotes (M-22).
- **`refusing run: unknown key: no such setting`.** `-c` accepts only keys Muse knows; there is
  no `-c` route for the status line, the effort pin or the permission profile (M-9, M-17, M-21).
- **`Named permission profiles are unavailable: missing field schema_version`.** The settings
  file carries `permissions.default_profile` without a top-level `schema_version` 1 (M-17).
- **Skills or `AGENTS.md` missing in a session.** The workspace is untrusted
  (`project-skills-untrusted`, rules file skipped); trust it, and see § Skills for what the user level
  exposes (M-14, M-15).
- **A `CLAUDE.md` is not loaded.** A `CLAUDE.md` beside an `AGENTS.md` is ignored; keep the
  doctrine in `AGENTS.md` (M-14).

### Close with a not-done list

End your report with an explicit **not-done list**: every step that did not run, and every
human step you cannot do. The real-launch check is the human's: a fresh terminal the human
opens, running the real launch command (a launch that never starts the host, such as
`--version`, proves nothing). Verify from the user's real default shell with a clean env: on
Windows, `Remove-Item Env:PSExecutionPolicyPreference` first, in each PowerShell (5.1 and 7)
that carries a profile. A pass in the shell you ran the install from is not that verdict.

### Reporting rough edges

Per-project config is `coordinator.local.md` (`/coordinator:repo-setup` writes it). If you worked
around a rough edge, offer to send it upstream (PR or issue on `dbc-oduffy/agent-coordinator`;
see `CONTRIBUTING.md`).

## Keeping the install current

Re-run `--plan` (Step 0): `track: update` means the installer performs the update itself. The
agent/human split is Step 0's.

## More detail

- Guided runbook, one phase at a time: `commands/install.md`. Reversing an install:
  `commands/uninstall.md`. Install-chain walker: `docs/install/AGENT.md`.
