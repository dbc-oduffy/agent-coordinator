<!-- GENERATED FILE: do not edit. -->

# Installing agent-coordinator with agy (Gemini / Antigravity)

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

The install lands in the **settings home**, `~/.coordinator-claude-settings` (or
`$COORDINATOR_SETTINGS_HOME`): `bin/` (resolver and CLI forwarders), `machine-local/` (registry),
`coordinator-claude/` (plugin copy), `state/`. Confirm a write with
`ls -lt "$(dirname "$(machine-local dir)")/bin" | head` — fresh mtimes mean this install wrote it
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

Install the agy CLI and confirm that `agy --version` runs in the shell you will
use for setup.

### Agy EMs and workers

From the resolved published engine, run
`python3 lib/install/coordinator_install.py --plan` for a read-only capability check.
If its JSON omits `agy_runtime`, this engine cannot enroll the Agy profile yet.
Verify that the decision offers `enrol` and `skip` (default) and the plan reports
top-level `engine_channel`. Choose `enrol` and supply its normal step consent when
authorized to change the native Agy profile. `skip` leaves existing configuration in place.

Merge this fragment into the plan's complete `--answers` document when configuration
and its native profile writes are authorized:

```json
{"agy_runtime":"enrol","consent":{"agy_runtime":true}}
```

This is a fragment, not a replacement for the plan's other answers or consents.
Selecting `enrol` without that consent fails the step and withholds the concluded
setup receipt. Choosing `skip` does not configure or repair Agy.
Strict enrollment installs the owned lifecycle hooks (`SessionStart`, `PreToolUse`,
`PreInvocation`, `PostToolUse`, `Stop`), generates and strict-validates the `agy-plugin`
tree from the coordinator plugin source root, registers it in `~/.gemini/config/plugins.json`,
seeds peer and standing doctrine, configures the `coordinator-invoke` allow rule and
`statusLine` in `~/.gemini/antigravity-cli/settings.json`, and configures the managed
`project-rag` MCP entry in `~/.gemini/config/mcp_config.json`. Foreign configuration is
preserved, and `coordinator-doctor` verifies the enrolled Agy runtime layer read-only.

### Status line parity

The shared status-line contract calls for the session's Unimatrix messaging name,
context remaining before compaction, and estimated session
spend. The name is per session and collision-free, like `myrepo-50`; it is never
`codex-<repo>`, which collides as soon as a second session starts in the folder. A field the
host cannot observe shows `unknown`, never zero and never a full gauge.

**Required default, unverified.** The installer-owned default is automatic: bare `agy` shows
the fields after normal installation, with no per-session `/statusline`, no opt-in flag and no
hand-built payload. A host without native multiline status gets an automatic companion started
by the installed integration (a hand-launched companion does not count). Windows, macOS and
Linux are each unverified until observed, and zero appears only when observed.

**Configured in:** `statusLine` in `~/.gemini/antigravity-cli/settings.json`. The object keys
beyond `command` and `stack_with_default` are undocumented, so the installer owns the entry;
a per-session `/statusline` command is not a required step. Print mode (`-p`) starts none.

| Field | Shows at default launch | Must show |
|---|---|---|
| Unimatrix name | nothing | the per-session registered name, mapped by the `statusLine` command script from `session_id` / `conversation_id` |
| Context before compact | nothing | context remaining before compact; the payload has `remaining_percentage` but no compaction threshold, so the before-compact part stays `unknown` |
| Session spend | nothing | the estimated session spend from the payload `cost` field, or Gemini 4 / 3.8 Flash list-price estimates from lifetime tokens |

**Required default, not yet shipped:** after normal installation the installer seeds `statusLine`
itself, so bare `agy` shows the status line with no opt-in flag, no per-session `/statusline` and
no hand-built payload. That is a requirement, not a claim that it is published, installed or
rendered: this page records no observed behavior, and Windows, macOS and Linux are each
unverified until observed there. The optional model, effort and engine-run fields are staged and
shown by no renderer yet. An unobserved value is `unknown`; zero appears only when observed;
spend with a missing rate or child is partial, marked `+`; the name is the exact registered
alias and is absent before registration. Without native multiline status, an automatic companion
started by the installed integration is required; a companion launched by hand does not satisfy
the default. Configuration changes keep the user's own keys, and rollback removes only the
installer's entries and regenerates from the restored install source.


### Python — decide before installing anything

