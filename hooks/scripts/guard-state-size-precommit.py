# guard-not-a-hook-entrypoint
# Native git pre-commit gate wrapper, not a hooks.json entrypoint.
"""Native git pre-commit gate: run the published engine's
`coordinator-precommit-state-blob-check` against the staged changes, so a staged binary
or oversized file under `state/` is refused at commit time whatever wrote it.

Classification and thresholds belong to the engine entry point; this wrapper holds
neither. The engine root is located through `_engine_root.resolve_agent_klabauter_root()`,
never a repo-relative `coordinator/bin` path. The engine script is Python, run under
the interpreter that runs this wrapper with the hook's cwd; its stdout and stderr are
relayed so the engine's banner reaches the committer.

The engine gate reads the index itself from the hook's cwd, as its sibling
`coordinator-precommit-*-check` gates do; no path list is passed.
During a merge (MERGE_HEAD present) the engine reads a tempfile copy of the active index
in which each staged state/ entry byte-identical to MERGE_HEAD's is reset to HEAD's, so
blobs inherited from the other parent are not judged again; the real index is never written.
A failure while building the copy falls back to the real index (the stricter reading).

An unresolvable engine root exits 1. An engine that does not yet ship the entry point
warns on stderr naming it and exits 0, so
the wiring never refuses a valid commit; once present, the gate's own exit code is propagated. The registry's
`override_env` (COORDINATOR_OVERRIDE_PRECOMMIT_STATE_SIZE) is honored by the hook
body around this wrapper, not here.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from _win_portability import no_console_spawn_kwargs, noninteractive_git_env  # noqa: E402

def _temp_dir_or_none() -> str | None:
    """The coordinator temp root for the merge-index copy, or None (system default) when it does not resolve."""
    try:
        from _coordinator_temp import coordinator_temp_root

        return str(coordinator_temp_root("state-size-precommit"))
    except Exception:
        return None


_GATE_NAME = "coordinator-precommit-state-blob-check"
_TAG = "[state-size-precommit-guard]"
_STATE = "state"


def _git(*args: str, stdin: bytes = b"", env: dict | None = None) -> bytes:
    proc = subprocess.run(
        ["git", "--no-optional-locks", *args],
        input=stdin,
        capture_output=True,
        check=False,
        env=env if env is not None else noninteractive_git_env(),
        timeout=60,
        **no_console_spawn_kwargs(),
    )
    if proc.returncode != 0:
        raise OSError(f"git {args[0]} exited {proc.returncode}")
    return proc.stdout


def _tree_entries(rev: str) -> dict[str, tuple[str, str]]:
    out = _git("ls-tree", "-r", "-z", rev, "--", _STATE)
    entries: dict[str, tuple[str, str]] = {}
    for rec in out.split(b"\0"):
        if not rec:
            continue
        meta, _, path = rec.partition(b"\t")
        mode, _type, oid = meta.decode().split()
        entries[path.decode("utf-8", "surrogateescape")] = (mode, oid)
    return entries


def _index_entries() -> dict[str, tuple[str, str]]:
    out = _git("ls-files", "-s", "-z", "--", _STATE)
    entries: dict[str, tuple[str, str]] = {}
    for rec in out.split(b"\0"):
        if not rec:
            continue
        meta, _, path = rec.partition(b"\t")
        mode, oid, stage = meta.decode().split()
        if stage == "0":
            entries[path.decode("utf-8", "surrogateescape")] = (mode, oid)
    return entries


def _merge_head_present() -> bool:
    try:
        return bool(_git("rev-parse", "-q", "--verify", "MERGE_HEAD").strip())
    except OSError:
        return False


def _active_index_path() -> Path:
    inherited = os.environ.get("GIT_INDEX_FILE")
    if inherited:
        return Path(inherited).resolve()
    raw = _git("rev-parse", "--git-path", "index").decode("utf-8", "surrogateescape").strip()
    return Path(raw).resolve()


def _filtered_index_copy() -> str | None:
    """Tempfile copy of the active index with each staged state/ entry that is
    byte-identical to MERGE_HEAD's reset to HEAD's entry; None when MERGE_HEAD is
    absent, nothing is inherited, or any step fails. The real index is never written."""
    if not _merge_head_present():
        return None
    try:
        staged = _index_entries()
        head = _tree_entries("HEAD")
        theirs = _tree_entries("MERGE_HEAD")
        inherited = [
            p for p, entry in staged.items()
            if head.get(p) != entry and p in theirs and theirs[p] == entry
        ]
        if not inherited:
            return None
        fd, tmp = tempfile.mkstemp(prefix="state-size-index-", dir=_temp_dir_or_none())
        os.close(fd)
        try:
            shutil.copyfile(_active_index_path(), tmp)
            env = noninteractive_git_env()
            env["GIT_INDEX_FILE"] = tmp
            lines = []
            for p in inherited:
                mode, oid = head.get(p, ("0", "0" * len(theirs[p][1])))
                lines.append(f"{mode} {oid}\t{p}\0")
            _git("update-index", "-z", "--index-info", stdin="".join(lines).encode("utf-8", "surrogateescape"), env=env)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return tmp
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def main() -> int:
    import _engine_root

    root = _engine_root.resolve_agent_klabauter_root()
    if not root:
        print(
            f"{_TAG} cannot run: no stamped agent-klabauter engine is registered "
            "(registry key repos.agent_klabauter). Fetch "
            "https://github.com/dbc-oduffy/agent-klabauter and register it (INSTALL.md Step 1e).",
            file=sys.stderr,
        )
        return 1
    gate = Path(root) / "coordinator" / "bin" / _GATE_NAME
    if not gate.is_file():
        print(
            f"{_TAG} cannot run: published engine {root} has no coordinator/bin/{_GATE_NAME}; "
            "the state/ guard body ships from agent-klabauter run 65adb0, so this commit is NOT checked "
            "for staged binaries or oversized state/ files until the engine is refreshed.",
            file=sys.stderr,
        )
        return 0
    filtered = _filtered_index_copy()
    env = None
    if filtered:
        env = dict(os.environ)
        env["GIT_INDEX_FILE"] = filtered
    try:
        proc = subprocess.run(
            [sys.executable, str(gate)],
            check=False,
            capture_output=True,
            env=env,
            **no_console_spawn_kwargs(),
        )
    except OSError as exc:
        print(f"{_TAG} cannot run: launching {gate} failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if filtered:
            Path(filtered).unlink(missing_ok=True)
    for data, stream in ((proc.stdout, sys.stdout), (proc.stderr, sys.stderr)):
        if data:
            stream.write(data.decode("utf-8", "replace"))
            stream.flush()
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
