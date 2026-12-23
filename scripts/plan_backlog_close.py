"""Scripted closes for the /update-docs plan backlog: completion-date stamps and evidence closes.

`stamp-undated` gives every terminal plan that carries no completion key a `completed: <date>`
from its last commit. `close` closes a stale in-flight plan when mechanical evidence settles it: a
plan that cites it as `supersedes`, a `deliverable_id` joined to a shipped baton or the completion
archive, or a task spine with no open row. `stale` (run after `close`) defers every quiet draft or
reviewed plan no rule settles and no live signal holds, with a `stale:` reason the engine re-opens on
pickup; it takes the stale class out of the judgment step. All three default to a dry run that emits the shared report
(see doc_bookkeeping_contract); `--apply` writes. Every status flip goes through the
`plan-status-transition` stamper with `--no-commit`, so its refusals are reported, never forced,
and the caller owns the commit. The stamper has no read-only mode, so a `close` dry run lists
`close-candidate` rows that `--apply` may still refuse. Stdlib only.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import output_tree_layout  # noqa: E402
from doc_bookkeeping_contract import Report, resolve_repo_root, run_step  # noqa: E402
from update_docs_bookkeeping import (  # noqa: E402
    _CHECKED,
    _COMPLETION_KEYS,
    _IN_FLIGHT,
    _TERMINAL_DONE,
    PLAN_PRUNE_AGE_DAYS,
    _age_days,
    _git,
    _plan_files,
    _read,
    _rel,
    parse_frontmatter,
    scalar,
)

HEAD_BYTES = 8192
_SUPERSEDES_KEYS = ("supersedes", "supersedes_plan", "supersedes_plans")
_PLAN_NAME = re.compile(r"[\w][\w.\-]*\.md")
_FENCE = re.compile(r"^```ya?ml\s+plan-tasks\s*\n(.*?)^```", re.M | re.S)
_ROW_START = re.compile(r"^- id:", re.M)
_DISPOSITION = re.compile(r"^\s+disposition:\s*([\w]+)", re.M)
# A spine is complete when no row is open and at least one row landed; `backlogged` is deferred
# work, so it blocks completion like `open`.
_SETTLED = {"coded", "delivered_elsewhere", "wont_do", "spun_off", "closed"}
_LANDED = {"coded", "delivered_elsewhere"}
_STATUS_LINE = re.compile(r"^status:[^\r\n]*", re.M)
_NULLISH = {"", "null", "none", "~"}


def _head(path: Path) -> str:
    try:
        with path.open("rb") as fh:
            return fh.read(HEAD_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _frontmatter_end(text: str) -> int:
    """Offset just past the closing `---` line, or -1 when the file has no frontmatter block."""
    if not text.startswith("---"):
        return -1
    match = re.search(r"^---\s*$", text[3:], re.M)
    return -1 if match is None else 3 + match.end()


_HISTORY: dict[tuple[str, str], list[tuple[str, str, str, str]]] = {}


def _history(repo: Path) -> list[tuple[str, str, str, str]]:
    """Newest-first `(date, status, path, old_path)` rows of one `git log -M` pass over docs/plans,
    cached per (repo, HEAD)."""
    head = (_git(repo, "rev-parse", "HEAD") or "").strip()
    key = (str(repo), head)
    if key not in _HISTORY:
        out = _git(repo, "log", "-M", "--name-status", "--format=@%cs", "--", "docs/plans") or ""
        rows: list[tuple[str, str, str, str]] = []
        date = ""
        for line in out.splitlines():
            if line.startswith("@"):
                date = line[1:].strip()
            elif line and date:
                cols = line.split("	")
                if len(cols) >= 3 and cols[0].startswith("R"):
                    rows.append((date, cols[0], cols[2], cols[1]))
                elif len(cols) == 2:
                    rows.append((date, cols[0], cols[1], ""))
        _HISTORY[key] = rows
    return _HISTORY[key]


def commit_date(repo: Path, plan: Path) -> str | None:
    """`YYYY-MM-DD` of the plan's last content commit, or None when it has no history. One cached
    `git log -M` pass; a pure rename (the `docs/plans/<YYYY-MM>/` shard move) is not a content
    commit, it only re-points the walk at the old path."""
    current = _rel(repo, plan)
    for date, status, path, old in _history(repo):
        if path != current:
            continue
        if status.startswith("R"):
            if status != "R100":
                return date
            current = old
        elif status[0] in "AM":
            return date
    return None


def insert_completed(text: str, date: str) -> str | None:
    """`text` with `completed: <date>` placed after the top-level `status:` line; None when the
    file has no frontmatter status line to anchor it or already carries a completion key."""
    end = _frontmatter_end(text)
    if end < 0:
        return None
    block = text[:end]
    fm = parse_frontmatter(text)
    if any(scalar(fm.get(key)) for key in _COMPLETION_KEYS):
        return None
    match = _STATUS_LINE.search(block)
    if match is None:
        return None
    eol = "\r\n" if "\r\n" in block else "\n"
    return block[: match.end()] + f"{eol}completed: {date}" + block[match.end() :] + text[end:]


def _write_text_preserving(path: Path, new_text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(new_text)


def _read_raw(path: Path) -> str:
    """Text with line endings intact, so a stamp never rewrites a CRLF file's endings."""
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            return fh.read()
    except OSError:
        return ""


