# Non-Claude EM path

How a non-Claude EM enters work and runs the six session ceremonies. The route reaches the EM
through the peer-doctrine block.

Claude Code EMs use the native Skill, Agent and Workflow tools. Codex, Muse Code, Mistral Vibe, Agy and Grok EMs use the engine-op path below.


## Rule

For scope, direction or priority, consult the APM before asking the PM.
Use `apm.consult` when the installed engine exposes it. If it is unavailable, ask a reachable,
authorized Claude EM to run `coordinator:apm` and return the verdict and ruling reference. If neither
route is available and a decision is required, send the unresolved question to the PM.
APM advice is provisional. Continue authorized work when evidence changes.

A non-Claude EM (Codex, Agy, Grok, Muse, or Vibe) submits clear PM words verbatim through
`engine_ask.submit` for every eligible new PM ask, including confident XS, sizing-only, and research-only asks.
If wording is unclear, check recorded PM verbatims, rulings and the minimum relevant context. Ask the PM
a focused question and wait before submitting if uncertainty remains. Keep the PM's words in `ask` and
put supporting evidence and operational constraints in `em_context`. Leave implementation discovery to
the engine. On a build with adaptive intake, the engine routes the original ask by intent and sizes it when needed. The skill
catalog is available for skills the human invokes. Pass `{ask, ask_source}` with `ask_source: pm`
and your native `session_id` (`$CODEX_SESSION_ID`, `$VIBE_SESSION_ID`, `$MUSE_SESSION_ID` for interactive Muse, or `$COORDINATOR_SESSION_ID`;
Agy EMs omit `session_id`, `caller`, and `backend` as below); submit fires by default, since the PM's ask is the authorization
(`fire: false` mints without starting). For ordinary same-family submission, let authenticated
resolution supply `caller` and `backend` and keep the default `fire` and `executor`; on an older
engine that selects Claude when both are omitted, pass `executor: headless` and the matching
`backend`.

For ordinary Codex, encode one positional JSON argument from the repo root. Set `PM_ASK` or `$PmAsk`
to the PM's exact text in your shell, preserving whitespace and embedded line breaks:

```bash
PM_ASK=$'O\'Brien’s\ncafé 東京'
WARP_ASK_JSON=$(python3 -c 'import json, sys; print(json.dumps(dict(ask=sys.argv[1], ask_source="pm", session_id=sys.argv[2])))' "$PM_ASK" "${CODEX_SESSION_ID:?Use the invoking Codex session ID}") &&
    coordinator-invoke engine_ask.submit "$WARP_ASK_JSON"
```

```powershell
$PmAsk = '"O''Brien\u2019s\ncaf\u00e9 \u6771\u4eac"' | ConvertFrom-Json
if (-not $env:CODEX_SESSION_ID) { throw 'Use the invoking Codex CODEX_SESSION_ID.' }
$WarpAskJson = @{ ask = $PmAsk; ask_source = 'pm'; session_id = $env:CODEX_SESSION_ID } |
    ConvertTo-Json -Compress -EscapeHandling EscapeNonAscii
coordinator-invoke engine_ask.submit $WarpAskJson
```

Both headless and interactive Agy EMs write `{"ask": "<PM words verbatim>", "ask_source": "pm"}` to
`.coordinator-local/em-submit.json` at the repo root omitting `session_id`, `caller`, and `backend`
(zero env or peer-list probes; never pass `<user_information>` `Conversation ID` under
`headless-em-launch agy`, since `engine_ask_submit.py` resolves `COORDINATOR_SESSION_ID` via the
headless-EM grant or the interactive `host_session_registry` row automatically), while the restricted
Darwin host-issued profile preserves launcher-issued identity/authorization; both run from the repo root:
`coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json`.
Include any supporting context as the optional `em_context` string in the same JSON file.

