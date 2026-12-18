"""Merge every active per-box day branch into every other one on origin, so a fix landed on one
box reaches every box without a human.

Each box commits to its own `<owner>/<box>/<YYYY-MM-DD>[toDD][-N]` branch, and the only inbound
flow to it was origin/main, which moves only on a PM merge. Each run true-merges every active day
branch plus origin/main into one integration commit and moves each box's latest active branch (the
target) to it: by fast-forward where the box has nothing newer, else by merging it in. Pushes never
force, so the boxes converge on one sha. A box absorbs the result through the engine's push ladder
(reject -> merge origin/<own> -> re-push) on its next auto-push.

Works only in a bare mirror under the settings home, via `git merge-tree --write-tree` and
`git commit-tree`; it never touches a working tree. A conflicting source is left out of the
integration and recorded in the report (a target that conflicts with the integration takes each
source it can merge cleanly instead); a push rejected because the box pushed meanwhile is retried on the next run.

Usage:
  python3 _converge_box_branches.py --origin <url> [--mirror <dir>] [--days 7] [--dry-run] [--report <path>]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

_HOOKS_DIR = Path(__file__).resolve().parent
if str(_HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOKS_DIR))

from _win_portability import no_console_spawn_kwargs  # noqa: E402

DAY_BRANCH_RE = re.compile(r"^(?P<owner>[^/]+)/(?P<box>[^/]+)/\d{4}-\d{2}-\d{2}(?:to\d{2})?(?:-\d+)?$")
REMOTE_PREFIX = "refs/remotes/origin/"
LOCK_STALE_S = 3600


def settings_home() -> Path:
    env = os.environ.get("COORDINATOR_SETTINGS_HOME")
    if env:
        return Path(env)
    return Path(os.environ.get("CLAUDE_HOME") or Path.home()) / ".agent-coordinator-settings"


def default_mirror(origin: str) -> Path:
    name = re.sub(r"[^A-Za-z0-9._-]", "_", origin.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git"))
    return settings_home() / "cache" / "box-branch-converge" / f"{name}.git"


def git(mirror: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    proc = subprocess.run(["git", "--git-dir", str(mirror), *args], capture_output=True, text=True,
                          env=env, timeout=600, **no_console_spawn_kwargs())
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {proc.stderr.strip()[:400]}")
    return proc


BLOB_FILTER = "blob:none"


def _remove_tree(path: Path) -> None:
    def _writable(func: Callable[[str], None], target: str, _exc: object) -> None:
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onerror=_writable)


def ensure_mirror(origin: str, mirror: Path) -> None:
    """Fetch origin's heads into `mirror`, a blobless partial clone: commits and trees only, blobs
    fetched lazily by merge-tree. A mirror without the blob filter predates this and holds a full
    pack the filter would never shrink, so it is removed (a private cache) and rebuilt."""
    if (mirror / "HEAD").is_file():
        filtered = git(mirror, "config", "--get", "remote.origin.partialclonefilter", check=False).stdout.strip()
        if filtered != BLOB_FILTER:
            _remove_tree(mirror)
    if not (mirror / "HEAD").is_file():
        mirror.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "--bare", str(mirror)], check=True, capture_output=True,
                       **no_console_spawn_kwargs())
        git(mirror, "remote", "add", "origin", origin)
        git(mirror, "config", "remote.origin.promisor", "true")
        git(mirror, "config", "remote.origin.partialclonefilter", BLOB_FILTER)
    else:
        git(mirror, "remote", "set-url", "origin", origin)
    git(mirror, "fetch", "-q", "--prune", f"--filter={BLOB_FILTER}", "origin", f"+refs/heads/*:{REMOTE_PREFIX}*")


def active_branches(mirror: Path, days: int, now: float) -> dict:
    """name -> (sha, committer epoch) for each day-shaped origin branch committed within `days`."""
    out = git(mirror, "for-each-ref", "--format=%(refname) %(objectname) %(committerdate:unix)",
              REMOTE_PREFIX).stdout
    found = {}
    for line in out.splitlines():
        ref, sha, ts = line.split()
        name = ref[len(REMOTE_PREFIX):]
        if DAY_BRANCH_RE.match(name) and now - int(ts) <= days * 86400:
            found[name] = (sha, int(ts))
    return found


def pick_targets(branches: dict) -> list:
    """The most recently committed active branch per (owner, box)."""
    latest = {}
    for name, (_sha, ts) in branches.items():
        m = DAY_BRANCH_RE.match(name)
        if m is None:
            continue
        key = (m["owner"], m["box"])
        if key not in latest or ts > branches[latest[key]][1]:
            latest[key] = name
    return sorted(latest.values())


def is_ancestor(mirror: Path, a: str, b: str) -> bool:
    return git(mirror, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def try_merge(mirror: Path, ours: str, theirs: str, msg: str) -> tuple[str | None, str | None]:
    """(new tip, None) on a clean true merge, (None, None) on conflict, (None, error) on failure."""
    mt = git(mirror, "merge-tree", "--write-tree", "--no-messages", ours, theirs, check=False)
    if mt.returncode == 1:
        return None, None
    if mt.returncode != 0:
        return None, mt.stderr.strip()[:300]
    tree = mt.stdout.split()[0]
    return git(mirror, "commit-tree", tree, "-p", ours, "-p", theirs, "-m", msg).stdout.strip(), None


def integrate(mirror: Path, sources: list) -> tuple[str, list, list]:
    """Fold every source into one commit; returns (tip, folded names, conflicting names).

    invariant: a source already contained adds no commit and a contained tip fast-forwards, so once
    every box sits on the result a rerun folds nothing and mints nothing.
    """
    tip, folded, conflicts = "", [], []
    for name, sha in sources:
        if not tip or is_ancestor(mirror, tip, sha):
            tip = sha
        elif not is_ancestor(mirror, sha, tip):
            new, err = try_merge(mirror, tip, sha, f"merge origin/{name} (box-branch convergence)")
            if new is None:
                conflicts.append(name if err is None else f"{name}: {err}")
                continue
            tip = new
        folded.append(name)
    return tip, folded, conflicts


def converge_target(mirror: Path, target: str, tip: str, integrated: str, sources: list,
                    dry_run: bool) -> dict:
    result = {"action": "none", "merged": [], "conflicts": [], "pushed": False, "error": None}
    new = tip
    if is_ancestor(mirror, integrated, tip):
        pass
    elif is_ancestor(mirror, tip, integrated):
        new, result["action"] = integrated, "fast-forward"
    else:
        merged, err = try_merge(mirror, tip, integrated, f"merge box-branch convergence into {target}")
        if merged:
            new, result["action"] = merged, "merge"
        else:
            if err:
                result["error"] = err
            for name, sha in sources:
                if name == target or is_ancestor(mirror, sha, new):
                    continue
                merged, err = try_merge(mirror, new, sha, f"merge origin/{name} into {target} (box-branch convergence)")
                if merged:
                    new, result["action"] = merged, "merge"
                    result["merged"].append(name)
                else:
                    result["conflicts"].append(name)
    result["tip"] = new
    if new != tip and not dry_run:
        push = git(mirror, "push", "-q", "origin", f"{new}:refs/heads/{target}", check=False)
        if push.returncode == 0:
            result["pushed"] = True
        else:
            result["error"] = f"push rejected (retried next run): {push.stderr.strip()[:300]}"
    return result


def acquire_lock(path: Path) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if time.time() - path.stat().st_mtime > LOCK_STALE_S:
            path.unlink()
    except OSError:
        pass
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except FileExistsError:
        return False


def run(origin: str, mirror: Path, days: int, dry_run: bool, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    ensure_mirror(origin, mirror)
    branches = active_branches(mirror, days, now)
    sources = sorted((n, sha) for n, (sha, _ts) in branches.items())
    main = git(mirror, "rev-parse", "--verify", "-q", f"{REMOTE_PREFIX}main", check=False).stdout.strip()
    if main:
        sources.append(("main", main))
    targets = pick_targets(branches)
    ordered = [(t, branches[t][0]) for t in targets]
    ordered += [(n, sha) for n, sha in sources if n not in targets]
    integrated, folded, conflicts = integrate(mirror, ordered)
    report = {"ts": now, "origin": origin, "integrated": integrated, "folded": folded,
              "integration_conflicts": conflicts, "targets": {}}
    for target in targets:
        report["targets"][target] = converge_target(mirror, target, branches[target][0], integrated,
                                                    sources, dry_run)
    if not dry_run:
        git(mirror, "gc", "--auto", "--quiet", check=False)  # bound loose objects from commit-tree merges
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--origin", required=True)
    ap.add_argument("--mirror", type=Path)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=Path)
    args = ap.parse_args(argv)
    mirror = args.mirror or default_mirror(args.origin)
    lock = mirror.with_name(mirror.name + ".lock")
    if not acquire_lock(lock):
        print("_converge_box_branches: another run holds the lock", file=sys.stderr)
        return 0
    try:
        report = run(args.origin, mirror, args.days, args.dry_run)
    finally:
        lock.unlink(missing_ok=True)
    text = json.dumps(report, indent=1)
    report_path = args.report or mirror.with_name(mirror.name.removesuffix(".git") + "-last-report.json")
    report_path.write_text(text, encoding="utf-8")
    print(text)
    failed = bool(report["integration_conflicts"]) or any(
        t["conflicts"] or t["error"] for t in report["targets"].values())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