def terminal_undated(repo: Path) -> list[Path]:
    out = []
    for plan in _plan_files(repo):
        fm = parse_frontmatter(_read(plan))
        if scalar(fm.get("status")) in _TERMINAL_DONE and not any(scalar(fm.get(k)) for k in _COMPLETION_KEYS):
            out.append(plan)
    return out


def stale_in_flight(repo: Path) -> list[Path]:
    """The plans `update_docs_bookkeeping plans` reports as stale: in flight, past the age floor,
    no checked box. `executing` plans are never candidates."""
    out = []
    for plan in _plan_files(repo):
        text = _read(plan)
        status = scalar(parse_frontmatter(text).get("status"))
        if status in _IN_FLIGHT - {"executing"} and _age_days(plan) > PLAN_PRUNE_AGE_DAYS and not _CHECKED.search(text):
            out.append(plan)
    return out


def spine_complete(text: str) -> bool:
    """True when the plan-tasks fence has rows, none open or backlogged, and one landed."""
    fence = _FENCE.search(text)
    if fence is None:
        return False
    dispositions: list[str] = []
    for row in _ROW_START.split(fence.group(1))[1:]:
        found = _DISPOSITION.search(row)
        dispositions.append(found.group(1) if found else "open")
    return bool(dispositions) and set(dispositions) <= _SETTLED and bool(set(dispositions) & _LANDED)


