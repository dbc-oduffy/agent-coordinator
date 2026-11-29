"""session-start-disk-budget.py -- throttled size-and-age sweep of ~/.claude/projects and ~/.cache.

Runs only inside a live coordinator session: the async SessionStart leg (folded into
`sessionstart-async-dispatch.py`; sources startup|resume|compact) and the Stop producer
`stop-disk-budget-sweep.py` both reach it. At most one sweep per `Policy.throttle_hours`, gated by
`~/.claude/disk-budget/last-sweep.json`. The hook itself runs only the fast `~/.claude/projects`
pass under `Policy.deadline_s`, then spawns this same script as a detached `--child --max-wall-s N`
that runs the full sweep (uv clean included) under `sweep_lock`; the child's monotonic deadline is
its hard cap, and it never spawns, re-arms or persists anything beyond the stamp, `sweeps.jsonl`
and the over-budget notice. Only a child sweep whose result carries `still_over` true (the swept
volume is below its free floor; absent reads as not-over) writes `over-budget.json` (free_bytes,
floor_bytes; an operator log, never read into session context) and a record to the repo's
`state/housekeeping-failures.log`; any other ending clears the notice.

`run_sweep` is shared with `coordinator/bin/disk-budget-sweep.py`. Fail-open: any exception is
swallowed, boot is never blocked, and `main` returns 0.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _engine_root import resolve_claude_klabauter_root  # noqa: E402

_ENGINE = resolve_claude_klabauter_root()
if _ENGINE:
    _LIB_DIR = Path(_ENGINE) / "coordinator" / "lib"
    if str(_LIB_DIR) not in sys.path:
        sys.path.insert(0, str(_LIB_DIR))
    try:
        from disk_budget import CHILD_MAX_WALL_S, Policy, resolve_roots, spawn_detached, sweep_due, sweep_lock  # noqa: E402
    except ImportError:  # an engine copy without disk_budget must not wedge boot at import time
        _ENGINE = None
if not _ENGINE:
    CHILD_MAX_WALL_S = 0.0

#: Model whose newest huggingface snapshot the cache pruner always keeps.
EMBEDDER_MODEL_ENV = "COORDINATOR_DISK_BUDGET_EMBEDDER_MODEL"

#: Env override for the volume free-space floor (bytes) below which an over-budget record alerts.
FREE_FLOOR_ENV = "COORDINATOR_DISK_BUDGET_FREE_FLOOR_BYTES"
DEFAULT_FREE_FLOOR = 20 * 1024**3

TEMP_THRESHOLD_ENV = "COORDINATOR_DISK_BUDGET_TEMP_THRESHOLD_BYTES"
TEMP_GROWTH_ENV = "COORDINATOR_DISK_BUDGET_TEMP_GROWTH_BYTES"
TEMP_WALK_WALL_ENV = "COORDINATOR_DISK_BUDGET_TEMP_WALK_WALL_S"
TEMP_WALK_ENTRIES_ENV = "COORDINATOR_DISK_BUDGET_TEMP_WALK_ENTRIES"
REPO_SCRATCH_BUDGET_ENV = "COORDINATOR_REPO_SCRATCH_BUDGET_BYTES"
REPO_STATE_BUDGET_ENV = "COORDINATOR_REPO_STATE_BUDGET_BYTES"
DEFAULT_REPO_SCRATCH_BUDGET = 10 * 1024**3
DEFAULT_REPO_STATE_BUDGET = 2 * 1024**3
DEFAULT_TEMP_THRESHOLD = 20 * 1024**3
DEFAULT_TEMP_GROWTH = 5 * 1024**3
DEFAULT_TEMP_WALK_WALL_S = 300
DEFAULT_TEMP_WALK_ENTRIES = 20_000_000

STATE_FILE_FLOOR_ENV = "COORDINATOR_DISK_BUDGET_STATE_FILE_FLOOR_BYTES"
DEFAULT_STATE_FILE_FLOOR = 1024**2
MAX_STATE_FINDINGS = 50

SWEEPS_LOG = "sweeps.jsonl"
STAMP = "last-sweep.json"
NOTICE = "over-budget.json"

#: Sentinel for `run_sweep(deadline_s=...)`: keep `Policy.deadline_s` (None already means unbounded).
_POLICY_DEADLINE = object()


def _read_json(path: Path) -> Optional[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    os.replace(tmp, path)


def _repo_root(start: str) -> Optional[Path]:
    p = Path(start or os.getcwd()).resolve()
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def _record_over_budget(cwd: str, detail: str) -> None:
    """Append a record to the repo's housekeeping-failures log; best-effort."""
    try:
        root = _repo_root(cwd)
        if root is None:
            return
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        log = root / "state" / "housekeeping-failures.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(f"[{stamp}] CHILD FAILED script={os.path.abspath(__file__)} :: {detail}\n")
    except Exception:
        pass


