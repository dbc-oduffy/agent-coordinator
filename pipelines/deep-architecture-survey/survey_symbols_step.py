"""EM-side symbols step for the deep architecture survey.

Preflights ``symbol_extract``, runs ``cartography.symbols`` over the survey's deduped file list,
reads the artifact whole, and writes a receipt (``symbols-receipt.schema.json``) under
``state/scratch/deep-architecture-survey/<run-id>/``. Exit codes: 0 ok, 2 usage/input error,
3 symbol_extract missing, 4 artifact pre-exists, 5 any other halt (receipt carries the label).
A preflight halt writes ``symbols-preflight-receipt.json`` so it cannot replace inventory evidence.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import ModuleType

SUBCHUNK_SIZE = 10
EXIT_CODES = {
    "symbol-extract-missing": 3,
    "symbols-artifact-preexists": 4,
}
OTHER_HALT_EXIT = 5


def _no_console() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _select_step_module() -> ModuleType:
    """The sibling selector, loaded by path so the step dir never joins sys.path; it owns the run-dir resolver."""
    import importlib.util
    path = Path(__file__).resolve().with_name("survey_select_step.py")
    spec = importlib.util.spec_from_file_location("_survey_select_step", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"survey_select_step.py not loadable: {path}")
    mod = importlib.util.module_from_spec(spec)
    # external-constraint: dataclasses looks its module up in sys.modules while the body runs.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


run_dir = _select_step_module().run_dir


def _scratch_root_module() -> ModuleType:
    """The hook-side scratch resolver, loaded by path so hooks/scripts never joins sys.path."""
    import importlib.util
    path = Path(__file__).resolve().parents[2] / "hooks" / "scripts" / "_scratch_root.py"
    spec = importlib.util.spec_from_file_location("_survey_scratch_root", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"_scratch_root.py not loadable: {path}")
    mod = importlib.util.module_from_spec(spec)
    # external-constraint: dataclasses looks its module up in sys.modules while the body runs.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def extractor_python() -> str:
    """The interpreter install provisions with symbol_extract, whichever Python runs this step:
    COORDINATOR_PYTHON, else the registered coordinator.python, else this one."""
    return (os.environ.get("COORDINATOR_PYTHON")
            or _scratch_root_module().registry_value("coordinator.python")
            or sys.executable)


def _install_line() -> str:
    return f'"{extractor_python()}" -m pip install ".[tree-sitter]"'


def _engine_run(engine_root: Path) -> dict:
    """subprocess options that import the engine from `engine_root` alone."""
    # trap: `python -m` and `-c` put the working directory first, ahead of PYTHONPATH, so a run from an
    # engine source checkout would import that checkout instead of the published engine.
    return {"env": _env(engine_root), "cwd": engine_root}


def _env(engine_root: Path) -> dict:
    env = dict(os.environ)
    prior = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(engine_root) + (os.pathsep + prior if prior else "")
    env["PYTHONIOENCODING"] = "utf-8"
    # trap: a warm engine answers from its own interpreter, not the one the preflight checked.
    env["COORDINATOR_WARM"] = "0"
    return env


def _blank_receipt(artifact: Path, chunk_table: Path, requested: int = 0) -> dict:
    return {
        "ok": False,
        "halt": None,
        "artifact_path": str(artifact),
        "chunk_table_path": str(chunk_table),
        "total_files": 0,
        "requested_files": requested,
        "unavailable_count": 0,
        "unsupported_count": 0,
        "unavailable_sample": [],
        "unsupported_extensions": [],
        "coverage_note": None,
    }


def _receipt_path(run_directory: Path, preflight_only: bool) -> Path:
    return run_directory / ("symbols-preflight-receipt.json" if preflight_only else "symbols-receipt.json")


def preflight(engine_root: Path) -> subprocess.CompletedProcess:
    """Probe the interpreter and PYTHONPATH the cartography invoke will import from."""
    cmd = [extractor_python(), "-c", "import symbol_extract"]
    try:
        return subprocess.run(
            cmd,
            **_engine_run(engine_root),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_no_console(),
        )
    except OSError as exc:
        return subprocess.CompletedProcess(cmd, 1, "", f"{cmd[0]} does not start: {exc}\n")


def _cartography_command(params: Path) -> list[str]:
    return [extractor_python(), "-m", "coordinator_core.invoke", "cartography.symbols",
            "--params-file", str(params), "--bare"]


def _project_commit(repo_root: Path, commit: str, files: list[str], scratch: Path) -> Path:
    if not re.fullmatch(r"[a-fA-F0-9]{40}|[a-fA-F0-9]{64}", commit):
        raise ValueError("--source-commit requires a full Git commit hash")
    for name in files:
        rel = PurePosixPath(name)
        if (not rel.parts or rel.as_posix() != name or rel.is_absolute() or ".." in rel.parts
                or "\\" in name or ":" in name or (os.name == "nt" and PureWindowsPath(name).is_reserved())):
            raise ValueError(f"invalid repository-relative census path: {name!r}")
    if os.name == "nt" and len({name.casefold() for name in files}) != len(files):
        raise ValueError("census paths collide on Windows")
    git = ["git", "-C", str(repo_root)]
    tree = subprocess.run([*git, "ls-tree", "-rz", f"{commit}^{{commit}}"], capture_output=True,
                          creationflags=_no_console())
    if tree.returncode:
        raise ValueError(tree.stderr.decode("utf-8", "replace").strip() or f"git ls-tree exited {tree.returncode}")
    objects = {}
    for row in tree.stdout.rstrip(b"\x00").split(b"\x00"):
        if row:
            metadata, name = row.split(b"\t", 1)
            mode, kind, oid = metadata.split()
            if kind == b"blob" and mode in (b"100644", b"100755"):
                objects[name] = oid
    names = [name.encode("utf-8") for name in files]
    missing = [name for name in names if name not in objects]
    if missing:
        examples = b", ".join(missing[:5]).decode("utf-8")
        raise ValueError(f"{len(missing)} regular census file(s) missing from {commit}: {examples}")
    root = scratch / "source"
    root.mkdir()
    request = scratch / "objects.txt"
    request.write_bytes(b"".join(objects[name] + b"\n" for name in names))
    with request.open("rb") as stdin, subprocess.Popen(
        [*git, "cat-file", "--batch"], stdin=stdin, stdout=subprocess.PIPE, creationflags=_no_console()
    ) as proc:
        assert proc.stdout is not None
        for name, encoded in zip(files, names, strict=True):
            header = proc.stdout.readline().split()
            if len(header) != 3 or header[:2] != [objects[encoded], b"blob"]:
                raise ValueError(f"could not read committed blob for {name}")
            size = int(header[2])
            blob = proc.stdout.read(size)
            if len(blob) != size or proc.stdout.read(1) != b"\n":
                raise ValueError(f"truncated committed blob for {name}")
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(blob)
        if proc.wait():
            raise ValueError(f"git cat-file exited {proc.returncode}")
    return root


def _probe_extraction(repo_root: Path, engine_root: Path, run_id: str) -> str | None:
    with _scratch_root_module().scratch_run(repo_root, "survey-symbols-preflight", run_id) as tmp:
        fixture = "preflight.ts"
        (tmp / fixture).write_text("export function survey_preflight(): number { return 1; }\n",
                                   encoding="utf-8")
        params = tmp / "params.json"
        params.write_text(json.dumps({"target_root": str(tmp), "files": [fixture]}), encoding="utf-8")
        proc = subprocess.run(_cartography_command(params), **_engine_run(engine_root),
                              capture_output=True, encoding="utf-8", errors="replace",
                              creationflags=_no_console())
    if proc.returncode:
        return (proc.stderr.strip() or proc.stdout.strip() or f"cartography.symbols exited {proc.returncode}")[-1000:]
    try:
        files = json.loads(proc.stdout)["files"]
        [entry] = files
        if any(fn.get("name") == "survey_preflight" for fn in entry.get("functions", [])):
            return None
        return entry.get("detail") or "cartography.symbols did not return the TypeScript probe function"
    except (AttributeError, KeyError, TypeError, ValueError):
        return "cartography.symbols returned an invalid probe result"


def _buckets_from_gate(path: Path) -> list:
    data = json.loads(path.read_text(encoding="utf-8"))
    table = data.get("chunk_table", data) if isinstance(data, dict) else data
    if isinstance(table, dict):
        table = table.get("censusShapedResults")
    if not isinstance(table, list):
        raise ValueError(f"{path}: no chunk_table.censusShapedResults list")
    return table


def _buckets_from_census_dir(census_dir: Path) -> list:
    buckets = []
    for p in sorted(census_dir.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "files" in data:
            data.setdefault("bucket_id", p.stem)
            buckets.append(data)
    if not buckets:
        raise ValueError(f"{census_dir}: no per-bucket census JSON found")
    return buckets


def build_chunk_table(buckets: list) -> list:
    """Sub-chunks of SUBCHUNK_SIZE files per bucket, mirroring the workflow's chunk shape."""
    chunks = []
    for bucket in buckets:
        files = [f["path"] if isinstance(f, dict) else f for f in bucket.get("files", [])]
        oversized = {
            f["path"] for f in bucket.get("files", []) if isinstance(f, dict) and f.get("oversized")
        }
        if not files:
            continue
        count = -(-len(files) // SUBCHUNK_SIZE)
        for i in range(count):
            piece = files[i * SUBCHUNK_SIZE:(i + 1) * SUBCHUNK_SIZE]
            chunks.append({
                "systemName": bucket.get("owner") or bucket.get("bucket_id") or bucket.get("systemName"),
                "subChunkLabel": chr(65 + i) if count > 1 else "—",
                "files": piece,
                "oversizedFiles": [p for p in piece if p in oversized],
            })
    return chunks


def dedupe_files(chunk_table: list) -> list:
    seen, out = set(), []
    for chunk in chunk_table:
        for f in chunk["files"]:
            if f not in seen:
                seen.add(f)
                out.append(f)
    return out


def summarize_artifact(artifact: Path) -> dict:
    data = json.loads(artifact.read_text(encoding="utf-8"))
    files = data.get("files") or []
    unavailable = [f for f in files if f.get("unavailable") is True]
    unsupported = [f for f in files if f.get("unsupported") is True]
    ext = collections.Counter(os.path.splitext(f.get("path") or "")[1].lower() for f in unsupported)
    return {
        "total_files": len(files),
        "unavailable_count": len(unavailable),
        "unsupported_count": len(unsupported),
        "unavailable_sample": [
            {"path": f.get("path") or "", "reason": f.get("detail") or ""} for f in unavailable[:50]
        ],
        "unsupported_extensions": [
            {"ext": e or "(none)", "count": n} for e, n in ext.most_common()
        ],
        "coverage_note": data.get("coverage_note") or None,
    }


def run_step(args: argparse.Namespace) -> tuple[int, dict, str]:
    """Returns (exit_code, receipt, stderr_text). Writes the receipt file."""
    repo_root = Path(args.repo_root).resolve()
    engine_root = Path(args.engine_root).resolve()
    sdir = run_dir(repo_root, args.run_id)
    artifact = sdir / f"cartography-symbols-{args.run_id}.json"
    chunk_path = sdir / "chunk-table.json"
    receipt_path = _receipt_path(sdir, args.preflight_only)
    receipt = _blank_receipt(artifact, chunk_path)
    stderr = ""

    def finish(halt: str | None, code: int) -> tuple[int, dict, str]:
        receipt["halt"] = halt
        receipt["ok"] = halt is None
        sdir.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return code, receipt, stderr

    probe = preflight(engine_root)
    if probe.returncode != 0:
        stderr = (
            f"symbol_extract is not importable in {extractor_python()}, the coordinator's interpreter.\n"
            "The engine install provides it; by hand, from project-rag's packaging/symbol-extract:\n"
            f"  {_install_line()}\n{probe.stderr}"
        )
        return finish("symbol-extract-missing", EXIT_CODES["symbol-extract-missing"])
    if args.preflight_only:
        detail = _probe_extraction(repo_root, engine_root, args.run_id)
        if detail:
            stderr = (f"symbol_extract imports in {extractor_python()}, but cartography.symbols "
                      f"failed the TypeScript probe: {detail}\n"
                      f"Verify Symbol Extract in the interpreter serving cartography.symbols: {_install_line()}\n")
            return finish("symbols-extractor-unavailable", OTHER_HALT_EXIT)
        return 0, receipt, ""

    if artifact.exists():
        stderr = (f"pre-existing symbols artifact, not deleted or read: {artifact}\n"
                  "a failed earlier attempt of this run leaves one: remove it, or use a new --run-id, then re-run\n")
        return finish("symbols-artifact-preexists", EXIT_CODES["symbols-artifact-preexists"])

    try:
        if args.consume_gate_output:
            buckets = _buckets_from_gate(Path(args.consume_gate_output))
        else:
            buckets = _buckets_from_census_dir(Path(args.census_dir))
    except (OSError, ValueError) as exc:
        return 2, receipt, f"chunk table input error: {exc}\n"

    chunk_table = build_chunk_table(buckets)
    files = dedupe_files(chunk_table)
    receipt["requested_files"] = len(files)
    sdir.mkdir(parents=True, exist_ok=True)
    chunk_path.write_text(json.dumps(chunk_table, indent=2), encoding="utf-8")
    if not files:
        return 2, receipt, "empty chunk table: no files to extract symbols for\n"

    with _scratch_root_module().scratch_run(repo_root, "survey-symbols", args.run_id) as tmp:
        target_root = repo_root
        if args.source_commit:
            try:
                target_root = _project_commit(repo_root, args.source_commit, files, tmp)
            except (OSError, ValueError) as exc:
                stderr = f"symbol source projection error: {exc}\n"
                return finish("symbols-producer-failed", OTHER_HALT_EXIT)
            receipt["source_commit"] = args.source_commit.lower()
        params = tmp / f"cartography-symbols-params-{args.run_id}.json"
        params.write_text(json.dumps({"target_root": str(target_root), "files": files}), encoding="utf-8")
        with artifact.open("wb") as out:
            proc = subprocess.run(
                _cartography_command(params),
                **_engine_run(engine_root),
                stdout=out,
                stderr=subprocess.PIPE,
                creationflags=_no_console(),
            )
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", "replace")
        return finish("symbols-producer-failed", OTHER_HALT_EXIT)

    try:
        receipt.update(summarize_artifact(artifact))
    except (OSError, ValueError) as exc:
        stderr = f"artifact unreadable: {exc}\n"
        return finish("symbols-producer-failed", OTHER_HALT_EXIT)

    if receipt["total_files"] != len(files):
        stderr = (f"artifact carries {receipt['total_files']} file entries, "
                  f"requested {len(files)}: truncation fault\n")
        return finish("symbols-coverage-truncated", OTHER_HALT_EXIT)
    if receipt["unavailable_count"] > 0:
        stderr = (f"{receipt['unavailable_count']} file(s) unattemptable: extractor unavailable; "
                  f"install: {_install_line()}\n")
        return finish("symbols-extractor-unavailable", OTHER_HALT_EXIT)
    return finish(None, 0)


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo-root", required=True)
    ap.add_argument("--engine-root", required=True)
    ap.add_argument("--run-id", required=True)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--consume-gate-output")
    src.add_argument("--census-dir")
    ap.add_argument("--preflight-only", action="store_true")
    ap.add_argument("--source-commit", help="Extract committed census bytes without reading the worktree")
    args = ap.parse_args(argv)
    if args.preflight_only and args.source_commit:
        ap.error("--source-commit requires an inventory input")
    if not args.preflight_only and not (args.consume_gate_output or args.census_dir):
        ap.error("one of --consume-gate-output or --census-dir is required")
    code, receipt, err = run_step(args)
    if err:
        sys.stderr.write(err)
    if not args.preflight_only or code != 0:
        print(_receipt_path(run_dir(Path(args.repo_root), args.run_id), args.preflight_only))
    return code


if __name__ == "__main__":
    sys.exit(main())
