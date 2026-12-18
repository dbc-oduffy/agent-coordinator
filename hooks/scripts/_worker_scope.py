"""Worker scope predicate: a headless engine worker sets COORDINATOR_WORKER_SCOPE=1 so the
SessionStart fan-in skips the legs built only for an EM. Guard legs are never listed here."""
import os

WORKER_SCOPE_ENV = "COORDINATOR_WORKER_SCOPE"

# Registry keys of sessionstart-dispatch.py REGISTRY plus the two standalone SessionStart hooks
# (assert-em-role, session-start-group-em-autoenter) that emit EM-only text. Head legs and every
# guard leg are deliberately absent.
EM_ONLY_START_LEGS = frozenset({
    "project_orientation",
    "session_start_loop_goal",
    "session_start_stale_skill_snapshot",
    "session_start_unreal_em_notice",
    "job_mode_announce",
    "assert_em_role",
    "session_start_group_em_autoenter",
})


def is_worker_scope(env=os.environ) -> bool:
    """True iff `env` carries COORDINATOR_WORKER_SCOPE exactly equal to "1"."""
    return env.get(WORKER_SCOPE_ENV) == "1"
