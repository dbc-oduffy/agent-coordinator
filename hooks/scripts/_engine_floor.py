"""Plugin-to-engine floor check: is an engine root's git HEAD behind the pin?

`check_engine_floor(engine_root)` compares the engine root's own git HEAD (read
by plain file reads, no subprocess) against the plugin-owned floor in
`coordinator/engine-floor.json`: a `floors` list of (repo, version, min_engine_sha) entries,
the engine repo read from the engine root's origin remote. The floor is selected by repo, so
both shas live in one repo's commit space; no floor for the repo (or a null sha) is
`indeterminate`, and `version` is a label never compared. A `behind` verdict is reported, never refused: this module has no
refusal branch and callers treat it as a notice. Ancestry is read from a JSON
cache under the settings home and `check_engine_floor` never spawns: an uncached
(running sha, floor sha) pair is `indeterminate` with a deferred-decision cause.
The `engine-floor-decide` CLI, off the hook path, runs one `git merge-base
--is-ancestor` (`decide_ancestry`) and records the verdict through
`record_ancestry`.

Contract: never raises. Anything unreadable is `indeterminate` with a cause,
and an indeterminate engine is never treated as behind.

Negative-spec: do not import coordinator_core, and do not use the engine's
"mirror-stamp" (the engine's Percolate-Source-Head trailer) as the
stamp: it is a sha the klabauter clone cannot run merge-base on.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple, Optional

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _win_portability import no_console_spawn_kwargs, noninteractive_git_env  # noqa: E402

STATE_CLEAN = "clean"
STATE_BEHIND = "behind"
STATE_INDETERMINATE = "indeterminate"

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_CACHE_NAME = "engine-floor-ancestry.json"
_CACHED_UNDECIDED = "undecided"
_UNDECIDED_CAUSE = "git merge-base could not decide"
_DEFERRED_CAUSE = "ancestry not yet decided"
_TIMEOUT_SECONDS = 30


class FloorVerdict(NamedTuple):
    """`state` is clean|behind|indeterminate; `floor`/`stamp` are shas or None;
    `cause` explains an indeterminate (or is "" otherwise)."""

    state: str
    floor: Optional[str]
    stamp: Optional[str]
    cause: str


def _floor_file() -> Path:
    return Path(__file__).resolve().parents[2] / "engine-floor.json"


def _decide_cli() -> Path:
    return Path(__file__).resolve().parents[2] / "bin" / "engine-floor-decide.py"


def _with_remedy(cause: str, remedy: str) -> str:
    """`cause` plus the CLI remedy, only where the CLI exists: a published plugin does not ship it."""
    return f"{cause}; {remedy}" if _decide_cli().is_file() else cause


def _load_floors() -> list:
    """The validated `floors` list of {repo, version, min_engine_sha}."""
    data = json.loads(_floor_file().read_text(encoding="utf-8"))
    floors = data["floors"]
    if not isinstance(floors, list) or not floors:
        raise ValueError("floors is not a non-empty list")
    out = []
    for entry in floors:
        repo = str(entry["repo"]).strip().lower()
        version = str(entry["version"]).strip()
        if not repo or not version:
            raise ValueError("floor entry lacks repo or version")
        sha = entry.get("min_engine_sha")
        if sha is not None:
            sha = str(sha).strip().lower()
            if not _SHA_RE.match(sha):
                raise ValueError("min_engine_sha for %s is not a 40-hex sha" % repo)
        out.append({"repo": repo, "version": version, "min_engine_sha": sha})
    return out


def _select_floor(floors: list, repo: str) -> Optional[dict]:
    for entry in floors:
        if entry["repo"] == repo:
            return entry
    return None


def _read_floor(repo: Optional[str] = None) -> str:
    """The floor sha for `repo` (default: first declared); raises when none."""
    floors = _load_floors()
    if repo is None:
        for entry in floors:
            if entry["min_engine_sha"]:
                return entry["min_engine_sha"]
        raise ValueError("no floor sha declared")
    entry = _select_floor(floors, repo.strip().lower())
    if entry is None or not entry["min_engine_sha"]:
        raise ValueError("no floor declared for %s" % repo)
    return entry["min_engine_sha"]


def _git_dir(engine_root: Path) -> Path:
    dot_git = engine_root / ".git"
    if dot_git.is_dir():
        return dot_git
    text = dot_git.read_text(encoding="utf-8").strip()
    if not text.startswith("gitdir:"):
        raise ValueError(".git file has no gitdir pointer")
    target = Path(text[len("gitdir:"):].strip())
    return target if target.is_absolute() else (engine_root / target).resolve()


def _common_dir(git_dir: Path) -> Path:
    pointer = git_dir / "commondir"
    if pointer.is_file():
        target = Path(pointer.read_text(encoding="utf-8").strip())
        return target if target.is_absolute() else (git_dir / target).resolve()
    return git_dir


def _read_head_sha(engine_root: Path) -> str:
    """The engine root's HEAD commit sha from plain file reads."""
    git_dir = _git_dir(engine_root)
    head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    if not head.startswith("ref:"):
        sha = head.lower()
        if not _SHA_RE.match(sha):
            raise ValueError("detached HEAD is not a 40-hex sha")
        return sha
    ref = head[len("ref:"):].strip()
    common = _common_dir(git_dir)
    for base in (git_dir, common):
        loose = base / ref
        if loose.is_file():
            sha = loose.read_text(encoding="utf-8").strip().lower()
            if _SHA_RE.match(sha):
                return sha
            raise ValueError("loose ref is not a 40-hex sha")
    packed = common / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            if not line or line[0] in "#^":
                continue
            sha, _, name = line.partition(" ")
            if name.strip() == ref and _SHA_RE.match(sha.lower()):
                return sha.lower()
    raise ValueError("HEAD ref %s not found in loose refs or packed-refs" % ref)


