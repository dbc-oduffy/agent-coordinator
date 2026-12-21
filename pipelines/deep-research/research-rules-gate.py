"""Research-rules gate: the installed plugins' research rules, applied to one repo research run.

`brief --stage S --brief <file>` prints the rules the applicable overlays add to stage S ("rules: none" when no
overlay applies; "rules: unknown -- <error>" and exit 1 when the brief or its **Path:** does not resolve).
`scout --brief <scope.md> --scratch <dir>` answers "did each chunk's scout call the overlay's required tool
families?" from the scouts' transcripts. `evidence --brief <scope.md> --scratch <dir> --backend <name>` answers, before
any scout runs, "will `scout` be able to read this fire's scouts?". `synthesis --brief <scope.md> --synthesis <file>` answers "does the
synthesis end with the declared sections?". The three gates print one JSON object {ok, rules, failed, remedy,
checks} and always exit 0 on a decided result; the calling stage reads `ok`. Unreadable input is ok:false,
never a pass. No overlay applying is ok:true with rules "none".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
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
]
_VAR = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def _unquote(token: str) -> str:
    return token[1:-1] if len(token) > 1 and token[0] == token[-1] and token[0] in "\"'" else token


def _shell_writes(command: str) -> list[str]:
    """Paths a shell command writes through a redirect, tee, cp/mv destination or *-Content/Out-File.

    Trap: scouts write their inventory with `printf > $D/A-inventory.md` and `cat >> ...` far more
    often than with Write, so a gate reading only Write calls finds no scout at all. Simple
    `NAME=value` assignments, `for v in a b; do` loop items and `cd` bases are expanded; anything
    subtler is left unexpanded and simply fails to match.
    """
    env = {name: _unquote(val) for name, val in _ASSIGN.findall(command)}
    loops = {var: items.split() for var, items in _FOR.findall(command)}
    bases = [_unquote(d) for d in _CD.findall(command)]
    out: list[str] = []
    for pattern in _SHELL_TARGETS:
        for raw in pattern.findall(command):
            target = _VAR.sub(lambda m: env.get(m.group(1) or m.group(2), m.group(0)), _unquote(raw))
            expanded = [target]
            for var, items in loops.items():
                if re.search(r"\$\{?" + var + r"\b", target):
                    expanded = [re.sub(r"\$\{" + var + r"\}|\$" + var + r"\b", item, t) for t in expanded for item in items]
            for t in expanded:
                out.append(t)
                if not re.match(r"^(?:[\\/~]|[A-Za-z]:)", t):
                    out += [f"{base.rstrip('/')}/{t}" for base in bases]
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


def chunk_transcript(chunk: str, scratch: Path, transcripts: list[tuple[Path, str]]) -> Path | None:
    """The newest transcript that writes `<scratch>/<chunk>-inventory.md`.

    A write may name the scratch dir absolutely or repo-relative, so its last two path components
    plus the leaf also match (a run dir's name carries a timestamp and hash).
    """
    leaf = f"/{chunk}-inventory.md".lower()
    real = scratch.resolve()
    needles = {
        _slashes(str(scratch)).rstrip("/") + leaf,
        _slashes(str(real)).rstrip("/") + leaf,
        f"/{real.parent.name}/{real.name}".lower() + leaf,
    }
    hits = [p for p, text in transcripts if any(n in text for n in needles)]
    return max(hits, key=lambda p: (p.stat().st_mtime, str(p)), default=None)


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


def _run_has_fire_record(scratch: Path) -> bool:
    """Whether any registry record names this run. Matched as text, so a damaged record still counts."""
    needle = json.dumps(scratch.name)
    return any(needle in p.read_text(encoding="utf-8", errors="replace")
               for p in _fire_registry(scratch.parents[2]).glob("*.json"))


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


def _parent_fire(scratch: Path) -> dict | None:
    """The record of the outer fire that drove this run in its own process, else None.

    The engine writes the intake and fire record under the outer run's id only. Newest wins when a
    refired ask drove the same run twice.
    """
    script = _slashes(str(scratch.parent / f"{scratch.name}.workflow.mjs"))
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


def _codex_fire(scratch: Path) -> tuple[Path, Path] | None:
    intake = scratch / "fire-intake.json"
    in_warp = scratch.parent.name == "warp" and scratch.parent.parent.name == "scratch"
    try:
        intake.lstat()
    except FileNotFoundError:
        if not (in_warp and scratch.name.startswith("pipeline-research-")):
            return None
        parent = _parent_fire(scratch)
        if parent is not None:
            return _recorded_codex_fire(scratch, parent)
        if not _run_has_fire_record(scratch):
            # Fired by the in-session Workflow tool, which writes neither file; the Claude transcripts prove it.
            return None
        raise
    if not in_warp:
        raise ValueError("fire intake is outside its checkout's scratch/warp directory")
    receipt = _read_object(intake)
    fire_id = receipt.get("fire_id")
    caller = receipt.get("caller_session_id")
    if not isinstance(caller, str) or not caller.strip():
        raise ValueError("fire-intake.json does not identify the caller session")
    if receipt.get("run_id") != scratch.name or not isinstance(fire_id, str) or not _FIRE_ID.fullmatch(fire_id):
        raise ValueError("fire-intake.json does not identify this run and a valid fire")
    repo = scratch.parents[2]
    record = _read_object(_fire_registry(repo) / f"{fire_id}.json")
    if (record.get("run_id") != scratch.name or record.get("fire_id") != fire_id
            or Path(record.get("repo_root") or "") != repo
            or record.get("caller_session_id") != caller):
        raise ValueError("fire registry record disagrees with the run's fire intake")
    return _recorded_codex_fire(scratch, record)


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


def _codex_transcript(path: Path, wanted: set[str], repo_arg: str | None) -> tuple[list[str], dict[str, int]]:
    writes: list[str] = []
    counts: dict[str, int] = {}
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
            kind = item.get("type")
            if kind == "file_change" and item.get("status") == "completed":
                changes = item.get("changes")
                for change in changes if isinstance(changes, list) else []:
                    if (isinstance(change, dict) and change.get("kind") in ("add", "update")
                            and isinstance(change.get("path"), str)):
                        writes.append(change["path"])
            elif kind == "command_execution" and type(item.get("exit_code")) is int and item["exit_code"] == 0:
                command = item.get("command")
                if isinstance(command, str):
                    writes.extend(_shell_writes(_unquote(_POWERSHELL_COMMAND.sub("", command, count=1))))
            elif kind == "mcp_tool_call" and item.get("status") in ("completed", "failed"):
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
) -> dict[str, tuple[Path, dict[str, int]]]:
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
    return scouts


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


def gate_scout(brief: Path, scratch: Path, projects: Path, plugin_roots=None, resolve_key=None) -> dict:
    layers, _, refused = _resolve(brief, plugin_roots, resolve_key)
    if refused:
        return refused
    families = [(layer["plugin"], fam) for layer in layers for fam in layer["families"]]
    if not families:
        return _verdict(True, layers, checks={"reason": "no overlay applies or none declares scout tool families"})
    wanted = {t for _, fam in families for t in fam["tools"]}
    repo_arg = out_of_tree_repo(target_repo(brief)[0])
    try:
        bound = _codex_fire(scratch.resolve())
        codex = _codex_scouts(*bound, scratch.resolve(), wanted, repo_arg) if bound else None
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        message = f"headless scout provenance for {scratch} is unresolved: {exc}"
        missing = {c: {"transcript": None, "missing": [message]} for c in CHUNKS}
        return _verdict(False, layers, [message], {"chunks": missing}, list(CHUNKS))
    if codex is None:
        # Skip Claude transcripts from before this run's scratch files existed.
        since = _scratch_birth(scratch)
        transcripts = [
            (p, _slashes(_written_paths(p)))
            for p in sorted(projects.glob("*/*/subagents/**/*.jsonl"))
            if since is None or _mtime(p) >= since
        ]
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
        listed = inventory_extensions(inventory)
        short = []
        exempt = {}
        for plugin, fam in families:
            scope = {e.lower() for e in fam.get("applies_to_extensions", [])}
            if scope and listed is not None and not scope & listed:
                exempt[fam["name"]] = "prose-only"
                continue
            have = sum(counts.get(t, 0) for t in fam["tools"])
            if have < fam["min_calls"]:
                short.append({"plugin": plugin, "family": fam["name"], "calls": have, "min_calls": fam["min_calls"]})
        chunks[chunk] = {"transcript": str(transcript), "calls": counts, "short": short}
        if exempt:
            chunks[chunk]["exempt"] = exempt
        if short:
            names = ", ".join(f"{s['family']} {s['calls']}/{s['min_calls']}" for s in short)
            on_repo = f" with repo={repo_arg!r}" if repo_arg else ""
            remedy.append(f"Chunk {chunk}: below the required tool calls ({names}); re-scout it using "
                          f"{', '.join(sorted(wanted))}{on_repo}")
    if not chunks:
        return _verdict(False, layers, [f"no chunk inventories or scout transcripts found for {scratch}"],
                        {"chunks": {}})
    failed = [c for c, info in chunks.items() if info.get("short") or info.get("missing")]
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


def gate_evidence(brief: Path, scratch: Path, backend: str, plugin_roots=None, resolve_key=None) -> dict:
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
            _codex_fire(scratch.resolve())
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
        verdict = gate_evidence(brief, Path(args.scratch), args.backend, roots)
    elif args.cmd == "scout":
        verdict = gate_scout(brief, Path(args.scratch), projects_root(args.projects_root), roots)
    else:
        verdict = gate_synthesis(brief, Path(args.synthesis), roots)
    sys.stdout.write(json.dumps(verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
