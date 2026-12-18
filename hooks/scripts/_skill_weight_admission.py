"""Pure admission predicate for the skill-weight pre-commit guard, and the one
definition of the three skill-weight ceiling constants.

`admission_violations(proposed, base, baseline)` answers: which skill, or the
fleet total, does this proposed tree put over its limit while growing it
versus the base? Growth is the trigger, so a tree already over budget still
admits a commit that shrinks it. The test suite
(`test_skill_weight_budget.py`) imports `CEILING`, `NEW_SKILL_CAP` and
`CEILING_NOISE_BAND` from here, so the test and the gate cannot disagree.

Negative-spec: no subprocess, no filesystem read of the repo state. Callers
(`guard-skill-weight-budget-precommit.py`) own the git I/O and pass plain
`{skill name: resident bytes}` mappings plus the parsed baseline JSON.

A limit is never raised to admit growth. `limit_raises(proposed_baseline,
base_baseline, resolve)` refuses any baseline edit that moves a limit, floor or
the ceiling upward, or adds an exception above CEILING; the way to fit an
addition is to cut text. The one admitted route is a named-commit reset of a
resident-body limit (`fleet`, or an exception at or below CEILING): the raised
entry carries `reset: {reason, commits}` and every commit resolves and is an
ancestor of the base (`reset_defects`). `resolve` is the caller's git-backed
sha check; without one no reset is admitted.

`merge_parent_base(sizes_list, baselines_list)` builds the synthetic base for a
merge commit (per-key max over the parents, each scope carrying the `reset:` of
the parent supplying its max limit), so only weight and limits neither parent
carries are judged as the merge's own.
"""

from __future__ import annotations

import re
import sys
from typing import Callable
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
import _hook_ratchet_shared as shared  # noqa: E402

# Chosen as ~3x the measured corpus median resident load (8,357 B -- see the
# baseline's own `fleet.coverage_note` for the live-measured figure this was
# justified against), not reverse-engineered from a target. See the baseline
# `coverage_note` for exactly which skills this flags today.
CEILING = 25_600  # 25 KiB

# A brand-new skill with no manifest entry is held to the bare CEILING --
# same reasoning as the hook gate's own NEW_HOOK_CAP: this domain already
# has a hard per-item ceiling every skill, new or old, is held to, so there
# is no principled basis for granting a new skill more headroom than an
# existing one gets.
NEW_SKILL_CAP = CEILING

# Ceiling-leg noise band. A skill's measured resident moves by tens to low
# hundreds of bytes on an ordinary reworded sentence, and without a band this
# ratchet converts that jitter into an authored-justification ceremony plus a
# PERMANENT floor raise. The band buys the jitter and nothing else.
#
# It does NOT re-baseline, and that is the whole design. A within-band overage
# passes while the recorded `limit` stays where it is, so the comparison on the
# next run is still against the ORIGINAL limit -- drift cannot accumulate 255 B
# at a time into an unbounded rise, which is exactly what a band that silently
# rewrote the baseline would allow. Growth past the band is still red, and the
# limit is never raised to admit it: `limit_raises` refuses that edit.
#
# Flat, not proportional: jitter is a property of prose editing, not of entry
# size, so a percentage would hand the largest entries the largest free pass
# for no reason connected to how they actually change.
CEILING_NOISE_BAND = 256


