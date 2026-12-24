# Changelog

All notable changes to agent-coordinator are documented here.

## [0.2.0] — 2026-12-24

- Needs agent-klabauter at 4ebd9c7f47fe or later; an older engine is below this plugin's floor.
- An EM does quick work it is sure of by hand and uses the engine for anything else. On Agy the engine is the default for small work too. The "use the engine" reminder comes at every tenth code edit in a row; prose edits and reads never count.
- An EM working alone searches the docs for a file, flag or command name before changing it, and the planner waits for the prior-art check and reads it first.
- Most ordinary tool calls go to the engine's hook dispatcher and start no Python.
- A Group EM may run on any supported engine. Agy, Grok, Vibe and Muse show one warning at entry.
- Setup asks for one parent folder and sets the scratch, build and durable folders under it. Sessions are told which folder a new file belongs in, and that scratch folders can vanish at any time.
- The general-work folder is created only on request; installs and updates never clone it.
- State folders are filed by month, and prompts write and read there.
- `/distill` runs on any repo not on your refused list, leaves out documents by sender, word or path, opens only files inside the repo, and deletes distilled documents by default on every system.
- The advisory hooks for agent routing, brief method and Group EM cap grants no longer have plugin rows; the engine still answers them.
- `/uhura` phone mode routes a phone conversation to and from the sessions on a box.
- `/merging-to-main` checks that the merged commit rolled out, where the repo declares a check.
- Atlas refresh updates pages from the commit the atlas was last mapped at.
- Session start says when `hook-run` is missing, off PATH, or hangs. Before, sessions started over ssh, cron or a service skipped their guards without a word.
- A push that fails during a turn is announced at the next prompt; Stop used to use up the alarm unseen.
- `/group-em`, and a session started in the Group EM home, take the role on a published install.
- A message that cannot reach another vendor's session on the same machine goes over Unimatrix instead of back to SendMessage.
- The cloud environment page fetches the setup script from agent-klabauter. Existing cloud environments that still fetch it from the engine's old repo name need their setup script edited by hand.

## [0.1.21] — 2026-12-23

- The repo research brief command takes the chunk inventory backups and prints the worker's assigned chunks and exact paths; if a backup fails it prints no brief. The scout gate checks each chunk a worker wrote against the backup taken by the brief that owns it. The scout and stub prompts forbid apply_patch `*** Add File` over an existing inventory.
- The repo research evidence check takes the chunk inventory backup before any scout starts, so a scout that writes an inventory before running its brief no longer destroys the original.

## [0.1.20] — 2026-12-22

- The repo research first scout gate and regate run in any shell: the gate is one interpreter command, `research-rules-gate.py scout-gate`, with no bash or other POSIX tool required. A chunk whose inventory no scout in this fire wrote or named is rescouted instead of halting the run. Repo and notebooklm stage prompts no longer name Bash for a single interpreter command.

## [0.1.19] — 2026-12-22

- The repo research scout, rescout and stub prompts state how to rewrite an existing chunk inventory in place, and forbid deleting, moving or renaming any inventory or `.prev` copy, including apply_patch `*** Delete File` followed by `*** Add File`. The stub prompt also takes a byte-exact `.prev` copy of a short inventory before overwriting it.

## [0.1.18] — 2026-12-22

- The repo research pipeline's first scout gate halts the run, before any rescout, when a scout broke a rules check or the gate itself failed. Chunks whose inventory is missing or short on disk, or short on the overlay's required tool calls, are rescouted and re-checked at tool-gate. A chunk no scout ever wrote is reported missing, not unbound. The gate's output keeps the check's stdout, checks and remedy.

## [0.1.17] — 2026-12-22

- The research scout gate fails any inventory `.prev` it cannot prove byte-exact (a witnessed byte copy, or a byte-for-byte compare against witnessed bytes), for current-fire and carried writers alike, and names the chunk, writer and reason. An inventory with no entries is held to the same proof.

