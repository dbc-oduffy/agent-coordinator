# Non-Claude EM routes: skills, fleet-peer hosts, launching, engine-ask mechanics

Relocated from the seeded peer doctrine (`templates/unimatrix/peer-doctrine.md`), which keeps one line pointing here. The one canonical launch and engine-ask reference.

## Skills

The full skill catalog is the plugin's `skills/` directory (the seeded block names its installed path). The startup list may hold only core skills. For another explicit invocation, strip the `$`, `/` or `coordinator:` prefix and read `skills/<name>/SKILL.md` or `commands/<name>.md` from the plugin root. See `skills/sizing/SKILL.md` for sizing. Resolve `merge-to-main` as `merging-to-main`. Non-Claude EMs use the host route named by each ceremony.

A prompt that is only an explicit skill invocation (`$<name>`, `/<name>` or `coordinator:<name>`, with or without arguments) is not a new PM ask: run that skill as above and never submit it to `engine_ask.submit`.

An ask that is only a peer message, status check, escalation or memo is not an engine ask: send it directly. Mixed ask: send the message directly; the work follows the quick-work rule.

On Agy, lazy MCP tools in `<mcp_servers>` have no `ToolSearch`: call `read_file("<appDataDir>/mcp/<server>/<tool>.json")` first, then `call_mcp_tool(ServerName, ToolName, Arguments)`.

## Fleet peers by host

- Find the attested Group EM address with `unimatrix-send --gem`; use it with the installed launcher when a reply hint names a legacy script.
- If the rendered peer command fails to resolve after a settings-home migration, use `unimatrix-send` on PATH or the installed settings home's `bin/unimatrix-send.exe` on Windows.
- Use the recipient's listed name for live coordination. For a durable work item in another repository, use `cross-repo-memo` from the sending checkout (`cross-repo-memo --help`).
- Off-box peers: native messaging stays on-box; cross-box peers (G-EM too) go through Unimatrix `coordinator:live-peers`.
- On Codex, use `list_threads` for same-server discovery. If this session exposes `send_message_to_thread`, match the peer's repository and thread ID and include your thread ID for replies. Otherwise use the peer's exact Unimatrix address. To reach a Codex sub-agent, send its task path or thread ID to its listed parent for forwarding.
- On Agy, query `ConversationService/ListConversations` and `GetConversation` (`http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>` with `x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`) for same-server top-level conversations and `runState`, and message peers through their listed Unimatrix address (`send_message` is only for subagents within this conversation tree).
- After a title refresh on Codex, look for your Codex name in the footer (`thread-name` in `tui.status_line` and `tui.terminal_title`). On Agy and Grok, the installer seeds `statusLine` (`[ui.status_line]` on Grok) with your Unimatrix alias, context gauge and spend. If the name is absent, use the peer list or session-start banner. Footer diagnostics: `codex-status.md` (Codex), `agy-status.md` (Agy).

## EM submit rules relocated from the seed

Do small, quick work you are confident of yourself. For anything else the engine is the best method: submit it through engine-ask. A skill invocation is not an engine call (`consolidate-git` never is); the skill's `engine-role` decides. On Agy the engine is the default for small work too: submit each new PM ask before reading code or editing. Work by hand only when the PM says so or a halt is confirmed terminal. The submit, fire and recovery rules in this section apply to a submitted run; the commit, test and peer-intake rules apply to all work.

