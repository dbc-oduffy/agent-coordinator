"""Name each Python or TypeScript function that is new or changed versus a git base and lacks declarations.

`scan` parses only the working-tree file and its blob at the base ref, never the corpus. A
function is "new" when its qualname is absent from the base blob, "changed" when its source
segment differs from every base occurrence of that qualname; an unchanged legacy function is
never named. `find_undeclared` and the default `scan` check the return only (the PostToolUse hook
contract); `params=True` (the CLI default) also names each unannotated parameter, and
`forbid_any=True` (`--forbid-any`) counts a bare `Any` annotation as a gap. `.ts`/`.tsx` sources
are checked with tree-sitter-typescript, skipped with a stderr note when it is not installed.
`--all` is the sweep over every tracked non-test source, kind "legacy". `run_ty` runs `ty check`
when ty resolves on PATH and reports a typed skip otherwise.

`--ratchet` checks the files that differ from the commit recorded in BASELINE_REL and names each
gapped function whose digest that baseline does not hold; `--ratchet --shrink` removes entries the
scanned files no longer hold, and `--init-baseline` writes the first baseline. The baseline never
grows. Exit codes: 0 clean, 1 findings or a grown baseline, 2 could-not-check.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional, Sequence, TypedDict

SKIP_DIRS = frozenset({"__pycache__", "node_modules", ".venv", "venv", ".git", "tests", "test"})
TS_SUFFIXES = (".ts", ".tsx")
SOURCE_GLOBS = ("*.py", "*.ts", "*.tsx")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ARGV_BUDGET = 24_000  # under Windows' 32,767-char command line, with headroom for quoting
_FuncNode = (ast.FunctionDef, ast.AsyncFunctionDef)
FuncDef = ast.FunctionDef | ast.AsyncFunctionDef


class Finding(TypedDict):
    path: str
    line: int
    qualname: str
    kind: str  # "new" | "changed" | "legacy" (--all sweep only)
    gaps: list[str]  # undeclared parameter names, "return" last; "*args"/"**kw" keep their stars


@dataclass
class TyResult:
    ran: bool
    skipped_reason: Optional[str] = None
    returncode: Optional[int] = None
    output: str = ""
    elapsed_ms: Optional[int] = None


def _is_test_file(path: Path) -> bool:
    name = path.name
    return name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py")


def _is_ts_test_file(path: Path) -> bool:
    name = path.name
    return name.endswith((".d.ts", ".d.tsx")) or any(
        name.endswith(f".{kind}{ext}") for kind in ("test", "spec") for ext in TS_SUFFIXES
    )


def _is_scannable(rel: Path) -> bool:
    """A non-test .py/.ts/.tsx outside the skipped trees (the .py rule is the return-annotation ratchet's)."""
    if SKIP_DIRS & set(rel.parts[:-1]):
        return False
    if rel.suffix == ".py":
        return not _is_test_file(rel)
    return rel.suffix in TS_SUFFIXES and not _is_ts_test_file(rel)


def _is_any(annotation: Optional[ast.expr]) -> bool:
    """True for a bare `Any` / `typing.Any` annotation (not `Optional[Any]`)."""
    if isinstance(annotation, ast.Name):
        return annotation.id == "Any"
    if isinstance(annotation, ast.Attribute):
        return annotation.attr == "Any"
    return False


def _decorator_names(node: FuncDef) -> set[str]:
    names: set[str] = set()
    for dec in node.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, ast.Attribute):
            names.add(target.attr)
    return names


