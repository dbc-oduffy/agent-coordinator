"""SessionStart hook — self-heals `engine.working_repos.content_root` AND
`repos.content_root` in the machine-local registry.

`engine.working_repos.*` is `idempotent-regeneratable` target state. The content-root
key is operator-set and has no install-time self-registration, so a fresh clone, a wiped
registry, or a typo leaves it absent or wrong. This hook closes that gap from this repo's own
plane.

Contract:
  stdin   — SessionStart JSON payload. The hook resolves its OWN root from `__file__` alone;
            the payload is read only for `cwd` (to locate a DIFFERENT repo, rung 1, see
            `_scan_for_content_clone`) and `transcript_path` (see `_ensure_memory_dir_exists`).
            Read once and cached by `_read_stdin_payload`.
  stdout  — nothing (registered `async: true`; the value is the registry side effect).
  exit 0  — always. Fail open at every step: unresolvable settings home, unreadable registry,
            missing `_machine_local.py`, a failed or timed-out `machine-local set` all degrade
            to a silent no-op.

Idempotence: reads the current value first (`_engine_root._registry_value`, the zero-spawn TOML
reader) and writes nothing when it already matches this repo's root.

Third, independent step: `_ensure_memory_dir_exists()` recreates THIS session's
`~/.claude/projects/<slug>/memory/` directory when the harness has not (the harness creates it
lazily and does not persist it once emptied). It runs whenever `root` resolves, regardless of
the registry writes.

Second key, `repos.content_root` — the only sibling-map key this hook writes. Write-when-absent
only, never overwritten: a box may hold several clones with the operator pointing the sibling
map at one. A registry holding only the pair's other name (read through
`_content_root_registry.content_root_value`) counts as the content root for the other-clone
guard and blocks the seed when it names a different path; the other name is never written. A
SEPARATE namespace from `engine.working_repos.content_root` by design.

Write path: `_registry_write.machine_local_set` runs the `_machine_local.py` implementation
under `sys.executable` — never the `machine-local` forwarders. The write is isolated in
`_write_registry_value()`, a patchable module-level function, so tests substitute a recorder.

Wrong-repo guard: this hook must NEVER register a tree that is not this repo's own working tree
(a false positive diverts a consumer repo's session away from the published engine).
The guard is `.coordinator-dev-repo` at the repo root (never `coordinator/`-relative) carrying
exactly `role: content-root`. The sentinel is structurally absent from every OSS install, since
percolation never touches the repo root.

Matcher: the exhaustive `startup|resume|clear|compact|fork` set, safe because the hook is
idempotent.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)
try:
    from _engine_root import (  # noqa: E402
        _registry_value as _engine_registry_value,
        _settings_home_registry_dir,
    )
except Exception:
    # Defensive fallback — a hook script copied/deployed WITHOUT its sibling
    # _engine_root.py (e.g. an isolated test harness, or a partial deploy)
    # must still fail-open rather than crash on import.
    def _engine_registry_value(reg_dir, key) -> None:  # type: ignore[no-redef]
        return None

    def _settings_home_registry_dir() -> None:  # type: ignore[no-redef]
        return None

try:
    from _content_root_registry import content_root_value as _content_root_value
except Exception:
    # Partial-deploy defence: without the helper only the direct key is read.
    def _content_root_value(reg_dir) -> "Optional[str]":  # type: ignore[no-redef]
        return _engine_registry_value(reg_dir, "repos.content_root")

try:
    from _author_root_paths import _content_root_pointer_paths
except Exception:
    # Partial-deploy defence: without the sibling there is no pointer to write.
    def _content_root_pointer_paths() -> "list[Path]":  # type: ignore[no-redef]
        return []

try:
    from _registry_write import machine_local_set as _machine_local_set
except Exception:
    # Partial-deploy defence, same shape as the _engine_root import above: a
    # hook script without its sibling write seam must no-op, never crash.
    def _machine_local_set(key, value) -> None:  # type: ignore[no-redef]
        return None


_REGISTRY_KEY = "engine.working_repos.content_root"
_CONTENT_ROOT_REGISTRY_KEY = "repos.content_root"
_SENTINEL_NAME = ".coordinator-dev-repo"
_EXPECTED_ROLE = "content-root"

#: The auto-memory subdirectory name under a session's own project directory
#: (`~/.claude/projects/<slug>/memory/`) -- see `_ensure_memory_dir_exists`.
_MEMORY_DIRNAME = "memory"


#: Ceiling on directories stat'd by the rung-1 scan. The scan is a bounded
#: probe of named positions, never a filesystem walk -- a walk that eventually
#: finds something sentinel-shaped is the false positive the guard exists to
#: make impossible, and it would cost a SessionStart hook real latency.
_MAX_SCAN_CANDIDATES = 64


def _repo_root() -> Path:
    """The `__file__`-anchored candidate — rung 0, the DEV layout.

    `__file__` = <repo>/coordinator/hooks/scripts/<this file>.py — three
    parents up reaches <repo>.

    trap: this depth is layout-specific, which is why it is a candidate and
    not the answer. Under the OSS/marketplace layout the plugin root IS the
    repo root, so `parents[3]` overshoots the clone; that directory carries no
    sentinel, the guard declines it, and this hook no-ops. See
    `_scan_for_content_clone`.
    """
    return Path(__file__).resolve().parents[3]


_PAYLOAD_CACHE: dict = {}
_PAYLOAD_READ_DONE = False


def _read_stdin_payload() -> dict:
    """The SessionStart JSON payload, parsed once and cached for the life of
    this process.

    invariant: stdin can only be consumed once, so every caller routes through
    this single read. Never raises: an unreadable stream, or a body that fails
    to parse or is not a dict, caches `{}`.
    """
    global _PAYLOAD_CACHE, _PAYLOAD_READ_DONE
    if _PAYLOAD_READ_DONE:
        return _PAYLOAD_CACHE
    _PAYLOAD_READ_DONE = True
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw)
        if isinstance(payload, dict):
            _PAYLOAD_CACHE = payload
    except Exception:
        pass
    return _PAYLOAD_CACHE


def _payload_cwd() -> "Optional[str]":
    """The SessionStart payload's `cwd`, or None.

    Used only to locate a DIFFERENT repo — the content clone — when the
    running plugin is a publish mirror sharing no path prefix with it. Nothing
    is accepted on the strength of cwd: every candidate still has to clear
    `_is_genuine_content_repo`.
    """
    cwd = _read_stdin_payload().get("cwd")
    return cwd if isinstance(cwd, str) and cwd else None


def _payload_transcript_path() -> "Optional[str]":
    """The SessionStart payload's `transcript_path`, or None.

    Consumed only by `_ensure_memory_dir_exists()`: the transcript path is the
    harness's own answer to where this session's project directory lives, so no
    project-slug algorithm is recomputed here.
    """
    transcript_path = _read_stdin_payload().get("transcript_path")
    return transcript_path if isinstance(transcript_path, str) and transcript_path else None


def _scan_for_content_clone(payload_cwd: "Optional[str]") -> "Optional[Path]":
    """Rung 1 — find the content clone when rung 0's candidate is not it.

    For a container serving the plugin from the OSS publish mirror while the
    fleet's clones sit elsewhere, with no path relation to the mirror.

    Candidates, in order, capped at `_MAX_SCAN_CANDIDATES`: the payload cwd,
    each of its first three ancestors, and each ancestor's immediate
    subdirectories. Acceptance is `_is_genuine_content_repo` and nothing else,
    so a directory without the sentinel role is never returned, however it
    was reached.
    """
    if not payload_cwd:
        return None
    try:
        start = Path(payload_cwd).resolve()
    except Exception:
        return None

    seen: "set[Path]" = set()
    checked = 0
    for base in (start, *list(start.parents)[:3]):
        for candidate in (base, *_immediate_subdirs(base)):
            if candidate in seen:
                continue
            seen.add(candidate)
            checked += 1
            if checked > _MAX_SCAN_CANDIDATES:
                return None
            try:
                if _is_genuine_content_repo(candidate):
                    return candidate
            except Exception:
                continue
    return None


def _immediate_subdirs(base: Path) -> "list[Path]":
    """`base`'s immediate subdirectories, or empty on any read failure."""
    try:
        return sorted(child for child in base.iterdir() if child.is_dir())
    except Exception:
        return []


