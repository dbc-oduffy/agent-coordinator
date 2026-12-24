---
name: live-peers
engine-role: none
description: "Find peers, routes and delivery receipts."
description-budget: 105
# description-budget: all words are pinned routing triggers (baselines/every-session-routing-triggers.json).
---

# Live peers

Produce one bounded snapshot of identities, reported work and messaging evidence. Discovery is
read-only; a request to see who is online does not request messages, registration or service repair.

## Read available sources once

- **Installed engine:** Pass absolute `repo_root` in JSON params to `coordinator-invoke session.peer_roster` (omit only for a box-wide local roster; `box` is ignored). `coordinator-invoke fleet.work_state` returns registered repos and held batons in one read. Keep source errors visible; an empty roster does not prove absence.
- **Unimatrix:** resolve `COORDINATOR_SETTINGS_HOME` (else `.agent-coordinator-settings` under `CLAUDE_HOME` or `$HOME`) for launcher and router log. Run `<settings-home>/bin/unimatrix-send --list` (PowerShell: `unimatrix-send.exe`), keeping exact route names (`ALIVE` = process evidence; `--gem` = attested Group EM).
- **Native harness:**
  - *Codex:* `list_threads` (bounded recent list; keep `active`/`idle` separate from `notLoaded`), using `read_thread` metadata only when `cwd` is omitted; ignore bodies.
  - *Claude:* native session/agent roster when available.
  - *Agy:* `ConversationService/ListConversations` + `GetConversation` (`http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>`, header `x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`) for top-level sessions (`state.runState`), joined with `unimatrix-send --list` (`PreInvocation` drains spooled messages; `invoke_subagent` children have `rootConversationId != conversationId`).
  - *Grok:* `unimatrix-send --list` (`grok-*` rows show `ready` or `queued-only`).
  - *Muse:* `muse sessions --json` + `muse session-message list --json` joined on `MUSE_SESSION_ID`; send same-box via `muse session-message send --target <uuid-or-name>`, off-box via Unimatrix.

Match native sessions to route UUID, provider, and box (reporting missing box or UUID joins as unknown; conflicting boxes rule out a match). Keep separate rows when a Codex row with empty `address` shares a `name` with a Claude row (`messaging_available: true` does not supply an address) or when two sessions share a repo. Include native-only loaded sessions; never read harness SQLite or process DBs.

## Show the evidence the operator needs

Use a compact table: identity/address, repository, role, reported task, observed activity,
route evidence, application acknowledgement. Limit the first answer to the requested repository
or a useful short candidate list; name omitted scope and failed sources.

- Role/task come from operator assignment, session metadata, held baton, or peer self-report (a native title is **reported task title**, not verified assignment; unknown stays unknown).
- Report Codex `active`/`idle` as thread states (terminal attachment is unknown without independent client evidence). Keep one row per Codex thread UUID even under a shared daemon PID; if an alias vanishes, report both UUIDs/aliases and any `face-superseded` router event to the transport owner.
- Advertised `ready` is a snapshot claim (missing = **unknown**; `no-session` on send = **route failed at send**). `sent`/`accepted`/`handed-off`/`queued` are transport evidence only—show **not checked** or **pending** until an application reply arrives.
- A Claude reply to `unimatrix-transport-*` receipts the relay face; check `<settings-home>/unimatrix/router/unimatrix-peer-router.log` for `TRANSPORT-RETURNED` or `TRANSPORT-RETURN-FAILED`.

## When a delivery check is requested

Use the exact listed address from `--list` with `unimatrix-send --to` (`.exe` on Windows), including when a hint names `unimatrix-send.py`.
In PowerShell, pass the reply as one string argument; if it contains smart quotes, use a here-string variable.
The PostToolUse hook forwards a bare SendMessage name once if only one live off-box Unimatrix route matches and no local leg exists; ambiguous or unknown names return candidates with a ready `unimatrix-send.py --to` command. For a session on this machine it sends nothing: call SendMessage again with the exact name it gives.
Keep each address with the tool that advertised it, and use the engine row's `send_via` when the current harness supports it. For a Claude-only `name [ref]` address or a stale socket path, look up the same session in your current sending tool's roster before sending.

For same-server Codex peers, match the ID and exact repository cwd in `list_threads`.
If cwd is absent, verify `thread.cwd` with `read_thread`. Use `send_message_to_thread` if exposed and
include your thread ID. Otherwise use the exact Unimatrix address from `--list`.
Record the reply channel. The hook's "delivered via Unimatrix" is transport evidence.
A Unimatrix check requires a matching reply through Unimatrix.

Use the exact recipient and supported send tool. Send one short probe carrying
a fresh nonce and ask the peer to reply with that nonce plus its identity, repository, role and
current task. For example: `Discovery probe <nonce>; please reply Discovery response <nonce>
from <identity>, repo=<repo>, role=<role>, task=<task>.` Keep message text substantive enough to
pass the transport's bare-ack filter.

Only a response from that recipient carrying the nonce confirms application acknowledgement.
Retain pending receipts and [check delivery and link health before retrying](../../docs/wiki/unimatrix-mechanism.md#failure-behaviour).
Report a missing or stale route to its owner with the observed identity and error. Keep
outcome checks read-only and avoid repeated polls, retries, target changes or service restarts.
For Codex footer and workflow verification, see [codex-status.md](codex-status.md) and **Status line parity** in the Codex install guide linked from `INSTALL.md`.
For Agy status line, `ConversationService` and workflow verification, see [agy-status.md](agy-status.md) and **Status line parity** in `install/agy.md`.
For launching a non-Claude EM and engine-ask mechanics, non-Claude EM skills routes, fleet-peer host notes, submit rules and launch commands, see [launching-non-claude-em.md](launching-non-claude-em.md).

## Consulting a peer

A consult is opt-in, never blocks, silent when no peer is live: never a deliverable, a gate, or the only reviewer of record. Top model for plans, mid-tier for code; verify each claim; cite it as peer input (vendor, tier).
