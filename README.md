# agent-coordinator

**An engineering operating model for AI agents.** You set product direction and decide what ships.
Your engineering manager coordinates planning, implementation, review and verification.

**Compatible model families:** Agy (Gemini / Antigravity), Muse Code, Grok, Codex and Claude Code.
All five can install agent-coordinator and run its engine. Claude Code uses the native plugin and
Workflow. Agy, Muse Code, Grok and Codex use the engine CLI for supported operations.
[Choose your host](INSTALL.md#pick-your-agent)

agent-coordinator is the doctrine half of a two-repo system: skills, agents, commands, hooks and
reviewer personas that a model reads. Its companion engine,
[`agent-klabauter`](https://github.com/dbc-oduffy/agent-klabauter), holds the Python machinery
that keeps work-state and enforces the write guards. Install both.

**Using Mistral Vibe?** The engine calls this host `mistral`. From the matching
`agent-klabauter` checkout, preview that host's configuration before install.
The released host step configures an MCP entry. Peer discovery, receive hooks
and authority to launch workflows each need separate verification.

**Returning to a project or starting a new request?** See the
[EM operating guide](#following-work-as-an-engineering-manager).

## Who This Is For

You don't need to write code. You need to know enough to evaluate it: to spot when something smells wrong, to ask the right questions, to set direction. The engineering manager (EM) holds standing authority over engineering decisions, such as how to build, who to delegate to and when to refactor. You hold product authority: what to build, what to cut, what ships.

The sweet spot is a PM with technical altitude but not technical hands, someone who recognizes an unwise plan shape from how the EM describes it, without reading a diff. Code review and PR sign-off are delegated to AI peers and named staff-tier reviewers. The fully non-technical PM is not yet the target.

The system is a decision architecture, not a collection of prompt tricks: routines (session orientation, sizing, plan review, multi-source code review, structured handoffs, daily flows), authority boundaries (the EM owns implementation, the PM owns scope and ship) and reviewer personas whose blocking findings sit behind fix gates. Slop is fought at the plan level, with each plan treated as a software design document that named reviewers push back on, before any commit exists. Plans are checked against the repo's own accumulated wikis and lessons before they are drafted.

## What It Is Not

- **Not another agent framework.** It uses each host's supported tools and the shared engine to plan, delegate and verify work.
- **Not a PRD-to-code pipeline.** Product intent is captured in plan mode and acceptance criteria.
- **Not an autonomous coding agent.** The PM stays in the loop on scope, tradeoffs and ship decisions. Autonomous modes (`/mise-en-place`, `/autonomous`) are for execution sprints, not for product authority.
- **Not a developer productivity tool.** It is for managing AI engineering work, not for writing code yourself.
- **Not open source in the OSI sense.** Apache-2.0 with a Commons Clause rider: source-available. Use it at work, modify it, redistribute derivative works; you cannot resell the software itself. Both repos share the licence. See [LICENSE](LICENSE) and [COMMERCIAL.md](COMMERCIAL.md).

🤖 Agents: start here → [AGENTS.md](AGENTS.md)

## Two Repos, One System

- **`agent-coordinator`** (this repo) is the doctrine: skills, agents, commands, hooks, personas and wikis. It is what an agent reads and experiences.
- **[`agent-klabauter`](https://github.com/dbc-oduffy/agent-klabauter)** is the engine: a Python package, `coordinator_core`, that produces and mutates the authoritative on-disk work-state and computes answers the doctrine would otherwise ask a model to remember. It owns mechanism, not meaning, and is a required dependency.

The split follows one rule. **Judgment** (should this be planned or just done? is this reviewer's finding real?) is a language problem and lives in prompt text. **Bookkeeping** (claim this handoff, stamp that frontmatter, compute review coverage for a commit range) has one correct answer and lives in tested code. A bug in a state operation is fixed once, state is files you can read, diff and assert against, and multi-OS support is a property of one Python codebase. Skills call the engine through `coordinator-invoke`, spawn-per-call, with no resident daemon.

The full argument, including its costs, is [docs/wiki/claude-md-surfaces/manifesto.md](docs/wiki/claude-md-surfaces/manifesto.md).

### What a doctrine-only install gets you

You lose the state machine and keep the judgment.

| Works without the engine | Needs the engine |
|---|---|
| Plan review, persona review, shaping, brainstorming | Claiming and reconciling handoffs |
| Reasoning about a diff | Resolving cross-repo memos |
| The sizing gate's judgment call | Stamping an artifact terminal |
| Session orientation from what's already on disk | Computing review coverage across a commit range |
| | Goals and roadmap emission, review-trail writes, release ops |

**There is also a safety cost.** The destructive-action guards live in the engine's `coordinator_core.write_guards`. **An install running only this repo has none of those guarantees**: no destructive-`rm` guard, no destructive-git guards, no `--no-verify` block, no subagent write-sandbox confinement, no plan-body or archive write protection. Only the dispatch and workflow-shape guards ship here. Installing the engine adds the rest.

## Quick Start

Open your chosen host and give it this request:

```text
Install agent-coordinator using the guide for this host in
https://github.com/dbc-oduffy/agent-coordinator/blob/main/INSTALL.md.
Follow the guide through engine installation, host activation and verification.
Tell me when I need to restart the host.
```

The guide covers both the coordinator and its `agent-klabauter` engine. Follow the steps in order
so the environment and its dependency resolver are ready before engine installation. Marketplace
commands, restarts and runtime checks vary by host. [Host installation guides](INSTALL.md#pick-your-agent)

**Updating:** `/coordinator-update` checks for a newer published version, computes a classified delta against your live install and advises a migration path that keeps your customizations. It is PM-invoked and advisory: it applies nothing without your say-so. Release notes are in [CHANGELOG.md](CHANGELOG.md).

**Auditing and uninstall:** [`docs/safety.md`](docs/safety.md) covers what the install changes, what it does not do, audit commands and exact uninstall steps.

### Prerequisites

| Requirement | Why |
|---|---|
| `git` | Required. |
| Host CLI | The CLI named in your [host guide](INSTALL.md). |
| **Python 3.11+** | Required. The plugin's hooks are Python, and the engine is a Python package. On Windows, **first** disable the Store `python`/`python3` App Execution Alias stubs (Settings › Apps › App execution aliases); left on, `python3` resolves to a shim and later diagnostics mislead you. |
| `gh` (GitHub CLI) | Optional. Only the merge and release ceremonies use it. |
| `jq` | Optional. No hook needs it at runtime. |
| `node` | Only for the ceremony-gate JavaScript test suite. |

**Platforms:** macOS, Linux, WSL and Windows are all first-class targets. The tested matrix is macOS and Linux; Windows is supported and actively hardened, so treat a Windows-only failure as a bug worth reporting.

## How a Session Works

Examples use Claude Code hook and slash-command names; your host's [install guide](INSTALL.md) lists its equivalents. Routines are woven into the session lifecycle. *Hooks* fire on their own (boot orientation, the context-pressure nudge); the slash commands are invoked by you or by the EM on your behalf.

- **Starting up.** A `SessionStart` hook loads the current branch, pending handoffs, lessons, project vitals and an orientation cache, so there is no cold start.
- **Quick work by hand, the rest through the engine.** The engineering manager does small, quick work itself. Anything larger goes through one adaptive engine ask (`coordinator:engine-ask` on Claude Code; `engine_ask.submit` on Codex, Agy, and sibling hosts), which can select XS execution, sizing-only, research-only, `/brainstorming`, `/plan`, or `/shape`.
- **Planning.** You review the plan before it runs. A prior-art check cross-references it against wikis, lessons and improvement queues, the Staff Engineer reviews it, and the findings are integrated. For bigger decisions, `/staff-session` has role-based engineers develop positions and debate to consensus.
- **Building.** The EM writes the code itself or delegates parts of it to subagents.
- **Reviewing.** A domain expert reviews first, all findings are applied, then a generalist reviews the clean artifact, with mandatory fix gates in between. Reviewers are addressed by stable role name, not a hardcoded persona name.
- **Staying coherent.** A `PostToolUse` hook watches context pressure and prompts a structured handoff before compaction fires; each handoff chains from its predecessor.
- **Navigating the codebase.** An architecture atlas, orientation caches and structured comments give the model landmarks to find when it searches.
- **Wrapping up.** `/workstream-complete` captures lessons, updates docs and commits state. `/workday-complete` syncs docs and merges to main via PR. `/workweek-complete` is the weekly release ceremony.
- **Goals above the loop.** Per-repo goal artifacts (`state/goals/<slug>.yaml`) record the objective an initiative serves, and `/roadmap-planning` shapes research into a ratified roadmap of batons. Direction at this altitude is PM-gated.

### What you need to remember

| Command | When | What it does |
|---------|------|-------------|
| `/workstream-start` | Beginning of work | Deliberate orientation: triage handoffs, surface staleness, choose work. PM-invoked, not auto-fired. |
| `/pickup` | Resuming work | Load a handoff artifact and continue where you left off |
| `/handoff` | Stepping away | Save session state for the next session |
| `/staff-session` | Big decisions | Multi-perspective planning or review from persona-based contributors |
| `/mise-en-place` | Heads-down time | The EM works through the backlog autonomously |
| `/autonomous` | Override | Suppress handoff nudges to push through compaction |

The EM drives everything else: implementation, delegation, review routing and doc maintenance.

### Flows

- **Build a feature.** Describe intent; the EM proposes acceptance criteria and scope; you approve; the EM implements it; a domain reviewer and then a generalist check it; for user-visible work the VP-Product Reviewer (`coordinator:vp-product`) challenges scope; `/merging-to-main` produces a ship verdict and you decide.
- **Fix a bug.** Reproduce first, find the root cause by the [systematic-debugging guide](docs/wiki/em-operating-model/systematic-debugging.md), make a minimal scoped fix, check for regressions, review, merge. `/bug-blitz` grinds a bug backlog.
- **Resume work.** Boot orientation loads pending handoffs; `/pickup <handoff>` lands mid-context.
- **Autonomous sprint.** `/mise-en-place` gathers ready work and runs through the backlog; `/autonomous` suppresses handoff nudges.
- **Architecture change.** `/staff-session plan`, a migration plan with rollback, an architecture-mode review, implementation, verification, then `/update-docs`.

## Following work as an engineering manager

The engineering manager does a small, quick request itself. It submits anything larger through the engine ask front door (`coordinator:engine-ask` on Claude Code; `engine_ask.submit` on Codex, Agy, and sibling hosts), which is also the default for small work on Agy. Start with [pickup](skills/pickup/SKILL.md) for a handoff or inbox memo — read the brief, resolve its pending decisions, apply it and check the completion receipt — and use [sizing](skills/sizing/SKILL.md) for human-invoked on-demand discovery. If a run already owns the request, keep its run ID and fire ID and steer it using the table below.

| Host | Where to find pickup and sizing | Starting an engine run |
| --- | --- | --- |
| Claude Code | Use `/coordinator:pickup` or `/coordinator:sizing` from the enabled coordinator plugin. `claude plugin list --json` gives the installed cache path. | Submit asks with `coordinator:engine-ask`; sizing describes the native Workflow route and human discovery. |
| Codex | Select `$pickup` or `$sizing` from the shared user skill catalog at `~/.agents/skills/`. | Submit asks as positional JSON to `coordinator-invoke engine_ask.submit` from the registered EM session. Headless submission needs the launcher grant and access to the engine lock directory. |
| Muse Code | Find `pickup` and `sizing` in `muse skills list --source user`. Both load from `~/.agents/skills/`. | Follow the engine CLI instructions after checking EM registration. The headless grant launcher accepts `muse`. Headless submission through worker completion remains unverified. |
| Mistral Vibe | Find `pickup` and `sizing` in Vibe's local skill catalog under `~/.agents/skills/`. | The engine family is `mistral`. Check registration for the installed release. Headless preparation is available, with grant consumption and worker completion still requiring evidence. |
| Grok | Start from the packaged pickup and sizing links above. The installed peer instructions live in `$GROK_HOME/rules/unimatrix-peer-doctrine.md`. Native pickup and sizing discovery remains unverified. | The documented CLI route uses `--permission-mode auto` and an absolute-path `--allow` rule for each operation. Pass parameters by file on Windows. |
| Agy | Find `pickup` and `sizing` in the enrolled `coordinator` plugin catalog (`~/.gemini/config/plugins/coordinator/skills/` or `~/.agents/skills/`). Peer instructions live in `~/.gemini/GEMINI.md`. | For a submitted ask, write `{ask, ask_source: "pm", session_id}` (`$ANTIGRAVITY_CONVERSATION_ID`) to `.coordinator-local/em-submit.json` and run `coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json` from the registered Agy session (using `--params-file` on Windows PowerShell). Verify worker completion at the landed commit. |

Peer messaging was checked against the paired agent-coordinator and agent-klabauter release
candidates. Live replies were observed for Claude Code and interactive Codex, including Codex
on the same macOS machine. A headless Codex session needs live Unimatrix registration to send
peer messages. Agy and Grok have peer messaging wired, with no live round trip observed for this
release. Muse Code can send outbound messages. Receiving messages while idle remains unverified.
[Coordinator candidate](https://github.com/dbc-oduffy/agent-coordinator/commit/182bd4cceeae656b8abe1f58a0e3e110d8129d66) · [Engine candidate](https://github.com/dbc-oduffy/agent-klabauter/commit/2062e1d5a661d816eccb63cc147735863bf59144)

Skill discovery, an EM launch grant and successful worker execution are separate checks.
When a launcher returns only preparation or the engine returns only a minted run ID,
keep the receipt and reconcile that run before retrying. For a bounded assignment,
follow the [worker instructions](docs/worker-mode.md).

| To do this | Use the installed engine |
| --- | --- |
| Contact another session | Use the installed sender shown in your session instructions. List peers with `--list`, then send to the exact name with `--to`. For delivery confirmation, request a reply. [Peer messaging](docs/wiki/unimatrix-mechanism.md) |
| Check an existing run | From an authorized session, call `workflow.fire_status` with the fire ID. Read `state`, `outcome` and `exit_code`. For a headless run, its `journal_path` points to the stage history. In native Claude Workflow, follow the completion notice and sizing skill. |
| Change work already underway | Call `workflow.revise` with the original run ID and the PM's words. Follow the returned action. |
| Verify delivery | For a CLI fire, call `workflow.fire_wait` with the active fire ID. After a timeout, wait on the same ID. Check the terminal outcome and read the requested artifact at the reported commit. See [verification before completion](docs/wiki/em-operating-model/verification-before-completion.md). |

From a shell, use `coordinator-invoke <operation> --params-file <file>` with a JSON
object containing the operation's parameters. If a session is refused before it gets
a fire ID, keep the refusal and any minted run ID so the owner can reconcile it.

To see the latest recorded stage in PowerShell, save `{"fire_id":"<your fire ID>"}`
as `fire.json` and run this from the submitting repository:

```powershell
$fire = (coordinator-invoke workflow.fire_status --params-file fire.json | ConvertFrom-Json).result
$fire | Select-Object state, outcome, exit_code, landing
if ($fire.journal_path) {
    Get-Content -LiteralPath $fire.journal_path | ForEach-Object { $_ | ConvertFrom-Json } |
        Where-Object { $_.type -eq 'event' -and $_.phase } |
        Select-Object -Last 1 at, event, phase, label
}
```

## Customization

- **Name your reviewers (optional).** Role labels are the default; bind chosen names in `/coordinator:install` Phase 6 or edit them in the plugin files.
- **Create your own domain reviewer.** Copy a bundled domain reviewer (`agents/senior-front-end.md`, `agents/staff-ux.md`, `agents/staff-data-sci.md`) as a starting point.
- **Per-project configuration.** Set `project_type` in repo-root `coordinator.local.md` to choose which domain reviewers activate. There is one `coordinator` plugin, with front-end, data-science and research capabilities bundled in.

**Companion plugin:** [Context7](https://github.com/upstash/context7) for external library documentation. Optional; features degrade gracefully without it.

## A measured comparison

On 27 November 2026 we ran one sealed programming task at each of six sizes, from a small edit (XS) through a 32-file change (XXL), with two arms on the same task:

- **Coordinator.** A headless Grok engineering manager, launched through Klabauter.
- **Vanilla.** The same Grok binary, model and reasoning effort, with no engineering-manager wrapper.

Both arms were `grok-4.7` at reasoning effort `xhigh`. The task and its behavior check were fixed before either arm started. A size counts only when the pre-registered behavior check is not worse than vanilla, whole-session API-equivalent cost is at most vanilla's (outer session and any worker included), and coordinator elapsed time is at most 2 times vanilla's. A missing dollar total, an unknown charge or a shared response stays unscored.

Both arms passed the behavior check on all six sizes, so quality is a tie. The coordinator arm cost less on every size, and every time ratio is inside the bound.

| Size | Coordinator | Vanilla | Coordinator time | Vanilla time | Time ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| XS | $0.590264 | $0.640192 | 181.008s | 217.971s | 0.83 |
| S | $0.61154 | $0.82302 | 196.428s | 241.374s | 0.81 |
| M | $0.176646 | $0.598364 | 52.783s | 88.589s | 0.60 |
| L | $0.215672 | $0.897024 | 76.746s | 278.005s | 0.28 |
| XL | $0.456016 | $1.475344 | 145.387s | 415.812s | 0.35 |
| XXL | $0.240216 | $0.731008 | 170.689s | 239.097s | 0.71 |

Dollars are API-equivalent, not an invoice, at the xAI standard text rate for `grok-4.7` checked 2026-11-26 ($2 per million input tokens, $0.50 per million cached input tokens, $6 per million output tokens, doubling above 200,000 input tokens per request). This is one task per size, not a sample. Runs that lacked a complete charge, or that missed the check, the cost bound or the time bound, are excluded. The lab record is kept outside this repository. More of the evidence behind the design is in [`docs/evidence.md`](docs/evidence.md).

## Troubleshooting

- **Plugins not loading.** Check `enabledPlugins` in `~/.claude/settings.json` is `true`, check `~/.claude/plugins/installed_plugins.json` has an entry with the right `installPath`, and restart Claude Code. `/coordinator:install` manages these files.
- **`machine-local` exits 127 with `resolver not installed`.** Expected before `/coordinator:install` has run. Run it, restart, and confirm `machine-local` resolves before installing the engine.
- **Engine operations failing, or `/coordinator:setup` reporting the chain unsatisfied.** The engine is a separate install; follow [`agent-klabauter`](https://github.com/dbc-oduffy/agent-klabauter)'s `INSTALL.md`, not `pip install .`. On Windows, confirm `python3` is a real Python and not the Store stub.
- **Plugin cache not syncing.** Re-run `claude plugin install coordinator@agent-coordinator` for a newer published version. Contributors editing plugin source: [CONTRIBUTING.md](CONTRIBUTING.md).

## Where to go next

[INSTALL.md](INSTALL.md) to install, [docs/safety.md](docs/safety.md) to audit, [docs/wiki/](docs/wiki/) for the curated doctrine pages, [AGENTS.md](AGENTS.md) for agents, and [agent-klabauter](https://github.com/dbc-oduffy/agent-klabauter) for the engine.

---

[Dónal O'Duffy](https://github.com/dbc-oduffy) & Claude
