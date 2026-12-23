"""Hold docs/architecture/ for one session by claiming every atlas path.

`atlas_hold.py acquire|release|status --repo-root <repo> [--system <name> ...]
[--session-id <id>]`. A claim makes a peer's commit of that path name this
session as holder; a dead session's claim stops counting.

Exit 0 done; 2 bad argument or no session id; 3 another live session holds an atlas path
(nothing claimed); 4 the claims could not be read, recorded or released.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_ATLAS = "docs/architecture"
_ATLAS_WIDE = (
    "systems-index.md",
    "file-index.md",
    "cross-system-map.md",
    "connectivity-matrix.md",
)
_BLOCKING_KINDS = ("write", "unknown-kind", "run-declaration")
_SLUG_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")


class HoldFailure(Exception):
    pass


def _slug(value: str) -> str:
    if not _SLUG_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(f"not a system name: {value!r}")
    return value


def _run(argv: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        **kwargs,
    )


def _launcher(name: str) -> str:
    home = os.environ.get("COORDINATOR_SETTINGS_HOME") or str(
        Path.home() / ".agent-coordinator-settings"
    )
    return str(Path(home) / "bin" / (name + (".exe" if os.name == "nt" else "")))


def atlas_paths(repo: Path, systems: list[str]) -> list[str]:
    paths = {p.relative_to(repo).as_posix() for p in (repo / _ATLAS).glob("**/*.md")}
    paths.update(f"{_ATLAS}/{name}" for name in _ATLAS_WIDE)
    paths.update(f"{_ATLAS}/systems/{name}.md" for name in systems)
    return sorted(paths)


def _holders(repo: Path, path: str, run) -> list[tuple[str, str]]:
    """(session id, kind) for each live holder whose claim blocks a commit."""
    done = run([_launcher("session-claim-cli"), "who-claims-path", path, str(repo)], cwd=str(repo))
    if done.returncode != 0:
        raise HoldFailure(f"who-claims-path {path}: exit {done.returncode}: {done.stderr.strip()}")
    rows = [line.split("\t") for line in done.stdout.splitlines()]
    return [
        (r[0], r[3]) for r in rows if len(r) >= 4 and r[1] == "live" and r[3] in _BLOCKING_KINDS
    ]


def _is_self(repo: Path, holder: str, session: str) -> bool:
    if holder == session:
        return True
    pointer = repo / ".coordinator-local" / "coordinator-sessions" / holder / "em-session-id.txt"
    try:
        return pointer.read_text(encoding="utf-8").strip() == session
    except OSError:
        return False


def _peers(repo: Path, paths: list[str], session: str, run) -> list[tuple[str, str]]:
    return [
        (holder, path)
        for path in paths
        for holder, _ in _holders(repo, path, run)
        if not _is_self(repo, holder, session)
    ]


def _claim(repo: Path, path: str, session: str, run) -> None:
    params = {"session_id": session, "tool_name": "Write", "file_path": str(repo / path)}
    done = run(
        [
            _launcher("coordinator-invoke"),
            "hooks.track_touched_files",
            json.dumps(params),
            "--repo",
            str(repo),
        ],
        cwd=str(repo),
    )
    if done.returncode != 0:
        raise HoldFailure(f"claim {path}: exit {done.returncode}: {(done.stderr or done.stdout).strip()}")


def release(repo: Path, paths: list[str], session: str, run) -> None:
    done = run(
        [_launcher("session-claim-cli"), "release-artifact-bulk", "--stdin"],
        input="".join(f"{p}\n" for p in paths),
        env={**os.environ, "COORDINATOR_SESSION_ID": session},
        cwd=str(repo),
    )
    if done.returncode != 0 or "nothing released" in done.stdout:
        raise HoldFailure(f"release: exit {done.returncode}: {(done.stdout + done.stderr).strip()}")


def acquire(repo: Path, paths: list[str], session: str, run) -> int:
    peers = _peers(repo, paths, session, run)
    if peers:
        return _refused(peers)
    try:
        for path in paths:
            _claim(repo, path, session, run)
        missing, peers = [], []
        for path in paths:
            holders = _holders(repo, path, run)
            # A run declaration is not proof that the claim above was recorded.
            if not any(k != "run-declaration" and _is_self(repo, h, session) for h, k in holders):
                missing.append(path)
            peers += [(h, path) for h, _ in holders if not _is_self(repo, h, session)]
        if missing:
            raise HoldFailure("claim not recorded for: " + ", ".join(missing))
    except (HoldFailure, OSError, subprocess.SubprocessError):
        release(repo, paths, session, run)
        raise
    if peers:
        release(repo, paths, session, run)
        return _refused(peers)
    print(f"held {len(paths)} atlas paths for {session}")
    return 0


def _refused(peers: list[tuple[str, str]]) -> int:
    for holder, path in peers:
        print(f"held by {holder}: {path}")
    return 3


def main(argv: list[str] | None = None, run=_run) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("acquire", "release", "status"))
    ap.add_argument("--repo-root", type=Path, default=Path.cwd())
    ap.add_argument(
        "--system", type=_slug, action="append", default=[], help="a page about to be created"
    )
    ap.add_argument("--session-id", default=os.environ.get("CLAUDE_CODE_SESSION_ID", ""))
    args = ap.parse_args(argv)
    repo = args.repo_root.resolve()
    session = args.session_id.strip()
    if not session:
        print("no session id: pass --session-id or set CLAUDE_CODE_SESSION_ID", file=sys.stderr)
        return 2
    paths = atlas_paths(repo, args.system)
    try:
        if args.command == "acquire":
            return acquire(repo, paths, session, run)
        if args.command == "release":
            release(repo, paths, session, run)
            print(f"released atlas paths for {session}")
            return 0
        for path in paths:
            for holder, kind in _holders(repo, path, run):
                print(f"{holder}\t{kind}\t{path}")
        return 0
    except (HoldFailure, OSError, subprocess.SubprocessError) as exc:
        print(f"atlas hold failed: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
