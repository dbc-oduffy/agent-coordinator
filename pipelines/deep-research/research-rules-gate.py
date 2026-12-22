"""Research-rules gate: the installed plugins' research rules, applied to one repo research run.

`brief --stage S --brief <file>` prints the rules the applicable overlays add to stage S ("rules: none" when no
overlay applies; "rules: unknown -- <error>" and exit 1 when the brief or its **Path:** does not resolve).
`scout --brief <scope.md> --scratch <dir>` answers "did each chunk's scout call the overlay's required tool
families, and keep a `.prev` copy of any inventory they overwrote?" from the scouts' transcripts. `evidence --brief <scope.md> --scratch <dir> --backend <name>` answers, before
any scout runs, "will `scout` be able to read this fire's scouts?". `synthesis --brief <scope.md> --synthesis <file>` answers "does the
synthesis end with the declared sections?". A passing `scout` also leaves a per-chunk inventory proof in the scratch dir,
which a later fire needs to carry that scout. The three gates print one JSON object {ok, rules, failed, remedy,
checks, gate}, where `gate` is {path, sha256} of this script as it ran, and always exit 0 on a decided result; the calling stage reads `ok`. Unreadable input is ok:false,
never a pass. No overlay applying is ok:true with rules "none", except that `scout` still fails a chunk whose
inventory its transcripts show overwritten without a `.prev` copy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import research_rules_layer as layer_mod  # noqa: E402

CHUNKS = "ABCD"
EOR_STAGES = ("specialist", "synthesizer")
_PATH_FIELD = re.compile(r"^\*\*Path:\*\*[ \t]*(.+?)[ \t]*$", re.M)
_HTML_COMMENT = re.compile(r"<!--.*?(?:-->|$)")
_HEADING = re.compile(r"^##[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_FILE_HEADING = re.compile(r"^###[ \t]+(.+?)[ \t]*$")
_NO_PATH = "has no **Path:** field"
_SCOUT_LABEL = re.compile(r"(?:scout-haiku|scout-sonnet|rescout)(?::[^:]+)?")
_FIRE_ID = re.compile(r"[0-9a-f]{32}")
_POWERSHELL_COMMAND = re.compile(
    r"""^(?:"[^"]*(?:pwsh|powershell)(?:\.exe)?"|(?:pwsh|powershell)(?:\.exe)?)\s+-Command\s+""", re.I
)


def target_repo(brief: Path) -> tuple[Path | None, str | None]:
    """`(repo path, error)`: the `**Path:**` field of the scope file, resolved against the working directory."""
    try:
        text = brief.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None, f"brief {brief} unreadable: no such file (pass the --brief path exactly as given)"
    except OSError as exc:
        return None, f"brief {brief} unreadable: {exc}"
    m = _PATH_FIELD.search(text)
    if not m:
        return None, f"brief {brief} {_NO_PATH}"
    raw = _HTML_COMMENT.sub("", m.group(1)).strip().strip("`'\"").strip()
    path = Path(raw).expanduser()
    if not raw or not path.is_dir():
        return None, f"target repo path {raw!r} from {brief} is not a directory"
    return path.resolve(), None


def _verdict(ok: bool, layers: list[dict], remedy=None, checks=None, failed=None) -> dict:
    return {
        "ok": ok,
        "rules": [layer["plugin"] for layer in layers] or "none",
        "failed": failed or [],
        "remedy": remedy or [],
        "checks": checks or {},
    }


def _resolve(brief: Path, plugin_roots, resolve_key) -> tuple[list[dict], list[str], dict | None]:
    """`(layers, issues, error_verdict)` for the brief's target repo."""
    repo, err = target_repo(brief)
    if repo is None:
        return [], [], {"ok": False, "rules": "unknown", "failed": [], "remedy": [err], "checks": {}}
    found = layer_mod.read_layers(repo, plugin_roots, resolve_key)
    if found["issues"]:
        remedy = [f"fix the research rules declaration: {i}" for i in found["issues"]]
        return found["layers"], found["issues"], _verdict(False, found["layers"], remedy, {"issues": found["issues"]})
    return found["layers"], [], None


def projects_root(override=None) -> Path:
    """Transcript root: the override, else the harness config dir (`CLAUDE_CONFIG_DIR`, else home/.claude)."""
    if override:
        return Path(override)
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


_WRITE_TOOLS = {"Write", "Edit", "MultiEdit"}
_SHELL_TOOLS = {"Bash", "PowerShell"}
_TOKEN = r"(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)"
_ASSIGN = re.compile(r"(?:^|[\s;&(])(\w+)=" + _TOKEN)
_FOR = re.compile(r"\bfor\s+(\w+)\s+in\s+([^;\n]+?)\s*;\s*do\b")
_CD = re.compile(r"(?:^|[\s;&(])cd\s+" + _TOKEN)
_SHELL_TARGETS = [
    re.compile(r"(?<![\d&])>>?\s*" + _TOKEN),
    re.compile(r"\btee\s+(?:-a\s+)?" + _TOKEN),
    re.compile(r"\b(?:cp|mv)\s+(?:-\S+\s+)*[^\s;&|]+\s+" + _TOKEN),
    re.compile(r"\b(?:Set-Content|Add-Content|Out-File)\s+(?:-(?:Path|FilePath|LiteralPath)\s+)?" + _TOKEN, re.I),
    re.compile(r"\bCopy-Item\b[^\n;|]*?\s-Destination\s+" + _TOKEN, re.I),
    re.compile(r"\bCopy-Item\s+(?:-(?:Path|LiteralPath)\s+)?(?:\"[^\"]*\"|'[^']*'|[^\s;|\"'-][^\s;|]*)\s+(?!-)"
               + _TOKEN, re.I),
]
_APPENDING = re.compile(r">>|tee\s+-a\s|Add-Content", re.I)
_VAR = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def _unquote(token: str) -> str:
    return token[1:-1] if len(token) > 1 and token[0] == token[-1] and token[0] in "\"'" else token


def _shell_writes(command: str) -> list[str]:
    return [path for path, _ in _shell_write_events(command)]


