#!/usr/bin/env python3
"""Fleet absolute-path lint CLI: grade every registered repo against the seeded gate, or adopt it in one.

No arguments: for each `repos.*` registry key present on this box, report whether the repo carries the
gate (a tracked copy byte-equal to the template), whether it passes, and whether its transitional
baseline is empty; exit 1 on any miss. `--adopt <repos key | .>` copies the template and
`_tripwire_root.py` into `<test path>/guards/` and nothing else; it never stages, never writes a
baseline, and writes nothing when it refuses.

The template is `tests/templates/test_no_absolute_path_literals.py` beside this script's plugin
root; its `GATE_VERSION` and `gate_findings(root)` are the whole interface this CLI consumes.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Callable, Sequence

GATE_NAME = "test_no_absolute_path_literals.py"
ROOT_HELPER = "_tripwire_root.py"
SELF_GATE = f"coordinator/tests/{GATE_NAME}"
TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "tests" / "templates"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_PROBLEM_LIMIT = 15
_FLAGS_WITH_VALUE = frozenset(
    {"-m", "-k", "-n", "-p", "-c", "-o", "-W", "--ignore", "--deselect", "--rootdir", "--maxfail", "--durations"}
)


class CliError(Exception):
    """A refusal that ends the run with exit 1 and a one-line reason."""


@dataclass(frozen=True)
class Registry:
    """`repos`: registry key -> checkout path. `mirrors`: repos key -> owner of a published mirror."""

    repos: dict[str, Path]
    mirrors: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Template:
    """The loaded gate template: its two projected files and the two names this CLI consumes."""

    module: ModuleType
    files: dict[str, bytes]

    @property
    def version(self) -> object:
        return self.module.GATE_VERSION


@dataclass(frozen=True)
class GateFolder:
    """Resolved destination folder (repo-relative, posix) and whether the runner is pytest."""

    folder: str
    pytest: bool
    runner: str


def settings_home() -> Path:
    override = os.environ.get("COORDINATOR_SETTINGS_HOME")
    if override:
        return Path(override)
    return Path(os.environ.get("CLAUDE_HOME") or str(Path.home())) / ".coordinator-claude-settings"


def _machine_local(reader: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            [sys.executable, str(reader), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
            creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CliError(f"machine-local {' '.join(args)} could not run: {exc!r}") from exc
    if done.returncode != 0:
        raise CliError(f"machine-local {' '.join(args)} failed (exit {done.returncode}): {done.stderr.strip()}")
    return done.stdout.strip()


def read_registry() -> Registry:
    """Read every set `repos.*` key and each published-mirror owner through the settings-home reader."""
    reader = settings_home() / "bin" / "_machine_local.py"
    if not reader.is_file():
        raise CliError(f"no machine-local reader at {reader}; install agent-coordinator")
    keys = _machine_local(reader, "keys", "--prefix", "repos", "--set-only").split()
    mirror_keys = set(_machine_local(reader, "keys", "--prefix", "publish.mirrors").split())
    repos: dict[str, Path] = {}
    mirrors: dict[str, str] = {}
    for key in keys:
        name = key.removeprefix("repos.")
        repos[name] = Path(_machine_local(reader, "get", key))
        if any(k.startswith(f"publish.mirrors.{name}.") for k in mirror_keys):
            owner_key = f"publish.mirrors.{name}.owner"
            mirrors[name] = _machine_local(reader, "get", owner_key) if owner_key in mirror_keys else "its source"
    return Registry(repos, mirrors)


def load_template(template_dir: Path) -> Template:
    """Import the gate template and read its projected files; a missing name is a CliError."""
    gate = template_dir / GATE_NAME
    helper = template_dir / ROOT_HELPER
    for path in (gate, helper):
        if not path.is_file():
            raise CliError(f"template file missing: {path}")
    name = "_fleet_abs_path_gate_template"
    spec = importlib.util.spec_from_file_location(name, gate)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        sys.modules.pop(name, None)
        raise CliError(f"cannot import the gate template {gate}: {exc!r}") from exc
    for attr in ("GATE_VERSION", "gate_findings"):
        if not hasattr(module, attr):
            raise CliError(f"gate template {gate} does not expose {attr}")
    return Template(module, {GATE_NAME: gate.read_bytes(), ROOT_HELPER: helper.read_bytes()})


def _git_tracked(root: Path) -> tuple[str, ...] | None:
    """Tracked paths of `root` (posix, repo-relative), or None when it is not a git checkout."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            check=False,
            timeout=120,
            creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    return tuple(p for p in done.stdout.decode("utf-8", "replace").split("\0") if p)