def _python_function_gaps(
    node: FuncDef, in_class: bool, params: bool = True, forbid_any: bool = False
) -> list[str]:
    """Undeclared parameter names then "return"; `self`/`cls` are exempt only directly in a class body.

    `params=False` checks the return alone. `forbid_any` counts a bare `Any` as undeclared.
    """

    def bad(annotation: Optional[ast.expr]) -> bool:
        return annotation is None or (forbid_any and _is_any(annotation))

    gaps: list[str] = []
    if params:
        args = node.args
        skip_first = in_class and "staticmethod" not in _decorator_names(node)
        for index, arg in enumerate([*args.posonlyargs, *args.args]):
            if index == 0 and skip_first:
                continue
            if bad(arg.annotation):
                gaps.append(arg.arg)
        gaps.extend(a.arg for a in args.kwonlyargs if bad(a.annotation))
        if args.vararg is not None and bad(args.vararg.annotation):
            gaps.append("*" + args.vararg.arg)
        if args.kwarg is not None and bad(args.kwarg.annotation):
            gaps.append("**" + args.kwarg.arg)
    if bad(node.returns):
        gaps.append("return")
    return gaps


def _functions(source: str) -> list[tuple[str, FuncDef, str, bool]]:
    """(qualname, node, source segment, directly-in-class) for every def, nested and methods included."""
    source = source.replace("\r\n", "\n")  # autocrlf makes the blob and the working file differ by EOL
    tree = ast.parse(source)
    out: list[tuple[str, FuncDef, str, bool]] = []

    def walk(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, _FuncNode):
                qual = prefix + child.name
                out.append((qual, child, ast.get_source_segment(source, child) or "", in_class))
                walk(child, qual + ".<locals>.", False)
            elif isinstance(child, ast.ClassDef):
                walk(child, prefix + child.name + ".", True)
            else:
                walk(child, prefix, in_class)

    walk(tree, "", False)
    return out


_TS_FUNCTION_NODES = frozenset(
    {
        "function_declaration",
        "generator_function_declaration",
        "function_expression",
        "generator_function",
        "arrow_function",
        "method_definition",
    }
)


class TypeScriptUnavailable(Exception):
    """tree-sitter or tree-sitter-typescript is not importable."""


def _ts_parser(tsx: bool) -> Any:
    try:
        import tree_sitter
        import tree_sitter_typescript
    except ImportError as exc:
        raise TypeScriptUnavailable(str(exc)) from exc
    language = tree_sitter_typescript.language_tsx() if tsx else tree_sitter_typescript.language_typescript()
    return tree_sitter.Parser(tree_sitter.Language(language))


def _ts_text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


def _ts_name(node: Any, source: bytes) -> str:
    name = node.child_by_field_name("name")
    if name is not None:
        return _ts_text(name, source)
    parent = node.parent
    if parent is not None and parent.type == "variable_declarator":
        pname = parent.child_by_field_name("name")
        if pname is not None:
            return _ts_text(pname, source)
    return "<anonymous>"


def _ts_return_exempt(node: Any, source: bytes) -> bool:
    """Constructors and setters carry no return type in TypeScript."""
    if node.type != "method_definition":
        return False
    name = node.child_by_field_name("name")
    if name is not None and source[name.start_byte : name.end_byte] == b"constructor":
        return True
    return any(c.type == "set" for c in node.children)


def _ts_function_gaps(node: Any, source: bytes, params: bool = True) -> list[str]:
    gaps: list[str] = []
    if params:
        single = node.child_by_field_name("parameter")
        if single is not None:
            gaps.append(_ts_text(single, source))
        plist = node.child_by_field_name("parameters")
        if plist is not None:
            for param in plist.named_children:
                if param.type not in ("required_parameter", "optional_parameter"):
                    continue
                pattern = param.child_by_field_name("pattern")
                text = _ts_text(pattern, source) if pattern is not None else "?"
                if text != "this" and param.child_by_field_name("type") is None:
                    gaps.append(text)
    if node.child_by_field_name("return_type") is None and not _ts_return_exempt(node, source):
        gaps.append("return")
    return gaps


def check_typescript_source(source: bytes, rel_path: str, params: bool = True) -> list[tuple[str, int, str, list[str]]]:
    """(name, line, source segment, gaps) for every function, method and arrow function in `source`.

    Raises TypeScriptUnavailable when the parser is not installed.
    """
    tree = _ts_parser(rel_path.endswith(".tsx")).parse(source)
    out: list[tuple[str, int, str, list[str]]] = []
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in _TS_FUNCTION_NODES:
            gaps = _ts_function_gaps(node, source, params)
            out.append((_ts_name(node, source), node.start_point[0] + 1, _ts_text(node, source), gaps))
        stack.extend(reversed(node.children))
    out.sort(key=lambda t: t[1])
    return out


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        creationflags=_NO_WINDOW,
    )