def _shell_write_events(command: str) -> list[tuple[str, bool]]:
    """`(path, appends)` in command order for the paths a shell command writes through a redirect, tee,
    cp/mv/Copy-Item destination or *-Content/Out-File.

    Trap: scouts write their inventory with `printf > $D/A-inventory.md` and `cat >> ...` far more
    often than with Write, so a gate reading only Write calls finds no scout at all. Simple
    `NAME=value` assignments, `for v in a b; do` loop items and `cd` bases are expanded; anything
    subtler is left unexpanded and simply fails to match.
    """
    env = {name: _unquote(val) for name, val in _ASSIGN.findall(command)}
    loops = {var: items.split() for var, items in _FOR.findall(command)}
    bases = [_unquote(d) for d in _CD.findall(command)]
    out: list[tuple[str, bool]] = []
    matches = sorted((m for pattern in _SHELL_TARGETS for m in pattern.finditer(command)), key=lambda m: m.start())
    for match in matches:
        head = match.group(0)
        appends = bool(_APPENDING.match(head)) or (head.lower().startswith("out-file")
                                                   and bool(re.match(r"[^\n;|]*-append", command[match.end():], re.I)))
        target = _VAR.sub(lambda m: env.get(m.group(1) or m.group(2), m.group(0)), _unquote(match.group(1)))
        expanded = [target]
        for var, items in loops.items():
            if re.search(r"\$\{?" + var + r"\b", target):
                expanded = [re.sub(r"\$\{" + var + r"\}|\$" + var + r"\b", item, t) for t in expanded for item in items]
        for t in expanded:
            out.append((t, appends))
            if not re.match(r"^(?:[\\/~]|[A-Za-z]:)", t):
                out += [(f"{base.rstrip('/')}/{t}", appends) for base in bases]
    return out


def _written_paths(path: Path) -> str:
    """Every file path the transcript's file-writing calls target, newline-joined: Write/Edit/MultiEdit
    `file_path`s plus the targets of Bash/PowerShell writes.

    Trap: the scout is the agent that WRITES `<chunk>-inventory.md`. Naming it is not enough: a
    specialist's prompt names the same inventory as its input, and scoring the specialist's calls
    instead of the scout's passes a run whose scouts never queried the index.
    """
    paths = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                content = (rec.get("message") or {}).get("content") if isinstance(rec, dict) else None
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    args = block.get("input") or {}
                    if block.get("name") in _WRITE_TOOLS and isinstance(args.get("file_path"), str):
                        paths.append(args["file_path"])
                    elif block.get("name") in _SHELL_TOOLS and isinstance(args.get("command"), str):
                        paths += _shell_writes(args["command"])
    except OSError:
        pass
    return "\n".join(paths)


def _repo_name(name: str) -> str:
    """A project-rag repo argument or directory name, reduced to its machine-local key form."""
    name = name.strip().lower().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return name.removeprefix("repos.").replace("-", "_")


def out_of_tree_repo(repo: "Path | None", cwd: "Path | None" = None) -> "str | None":
    """The `repo` argument project-rag calls need for `repo`, or None when the session already serves it.

    Trap: project-rag serves the session's own checkout by default; a call about another repo without
    `repo` answers not_found from the wrong index yet still looks like a compliant call.
    """
    if repo is None:
        return None
    here = (cwd or Path.cwd()).resolve()
    if here == repo or repo in here.parents:
        return None
    return repo.name


def _tool_counts(path: Path, wanted: set[str], repo: "str | None" = None) -> dict[str, int]:
    """Attempts per wanted tool name: every `tool_use` block counts, whatever its tool_result.

    With `repo` set (an out-of-tree target), only calls whose `repo` argument names it count.
    """
    counts: dict[str, int] = {}
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                content = (rec.get("message") or {}).get("content") if isinstance(rec, dict) else None
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") in wanted:
                        arg = (block.get("input") or {}).get("repo")
                        if repo is not None and not (isinstance(arg, str) and _repo_name(arg) == _repo_name(repo)):
                            continue
                        counts[block["name"]] = counts.get(block["name"], 0) + 1
    except OSError:
        pass
    return counts


def _slashes(text: str) -> str:
    return text.replace("\\", "/").lower()


def _needles(scratch: Path, leaf: str) -> set[str]:
    """Lowercased substrings a write target carries when it names `<scratch>/<leaf>`.

    A write may name the scratch dir absolutely or repo-relative, so its last two path components
    plus the leaf also match (a run dir's name carries a timestamp and hash).
    """
    leaf = f"/{leaf}".lower()
    real = scratch.resolve()
    return {
        _slashes(str(scratch)).rstrip("/") + leaf,
        _slashes(str(real)).rstrip("/") + leaf,
        f"/{real.parent.name}/{real.name}".lower() + leaf,
    }


def _chunk_writers(chunk: str, scratch: Path, transcripts: list[tuple[Path, str]]) -> list[Path]:
    """Transcripts that write `<scratch>/<chunk>-inventory.md`, oldest first."""
    needles = _needles(scratch, f"{chunk}-inventory.md")
    hits = [p for p, text in transcripts if any(n in text for n in needles)]
    return sorted(hits, key=lambda p: (p.stat().st_mtime, str(p)))


def chunk_transcript(chunk: str, scratch: Path, transcripts: list[tuple[Path, str]]) -> Path | None:
    """The newest transcript that writes `<scratch>/<chunk>-inventory.md`."""
    writers = _chunk_writers(chunk, scratch, transcripts)
    return writers[-1] if writers else None


# A write event is `(target, kind, new, old)`: kind is "truncate", "append" or "edit"; new/old are
# None when the transcript does not carry the bytes (a shell write or a Codex file change).