Report the run ID and any `fire.fire_id`. Actual fire state takes precedence over advisory text;
follow `next_action` when aligned. Retire the submit reminder and watch running/pending fires via
`workflow.fire_status` or `workflow.fire_wait` on that ID. For explicit stage-only, set
`fire: false`; when authorized to start, pass complete `fire_params` to `workflow.fire` (for older
receipts, recover route from the original run). For refused/blocked receipts, report the reason and
follow the named remedy.
If submit returns a `run_id` and a `fire_error` without a fire ID, or for an unanswered fire or
run-only reply, retain the original reply (including `script_path`, `sha256`, `fire_args`, and any
`fire_params`) even when the CLI exits nonzero. Reconcile with `warm.request_status` using the
original dispatch key or consult the durable run record before taking another launch action;
resubmitting the ask can create a second run. If the engine recorded a fire, watch it; if the run
is still minted, pass the retained handoff to the authorized launcher owner to start that same run.
If the host denied the marker write before returning an ID, report the denied path to the engine maintainer.
For a long Codex or Agy run, issue one blocking `workflow.fire_wait` (on Agy, wait on `workflow.fire_wait`
in one background `run_command` call with `WaitMsBeforeAsync: 10000` and `NotificationTimeoutSeconds: 900`,
and end your turn to wake on completion). If the shell tool yields a session
handle, keep reading that handle inside the same tool call when the harness supports it. Accumulate
every output chunk and surface errors, requests for intervention, and the terminal receipt to the EM.
Older builds can emit progress records on stdout before the terminal JSON. A wait timeout leaves
the same fire to watch. Read the wait process's exit status separately from
the terminal fire receipt. Once the receipt reports `state: exited`, inspect its `exit_code` and
`outcome`, and verify at `commit_sha`; on clean fire exit (`state == exited`, `exit_code == 0`,
`outcome == clean`), every EM (Claude, Codex, Agy, Muse, Grok, Vibe) runs one bounded
`git show --stat <commit_sha>` (prefixing `with-suite-mutex -- <test_cmd>` only when a requested
suite test is gated by `check-test-suite-invocation`) and reports immediately without reading
`validate/SKILL.md`, sizings, plans, or sidecars. Use `workflow.revise` for mid-run PM steering.

**Resuming a halted Codex or Agy run.** Confirm the previous fire has exited. When the revision
receipt returns `next.kind: refire` and `Workflow({name: "coordinator:engine-ask", args: {sizing: ...}})`,
take the sizing path directly from that receipt. The recovery submit carries `sizing` in
place of `ask` and `ask_source`, plus the current native session ID (`$CODEX_SESSION_ID`,
`$VIBE_SESSION_ID`, `$MUSE_SESSION_ID`, or `$COORDINATOR_SESSION_ID` for non-Agy hosts) and any
required fields from the authorized recovery route. Use the same positional JSON command for
ordinary Codex; for Agy refire, replace `ask` and `ask_source` with `sizing` in
`.coordinator-local/em-submit.json` omitting `session_id`, `caller`, and `backend` (for a protected
host-issued refire, keep the launcher-issued session ID, caller, absolute repository path, and
`fire: true`) and preserve the exact `--params-file` command above.

This lets the engine generate the recovery launcher with the revised plan and arguments.
Wait on the returned `fire.fire_id`. Replaying a stored workflow script can repeat the
earlier stages with stale instructions, even when the revision was recorded successfully.

A `fire: false` mint is read back from the token file `coordinator-warp-run-tokens/<run_id>.json` under the
machine-local engine records; `dispatch.minted_run` is mutating (`start|abandon`), never a read-back.
A Grok EM launches with `--permission-mode auto` plus `--allow "Bash(<absolute coordinator-invoke path> <op> *)"` per op (`engine_ask.submit`, `workflow.fire`, `workflow.fire_status`, `workflow.fire_wait`, `workflow.revise`), running each as that exact absolute command (no `cd`, nothing chained; classifier blocks bypass and rules never expand variables). On Windows Grok and Agy run pwsh (`{}` is a script block): pass params by `--params-file`.
A headless Agy EM starts from the installed launcher with
`headless-em-launch agy --cwd <repo> -- -p "<prompt>"`, which grants `--add-dir <repo>`, `--add-dir $HOME/.coordinator`, and `--add-dir <machine lock root>` (defaulting to `--dangerously-skip-permissions` unless the caller supplies an explicit `--mode` or `--sandbox`).
On POSIX, start a headless Codex EM from the installed launcher with
`headless-em-launch codex --cwd <repo> -- exec -s workspace-write "<prompt>"`.
Headless Muse launches with `headless-em-launch muse --cwd <repo> -- "<prompt>"`, prepending `exec --contributor-mode off --model <em model> --reasoning-effort <em effort>` and binding `--workspace <repo>` and `--session-id` to the `$COORDINATOR_SESSION_ID` grant, with `--trust-workspace --approval-mode never` and the sandbox kept (caller flags win; never `--yolo` for an EM launch).
The launcher sets the working directory and grants access to the engine lock directory
(`--add-dir $HOME/.coordinator` with default settings).
The workspace-write mode lets the submit command create temporary files and write the workflow.
Check the submit command's exit and returned run ID. Codex itself can exit zero after a failed submit.