class Evidence:
    """Repo-wide join keys, built once per run from frontmatter heads (never whole files)."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.citers: dict[str, list[str]] = {}
        self.plan_names: dict[str, int] = {}
        self.shipped: dict[str, str] = {}
        for path in _plan_files(repo):
            self.plan_names[path.name] = self.plan_names.get(path.name, 0) + 1
        self._index_citers()
        self._index_shipped()

    def _sources(self, *dirs: str) -> list[Path]:
        out: list[Path] = []
        for d in dirs:
            root = self.repo / d
            if root.is_dir():
                out += [p for p in sorted(root.rglob("*.md")) if ".md." not in p.name]
        return out

    def _index_citers(self) -> None:
        for path in [*_plan_files(self.repo), *self._sources("docs/decisions", "state/handoffs")]:
            fm = parse_frontmatter(_head(path))
            for key in _SUPERSEDES_KEYS:
                for name in _PLAN_NAME.findall(fm.get(key, "")):
                    base = Path(name).name
                    if base != path.name:
                        self.citers.setdefault(base, []).append(_rel(self.repo, path))

    def _index_shipped(self) -> None:
        for path in self._sources("state/handoffs", "archive/handoffs"):
            fm = parse_frontmatter(_head(path))
            did = scalar(fm.get("deliverable_id"))
            if scalar(fm.get("deployment_state")) == "shipped" and did.lower() not in _NULLISH:
                self.shipped.setdefault(did, f"baton:{_rel(self.repo, path)}")
        self.completed: list[str] = []
        for path in self._sources("archive/completed"):
            self.completed.append(_rel(self.repo, path))
            did = scalar(parse_frontmatter(_head(path)).get("deliverable_id"))
            if did.lower() not in _NULLISH:
                self.shipped.setdefault(did, f"completion-archive:{_rel(self.repo, path)}")

    def completion_by_slug(self, plan: Path) -> str | None:
        """A completion entry whose name carries the plan's slug (date prefix dropped, an optional
        `-<hex>` suffix allowed). Most pre-spine completion entries carry no deliverable_id, so the
        slug is their only join key. Trap: a plan closed in parts has an entry for an earlier part
        (the calibration's cs-claim-plan-execution-lock); its residue rides a queue row, not this rule."""
        slug = plan.stem[11:] if re.match(r"\d{4}-\d{2}-\d{2}-", plan.stem) else plan.stem
        if not slug:
            return None
        pattern = re.compile(r"(?:^|-)" + re.escape(slug) + r"(?:-[0-9a-f]{6,})?\.md$")
        return next((rel for rel in self.completed if pattern.search(Path(rel).name)), None)


def classify(repo: Path, plan: Path, evidence: Evidence) -> dict | None:
    """The close rule that fires for a stale plan, or None (residue). Superseded wins over a
    shipped join, which wins over a complete spine."""
    text = _read(plan)
    fm = parse_frontmatter(text)
    own_by = scalar(fm.get("superseded_by"))
    if own_by and (repo / own_by).is_file() and (repo / own_by).resolve() != plan.resolve():
        return {"rule": "superseded-by", "status": "superseded", "by": own_by, "evidence": f"superseded_by:{own_by}"}
    own_cited = {
        Path(n).name for key in _SUPERSEDES_KEYS for n in _PLAN_NAME.findall(fm.get(key, ""))
    }
    citer = next(
        (c for c in evidence.citers.get(plan.name, []) if Path(c).name not in own_cited),
        None,
    )
    if citer and evidence.plan_names.get(plan.name, 0) <= 1:
        return {"rule": "superseded-by", "status": "superseded", "by": citer, "evidence": f"supersedes-citer:{citer}"}
    did = scalar(fm.get("deliverable_id"))
    if did.lower() not in _NULLISH and did in evidence.shipped:
        return {"rule": "shipped-join", "status": "completed", "evidence": evidence.shipped[did]}
    if spine_complete(text):
        return {"rule": "spine-complete", "status": "completed", "evidence": "plan-tasks: no open row"}
    entry = evidence.completion_by_slug(plan)
    if entry:
        return {"rule": "completion-entry", "status": "completed", "evidence": f"completion-archive:{entry}"}
    return None


def _stamper() -> str | None:
    return shutil.which("plan-status-transition")


def run_stamper(repo: Path, plan: Path, close: dict) -> tuple[bool, str]:
    """One status flip through the engine stamper, uncommitted; (ok, stderr/stdout tail)."""
    exe = _stamper()
    if exe is None:
        return False, "plan-status-transition not on PATH"
    argv = [exe]
    if close["status"] == "superseded":
        argv += ["stamp-superseded", "--plan", str(plan), "--by", str(repo / close["by"]), "--no-commit"]
    else:
        argv += ["stamp-implemented", "--plan", str(plan), "--no-commit", "--no-cascade"]
    proc = subprocess.run(  # guard-allow: no-bare-python-spawn the engine stamper is the one status writer
        argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(repo),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    tail = (proc.stderr.strip() or proc.stdout.strip()).splitlines()[-1:] or [""]
    return proc.returncode == 0, tail[0][:300]


def _stamp_completed(plan: Path, date: str) -> bool:
    new = insert_completed(_read_raw(plan), date)
    if new is None:
        return False
    _write_text_preserving(plan, new)
    return True


def stamp_undated(repo: Path, report: Report, apply: bool, limit: int | None = None) -> int:
    stamped = 0
    for plan in terminal_undated(repo)[:limit]:
        rel = _rel(repo, plan)
        date = commit_date(repo, plan)
        if date is None:
            report.action("skip", rel, reason="no git history for a completion date")
            continue
        if apply and not _stamp_completed(plan, date):
            report.action("skip", rel, reason="no frontmatter status line to anchor the stamp")
            continue
        stamped += 1
        report.action("stamp-undated", rel, completed=date, reason="terminal status, no completion key", applied=apply)
    report.action("stamp-undated-summary", count=stamped, applied=apply)
    return stamped


def close_stale(
    repo: Path,
    report: Report,
    apply: bool,
    limit: int | None = None,
    stamper: Callable[[Path, Path, dict], tuple[bool, str]] | None = None,
    exclude: frozenset[str] = frozenset(),
) -> list[dict]:
    """Close every stale plan a rule settles; return the residue rows (no rule, no date, or a
    stamper refusal). A dry run consults no stamper: it reports `close-candidate`, never `close`,
    and counts them as `candidates` with `closed: 0`."""
    stamp = stamper or run_stamper
    evidence = Evidence(repo)
    residue: list[dict] = []
    closed = candidates = 0
    for plan in stale_in_flight(repo)[:limit]:
        rel = _rel(repo, plan)
        if rel in exclude:
            residue.append({"path": rel, "reason": "excluded by the caller"})
            continue
        verdict = classify(repo, plan, evidence)
        if verdict is None:
            residue.append({"path": rel, "reason": "no mechanical rule fired"})
            continue
        date = commit_date(repo, plan) if verdict["status"] == "completed" else None
        if verdict["status"] == "completed" and date is None:
            residue.append({"path": rel, "reason": "rule fired but no git history for a completion date", **verdict})
            continue
        entry = {**verdict, "reason": f"{verdict['rule']}: {verdict['evidence']}"}
        if date:
            entry["completed"] = date
        if not apply:
            candidates += 1
            report.action(
                "close-candidate", rel, applied=False, stamper="not consulted; apply may refuse", **entry
            )
            continue
        ok, detail = stamp(repo, plan, verdict)
        if not ok:
            residue.append({"path": rel, "reason": f"stamper refused: {detail}", **verdict})
            report.action("refused", rel, detail=detail, **{k: v for k, v in verdict.items() if k != "evidence"})
            continue
        if date and not _stamp_completed(plan, date):
            report.action("completed-stamp-missed", rel, detail="status flipped but completed: not written")
        closed += 1
        report.action("close", rel, applied=True, **entry)
    extra = {} if apply else {"candidates": candidates}
    report.action(
        "close-summary", closed=closed, residue=len(residue), applied=apply,
        age_floor_days=PLAN_PRUNE_AGE_DAYS, **extra,
    )
    return residue


STALE_DAYS = 30
STALE_STATUSES = {"draft", "reviewed"}
STALE_REASON = f"stale: no progress {STALE_DAYS}+ days, unverified; re-opens on pickup"
_OPEN_HANDOFF = re.compile(r"^deployment_state:\s*['\"]?(ready_to_fire|in_flight|awaiting_gate)\b", re.M)


def _head_fm(text: str) -> str:
    end = _frontmatter_end(text)
    return text[:end] if end > 0 else ""


class LiveSignals:
    """The signals that keep a quiet plan out of the stale class: an open handoff naming it, a
    live plan claim, or a commit in the last STALE_DAYS whose message names its slug or ids."""

    def __init__(self, repo: Path) -> None:
        # Frontmatter only: an open handoff's prose cites plans in passing, which made every plan live.
        # Recent only: most stale plans carry their own never-fired execution baton, ready_to_fire for
        # months; a baton as quiet as its plan is not a live signal, and pickup of it re-opens the plan.
        # Trap: the handoff's own created/updated dates, never git history; a sharding commit touched
        # every handoff at once.
        cutoff = (datetime.date.today() - datetime.timedelta(days=STALE_DAYS)).isoformat()
        fms = []
        for p in output_tree_layout.iter_tree_entries(repo, "state/handoffs", "*.md"):
            text = _read(p)
            if not _OPEN_HANDOFF.search(text):
                continue
            fm = parse_frontmatter(text)
            dates = [str(scalar(fm.get(k)) or "")[:10] for k in ("created", "updated")]
            if max(dates) >= cutoff:
                fms.append(_head_fm(text))
        self.handoff_fm = "\n".join(fms)
        claims = repo / ".coordinator-local" / "coordinator-sessions" / "plan-claims"
        self.claims = {p.name for p in claims.iterdir()} if claims.is_dir() else set()
        # Messages only: bookkeeping sweeps touch hundreds of plan files and are not progress.
        self.recent = _git(repo, "log", f"--since={STALE_DAYS}.days", "--format=%s%n%b") or ""

    def live(self, plan: Path) -> str | None:
        name, stem = plan.name, plan.stem
        slug = stem[11:] if re.match(r"\d{4}-\d{2}-\d{2}-", stem) else stem
        fm = parse_frontmatter(_read(plan))
        ids = [i for i in (scalar(fm.get("deliverable_id")), scalar(fm.get("plan_id"))) if i and i.lower() not in _NULLISH]
        if any(k in self.handoff_fm for k in (name, *ids)):
            return "open handoff names it"
        if any(c.startswith(stem) for c in self.claims):
            return "live plan claim"
        if any(k in self.recent for k in ([slug] if slug else []) + ids):
            return f"commit in the last {STALE_DAYS} days names it"
        return None


def run_defer_stamper(repo: Path, plan: Path, _verdict: dict) -> tuple[bool, str]:
    exe = _stamper()
    if exe is None:
        return False, "plan-status-transition not on PATH"
    proc = subprocess.run(  # guard-allow: no-bare-python-spawn the engine stamper is the one status writer
        [exe, "stamp-deferred", "--plan", str(plan), "--reason", STALE_REASON, "--no-commit"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(repo),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    tail = (proc.stderr.strip() or proc.stdout.strip()).splitlines()[-1:] or [""]
    return proc.returncode == 0, tail[0][:300]


def stale_sweep(
    repo: Path,
    report: Report,
    apply: bool,
    limit: int | None = None,
    stamper: Callable[[Path, Path, dict], tuple[bool, str]] | None = None,
    exclude: frozenset[str] = frozenset(),
) -> int:
    """Defer every quiet draft/reviewed plan with no live signal. Run after `close`: a close rule
    still firing here means the stamper refused it (no review stamp, no met exit criterion), and the
    plan is staled with that rule recorded, so pickup re-opens it into the review route. Trap:
    `deferred` is the stale class only with STALE_REASON; the engine restores the prior status when
    pickup or execute-plan takes it up."""
    stamp = stamper or run_defer_stamper
    evidence, signals = Evidence(repo), LiveSignals(repo)
    staled = 0
    for plan in stale_in_flight(repo)[:limit]:
        rel = _rel(repo, plan)
        status = scalar(parse_frontmatter(_read(plan)).get("status"))
        if rel in exclude or status not in STALE_STATUSES:
            continue
        verdict = classify(repo, plan, evidence)
        if signal := signals.live(plan):
            report.action("live", rel, reason=signal)
            continue
        if apply:
            ok, detail = stamp(repo, plan, {})
            if not ok:
                report.action("refused", rel, detail=detail)
                continue
        staled += 1
        extra = {"close_rule_refused": verdict["rule"]} if verdict else {}
        report.action("stale", rel, applied=apply, prior_status=status, **extra)
    report.action("stale-summary", staled=staled, applied=apply, quiet_days=STALE_DAYS)
    return staled


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["stamp-undated", "close", "stale"])
    parser.add_argument("--repo", help="repo root; defaults to the current directory")
    parser.add_argument("--apply", action="store_true", help="write; the default is a dry run")
    parser.add_argument("--limit", type=int, help="process at most N candidates")
    parser.add_argument("--exclude", action="append", default=[], help="close/stale: repo-relative plan path to leave open (repeatable)")
    parser.add_argument("--residue-out", help="close: write the residue JSON list here for the preview step")
    args = parser.parse_args(argv)
    repo = resolve_repo_root(args.repo or str(Path.cwd()))

    def body(report: Report) -> None:
        if args.command == "stamp-undated":
            stamp_undated(repo, report, args.apply, args.limit)
            return
        if args.command == "stale":
            stale_sweep(repo, report, args.apply, args.limit, exclude=frozenset(args.exclude))
            return
        residue = close_stale(repo, report, args.apply, args.limit, exclude=frozenset(args.exclude))
        if args.residue_out:
            out = Path(args.residue_out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(residue, indent=2) + "\n", encoding="utf-8")
            report.action("residue-written", args.residue_out, count=len(residue))

    return run_step(f"plan-backlog-close:{args.command}", body)


if __name__ == "__main__":
    sys.exit(main())
