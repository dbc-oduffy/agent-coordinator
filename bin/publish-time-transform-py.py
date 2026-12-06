#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

def _import_main():
    import lib  # noqa: F401 — bootstraps coordinator/bin/lib onto sys.path
    from cc_invoke import require_colocated_engine_on_path

    require_colocated_engine_on_path(__file__)
    from coordinator_core.publish.time_transform import main as _op_main

    return _op_main


def main(argv: "list[str] | None" = None) -> int:
    try:
        op_main = _import_main()
    except (RuntimeError, ImportError) as exc:
        import lib  # noqa: F401 — bootstraps coordinator/bin/lib onto sys.path
        import engine_failure

        print(engine_failure.message("publish-time-transform-py", exc, effect=engine_failure.EFFECT_NOT_RUN), file=sys.stderr)
        return 3

    return op_main((sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    sys.exit(main())