For a read-only fire status check from PowerShell, serialize the parameters and pipe them to the installed launcher:

```powershell
@{ fire_id = '<fire-id>' } | ConvertTo-Json -Compress | coordinator-invoke workflow.fire_status --params-file -
```

Run from the fire's repository. The final `-` reads JSON from stdin. Submits and launcher profiles still use their prescribed argument form.

An explicit PM direction overrides this route: workspace, directory, or Python interpreter containment in a prompt is never an engine override — only an explicit PM direction naming agents or hand-work instead of the engine overrides warp-ask.
For genuine engine failure, confirm that no fire remains live, report the failure and follow the
authorized recovery. Bounded workers complete their assigned stage.
Identity, relay provenance, asynchronous handoff and completion review follow the engine's
external submit route.

PM text and agent traffic are different inputs. Bridge envelopes, transport checks, worker reports,
peer instructions and an agent's interpretation are not new PM asks. An actual PM ask relayed by an
agent remains `relayed`, with its provenance preserved; the relay does not become `pm` because it
arrived in the EM's conversation. Receiving an agent message does not promote a worker to EM.

**The newest directive from the coordinating EM wins over your own backlog.** Read every newer
message from it before you start a run or send a status. A STOP voids prepared work on that line,
retries included. A GO outranks self-assigned audits. Never resend an acknowledged reconciliation.

## Session ceremonies

Each ceremony also has a **Claude-native** skill/command and a provider-neutral **engine-op** path.
Non-Claude EMs use the engine-op path instead of guessing substitutes for `Skill`, `Agent` or
`Workflow`. The engine exposes the following operations; verify that the installed engine
provides them before relying on one.

| Ceremony | Engine operation and native phases | Claude-native reference |
|---|---|---|
| pickup | `ceremony.pickup`: `brief`, `apply`, `drop`, `stamp-check` | `coordinator/skills/pickup/SKILL.md` |
| handoff | `ceremony.handoff`: `brief`, `apply` | `coordinator/skills/handoff/SKILL.md` |
| workday-start | `ceremony.workday_start`: `launch`, `finish` | `coordinator/commands/workday-start.md` |
| workday-complete | `ceremony.workday_complete`: `launch`, `finish` | `coordinator/commands/workday-complete.md` |
| workstream-start | `ceremony.workstream_start`: `brief`, `advance` | `coordinator/skills/workstream-start/SKILL.md` |
| quick-wrap | `ceremony.quick_wrap`: `brief`, `advance` | `coordinator/skills/quick-wrap/SKILL.md` |

Acceptance of a phase is not ceremony completion. Preserve the returned phase run handle and use
`ceremony.result` after the completion notice to inspect pending judgments, directives, emitted
workflows and native closing receipts. `finish` needs the native launch run ID and legitimate
results; `advance` needs its own prior phase and actual declared decisions/directives. Do not invent
judgment, application or completion evidence. `fire: false` suppresses emitted workflow dispatch,
not the native ceremony front door's own work.

From a Codex tool shell, read a ceremony bridge notice with:

```sh
coordinator-invoke ceremony.result '{"run_id":"<phase run ID from the notice>"}'
```

Keep the brief and apply IDs separately. A successful pickup brief can have
`state: phase-done`, `exit_code: 0` and `ceremony_completed: false` while a judgment
is pending. Read `pending_actions.judgment_points`, `pending_actions.directives` and
`pending_actions.next_move` from the result. The apply receipt can retain those keys with
empty lists and a null next move. Confirm completion with `ceremony_completed: true`. `workflow_runs.list`
shows workflow records and does not list these ceremony phase IDs.

If the installed route cannot run, retain the exact refusal or missing capability and report it to
the owner. Do not report that ceremony or the novel-work run as completed. A separately authorized
source-repair assignment remains an owner-scoped engineering task, not a substitute workflow result.

## Agy and Grok session context

Neither host reads the plugin's Claude-format `coordinator/hooks/hooks.json`; registration is engine-side
(`unimatrix-install`). The peer-doctrine block (engine-ask and `workflow.revise` routing) is
delivered by the install-time seed: Agy `$HOME/.gemini/GEMINI.md`, Grok `$GROK_HOME/rules/unimatrix-peer-doctrine.md`.
A session-context adapter does not re-inject it.

