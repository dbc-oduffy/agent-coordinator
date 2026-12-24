#!/usr/bin/env python3
"""SessionStart(startup|clear|compact) naked-Python port of the former
platform-dispatch wrapper (which delegated to a PowerShell script on Windows,
falling through to a bash script on any pwsh failure).

W4b bash-to-naked-python-hook-migration cohort, recipe SS2.8: PORT disposition
(PM default mandate + the Staff Engineer adjudication) - both the retired `.ps1` and bash
oracles implement IDENTICAL logic (bounded upward directory-marker walk, one file-mtime
stat, two `git` subprocess calls); no pwsh-only primitive exists anywhere in
the pair, so there is nothing here that requires the stays-bash fallback.

The doctrine plane owns only this thin PLUMBING shim (same shape as preuse-write-dispatch.py):
resolve the engine repo, hand it the cwd, relay the session-start lines it composes.
The engine repo owns the detection LOGIC (`compose_session_context`: banner or freshness line,
the "not connected" line, whether a nudge is due). Only the nudge's wording is local: the engine's
generic nudge line is replaced by `_project_rag_nudge.nudge_text`, which names the layer's tools
and the host's loader.
The engine is imported and run IN-PROCESS - no bash, no pwsh, no `python3 -m`
subprocess re-spawn - collapsing the old wrapper's "try pwsh, fall through to
bash" two-process race into a single interpreter start.

Contract (mirrors the bash/ps1 wrapper it replaces):
  stdin   - SessionStart JSON payload (not required; this hook only needs cwd,
            and reads it from the process cwd exactly as the bash/ps1 oracles
            did via `pwd`/`Get-Location`, not from the payload)
  stdout  - the freshness banner text (possibly multi-line, incl. a wrapped
            <system-reminder> block), or NOTHING when the oracle would have
            exited silently
  exit 0  - always (SessionStart hooks MUST exit 0 unconditionally regardless
            of internal success/failure - this hook fails open on any
            resolve/import/detection error, identical philosophy to
            preuse-write-dispatch.py's fail-open ALLOW)

Registered in hooks.json as its own SessionStart entry. With no engine it prints the nudge alone,
or "project-rag not connected" when project-rag is absent (no CLI on PATH, no `repos.project_rag`
registry entry).
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path


def _read_stdin(timeout: float = 2.0) -> str:
    """Bounded read: a bare sys.stdin.read() can block forever if the harness
    never closes stdin's write end; this backstops with a timeout instead of
    hanging session start."""
    box = [""]

    def _read() -> None:
        try:
            box[0] = sys.stdin.read()
        except Exception:
            box[0] = ""

    t = threading.Thread(target=_read, daemon=True)
    t.start()
    t.join(timeout)
    return box[0]


_ENC = "utf-8"

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)
try:
    from _engine_root import resolve_agent_klabauter_root as _resolve_agent_klabauter_root  # noqa: E402
except Exception:
    # Fallback for a hook script deployed without its sibling _engine_root.py:
    # must fail-open rather than crash on import.
    def _resolve_agent_klabauter_root() -> str | None:
        return None


_CLI = "project-rag"


def project_rag_present() -> bool:
    """True when the project-rag CLI is on PATH or `repos.project_rag` resolves in the
    machine-local registry. Files and PATH only, no spawn; any failure reads as present so
    the absent line never fires on a probe error."""
    try:
        import shutil
        if shutil.which(_CLI):
            return True
        from _engine_root import _registry_value, _settings_home_registry_dir
        return bool(_registry_value(_settings_home_registry_dir(), "repos.project_rag"))
    except Exception:
        return True


def _parse_payload(raw_stdin: str) -> dict | None:
    if raw_stdin and raw_stdin.strip():
        try:
            import json
            data = json.loads(raw_stdin)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return None


def _resolve_cwd(raw_stdin: str) -> str:
    """Prefer payload cwd / workspacePaths[0] (Agy runs plugin hooks from the plugin directory) before os.getcwd()."""
    data = _parse_payload(raw_stdin)
    if data is not None:
        cwd = data.get("cwd")
        if isinstance(cwd, str) and cwd.strip():
            return cwd
        paths = data.get("workspacePaths")
        if isinstance(paths, list) and paths and isinstance(paths[0], str) and paths[0].strip():
            return paths[0]
    return os.getcwd()


def _engine_module():
    """The engine's detect module, or None. The published mirror renames it; the authoring tree
    keeps the original name."""
    root = _resolve_agent_klabauter_root()
    if not root:
        return None
    try:
        import importlib
        from _engine_root import place_engine_root_on_path
        place_engine_root_on_path(root)
        for name in ("example_retrieval_repo_detect", "project_rag_detect"):
            try:
                return importlib.import_module(f"coordinator_core.hooks.{name}")
            except ImportError:
                continue
    except Exception:
        pass  # engine unimportable -> fail open
    return None


def session_lines(cwd: str, payload: dict | None = None) -> list[str]:
    """The lines to print: the engine's composed ones, with its nudge in our wording."""
    try:
        import _project_rag_nudge as nudge
    except Exception:
        nudge = None
    engine = _engine_module()
    if engine is not None:
        try:
            lines = engine.compose_session_context(cwd).splitlines()
            generic = engine.nudge_text(cwd)
            if generic in lines and nudge is not None:
                lines[lines.index(generic)] = nudge.nudge_text(cwd, payload)
            return lines
        except Exception:
            pass  # any detection failure -> the engine-free lines below
    lines = [] if project_rag_present() else ["project-rag not connected"]
    if nudge is not None and nudge.rag_present(cwd):
        lines.append(nudge.nudge_text(cwd, payload))
    return lines


def main() -> int:
    raw = _read_stdin()
    try:
        lines = session_lines(_resolve_cwd(raw), _parse_payload(raw))
    except Exception:
        lines = []
    # Binary buffer, not text-mode stdout.write(): text mode translates
    # "\n" to the platform separator, which would force CRLF on Windows.
    if lines:
        sys.stdout.buffer.write("\n".join(lines).encode(_ENC) + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