def run_sweep(
    *,
    apply: bool = True,
    ignore_throttle: bool = False,
    home: Optional[Path] = None,
    environ=None,
    now: Optional[float] = None,
    cwd: str = "",
    runner=None,
    deadline_s=_POLICY_DEADLINE,
    fast: bool = False,
) -> Optional[dict]:
    """One throttled sweep. Returns the sweep record, or None when throttled.

    `apply=False` deletes nothing and writes no stamp, log or notice. `deadline_s` overrides
    `Policy.deadline_s` (None = unbounded). `fast` prunes ~/.claude/projects only and writes no
    log or notice; the full sweep belongs to the detached child. An applied sweep holds
    `sweep_lock`; when another run holds it the record has `skipped: True` and nothing is touched.
    """
    env = os.environ if environ is None else environ
    policy = Policy.from_env(env)
    if deadline_s is not _POLICY_DEADLINE:
        policy = dataclasses.replace(policy, deadline_s=deadline_s)
    try:
        floor_override = int(env[FREE_FLOOR_ENV])
    except (KeyError, ValueError):
        floor_override = None
    if floor_override is not None:
        # The engine's still_over reads Policy.volume_free_floor, not this env var.
        policy = dataclasses.replace(policy, volume_free_floor=floor_override)
    wall = time.time() if now is None else now
    roots = resolve_roots(home=home, environ=env, repos=(_repo_root(cwd),) if cwd and _repo_root(cwd) else ())
    if apply and not ignore_throttle and not sweep_due(roots.state_dir, policy, wall):
        return None
    if not apply:
        return _sweep(policy, roots, env, wall, cwd, runner, False, fast)
    with sweep_lock(roots.state_dir, now=wall) as held:
        if not held:
            return {
                "ts": wall, "freed_bytes": 0, "per_root": {}, "still_over": False,
                "unfinished": False, "skipped": True,
                "log": ["sweep lock held by another run; skipped"],
            }
        return _sweep(policy, roots, env, wall, cwd, runner, True, fast)


def _sweep(policy, roots, env, wall, cwd, runner, apply, fast) -> dict:
    from disk_budget_cache import prune_cache
    from disk_budget_projects import prune_projects

    state = roots.state_dir
    stamp = state / STAMP
    if apply:
        _write_json(stamp, {"ts": wall})
    deadline = policy.deadline_at()
    projects = prune_projects(policy, deadline, roots=roots, now=wall, apply=apply)
    if fast:
        return {
            "ts": wall, "freed_bytes": projects.freed_bytes, "per_root": dict(projects.per_root),
            "still_over": projects.still_over, "unfinished": False, "log": list(projects.log),
        }
    cache = prune_cache(
        policy, deadline, roots=roots, runner=runner, apply=apply,
        embedder_model=env.get(EMBEDDER_MODEL_ENV, ""),
    )
    return _finish(projects, cache, wall, cwd, stamp, state, apply, roots, env)


def _pressure(roots, env) -> dict:
    """Volume free bytes vs its floor, for the operator-facing pressure record."""
    import shutil

    try:
        floor = int(env.get(FREE_FLOOR_ENV, DEFAULT_FREE_FLOOR))
    except (TypeError, ValueError):
        floor = DEFAULT_FREE_FLOOR
    try:
        free = shutil.disk_usage(str(roots.state_dir.parent if roots.state_dir.parent.exists() else Path.home())).free
    except OSError:
        free = None
    return {"free_bytes": free, "floor_bytes": floor}