def _claude_events(path: Path) -> list[tuple]:
    """The write events of a Claude transcript in call order, leaving out calls that errored."""
    calls: list[dict] = []
    errored: set = set()
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                content = (rec.get("message") or {}).get("content") if isinstance(rec, dict) else None
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use":
                        calls.append(block)
                    elif block.get("type") == "tool_result" and block.get("is_error"):
                        errored.add(block.get("tool_use_id"))
    except OSError:
        return []
    events: list[tuple] = []
    for block in calls:
        if block.get("id") in errored:
            continue
        name, args = block.get("name"), block.get("input") or {}
        target = args.get("file_path")
        if name == "Write" and isinstance(target, str):
            events.append((target, "truncate", str(args.get("content") or ""), None))
        elif name in ("Edit", "MultiEdit") and isinstance(target, str):
            for edit in args.get("edits") or [args]:
                events.append((target, "edit", str(edit.get("new_string") or ""), str(edit.get("old_string") or "")))
        elif name in _SHELL_TOOLS and isinstance(args.get("command"), str):
            events += [(t, "append" if a else "truncate", None, None) for t, a in _shell_write_events(args["command"])]
    return events


def _entries(text: str) -> set[str]:
    """What an inventory text holds beyond the header stub: its `###` headings, else its other lines."""
    lines = [line.strip() for line in text.splitlines()]
    heads = {line for line in lines if line.startswith("### ")}
    return heads or {line for line in lines
                     if line and not line.startswith("# ") and line != "_Entries appended below._"}


def _overwrote_without_prev(chunk: str, scratch: Path, earlier: list[list[tuple]], scored: list[tuple]) -> bool:
    """True when the scored scout dropped inventory entries before writing a `<chunk>-inventory.prev-*` copy.

    Entries an earlier transcript left may not be truncated at all; the scout's own may not be rewritten
    away. An earlier write whose bytes are unknown counts as holding entries.
    """
    inventory = _needles(scratch, f"{chunk}-inventory.md")
    copy = _needles(scratch, f"{chunk}-inventory.prev-")
    held: set[str] = set()
    unknown = False

    def names(target: str, needles: set[str]) -> bool:
        return any(n in "/" + _slashes(target) for n in needles)

    def apply(kind: str, new, old) -> None:
        nonlocal held, unknown
        if kind == "truncate":
            held, unknown = (set(), True) if new is None else (_entries(new), False)
        elif new is None:
            unknown = True
        else:
            added = _entries(new)
            if any(h.startswith("### ") for h in held):
                added = {e for e in added if e.startswith("### ")}
            held = (held - _entries(old or "")) | added

    for events in earlier:
        for target, kind, new, old in events:
            if names(target, inventory):
                apply(kind, new, old)
    foreign = bool(held) or unknown
    for target, kind, new, old in scored:
        if names(target, copy):
            return False
        if not names(target, inventory):
            continue
        if kind == "truncate" and (foreign or new is not None and any(e not in new for e in held)):
            return True
        if kind == "edit":
            gone = {e for e in _entries(old) if e not in new}
            if gone and (any(e.startswith("### ") for e in gone) or not _entries(new)):
                return True
        apply(kind, new, old)
    return False


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _json_object(text: str) -> dict:
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def _read_object(path: Path) -> dict:
    if path.resolve(strict=True) != path:
        raise ValueError(f"unexpected redirected evidence path: {path}")
    return _json_object(path.read_text(encoding="utf-8"))


def _fire_registry(repo: Path) -> Path:
    from coordinator_core.session_hub_path import hub_for_root

    hub = hub_for_root(str(repo))
    if hub is None:
        raise ValueError(f"engine session hub could not be resolved for {repo}")
    return hub / "workflow-fires"


def _run_fire_record_mtime(repo: Path, run: str) -> "float | None":
    """Newest mtime of a registry record naming this run, else None. Matched as text, so a damaged record counts."""
    needle = json.dumps(run)
    times = [_mtime(p) for p in _fire_registry(repo).glob("*.json")
             if needle in p.read_text(encoding="utf-8", errors="replace")]
    return max(times, default=None)


def _driven_scripts(record: dict, journal: Path) -> set[str]:
    """The child workflow scripts a fire started, from its record and its live journal.

    Trap: the record's `child_workflows` reaches disk only at a later checkpoint, usually after this gate
    has run; the journal holds each `workflow-start` as it happens.
    """
    children = record.get("child_workflows")
    scripts = list(children) if isinstance(children, list) else []
    try:
        with journal.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if "workflow-start" not in line:
                    continue
                try:
                    event = _json_object(line)
                except ValueError:
                    continue
                if event.get("event") == "workflow-start":
                    scripts.append(event.get("script_path"))
    except OSError:
        pass
    return {_slashes(s) for s in scripts if isinstance(s, str)}


def _parent_fire(scratch: Path, run: str) -> dict | None:
    """The record of the outer fire that drove run `run` in its own process, else None.

    The engine writes the intake and fire record under the outer run's id only. Newest wins when a
    refired ask drove the same run twice.
    """
    script = _slashes(str(scratch.parent / f"{run}.workflow.mjs"))
    registry = _fire_registry(scratch.parents[2])
    for path in sorted(registry.glob("*.json"), key=_mtime, reverse=True):
        try:
            record = _read_object(path)
        except (OSError, ValueError):
            continue
        if (record.get("fire_id") == path.stem
                and script in _driven_scripts(record, registry / "headless" / path.stem / "journal.jsonl")):
            return record
    return None


def _declaring_runs(scratch: Path) -> list[str]:
    """Other pipeline-research runs whose emitted script declares this scratch folder as its working folder.

    Trap: a re-emit runs under a new run id yet writes into the original run's scratch folder; its script
    names that folder in its stage prompts. Receipts carry no scratch_dir, so the script text is the evidence.
    """
    needle = f"{scratch.parents[1].name}/{scratch.parent.name}/{scratch.name}/".lower()
    birth = _scratch_birth(scratch)
    runs = []
    for path in scratch.parent.glob("pipeline-research-*.workflow.mjs"):
        run = path.name.removesuffix(".workflow.mjs")
        if run == scratch.name or (birth is not None and _mtime(path) < birth):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if needle in _slashes(text):
            runs.append(run)
    return runs


