#!/usr/bin/env python3
"""Forward the published compatibility entry to the paired engine installer."""

import os
from pathlib import Path
import subprocess
import sys


def main() -> int:
    plugin_root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(plugin_root / "hooks" / "scripts"))
    from _engine_floor import STATE_CLEAN, STATE_INDETERMINATE, check_engine_floor, decide_ancestry
    from _engine_root import resolve_agent_klabauter_root
    from _win_portability import no_console_spawn_kwargs

    engine_root = resolve_agent_klabauter_root()
    if engine_root is None:
        print(
            'Engine root unresolved. Register a supported agent-klabauter checkout (INSTALL.md Step 1e), '
            'then run: python3 "<agent-klabauter-clone>/lib/install/coordinator_install.py" --plan',
            file=sys.stderr,
        )
        return 2

    installer = Path(engine_root) / "lib" / "install" / "coordinator_install.py"
    verdict = check_engine_floor(engine_root)
    state = verdict.state
    # Resolve uncached ancestry here, off the hook path, without updating the floor cache.
    if state == STATE_INDETERMINATE and verdict.floor and verdict.stamp:
        state = decide_ancestry(engine_root, verdict.floor, verdict.stamp)
    if state != STATE_CLEAN or not installer.is_file():
        detail = f"floor {verdict.floor}: {state}" if state != STATE_CLEAN else "installer missing"
        print(
            f'Engine {engine_root}: {detail}. Refresh the published engine, then run: '
            f'python3 "{installer}" --plan',
            file=sys.stderr,
        )
        return 2

    env = dict(os.environ, COORDINATOR_ENGINE_ROOT=engine_root)
    env.setdefault("CLAUDE_PLUGIN_ROOT", str(plugin_root))
    try:
        return subprocess.run(
            [sys.executable, str(installer), *sys.argv[1:]], env=env, **no_console_spawn_kwargs(),
        ).returncode
    except OSError as exc:
        print(f"Could not run {installer}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