def _env_int(env, key: str, default: int) -> int:
    try:
        return int(env.get(key, default))
    except (TypeError, ValueError):
        return default


def measure_temp_roots(env) -> dict:
    """Size of the coordinator and claude Temp bases under one shared wall and entry bound."""
    import _coordinator_temp

    deadline = time.monotonic() + _env_int(env, TEMP_WALK_WALL_ENV, DEFAULT_TEMP_WALK_WALL_S)
    max_entries = _env_int(env, TEMP_WALK_ENTRIES_ENV, DEFAULT_TEMP_WALK_ENTRIES)
    started = time.monotonic()
    coordinator_bases = _coordinator_temp.coordinator_temp_bases()
    bases = {"coordinator": coordinator_bases[0]}
    bases.update({f"coordinator@{base}": base for base in coordinator_bases[1:]})
    bases["claude"] = _coordinator_temp.claude_temp_base()
    measured = {}
    for name, base in bases.items():
        measured[name] = (
            _coordinator_temp.tree_bytes(base, deadline, max_entries) if base.is_dir()
            else {"bytes": 0, "files": 0, "complete": True}
        )
    return {
        "roots": measured,
        "total_bytes": sum(m["bytes"] for m in measured.values()),
        "complete": all(m["complete"] for m in measured.values()),
        "walk_s": round(time.monotonic() - started, 1),
    }


def _registered_repos() -> dict:
    """`repos.*` key -> existing directory, `registry.local.toml` before `registry.toml`, one entry per directory."""
    import _engine_root

    try:
        import tomllib
    except ImportError:
        return {}
    reg_dir = _engine_root._settings_home_registry_dir()
    found: dict = {}
    seen: set = set()
    for name in ("registry.local.toml", "registry.toml"):
        try:
            with (reg_dir / name).open("rb") as fh:
                layer = _engine_root._flatten_registry(tomllib.load(fh))
        except (OSError, ValueError):
            continue
        for key, value in layer.items():
            if not (key.startswith("repos.") and isinstance(value, str) and value) or key in found:
                continue
            path = Path(value)
            if not path.is_dir():
                continue
            ident = os.path.normcase(os.path.realpath(str(path)))
            if ident in seen:
                continue
            seen.add(ident)
            found[key] = path
    return found


def _scan_state_files(state_dir: Path, deadline: float, max_entries: int, floor: int) -> dict:
    """Bounded walk of `state_dir` flagging NUL-bearing files (first 8 KiB sniffed) and files over `floor`."""
    import _coordinator_temp

    findings: list = []
    entries = 0
    total = 0
    complete = True
    stack = [str(state_dir)]
    while stack and complete:
        if entries >= max_entries or time.monotonic() >= deadline:
            complete = False
            break
        try:
            with os.scandir(stack.pop()) as it:
                for entry in it:
                    if entries >= max_entries or time.monotonic() >= deadline:
                        complete = False
                        break
                    try:
                        if _coordinator_temp.is_link(entry):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                            continue
                        size = entry.stat(follow_symlinks=False).st_size
                        entries += 1
                        total += size
                        binary = False
                        if size:
                            entries += 1
                            with open(entry.path, "rb") as fh:
                                binary = b"\0" in fh.read(8192)
                        if binary or size > floor:
                            findings.append({"path": entry.path, "bytes": size, "kind": "binary" if binary else "over_floor"})
                    except OSError:
                        continue
        except OSError:
            continue
    return {"findings": findings, "complete": complete, "bytes": total}