def _intake_record(repo: Path, run: str, intake: Path) -> dict:
    """The registry record a fire intake binds to run `run`; ValueError when the intake or record disagree."""
    receipt = _read_object(intake)
    fire_id = receipt.get("fire_id")
    caller = receipt.get("caller_session_id")
    if not isinstance(caller, str) or not caller.strip():
        raise ValueError("fire-intake.json does not identify the caller session")
    if receipt.get("run_id") != run or not isinstance(fire_id, str) or not _FIRE_ID.fullmatch(fire_id):
        raise ValueError("fire-intake.json does not identify this run and a valid fire")
    record = _read_object(_fire_registry(repo) / f"{fire_id}.json")
    if (record.get("run_id") != run or record.get("fire_id") != fire_id
            or Path(record.get("repo_root") or "") != repo
            or record.get("caller_session_id") != caller):
        raise ValueError("fire registry record disagrees with the run's fire intake")
    return record


def _fire_of_run(scratch: Path, run: str) -> "tuple[float, dict | Exception] | None":
    """`(recency, record)` of the fire that drove run `run`, or `(recency, error)` when its evidence is
    unsound; None when no fire evidence names the run.

    The intake sits in the scratch folder for a run that owns it, else under `state/warp/<run>/`
    (where the engine writes it for a re-emit); a nested run has neither and is found in its parent's journal.
    """
    repo = scratch.parents[2]
    intakes = [repo / "state" / "warp" / run / "fire-intake.json"]
    if run == scratch.name:
        intakes.insert(0, scratch / "fire-intake.json")
    for intake in intakes:
        try:
            intake.lstat()
        except FileNotFoundError:
            continue
        try:
            record = _intake_record(repo, run, intake)
        except (OSError, ValueError) as exc:
            return _mtime(intake), exc
        return _mtime(_fire_registry(repo) / f"{record['fire_id']}.json"), record
    parent = _parent_fire(scratch, run)
    if parent is not None:
        return _mtime(_fire_registry(repo) / f"{parent['fire_id']}.json"), parent
    return None


def _usable_run_id(run_id: "str | None") -> "str | None":
    """`run_id` when it names a run, None when absent, empty or an unsubstituted `{{...}}` placeholder."""
    run_id = (run_id or "").strip()
    return None if not run_id or "{{" in run_id or "}}" in run_id else run_id


def _run_terminal(scratch: Path, run: str, found: "dict | Exception") -> bool:
    """True when the run's fire or the run itself is over: its record exited or broke, or finished.md exists."""
    repo = scratch.parents[2]
    if isinstance(found, dict) and (found.get("state") in ("exited", "broken") or found.get("ended_at")):
        return True
    return any((base / run / "finished.md").exists() for base in (scratch.parent, repo / "state" / "warp"))


def _codex_fire(scratch: Path, run_id: "str | None" = None) -> tuple[Path, Path] | None:
    """The repo and artifact directory of the fire that drove this scratch folder, None for an in-session one.

    With a usable `run_id` only that run is read: it must be this folder's own run or a script declaring this
    folder, and not over. Without one, the folder's own run and every re-emit declaring it are candidates: one
    candidate decides unless it is a re-emit that is over; among several the over ones are dropped, and zero or two or more left refuses.
    """
    repo = scratch.parents[2]
    in_warp = scratch.parent.name == "warp" and scratch.parent.parent.name == "scratch"
    if not (in_warp and scratch.name.startswith("pipeline-research-")):
        intake = scratch / "fire-intake.json"
        try:
            intake.lstat()
        except FileNotFoundError:
            return None
        if not in_warp:
            raise ValueError("fire intake is outside its checkout's scratch/warp directory")
        return _recorded_codex_fire(scratch, _intake_record(repo, scratch.name, intake))
    declaring = _declaring_runs(scratch)
    run_id = _usable_run_id(run_id)
    if run_id is not None:
        if run_id != scratch.name and run_id not in declaring:
            raise ValueError(f"run {run_id} does not declare {scratch.name} as its working scratch")
        found = _fire_of_run(scratch, run_id)
        if found is None:
            raise ValueError(f"no fire intake for run {run_id}")
        if isinstance(found[1], Exception):
            raise found[1]
        if _run_terminal(scratch, run_id, found[1]):
            raise ValueError(f"run {run_id} is halted or finished; its fire does not drive this gate call")
        return _recorded_codex_fire(scratch, found[1])
    fires = []
    for run in [scratch.name, *declaring]:
        found = _fire_of_run(scratch, run)
        if found is not None:
            fires.append((found[0], run, found[1]))
    if not fires:
        if _run_fire_record_mtime(repo, scratch.name) is not None:
            raise ValueError(f"no fire intake for {scratch.name} though a fire record names it")
        # Fired by the in-session Workflow tool, which writes neither file; the Claude transcripts prove it.
        return None
    if len(fires) > 1:
        fires = [f for f in fires if not _run_terminal(scratch, f[1], f[2])]
        if not fires:
            raise ValueError(f"every fire declaring {scratch.name} is halted or finished")
        if len(fires) > 1:
            raise ValueError("more than one live fire declares " + scratch.name + ": "
                             + ", ".join(sorted(f[1] for f in fires)))
    elif fires[0][1] != scratch.name and _run_terminal(scratch, fires[0][1], fires[0][2]):
        raise ValueError(f"the only fire declaring {scratch.name} is halted or finished")
    outcome = fires[0][2]
    if isinstance(outcome, Exception):
        raise outcome
    return _recorded_codex_fire(scratch, outcome)


def _recorded_codex_fire(scratch: Path, record: dict) -> tuple[Path, Path] | None:
    """The repo and artifact directory of a recorded Codex fire; None for an in-session Claude one."""
    repo = scratch.parents[2]
    fire_id = record.get("fire_id")
    if not isinstance(fire_id, str) or not _FIRE_ID.fullmatch(fire_id) or Path(record.get("repo_root") or "") != repo:
        raise ValueError("fire registry record does not identify this checkout and a valid fire")
    if (record.get("executor") != "headless"
            and (record.get("backend") == "claude" or isinstance(record.get("claude_bin"), str))):
        return None
    if record.get("backend") != "codex" or record.get("executor") != "headless":
        raise ValueError("unsupported scout evidence backend in the fire registry")
    fire = _fire_registry(repo) / "headless" / fire_id
    if Path(record.get("artifact_dir") or "") != fire or fire.resolve(strict=True) != fire:
        raise ValueError("headless artifact directory does not match the recorded fire")
    return repo, fire


