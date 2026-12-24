"""Resolve a bare SendMessage target to one live Unimatrix address and forward a message to it once."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

from _win_portability import no_console_spawn_kwargs

_BIN_DIR = Path(__file__).resolve().parents[2] / "bin"
SETTINGS_HOME_KEY = "COORDINATOR_SETTINGS_HOME"
ACKNOWLEDGEMENT = "not observed"
MARKER_MAX_AGE_SECONDS = 24 * 3600
SEND_TIMEOUT_SECONDS = 40
ROSTER_TIMEOUT_SECONDS = 0.25  # hard kill; the failure hook's whole budget is 500 ms


def _unimatrix(name: str) -> ModuleType:
    if str(_BIN_DIR) not in sys.path:
        sys.path.insert(0, str(_BIN_DIR))
    return importlib.import_module(f"_unimatrix.{name}")


def default_sessions_dir() -> Path:
    """The session registry unimatrix-send reads: $CLAUDE_CONFIG_DIR/sessions, else ~/.claude/sessions."""
    config = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    return Path(config) / "sessions" if config else Path(os.path.expanduser("~/.claude/sessions"))


def live_entries(sessions_dir: Any = None, pid_alive_fn: Any = None, proc_start_fn: Any = None) -> list[dict]:
    """Live session records (dicts with a str name and int pid) from the session registry; no router needed."""
    proc = _unimatrix("proc")
    root = Path(sessions_dir) if sessions_dir is not None else default_sessions_dir()
    try:
        files = sorted(root.glob("*.json"))
    except OSError:
        return []
    out = []
    for path in files:
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (isinstance(row, dict) and isinstance(row.get("name"), str) and row["name"]
                and isinstance(row.get("pid"), int) and not isinstance(row["pid"], bool)
                and proc.entry_live(row, pid_alive_fn, proc_start_fn)):
            out.append(row)
    return out


def _box(entry: dict) -> str | None:
    box = entry.get("unimatrixBox")
    if isinstance(box, str) and box:
        return box
    _stem, dot, suffix = entry["name"].partition(".")
    return suffix if dot and suffix else None


def _is_claude(entry: dict) -> bool:
    """Whether SendMessage can reach this session; same vendor rule as `protocol.agent_row`."""
    vendor = entry.get("unimatrixVendor") or entry.get("vendor")
    return vendor == "claude" if vendor else not str(entry.get("sessionId") or "").startswith("peer-")


NEAREST_LIMIT = 5


def _suggest_nearest(to: str, addressing: ModuleType, cands: list, boxes: dict, stale: dict,
                     on_box: set) -> list[str]:
    """Owners' listed names for typo `to`: `addressing.suggest` hits (on this machine, live, not stale) first, then
    `addressing.nearest` over the other non-stale owners, at most NEAREST_LIMIT. Without `suggest` (older
    engine) this is `addressing.nearest` over every owner."""
    suggest = getattr(addressing, "suggest", None)
    if suggest is None:
        return addressing.nearest(to, sorted(boxes))
    rows = [{"name": addr, "same_box": owner in on_box, "live": True, "stale": stale[owner]}
            for addr, owner, _c in cands]
    owner_of = {addr: owner for addr, owner, _c in cands}
    first = list(dict.fromkeys(owner_of[a] for a in suggest(to, rows, limit=NEAREST_LIMIT) if a in owner_of))
    rest = sorted(o for o in boxes if o not in first and not stale[o])
    return (first + addressing.nearest(to, rest, limit=NEAREST_LIMIT))[:NEAREST_LIMIT]


def resolve(to: str, entries: list[dict], *, local_box: str | None = None,
            stale_fn: Callable[[dict], bool] | None = None) -> dict:
    """Which live Unimatrix address does bare name `to` mean.

    `state` is unique (one address), ambiguous (`candidates` lists each exact address with its box) or
    unknown (`nearest` lists close live names, stale registrations omitted).
    `address` is always a session's own listed name.
    Tiers: exact address, case-folded name, `<name>` plus this box's suffix (local sessions only), then a live
    name ending in '-<to>' (before or without '.<box>').
    A session is on this machine when it has no box or this box. `local` lists the addresses in `candidates`
    or `nearest` that are Claude sessions on this machine, the only ones SendMessage reaches, and is absent when
    none is; those come first in both lists. Another vendor's session here is reached over Unimatrix.
    `local_box` and `stale_fn` default to `paths.local_box()` and `not proc.entry_live(entry)`; both are local reads.
    """
    addressing, protocol = _unimatrix("addressing"), _unimatrix("protocol")
    peers = [e for e in entries if isinstance(e, dict) and isinstance(e.get("name"), str) and e["name"]
             and not e.get("unimatrixTransport")]
    boxes: dict[str, str | None] = {}
    cands = []
    for entry in peers:
        owner = entry["name"]
        boxes.setdefault(owner, _box(entry))
        for addr in dict.fromkeys(a for a in (*protocol.mirror_addresses(entry), owner) if isinstance(a, str) and a):
            cands.append((addr, owner, addr))

    if local_box is None:
        local_box = _unimatrix("paths").local_box()
    here = addressing.box_slug(local_box)
    on_box = {o for o, box in boxes.items() if box is None or (here and addressing.box_slug(box) == here)}
    local = on_box & {e["name"] for e in peers if _is_claude(e)}

    def found(state: str, owners: list[str], near: list[str]) -> dict:
        owners, near = (sorted(names, key=lambda n: n not in local) for names in (owners, near))
        rows = [{"address": o, "box": boxes[o] or (local_box if o in on_box - local else None)} for o in owners]
        one = rows[0] if state == "unique" else {"address": None, "box": None}
        got = {"state": state, "address": one["address"], "box": one["box"], "candidates": rows, "nearest": near}
        marked = [n for n in dict.fromkeys((*owners, *near)) if n in local]
        return {**got, "local": marked} if marked else got

    exact = sorted({owner for addr, owner, _ in cands if addr == to})
    if exact:
        return found("unique" if len(exact) == 1 else "ambiguous", exact, [])
    pool = cands
    canonical, matches = addressing.fold_unique(to, pool)
    if not matches:
        # A name for this box only ever reaches local sessions, off-box aliases of the same stem included.
        pool = [c for c in cands if c[1] in on_box]
        canonical, matches = addressing.fold_unique(to, pool, own_box=local_box)
    if canonical is not None:
        return found("unique", sorted({o for _a, o, c in pool if c == canonical}), [])
    if matches:
        return found("ambiguous", sorted({o for _a, o, c in pool if c in matches}), [])
    tail = "-" + to.casefold()
    suffixed = sorted({owner for addr, owner, _ in cands
                       if addr.casefold().endswith(tail) or addr.casefold().partition(".")[0].endswith(tail)})
    if suffixed:
        return found("unique" if len(suffixed) == 1 else "ambiguous", suffixed, [])
    if stale_fn is None:
        proc = _unimatrix("proc")
        stale_fn = lambda e: not proc.entry_live(e)  # noqa: E731
    stale: dict[str, bool] = {}
    for entry in peers:
        stale[entry["name"]] = stale.get(entry["name"], True) and bool(stale_fn(entry))
    return found("unknown", [], _suggest_nearest(to, addressing, cands, boxes, stale, on_box))


def _send_script() -> Path:
    return _unimatrix("paths").settings_home() / "unimatrix" / "unimatrix-send.py"


def _launcher(win: bool) -> str:
    return str(_unimatrix("paths").settings_home() / "bin" / ("unimatrix-send.exe" if win else "unimatrix-send"))


def list_command(platform: str | None = None) -> str:
    """A ready command line that lists the live peers unimatrix-send can reach."""
    win = (platform or sys.platform) == "win32"
    return f'& "{_launcher(win)}" --list' if win else f"{shlex.quote(_launcher(win))} --list"


def send_command(address: str, platform: str | None = None) -> str:
    """A ready command line that sends to the exact `address`; the message stays a '<message>' placeholder."""
    win = (platform or sys.platform) == "win32"
    launcher = _launcher(win)
    if win:
        quoted = address.replace("'", "''")
        return f'& "{launcher}" --to \'{quoted}\' "<message>"'
    return f"{shlex.quote(launcher)} --to {shlex.quote(address)} '<message>'"


def _run(argv: list[str], timeout: float) -> Any:
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, **no_console_spawn_kwargs())


def _prune(marker_dir: Path, now: float) -> None:
    try:
        for marker in marker_dir.iterdir():
            try:
                if now - marker.stat().st_mtime > MARKER_MAX_AGE_SECONDS:
                    marker.unlink()
            except OSError:
                pass
    except OSError:
        pass


def _launcher_argv() -> list[str] | None:
    """argv prefix that runs unimatrix-send (native launcher on win32, else the script), None when absent."""
    launcher = Path(_launcher(True)) if sys.platform == "win32" else None
    if launcher is not None and launcher.is_file():
        return [str(launcher)]
    script = _send_script()
    return [sys.executable, str(script)] if script.is_file() else None


def roster_rows(runner: Any = None, timeout: float = ROSTER_TIMEOUT_SECONDS,
                local_claude: set | None = None) -> dict[str, str | None]:
    """Exact router-roster names mapped to their box (None when '-'), from `unimatrix-send --list`.

    Names listed with THIS-BOX `yes` and VENDOR `claude` are added to `local_claude` when given. Empty when the
    launcher is absent, fails, times out or prints no table; callers keep the registry verdict.
    """
    command = _launcher_argv()
    if command is None:
        return {}
    try:
        done = (runner or _run)([*command, "--list"], timeout)
    except (subprocess.TimeoutExpired, OSError):
        return {}
    if getattr(done, "returncode", 1) != 0:
        return {}
    rows: dict[str, str | None] = {}
    header: list[str] = []
    for line in (done.stdout or "").splitlines():
        cells = line.split("\t")
        if cells[0] == "NAME":
            header = cells
        elif header and len(cells) >= 2 and cells[0].strip():
            name, box = cells[0].strip(), cells[1].strip()
            rows.setdefault(name, None if box in ("", "-") else box)
            row = {key.strip(): cell.strip() for key, cell in zip(header, cells)}
            if local_claude is not None and row.get("THIS-BOX") == "yes" and row.get("VENDOR") == "claude":
                local_claude.add(name)
    return rows


def resolve_with_roster(to: str, entries: list[dict], runner: Any = None) -> dict:
    """`resolve` against the session registry; only on `unknown`, an exact name in the router roster is unique.

    A Claude session the roster puts on this box is returned under its name without the box slug, marked `local`.
    """
    resolved = resolve(to, entries)
    if resolved["state"] != "unknown":
        return resolved
    local_claude: set = set()
    roster = roster_rows(runner, local_claude=local_claude)
    if to not in roster:
        return resolved
    address = to
    if to in local_claude:
        slug = _unimatrix("addressing").box_slug(roster[to] or _unimatrix("paths").local_box())
        if slug and len(to) > len(slug) + 1 and to.casefold().endswith(f"-{slug}"):
            address = to[:-len(slug) - 1]
    row = {"address": address, "box": roster[to]}
    got = {"state": "unique", "address": address, "box": roster[to], "candidates": [row], "nearest": []}
    return {**got, "local": [address]} if to in local_claude else got


def _first_line(*streams: Any) -> str:
    for stream in streams:
        for line in (stream or "").splitlines():
            if line.strip():
                return line.strip()
    return ""


def send_once(address: str, text: str, key: str, *, marker_dir: Any = None, runner: Any = None,
              timeout: float = SEND_TIMEOUT_SECONDS) -> dict:
    """Forward `text` to `address` through unimatrix-send at most once per `key`.

    `sent` is True once the send was attempted; `duplicate` is True when `key` was already forwarded.
    `transport` is unimatrix-send's own first output line; `acknowledgement` is always "not observed".
    """
    def result(sent: bool, transport: str, rc: int | None = None, duplicate: bool = False) -> dict:
        return {"sent": sent, "duplicate": duplicate, "transport": transport, "rc": rc,
                "acknowledgement": ACKNOWLEDGEMENT}

    command = _launcher_argv()
    if command is None:
        return result(False, f"not sent: Unimatrix launcher absent under settings-home key {SETTINGS_HOME_KEY}")
    directory = Path(marker_dir) if marker_dir is not None else _unimatrix("paths").state_dir() / "hook-sends"
    now = time.time()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        _prune(directory, now)
    except OSError as exc:
        return result(False, f"not sent: once-only marker unavailable ({type(exc).__name__}: {exc})")
    try:
        fd = os.open(directory / hashlib.sha256(key.encode("utf-8")).hexdigest(),
                     os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return result(False, "already forwarded by hook", duplicate=True)
    except OSError as exc:
        return result(False, f"not sent: once-only marker unavailable ({type(exc).__name__}: {exc})")
    os.close(fd)
    argv = [*command, "--to", address, "--", text]
    try:
        done = (runner or _run)(argv, timeout)
    except subprocess.TimeoutExpired:
        return result(True, f"unconfirmed: unimatrix-send gave no verdict within {timeout}s; "
                            "the message may have been delivered, check before resending")
    except OSError as exc:
        return result(False, f"not sent: unimatrix-send could not start ({type(exc).__name__}: {exc})")
    transport = _first_line(done.stdout, done.stderr) or "unimatrix-send printed no verdict"
    return result(True, transport, done.returncode)