**macOS: Homebrew `python3`.** `brew install python`, and make bare `python3` (the name every hook
and forwarder spawns) resolve to `/opt/homebrew/bin/python3`. The engine installs its dependencies
into `<settings-home>/engine-site`, not the interpreter's site-packages, so Homebrew's PEP-668
marker does not block it. No venv. Apple's `/usr/bin/python3` is a Command Line Tools stub, too old:
it must never win on PATH. Check: `command -v python3` prints `/opt/homebrew/bin/python3`.

**Anything sshd or launchd spawns does not read your shell profile.** Name the interpreter by
absolute path there (`/opt/homebrew/bin/python3`), or it gets the `/usr/bin` stub.

**macOS preflight, first.** `git --version` and `python3 -c 1` must both exit 0. If they print
"You have not agreed to the Xcode license", a human runs `sudo xcodebuild -license accept` (agents
cannot: it needs sudo); on a box with no developer tools, `xcode-select --install`.

**macOS PATH.** In `~/.zprofile` (login shells) and `~/.zshenv` (non-login shells, GUI and
launchd-spawned tools, an agent's Bash tool), put Homebrew first:

```bash
export PATH="/opt/homebrew/bin:$PATH"
```

A pyenv shim or version directory earlier on PATH shadows it; remove that line.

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
agy mcp add --env NLM_AUTH_STORAGE=file gemini-notebook-mcp "<absolute path to notebooklm-mcp>"
```

#### Sign in and verify

The browser sign-in is the human's: `nlm login --storage file` (never the Keychain-backed
`protected` mode), run by absolute path or from a new terminal (§ Commands you hand the human).
Verify with `<plugin-root>/pipelines/deep-research/notebooklm/nlm-preflight.py`.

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
"${COORDINATOR_SETTINGS_HOME:-$HOME/.coordinator-claude-settings}/bin/machine-local" get repos.agent_klabauter
```

PowerShell: `& "$(if ($env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME } else { "$HOME\.coordinator-claude-settings" })\bin\machine-local" get repos.agent_klabauter`.
A printed engine path means a prior install registered an engine: reuse it, and let `--plan` report
the host's runtime decision (`codex_runtime`, `agy_runtime`, `grok_runtime`, `muse_runtime` or
`vibe_runtime`, each `enrol` or `skip`). No output, a missing `machine-local` or a nonzero exit
means a cold box: start at Step 1.

### Agy probe

Then `agy plugin list --json`: a listed `agent-coordinator` plugin means the agy leg was installed
before; an empty list means it was not (§ Install and remove).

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
host. A family is **detected** when its CLI answers `--version` in the shell: `claude`,
`codex`, `agy`, `grok`, `muse`, `vibe`.

**Shared legs, run once:**

1. **Sources** (Step 1a, 1b and 1e): the agent-coordinator clone and the engine clone.
2. **Environment wiring** (Step 2), with the one `--plan` and one `--answers` document.
3. **Engine** (Step 3).

**The questionnaire, asked once** (Step 2, "Ask the human once"): add one host question for
each detected family to that single message. The host decision ids, verbatim, are
`codex_runtime`, `agy_runtime`, `grok_runtime`, `muse_runtime` and `vibe_runtime`; each is
answered `enrol` or `skip`. Vibe's host key
is `mistral`. `--answers` takes the decision ids plus `consent` and `plan_id`; any other key
is refused. Claude Code has no decision: its leg is the plugin install of Step 1d. A
decision the `--plan` output omits means that engine revision cannot enrol the family: record
it as unavailable and still run the family's Step 5 leg.

**Host legs, one per detected family:** run each family's Step 1d where its playbook has a
plugin install (Claude Code, Grok), then its Step 5 leg, activation and verifier from its own
playbook:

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
# 1. Already registered?
"${COORDINATOR_SETTINGS_HOME:-$HOME/.coordinator-claude-settings}/bin/machine-local" \
    get repos.agent_klabauter 2>/dev/null
# Set this to the absolute coordinator clone path selected in Step 1a.
coordinator_clone="<absolute coordinator clone path>"
ls -d "$(dirname "$coordinator_clone")/agent-klabauter" ~/agent-klabauter 2>/dev/null
```

Confirm each candidate with `git -C <path> remote -v` (expect `dbc-oduffy/agent-klabauter`). One
real candidate, or several with equal `git rev-parse HEAD`: use it and say which. Ask the human
only when two real candidates disagree on HEAD.

**If none exists, clone it as a sibling of the coordinator clone** (not `~`, not the cwd):

```bash
git clone https://github.com/dbc-oduffy/agent-klabauter \
    "$(dirname "$coordinator_clone")/agent-klabauter"