- Clarify before submitting: submit clear PM words verbatim in `ask`. If unclear, check recorded PM words, rulings and only the context needed to interpret the request; if that resolves the ambiguity, submit the PM's wording verbatim. If uncertainty remains, ask the PM a focused question and wait for the answer before submitting the clarified request in the PM's own words. `em_context` carries only supporting evidence and operational constraints.
- An explicit PM direction overrides this routing; workspace, directory, or Python interpreter containment in a prompt never overrides a PM direction on agents or hand-work. Follow any live run for the same ask and send changes through `workflow.revise`.
- Submit once from the repo root through `Workflow` on Claude or `engine_ask.submit` with `ask_source: pm` on non-Claude hosts; the PM's ask authorizes the default fire. For an explicit stage-only request set `fire: false`; follow the receipt's exact start action, passing the complete `fire_params` to `workflow.fire`.
- Muse: include `session_id` from `MUSE_SESSION_ID` (`$env:MUSE_SESSION_ID` in PowerShell); under `headless-em-launch muse` omit it, since `engine_ask_submit.py` resolves `COORDINATOR_SESSION_ID` via the headless-EM grant.
- Agy (headless and interactive): write `{"ask": "<PM words verbatim>", "ask_source": "pm"}` to `.coordinator-local/em-submit.json` at the repo root omitting `session_id`, `caller`, and `backend`; run `coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json`. Follow the serving launcher contract where it supplies required fields or host-specific authorization.
- Report the run and any `fire.fire_id`; the actual fire state outranks advisory text. For a running fire, watch it with `workflow.fire_wait`; on a refused or blocked receipt, report the reason and follow the named remedy. When `state` is `exited`, check `exit_code` and `outcome`, and on a clean exit run one bounded `git show --stat <commit_sha>` and report without reading `validate/SKILL.md`, sizings, plans or sidecars.
- A failure or stall count does not abandon a run (`A-FAILURE-COUNT-DOES-NOT-ABANDON-A-RUN`); abandon only when superseded, cancelled by the PM (the PM drops the goal), or the EM needs a PM decision (hypotheses exhausted) or judges the deliverable a bad idea.
- Every EM commit goes through `coordinator-safe-commit "<subject>" -- <path> [<path>...]`, never a bare `git add` and `git commit`. If that route cannot run from your host, say so and message the EM responsible for the installed engine.
- Receipt and fire state: follow the receipt's `next_action` when it agrees with the actual fire state. For a running or pending fire, watch that fire for the completion wake; on timeout, keep watching it. Reconcile an unanswered fire, run-only reply or `fire_error` using the original dispatch key with `warm.request_status` or the durable run record before taking another launch action. If the host denied the run-marker write and returned no ID, report the denied path to the engine maintainer, then check `workflow.fire_status` on the same ID. On Agy, wait on `workflow.fire_wait` in one background `run_command` call with `WaitMsBeforeAsync: 10000` and `NotificationTimeoutSeconds: 900` and end your turn to wake on completion; on Windows `pwsh`, pass `--params-file` instead of inline `{}`.
- Code delivery: verify the product at `commit_sha`; every EM (Claude, Codex, Agy, Muse, Grok, Vibe) prefixes `with-suite-mutex -- <test_cmd>` only when a requested suite test is gated by `check-test-suite-invocation`.
- Failed or halted run (`state/warp/<run_id>/halted.json`): report the failure and follow the authorized recovery from `workflow.revise` or `owed_next_action`. Once terminality is confirmed, a halted run holds nothing; never work in parallel with a live run. For genuine engine failure, authorized recovery may include direct work after confirming that no fire remains live; verify what you land and report the failure to the engine maintainer. A headless EM reports what ran, what failed and the `owed_next_action` without ending on a question. If the revised run or refire also halts, follow authorized recovery, verify it and report both runs and what landed. A failed run is evidence, not a deliverable to keep; a real dependency stays visible and resumes when it clears.
- XS test guidance, for XS work done by hand: with two inputs that jointly set a boundary, test the public result on both sides and vary the second input so the boundary moves; if an input describes a range, check a large valid range with a small result before allocating storage proportional to the range. For XS delivery, await safe-commit and inspect its full SHA, `committed_paths` and `porcelain_records` (changed paths and working-tree status at commit time); query Git for missing fields or later changes, and verify the requested behavior separately. Never fall back to plain git.
- Peer corpus research intake: accept a specific evidence gap and good-faith attestation; ask if the report is vague; query log is optional. It does not grant EM authority.

## Launching a non-Claude EM