def _write_content_root_pointer(root_str: str) -> None:
    """Write the content-root pointer to both locations the fences read.

    Write-when-absent-or-different: a pointer already naming this clone is
    left untouched, and one naming a DIFFERENT clone is overwritten. `main`
    never reaches this when the registry names another clone
    (`_registry_names_other_clone`).

    Fail open per leg: one unwritable location never stops the other.
    """
    for pointer in _content_root_pointer_paths():
        try:
            if pointer.is_file() and pointer.read_text(encoding="utf-8").strip() == root_str:
                continue
        except Exception:
            pass
        try:
            pointer.parent.mkdir(parents=True, exist_ok=True)
            tmp = pointer.with_name(pointer.name + ".tmp-%d" % os.getpid())
            try:
                tmp.write_text(root_str + "\n", encoding="utf-8")
                os.replace(tmp, pointer)
            except BaseException:
                tmp.unlink(missing_ok=True)
                raise
        except Exception:
            continue


def _sentinel_role(root: Path) -> "Optional[str]":
    """The sentinel's `role:` value, `""` when the sentinel has no `role:` line,
    or None when the sentinel is absent or unreadable.

    Parses line-by-line like `_scan_dev_repo_marker` in `templates/bin/_machine_local.py`:
    blank and `#` lines are skipped, and only a line whose stripped form starts
    with `role:` counts. Never raises.
    """
    sentinel = root / _SENTINEL_NAME
    try:
        if not sentinel.is_file():
            return None
        text = sentinel.read_text(encoding="utf-8")
    except Exception:
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("role:"):
            return stripped[len("role:"):].strip()
    return ""