```

Register the absolute path of the engine clone you verified. An existing clone may be
anywhere on disk. If the registry already names that clone, keep the entry.

```bash
engine_clone="<absolute path of verified engine clone>"
registry="${COORDINATOR_SETTINGS_HOME:-$HOME/.coordinator-claude-settings}/bin/machine-local"
"$registry" set repos.agent_klabauter "$engine_clone"
```

Read the existing channel with `"$registry" get engine.target`. Preserve a configured
channel. On a fresh public installation, set the channel with `"$registry" set engine.target main`.

**Both keys, always.** Without `engine.target` the ladder does not trust the registered engine and
falls through to any sibling engine checkout it can find.

> **If `machine-local` does not exist yet** (expected on a cold box; Phase 3 deposits it, so that
> remedy is circular), hand-write the one durable route — a registry entry in
> `<settings-home>/machine-local/registry.local.toml` (`<settings-home>` is
> `${COORDINATOR_SETTINGS_HOME:-$HOME/.coordinator-claude-settings}`; create the dir if absent):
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
   "${COORDINATOR_SETTINGS_HOME:-$HOME/.coordinator-claude-settings}/bin/machine-local" get repos.agent_klabauter
   ```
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


## Step 4 — Activate in a fresh session

After the engine is provisioned, complete Step 5 for the agy runtime supported by
the installed build. Open a fresh terminal in your project and start agy.

```bash
agy
```

Run the dependency verifier below. Verify the configured hooks in the fresh agy session.

### Run the setup verifier after activation

From a shell in the plugin root (the directory containing
`docs/install/agent-install-manifest.json`), run the installed dependency verifier.

```bash
setup-chain-walker --check --coordinator-root "$PWD"
```

The check is read-only. Exit 0 with `all deps satisfied` confirms the engine dependency.
For a failure, use the dependency name and path in the output to correct the install,
then repeat the check. Use the host configuration and fresh-session checks in this guide
to verify native integration separately.

## Step 5 — Configure the host

`unimatrix-install.py` exposes explicit host installation. Host configuration adds no
review gate or marketplace step. Verify published capability and obtain any required shared
resource approval before running a profile-changing command. Prerequisite:
`agent-klabauter` (Step 3), which ships `coordinator_core.host_hooks.shim`, the guard each host
calls. Name the host explicitly; with no `claude` on PATH the Claude range gate is skipped, with
a printed notice, only when `--hosts` names no `claude`. Bare `--install` still refuses outside
the verified Claude range.

**Install the host CLI first.** With it absent the installer reports `governance verification
FAILED: codex not on PATH` and exits 5 (or defers, § Pre-installing before the host CLI lands).
Codex: `npm i -g @openai/codex`. agy on Windows: `winget install Google.AntigravityCLI`. Open a
new terminal so PATH sees it, then re-run.

### Install and remove

agy sets no plugin-root variable, so name the plugin root as an explicit path: `<plugin-root>` is
the checkout or installed plugin directory that holds `bin/unimatrix-install.py` and
`templates/unimatrix/peer-doctrine.md`; without that template the install exits 1.

```bash
python3 <plugin-root>/bin/unimatrix-install.py --install --hosts agy --plugin-root <plugin-root>
```

For deliberate removal, `unimatrix-install.py --uninstall --hosts agy` selects the
agy profile. Host-scoped removal preserves shared Unimatrix login startup.

The generator reports a file count and an `unmapped` count (for example `2065 files; unmapped 1053`).
Unmapped items are Claude-side constructs agy has no equivalent for (agent model tiers, Claude-only
tool names, hook events and matchers); the generator drops them and reports each. The cost: an agent
keeps no pinned model tier, a dropped tool is missing from that agent's allow list, and a hook whose
event or matcher is unmapped never fires under agy. A large unmapped count is expected, not a failed
install; it is a defect only when a skill, hook or agent you rely on appears in the report.

Verify the registration: the installer generates the agy plugin under
`<settings-home>/unimatrix/agy-plugin`. The installer also seeds `read_file(<that tree>)` in
`permissions.allow` so a headless session can read its own skills; nothing broader, no bypass.
The installer does not register it: run
`agy plugin install <settings-home>/unimatrix/agy-plugin`, then `agy plugin list --json` must
name the plugin. An empty list means the plugin is not registered, so report that as an
incomplete install rather than done.