_Unit = tuple[str, int, str, list[str]]  # (qualname, line, source segment, gaps)


def _units(data: bytes, suffix: str, params: bool, forbid_any: bool) -> list[_Unit]:
    """Every function of a .py/.ts/.tsx source with its gaps (empty when fully declared)."""
    if suffix == ".py":
        return [
            (qual, node.lineno, seg, _python_function_gaps(node, in_class, params, forbid_any))
            for qual, node, seg, in_class in _functions(data.decode("utf-8"))
        ]
    return check_typescript_source(data, "x" + suffix, params)


def _base_segments(
    repo_root: Path, rel_posix: str, base: str, params: bool = False, forbid_any: bool = False
) -> Optional[dict[str, list[str]]]:
    """Qualname -> source segments at `base`; None when the file is absent or unparsable there."""
    proc = _git(repo_root, "show", f"{base}:{rel_posix}")
    if proc.returncode != 0:
        return None
    try:
        units = _units(proc.stdout, Path(rel_posix).suffix, params, forbid_any)
    except (SyntaxError, ValueError, TypeScriptUnavailable):
        return None
    segs: dict[str, list[str]] = {}
    for qual, _line, seg, _gaps in units:
        segs.setdefault(qual, []).append(seg)
    return segs


def _relative(repo_root: Path, path: Path) -> Path:
    p = path if path.is_absolute() else repo_root / path
    return p.resolve().relative_to(repo_root.resolve())


def scan(
    repo_root: Path,
    paths: Sequence[Path],
    base: Optional[str] = "HEAD",
    params: bool = False,
    forbid_any: bool = False,
) -> tuple[list[Finding], list[str]]:
    """(findings, errors); `base=None` flags every gapped function as kind "legacy".

    A missing TypeScript parser skips `.ts`/`.tsx` files with one stderr note, never an error.
    """
    findings: list[Finding] = []
    errors: list[str] = []
    ts_skipped = False
    for path in paths:
        try:
            rel = _relative(repo_root, Path(path))
        except ValueError:
            errors.append(f"{path}: outside repo root {repo_root}")
            continue
        if not _is_scannable(rel):
            continue
        rel_posix = rel.as_posix()
        try:
            units = _units((repo_root / rel).read_bytes(), rel.suffix, params, forbid_any)
        except TypeScriptUnavailable:
            ts_skipped = True
            continue
        except (OSError, SyntaxError, ValueError) as exc:
            errors.append(f"{rel_posix}: cannot parse working tree ({type(exc).__name__}: {exc})")
            continue
        old = _base_segments(repo_root, rel_posix, base, params, forbid_any) if base is not None else None
        for qual, line, seg, gaps in units:
            if not gaps:
                continue
            if base is None:
                kind = "legacy"
            elif old is None or qual not in old:
                kind = "new"
            elif seg not in old[qual]:
                kind = "changed"
            else:
                continue
            findings.append(
                Finding(path=rel_posix, line=line, qualname=qual, kind=kind, gaps=gaps)
            )
    if ts_skipped:
        print("declaration_gate: typescript skipped (tree_sitter_typescript not installed)", file=sys.stderr)
    findings.sort(key=lambda f: (f["path"], f["line"]))
    return findings, errors


def find_undeclared(repo_root: Path, paths: Sequence[Path], base: str = "HEAD") -> list[Finding]:
    """Functions in `paths` new or changed versus `base` that declare no return (`->`).

    Return only, the PostToolUse hook contract; `scan(params=True)` adds parameters. Test files and
    unparsable files yield nothing; `scan` reports the unparsable ones.
    """
    return scan(repo_root, paths, base)[0]


