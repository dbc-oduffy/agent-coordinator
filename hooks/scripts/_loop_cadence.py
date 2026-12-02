"""The one home of the `/loop` cadence default, floor and rounding rule (stdlib only).

Consumed by `session-start-loop-goal.py` and the loop-arming guard; a cadence figure is
defined here and nowhere else.
"""
from __future__ import annotations

import re
from typing import Optional

#: The default `/loop` interval, in minutes.
LOOP_DEFAULT_CADENCE_MINUTES = 120
#: The shortest interval a loop may arm at; anything below is rewritten to the default.
LOOP_FLOOR_MINUTES = 90

#: Evenly cron-expressible hour steps (each divides 24h), ascending.
_CRON_STEPS = (120, 180, 240, 360, 480, 720, 1440)

_UNIT_MINUTES = {"s": 1 / 60, "sec": 1 / 60, "secs": 1 / 60, "second": 1 / 60, "seconds": 1 / 60,
                 "m": 1, "min": 1, "mins": 1, "minute": 1, "minutes": 1,
                 "h": 60, "hr": 60, "hrs": 60, "hour": 60, "hours": 60,
                 "d": 1440, "day": 1440, "days": 1440}
_UNIT_ALT = "|".join(sorted(_UNIT_MINUTES, key=len, reverse=True))
_INTERVAL = re.compile(rf"^\s*(?:every\s+)?(\d+)\s*({_UNIT_ALT})\b", re.I)
_LEADING = re.compile(rf"^\s*(?:every\s+)?(\d+)\s*({_UNIT_ALT})\b\s*", re.I)
_TRAILING = re.compile(rf"\s+every\s+(\d+)\s*({_UNIT_ALT})\s*$", re.I)


def _minutes(count: str, unit: str) -> int:
    total = int(count) * _UNIT_MINUTES[unit.lower()]
    return max(1, -int(-total // 1))


def parse_interval(text: Optional[str]) -> Optional[int]:
    """Minutes (rounded up) of a leading interval such as `30m`, `every 3 hours` or `90s`; None when absent."""
    if not isinstance(text, str):
        return None
    m = _INTERVAL.match(text)
    return _minutes(m.group(1), m.group(2)) if m else None


def split_interval(args: str) -> tuple[Optional[int], str]:
    """The leading or trailing `every N unit` interval in minutes (None when absent) and the goal text left."""
    m = _LEADING.match(args)
    if m:
        return _minutes(m.group(1), m.group(2)), args[m.end():].strip()
    m = _TRAILING.search(args)
    if m:
        return _minutes(m.group(1), m.group(2)), args[:m.start()].strip()
    return None, args.strip()


def normalise_minutes(minutes: Optional[int]) -> int:
    """The interval to arm: the default for None or below the floor, else rounded UP to a cron-expressible step."""
    if minutes is None or minutes < LOOP_FLOOR_MINUTES:
        return LOOP_DEFAULT_CADENCE_MINUTES
    for step in _CRON_STEPS:
        if minutes <= step:
            return step
    return -(-minutes // 1440) * 1440


def loop_args(goal: str) -> str:
    """The canonical fixed-interval `/loop` arguments for a goal: `<default> <goal>`."""
    return f"{cadence_label()} {goal}"


def cadence_label(minutes: int = LOOP_DEFAULT_CADENCE_MINUTES) -> str:
    """The `/loop` interval token for a minute count: `2h`, or `1d` for whole days."""
    return f"{minutes // 1440}d" if minutes % 1440 == 0 and minutes >= 1440 else f"{minutes // 60}h"


def cron_for(minutes: int = LOOP_DEFAULT_CADENCE_MINUTES) -> str:
    """The cron expression firing every `minutes` (whole hours; daily at or above 1440)."""
    if minutes >= 1440:
        return "0 0 * * *"
    return f"0 */{minutes // 60} * * *"