**Windows is supported natively.** Run the same `--hosts agy` install with `python` for `python3`.
agy runs PowerShell there, which rejects the POSIX `nohup` launcher prefix, so the installed
`PreToolUse` hook starts the leg itself (`spawn_launcher` in `unimatrix-agy-hook-pretool.py`)
instead of rewriting `run_command`; `SessionStart` registers the session natively.

`agy plugin import claude` is not an install route: agy's importer skips Claude agents (model
tiers), `hooks.json` (top-level `description`) and `commands/`, and truncates files over 24000 B.
Use this script.

### What lands

| Lands | agy |
|---|---|
| Doctrine block (`coordinator-doctrine`, `global-doctrine/CLAUDE.md` then `rules/rules.md`, beside the peer block) | `~/.gemini/GEMINI.md` (cap 24000 B) |
| Skills & Plugin | generated strict-valid `agy-plugin` tree under `<settings-home>/unimatrix/agy-plugin` registered in `~/.gemini/config/plugins.json`, plus `skills.json` |
| Guard hooks | `PreToolUse`, `PreInvocation`, `PostToolUse`, and `Stop` groups in `~/.gemini/config/hooks.json`, merged with the peer-bootstrap hook |
| Lifecycle and role context | flat `SessionStart` handler list |

### The managed block

The block is managed: edits inside it are overwritten on the next install and removed on
uninstall; text outside it is never touched. The installer resolves the engine root once and bakes
it into each hook command as `--engine-root`.

### Trust step

The installer verifies discovery and enabled state for each expected owned
handler, with separate native trust keys. It checks `currentHash == trustedHash` when the
native response exposes `trustedHash`; otherwise it requires native `trustStatus: trusted`.
Missing, disabled, duplicated or untrusted handlers prevent a successful runtime outcome.
The shared runtime entry reports unresolved engine/content prerequisites as unavailable or
partial; it does not certify readiness because some files were seeded. A
degraded/neutral-hook report is not a successful runtime installation.

### Fallbacks

If the engine is absent, slow or errors, the cold irreversible-external
backstop can still return a real denial. With neither an engine verdict nor a backstop denial,
the hook returns a fail-open `{"decision": "allow", "reason": "coordinator: guard did not run..."}`
(never `force_ask`, and without rewriting the command). Normal non-deny engine verdicts also
return `{"decision": "allow"}` via `AgyAdapter.render()`, stashing any advisory text for the
next `PreInvocation` `injectSteps`. A degraded or fail-open answer is never counted as verified
governance.

### Limits

Read these as the boundary of what is governed.

- `--dangerously-skip-permissions`, `--mode auto` (agy) and `danger-full-access` (Codex) are never
  set by default. The historical enforcement matrix exercises shell commands only, so a passing matrix is
  evidence for those tested shell paths, not complete Klabauter enforcement; it never clears these
  options alone. Beyond the assigned-task ceiling below, they stay unoffered until the excluded
  execution paths above are also covered.
- Engine timeouts and fallback diagnostics must remain visible; they do not establish that a
  policy ran successfully. Verify actual native execution separately from read-only file checks.
- Native event registration does not establish semantic parity for every Claude handler. Shared
  bodies and host adapters cover supported native payloads; Claude-only events and specialized
  paths remain gaps. Do not infer coverage from a historical handler count.
- Claude commands and agent definitions do not automatically become native host commands or
  profiles. Dedicated worker/reviewer routes may reuse approved definitions through their own
  contracts; installing skills does not prove every such route works.

### Limits specific to agy

- agy's interactive `--mode auto` is not a workspace sandbox. `AgyAdapter.render()` enforces
  hard `deny` verdicts and returns `{"decision": "allow"}` for non-deny verdicts (stashing
  advisory text for `PreInvocation` `injectSteps`, wired by `unimatrix-install.py` in
  `~/.gemini/config/hooks.json`). Verify the actual peer or reviewer route's mode,
  guard behavior and acceptance; host configuration alone does not authorize a headless invocation.
- Historical matrix observations (C6, 2026-11-04; not current whole-system acceptance): agy (run in
  the real home): warm deny, backstop deny and `bash -c`/`env`-wrapped command deny are proven.
  agy headless (`agy -p`) auto-approves `ask` with no human and omits `statusLine`, so a degraded
  guard (import failure, timeout, malformed reply) enforces nothing there. Matrix:
  `docs/plans/2026-11/2026-11-04-hnd-codex-agy-doctrine-install-and-773493.c6-matrix.md`.