def _codex_items(path: Path) -> Iterator[dict]:
    """Each completed item of a Codex transcript, once."""
    seen: set[str] = set()
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                event = _json_object(line)
            except ValueError:
                continue
            item = event.get("item")
            if event.get("type") != "item.completed" or not isinstance(item, dict):
                continue
            item_id = item.get("id")
            if not isinstance(item_id, str) or not item_id or item_id in seen:
                continue
            seen.add(item_id)
            yield item


def _codex_item_events(item: dict) -> list[tuple]:
    """The write events of one Codex item."""
    kind = item.get("type")
    if kind == "file_change" and item.get("status") == "completed":
        changes = item.get("changes")
        return [(change["path"], "truncate", None, None) for change in (changes if isinstance(changes, list) else [])
                if isinstance(change, dict) and change.get("kind") in ("add", "update")
                and isinstance(change.get("path"), str)]
    if kind == "command_execution" and type(item.get("exit_code")) is int and item["exit_code"] == 0:
        command = item.get("command")
        if isinstance(command, str):
            command = _unquote(_POWERSHELL_COMMAND.sub("", command, count=1))
            return [(t, "append" if a else "truncate", None, None) for t, a in _shell_write_events(command)]
    return []


def _codex_events(path: Path) -> list[tuple]:
    return [event for item in _codex_items(path) for event in _codex_item_events(item)]


def _codex_transcript(path: Path, wanted: set[str], repo_arg: str | None) -> tuple[list[str], dict[str, int]]:
    writes: list[str] = []
    counts: dict[str, int] = {}
    for item in _codex_items(path):
        writes += [event[0] for event in _codex_item_events(item)]
        if item.get("type") == "mcp_tool_call" and item.get("status") in ("completed", "failed"):
            server, tool, args = item.get("server"), item.get("tool"), item.get("arguments")
            if not isinstance(server, str) or not isinstance(tool, str) or not isinstance(args, dict):
                continue
            name = f"mcp__{server}__{tool}"
            if name not in wanted:
                name = f"mcp__{server.replace('-', '_')}__{tool}"
            arg = args.get("repo")
            if name in wanted and (repo_arg is None or isinstance(arg, str) and _repo_name(arg) == _repo_name(repo_arg)):
                counts[name] = counts.get(name, 0) + 1
    return writes, counts


def _codex_scouts(
    repo: Path, fire: Path, scratch: Path, wanted: set[str], repo_arg: str | None,
    writers: "dict[str, list[Path]] | None" = None,
) -> dict[str, tuple[Path, dict[str, int]]]:
    """Per chunk, the last scout of this fire to write its inventory; `writers` collects all of them in order."""
    agents = fire / "agents"
    index = agents / "transcript-index.jsonl"
    if index.resolve(strict=True) != index:
        raise ValueError(f"unexpected redirected evidence path: {index}")
    targets = {scratch / f"{chunk}-inventory.md": chunk for chunk in CHUNKS}
    for target in targets:
        if target.resolve() != target:
            raise ValueError(f"unexpected redirected inventory path: {target}")
    leaves = {p.name.lower() for p in targets}
    scouts: dict[str, tuple[Path, dict[str, int]]] = {}
    seen: set[Path] = set()
    # The engine appends completed legs in index order. A rescout replaces only inventories it wrote.
    with index.open(encoding="utf-8") as stream:
        for line in stream:
            row = _json_object(line)
            label = row.get("chunk_label")
            if not isinstance(label, str) or not _SCOUT_LABEL.fullmatch(label):
                continue
            path = Path(row.get("transcript_path") or "")
            if (row.get("backend") != "codex" or row.get("exists") is not True
                    or path.name != "stdout.jsonl" or path.parent.parent != agents
                    or path in seen or path.resolve(strict=True) != path):
                raise ValueError(f"unverified transcript for {label}: {path}")
            seen.add(path)
            writes, counts = _codex_transcript(path, wanted, repo_arg)
            for raw in writes:
                relative_or_absolute = Path(raw.replace("\\", "/"))
                if relative_or_absolute.name.lower() in leaves:
                    target = (repo / relative_or_absolute).resolve()
                    if target in targets:
                        scouts[targets[target]] = path, counts
                        if writers is not None and path not in writers.setdefault(targets[target], []):
                            writers[targets[target]].append(path)
    return scouts


def _proof_path(scratch: Path, chunk: str, fire_id: str) -> Path:
    return scratch / f"{chunk}-scout-proof.{fire_id}.json"


def _inventory_sha256(scratch: Path, chunk: str) -> str:
    return hashlib.sha256((scratch / f"{chunk}-inventory.md").read_bytes()).hexdigest()


def _write_proof(scratch: Path, chunk: str, fire_id: str, transcript: Path) -> None:
    """Record the inventory bytes, as they are when fire `fire_id`'s scout passes the gate. Best effort:
    with no proof the chunk is simply not carried later."""
    try:
        proof = {"sha256": _inventory_sha256(scratch, chunk), "fire_id": fire_id, "transcript": str(transcript)}
        _proof_path(scratch, chunk, fire_id).write_text(json.dumps(proof), encoding="utf-8")
    except OSError as exc:
        print(f"advisory: scout proof for chunk {chunk} not written: {exc}", file=sys.stderr)


def _proven(scratch: Path, chunk: str, fire_id: str, transcript: Path) -> bool:
    """True when fire `fire_id` left a proof for this chunk naming this transcript and matching the
    inventory's current bytes."""
    try:
        proof = _read_object(_proof_path(scratch, chunk, fire_id))
        return (proof.get("fire_id") == fire_id and proof.get("transcript") == str(transcript)
                and proof.get("sha256") == _inventory_sha256(scratch, chunk))
    except (OSError, RuntimeError, ValueError):
        return False


