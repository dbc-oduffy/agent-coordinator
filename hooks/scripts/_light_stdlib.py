"""Cheap stand-ins for the stdlib calls the warm hook path makes on every fire.

`sha1` and `sha256` take the private digest modules `hashlib` wraps, and `temp_dir` answers
`tempfile.gettempdir()` without importing `tempfile` (which loads `shutil` and `random`).
Each falls back to the real module when the cheap route is unavailable.
"""

from __future__ import annotations

import os
from typing import Any


def sha1(data: bytes = b"") -> Any:
    """A sha1 hash object over `data`, from `_sha1` where it exists, else `hashlib`."""
    try:
        from _sha1 import sha1 as _sha1

        return _sha1(data)
    except ImportError:
        import hashlib

        return hashlib.sha1(data)


def sha256(data: bytes = b"") -> Any:
    """A sha256 hash object over `data`: `_sha2` (3.12+), else `_sha256` (3.11), else `hashlib`."""
    try:
        from _sha2 import sha256 as _sha256
    except ImportError:
        try:
            from _sha256 import sha256 as _sha256
        except ImportError:
            import hashlib

            return hashlib.sha256(data)
    return _sha256(data)


def temp_dir() -> str:
    """`tempfile.gettempdir()`: the first existing writable directory in tempfile's own candidate order.

    Candidates are TMPDIR, TEMP, TMP, then on POSIX /tmp, /var/tmp, /usr/tmp. No fit, or a non-POSIX
    OS whose candidates tempfile owns, falls back to `tempfile.gettempdir()` imported at that moment.
    """
    if os.name == "posix":
        candidates = [os.environ.get(name) for name in ("TMPDIR", "TEMP", "TMP")] + ["/tmp", "/var/tmp", "/usr/tmp"]
        for candidate in candidates:
            if candidate and os.path.isdir(candidate) and os.access(candidate, os.W_OK | os.X_OK):
                return os.path.abspath(candidate)
    import tempfile

    return tempfile.gettempdir()