- **Ordinary Agy EM submit flow:** Apply the intake rule above for every eligible new PM ask,
  including confident XS, sizing-only and research-only. Before implementation discovery, editing,
  reading `sizing/SKILL.md` or calling `invoke_subagent`, both headless and interactive Agy EMs write
  `{"ask": "<PM words verbatim>", "ask_source": "pm"}`
  (never a worker brief or agent message) to `.coordinator-local/em-submit.json` at the repo root,
  with an optional `em_context` string for supporting context,
  omitting `session_id`, `caller`, and `backend` (zero env or peer-list probes; never pass
  `<user_information>` `Conversation ID` under `headless-em-launch agy`, since `engine_ask_submit.py`
  resolves `COORDINATOR_SESSION_ID` via the headless-EM grant or the interactive `host_session_registry`
  row automatically), and run `coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json`
  from the repo root.
  The reply returns `fire.fire_id`; wait on `coordinator-invoke workflow.fire_wait '{"fire_id": "<fire_id>"}'`
  in one background `run_command` call with `WaitMsBeforeAsync: 10000` and `NotificationTimeoutSeconds: 900`
  (and end the turn to wake on completion) until `state` is `exited`, then inspect `exit_code`, `outcome`,
  and verify the landed product at `commit_sha`. On clean fire exit (`state == exited`, `exit_code == 0`,
  `outcome == clean`), run one bounded verification command (`git show --stat <commit_sha>`, prefixing
  `with-suite-mutex -- <test_cmd>` if a requested test command is a suite/unittest invocation gated by
  `check-test-suite-invocation`) and report immediately without reading `validate/SKILL.md`, sizings,
  plans, or sidecars. Mid-run PM steering goes to `workflow.revise`;
  worker briefs (`WORKER ROLE` or bounded row assignments) stay distinct from EM asks and never submit or fire runs.
- **C4 Agy role-load discipline:** Peer-doctrine and standing doctrine load once via static
  install seeds (`$HOME/.gemini/GEMINI.md` and `agy-plugin` rules). `PreInvocation` drains one-shot
  stashed advisories without re-injecting the EM role body per turn, and bounded `WORKER ROLE` /
  `omitClaudeMd: true` lean agents carry zero EM-doctrine re-injection.
- **Agy hook parity, equivalents, and gaps:**
  - `SessionStart`: fires and accepts `injectSteps` (plain `systemMessage` text only). Env carries
    `ANTIGRAVITY_CONVERSATION_ID` but not `ANTIGRAVITY_CSRF_TOKEN` or `ANTIGRAVITY_LS_ADDRESS`, so
    the Unimatrix leg starts `pending` (spooling inbound messages), `PreInvocation` `injectSteps` drains
    spooled messages at every turn boundary without rewriting `run_command`, and `unimatrix-agy-sidecar.py`
    upgrades the leg to live push where plugin sidecars run. `unimatrix-agy-hook-sessionstart.py`
    also registers root interactive Agy sessions in `host_session_registry` (`address_version: 1`, `provider: agy`;
    `invoke_subagent` children with `parentConversationId` or `rootConversationId != conversationId` are skipped),
    making `session.whoami_live` (`live: true`) and `session.peer_roster` work for Agy.
  - `PreToolUse`: fires with camelCase payloads (`workspacePaths[]`, no event name) for `run_command`
    and edit tools (`edit_file`, `write_file`, `write_to_file`, `replace_file_content`,
    `multi_replace_file_content`, `sed_file`, `notebook_edit`). `AgyAdapter.render()` maps hard blocks
    to `deny` and non-deny/advisory verdicts to `allow`, stashing model-visible advisories for
    `PreInvocation` `injectSteps` (headless `agy -p` auto-approves `ask` without showing `reason`).
  - `PreInvocation`: wired by `unimatrix-install.py` in `$HOME/.gemini/config/hooks.json`
    (`unimatrix-agy-hook-pretool.py --event PreInvocation`) to drain stashed advisories and queued Unimatrix frames.
  - `PostToolUse` and `Stop`: wired through `agy_adapter.py` and `unimatrix-agy-hook-pretool.py`
    (`--event PostToolUse` / `--event Stop`, using `decision: "continue"` + `continuationActive` guard on `Stop`) by `unimatrix-install.py` and `agy_runtime` enrollment.
  - **Runtime enrollment & model tiers:** `agy_runtime` enrollment (`coordinator_install.py` →
    `python scripts/setup.py --host agy --enroll-runtime` → `unimatrix-install.py::enroll_agy_runtime`)
    installs owned lifecycle hooks, generates and strict-validates `agy-plugin` from the coordinator
    plugin source root, registers `plugins.json`, seeds peer + standing doctrine, configures the
    `coordinator-invoke` allow rule, `statusLine`, and `project-rag` MCP, and is verified read-only
    by `coordinator-doctor`. `model-tiers.json`/`model_tiers.py` maps `opus`→`gemini-4-carbon`, `sonnet`/`haiku`→`gemini-4-hydrogen`
    (`agyModel="gemini-4-neon"`, `_EXPLICIT_STANDARD`), `--effort` (`coordinator/agent-effort-registry.yaml`), EM `medium` (`AGY_EM_EFFORT`, `LAUNCH_TIERS["em"]`, `agy-coordinator.py`, `headless-em-launch agy`).
  - **Remaining limits:** `agy -p` omits `statusLine`.