def measure_repo_roots(env) -> dict:
    """scratch/ and state/ sizes per registered repo, plus state/ binaries and over-floor files, under one shared wall and a per-walk entry bound."""
    import _coordinator_temp

    deadline = time.monotonic() + _env_int(env, TEMP_WALK_WALL_ENV, DEFAULT_TEMP_WALK_WALL_S)
    max_entries = _env_int(env, TEMP_WALK_ENTRIES_ENV, DEFAULT_TEMP_WALK_ENTRIES)
    floor = _env_int(env, STATE_FILE_FLOOR_ENV, DEFAULT_STATE_FILE_FLOOR)
    started = time.monotonic()
    empty = {"bytes": 0, "files": 0, "complete": True}
    repos: dict = {}
    findings: list = []
    registered = list(_registered_repos().items())
    for index, (key, root) in enumerate(registered):
        # invariant: each repo walks to an equal share of the time left, so one huge tree never starves the rest.
        now = time.monotonic()
        share = now + max(0.0, deadline - now) / (len(registered) - index)
        scratch, state = root / "scratch", root / "state"
        s = _coordinator_temp.tree_bytes(scratch, share, max_entries) if scratch.is_dir() else empty
        scan = _scan_state_files(state, share, max_entries, floor) if state.is_dir() else {"findings": [], "complete": True, "bytes": 0}
        repos[key] = {
            "path": str(root),
            "scratch_bytes": s["bytes"],
            "state_bytes": scan["bytes"],
            "complete": s["complete"] and scan["complete"],
        }
        findings.extend({"repo": key, **f} for f in scan["findings"])
    return {
        "repos": repos,
        "state_findings": findings,
        "complete": all(r["complete"] for r in repos.values()),
        "walk_s": round(time.monotonic() - started, 1),
    }


def _logged_details(cwd: str) -> str:
    """Text of the repo's housekeeping-failures log, empty when absent."""
    root = _repo_root(cwd)
    if root is None:
        return ""
    try:
        return (root / "state" / "housekeeping-failures.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _surface_repo_findings(measure: dict, cwd: str) -> None:
    """Record each state/ binary or over-floor file and an incomplete measure to the housekeeping log."""
    if not measure["complete"]:
        _record_over_budget(cwd, "repo roots measure incomplete (lower bound): " + json.dumps(measure["repos"]))
    logged = _logged_details(cwd)
    for f in measure["state_findings"][:MAX_STATE_FINDINGS]:
        what = "is binary" if f["kind"] == "binary" else "exceeds the state file floor"
        detail = f"state/ file {f['path']} {what} ({f['bytes']} bytes) in {f['repo']}"
        if detail not in logged:
            _record_over_budget(cwd, detail)
    over = len(measure["state_findings"]) - MAX_STATE_FINDINGS
    if over > 0:
        _record_over_budget(cwd, f"state/ findings truncated: {over} more beyond {MAX_STATE_FINDINGS}")


def _surface_repo_budgets(measure: dict, cwd: str, env) -> None:
    """Record each repo whose scratch/ or state/ size exceeds its env-overridable budget."""
    budgets = (
        ("scratch", "scratch_bytes", _env_int(env, REPO_SCRATCH_BUDGET_ENV, DEFAULT_REPO_SCRATCH_BUDGET)),
        ("state", "state_bytes", _env_int(env, REPO_STATE_BUDGET_ENV, DEFAULT_REPO_STATE_BUDGET)),
    )
    for key, info in measure["repos"].items():
        for name, field, budget in budgets:
            size = info[field]
            if size > budget:
                _record_over_budget(
                    cwd, f"{name}/ of {key} is {size} bytes, over its budget {budget} ({info['path']})",
                )


def _previous_temp_roots(log: Path) -> Optional[dict]:
    """The newest sweeps.jsonl record's `temp_roots`, or None."""
    try:
        lines = log.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("temp_roots"), dict):
            return rec["temp_roots"]
    return None


def _surface_temp_growth(measure: dict, previous: Optional[dict], cwd: str, env) -> None:
    """Record over-threshold, over-growth and lower-bound-only Temp measures to the housekeeping log."""
    threshold = _env_int(env, TEMP_THRESHOLD_ENV, DEFAULT_TEMP_THRESHOLD)
    growth_cap = _env_int(env, TEMP_GROWTH_ENV, DEFAULT_TEMP_GROWTH)
    total = measure["total_bytes"]
    if not measure["complete"]:
        _record_over_budget(
            cwd, f"temp roots measure incomplete (lower bound {total} bytes): " + json.dumps(measure["roots"]),
        )
    if total > threshold:
        _record_over_budget(
            cwd, f"temp roots total {total} bytes exceeds threshold {threshold}: " + json.dumps(measure["roots"]),
        )
    if measure["complete"] and previous and previous.get("complete") is True:
        grew = total - int(previous.get("total_bytes", 0))
        if grew > growth_cap:
            _record_over_budget(
                cwd, f"temp roots grew {grew} bytes since the previous sweep (cap {growth_cap}): " + json.dumps(measure["roots"]),
            )


