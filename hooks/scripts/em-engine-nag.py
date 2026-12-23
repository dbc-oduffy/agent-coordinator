"""UserPromptSubmit advisory hook: EM-only "use the engine" nag.

Purpose: when an INTERACTIVE EM session submits a PM prompt that reads like
novel work of uncertain size or above the XS stop-rule, surface a short
reminder that the work should go through the engine (engine_ask.submit via
coordinator-invoke / workflow.fire) rather than being hand-done -- the sizing
skill's dispatch-is-the-default rule.

Audience contract (the whole point of this hook):
  - Fires ONLY for an interactive EM session: role em (COORDINATOR_AGENT_ROLE
    unset or "em", mirroring assert-em-role.py's discriminator).
  - NEVER fires for an engine-dispatched subagent/worker: a worker/reviewer/
    workflow-agent role suppresses it, and a dispatched child (its session id
    registered under <session hub>/.agents/<id>/em-session-id.txt, the
    prior-art discriminator) suppresses it. A dispatched child has a live
    parent run and must not be nagged.

Contract: ADVISORY ONLY. Exit 0 unconditionally on every path; stdout carries
one hookSpecificOutput additionalContext envelope when the nag fires, NOTHING
otherwise. Fail-open on any error, doubt or unreadable input: silence, never
a block, never a non-zero exit. The novel-work heuristic is deliberately
shallow (keyword/shape) and fails toward silence on doubt.

Path resolution: this file's own location (Path(__file__)), never cwd
assumptions beyond the git-root walk, never a hardcoded absolute path --
must work on a machine this was never authored on.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

try:
    from _git_common_dir import resolve_git_common_dir  # noqa: E402
except Exception:
    def resolve_git_common_dir(git_root: str) -> str:
        return ""

try:
    from _session_hub_path import hub_for_common  # noqa: E402
except Exception:
    def hub_for_common(common) -> Path:
        return Path(common) / "coordinator-sessions"

try:
    from _session_hub import ensure_session_dir  # noqa: E402
except Exception:
    def ensure_session_dir(session_dir, session_id) -> bool:
        return False

try:
    from _em_turn_state import open_turn  # noqa: E402
except Exception:
    def open_turn(hub, session_id, task) -> bool:
        return False

# Same path-traversal guard charset as the sibling UserPromptSubmit hook.
_ID_CHARSET_RE = re.compile(r"^[A-Za-z0-9_@-]+$")

# Bark discipline: one nag per session, via a marker in the session's hub dir.
# A session nagged on every prompt would train the EM to ignore the nag.
_BARK_MARKER_NAME = "em-engine-nag-barked.txt"

# The shallow novel-work heuristic. A prompt fires only when it names a
# build/implement verb AND a size-uncertainty / multi-scope cue (or is long
# enough that the work is implausibly XS). Anything else is doubt -> silence.
_NOVEL_VERBS = (
    "add", "build", "implement", "create", "write", "make", "refactor",
    "migrate", "integrate", "extend", "introduce", "wire", "design",
)
_SCOPE_CUES = (
    "not sure", "unsure", "uncertain", "how big", "multiple files",
    "several files", "many files", "across", "subsystem", "pipeline",
    "end-to-end", "nightly", "cadence", "whole", "entire", "everywhere",
    "lots of", "and hook", "plus", "then also",
)
_LONG_PROMPT_CHARS = 240
_HARNESS_WRAPPER_PREFIXES = ("<",)

_SKILLS_DIR = _SCRIPTS_DIR.parents[1] / "skills"
# `/name`, `$name`, `coordinator:name`, `/coordinator:name`; the guards on both
# sides keep a path segment from reading as a skill name.
_SKILL_TOKEN_RE = re.compile(
    r"(?<![\w./\\~])(?:/coordinator:|coordinator:|/|\$)"
    r"([a-z0-9][a-z0-9-]*)(?![\w/\\-]|\.\w)"
)
_ENGINE_ROLE_NONE_RE = re.compile(r"""^engine-role:\s*(["']?)none\1\s*(?:#.*)?$""")

REMINDER_TEXT = (
    "EM nag: this prompt reads like novel work of uncertain size (above the "
    "XS stop-rule). Dispatch is the default: submit it through the engine "
    "(Workflow engine-ask; engine_ask.submit via coordinator-invoke / workflow.fire) rather than "
    "hand-doing it -- see the sizing skill's dispatch-is-the-default rule."
)


def _read_stdin(timeout: float = 2.0) -> str:
    """Bounded stdin read (a bare sys.stdin.read() can hang a hook)."""
    box = {"data": ""}

    def _read() -> None:
        try:
            box["data"] = sys.stdin.read()
        except Exception:
            box["data"] = ""

    t = threading.Thread(target=_read, daemon=True)
    t.start()
    t.join(timeout)
    return box["data"]


def _git_root() -> str:
    """Nearest ancestor of cwd holding `.git`, else \"\" (fail-open)."""
    try:
        start = Path.cwd().resolve()
        for candidate in (start, *start.parents):
            if (candidate / ".git").exists():
                return str(candidate)
    except Exception:
        pass
    return ""


def _is_novel_work(prompt: str) -> bool:
    """Shallow, deliberately conservative: is this prompt plausibly novel
    work of uncertain size or above the XS stop-rule? Fails toward silence."""
    lowered = prompt.lower()
    words = set(re.findall(r"[a-z']+", lowered))
    if not any(verb in words for verb in _NOVEL_VERBS):
        return False
    if any(cue in lowered for cue in _SCOPE_CUES):
        return True
    return len(prompt) >= _LONG_PROMPT_CHARS


def _names_engine_free_skill(prompt: str) -> bool:
    """True when the prompt invokes a shipped skill declaring `engine-role: none`."""
    for name in set(_SKILL_TOKEN_RE.findall(prompt)):
        try:
            text = (_SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            continue
        for line in lines[1:]:
            if line.strip() == "---":
                break
            if _ENGINE_ROLE_NONE_RE.match(line):
                return True
    return False


def _is_dispatched_child(hub: Path, session_id: str) -> bool:
    """Prior-art discriminator: a dispatched child's session id is registered
    under <session hub>/.agents/<id>/em-session-id.txt. Any lookup failure is
    doubt, and the caller treats doubt as \"do not nag\"."""
    try:
        return (hub / ".agents" / session_id / "em-session-id.txt").is_file()
    except Exception:
        return True


def _already_barked(hub: Path, session_id: str) -> bool:
    try:
        return (hub / session_id / _BARK_MARKER_NAME).is_file()
    except Exception:
        return False


def _mark_barked(hub: Path, session_id: str) -> None:
    """Best-effort once-per-session marker write; failure only means the
    nag may repeat, never an error surface. Rides the shared session-hub
    creation gate so a synthetic session id cannot materialize hub litter."""
    try:
        session_dir = hub / session_id
        if ensure_session_dir(session_dir, session_id):
            (session_dir / _BARK_MARKER_NAME).write_text(
                "1\n", encoding="utf-8"
            )
    except Exception:
        pass


def main(argv: list) -> int:
    del argv  # no flags -- this hook takes no arguments

    # Role gate: only an interactive EM session is nagged. A dispatched child
    # carries a non-em COORDINATOR_AGENT_ROLE (worker/reviewer/workflow-agent)
    # or the legacy worker flag; both suppress. Unset stays the ordinary EM
    # default, mirroring assert-em-role.py.
    role = os.environ.get("COORDINATOR_AGENT_ROLE")
    if (role and role != "em") or os.environ.get(
        "COORDINATOR_AGENT_WORKER", ""
    ).lower() in ("1", "true", "yes"):
        return 0

    try:
        raw = _read_stdin(2.0)
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            return 0
    except Exception:
        return 0

    agent_id = payload.get("agent_id")
    if isinstance(agent_id, str):
        if agent_id.strip():
            return 0
    elif agent_id:
        return 0

    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return 0
    if prompt.lstrip().startswith("WORKER ROLE"):
        return 0
    # A harness-injected XML wrapper (`<task-notification>` etc.) is not a user turn: it
    # neither opens a turn nor draws the nag.
    if prompt.lstrip().startswith(_HARNESS_WRAPPER_PREFIXES):
        return 0

    # No session id means the parentage question cannot be answered; the
    # nag fails toward silence rather than risk a dispatched child.
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not _ID_CHARSET_RE.match(session_id):
        return 0

    git_root = _git_root()
    if not git_root:
        return 0
    common_dir = resolve_git_common_dir(git_root)
    if not common_dir:
        return 0
    hub = hub_for_common(Path(common_dir))

    if _is_dispatched_child(hub, session_id):
        return 0
    try:
        open_turn(hub, session_id, task=True)
    except Exception:
        pass
    if _already_barked(hub, session_id):
        return 0
    if not _is_novel_work(prompt):
        return 0
    if _names_engine_free_skill(prompt):
        return 0

    try:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": REMINDER_TEXT,
            }
        }
        sys.stdout.write(json.dumps(out))
        sys.stdout.write("\n")
    except Exception:
        return 0

    _mark_barked(hub, session_id)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