def run_ty(
    paths: Sequence[Path], timeout_s: float = 30.0, extra_search_paths: Sequence[Path] = ()
) -> TyResult:
    """`ty check` over `paths`; a typed skip when ty is not on PATH, never an exception.

    Each `extra_search_paths` entry becomes `--extra-search-path`: ty does not follow an editable
    install's .pth, so its source root must be named.
    """
    exe = shutil.which("ty")
    if exe is None:
        return TyResult(ran=False, skipped_reason="ty not on PATH")
    start = time.monotonic()
    search = [arg for p in extra_search_paths for arg in ("--extra-search-path", str(p))]
    head = [exe, "check", "--output-format", "concise", *search]
    # Trap: an `--all` sweep overflows Windows' 32,767-char command line (WinError 206), so the
    # paths go in batches under _ARGV_BUDGET; one batch's failure is the whole run's skip.
    batches: list[list[str]] = [[]]
    used = sum(len(a) + 3 for a in head)
    for p in map(str, paths):
        if batches[-1] and used + len(p) + 3 > _ARGV_BUDGET:
            batches.append([])
            used = sum(len(a) + 3 for a in head)
        batches[-1].append(p)
        used += len(p) + 3
    returncode, outputs = 0, []
    for batch in batches:
        try:
            proc = subprocess.run(
                [*head, *batch], capture_output=True, text=True, timeout=timeout_s, creationflags=_NO_WINDOW
            )
        except subprocess.TimeoutExpired:
            return TyResult(ran=False, skipped_reason=f"ty timed out after {timeout_s}s")
        except OSError as exc:
            return TyResult(ran=False, skipped_reason=f"ty failed to start: {exc}")
        returncode = max(returncode, proc.returncode)
        outputs.append((proc.stdout + proc.stderr).strip())
    return TyResult(
        ran=True,
        returncode=returncode,
        output="\n".join(o for o in outputs if o),
        elapsed_ms=int((time.monotonic() - start) * 1000),
    )


def _repo_root(cwd: Path) -> Optional[Path]:
    proc = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
        capture_output=True,
        creationflags=_NO_WINDOW,
    )
    if proc.returncode != 0:
        return None
    return Path(proc.stdout.decode("utf-8").strip())


def _lines(proc: subprocess.CompletedProcess) -> list[str]:
    return [ln for ln in proc.stdout.decode("utf-8", "replace").splitlines() if ln]


def _changed_paths(repo_root: Path) -> list[Path]:
    tracked = _lines(_git(repo_root, "diff", "--name-only", "HEAD"))
    untracked = _lines(_git(repo_root, "ls-files", "--others", "--exclude-standard"))
    paths = [repo_root / p for p in dict.fromkeys(tracked + untracked) if p.endswith((".py", *TS_SUFFIXES))]
    return [p for p in paths if p.is_file()]  # a deleted file is not a could-not-check


def _all_paths(repo_root: Path) -> list[Path]:
    return [repo_root / p for p in _lines(_git(repo_root, "ls-files", *SOURCE_GLOBS))]


def _render(f: Finding) -> str:
    gaps = f.get("gaps") or ["return"]
    head = f"{f['path']}:{f['line']} {f['qualname']} ({f['kind']}): "
    if gaps == ["return"]:
        return head + "declare the return (`-> T`, `-> None` included)"
    return head + "declare " + ", ".join(gaps)


STDOUT_CAP = 8192
_FULL_OUTPUT_DIR = Path(".coordinator-local") / "declaration-gate"


def _emit_capped(text: str, repo_root: Path) -> None:
    """Print `text`; past `STDOUT_CAP` chars print the cap-sized head and write the whole
    output to a durable file under the repo's `.coordinator-local/declaration-gate/`, naming
    that path in the final line. A failed write still prints the capped head and says so."""
    if not text:
        return
    if len(text) <= STDOUT_CAP:
        print(text)
        return
    full_output_path = repo_root / _FULL_OUTPUT_DIR / f"full-output-{time.strftime('%Y%m%dT%H%M%S')}-{time.time_ns()}.txt"
    try:
        full_output_path.parent.mkdir(parents=True, exist_ok=True)
        full_output_path.write_text(text + "\n", encoding="utf-8")
        pointer = f"[output truncated at {STDOUT_CAP} chars of {len(text)}; full output: {full_output_path}]"
    except OSError as exc:
        pointer = f"[output truncated at {STDOUT_CAP} chars of {len(text)}; full output not saved: {exc}]"
    print(text[:STDOUT_CAP])
    print(pointer)