def admission_violations(
    proposed: "dict[str, int]", base: "dict[str, int]", baseline: dict
) -> "list[str]":
    """Refusal lines for growth over budget; empty means admit.

    `proposed` and `base` map skill name -> resident bytes. `baseline` is the
    parsed skill-weight-budget JSON read from the proposed tree; a raised
    limit in it is judged separately by `limit_raises`. A skill absent from
    `base` counts as 0 there. Each line reads
    `<leg> <name>: <measured> B > <limit> B (+<delta>)`, where delta is growth
    versus base."""
    lines: "list[str]" = []

    total, base_total = sum(proposed.values()), sum(base.values())
    fleet_limit = baseline["fleet"]["resident_limit"]
    if shared.fleet_over(total, fleet_limit) and total > base_total:
        lines.append(f"fleet resident: {total} B > {fleet_limit} B (+{total - base_total})")

    manifest = baseline.get("exceptions", {})
    banded = {
        name: {"limit": entry["limit"] + CEILING_NOISE_BAND} for name, entry in manifest.items()
    }
    over = dict(shared.over_limit(proposed, banded))
    over.update(
        {
            name: (size, NEW_SKILL_CAP)
            for name, size in shared.unbaselined_over(proposed, manifest, NEW_SKILL_CAP).items()
        }
    )
    for name in sorted(over):
        size, limit = over[name]
        grown = size - base.get(name, 0)
        if grown > 0:
            lines.append(f"skill {name}: {size} B > {limit} B (+{grown})")
    return lines


def _supplier(entries: "list[dict]", key: str) -> "dict | None":
    """The entry holding the largest int `key`; a tie prefers one carrying a
    `reset:` block, then the earliest."""
    best = None
    for entry in entries:
        value = entry.get(key)
        if not isinstance(value, int):
            continue
        if best is None:
            best = entry
            continue
        top = best[key]
        if value > top or (value == top and "reset" in entry and "reset" not in best):
            best = entry
    return best


def _merged_scope(entries: "list[dict]", keys: "tuple[str, ...]", primary: str) -> dict:
    merged = dict(entries[0])
    for key in keys:
        values = [e[key] for e in entries if isinstance(e.get(key), int)]
        if values:
            merged[key] = max(values)
    supplier = _supplier(entries, primary)
    if supplier is not None:
        merged.pop("reset", None)
        if "reset" in supplier:
            merged["reset"] = supplier["reset"]
    return merged


def merge_parent_base(
    sizes_list: "list[dict[str, int]]", baselines_list: "list[dict | None]"
) -> "tuple[dict[str, int], dict | None]":
    """The synthetic base a merge commit is judged against: the per-key max of
    its parents, so weight or a limit either parent already carries is never
    charged to the merge.

    Sizes take the per-key max. The baseline takes the per-key max of
    `fleet.resident_limit`, `fleet.resident_ratchet_floor`, `ceiling`, and each
    exception's `limit` and `ratchet_floor` (the union of exceptions). A scope
    carries the `reset:` block of the parent supplying its max limit, so a reset
    either parent already carries is not read as merge-new. A `None` baseline
    is skipped; none at all yields `None` (admits, as `limit_raises` does)."""
    sizes: "dict[str, int]" = {}
    for one in sizes_list:
        for name, size in one.items():
            sizes[name] = max(size, sizes.get(name, size))

    parents = [b for b in baselines_list if isinstance(b, dict)]
    if not parents:
        return sizes, None

    merged = dict(parents[0])
    fleets = [p.get("fleet", {}) for p in parents if isinstance(p.get("fleet"), dict)]
    if fleets:
        merged["fleet"] = _merged_scope(
            fleets, ("resident_limit", "resident_ratchet_floor"), "resident_limit"
        )
    ceilings = [p["ceiling"] for p in parents if isinstance(p.get("ceiling"), int)]
    if ceilings:
        merged["ceiling"] = max(ceilings)
    names = sorted({n for p in parents for n in p.get("exceptions", {})})
    merged["exceptions"] = {
        name: _merged_scope(
            [p["exceptions"][name] for p in parents if name in p.get("exceptions", {})],
            ("limit", "ratchet_floor"),
            "limit",
        )
        for name in names
    }
    return sizes, merged


_SHA = re.compile(r"[0-9a-f]{7,40}")


