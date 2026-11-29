"""SessionStart leg: runs the engine's Codex WindowsApps path heal; Windows only, fail-open, silent."""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

HEAL_MODULE = "coordinator_core.install.codex_windowsapps_heal"


def main() -> int:
    if os.name != "nt":
        return 0
    try:
        from _engine_root import place_engine_root_on_path, resolve_claude_klabauter_root

        root = resolve_claude_klabauter_root()
        if not root:
            return 0
        place_engine_root_on_path(root)
        sys.argv = [HEAL_MODULE]
        try:
            runpy.run_module(HEAL_MODULE, run_name="__main__", alter_sys=True)
        except SystemExit:
            pass
    except BaseException as exc:  # noqa: BLE001 -- fail-open: boot must never wedge
        err = sys.__stderr__
        if err is not None:
            try:
                err.write(f"[session-start-codex-windowsapps-heal] heal failed (fail-open): {exc!r}\n")
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