def _emit_json_capped(payload: dict[str, Any], repo_root: Path) -> None:
    """Print `payload` as one JSON line; past `STDOUT_CAP` chars print a valid truncation envelope
    naming the file under `.coordinator-local/declaration-gate/` that holds the whole JSON."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from doc_bookkeeping_contract import cap_json_text

    print(cap_json_text(payload, STDOUT_CAP, repo_root / _FULL_OUTPUT_DIR, "full-output"))


BASELINE_REL = "state/baselines/declaration-gate.json"
BASELINE_SCHEMA = 1


class BaselineError(Exception):
    """The ratchet cannot reach a verdict: baseline or git state is unusable."""


def digest(qualname: str, segment: str) -> str:
    """Path-free identity of one function: 16 hex chars over qualname, NUL, LF-normalised source."""
    data = f"{qualname}\0{segment}".replace("\r\n", "\n")
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]


def _git_z(repo_root: Path, *args: str) -> list[str]:
    proc = _git(repo_root, *args)
    if proc.returncode != 0:
        raise BaselineError(f"git {args[0]} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return [p for p in proc.stdout.decode("utf-8", "surrogateescape").split("\0") if p]


def _source_file(repo_root: Path, rel: str) -> bool:
    path = repo_root / rel
    return _is_scannable(Path(rel)) and path.is_file() and not path.is_symlink()


def _untracked(repo_root: Path) -> list[str]:
    return _git_z(repo_root, "ls-files", "-z", "--others", "--exclude-standard")


def _resolve_commit(repo_root: Path, ref: str) -> Optional[str]:
    proc = _git(repo_root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    return proc.stdout.decode("ascii").strip() if proc.returncode == 0 else None


def _changed_since(repo_root: Path, commit: str) -> dict[str, Optional[str]]:
    """Scannable path -> rename source (None when not renamed) for everything differing from `commit`."""
    fields = iter(_git_z(repo_root, "diff", "--name-status", "-z", "-M", "--no-ext-diff", commit, "--"))
    scope: dict[str, Optional[str]] = {}
    for status in fields:
        source: Optional[str] = None
        path = next(fields)
        if status[0] in "RC":
            source, path = path, next(fields)
        scope[path] = source
    scope.update({path: None for path in _untracked(repo_root)})
    return {path: source for path, source in scope.items() if _source_file(repo_root, path)}


def _every_source(repo_root: Path) -> list[str]:
    tracked = _git_z(repo_root, "ls-files", "-z")
    return [p for p in dict.fromkeys(tracked + _untracked(repo_root)) if _source_file(repo_root, p)]


def _parse_baseline(data: bytes, label: str) -> dict[str, Any]:
    try:
        doc = json.loads(data.decode("utf-8"))
        files = doc["files"]
        ok = (
            doc["schema"] == BASELINE_SCHEMA
            and isinstance(doc["commit"], str)
            and all(isinstance(v, list) and all(isinstance(d, str) for d in v) for v in files.values())
        )
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise BaselineError(f"{label} is malformed ({type(exc).__name__}); see --init-baseline") from exc
    if not ok:
        raise BaselineError(f"{label} is malformed; see --init-baseline")
    return doc


def _load_baseline(repo_root: Path) -> dict[str, Any]:
    try:
        data = (repo_root / BASELINE_REL).read_bytes()
    except OSError as exc:
        raise BaselineError(f"no readable {BASELINE_REL}; create it with --init-baseline") from exc
    return _parse_baseline(data, BASELINE_REL)


def _write_baseline(repo_root: Path, commit: str, files: dict[str, list[str]]) -> None:
    doc = {"schema": BASELINE_SCHEMA, "commit": commit, "files": {p: sorted(d) for p, d in files.items() if d}}
    target = repo_root / BASELINE_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _all_digests(files: dict[str, list[str]]) -> Counter[str]:
    return Counter(d for entries in files.values() for d in entries)


def _baseline_growth(repo_root: Path, files: dict[str, list[str]]) -> int:
    """Digests the working baseline holds beyond HEAD's copy or its adoption copy (paths ignored)."""
    if _git(repo_root, "cat-file", "-e", f"HEAD:{BASELINE_REL}").returncode != 0:
        refs: list[str] = []
    else:
        refs = ["HEAD"]
    log = _git(repo_root, "log", "--diff-filter=A", "--format=%H", "--", BASELINE_REL)
    added = log.stdout.decode("ascii", "replace").split()
    if added:
        refs.append(added[-1])
    working = _all_digests(files)
    extra: Counter[str] = Counter()
    for ref in refs:
        proc = _git(repo_root, "show", f"{ref}:{BASELINE_REL}")
        if proc.returncode != 0:
            raise BaselineError(f"cannot read {BASELINE_REL} at {ref}")
        earlier = _parse_baseline(proc.stdout, f"{BASELINE_REL} at {ref[:12]}")
        extra |= working - _all_digests(earlier["files"])
    return sum(extra.values())


