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

An unresolvable engine root exits 1. An engine that does not yet ship the entry point
warns on stderr naming it and exits 0 (the live check waits on agent-klabauter run 65adb0), so
the wiring never refuses a valid commit; once present, the gate's own exit code is propagated. The registry's
`override_env` (COORDINATOR_OVERRIDE_PRECOMMIT_STATE_SIZE) is honored by the hook
body around this wrapper, not here.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from _win_portability import no_console_spawn_kwargs  # noqa: E402

_GATE_NAME = "coordinator-precommit-state-blob-check"
_TAG = "[state-size-precommit-guard]"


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
    try:
        proc = subprocess.run(
            [sys.executable, str(gate)],
            check=False,
            capture_output=True,
            **no_console_spawn_kwargs(),
        )
    except OSError as exc:
        print(f"{_TAG} cannot run: launching {gate} failed: {exc}", file=sys.stderr)
        return 1
    for data, stream in ((proc.stdout, sys.stdout), (proc.stderr, sys.stderr)):
        if data:
            stream.write(data.decode("utf-8", "replace"))
            stream.flush()
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