def _scalar(raw: str) -> str | None:
    raw = raw.strip()
    if not raw or raw in ("null", "~"):
        return None
    if raw[0] == '"':
        try:
            value, _ = json.JSONDecoder().raw_decode(raw)
        except ValueError:
            return None
        return value if isinstance(value, str) else None
    if raw[0] == "'":
        out, i = [], 1
        while i < len(raw):
            if raw[i] == "'":
                if raw[i + 1 : i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                return "".join(out)
            out.append(raw[i])
            i += 1
        return None
    return raw.split(" #", 1)[0].strip() or None


def read_fast_test_cmd(root: Path) -> str | None:
    """`fast_test_cmd` from the front matter of `coordinator.local.md`, or None."""
    path = root / "coordinator.local.md"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        if line.startswith("fast_test_cmd:"):
            return _scalar(line.split(":", 1)[1])
    return None


def _norm_folder(path: str) -> str:
    return path.replace("\\", "/").removeprefix("./").strip("/")


def resolve_test_path(root: Path, tracked: Sequence[str]) -> GateFolder:
    """The folder whose `guards/` subfolder holds the gate: the pytest path argument of
    `fast_test_cmd`, else `tests/` when tracked. Anything else is a CliError naming the detector."""
    hint = "run setup-detect-test-cmd.py --root to write fast_test_cmd"
    cmd = read_fast_test_cmd(root)
    if not cmd:
        raise CliError(f"no fast_test_cmd in {root / 'coordinator.local.md'}; {hint}")
    try:
        tokens = shlex.split(cmd)
    except ValueError as exc:
        raise CliError(f"fast_test_cmd is not parseable ({exc}); {hint}") from exc
    pytest_at = next((i for i, t in enumerate(tokens) if Path(t).name in ("pytest", "py.test")), None)
    if pytest_at is not None:
        skip = False
        for tok in tokens[pytest_at + 1 :]:
            if skip:
                skip = False
                continue
            if tok in _FLAGS_WITH_VALUE:
                skip = True
                continue
            if tok.startswith("-"):
                continue
            target = tok.split("::", 1)[0]
            full = root / target
            if full.is_dir():
                return GateFolder(_norm_folder(target), True, cmd)
            if full.is_file():
                return GateFolder(_norm_folder(str(Path(target).parent)), True, cmd)
    if any(p.startswith("tests/") for p in tracked):
        return GateFolder("tests", pytest_at is not None, cmd)
    raise CliError(f"fast_test_cmd {cmd!r} names no test path and no tests/ is tracked; {hint}")


def _gate_rel(folder: str) -> str:
    return f"{folder}/guards/{GATE_NAME}" if folder else f"guards/{GATE_NAME}"


def _older_ports(tracked: Sequence[str], dest: str) -> list[str]:
    return [p for p in tracked if p.rsplit("/", 1)[-1] == GATE_NAME and p != dest]


def _copy_version(data: bytes) -> str:
    for line in data.decode("utf-8", "replace").splitlines():
        if line.startswith("GATE_VERSION"):
            return line.split("=", 1)[1].strip()
    return "?"


@dataclass
class Report:
    """One repo's verdict. `status`: ok, miss, absent or mirror; `lines` are the detail lines."""

    label: str
    status: str
    lines: list[str] = field(default_factory=list)


def _problem_lines(problems: Sequence[str]) -> list[str]:
    ordered = sorted(problems, key=lambda p: (not p.startswith("code hit"), p))
    shown = [f"    {p}" for p in ordered[:_PROBLEM_LIMIT]]
    if len(ordered) > _PROBLEM_LIMIT:
        shown.append(f"    ... and {len(ordered) - _PROBLEM_LIMIT} more")
    return shown


def grade_repo(label: str, root: Path, template: Template, tracked_fn: Callable[[Path], tuple[str, ...] | None]) -> Report:
    """Grade one present repo: carries the gate, passes it, baseline empty."""
    tracked = tracked_fn(root)
    if tracked is None:
        return Report(label, "miss", [f"cannot list tracked files in {root}; not a git checkout"])
    tracked_set = set(tracked)
    self_gated = SELF_GATE in tracked_set
    if not self_gated:
        try:
            test_path = resolve_test_path(root, tracked)
        except CliError as exc:
            return Report(label, "miss", [str(exc)])
        dest = _gate_rel(test_path.folder)
        carry: list[str] = []
        for name, want in template.files.items():
            rel = _gate_rel(test_path.folder) if name == GATE_NAME else f"{test_path.folder}/guards/{name}".lstrip("/")
            have = (root / rel).read_bytes() if rel in tracked_set and (root / rel).is_file() else None
            if have is None:
                carry.append(f"no tracked {rel}; run --adopt {label.split(',')[0].strip()}")
            elif have != want:
                carry.append(
                    f"stale {rel} (copy GATE_VERSION {_copy_version(have)}, template {template.version}); "
                    f"run --adopt {label.split(',')[0].strip()}"
                )
        carry.extend(
            f"older port {p} collides with {dest} by basename; rename it, keep any rule the standard lacks"
            for p in _older_ports(tracked, dest)
        )
        if carry:
            return Report(label, "miss", carry)
    result = template.module.gate_findings(root)
    skipped = getattr(result, "skipped", "")
    if skipped:
        return Report(label, "miss", [f"gate skipped: {skipped}"])
    problems = tuple(getattr(result, "problems", ()))
    baseline = int(getattr(result, "baseline_entries", 0))
    detail: list[str] = []
    if problems:
        detail.append(f"{len(problems)} problem(s) from the gate")
        detail.extend(_problem_lines(problems))
    if baseline:
        detail.append(f"baseline non-empty: {baseline} entr{'y' if baseline == 1 else 'ies'}; adoption finishes at zero")
    if detail:
        return Report(label, "miss", detail)
    how = "holds its own gate" if self_gated else f"carries gate v{template.version}"
    return Report(label, "ok", [how])


def _group(registry: Registry) -> list[tuple[str, Path, str | None]]:
    """Registry keys deduplicated by resolved root: `(label, root, mirror owner or None)`."""
    groups: dict[str, list[str]] = {}
    paths: dict[str, Path] = {}
    for key, path in registry.repos.items():
        resolved = os.path.realpath(path)
        groups.setdefault(resolved, []).append(key)
        paths[resolved] = path
    out = []
    for resolved, keys in groups.items():
        mirrored = [k for k in keys if k in registry.mirrors]
        owner = registry.mirrors[mirrored[0]] if mirrored and len(mirrored) == len(keys) else None
        out.append((", ".join(keys), paths[resolved], owner))
    return out


def check_fleet(registry: Registry, template: Template, tracked_fn, out) -> int:
    """The default call: print one block per repo, return 1 on any miss."""
    reports: list[Report] = []
    for label, root, owner in _group(registry):
        if not root.is_dir():
            reports.append(Report(label, "absent", [f"{root} is not checked out on this box; adopt where it lives"]))
        elif owner is not None:
            reports.append(Report(label, "mirror", [f"published mirror; carried by its source ({owner})"]))
        else:
            reports.append(grade_repo(label, root, template, tracked_fn))
    for r in reports:
        print(f"[{r.status.upper()}] {r.label}", file=out)
        for line in r.lines:
            print(f"  {line}", file=out)
    counts = {s: sum(r.status == s for r in reports) for s in ("ok", "miss", "absent", "mirror")}
    print(
        f"fleet: {counts['ok']} ok, {counts['miss']} miss, {counts['absent']} absent, {counts['mirror']} mirror",
        file=out,
    )
    return 1 if counts["miss"] else 0


def _git_root(start: Path) -> Path:
    for candidate in (start, *start.resolve().parents):
        if (candidate / ".git").exists():
            return candidate
    raise CliError(f"no git checkout at or above {start}")


def adopt(target: str, registry_fn: Callable[[], Registry], template: Template, tracked_fn, out) -> int:
    """Install or refresh the gate in one repo. Refusals write nothing."""
    if target == ".":
        root, label, owner = _git_root(Path.cwd()), ".", None
    else:
        registry = registry_fn()
        key = target.replace("-", "_")
        if key not in registry.repos:
            raise CliError(f"{target!r} is not a registered repos key ({', '.join(sorted(registry.repos))})")
        root, label, owner = registry.repos[key], key, registry.mirrors.get(key)
        if not root.is_dir():
            raise CliError(f"{key} is not checked out on this box ({root})")
    if owner is not None:
        print(f"{label}: published mirror; carried by its source ({owner}); nothing to adopt", file=out)
        return 0
    tracked = tracked_fn(root)
    if tracked is None:
        raise CliError(f"cannot list tracked files in {root}; not a git checkout")
    if SELF_GATE in tracked:
        print(f"{label}: holds its own gate ({SELF_GATE}); nothing to adopt", file=out)
        return 0
    test_path = resolve_test_path(root, tracked)
    dest_rel = _gate_rel(test_path.folder)
    older = _older_ports(tracked, dest_rel)
    if older:
        raise CliError(
            f"older port {', '.join(older)} collides with {dest_rel} by basename (two same-named test "
            f"modules collide in pytest collection); rename it, keep any rule the standard lacks, then re-run"
        )
    folder = root / (f"{test_path.folder}/guards" if test_path.folder else "guards")
    written: list[str] = []
    for name, data in template.files.items():
        target_file = folder / name
        if target_file.is_file() and target_file.read_bytes() == data:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        target_file.write_bytes(data)
        written.append(target_file.relative_to(root).as_posix())
    if written:
        print(f"{label}: wrote {', '.join(written)}; stage them (this tool never stages)", file=out)
    else:
        print(f"{label}: gate v{template.version} already current at {dest_rel}; wrote nothing", file=out)
    if not test_path.pytest:
        print(
            f"{label}: fast_test_cmd {test_path.runner!r} is not pytest; add {dest_rel} to what that runner collects",
            file=out,
        )
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    template_dir: Path | None = None,
    registry_fn: Callable[[], Registry] = read_registry,
    tracked_fn: Callable[[Path], tuple[str, ...] | None] = _git_tracked,
    out=None,
) -> int:
    """CLI entry. Returns the exit code: 0 clean or adopted, 1 on a miss or a refusal."""
    out = out or sys.stdout
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--adopt", metavar="TARGET", help="a repos key, or . for the repo containing the cwd")
    args = parser.parse_args(argv)
    try:
        template = load_template(template_dir or TEMPLATE_DIR)
        if args.adopt:
            return adopt(args.adopt, registry_fn, template, tracked_fn, out)
        return check_fleet(registry_fn(), template, tracked_fn, out)
    except CliError as exc:
        print(f"fleet_abs_path_lint: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
