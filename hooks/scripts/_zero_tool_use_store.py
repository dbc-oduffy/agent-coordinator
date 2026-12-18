"""Stdlib-only reader for the per-session zero-tool-use durable store.

Hook-side twin of the engine's `hooks.subagent_zero_tool_use_surface` read, so
the UserPromptSubmit surface path needs no `coordinator_core` import. Parse
rules and the `recounted` zero re-check mirror the engine op byte-for-byte; a
change to either side's store format must change both.
"""

from __future__ import annotations

import json
import os

_RECORD_KIND = "zero-tool-use"

# Delivery calls, not work: they must not lift a toolless agent off zero.
_NON_WORK_TOOLS = frozenset({"SubagentHandback"})


def _empty_result() -> dict:
    return {
        "records": [],
        "record_count": 0,
        "skipped_lines": 0,
        "store_present": False,
    }


def _count_tool_use_blocks(transcript_path: str) -> int | None:
    """Verified tool_use content-block count of a transcript, or None when the
    file cannot be read. An empty or all-malformed readable file is a verified 0."""
    try:
        with open(transcript_path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except OSError:
        return None

    count = 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(record, dict):
            continue
        message = record.get("message")
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_use"
                and block.get("name") not in _NON_WORK_TOOLS
            ):
                count += 1
    return count


def recounted(record: dict) -> dict:
    """`record` with a stored zero re-checked against its transcript (SubagentStop
    can fire before the last transcript line flushes). Pure: nothing is rewritten."""
    path = record.get("agent_transcript_path")
    if record.get("tool_use_count") != 0 or not isinstance(path, str) or not path:
        return record
    count = _count_tool_use_blocks(path)
    if not count:
        return record
    return {**record, "tool_use_count": count, "recounted": True}


def read_store(store_path: str) -> dict:
    """Return `{records, record_count, skipped_lines, store_present}` for the store
    at `store_path`: every `kind == "zero-tool-use"` record in append order, each
    passed through `recounted`. An absent or unreadable store reads as empty."""
    if not os.path.exists(store_path):
        return _empty_result()

    try:
        with open(store_path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except OSError:
        return _empty_result()

    records: list[dict] = []
    skipped_lines = 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            skipped_lines += 1
            continue
        if not isinstance(parsed, dict):
            skipped_lines += 1
            continue
        if parsed.get("kind") != _RECORD_KIND:
            continue
        records.append(recounted(parsed))

    return {
        "records": records,
        "record_count": len(records),
        "skipped_lines": skipped_lines,
        "store_present": True,
    }
