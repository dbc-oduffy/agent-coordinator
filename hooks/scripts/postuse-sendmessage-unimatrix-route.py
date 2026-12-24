"""PostToolUse / PostToolUseFailure hook for SendMessage: resolve a bare name over Unimatrix and forward once.

A SendMessage receipt that is a failure with no local leg resolves the target against live Unimatrix
sessions. One match SendMessage cannot reach (off-box, or another vendor's session here) plus the definitive `No agent named .* is reachable` receipt forwards the
message through unimatrix-send once and reports the transport verdict apart from acknowledgement. Any
other case names the address(es) or near matches and sends nothing: those with a unimatrix-send command,
Claude sessions on this machine with "call SendMessage again". grok/agy keep `[delivery_reason]`.

Contract: stdin hook JSON; stdout empty or one `hookSpecificOutput` object; exit 0 on every path.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

_DEFINITIVE_RE = re.compile(r"No agent named .* is reachable")
_SENT_PREFIX = "sent to "


def _event(payload: dict) -> str:
    named = payload.get("hook_event_name")
    if named in ("PostToolUse", "PostToolUseFailure"):
        return named
    return "PostToolUseFailure" if "error" in payload else "PostToolUse"


def _message_text(payload: dict) -> str:
    tool_input = payload.get("tool_input")
    message = tool_input.get("message") if isinstance(tool_input, dict) else None
    if isinstance(message, str):
        return message
    if message is None:
        return ""
    return json.dumps(message, ensure_ascii=False)


def _key(payload: dict, to: str, message: str) -> str:
    use_id = payload.get("tool_use_id")
    if isinstance(use_id, str) and use_id:
        return use_id
    basis = "\0".join((str(payload.get("session_id") or ""), to, message))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def _again(address: str) -> str:
    return f"call SendMessage again with to={address!r}"


def _addresses(route: Any, resolved: dict) -> str:
    local = resolved.get("local", ())
    return "; ".join(
        f"{r['address']} (on this machine): {_again(r['address'])}" if r["address"] in local
        else f"{r['address']} (box {r['box'] or 'unknown'}): {route.send_command(r['address'])}"
        for r in resolved["candidates"])


def _forward_line(route: Any, to: str, address: str, message: str, payload: dict) -> str:
    sent = route.send_once(address, message, _key(payload, to, message))
    head = f"[unimatrix] SendMessage had no local leg for {to!r}; "
    ack = f"acknowledgement: {sent['acknowledgement']} — a reply from {address} is the acknowledgement."
    if sent["duplicate"]:
        return f"{head}already forwarded by hook to {address}; sent once, not again; {ack}"
    if not sent["sent"]:
        return (f"{head}not forwarded to {address}: transport: {sent['transport']}; {ack} "
                f"Send it yourself: {route.send_command(address)}")
    exit_note = f" (exit {sent['rc']})" if sent["rc"] is not None else ""
    delivered = sent["rc"] == 0 and sent["transport"].startswith(_SENT_PREFIX)
    verb = "forwarded" if sent["rc"] == 0 else "forward attempted"
    tail = f", delivered via Unimatrix to {address}" if delivered else ""
    return f"{head}{verb} via Unimatrix to {address}: transport: {sent['transport']}{exit_note}{tail}; {ack}"


def _off_box_line(delivery: Any, route: Any, payload: dict) -> str:
    to = payload["tool_input"]["to"]
    resolved = route.resolve_with_roster(to, route.live_entries())
    head = f"[unimatrix] SendMessage had no local leg for {to!r}; "
    local = resolved.get("local", ())
    if resolved["state"] == "unique":
        if resolved["address"] in local:
            return (f"[unimatrix] SendMessage to {to!r} failed; {resolved['address']} is a session on this machine, "
                    f"so nothing was sent over Unimatrix: {_again(resolved['address'])}.")
        if _DEFINITIVE_RE.search(delivery._receipt_text(payload)):
            message = _message_text(payload)
            if message:
                return _forward_line(route, to, resolved["address"], message, payload)
        return (f"{head}not auto-sent: the receipt did not say the name is unreachable, so a native leg may still "
                f"deliver. Live Unimatrix address {resolved['address']} (box {resolved['box'] or 'unknown'}); "
                f"to send over Unimatrix: {route.send_command(resolved['address'])}")
    if resolved["state"] == "ambiguous":
        kind = "sessions" if local else "Unimatrix sessions"
        return f"{head}{to!r} matches several live {kind}; pick one exact address: {_addresses(route, resolved)}"
    near = resolved["nearest"]
    if near:
        kind = "session" if local else "Unimatrix session"
        names = ", ".join(f"{n} (on this machine)" if n in local else n for n in near)
        # Local sessions sort first, so a local near[0] need not be the most similar name.
        pick, advice = (("first listed", _again(near[0])) if near[0] in local
                        else ("closest", route.send_command(near[0])))
        return (f"{head}no live {kind} is named {to!r}. Near matches: {names}. "
                f"To send to the {pick}: {advice}")
    return (f"{head}no live Unimatrix session is named {to!r} and none is close. "
            f"List live peers with: {route.list_command()}")


def _context(payload: dict) -> str | None:
    import _sendmessage_delivery_reason as delivery

    result = delivery.diagnose(payload)
    if not result:
        return None
    if result["reason"] != delivery.OFF_BOX_REASON:
        return delivery.advisory(result)
    try:
        import _sendmessage_unimatrix_route as route

        return _off_box_line(delivery, route, payload)
    except Exception:
        return delivery.advisory(result)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "null")
        if not isinstance(payload, dict) or payload.get("agent_id"):
            return 0  # EM-only route advisory: a subagent event does no work
        if payload.get("tool_name") != "SendMessage":
            return 0
        text = _context(payload)
        if text:
            sys.stdout.write(json.dumps(
                {"hookSpecificOutput": {"hookEventName": _event(payload), "additionalContext": text}},
                separators=(",", ":")))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