## [0.1.16] — 2026-12-22

- Research scouts back up an inventory with a shell byte copy, check its size, and never delete or move an inventory.
- The research scout gate fails a `.prev` copy that is not byte-exact (when the transcript or a scout proof shows the original), and an inventory a scout deleted or moved.
- The research scout gate judges every inventory writer on its own: each needs a byte-exact `.prev` of what it overwrites, and a later writer's copy does not clear an earlier loss.
- An earlier fire's scout proof is carried only if every writer of that chunk in that fire made a byte-exact `.prev` and none deleted or moved the inventory; otherwise the chunk is re-scouted.

## [0.1.15] — 2026-12-22

- Every research and staff-session stage runs from the plugin root baked into its prompt at emit, and agents no longer resolve one at startup.
- The research scout gate fails an inventory overwritten without a prior `.prev` copy.

## [0.1.14] — 2026-12-22

- Research workers run the gate baked into their prompt at emit, never one they resolve at run time.
- A Codex session start refreshes a stale plugin-root breadcrumb, written with LF on every OS.

## [0.1.13] — 2026-12-22

- The research gate refuses a sole stale re-emit fire and reuses an earlier fire's scout only on a matching content proof.
- Every statement of the cross-repo commit rule names the general-work and Group EM exemption.

## [0.1.12] — 2026-12-21

- 43 more wiki pages ship, and shipped text no longer links to wiki pages that do not.
- Workers are no longer told to run `baseline-export`, which refuses every commit.

## [0.1.11] — 2026-12-21

- The resident HTTP hook forwarder is retired.
- A general-work EM and a Group EM may commit in any local checkout. Publishing limits stay.
- A peer message is sent directly, not submitted as an engine ask.
- Hold an engine run with `run.hold`.
- `completion-receipt` 1.2.0 and `plan-tasks` 3.28.0 add optional fields.

## [0.1.10] — 2026-12-19

- Bulk CPU work (python scripts and modules, pytest, ruff, mypy, tsc, jest, npm/cargo test and build) launched through Bash or PowerShell runs at lowered priority (`nice -n 10`, or BelowNormal on PowerShell); Unreal builds and compilers stay at Normal.
- Fewer hook processes per tool call: the PreToolUse matcher covers only tools that have a handler.
- The web research pipeline sizes its specialist fan-out from the topics the scope stage returns.
- Agents declare the MCP servers they use.
- The engine-ask stub says to check the ask spool before resubmitting when its hook gave no output.

## [0.1.9] — 2026-12-18