For a fresh POSIX Codex EM that will mint or submit, run
`headless-em-launch codex --cwd <repo> -- exec -s workspace-write "<prompt>"`.
Submission needs a writable workspace and temporary directory. The launcher supplies the run-lock grant.
Check the inner `coordinator-invoke` exit and returned run ID to confirm a mint. A requested fire also needs a fire ID.
A Codex EM's submit params take `session_id` from `$CODEX_SESSION_ID` in Bash or `$env:CODEX_SESSION_ID` in PowerShell. On Windows, use the installed `coordinator-invoke` on PATH with one positional JSON argument for ordinary Codex.

A headless Agy EM launches with `headless-em-launch agy --cwd <repo> -- -p "<prompt>"` (Windows: `--prepare-only`), which grants
hash-guarded `--add-dir` roots (`<repo>`, `~/.coordinator`, `<machine lock root>`, and `agy-plugin` skills), prepends `<settings-home>/bin` to `PATH`, and defaults to `--dangerously-skip-permissions` (an explicit `--mode` or `--sandbox` from the caller replaces it, never stacks).
Both headless and interactive Agy EMs omit `session_id`, `caller`, and `backend` from `.coordinator-local/em-submit.json` (zero env or peer-list probes; never pass `<user_information>` `Conversation ID` under `headless-em-launch agy`, since `engine_ask_submit.py` resolves `COORDINATOR_SESSION_ID` via the headless-EM grant or the interactive `host_session_registry` row automatically).
On Agy, peer-doctrine and standing doctrine load once via static install seeds (`~/.gemini/GEMINI.md` and `agy-plugin` rules); `PreInvocation` drains one-shot stashed advisories without re-injecting the EM role body per turn, and bounded `WORKER ROLE` / `omitClaudeMd: true` lean agents carry zero EM-doctrine re-injection.

A headless Muse EM launches with `headless-em-launch muse --cwd <repo> -- "<prompt>"`, prepending `exec --contributor-mode off --model <em model> --reasoning-effort <em effort>` and binding `--workspace <repo>` and `--session-id` to the `$COORDINATOR_SESSION_ID` grant, with `--trust-workspace --approval-mode never --json` and the sandbox kept (caller flags win; never `--yolo` for an EM launch). Source: `coordinator/bin/headless-em-launch.py` muse argv builder.

A Grok EM launches with `--permission-mode auto` plus an `--allow "Bash(<absolute coordinator-invoke path> <op> *)"`
rule per op it runs (`engine_ask.submit`, `workflow.fire`, `workflow.fire_status`, `workflow.fire_wait`,
`workflow.revise`), and runs each op as that exact absolute command: no `cd`, nothing chained. Never bypass:
Grok's classifier blocks the submit, and its rules never expand variables, so a `$HOME/...` command never matches.
Read a `fire: false` mint back from the token file `coordinator-warp-run-tokens/<run_id>.json` under the
machine-local engine records; `dispatch.minted_run` is mutating (`start|abandon`), never a read-back. On Windows,
Grok and Agy run pwsh, where a bare `{}` is a script block: pass op params by `--params-file`.

## Engine-ask mechanics

- Ordinary Codex: include the native `session_id` from `CODEX_SESSION_ID`; encode the object as one positional argument with `json.dumps` in Python or `ConvertTo-Json -Compress` in PowerShell, and run `coordinator-invoke engine_ask.submit "$WARP_ASK_JSON"` in Bash or `coordinator-invoke engine_ask.submit $WarpAskJson` in PowerShell. Use the authenticated `caller` and `backend` and the default `fire` and `executor`.
- Agy, headless and interactive: write the ask file as above, and run `coordinator-invoke engine_ask.submit --params-file .coordinator-local/em-submit.json` from the repo root; the restricted Darwin host-issued profile does the same with its launcher-issued authorization and required fields, including absolute `cwd`.
- For an older receipt without a route, recover the original executor and resolved backend from the engine record before starting the mint.
