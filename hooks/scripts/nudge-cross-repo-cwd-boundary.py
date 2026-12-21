"""CwdChanged naked-Python cross-repo boundary nudge for register entry #15.

BUILD ARM (C13's spike verdict, `state/reference/anthropic-docs/_hook-frontmatter-
reachability.md`: `unit-b-15 verdict: BUILD`). Fires on the same crossing `CwdChanged`
itself reports -- `PreToolUse` -> `CwdChanged` -> `PostToolUse`, ~47µs apart -- so the
nudge lands on the crossing, not a later tool call that happens to observe the new cwd.
Payload carries BOTH `old_cwd` and `new_cwd`; C13 confirmed one fire per crossing
regardless of the shell's own later auto-reset (the reset-case `Shell cwd was reset to
<A>` message never produces a second fire).

MATCH DIRECTION: a boundary crossing is `new_cwd` resolving INTO, or `old_cwd`
resolving OUT OF, the engine sibling path -- resolved at runtime IN-PROCESS via
`_engine_root._resolve_live_working_tree()`, whose registry rung reads
`repos.agent_klabauter` through `_registry_value`. Never a hardcoded path, and never a
`machine-local` CLI subprocess: this registration already pays one python3 cold start
per fire, and the CLI form would pay a second, redundant one.

UNRESOLVED SIBLING IS A NO-OP (negative spec, binding). When
`_resolve_live_working_tree()` returns `(None, provenance)` -- the normal state on an
install with no `repos.agent_klabauter` registry rung -- this script exits 0 having
emitted nothing. It never compares against a `None` endpoint and never falls back to a
substring match on the engine repo's directory-name literal; a substring match would
false-positive on an unrelated path merely containing that text.

NO MATCHER FILTERS THIS. `CwdChanged` is on the documented no-matcher list, and the
spike proved the harness accepts a matcher and fires anyway -- a matcher chosen so it
could not possibly match still fired. All narrowing happens in-script against the
payload, not via the hooks.json registration.

WINDOWS LEG: both endpoints are normalised (case-folded, separators unified) before
comparison -- a POSIX-shaped comparison here does not error, it silently never fires,
the worst failure mode a nudge can have (project CLAUDE.md § Runtime conventions,
multi-OS P0).

Contract:
  stdin   -- CwdChanged JSON (cwd, hook_event_name, new_cwd, old_cwd, prompt_id,
             session_id, transcript_path)
  stdout  -- one hookSpecificOutput JSON envelope (additionalContext) on a matching
             crossing; NOTHING otherwise (silent pass)
  exit 0  -- always (advisory only; never blocks/denies)

Graceful degradation -- REQUIRED: any failure to parse stdin, import `_engine_root`, or
resolve the sibling falls through to a silent pass (exit 0, no stdout, never a crash).
A filesystem/registry hiccup must never brick a cwd-change.

House pattern: this script resolves its own sibling directory via
`Path(__file__).resolve().parent`, mirroring every other naked-Python hook in this
directory. Fail-open on every internal error (broad `except Exception`), per the
`_hook_boot.py` house bootstrap this registration runs under.

SOURCE OF THE REMEDIATION PROSE: the baton pointing at this entry named a now-removed
meta-repo local-doctrine file's "Cross-repo write discipline" section. The live
replacement is this repo's own `CLAUDE.md` § Subject-matter routing: no standing
cross-repo commit grant survives in either direction; a cross-repo commit needs
per-session PM assent obtained at execution dispatch; when held, scoped commits only --
never `git add -A`/`.`/`commit -a`, no destructive git ops, never leave the sibling's
tests red.

EXEMPT SESSIONS: when the session's launch root (CLAUDE_PROJECT_DIR; else either endpoint)
is the general-work root or the Group EM home, the emitted text says commits need no assent
and the guardrails and publishing limits still apply. The roots are read in-process from
the same registry keys `_general_work.resolve_root` and `_gem_home.resolve_home` read, through
`_engine_root`, not those modules (their spawn sites would break this hook's spawn budget); any
failure keeps the assent text above. No subprocess is spawned.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_HOOKS_DIR = str(Path(__file__).resolve().parent)
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

try:
    from _engine_root import _resolve_live_working_tree
except Exception:
    # A hook script deployed WITHOUT its sibling _engine_root.py must still
    # fail-open rather than crash on import.
    def _resolve_live_working_tree() -> tuple[None, str]:  # type: ignore[misc]
        return None, "none"


# foreign-identity: SUBJECT — the advisory fires only when the session's own cwd
# crosses the sibling repo boundary, so naming both repos is the
# report itself (census audit N2).
_REMEDIATION = (
    "[cross-repo boundary] this session just crossed into or out of the agent-klabauter "
    "sibling repo. No standing cross-repo commit grant survives in either direction "
    "(coordinator-content-repo CLAUDE.md § Subject-matter routing) -- a cross-repo commit needs "
    "per-session PM assent obtained at execution dispatch. When held: scoped commits "
    "only, never `git add -A`/`.`/`commit -a`; no destructive git ops; never leave "
    "the sibling's tests red."
)


_EXEMPT_REMEDIATION = (
    "[cross-repo boundary] this session just crossed into or out of the agent-klabauter "
    "sibling repo. A general-work or Group EM session needs no PM assent to commit "
    "here. The guardrails and publishing limits still apply: scoped commits only, "
    "never `git add -A`/`.`/`commit -a`; no destructive git ops; never leave the "
    "sibling's tests red; no push or PR to a non-owned remote."
)


def _under(path: str, root: str) -> bool:
    p = os.path.normcase(os.path.realpath(path))
    r = os.path.normcase(os.path.realpath(root))
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def _is_exempt_session(old_cwd: str, new_cwd: str) -> bool:
    """True when the session's launch root is the general-work root or the Group EM home.

    The root is CLAUDE_PROJECT_DIR; when unset, either endpoint is tested, because on the
    way out of the sibling `old_cwd` is the sibling itself. The two homes are read from the
    registry in-process, as `_general_work.resolve_root` and `_gem_home.resolve_home` read
    them, without importing either: both carry spawn sites this hook's budget excludes. Any
    failure answers False."""
    try:
        import _engine_root

        reg = _engine_root._settings_home_registry_dir()

        def value(key: str) -> str:
            return _engine_root._registry_value(reg, key) or ""

        general_work = value("coordinator.general_work_root") or value("repos.general_work")
        gem_home = (
            value("coordinator.group_em_home")
            or value("coordinator.general_work_home")
            or os.path.join(str(_engine_root._settings_home()), "group-em")
        )
        project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
        for root in [project_dir] if project_dir else [old_cwd, new_cwd]:
            if gem_home and _under(root, gem_home):
                return True
            if general_work and _under(root, general_work):
                cur = os.path.realpath(root)
                stop = os.path.normcase(os.path.realpath(general_work))
                while os.path.normcase(cur) != stop and os.path.dirname(cur) != cur:
                    if os.path.exists(os.path.join(cur, ".git")):
                        break
                    cur = os.path.dirname(cur)
                else:
                    return True
        return False
    except Exception:
        return False


def _norm(path: str) -> str:
    """Case-fold and separator-normalise for a Windows-safe boundary comparison --
    a POSIX-shaped comparison here does not error, it silently never fires."""
    return os.path.normcase(os.path.normpath(path))


def _crosses_boundary(old_cwd: str, new_cwd: str, sibling_root: str) -> bool:
    root_norm = _norm(sibling_root)
    old_norm = _norm(old_cwd)
    new_norm = _norm(new_cwd)

    def _inside(candidate: str) -> bool:
        return candidate == root_norm or candidate.startswith(root_norm + os.sep)

    new_inside = _inside(new_norm)
    old_inside = _inside(old_norm)
    # A crossing is INTO the sibling, or OUT OF it -- not a crossing when both
    # endpoints agree.
    return new_inside != old_inside


def main() -> int:
    raw = sys.stdin.read()
    if not raw:
        return 0

    try:
        payload = json.loads(raw)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0

    old_cwd = payload.get("old_cwd")
    new_cwd = payload.get("new_cwd")
    if not isinstance(old_cwd, str) or not old_cwd:
        return 0
    if not isinstance(new_cwd, str) or not new_cwd:
        return 0

    try:
        sibling_root, _provenance = _resolve_live_working_tree()
    except Exception:
        sibling_root = None
    if not sibling_root:
        # UNRESOLVED SIBLING IS A NO-OP -- never a substring fallback.
        return 0

    try:
        crosses = _crosses_boundary(old_cwd, new_cwd, sibling_root)
    except Exception:
        return 0
    if not crosses:
        return 0

    envelope = {
        "hookSpecificOutput": {
            "hookEventName": "CwdChanged",
            "additionalContext": _EXEMPT_REMEDIATION
            if _is_exempt_session(old_cwd, new_cwd)
            else _REMEDIATION,
        }
    }
    try:
        sys.stdout.write(json.dumps(envelope, separators=(",", ":")))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # Fail-open, unconditionally -- a CwdChanged hook that itself raises
        # must never brick a session's ability to change directory.
        sys.exit(0)
