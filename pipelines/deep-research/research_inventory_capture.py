"""Byte-exact inventory captures and per-writer receipts for the research scout brief command.

All files live in the scratch folder. The fire-entry capture happens once per fire, taken by the gate's
`evidence` command before any scout and reused by the keyed brief: the claim file is never taken over or
removed, so an incomplete capture stays refused until a new fire.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

CHUNKS = "ABCD"
STAGES = ("scout", "rescout", "stub")
WAIT_SECONDS = 30.0
POLL_SECONDS = 0.1

_FIRE = r"(?:[0-9a-f]{32}|session-[A-Za-z0-9._-]+)"
_KEY = r"[A-Za-z0-9]+"
_STAGE = "(?:" + "|".join(STAGES) + ")"
_STAGE_COPY = re.compile(rf"[{CHUNKS}]-inventory\.prev-(?:fire|{_STAGE}-{_KEY})-{_FIRE}\.md", re.I)
_SHA = re.compile(r"[0-9a-f]{64}")
_SEPARATOR = re.compile(r":?-+:?")
_NEW_FIRE = "an incomplete capture is cleared only by an operator starting a new fire"


class CaptureRefused(Exception):
    """No brief may be printed; the message is the one-line reason."""


def _cells(line: str) -> list[str]:
    return [c.strip().strip("*`").strip() for c in line.strip().strip("|").split("|")]


def _scout_table(brief_text: str) -> "list[tuple[str, str]] | None":
    """`(chunk, scout)` rows of the first table headed by Chunk and Scout columns, else None."""
    rows: "list[tuple[str, str]] | None" = None
    columns: "tuple[int, int] | None" = None
    fenced = False
    for line in brief_text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fenced = not fenced
        if fenced or not stripped.startswith("|"):
            if rows is not None:
                return rows
            continue
        cells = _cells(stripped)
        if rows is None:
            names = [c.lower() for c in cells]
            if "chunk" in names and "scout" in names:
                rows, columns = [], (names.index("chunk"), names.index("scout"))
        elif len(cells) > max(columns) and not all(_SEPARATOR.fullmatch(c) for c in cells):
            rows.append((cells[columns[0]], cells[columns[1]]))
    return rows


def has_scout_table(brief_text: str) -> bool:
    """True when the brief has a Chunks table with a Scout column."""
    return _scout_table(brief_text) is not None


def assigned_chunks(brief_text: str, key: str) -> list[str]:
    """The chunk letters `key` owns: a numeric key by the Scout cell, a letter key that one row.

    The stub key owns no table row; its caller derives that assignment from the inventories.
    """
    rows = _scout_table(brief_text)
    if rows is None:
        raise CaptureRefused("the scope has no Chunks table with a Scout column")
    rows = [(chunk, scout) for chunk, scout in rows if len(chunk) == 1 and chunk in CHUNKS]
    letters = [chunk for chunk, _ in rows]
    doubled = sorted({c for c in letters if letters.count(c) > 1})
    if doubled:
        raise CaptureRefused(f"chunk {', '.join(doubled)} has two rows in the Chunks table")
    by_letter = len(key) == 1 and key in CHUNKS
    owned = sorted(chunk for chunk, scout in rows if (chunk if by_letter else scout) == key)
    if not owned:
        raise CaptureRefused(f"key {key!r} has no row in the Chunks table")
    return owned


def is_stage_copy(name: str) -> bool:
    """True for the leaf name of a `.prev` this module makes (fire-entry snapshot or writer pre-image)."""
    return _STAGE_COPY.fullmatch(Path(name).name) is not None


def _check_fire(fire: str) -> None:
    if not isinstance(fire, str) or not re.fullmatch(_FIRE, fire):
        raise CaptureRefused(f"unusable fire id {fire!r}")


def _check_writer(fire: str, stage: str, key: str) -> None:
    _check_fire(fire)
    if stage not in STAGES:
        raise CaptureRefused(f"unknown stage {stage!r}")
    if not isinstance(key, str) or not re.fullmatch(_KEY, key):
        raise CaptureRefused(f"unusable key {key!r}")


def _state_path(scratch: Path, fire: str, part: str) -> Path:
    return scratch / f"inventory-capture.{fire}.{part}.json"


def _inventory(scratch: Path, chunk: str) -> Path:
    return scratch / f"{chunk}-inventory.md"


def _snapshot(scratch: Path, chunk: str, fire: str) -> Path:
    return scratch / f"{chunk}-inventory.prev-fire-{fire}.md"


def _writer_prev(scratch: Path, chunk: str, fire: str, stage: str, key: str) -> Path:
    return scratch / f"{chunk}-inventory.prev-{stage}-{key}-{fire}.md"


def _read(path: Path) -> bytes:
    """The whole of a regular, unlinked file; a read that does not match its size refuses."""
    if path.is_symlink():
        raise CaptureRefused(f"{path} is redirected by a link")
    try:
        with open(path, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            data = stream.read()
    except OSError as exc:
        raise CaptureRefused(f"cannot read {path}: {exc}") from exc
    if len(data) != size:
        raise CaptureRefused(f"short read of {path}: {len(data)} of {size} bytes")
    return data


def _sha_of(path: Path) -> "str | None":
    """The sha256 of the file at `path`, None when nothing is there."""
    if not os.path.lexists(path):
        return None
    return hashlib.sha256(_read(path)).hexdigest()


def _copy_chunk(source: Path, dest: Path) -> str:
    """Exclusive-create `dest` with the bytes of `source`, read both back, and return their sha256."""
    data = _read(source)
    try:
        stream = open(dest, "xb")
    except OSError as exc:
        raise CaptureRefused(f"cannot create {dest}: {exc}") from exc
    try:
        with stream:
            stream.write(data)
        if _read(dest) != data or _read(source) != data:
            raise CaptureRefused(f"copy {dest} does not match {source}")
    except BaseException as exc:
        dest.unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise CaptureRefused(f"copy of {source} to {dest} failed: {exc}") from exc
        raise
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, doc: dict) -> None:
    """Publish `doc` at `path` whole or not at all."""
    temp = None
    try:
        handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
        with os.fdopen(handle, "wb") as stream:
            stream.write(json.dumps(doc, sort_keys=True).encode("utf-8"))
        os.replace(temp, path)
    except OSError as exc:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)
        raise CaptureRefused(f"cannot write {path}: {exc}") from exc


def _load_json(path: Path) -> "dict | None":
    """The object at `path`, None when nothing is there; anything unreadable refuses."""
    if not os.path.lexists(path):
        return None
    try:
        doc = json.loads(_read(path).decode("utf-8"))
    except ValueError as exc:
        raise CaptureRefused(f"{path} is not readable JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise CaptureRefused(f"{path} does not hold a JSON object")
    return doc


def fire_state(scratch, fire: str) -> dict:
    """`{state, chunks, reason}` for a fire's entry capture.

    `state` is absent, incomplete or complete. `chunks` maps each letter to its snapshot sha256, or None
    where no inventory existed. Every snapshot is re-hashed.
    """
    _check_fire(fire)
    scratch = Path(scratch).absolute()
    claimed = os.path.lexists(_state_path(scratch, fire, "claim"))
    chunks: dict = {}

    def incomplete(reason: str) -> dict:
        return {"state": "incomplete", "chunks": chunks, "reason": reason}

    try:
        marker = _load_json(_state_path(scratch, fire, "complete"))
        if marker is None:
            if claimed:
                return incomplete("the capture claim has no completion marker")
            return {"state": "absent", "chunks": chunks, "reason": None}
        found = marker.get("chunks")
        if not isinstance(found, dict) or sorted(found) != list(CHUNKS) or not all(
                sha is None or (isinstance(sha, str) and _SHA.fullmatch(sha)) for sha in found.values()):
            return incomplete("the completion marker is malformed")
        chunks = found
        if not claimed:
            return incomplete("the completion marker has no claim")
        for chunk in CHUNKS:
            if _sha_of(_snapshot(scratch, chunk, fire)) != chunks[chunk]:
                return incomplete(f"the chunk {chunk} snapshot no longer matches its recorded hash")
    except CaptureRefused as exc:
        return incomplete(str(exc))
    return {"state": "complete", "chunks": chunks, "reason": None}


def _ensure_fire_capture(scratch: Path, fire: str) -> None:
    """Take the fire-entry capture as its first caller, or wait for that caller, then verify it."""
    marker = _state_path(scratch, fire, "complete")
    if not os.path.lexists(marker):
        claim = _state_path(scratch, fire, "claim")
        try:
            with open(claim, "xb"):
                pass
        except FileExistsError:
            deadline = time.monotonic() + WAIT_SECONDS
            while not os.path.lexists(marker):
                if time.monotonic() >= deadline:
                    raise CaptureRefused(f"{claim} has no completion marker; {_NEW_FIRE}")
                time.sleep(POLL_SECONDS)
        except OSError as exc:
            raise CaptureRefused(f"cannot create {claim}: {exc}") from exc
        else:
            hashes: dict = {}
            try:
                for chunk in CHUNKS:
                    source = _inventory(scratch, chunk)
                    hashes[chunk] = (_copy_chunk(source, _snapshot(scratch, chunk, fire))
                                     if os.path.lexists(source) else None)
                _write_json(marker, {"fire": fire, "chunks": hashes})
            except (CaptureRefused, OSError) as exc:
                raise CaptureRefused(f"fire capture failed: {exc}; {_NEW_FIRE}") from exc
    state = fire_state(scratch, fire)
    if state["state"] != "complete":
        raise CaptureRefused(f"{state['reason']}; {_NEW_FIRE}")


def capture_fire(scratch, fire: str) -> None:
    """Take or verify the fire capture alone, with no writer pre-image or receipt; CaptureRefused when it cannot.

    A linked or non-file inventory is refused before the claim is made.
    """
    _check_fire(fire)
    scratch = Path(scratch).absolute()
    for chunk in CHUNKS:
        source = _inventory(scratch, chunk)
        if source.is_symlink() or (source.exists() and not source.is_file()):
            raise CaptureRefused(f"{source} is redirected by a link or is not a file")
    _ensure_fire_capture(scratch, fire)


def capture(scratch, fire: str, stage: str, key: str, assigned: list[str]) -> dict:
    """Complete or verify the fire capture, take this writer's pre-images, then write and return its receipt.

    The receipt is `{stage, key, fire, assigned, chunks: {letter: {inventory, prev, sha256}}}`; `prev` and
    `sha256` are None where no inventory existed. A repeat over unchanged inventories changes nothing.
    """
    _check_writer(fire, stage, key)
    owned = sorted(set(assigned))
    if not all(len(c) == 1 and c in CHUNKS for c in owned):
        raise CaptureRefused(f"unknown chunk in assignment {assigned!r}")
    scratch = Path(scratch).absolute()
    capture_fire(scratch, fire)

    receipt_path = _state_path(scratch, fire, f"{stage}-{key}")
    recorded = _load_json(receipt_path)
    if recorded is not None and recorded.get("assigned") != owned:
        raise CaptureRefused(f"{receipt_path} records a different assignment")

    live = {chunk: _sha_of(_inventory(scratch, chunk)) for chunk in owned}
    held = {chunk: _sha_of(_writer_prev(scratch, chunk, fire, stage, key)) for chunk in owned}
    for chunk in owned:
        if recorded is not None:
            entry = (recorded.get("chunks") or {}).get(chunk)
            if not isinstance(entry, dict) or not entry.get("sha256") == live[chunk] == held[chunk]:
                raise CaptureRefused(f"chunk {chunk} changed since {receipt_path}, or its .prev differs")
        elif held[chunk] is not None and held[chunk] != live[chunk]:
            raise CaptureRefused(
                f"{_writer_prev(scratch, chunk, fire, stage, key)} differs from the live inventory")
    if recorded is not None:
        return recorded

    chunks: dict = {}
    for chunk in owned:
        source, prev = _inventory(scratch, chunk), _writer_prev(scratch, chunk, fire, stage, key)
        sha = live[chunk]
        if sha is not None and held[chunk] is None and _copy_chunk(source, prev) != sha:
            prev.unlink(missing_ok=True)
            raise CaptureRefused(f"{source} changed while it was being copied")
        chunks[chunk] = {"inventory": str(source), "prev": None if sha is None else str(prev), "sha256": sha}
    receipt = {"stage": stage, "key": key, "fire": fire, "assigned": owned, "chunks": chunks}
    _write_json(receipt_path, receipt)
    return receipt


def read_receipt(scratch, fire: str, stage: str, key: str) -> "dict | None":
    """This writer's receipt, or None when it is absent, malformed or a `.prev` no longer matches it."""
    _check_writer(fire, stage, key)
    scratch = Path(scratch).absolute()
    try:
        receipt = _load_json(_state_path(scratch, fire, f"{stage}-{key}"))
        if receipt is None or (receipt.get("stage"), receipt.get("key"), receipt.get("fire")) != (stage, key, fire):
            return None
        assigned, chunks = receipt.get("assigned"), receipt.get("chunks")
        if not isinstance(assigned, list) or not isinstance(chunks, dict) or sorted(chunks) != assigned:
            return None
        for chunk, entry in chunks.items():
            if chunk not in CHUNKS or not isinstance(entry, dict):
                return None
            if _sha_of(_writer_prev(scratch, chunk, fire, stage, key)) != entry.get("sha256"):
                return None
    except CaptureRefused:
        return None
    return receipt


