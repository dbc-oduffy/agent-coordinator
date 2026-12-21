"""coordinator.hooks.render_warm_hooks -- render each hook event's transport from the published warm port.

Reads the tracked command-seam `hooks.json` (never written) and writes the copy the harness loads:
with a published warm-listener port every eligible event becomes a native `type: "http"` entry aimed
at `POST http://127.0.0.1:<port>/hook/hooks.dispatch_event`; with no published port the target gets
the tracked source byte-for-byte, so no box is left without hooks.

Stdlib only. Run it before a session boots: `python render_warm_hooks.py --target <loaded hooks.json>
[--engine-root <stamped engine root>]`. Exit 0 on a render (http or seam), 3 on a typed refusal
(stderr names it, target untouched), 2 on usage errors; a caller treats nonzero as non-fatal.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple, Union

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import warm_listener_port  # noqa: E402

TRACKED_SOURCE = _HERE / "hooks.json"
ENGINE_ROOT_ENV = "COORDINATOR_ENGINE_ROOT"
LOOPBACK_HOST = "127.0.0.1"
DISPATCH_PATH = "/hook/hooks.dispatch_event"

DOOR_KEY_HEADER = "X-Coordinator-Door-Key"
DOOR_KEY_VAR = "COORDINATOR_DOOR_KEY"
CLONE_ROOT_HEADER = "X-Coordinator-Clone-Root"
CLONE_ROOT_VAR = "COORDINATOR_CLONE_ROOT"

# Events the harness was measured to POST over http, from the boundary test's Gate 1.
HTTP_DELIVERED_EVENTS = frozenset(
    {
        "PreToolUse", "PostToolUse", "UserPromptSubmit", "SessionEnd", "Stop",
        "UserPromptExpansion", "PreCompact", "SubagentStart", "SubagentStop",
        "PostToolUseFailure", "ConfigChange", "CwdChanged",
    }
)

# SessionStart is never dialled by the harness; PreToolUse and Stop are deny-capable and stay on the
# command seam until the PM rules OQ1 (a dark listener fails open silently). Never overridden by
# ELIGIBLE_HTTP_EVENTS.
SEAM_ONLY_EVENTS = frozenset({"SessionStart", "PreToolUse", "Stop"})

# event -> why a silent no-fire of its WHOLE manifest chain is recoverable. An event is flipped only
# when it is listed here, is HTTP_DELIVERED, and is not SEAM_ONLY. Strictest member wins: one
# non-recoverable handler in the chain keeps the event off this table.
ELIGIBLE_HTTP_EVENTS: Dict[str, str] = {
    "SubagentStop": (
        "Chain is subagent-zero-tool-use-detect.py (detection-only warning about a dispatch that "
        "already happened) plus the advisory hooks.workflow_step_dispatch door op; a silent no-fire "
        "loses no work."
    ),
}

PortOrAbsent = Union[int, warm_listener_port.PortAbsent]


def eligible_events(eligible: Optional[Iterable[str]] = None) -> frozenset:
    """Events that may render as http: the table (or `eligible`) minus SEAM_ONLY, within HTTP_DELIVERED."""
    chosen = ELIGIBLE_HTTP_EVENTS if eligible is None else eligible
    return (frozenset(chosen) & HTTP_DELIVERED_EVENTS) - SEAM_ONLY_EVENTS


def http_entry(port: int, timeout) -> dict:
    """The native http handler for one event: loopback literal, door-key and clone-root headers."""
    return {
        "type": "http",
        "url": "http://{0}:{1}{2}".format(LOOPBACK_HOST, port, DISPATCH_PATH),
        "timeout": timeout,
        "headers": {
            DOOR_KEY_HEADER: "${" + DOOR_KEY_VAR + "}",
            CLONE_ROOT_HEADER: "${" + CLONE_ROOT_VAR + "}",
        },
        "allowedEnvVars": [DOOR_KEY_VAR, CLONE_ROOT_VAR],
    }


def render_document(source_doc: dict, port: int, eligible: Optional[Iterable[str]] = None) -> Tuple[dict, list]:
    """A copy of `source_doc` with each eligible event's handlers replaced by an http entry.

    Returns (document, flipped_event_names). Matchers and handler timeouts are kept; the source is
    not mutated.
    """
    doc = copy.deepcopy(source_doc)
    flip = eligible_events(eligible)
    flipped = []
    for event, groups in (doc.get("hooks") or {}).items():
        if event not in flip:
            continue
        for group in groups:
            group["hooks"] = [http_entry(port, h.get("timeout", 10)) for h in group.get("hooks", [])]
        flipped.append(event)
    return doc, flipped


def serialize(doc: dict) -> bytes:
    """The on-disk form (matches the tracked file's 2-space, ASCII-escaped JSON)."""
    return (json.dumps(doc, indent=2) + "\n").encode("utf-8")


def _same_file(a: Path, b: Path) -> bool:
    try:
        if a.exists() and b.exists():
            return os.path.samefile(a, b)
    except OSError:
        pass
    return a.resolve() == b.resolve()


def _atomic_write(target: Path, data: bytes) -> bool:
    """Write `data` to `target` unless it already holds exactly that. True when written."""
    try:
        if target.read_bytes() == data:
            return False
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, str(target))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return True


def render_to(
    target: Union[str, os.PathLike],
    engine_root: Optional[Union[str, os.PathLike]] = None,
    source: Union[str, os.PathLike] = TRACKED_SOURCE,
    eligible: Optional[Iterable[str]] = None,
) -> Tuple[int, str]:
    """Render the transport per event into `target`. Returns (exit_code, one-line outcome).

    Refuses (3, target untouched) when `target` is the tracked source or its directory is missing.
    A port yields http for eligible events; PortAbsent yields the source bytes unchanged.
    """
    target_path = Path(target)
    source_path = Path(source)
    if _same_file(target_path, TRACKED_SOURCE) or _same_file(target_path, source_path):
        return 3, "refused: target resolves to the tracked source {0}; command seam left in place".format(source_path)
    if not target_path.parent.is_dir():
        return 3, "refused: target directory {0} does not exist; command seam left in place".format(target_path.parent)
    source_bytes = source_path.read_bytes()
    port = warm_listener_port.read_published_port(engine_root)
    if isinstance(port, warm_listener_port.PortAbsent):
        _atomic_write(target_path, source_bytes)
        return 0, "command seam: no warm port ({0} at {1})".format(port.reason, port.location)
    doc, flipped = render_document(json.loads(source_bytes.decode("utf-8")), port, eligible)
    if not flipped:
        _atomic_write(target_path, source_bytes)
        return 0, "command seam: port {0} published but no eligible event".format(port)
    _atomic_write(target_path, serialize(doc))
    return 0, "http: {0} -> {1}:{2}".format(",".join(flipped), LOOPBACK_HOST, port)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Render hooks.json transports from the published warm port.")
    parser.add_argument("--target", required=True, help="the hooks.json copy the harness loads")
    parser.add_argument("--source", default=str(TRACKED_SOURCE), help="tracked command-seam hooks.json")
    parser.add_argument("--engine-root", default=os.environ.get(ENGINE_ROOT_ENV) or None)
    args = parser.parse_args(argv)
    try:
        code, message = render_to(args.target, args.engine_root, args.source)
    except (OSError, ValueError) as exc:
        sys.stderr.write("render_warm_hooks: refused: {0}; command seam left in place\n".format(exc))
        return 3
    stream = sys.stderr if code else sys.stdout
    stream.write("render_warm_hooks: {0}\n".format(message))
    return code


if __name__ == "__main__":
    sys.exit(main())