- `SessionStart` carries only `ANTIGRAVITY_CONVERSATION_ID`, no language-server address or
  CSRF token, so a peer leg starts `pending` at session start and upgrades to `live` on the
  first `run_command` (including `unimatrix-send.py` peer replies) through the `PreToolUse` rewrite (on macOS/Linux) or
  detached `spawn_launcher` (on Windows).
- `PostToolUse` and `Stop` hooks are wired through `agy_adapter.py` / `unimatrix-agy-hook-pretool.py`
  (`--event PostToolUse` / `--event Stop`) by `unimatrix-install.py` and `agy_runtime` enrollment.

### Pre-installing before the host CLI lands

Run the default `unimatrix-install.py --install --hosts agy` with `agy` absent from `PATH`
(every OS; on Windows use `python` for `python3`).

- **Lands without the CLI:** `~/.gemini/GEMINI.md` (peer block and `coordinator-doctrine` block),
  `~/.gemini/config/hooks.json`, `~/.gemini/config/skills.json`, `~/.gemini/config/config.json`
  (`{}`, mode 0600, written only when absent), and the plugin tree under
  `<settings-home>/unimatrix/agy-plugin`. `~/.gemini` is `$HOME/.gemini`.
- **Deferred until the CLI lands:** plugin registration. `agy plugin list --json` prints `[]`
  until `agy plugin install <settings-home>/unimatrix/agy-plugin` runs; that command copies the
  plugin into `~/.gemini/config/plugins/coordinator` and registers its skills, agents, rule and hooks.
  The installer does not write `plugins.json`.
- **Completing step:** after `agy` is on `PATH`, run that `agy plugin install` command.
- **Stale path:** `skills.json` holds the plugin root's `skills/` by absolute path; if the
  checkout moves before agy lands, re-run the install.
- **Owner gate (engine maintainers):** run `agy plugin install` automatically when `agy`
  appears on `PATH`, and say so in the install output. A host-hook double fire (hooks registered
  by both `hooks.json` and the plugin) is unverified.

## Step 6 — project-rag access (PROVISIONAL)

> **Provisional.** Tested on Grok. The Codex guide describes its project configuration. Agy is untested. Owned by project-rag, whose
> maintainers may revise it. No SCIP or LSP parity is claimed for Grok, agy or Codex: that is
> unassessed.

1. **Register the checkout as a project root.** It must be a registered project root in the
   project-rag `projects.json` (under `<settings-home>/project-rag/`). A checkout that is not a
   registered root stays ambiguous: the daemon cannot select it.
2. **Add a per-project MCP entry** for `http://127.0.0.1:8767/mcp` with the header
   `x-project-rag-roots: <checkout path, forward slashes>`. For Grok that is
   `.grok/config.toml` in the checkout, a `[mcp_servers.project-rag]` table; it takes effect in
   a new session. For agy use its own per-project MCP configuration for the
   same URL and header (untested). A plugin-shipped `.mcp.json` cannot carry this: the header
   is per checkout.
3. **Verify with a real call:** `project_file` with no `repo`. `no_source_resolved` and
   `peer_scan_ambiguous` are failures. Never verify through `grok inspect`: it attributes the
   entry to the wrong file and shows no header.
4. **Fallback:** pass `repo=<key>` on tools that advertise it.

**With the host CLI absent:** Grok's `.grok/config.toml` is a file in the checkout, so it
can be written before `grok` lands. The agy per-project location is untested, so no
entry is pre-seeded for agy, and the live `project_file` check in item 3 needs the CLI. Owner
gate (project-rag): pre-seed per-host entries for registered checkouts where the host CLI is
absent, once the agy location is confirmed.

## Verifying your install

Don't infer coordinator is live from the absence of errors:

### This host

1. **Launched from a fresh session of this host** after the install, so the installed
   configuration is loaded.
2. **Native execution is what counts.** A successful file copy or read-only check is not proof of
   native execution. Verify actual hook discovery from inside the host session.
3. **Do not count a configured host as governed** until its own hooks are shown to fire.
   For Grok, whether `hooks/hooks.json` executes at all is unverified.




## Failure modes

- **`agy plugin import claude` was used as the install.** It is not an install route; run
  `unimatrix-install.py --install --hosts agy` (Step 5).
- **A handler is missing, disabled, duplicated or untrusted.** That prevents a successful
  runtime outcome (§ Trust step).
- **Headless `agy -p` ran an `ask` command with no human.** A degraded guard enforces nothing
  there (§ Limits specific to agy).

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