def _started_at(record: dict) -> "float | None":
    started = record.get("started_at")
    return started if isinstance(started, (int, float)) else None


def _carried_scouts(
    scratch: Path, current: Path, wanted: set[str], repo_arg: str | None,
    writers: "dict[str, list[Path]] | None" = None,
) -> dict[str, tuple[Path, dict[str, int]]]:
    """Per chunk, the newest scout of an earlier fire of this scratch whose proof matches the inventory.

    "Earlier" is a fire record older than the current fire's and, where both records carry `started_at`,
    an earlier start: a record's mtime moves on every rewrite. A fire whose own evidence does not verify
    contributes nothing. The caller still applies the tool floor. `writers` collects every verified
    earlier fire's inventory writers, oldest fire first, proven or not.
    """
    history: list[tuple[float, dict[str, list[Path]]]] = []
    current_record = _fire_registry(scratch.parents[2]) / f"{current.name}.json"
    cutoff = _mtime(current_record)
    try:
        current_start = _started_at(_read_object(current_record))
    except (OSError, ValueError):
        return {}
    newest: dict[str, tuple[Path, dict[str, int], str]] = {}
    for run in [scratch.name, *_declaring_runs(scratch)]:
        try:
            found = _fire_of_run(scratch, run)
            if found is None or isinstance(found[1], Exception) or not 0 < found[0] < cutoff:
                continue
            start = _started_at(found[1])
            if start is not None and current_start is not None and start >= current_start:
                continue
            bound = _recorded_codex_fire(scratch, found[1])
            if bound is None or bound[1] == current:
                continue
            wrote: dict[str, list[Path]] = {}
            scouts = _codex_scouts(*bound, scratch, wanted, repo_arg, wrote)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            continue
        history.append((found[0], wrote))
        for chunk, (transcript, counts) in scouts.items():
            if chunk not in newest or _mtime(transcript) > _mtime(newest[chunk][0]):
                newest[chunk] = transcript, counts, bound[1].name
    if writers is not None:
        for _, wrote in sorted(history, key=lambda h: h[0]):
            for chunk, paths in wrote.items():
                writers.setdefault(chunk, []).extend(paths)
    return {chunk: (transcript, counts) for chunk, (transcript, counts, fire_id) in newest.items()
            if _proven(scratch, chunk, fire_id, transcript)}


def _floor(inventory: Path, counts: dict[str, int], families: list) -> tuple[list[dict], dict[str, str]]:
    """`(short, exempt)`: the families this scout's calls fall below, and those the inventory is exempt from."""
    listed = inventory_extensions(inventory)
    short: list[dict] = []
    exempt: dict[str, str] = {}
    for plugin, fam in families:
        scope = {e.lower() for e in fam.get("applies_to_extensions", [])}
        if scope and listed is not None and not scope & listed:
            exempt[fam["name"]] = "prose-only"
            continue
        have = sum(counts.get(t, 0) for t in fam["tools"])
        if have < fam["min_calls"]:
            short.append({"plugin": plugin, "family": fam["name"], "calls": have, "min_calls": fam["min_calls"]})
    return short, exempt


def _scratch_birth(scratch: Path) -> "float | None":
    """The oldest file mtime in the scratch dir, less a minute of clock slack; None when it holds none."""
    times = [_mtime(p) for p in scratch.iterdir() if p.is_file()] if scratch.is_dir() else []
    return min(times) - 60 if times else None


def inventory_extensions(inventory: Path) -> "set[str] | None":
    """Lowercased file extensions named by the `### <path>` headings of a chunk inventory.

    None when the inventory is unreadable or has no such heading: a floor is never exempted on no evidence.
    """
    try:
        text = inventory.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    heads = [m.group(1).strip().strip("`'\"") for line in text.splitlines() if (m := _FILE_HEADING.match(line))]
    return {Path(re.sub(r":\d[\d,:-]*$", "", h).replace("\\", "/")).suffix.lower() for h in heads} if heads else None


def _claude_transcripts(scratch: Path, projects: Path) -> list[tuple[Path, str]]:
    """Subagent transcripts that can belong to this run, each with the paths it writes."""
    # Skip transcripts from before this run's scratch files existed.
    since = _scratch_birth(scratch)
    return [
        (p, _slashes(_written_paths(p)))
        for p in sorted(projects.glob("*/*/subagents/**/*.jsonl"))
        if since is None or _mtime(p) >= since
    ]


def _lost_without_overlay(scratch: Path, projects: Path, run_id: "str | None") -> list[str]:
    """Chunks whose inventory was overwritten without a `.prev` copy, when no tool floor applies.

    No overlay means no scout evidence is owed, so evidence that cannot be read names no chunk.
    """
    try:
        bound = _codex_fire(scratch.resolve(), run_id)
        if bound is None:
            transcripts = _claude_transcripts(scratch, projects)
            writers = {chunk: _chunk_writers(chunk, scratch, transcripts) for chunk in CHUNKS}
            events = _claude_events
        else:
            own: dict[str, list[Path]] = {}
            earlier: dict[str, list[Path]] = {}
            _codex_scouts(*bound, scratch.resolve(), set(), None, own)
            _carried_scouts(scratch.resolve(), bound[1], set(), None, earlier)
            writers = {chunk: earlier.get(chunk, []) + paths for chunk, paths in own.items()}
            events = _codex_events
        return [chunk for chunk in CHUNKS if writers.get(chunk) and _overwrote_without_prev(
            chunk, scratch, [events(p) for p in writers[chunk][:-1]], events(writers[chunk][-1]))]
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"advisory: .prev copy check for {scratch} not run: {exc}", file=sys.stderr)
        return []


def _prev_remedy(chunk: str) -> str:
    return (f"Chunk {chunk}: {chunk}-inventory.md was overwritten before any "
            f"{chunk}-inventory.prev-<UTC stamp>.md copy; re-scout it, copying the inventory first")


