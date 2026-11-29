"""The per-repo clean-clone slot `<paths.scratch_root>/<repo>/clean-clone/`; `--print-slot` and `--make SOURCE` CLI."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

import _scratch_root  # noqa: E402
from _win_portability import no_console_spawn_kwargs, noninteractive_git_env  # noqa: E402

SLOT_NAME = "clean-clone"
ASIDE_NAME = ".clean-clone-aside"
STAGING_PREFIX = ".clean-clone-new."
CLONE_TIMEOUT_S = 1800


class ScratchRootUnset(RuntimeError):
    """`paths.scratch_root` is unset or names no existing directory."""


class SlotBusy(RuntimeError):
    """The live slot could not be moved aside (a process holds an open handle); the old clone is left in place."""


def scratch_root() -> Path:
    root = _scratch_root._root_from_registry()
    if root is None:
        raise ScratchRootUnset(
            f"{_scratch_root.SCRATCH_ROOT_KEY} is unset or not an existing directory; "
            f"set it with machine-local (no fallback to the system temp volume)"
        )
    return root


def repo_dir(repo: str | os.PathLike | None = None) -> Path:
    """`<scratch_root>/<repo-name>`; `repo` is a name or a path whose last component names the repo."""
    if repo is None:
        from _coordinator_temp import _default_slug

        name = _default_slug()
    else:
        name = Path(repo).resolve().name if os.sep in str(repo) or "/" in str(repo) else str(repo)
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError(f"invalid repo name: {name!r}")
    return scratch_root() / name


def slot_path(repo: str | os.PathLike | None = None) -> Path:
    return repo_dir(repo) / SLOT_NAME


def aside_path(repo: str | os.PathLike | None = None) -> Path:
    """Where displaced clones wait for the reaper; the pass drains it."""
    return repo_dir(repo) / ASIDE_NAME


def _git(args: list[str], cwd: Path | None = None) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        timeout=CLONE_TIMEOUT_S,
        env=noninteractive_git_env(),
        **no_console_spawn_kwargs(),
    )


def make_clean_clone(source: str | os.PathLike, repo: str | os.PathLike | None = None, rev: str | None = None) -> Path:
    """Clone `source` beside the slot, then swap it in; the prior clone is renamed into the aside dir."""
    # trap: two renames are not one atomic swap, so a reader can miss the slot between them; a failed second rename restores the old clone.
    base = repo_dir(repo)
    base.mkdir(parents=True, exist_ok=True)
    slot = base / SLOT_NAME
    aside = base / ASIDE_NAME
    stamp = time.time_ns()
    staging = base / f"{STAGING_PREFIX}{stamp}"
    try:
        _git(["clone", "--quiet", "--no-hardlinks", str(source), str(staging)])
        if rev:
            _git(["checkout", "--quiet", rev], cwd=staging)
        displaced = None
        if slot.exists():
            aside.mkdir(exist_ok=True)
            displaced = aside / f"{SLOT_NAME}.{stamp}"
            try:
                os.rename(slot, displaced)
            except OSError as exc:
                raise SlotBusy(f"cannot move {slot} aside: {exc}") from exc
        try:
            os.rename(staging, slot)
        except OSError:
            if displaced is not None:
                os.rename(displaced, slot)
            raise
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
    return slot


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", help="repo name or path; defaults to the git toplevel of the cwd")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--print-slot", action="store_true")
    mode.add_argument("--make", metavar="SOURCE")
    ap.add_argument("--rev")
    args = ap.parse_args(argv)
    try:
        if args.print_slot:
            print(slot_path(args.repo))
        else:
            print(make_clean_clone(args.make, args.repo, args.rev))
    except (ScratchRootUnset, SlotBusy, ValueError, subprocess.SubprocessError) as exc:
        print(f"clean-clone-slot: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