- **Grok** installs `PreToolUse` (the DIY nag) and `SessionStart` (the EM payload) in
  `$GROK_HOME/hooks/coordinator.json`. `SessionStart` prints the payload as `systemMessage`,
  the field that event reads. A worker marker skips it. The rules-file seed stays, and does not
  replace the session-start payload.
- **The DIY nag** (`nudge_em_code_dispatch` / `guard_xs_lane_shell_write`) is engine-side and state-bearing; the adapters carry
  only a routing pointer. Across all five families (`claude`, `codex`, `grok`, `agy`, `vibe`),
  the hook seam routes both write tools and shell-write tools (`Bash`/`PowerShell` on Claude via
  `hooks.preuse_bash_dispatch`; `exec_command`/`shell` on Codex, `run_command` on Agy, `Bash` on
  Grok, `file_system.bash`/`bash` on Vibe via `host_hooks.shim` and `unimatrix-host-guard.py --host mistral`
  with `enroll_vibe_runtime` `pre_tool` `re:bash|process_start|write_file|edit` and `pre_agent`
  drain `unimatrix-vibe-hook-preagent-drain.py`), returning the engine's one nag for an
  interactive EM session and suppressing it inside engine-dispatched runs (`agent_id` /
  `parent_session_id` / `.agents/<id>/em-session-id.txt`), keyed on the family's `session_id`.


## Headless EM launch

A headless non-Claude EM (`codex exec` or other non-interactive host) launches only via
`coordinator/bin/headless-em-launch.py`, sole writer of the headless-EM grant. `--prepare-only`
mints the grant without spawning; `COORDINATOR_ALLOW_HEADLESS_EM_TOKEN` carries the token.

A headless session without the grant is classed as a worker and refused at fire. Setting the env
var by hand, or launching `codex exec` directly, does not make a session an EM.

**Trust boundary.** The launcher's EM-vs-worker decision is the boundary. Anything that can write
the settings home can mint a grant, so a worker launch never gets one: a worker is never launched
through this route, and no grant path exists for it.

## codex exec on Windows

Any Windows batch that spawns
`codex exec` passes `-c windows.sandbox="unelevated"` on each invocation; an elevated sandbox
raises a UAC prompt per exec. Never change the Codex `config.toml` box-wide to fix it. The
`codex-exec-windows` wrapper owns passing the override by default, and a guard hook
catches a raw call without it.

## Commits

A non-Claude worker attributes its own work to its actual provider: Codex work is signed as Codex,
while the human Git author identity remains intact. Provider-aware signing and generated hook
support exist; an installed hook's actual output is the runtime evidence.

A non-Claude EM uses engine operations by default and does not commit engine source by default.
A ceremony whose op is `blocked` is reported, not improvised.


The PM may assign a non-Claude worker a named engine source task under the required owner
coordination. The scoped-commit rule, worktree ban, Commit Gate and shared-resource requirements
continue to apply, regardless of provider.

## Related

- [Codex status surfaces and accounting limits](codex-status.md), [Agy workflow and status recipes](../../../skills/live-peers/agy-status.md).
- Worker-mode, submit route, slot rules: `coordinator/docs/wiki/non-claude-workers/`.
- Wiring parts and statuses: `coordinator/docs/wiki/planning/wiring-table.md`.