def list_receipts(scratch, fire: str) -> list[tuple[str, str]]:
    """`(stage, key)` of every receipt file of a fire, verified or not."""
    _check_fire(fire)
    prefix = f"inventory-capture.{fire}."
    found = []
    for path in Path(scratch).glob(f"{prefix}*.json"):
        match = re.fullmatch(rf"({_STAGE})-({_KEY})\.json", path.name[len(prefix):])
        if match:
            found.append((match[1], match[2]))
    return sorted(found)


def record_gate(scratch, fire: str, failed: list[str]) -> None:
    """Keep the first gate's `failed` list; a no-op once any rescout receipt exists."""
    if any(stage == "rescout" for stage, _ in list_receipts(scratch, fire)):
        return
    _write_json(_state_path(Path(scratch).absolute(), fire, "gate"), {"failed": list(failed)})


def gate_failed(scratch, fire: str) -> list[str]:
    """The recorded `failed` list, empty when no gate has run."""
    _check_fire(fire)
    path = _state_path(Path(scratch).absolute(), fire, "gate")
    doc = _load_json(path)
    if doc is None:
        return []
    failed = doc.get("failed")
    if not isinstance(failed, list) or not all(isinstance(c, str) for c in failed):
        raise CaptureRefused(f"{path} holds no failed list")
    return failed
