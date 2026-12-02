"""Single Temp root for fleet tooling: <gettempdir()>/coordinator/<repo-slug>/.

Stdlib only; hooks import this before engine resolution.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _author_root_paths import content_root_name  # noqa: E402
from _win_portability import no_console_spawn_kwargs, noninteractive_git_env  # noqa: E402

_ROOT_NAME = "coordinator"
_FLEET_SLUG = "_fleet"
TEMP_ROOT_KEY = "paths.temp_root"
ALLOWLIST_KEY = "paths.c_drive_allowlist"
DEFAULT_ALLOWLIST = ("agent-klabauter", "group-em", "general-work", "project-rag")
_KEY_CACHE: dict[str, str | None] = {}


def _default_slug() -> str:
    """Directory name of the git toplevel, else of the cwd."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
            env=noninteractive_git_env(),
            **no_console_spawn_kwargs(),
        )
        top = out.stdout.strip()
        if out.returncode == 0 and top:
            return Path(top).name
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.cwd().name


def _read_key(key: str) -> str | None:
    """Machine-local value of `key` via the shared kernel loader; None on any miss or read error."""
    try:
        import _scratch_root

        kernel = _scratch_root._kernel()
        layers = kernel._build_resolution_layers(kernel._registry_dir())
        rc, value = kernel.resolve_one(key, layers)
        if rc != kernel.EXIT_OK or not value or not value.strip():
            return None
        return value.strip()
    except (Exception, SystemExit):
        return None


def _cached_key(key: str) -> str | None:
    if key not in _KEY_CACHE:
        _KEY_CACHE[key] = _read_key(key)
    return _KEY_CACHE[key]


def _placed_root() -> Path | None:
    """`paths.temp_root` when it names an existing directory; None otherwise."""
    value = _cached_key(TEMP_ROOT_KEY)
    if not value:
        return None
    root = Path(value).expanduser()
    return root if root.is_dir() else None


def _normalise_slug(slug: str) -> str:
    return slug.casefold().lstrip("_")


def placement_allowlist() -> frozenset[str]:
    """Normalised slugs that stay on the system drive: `paths.c_drive_allowlist` (comma-separated) else the default plus the content root."""
    value = _cached_key(ALLOWLIST_KEY)
    names = [part.strip() for part in value.split(",")] if value else [*DEFAULT_ALLOWLIST, content_root_name() or ""]
    return frozenset(_normalise_slug(name) for name in names if name)


def coordinator_temp_base(slug: str | None = None) -> Path:
    """Return the base holding `slug` without creating it; slug=None returns the legacy <gettempdir()>/coordinator.

    A placed base (`<paths.temp_root>/coordinator`) holds a slug that is neither allowlisted nor `_fleet`.
    """
    legacy = Path(tempfile.gettempdir()) / _ROOT_NAME
    if slug is None or slug == _FLEET_SLUG or _normalise_slug(slug) in placement_allowlist():
        return legacy
    placed = _placed_root()
    return placed / _ROOT_NAME if placed is not None else legacy


def coordinator_temp_bases() -> list[Path]:
    """Every base a scanner must cover: the legacy base always, the placed base when configured."""
    bases = [coordinator_temp_base()]
    placed = _placed_root()
    if placed is not None and placed / _ROOT_NAME not in bases:
        bases.append(placed / _ROOT_NAME)
    return bases


def claude_temp_base() -> Path:
    """Return <gettempdir()>/claude (the harness scratchpad root) without creating it."""
    return Path(tempfile.gettempdir()) / "claude"


def is_link(entry: os.DirEntry) -> bool:
    """A symlink or a Windows junction; neither is descended or counted."""
    # trap: DirEntry.is_symlink() is False for a junction, and is_dir(follow_symlinks=False) descends it.
    return entry.is_symlink() or bool(getattr(entry, "is_junction", lambda: False)())


def tree_bytes(top: str | Path, deadline: float, max_entries: int | None = None) -> dict:
    """Bounded link-free size of `top`; `complete` is false when a bound hit (bytes is then a lower bound)."""
    total = files = 0
    complete = True
    stack = [str(top)]
    while stack:
        if (max_entries is not None and files >= max_entries) or time.monotonic() >= deadline:
            complete = False
            break
        try:
            with os.scandir(stack.pop()) as it:
                for entry in it:
                    try:
                        if is_link(entry):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                            files += 1
                    except OSError:
                        continue
        except OSError:
            continue
    return {"bytes": total, "files": files, "complete": complete}


def temp_census(base: str | Path, deadline: float, max_entries: int | None = None) -> dict:
    """Link-free bytes per slug and per `<slug>/<first-level child>`; `complete` is false when any bound hit."""
    by_slug: dict[str, int] = {}
    by_producer: dict[str, int] = {}
    complete = True
    try:
        slugs = list(os.scandir(base))
    except OSError:
        return {"by_slug": by_slug, "by_producer": by_producer, "complete": True}
    for slug_entry in slugs:
        try:
            if is_link(slug_entry) or not slug_entry.is_dir(follow_symlinks=False):
                continue
            children = list(os.scandir(slug_entry.path))
        except OSError:
            continue
        slug_total = 0
        for child in children:
            try:
                if is_link(child):
                    continue
                if child.is_dir(follow_symlinks=False):
                    size = tree_bytes(child.path, deadline, max_entries)
                    nbytes = size["bytes"]
                    complete = complete and size["complete"]
                else:
                    nbytes = child.stat(follow_symlinks=False).st_size
            except OSError:
                continue
            by_producer[f"{slug_entry.name}/{child.name}"] = nbytes
            slug_total += nbytes
        by_slug[slug_entry.name] = slug_total
    return {"by_slug": by_slug, "by_producer": by_producer, "complete": complete}


def coordinator_temp_root(repo_slug: str | None = None) -> Path:
    """Return (creating it) <base>/<slug>, base per `coordinator_temp_base(slug)`; slug defaults to the git toplevel name."""
    root = _resolve_root(repo_slug)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _resolve_root(repo_slug: str | None) -> Path:
    slug = repo_slug or _default_slug()
    if not slug or slug in (".", "..") or "/" in slug or "\\" in slug:
        raise ValueError(f"invalid coordinator temp slug: {slug!r}")
    return coordinator_temp_base(slug) / slug


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 2 and args[0] == "--where":
        print(_resolve_root(args[1]))
        return 0
    print("usage: _coordinator_temp.py --where <slug>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