def _take(pool: Counter[str], key: str) -> bool:
    if pool[key] <= 0:
        return False
    pool[key] -= 1
    return True


def ratchet(repo_root: Path, shrink: bool = False) -> tuple[dict[str, Any], list[Path]]:
    """(payload, scanned paths) for `--ratchet`; raises BaselineError when no verdict is possible.

    Payload keys: findings, errors, baseline_total, baseline_grew, scanned_files, typescript_skipped.
    `shrink` rewrites the baseline only after a result with none of findings, errors, growth or
    skipped TypeScript.
    """
    baseline = _load_baseline(repo_root)
    files: dict[str, list[str]] = baseline["files"]
    grew = _baseline_growth(repo_root, files)
    commit = _resolve_commit(repo_root, baseline["commit"])
    scope: dict[str, Optional[str]]
    if commit is None:
        print(
            f"declaration_gate: baseline commit {baseline['commit']} not resolvable; scanning every file",
            file=sys.stderr,
        )
        scope = dict.fromkeys(_every_source(repo_root))
    else:
        scope = _changed_since(repo_root, commit)

    everywhere = _all_digests(files)
    # A plain `mv` leaves the target untracked, so git reports no rename: deleted files' entries
    # stay claimable by whichever scanned file now holds the same function.
    orphans = _all_digests({p: d for p, d in files.items() if not (repo_root / p).is_file()})
    findings: list[Finding] = []
    errors: list[str] = []
    matched: dict[str, list[str]] = {}
    typescript_skipped = False
    # Renamed files claim first, so no other file takes an orphan a rename is about to spend.
    for rel, source in sorted(scope.items(), key=lambda item: (item[1] is None, item[0])):
        try:
            units = _units((repo_root / rel).read_bytes(), Path(rel).suffix, True, False)
        except TypeScriptUnavailable:
            typescript_skipped = True
            continue
        except (OSError, SyntaxError, ValueError) as exc:
            errors.append(f"{rel}: cannot parse working tree ({type(exc).__name__}: {exc})")
            continue
        own = Counter(files.get(source, files.get(rel, [])) if source else files.get(rel, []))
        matched[rel] = []
        for qual, line, segment, gaps in units:
            if not gaps:
                continue
            key = digest(qual, segment)
            if commit is None:
                known = _take(everywhere, key)
            else:
                known = _take(own, key)
                if known and source in files and not (repo_root / source).is_file():
                    _take(orphans, key)  # the source's entry is spent; it cannot be claimed twice
                elif not known:
                    known = _take(orphans, key)
            if known:
                matched[rel].append(key)
            else:
                findings.append(Finding(path=rel, line=line, qualname=qual, kind="new", gaps=gaps))
    findings.sort(key=lambda f: (f["path"], f["line"]))

    if shrink and not (findings or errors or grew or typescript_skipped):
        sources = {s for s in scope.values() if s}
        kept = {p: d for p, d in files.items() if p not in sources and (repo_root / p).is_file()}
        for rel, entries in matched.items():
            kept[rel] = entries
        differing = _git_z(repo_root, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", "HEAD", "--")
        dirty = any(_is_scannable(Path(p)) for p in differing + _untracked(repo_root))
        head = _resolve_commit(repo_root, "HEAD")
        _write_baseline(repo_root, baseline["commit"] if dirty or head is None else head, kept)
        files = {p: d for p, d in kept.items() if d}

    payload = {
        "findings": findings,
        "errors": errors,
        "baseline_total": sum(len(d) for d in files.values()),
        "baseline_grew": grew,
        "scanned_files": len(scope),
        "typescript_skipped": typescript_skipped,
    }
    return payload, [repo_root / p for p in sorted(scope)]


def init_baseline(repo_root: Path) -> tuple[int, int, list[str]]:
    """Write the first baseline; returns (digest count, file count, unparsable-file notes).

    Only functions already at HEAD are accepted, so uncommitted new or changed ones stay findings.
    Raises BaselineError when a baseline exists, HEAD is unborn, or TypeScript cannot be parsed.
    """
    at_head = _git(repo_root, "cat-file", "-e", f"HEAD:{BASELINE_REL}").returncode == 0
    if at_head or (repo_root / BASELINE_REL).exists():
        raise BaselineError(f"{BASELINE_REL} already exists; it only shrinks (--ratchet --shrink)")
    head = _resolve_commit(repo_root, "HEAD")
    if head is None:
        raise BaselineError("no HEAD commit to take a baseline from")
    differing = set(_git_z(repo_root, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", "HEAD", "--"))
    untracked = set(_untracked(repo_root))
    files: dict[str, list[str]] = {}
    notes: list[str] = []
    for rel in _every_source(repo_root):
        if rel in untracked:
            continue
        try:
            units = _units((repo_root / rel).read_bytes(), Path(rel).suffix, True, False)
        except TypeScriptUnavailable as exc:
            raise BaselineError(f"TypeScript parser unavailable ({exc}); install tree_sitter_typescript") from exc
        except (OSError, SyntaxError, ValueError) as exc:
            notes.append(f"{rel}: cannot parse working tree ({type(exc).__name__}: {exc})")
            continue
        old: Optional[Counter[str]] = None
        if rel in differing:
            segments = _base_segments(repo_root, rel, "HEAD", True, False) or {}
            old = Counter(digest(q, s) for q, segs in segments.items() for s in segs)
        entries = []
        for qual, _line, segment, gaps in units:
            key = digest(qual, segment)
            if gaps and (old is None or _take(old, key)):
                entries.append(key)
        if entries:
            files[rel] = entries
    _write_baseline(repo_root, head, files)
    return sum(len(d) for d in files.values()), len(files), notes


def _main_ratchet(args: argparse.Namespace, repo_root: Path) -> int:
    refused = [
        flag
        for flag, used in (
            ("--all", args.all),
            ("--paths", args.paths),
            ("--changed", args.changed),
            ("--returns-only", args.returns_only),
            ("--forbid-any", args.forbid_any),
            ("--base", args.base is not None),
            ("--init-baseline with --shrink", args.init_baseline and args.shrink),
            ("--init-baseline with --ratchet", args.init_baseline and args.ratchet),
        )
        if used
    ]
    if refused:
        print(f"declaration_gate: the baseline modes refuse {', '.join(refused)}", file=sys.stderr)
        return 2
    try:
        if args.init_baseline:
            total, count, notes = init_baseline(repo_root)
            for note in notes:
                print(f"not baselined: {note}", file=sys.stderr)
            print(f"declaration_gate: wrote {BASELINE_REL}: {total} digests in {count} files")
            return 0
        payload, scanned = ratchet(repo_root, args.shrink)
    except BaselineError as exc:
        print(f"declaration_gate: {exc}", file=sys.stderr)
        return 2
    ty: Optional[TyResult] = None
    if args.ty:
        python = [p for p in scanned if p.suffix == ".py"]
        ty = (
            run_ty(python, extra_search_paths=[Path(p) for p in args.ty_search_path])
            if python
            else TyResult(ran=False, skipped_reason="no python files in scope")
        )
    grew = payload["baseline_grew"]
    if grew:
        print(f"declaration_gate: baseline grew: {grew} digest(s) added to {BASELINE_REL}", file=sys.stderr)
    if args.json:
        _emit_json_capped({**payload, "ty": asdict(ty) if ty else None}, repo_root)
    else:
        out_lines = [_render(f) for f in payload["findings"]]
        for e in payload["errors"]:
            print(f"could-not-check: {e}", file=sys.stderr)
        if payload["typescript_skipped"]:
            print("could-not-check: typescript skipped (tree_sitter_typescript not installed)", file=sys.stderr)
        if ty is not None:
            out_lines.append(f"ty: {ty.output}" if ty.ran else f"ty: skipped ({ty.skipped_reason})")
        _emit_capped("\n".join(out_lines), repo_root)
    if payload["findings"] or grew:
        return 1
    return 2 if payload["errors"] or payload["typescript_skipped"] else 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paths", nargs="+", metavar="F", default=[])
    ap.add_argument("--changed", action="store_true", help="git diff --name-only HEAD plus untracked .py/.ts/.tsx")
    ap.add_argument("--all", action="store_true", help="every tracked non-test .py/.ts/.tsx, kind legacy")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ty", action="store_true", help="also run ty check over the .py files")
    ap.add_argument(
        "--ty-search-path", nargs="+", default=[], metavar="D", help="--extra-search-path roots for ty (editable installs)"
    )
    ap.add_argument("--forbid-any", action="store_true", help="count a bare Any annotation as a gap")
    ap.add_argument("--returns-only", action="store_true", help="skip parameter annotations (the hook's view)")
    ap.add_argument("--base", default=None, help="git ref to compare against (default HEAD)")
    ap.add_argument("--ratchet", action="store_true", help="fail on functions the stored baseline does not hold")
    ap.add_argument("--shrink", action="store_true", help="with --ratchet: drop baseline entries that are gone")
    ap.add_argument("--init-baseline", action="store_true", help="write the first baseline; refuses if one exists")
    args = ap.parse_args(argv)

    repo_root = _repo_root(Path.cwd())
    if repo_root is None:
        print("declaration_gate: not inside a git repository", file=sys.stderr)
        return 2
    if args.ratchet or args.init_baseline:
        return _main_ratchet(args, repo_root)
    if args.shrink:
        print("declaration_gate: --shrink needs --ratchet", file=sys.stderr)
        return 2
    if not (args.paths or args.changed or args.all):
        ap.print_usage(sys.stderr)
        return 2

    paths: list[Path] = [Path(p) if Path(p).is_absolute() else Path.cwd() / p for p in args.paths]
    if args.changed:
        paths += _changed_paths(repo_root)
    if args.all:
        paths += _all_paths(repo_root)
    paths = list(dict.fromkeys(paths))

    findings, errors = scan(
        repo_root,
        paths,
        None if args.all else args.base or "HEAD",
        params=not args.returns_only,
        forbid_any=args.forbid_any,
    )
    ty = (
        run_ty(
            [p for p in paths if p.suffix == ".py"],
            extra_search_paths=[Path(p) for p in args.ty_search_path],
        )
        if args.ty
        else None
    )

    if args.json:
        _emit_json_capped({"findings": findings, "errors": errors, "ty": asdict(ty) if ty else None}, repo_root)
    else:
        out_lines = [_render(f) for f in findings]
        for e in errors:
            print(f"could-not-check: {e}", file=sys.stderr)
        if ty is not None:
            out_lines.append(f"ty: {ty.output}" if ty.ran else f"ty: skipped ({ty.skipped_reason})")
        _emit_capped("\n".join(out_lines), repo_root)
    if findings:
        return 1
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
