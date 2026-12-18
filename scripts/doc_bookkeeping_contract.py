"""Report contract shared by the script-run doc bookkeeping steps.

Every doc-ceremony script (update-docs, doc link check, week changelog bucket, workday-start
argv runner) emits one JSON object on stdout:

  {"step": str, "actions": [...], "judgment_needed": [...], "elapsed_s": float, "error"?: str}

`actions` lists what the script did or declined to do. `judgment_needed` lists the cases the
rules cannot settle; each is handed to a named agent beside the step. Exit 0 on success, 1 on
failure. Stdlib only.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Callable

EXIT_OK = 0
EXIT_FAIL = 1
_ROOT_MARKERS = (".coordinator-dev-repo", ".git")


def resolve_repo_root(cli_value: str | None = None, start: Path | None = None) -> Path:
    """The repo a script operates on: `--repo` if given, else the nearest ancestor of this
    file (or `start`) holding a repo marker, else the current directory."""
    if cli_value:
        return Path(cli_value).resolve()
    here = (start or Path(__file__)).resolve()
    for parent in (here, *here.parents):
        if any((parent / marker).exists() for marker in _ROOT_MARKERS):
            return parent
    return Path.cwd().resolve()


class Report:
    """Accumulates one step's report; `to_dict` is the stdout contract."""

    def __init__(self, step: str) -> None:
        self.step = step
        self.actions: list[dict[str, Any]] = []
        self.judgment_needed: list[dict[str, Any]] = []
        self.error: str | None = None
        self._start = time.perf_counter()

    def action(self, kind: str, path: str | None = None, **detail: Any) -> None:
        """Record something the script did or deliberately skipped."""
        entry: dict[str, Any] = {"kind": kind}
        if path is not None:
            entry["path"] = path
        entry.update(detail)
        self.actions.append(entry)

    def judge(self, subject: str, question: str, **detail: Any) -> None:
        """Record a case the rules cannot settle; the named agent beside the step takes it."""
        self.judgment_needed.append({"subject": subject, "question": question, **detail})

    def fail(self, message: str) -> None:
        self.error = message

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "step": self.step,
            "actions": self.actions,
            "judgment_needed": self.judgment_needed,
            "elapsed_s": round(time.perf_counter() - self._start, 3),
        }
        if self.error is not None:
            out["error"] = self.error
        return out

    @property
    def exit_code(self) -> int:
        return EXIT_FAIL if self.error is not None else EXIT_OK


def validate_report(report: dict[str, Any]) -> list[str]:
    """Contract violations in a report dict; empty when it conforms."""
    problems: list[str] = []
    if not isinstance(report.get("step"), str) or not report.get("step"):
        problems.append("step must be a non-empty string")
    for key in ("actions", "judgment_needed"):
        if not isinstance(report.get(key), list):
            problems.append(f"{key} must be a list")
    if "error" in report and not isinstance(report["error"], str):
        problems.append("error must be a string")
    return problems


_SUMMARY_STR_CLIP = 200


def _summarize(payload: dict[str, Any]) -> dict[str, Any]:
    """Small scalars of `payload` for a truncation envelope: scalar values kept (strings clipped),
    a list as `<key>_count`, a dict as its scalar entries."""
    summary: dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, list):
            summary[f"{key}_count"] = len(value)
        elif isinstance(value, dict):
            summary[key] = {
                k: (v[:_SUMMARY_STR_CLIP] if isinstance(v, str) else v)
                for k, v in value.items()
                if v is None or isinstance(v, (str, int, float, bool))
            }
        elif isinstance(value, str):
            summary[key] = value[:_SUMMARY_STR_CLIP]
        else:
            summary[key] = value
    return summary


def cap_json_text(
    payload: dict[str, Any], cap_chars: int | None, full_output_dir: Path | None, stem: str = "full-output"
) -> str:
    """`payload` as one JSON line. Past `cap_chars` (None: never) the whole JSON goes to a file under
    `full_output_dir` and the returned line is a valid truncation envelope:
    `{"truncated": true, "cap_chars", "total_chars", "full_output": <abs path>|null,
    "full_output_error"?: str, "summary": {...}}`. A failed write leaves `full_output` null and says why."""
    text = json.dumps(payload)
    if cap_chars is None or len(text) <= cap_chars:
        return text
    full_output: str | None = None
    envelope: dict[str, Any] = {"truncated": True, "cap_chars": cap_chars, "total_chars": len(text)}
    try:
        if full_output_dir is None:
            raise OSError("no full-output directory")
        path = full_output_dir / f"{stem}-{time.strftime('%Y%m%dT%H%M%S')}-{time.time_ns()}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
        full_output = str(path.resolve())
    except OSError as exc:
        envelope["full_output_error"] = f"{type(exc).__name__}: {exc}"
    envelope["full_output"] = full_output
    envelope["summary"] = _summarize(payload)
    out = json.dumps(envelope)
    if len(out) > cap_chars:
        envelope["summary"] = {}
        out = json.dumps(envelope)
    return out


def load_full_report(report: dict[str, Any]) -> dict[str, Any]:
    """`report`, or the full report its truncation envelope points at; raises when the envelope names none."""
    if report.get("truncated") is not True:
        return report
    path = report.get("full_output")
    if not path:
        raise RuntimeError(f"report truncated and not saved: {report.get('full_output_error')}")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def emit(
    report: Report,
    stream: Any = None,
    cap_chars: int | None = None,
    full_output_dir: Path | None = None,
) -> int:
    """Print the report as one JSON line and return its exit code. With `cap_chars`, a report past
    the cap prints a truncation envelope naming the file holding the whole report."""
    stem = report.step.split(":", 1)[0] or "report"
    print(cap_json_text(report.to_dict(), cap_chars, full_output_dir, stem), file=stream or sys.stdout)
    return report.exit_code


def run_step(
    step: str,
    body: Callable[[Report], None],
    cap_chars: int | None = None,
    repo_root: Path | None = None,
) -> int:
    """Run `body` against a fresh Report; any exception becomes an error report, exit 1. With
    `cap_chars` and `repo_root`, an over-cap report spills to
    `<repo_root>/.coordinator-local/<step name before ':'>/` behind a truncation envelope."""
    report = Report(step)
    try:
        body(report)
    except Exception as exc:  # noqa: BLE001 - the contract reports every failure as JSON
        report.fail(f"{type(exc).__name__}: {exc}")
    full_output_dir = None
    if repo_root is not None:
        full_output_dir = Path(repo_root) / ".coordinator-local" / (step.split(":", 1)[0] or "report")
    return emit(report, cap_chars=cap_chars, full_output_dir=full_output_dir)
