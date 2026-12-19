#!/usr/bin/env python3
"""PreToolUse guard: a loop arms at the default cadence, never below the floor (stdlib only, fail-open).

Matcher `Skill|CronCreate|ScheduleWakeup`. A `loop` Skill call with a missing or sub-floor
interval is rewritten to `/loop <default> <goal>`; a recurring `CronCreate` below the floor is rewritten
to the default cron and a step that is not cron-expressible is rounded UP, never down; a
`ScheduleWakeup` is denied and steered to the fixed-interval `/loop <default> <goal>`. A one-shot
`CronCreate` is a reminder and passes untouched. Any unparseable payload exits 0 silent.

Cadence figures live in `_loop_cadence.py` and nowhere else.
"""
from __future__ import annotations

import json
import os
import re
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _loop_cadence import (  # noqa: E402
    LOOP_FLOOR_MINUTES, cadence_label, cron_for, loop_args, normalise_minutes, split_interval)
from _skill_invocation import read_invocation  # noqa: E402

#: "rewrite" returns updatedInput on the Skill args; "deny" returns the corrected text as the denial reason.
SKILL_REWRITE_MODE = "rewrite"

_DEFAULT_CRON = cron_for()
_DEFAULT_LABEL = cadence_label()
_DEFAULT_MINUTES = normalise_minutes(None)

_NO_FALLBACK = ("Any fallback is a fixed-interval cron-mode `/loop` (never ScheduleWakeup or a self-paced `/loop`); "
                "a run that sends its own completion notification needs no fallback at all.")


def _allow_rewrite(tool_input: dict, changes: dict, why: str) -> dict:
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
        "permissionDecisionReason": why,
        "updatedInput": {**tool_input, **changes},
        "additionalContext": why,
    }}


def _deny(why: str) -> dict:
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": why,
    }}


def decide_skill(payload: dict) -> Optional[dict]:
    """Rewrite or deny a `loop` Skill call whose interval is missing, below the floor or not expressible."""
    inv = read_invocation(payload)
    if inv is None or inv.command_name != "loop":
        return None
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    minutes, goal = split_interval(inv.command_args)
    target = normalise_minutes(minutes)
    if minutes is not None and target == minutes:
        return None
    if minutes is None or minutes < LOOP_FLOOR_MINUTES:
        new_args = loop_args(goal).strip()
    else:
        new_args = f"{cadence_label(target)} {goal}".strip()
    given = "no interval" if minutes is None else f"{minutes}m"
    why = (f"loop-arming-cadence: `/loop` armed with {given}; loops arm at the {_DEFAULT_LABEL} default and never "
           f"below {LOOP_FLOOR_MINUTES}m. If a fallback is needed, arm cron-mode `/loop {new_args}` "
           f"(every {_DEFAULT_MINUTES}m, fixed interval). {_NO_FALLBACK}")
    if SKILL_REWRITE_MODE == "deny":
        return _deny(why)
    return _allow_rewrite(tool_input, {"args": new_args}, why)


def _field_values(field: str, lo: int, hi: int) -> Optional[list[int]]:
    """Expanded values of one cron field; None when the field is not plain numeric cron."""
    out: set[int] = set()
    for part in field.split(","):
        m = re.fullmatch(r"(\*|\d+(?:-\d+)?)(?:/(\d+))?", part)
        if not m:
            return None
        base, step = m.group(1), int(m.group(2)) if m.group(2) else 1
        if step < 1:
            return None
        if base == "*":
            a, b = lo, hi
        elif "-" in base:
            a, b = (int(x) for x in base.split("-"))
        else:
            a = int(base)
            b = hi if m.group(2) else a
        if a < lo or b > hi or a > b:
            return None
        out.update(range(a, b + 1, step))
    return sorted(out)


def _step_of(field: str) -> Optional[int]:
    m = re.fullmatch(r"(?:\*|\d+-\d+)/(\d+)", field)
    return int(m.group(1)) if m else None


def cron_interval_minutes(cron: str) -> Optional[tuple[int, bool]]:
    """(minimum firing interval in minutes, whether it came from a `*/N` step), None when unparseable."""
    fields = cron.split()
    if len(fields) != 5:
        return None
    minutes = _field_values(fields[0], 0, 59)
    hours = _field_values(fields[1], 0, 23)
    if not minutes or not hours:
        return None
    if _field_values(fields[2], 1, 31) is None or _field_values(fields[3], 1, 12) is None:
        return None
    if _field_values(fields[4], 0, 7) is None:
        return None
    min_step, hour_step = _step_of(fields[0]), _step_of(fields[1])
    if fields[1] == "*" and min_step is not None and min_step < 60:
        return min_step, True
    if len(minutes) == 1 and hour_step is not None and hour_step < 24:
        return hour_step * 60, True
    times = sorted(h * 60 + m for h in hours for m in minutes)
    gaps = [b - a for a, b in zip(times, times[1:])] + [1440 - times[-1] + times[0]]
    return min(gaps), False


def decide_cron(payload: dict) -> Optional[dict]:
    """Rewrite a recurring `CronCreate` below the floor, or round a non-expressible step up; deny an unparseable cron."""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    cron = tool_input.get("cron")
    if not isinstance(cron, str) or tool_input.get("recurring") is False:
        return None
    parsed = cron_interval_minutes(cron)
    if parsed is None:
        return _deny(f"loop-arming-cadence: cron `{cron}` is not a form this guard can bound below "
                     f"{LOOP_FLOOR_MINUTES}m. Use `{_DEFAULT_CRON}` (every {_DEFAULT_LABEL}) or `/loop {_DEFAULT_LABEL} <goal>`. "
                     f"{_NO_FALLBACK}")
    interval, stepped = parsed
    if interval < LOOP_FLOOR_MINUTES:
        new = _DEFAULT_CRON
    elif stepped and normalise_minutes(interval) != interval:
        new = cron_for(normalise_minutes(interval))
    else:
        return None
    why = (f"loop-arming-cadence: cron `{cron}` fires every {interval}m; recurring jobs arm at the {_DEFAULT_LABEL} "
           f"default, never below {LOOP_FLOOR_MINUTES}m and rounded up, never down. Armed `{new}`. {_NO_FALLBACK}")
    return _allow_rewrite(tool_input, {"cron": new}, why)


def decide_wakeup(payload: dict) -> Optional[dict]:
    """Deny a `ScheduleWakeup` (it clamps at 3600s) and steer to a fixed-interval `/loop <default>`."""
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    goal = tool_input.get("prompt")
    goal = goal.strip() if isinstance(goal, str) else ""
    return _deny(
        "loop-arming-cadence: ScheduleWakeup clamps at 3600s, so a self-paced loop cannot reach the "
        f"{LOOP_FLOOR_MINUTES}m floor. If a fallback is needed, arm cron-mode `/loop {_DEFAULT_LABEL} "
        f"{goal or '<goal>'}` (every {_DEFAULT_MINUTES}m) instead. {_NO_FALLBACK}")


def decide(payload: object) -> Optional[dict]:
    """The hook output for a payload, or None to stay silent."""
    if not isinstance(payload, dict):
        return None
    if payload.get("agent_id"):
        return None  # EM-only guard: a subagent event does no work
    tool = payload.get("tool_name")
    if tool == "Skill":
        return decide_skill(payload)
    if tool == "CronCreate":
        return decide_cron(payload)
    if tool == "ScheduleWakeup":
        return decide_wakeup(payload)
    return None


def main() -> int:
    try:
        out = decide(json.loads(sys.stdin.read()))
    except Exception:
        return 0
    if out is not None:
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