_LOST = "overwritten without a prior .prev copy"


def gate_scout(brief: Path, scratch: Path, projects: Path, plugin_roots=None, resolve_key=None,
               run_id: "str | None" = None) -> dict:
    layers, _, refused = _resolve(brief, plugin_roots, resolve_key)
    if refused:
        return refused
    families = [(layer["plugin"], fam) for layer in layers for fam in layer["families"]]
    if not families:
        checks: dict = {"reason": "no overlay applies or none declares scout tool families"}
        lost_chunks = _lost_without_overlay(scratch, projects, run_id)
        if lost_chunks:
            checks["chunks"] = {chunk: {"inventory_prev": _LOST} for chunk in lost_chunks}
        return _verdict(not lost_chunks, layers, [_prev_remedy(c) for c in lost_chunks], checks, lost_chunks)
    wanted = {t for _, fam in families for t in fam["tools"]}
    repo_arg = out_of_tree_repo(target_repo(brief)[0])
    try:
        bound = _codex_fire(scratch.resolve(), run_id)
        wrote: dict[str, list[Path]] = {}
        codex = _codex_scouts(*bound, scratch.resolve(), wanted, repo_arg, wrote) if bound else None
        # Taken before carried scouts join `codex`: only this fire's own scouts earn a proof.
        own = set(codex or ())
        earlier: dict[str, list[Path]] = {}
        if codex is not None:
            for chunk, scout in _carried_scouts(scratch.resolve(), bound[1], wanted, repo_arg, earlier).items():
                if chunk not in codex and not _floor(scratch / f"{chunk}-inventory.md", scout[1], families)[0]:
                    codex[chunk] = scout
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        message = f"headless scout provenance for {scratch} is unresolved: {exc}"
        missing = {c: {"transcript": None, "missing": [message]} for c in CHUNKS}
        return _verdict(False, layers, [message], {"chunks": missing}, list(CHUNKS))
    if codex is None:
        transcripts = _claude_transcripts(scratch, projects)
    chunks: dict[str, dict] = {}
    remedy: list[str] = []
    for chunk in CHUNKS:
        inventory = scratch / f"{chunk}-inventory.md"
        if codex is not None:
            transcript, counts = codex.get(chunk, (None, {}))
            if not inventory.is_file() or transcript is None:
                missing = "inventory is missing" if not inventory.is_file() else "no run-bound scout wrote this inventory"
                chunks[chunk] = {"transcript": None, "missing": [missing]}
                remedy.append(f"Chunk {chunk}: {missing}")
                continue
        else:
            transcript = chunk_transcript(chunk, scratch, transcripts)
            if transcript is None and not inventory.is_file():
                continue
            if transcript is not None:
                counts = _tool_counts(transcript, wanted, repo_arg)
        if transcript is None:
            chunks[chunk] = {"transcript": None, "missing": ["no scout transcript names this chunk's inventory"]}
            remedy.append(f"Chunk {chunk}: no scout transcript found under {projects}; re-run its scout")
            continue
        short, exempt = _floor(inventory, counts, families)
        chunks[chunk] = {"transcript": str(transcript), "calls": counts, "short": short}
        if exempt:
            chunks[chunk]["exempt"] = exempt
        lost = False
        if codex is None:
            before = _chunk_writers(chunk, scratch, transcripts)[:-1]
            lost = _overwrote_without_prev(chunk, scratch, [_claude_events(p) for p in before],
                                           _claude_events(transcript))
        elif chunk in own:
            before = earlier.get(chunk, []) + wrote[chunk][:-1]
            try:
                lost = _overwrote_without_prev(chunk, scratch, [_codex_events(p) for p in before],
                                               _codex_events(transcript))
            except (OSError, ValueError) as exc:
                chunks[chunk]["missing"] = [f"scout transcript unreadable: {exc}"]
                remedy.append(f"Chunk {chunk}: scout transcript unreadable: {exc}")
        if lost:
            chunks[chunk]["inventory_prev"] = _LOST
            remedy.append(_prev_remedy(chunk))
        if short:
            names = ", ".join(f"{s['family']} {s['calls']}/{s['min_calls']}" for s in short)
            on_repo = f" with repo={repo_arg!r}" if repo_arg else ""
            remedy.append(f"Chunk {chunk}: below the required tool calls ({names}); re-scout it using "
                          f"{', '.join(sorted(wanted))}{on_repo}")
        elif chunk in own and not lost:
            _write_proof(scratch.resolve(), chunk, bound[1].name, transcript)
    if not chunks:
        return _verdict(False, layers, [f"no chunk inventories or scout transcripts found for {scratch}"],
                        {"chunks": {}})
    failed = [c for c, info in chunks.items()
              if info.get("short") or info.get("missing") or info.get("inventory_prev")]
    return _verdict(not failed, layers, remedy, {"chunks": chunks}, failed)


def trailing_headings(text: str) -> list[str]:
    """Every level-2 heading outside code fences, in order."""
    heads, fenced = [], False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and (m := _HEADING.match(line)):
            heads.append(m.group(1))
    return heads


def _canon(heading: str) -> str:
    return heading.strip().lstrip("#").strip().casefold()


def gate_evidence(brief: Path, scratch: Path, backend: str, plugin_roots=None, resolve_key=None,
                  run_id: "str | None" = None) -> dict:
    layers, _, refused = _resolve(brief, plugin_roots, resolve_key)
    if refused:
        return refused
    if backend == "codex" or not any(layer["families"] for layer in layers):
        return _verdict(True, layers, checks={"backend": backend})
    reason = None
    if backend not in ("claude", "unknown"):
        reason = f"the gate has no reader for {backend} scouts"
    else:
        try:
            _codex_fire(scratch.resolve(), run_id)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            reason = str(exc)
    if reason is None:
        return _verdict(True, layers, checks={"backend": backend})
    return _verdict(False, layers, [
        f"this run's scouts could not be checked against the installed research rules: {reason}; "
        "fire it on codex, or with the Workflow tool in a Claude session"], {"backend": backend})


