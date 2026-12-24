---
segment_id: entry
class: protected
order: 5
situation: entry
---
A home session normally enters through `session-start-group-em-autoenter.py`. Typing `/group-em` triggers `group-em-autofire.py` on hosts with that hook. If standing is absent, a non-Claude session (Codex, Agy, Grok, Vibe, Muse) the PM started in the Group EM home runs the installed `group-em-enter --repo <home> --session-id <your sid> --home-start --json` there (`$CODEX_SESSION_ID`, `$ANTIGRAVITY_CONVERSATION_ID`, `$VIBE_SESSION_ID`, `$MUSE_SESSION_ID`, or `$COORDINATOR_SESSION_ID`). A session Cockpit launched (`$COORDINATOR_COCKPIT` is set) always passes `$COORDINATOR_SESSION_ID`: Cockpit recorded the PM's start under that id, and the engine's own record shows only a headless run. The engine verifies the session's start directory. For prompt-based entry, supply the actual human prompt ID with `--prompt-id`. Exit 8 means the evidence was refused.

PowerShell in the Group EM home can pass the same evidence directly to the installed engine:

```powershell
$sid = if ($env:COORDINATOR_COCKPIT) { $env:COORDINATOR_SESSION_ID } elseif ($env:CODEX_SESSION_ID) { $env:CODEX_SESSION_ID } elseif ($env:ANTIGRAVITY_CONVERSATION_ID) { $env:ANTIGRAVITY_CONVERSATION_ID } elseif ($env:VIBE_SESSION_ID) { $env:VIBE_SESSION_ID } elseif ($env:MUSE_SESSION_ID) { $env:MUSE_SESSION_ID } else { $env:COORDINATOR_SESSION_ID }
$paramsPath = Join-Path (Get-Location) '.coordinator-local/group-em-enter.json'
New-Item -ItemType Directory -Force (Split-Path $paramsPath) | Out-Null
@{repo_root=(Get-Location).Path; caller_session_id=$sid; entry_evidence='home-start'} |
    ConvertTo-Json | Set-Content -LiteralPath $paramsPath -Encoding utf8NoBOM
coordinator-invoke groupem.enter --params-file $paramsPath
```

Check the returned `standing.claimed` before arming the watch or sending notices. Holder re-entry refreshes standing. An authorized new holder displaces the incumbent. Read `nomination.displaced_holder` and `nomination.displaced_holder_live` for the handover.

Read the open memos in `<home>/state/cross-repo/inbox/` at entry. Never import `read_pass` / `send_pass` directly.

### Owed sends, all exempt from § Send pass's gates

**A displaced holder still running is OWED a message this turn** (`displaced_holder`,
`displaced_holder_live` in the entry context; not live = nobody to tell).

**The owed message also tells it to release its watch:** `TaskStop` (or Agy `manage_task(Action="kill")`) its watch shell, confirm the
subprocess is gone, never re-arm under the lost role. On Agy, reach every live box peer via `unimatrix-send --to <peer>` (`send_message` is subagent-only).

**INTRODUCE YOURSELF TO EVERY LIVE SESSION ON THE BOX, ONCE** — § Box-wide notice computes the
recipients and text. Skip only a `PAUSED:away` peer; re-resolve each addressee before sending
(§ Send pass step 4).

1. **Say four things and stop:** who you are (name, session id); that you hold the Group EM
   standing for this repo; what to route to you; **that no reply is wanted**.
2. **Never ask peers to route their PM reports through you** ("the PM is typing into that session"
   is unobservable); key it to something CHECKABLE, such as **a session answering a question just
   asked in this exchange**.
3. **It asks nothing** (no question mark), **arms no cooldown and is not an offer.** Only
   `build_send_digest` emitting an entry arms a peer's throttle.
4. **Once per PEER, tracked by session id AND name**; on ambiguity re-introduce.
   `_record_introduction` in `coordinator/bin/group-em-box-notice.py` makes the set durable in the
   send log.
