"""Content-root registry read: `repos.content_root` only.

`content_root_value(reg_dir)` reads `repos.content_root` from the machine-local registry.
Reads only; never writes, never autodiscovers, never raises.
"""

from __future__ import annotations

import sys
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

CONTENT_ROOT_KEY = "repos.content_root"


def content_root_value(reg_dir) -> "str | None":
    """The registered content root, or None."""
    try:
        from _engine_root import _registry_value

        return _registry_value(reg_dir, CONTENT_ROOT_KEY) or None
    except Exception:
        return None