def _finish(projects, cache, wall, cwd, stamp, state, apply, roots, env) -> dict:
    """Merge the two pass reports; an applied sweep logs the record and sets or clears the notice."""
    unfinished = any("deadline" in line for line in projects.log + cache.log)
    per_root = dict(projects.per_root)
    for k, v in cache.per_root.items():
        per_root[k] = per_root.get(k, 0) + v
    still_over = bool(getattr(projects, "still_over", False) or getattr(cache, "still_over", False))
    record = {
        "ts": wall,
        "freed_bytes": projects.freed_bytes + cache.freed_bytes,
        "per_root": per_root,
        "still_over": still_over,
        "unfinished": unfinished,
        "log": projects.log + cache.log,
    }
    if not apply:
        return record

    if unfinished:
        stamp.unlink(missing_ok=True)
    previous_temp = _previous_temp_roots(state / SWEEPS_LOG)
    try:
        record["temp_roots"] = measure_temp_roots(env)
    except Exception:
        pass
    if "temp_roots" in record:
        _surface_temp_growth(record["temp_roots"], previous_temp, cwd, env)
    try:
        repo_roots = measure_repo_roots(env)
        repo_roots["state_findings"] = repo_roots["state_findings"][:MAX_STATE_FINDINGS * 4]
        record["repo_roots"] = repo_roots
    except Exception:
        pass
    if "repo_roots" in record:
        _surface_repo_findings(record["repo_roots"], cwd)
        _surface_repo_budgets(record["repo_roots"], cwd, env)
    with open(state / SWEEPS_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    notice = state / NOTICE
    pressure = _pressure(roots, env) if still_over else None
    # An engine with the old cap-overage `still_over` can report true with ample free space; the
    # operator surfaces record real pressure only.
    if pressure is not None and (pressure["free_bytes"] is None or pressure["free_bytes"] < pressure["floor_bytes"]):
        _write_json(notice, {"ts": wall, "per_root": per_root, "log": record["log"], **pressure})
        _record_over_budget(
            cwd,
            "disk budget still over after sweep: " + json.dumps(per_root)
            + f" free_bytes={pressure['free_bytes']} floor_bytes={pressure['floor_bytes']}",
        )
    else:
        notice.unlink(missing_ok=True)
    return record


def child_argv(max_wall_s: float = CHILD_MAX_WALL_S) -> list:
    """argv of the detached full-sweep child: this script by absolute path, capped at `max_wall_s`."""
    return [sys.executable, os.path.abspath(__file__), "--child", "--max-wall-s", str(max_wall_s)]


def _run_child(max_wall_s: float) -> None:
    run_sweep(cwd=os.getcwd(), ignore_throttle=True, deadline_s=max_wall_s)


def _run_hook(cwd: str) -> None:
    policy = Policy.from_env()
    state = resolve_roots().state_dir
    if not sweep_due(state, policy, time.time()):
        return
    run_sweep(cwd=cwd, ignore_throttle=True, fast=True)
    spawn_detached(child_argv())


def main(argv=None) -> int:
    if not _ENGINE:
        return 0
    try:
        ap = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
        ap.add_argument("--child", action="store_true")
        ap.add_argument("--max-wall-s", type=float, default=CHILD_MAX_WALL_S)
        args, _unknown = ap.parse_known_args(sys.argv[1:] if argv is None else argv)
        if args.child:
            _run_child(args.max_wall_s)
            return 0
        raw = sys.stdin.read()
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        cwd = payload.get("cwd") if isinstance(payload, dict) else ""
        _run_hook(cwd if isinstance(cwd, str) else "")
    except BaseException as exc:  # noqa: BLE001 -- fail-open: boot must never wedge
        try:
            sys.__stderr__.write(f"[session-start-disk-budget] sweep failed (fail-open): {exc!r}\n")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