- `/spinoff` starts from a PM's request in prose; the skill no longer refuses a model-invoked call (its PM-authorization gate still applies).
- `brainstorming` and `shape` descriptions route fresh work through the one sizing front door instead of saying "Size first".
- `execute-plan` restores its dispatch-authorization limits, the exit-criterion verdict-refusal clause, and the wiring status names.
- Installer: the published package keeps the `lib/install/coordinator_install.py` inject in both percolate-store copies (#4).

## [0.1.8] — 2026-12-18

- Grok install guide: replace a legacy registration with a `git archive` export of the clone; a GitHub `grok plugin install` is a git clone whose installed copy keeps `.git` (#4).
- Grok and agy guides name the one authoritative `coordinator_install.py` (the engine copy) and say that absent `~/.grok/skills` seeds are the expected result, since skills come from the plugin (#4).

## [0.1.7] — 2026-12-11

- EM sessions get an engine-first pre-submit nudge on every prompt and on probe tools (Read, Grep, Bash, Workflow), and unattended job mode reaches the engine.
- Hook events run through one in-process dispatcher per event (`hook-dispatch.py` and `dispatch-manifest.json`), and agent/skill frontmatter descriptions are trimmed to reduce every-session context load.
- Completed the `agent-coordinator` and `~/.agent-coordinator-settings` naming cutover, and admitted UE 5.8 reference corpus evidence for UE 5.6.x plans.

## [0.1.6] — 2026-12-08

- Codex discovers handoff and workstream completion alongside pickup and sizing. macOS setup checks that the Python interpreter it will use meets the 3.11 minimum.

## [0.1.5] — 2026-12-05

- **Status line & peer parity:** unified `<settings-home>/bin/statusline` across Claude, Codex, Grok, Agy, and Vibe with pre-compaction context-gauge percentage, shared `bin/lib` mirror sync, and top-level conversation filtering so subagents never enroll as Unimatrix peers.
- **Codex & Agy host workflows:** omitting `session_id`/`caller`/`backend` in Agy `em-submit.json` for automatic engine resolution, Codex skill/pickup catalog verification, host-scoped `--uninstall --hosts <host>` documentation, and post-compaction agent-listing bloat reduction.

## [0.1.4] — 2026-12-04

- **Antigravity (`agy`) & multi-OS parity:** lazy MCP schema loading (`<appDataDir>/mcp/<server>/<tool>.json` + `call_mcp_tool`), `$ANTIGRAVITY_CONVERSATION_ID` / `$COORDINATOR_SESSION_ID` identity routing, `ConversationService` status and workflow inspection, Gemini 4 model-tier guards, Windows `pwsh` `--params-file` and background-task guidance, `--host agy` integration checks, and updated `install/agy.md` + `project-rag` stdio reconnect-shim instructions.
- **Schemas & roles:** re-vendored `plan-tasks` 3.27.0 (`scratch_outputs`, `artifact_outputs`, `box_requires`), dedicated `lean-*` research roles, and six-family parity acceptance coverage.

## [0.1.3] — 2026-12-02

- **Grok:** a session start delivers the EM payload. A hand edit past the small-change lane still gets the engine reminder.
- **Group EM:** a slot's CPU, RAM and VRAM are the requesting EM's declared budgets, with modest headroom inside each figure. Install updates an unedited home; a hand edit stays until `group-em-home ensure --refresh`.

## [0.1.2] — 2026-12-02

- **Loops:** a `/loop` defaults to 120 minutes between wakes and is refused under 90.
- **Workflows:** each workflow agent runs on the model its agent type declares, in inline and file-based scripts alike.
- **Skills:** the skill text loaded into every session is cut to fit the fleet size budget. After a compaction, a session is told which skills changed on disk since it loaded them.
- **Messaging:** a bare `-<name>` address in SendMessage is resolved over Unimatrix. The Group EM no longer passes messages between EMs.
- **Research:** a research run checks the domain's declared corpus before searching the web. Results stay in a working area until promoted into a corpus.
- **Halts:** the EM diagnoses and clears a halt itself. A halt is no longer escalated to the PM because of how many times or how long it has halted.

## [0.1.1] — 2026-12-01

- **Unreal detection:** a repo is Unreal when its root `coordinator.local.md` declares it, or when it declares nothing and holds a `.uproject` at its root. `.claude/coordinator.local.md` is no longer read for a declaration. The Unreal launch notices and the project-rag tier follow that rule, never the box's installs.
- **Agents:** subagents and non-Claude stages start with the least context and tools they need.
- **Repo setup:** seeds the absolute-path lint gate.
- **Decision records:** a record needs the PM's quoted words.
- **Install:** asks for the user's name only when it is unclear.

## [0.1.0] — 2026-11-30

- **First release:** install as `coordinator@agent-coordinator`. Ships with agent-klabauter 0.1.0; each engine floor is a (repo, version) pair.
- **Guards:** the doctrine-edit guard is on by default. Agent edits to the instruction files a session always loads need approval. Which instruction file names are covered depends on the installed agent-klabauter engine. To turn it off: `machine-local set coordinator.feature.doctrine_edit_gate off`.
- **Families:** Muse is a model family for workflow stages.
- **Tests:** pytest runs without `-n` use parallel workers by default.