def gate_synthesis(brief: Path, synthesis: Path, plugin_roots=None, resolve_key=None) -> dict:
    layers, _, refused = _resolve(brief, plugin_roots, resolve_key)
    if refused:
        return refused
    required: list[str] = []
    fill_headings: list[str] = []
    for layer in layers:
        required += [s for s in layer["synthesis_sections"] if _canon(s) not in map(_canon, required)]
        if layer["fill_request"]:
            fill_headings.append(layer["fill_request"]["heading"])
    if not required:
        return _verdict(True, layers, checks={"reason": "no overlay applies or none declares synthesis sections"})
    try:
        text = synthesis.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return _verdict(False, layers, [f"synthesis {synthesis} unreadable: {exc}"], {"synthesis": "unreadable"})
    heads = [_canon(h) for h in trailing_headings(text)]
    want = [_canon(s) for s in required]
    remedy = []
    missing_fill = [h for h in fill_headings if _canon(h) not in heads]
    if missing_fill:
        remedy.append(f"add the fill-request section {missing_fill[0]!r}: one row per question the overlay's "
                      "corpus could not answer, or a table with a single 'none' row")
    if heads[-len(want):] != want:
        remedy.append("end the synthesis with these `##` sections, in order: " + ", ".join(f"'## {s}'" for s in required))
    return _verdict(not remedy, layers, remedy, {"required": required, "found_trailing": heads[-len(want):]},
                    [] if not remedy else ["synthesis"])


def render_brief(stage: str, brief: Path, plugin_roots=None, resolve_key=None) -> str:
    role = layer_mod.STAGE_ALIASES.get(stage, stage)
    repo, err = target_repo(brief)
    if repo is None and err and not err.endswith(_NO_PATH):
        return f"rules: unknown -- {err}\n"
    target = repo or Path.cwd()
    layers = layer_mod.read_layers(target, plugin_roots, resolve_key)["layers"]
    eor: list[str] = []
    if role in EOR_STAGES:
        found = layer_mod.eor_brief_rubrics(target, plugin_roots, resolve_key)
        for issue in found["issues"]:
            print(f"advisory: {issue}", file=sys.stderr)
        if found["refusals"]:
            return f"rules: unknown -- {found['refusals'][0]}\n"
        for rubric in found["rubrics"]:
            try:
                text = Path(rubric["rubric_path"]).read_text(encoding="utf-8").strip()
            except OSError as exc:
                return f"rules: unknown -- end-of-run rubric {rubric['rubric_path']} unreadable: {exc}\n"
            eor += [f"## End-of-run cite rubric from {rubric['plugin']}", text]
            if rubric["sha"]:
                eor.append(f"engine_sha: {rubric['sha']} -- the revision the corpus records; "
                           "a project-rag cite reflects it")
    if not layers:
        return "\n\n".join(eor) + "\n" if eor else "rules: none\n"
    out: list[str] = []
    tools: list[str] = []
    scoped: list[str] = []
    for layer in layers:
        scoped += [f"{f['name']} ({', '.join(f['applies_to_extensions'])})"
                   for f in layer["families"] if f.get("applies_to_extensions")]
        rules = layer["stages"].get(role)
        out.append(f"## Research rules from {layer['plugin']} (stage {role})")
        if rules:
            try:
                out.append(Path(rules).read_text(encoding="utf-8").strip())
            except OSError as exc:
                out.append(f"(rules file {rules} unreadable: {exc})")
        else:
            out.append("(no stage-specific rules)")
        tools += [t for t in layer["required_tools"] if t not in tools]
    if tools:
        out.append("required_tools: " + ", ".join(tools))
        if scoped:
            out.append("The tool floor applies only to chunks whose inventory names files with these extensions "
                       "(a prose-only chunk is exempt): " + "; ".join(scoped))
        repo_arg = out_of_tree_repo(repo)
        if repo_arg:
            out.append(f"repo: {repo_arg} -- pass repo=\"{repo_arg}\" on every required_tools call; without it "
                       "project-rag answers from this session's own checkout, and the tool gate counts only "
                       "calls that name the target repo.")
        out.append(layer_mod.GREP_LINE)
    return "\n\n".join(out + eor) + "\n"


def _self_identity() -> dict[str, str]:
    """This script's resolved path and the sha256 of its bytes, so a stage's stdout proves which gate ran."""
    me = Path(__file__).resolve()
    try:
        digest = hashlib.sha256(me.read_bytes()).hexdigest()
    except OSError as exc:
        digest = f"unreadable: {exc}"
    return {"path": str(me), "sha256": digest}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("brief", "evidence", "scout", "synthesis"):
        p = sub.add_parser(name)
        p.add_argument("--brief", required=True, help="the brief file: scope.md (scout, synthesis, later stages)")
        p.add_argument("--plugin-root", action="append", default=[])
        if name == "brief":
            p.add_argument("--stage", required=True)
        if name in ("evidence", "scout"):
            p.add_argument("--scratch", required=True)
            p.add_argument("--run-id", default=None, help="the driving run id; empty or an unsubstituted {{..}} counts as absent")
        if name == "evidence":
            p.add_argument("--backend", required=True)
        if name == "scout":
            p.add_argument("--projects-root")
        if name == "synthesis":
            p.add_argument("--synthesis", required=True)
    args = ap.parse_args(argv)
    roots = layer_mod.installed_plugin_roots(args.plugin_root)
    brief = Path(args.brief)
    if args.cmd == "brief":
        text = render_brief(args.stage, brief, roots)
        sys.stdout.write(text)
        return 1 if text.startswith("rules: unknown") else 0
    if args.cmd == "evidence":
        verdict = gate_evidence(brief, Path(args.scratch), args.backend, roots, run_id=args.run_id)
    elif args.cmd == "scout":
        verdict = gate_scout(brief, Path(args.scratch), projects_root(args.projects_root), roots, run_id=args.run_id)
    else:
        verdict = gate_synthesis(brief, Path(args.synthesis), roots)
    verdict["gate"] = _self_identity()
    sys.stdout.write(json.dumps(verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