def _is_genuine_content_repo(root: Path) -> bool:
    """Wrong-repo guard: the sentinel's `role:` equals `content-root` exactly.

    A substring check would also match a prefix-sharing role such as
    `content-root-fork`. Never raises; any read failure is "not confirmed", the
    fail-closed direction for a guard preventing a false-positive registration.
    """
    return _sentinel_role(root) == _EXPECTED_ROLE


def _write_registry_value(key: str, value: str) -> None:
    """Injectable write step — the ONE function this hook's tests patch out
    rather than actually shelling out. Never raises (the shared seam fails
    open internally, and the caller wraps it too): any resolution failure,
    missing implementation, spawn failure, or timeout is a silent no-op.
    """
    _machine_local_set(key, value)


def _resolve_content_clone() -> Optional[Path]:
    """The confirmed content clone, or None — rung 0 then rung 1.

    Both rungs are accepted on the same guard, so this returns only a tree
    whose `.coordinator-dev-repo` carries `role: content-root`.
    """
    try:
        rung0 = _repo_root()
    except Exception:
        rung0 = None
    if rung0 is not None:
        try:
            if _is_genuine_content_repo(rung0):
                return rung0
        except Exception:
            pass
    try:
        return _scan_for_content_clone(_payload_cwd())
    except Exception:
        return None


def _ensure_memory_dir_exists() -> None:
    """Self-heal step: recreate THIS session's own
    `~/.claude/projects/<slug>/memory/` directory if the harness has not
    (yet) lazily created it.

    The harness's SessionStart prompt says this directory "already exists",
    but it is created lazily on first write and not persisted once emptied, so
    the assertion is false on any slug currently empty. Called only after
    `root` has cleared the wrong-repo guard.

    Fails open: a missing or unreadable `transcript_path`, or an unwritable
    directory, is a silent no-op.
    """
    transcript_path = _payload_transcript_path()
    if not transcript_path:
        return
    try:
        project_dir = Path(transcript_path).parent
        (project_dir / _MEMORY_DIRNAME).mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def main() -> int:
    root = _resolve_content_clone()
    if root is None:
        return 0  # not confirmed anywhere — never register

    try:
        _ensure_memory_dir_exists()
    except Exception:
        # Defence in depth -- the function already fails open internally,
        # same posture as every other call site in this hook.
        pass

    try:
        reg_dir = _settings_home_registry_dir()
        if reg_dir is None:
            return 0
    except Exception:
        return 0

    root_str = str(root)

    if _registry_names_other_clone(reg_dir, root):
        return 0  # the registry is the operator's choice; this session is the stale clone

    try:
        _write_content_root_pointer(root_str)
    except Exception:
        pass

    try:
        current = _engine_registry_value(reg_dir, _REGISTRY_KEY)
    except Exception:
        current = None

    if current == root_str:
        try:
            _maybe_seed_content_root(reg_dir, root_str)
        except Exception:
            pass
        return 0  # engine key already correct — no write for it

    try:
        _write_registry_value(_REGISTRY_KEY, root_str)
    except Exception:
        # _write_registry_value already fails open internally, but this call
        # site swallows unconditionally too: a SessionStart hook erroring is
        # worse than one that silently no-ops.
        pass

    try:
        _maybe_seed_content_root(reg_dir, root_str)
    except Exception:
        pass

    return 0


def _registry_names_other_clone(reg_dir, root: Path) -> bool:
    """True when the registered content root names a different, existing clone.

    The registered path counts as a clone when its sentinel has
    `role: content-root` or no `role:` line, so a registered clone that has
    not yet pulled the role line still blocks a write from a second clone; the
    rung-0 and scan guards stay exact. The registry then decides where the
    content tree lives, and a session running from another clone writes
    nothing. A value that is absent, dead, or names this clone returns False,
    so self-heal holds.
    """
    try:
        value = _content_root_value(reg_dir)
        if not value:
            return False
        registered = Path(value)
        if not registered.is_dir() or _sentinel_role(registered) not in (_EXPECTED_ROLE, ""):
            return False
        return os.path.normcase(str(registered.resolve())) != os.path.normcase(str(root.resolve()))
    except Exception:
        return False


def _same_path(a: str, b: str) -> bool:
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))
    except Exception:
        return False


def _maybe_seed_content_root(reg_dir, root_str: str) -> None:
    """Write-when-absent-only seed for `repos.content_root` — see module
    docstring's "Second key" section. A non-empty direct key is the operator's
    choice and is left alone; a value under the pair's other name naming a
    different path also blocks the seed. The other name is never written.
    """
    try:
        current = _engine_registry_value(reg_dir, _CONTENT_ROOT_REGISTRY_KEY)
    except Exception:
        current = None
    if current:
        return

    try:
        other = _content_root_value(reg_dir)
    except Exception:
        other = None
    if other and not _same_path(other, root_str):
        return

    _write_registry_value(_CONTENT_ROOT_REGISTRY_KEY, root_str)


if __name__ == "__main__":
    sys.exit(main())