def reset_defects(entry: dict, resolve: "Callable[[str], bool] | None") -> "list[str]":
    """Why `entry`'s `reset:` block does not admit a raise; empty means it does.

    A block is `{reason, commits}`: a non-empty `reason` and a non-empty list
    of hex shas, each of which `resolve(sha)` confirms names a commit that is an
    ancestor of the base. `resolve` of None (no git) admits nothing."""
    block = entry.get("reset") if isinstance(entry, dict) else None
    if not isinstance(block, dict):
        return ["no `reset:` block"]
    defects: "list[str]" = []
    reason = block.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        defects.append("`reset.reason` missing or empty")
    commits = block.get("commits")
    if not isinstance(commits, list) or not commits:
        defects.append("`reset.commits` missing or empty")
        return defects
    for sha in commits:
        if not isinstance(sha, str) or not _SHA.fullmatch(sha):
            defects.append(f"`reset.commits` entry {sha!r} is not a commit sha")
        elif resolve is None or not resolve(sha):
            defects.append(f"reset commit {sha} does not resolve to an ancestor of the base")
    return defects


def limit_raises(
    proposed_baseline: dict,
    base_baseline: "dict | None",
    resolve: "Callable[[str], bool] | None" = None,
) -> "list[str]":
    """Refusal lines for a baseline edit that raises any limit; empty means admit.

    Compares `fleet.resident_limit`, `fleet.resident_ratchet_floor`, the
    top-level `ceiling`, and each exception's `limit` and `ratchet_floor`
    against the base. A new exception whose `limit` exceeds CEILING counts as a
    raise from CEILING. `base_baseline is None` (no prior revision) admits.
    Lowering a value or deleting an exception is never a finding. Each line
    reads `limit-raise <path>: <old> B -> <new> B (+<delta>)`.

    A raise of `fleet` or of an existing exception is admitted when that entry
    carries a `reset:` block the base did not already carry, whose commits
    `resolve` confirms (`reset_defects`), and, for an exception, whose new
    limit stays at or under CEILING. The top-level `ceiling` and a new
    exception above CEILING are never admitted. A refused block adds one
    `reset-refused <scope>: <defect>` line per defect."""
    if base_baseline is None:
        return []
    lines: "list[str]" = []

    def _scope(scope: str, entry: dict, base_entry: dict, keys, *, resettable: bool) -> None:
        raised: "list[str]" = []
        for key in keys:
            old, new = base_entry.get(key), entry.get(key)
            if isinstance(old, int) and isinstance(new, int) and new > old:
                raised.append(f"limit-raise {scope}.{key}: {old} B -> {new} B (+{new - old})")
        if not raised:
            return
        if resettable and entry.get("reset") != base_entry.get("reset"):
            defects = reset_defects(entry, resolve)
            if not defects:
                return
            raised += [f"reset-refused {scope}: {d}" for d in defects]
        lines.extend(raised)

    _scope(
        "fleet",
        proposed_baseline.get("fleet", {}),
        base_baseline.get("fleet", {}),
        ("resident_limit", "resident_ratchet_floor"),
        resettable=True,
    )
    old_ceiling, new_ceiling = base_baseline.get("ceiling"), proposed_baseline.get("ceiling")
    if isinstance(old_ceiling, int) and isinstance(new_ceiling, int) and new_ceiling > old_ceiling:
        lines.append(
            f"limit-raise ceiling: {old_ceiling} B -> {new_ceiling} B (+{new_ceiling - old_ceiling})"
        )

    base_exceptions = base_baseline.get("exceptions", {})
    for name, entry in sorted(proposed_baseline.get("exceptions", {}).items()):
        if name not in base_exceptions:
            _scope(f"exceptions.{name}", entry, {"limit": CEILING}, ("limit",), resettable=False)
            continue
        within_ceiling = all(
            not isinstance(entry.get(k), int) or entry[k] <= CEILING for k in ("limit", "ratchet_floor")
        )
        _scope(
            f"exceptions.{name}",
            entry,
            base_exceptions[name],
            ("limit", "ratchet_floor"),
            resettable=within_ceiling,
        )
    return lines