_REMOTE_ORIGIN_RE = re.compile(r'^\[\s*remote\s+"origin"\s*\]', re.IGNORECASE)
_URL_RE = re.compile(r"^\s*url\s*=\s*(.*?)\s*$", re.IGNORECASE)


def _normalise_repo_name(url: str) -> str:
    """Basename of a remote URL (https, ssh, scp-style or local path), lowercased, without `.git`."""
    text = url.strip().strip('"').rstrip("/\\")
    if text.lower().endswith(".git"):
        text = text[:-4]
    text = text.rstrip("/\\")
    parts = [p for p in re.split(r"[/\\:]", text) if p]
    if not parts:
        raise ValueError("origin url %r has no repository name" % url)
    return parts[-1].lower()


def _read_origin_repo(engine_root: Path) -> str:
    """The engine repo's name from the origin remote, by plain read of the common dir's config."""
    config = _common_dir(_git_dir(engine_root)) / "config"
    in_origin = False
    for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_origin = bool(_REMOTE_ORIGIN_RE.match(stripped))
            continue
        if in_origin:
            m = _URL_RE.match(line)
            if m:
                return _normalise_repo_name(m.group(1))
    raise ValueError("no [remote \"origin\"] url in git config")


_DEFAULT_REPO = "agent-klabauter"


def _cache_path() -> Path:
    from _engine_root import _settings_home

    return _settings_home() / _CACHE_NAME


def _cache_load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _cache_store(path: Path, key: str, verdict: str) -> None:
    """Atomic update (temp file + os.replace): concurrent hook processes share
    the cache. A failed write is dropped; the next call just re-asks git."""
    import tempfile

    tmp_name = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = _cache_load(path)
        data[key] = verdict
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=_CACHE_NAME, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp_name, path)
        tmp_name = None
    except OSError:
        pass
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _cache_key(repo: str, stamp: str, floor: str) -> str:
    return "%s:%s:%s" % (repo, stamp, floor)


def record_ancestry(floor: str, stamp: str, verdict: str, repo: str = _DEFAULT_REPO) -> None:
    """Persist an ancestry verdict for (repo, stamp, floor); never raises."""
    try:
        if verdict not in (STATE_CLEAN, STATE_BEHIND, _CACHED_UNDECIDED):
            return
        _cache_store(_cache_path(), _cache_key(repo, stamp, floor), verdict)
    except Exception:  # noqa: BLE001 - the never-raise contract
        pass


def _git_env() -> dict:
    """The environment minus every GIT_* override, so `-C <root>` alone picks the repository."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def decide_ancestry(engine_root: str, floor: str, stamp: str) -> str:
    """Is `floor` an ancestor of `stamp`? clean (rc 0) | behind (rc 1) | undecided
    (any other rc, timeout or spawn failure). Spawns one `git merge-base`; never raises."""
    import subprocess

    try:
        proc = subprocess.run(
            ["git", "-C", str(engine_root), "merge-base", "--is-ancestor", floor, stamp],
            env=noninteractive_git_env(_git_env()),
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            **no_console_spawn_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):
        return _CACHED_UNDECIDED
    if proc.returncode == 0:
        return STATE_CLEAN
    if proc.returncode == 1:
        return STATE_BEHIND
    return _CACHED_UNDECIDED


def check_engine_floor(engine_root: str) -> FloorVerdict:
    """Classify `engine_root` against the plugin floor. Never raises."""
    floor = None
    stamp = None
    try:
        try:
            floors = _load_floors()
        except Exception as exc:  # noqa: BLE001 - floor unreadable is indeterminate
            return FloorVerdict(STATE_INDETERMINATE, None, None, "floor unreadable: %s" % exc)
        try:
            stamp = _read_head_sha(Path(engine_root))
        except Exception as exc:  # noqa: BLE001 - unstamped engine is never behind
            return FloorVerdict(STATE_INDETERMINATE, None, None, "stamp unreadable: %s" % exc)
        try:
            repo = _read_origin_repo(Path(engine_root))
        except Exception as exc:  # noqa: BLE001 - an engine of unknown repo is never behind
            return FloorVerdict(STATE_INDETERMINATE, None, stamp, "engine repo unreadable: %s" % exc)
        entry = _select_floor(floors, repo)
        if entry is None or not entry["min_engine_sha"]:
            return FloorVerdict(STATE_INDETERMINATE, None, stamp, "no floor declared for %s" % repo)
        floor = entry["min_engine_sha"]
        if stamp == floor:
            return FloorVerdict(STATE_CLEAN, floor, stamp, "")
        key = _cache_key(repo, stamp, floor)
        try:
            cache = _cache_path()
            cached = _cache_load(cache).get(key)
        except Exception:  # noqa: BLE001 - cache trouble is a miss
            cached = None
        if cached in (STATE_CLEAN, STATE_BEHIND):
            return FloorVerdict(cached, floor, stamp, "")
        if cached == _CACHED_UNDECIDED:
            return FloorVerdict(STATE_INDETERMINATE, floor, stamp, _with_remedy(_UNDECIDED_CAUSE, "rerun engine-floor-decide"))
        return FloorVerdict(STATE_INDETERMINATE, floor, stamp, _with_remedy(_DEFERRED_CAUSE, "run engine-floor-decide off the hook path"))
    except Exception as exc:  # noqa: BLE001 - the never-raise contract
        return FloorVerdict(STATE_INDETERMINATE, floor, stamp, "unexpected: %s" % exc)
