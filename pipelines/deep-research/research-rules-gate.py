"""Research-rules gate: the installed plugins' research rules, applied to one repo research run.

`brief --stage S --brief <file>` prints the rules the applicable overlays add to stage S ("rules: none" when no
overlay applies; "rules: unknown -- <error>" and exit 1 when the brief or its **Path:** does not resolve).
`scout --brief <scope.md> --scratch <dir>` answers "did each chunk's scout call the overlay's required tool
families, keep a byte-exact `.prev` copy of any inventory they overwrote, and delete or move no inventory?"
from the scouts' transcripts. `scout-gate` (same arguments) adds the inventory line-count check and prints
{ok, failed, remedy, checks, stdout}, where `failed` names the chunks to re-scout. `evidence --brief <scope.md> --scratch <dir> --backend <name>` answers, before
any scout runs, "will `scout` be able to read this fire's scouts?", and takes this fire's backup of the chunk
inventories, ok:false when it cannot. `synthesis --brief <scope.md> --synthesis <file>` answers "does the
synthesis end with the declared sections?". A passing `scout` also leaves a per-chunk inventory proof in the scratch dir,
which a later fire needs to carry that scout; it is refused if any writer of that chunk in that fire lost, lossily copied,
deleted or moved the inventory, or left a copy that cannot be checked. The three gates print one JSON object {ok, rules, failed, remedy,
checks, gate}, where `gate` is {path, sha256} of this script as it ran, and always exit 0 on a decided result; the calling stage reads `ok`. Unreadable input is ok:false,
never a pass. No overlay applying is ok:true with rules "none", except that `scout` still fails a chunk whose
inventory its transcripts show overwritten without a `.prev` copy.

For stage scout, rescout or stub over a scope whose Chunks table has a Scout column, `brief` also needs
`--key` and `--scratch`: it reuses the fire backup `evidence` took (or takes it when there is none), takes the
writer's own backups (`research_inventory_capture`), appends the writer's `## Your assignment` block, and on any
failure prints nothing on stdout, `no brief: <reason>` on stderr and exits 1.
For a scratch folder with a Codex fire or a pipeline-research name, the scout checks then judge each chunk a
writer wrote against the receipt of the keyed brief that owns the chunk and ran before that write: that
receipt's pre-image replaces a missing worker copy.
"""

from __future__ import annotations

import argparse
import ctypes
import fnmatch
import hashlib
import json
import math
import os
import re
import shlex
import struct
import sys
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import research_inventory_capture as capture_mod  # noqa: E402
import research_rules_layer as layer_mod  # noqa: E402

CHUNKS = "ABCD"
MIN_INVENTORY_LINES = 30
_MISSING = "inventory is missing"
_UNBOUND = "no run-bound scout wrote this inventory"
_UNNAMED = "no scout transcript names this chunk's inventory"
_ABSENT_UNBOUND = "the chunk's first writer ran no keyed brief, and no inventory existed before it"
# Findings that lose nothing, so `scout-gate` re-scouts the chunk instead of halting.
_RESCOUTABLE = (_MISSING, _UNBOUND, _UNNAMED, _ABSENT_UNBOUND)
# Findings no re-scout can undo.
_NO_CAPTURE = "no-stage-capture"
_NOT_ASSIGNED = "not-assigned"
_INCOMPLETE = "capture-incomplete"
_CAPTURE_STAGES = ("scout", "rescout", "stub")
_BRIEF_CALL = re.compile(
    r"""research-rules-gate\.py["']?[ \t]+brief\b((?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|[^\s;&|<>()"']+)+)*)""")
_ARGUMENT = re.compile(r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s"']+)+""")
_ASSIGNMENT = re.compile(r"^## Your assignment\n\nstage: (\w+)\nkey: (\S+)$", re.M)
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


def _no_families_reason(layers: list[dict], unmatched: list[dict]) -> str:
    """Why no scout tool family is required of this run."""
    if layers:
        names = ", ".join(layer["plugin"] for layer in layers)
        return f"research rules apply ({names}) but declare no scout tool families"
    if not unmatched:
        return f"no research rules apply: no rules file ({layer_mod.DECLARATION}) found among the installed plugins"
    found = "; ".join(f"{u['file']} did not match this repo (triggers: {', '.join(u['triggers'])})"
                      for u in unmatched)
    return f"no research rules apply: {found}"


def _resolve(brief: Path, plugin_roots, resolve_key) -> tuple[list[dict], list[dict], dict | None]:
    """`(layers, unmatched, error_verdict)` for the brief's target repo."""
    repo, err = target_repo(brief)
    if repo is None:
        return [], [], {"ok": False, "rules": "unknown", "failed": [], "remedy": [err], "checks": {}}
    found = layer_mod.read_layers(repo, plugin_roots, resolve_key)
    if found["issues"]:
        remedy = [f"fix the research rules declaration: {i}" for i in found["issues"]]
        return found["layers"], found["unmatched"], _verdict(False, found["layers"], remedy, {"issues": found["issues"]})
    return found["layers"], found["unmatched"], None


def projects_root(override=None) -> Path:
    """Transcript root: the override, else the harness config dir (`CLAUDE_CONFIG_DIR`, else home/.claude)."""
    if override:
        return Path(override)
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


_WRITE_TOOLS = {"Write", "Edit", "MultiEdit"}
_SHELL_TOOLS = {"Bash", "PowerShell"}
_TOKEN = r"(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)"
_ASSIGN = re.compile(r"(?:^|[\s;&(])(\w+)=" + _TOKEN)
_FOR = re.compile(r"\bfor\s+(\w+)\s+in\s+([^;\n]+?)\s*[;\n]\s*do\b")
_CD = re.compile(r"(?:^|[\s;&(])cd\s+" + _TOKEN)
_PS_FOREACH = re.compile(r"\bforeach\s*\(\s*\$(\w+)\s+in\s+(?:@\()?([^()\n]+?)\s*\)", re.I)
# `do` and `done` in command position, to tell whether a loop has closed.
_DO = re.compile(r"(?:^|[;\n])[ \t]*do\b")
_DONE = re.compile(r"(?:^|[;\n])[ \t]*done\b")
_SHELL_TARGETS = [
    re.compile(r"(?<![\d&])>>?\s*" + _TOKEN),
    re.compile(r"\btee\s+(?:-a\s+)?" + _TOKEN),
    re.compile(r"\b(?:cp|mv)\s+(?:-\S+\s+)*(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|]+)\s+" + _TOKEN),
    re.compile(r"\b(?:Set-Content|Add-Content|Out-File)\s+(?:-(?:Path|FilePath|LiteralPath)\s+)?" + _TOKEN, re.I),
    re.compile(r"\b(?:Copy-Item|cpi|cp)\b[^\n;|]*?\s-Destination\s+" + _TOKEN, re.I),
    re.compile(r"\b(?:Copy-Item|cpi)\s+(?:-(?:Path|LiteralPath)\s+)?(?:\"[^\"]*\"|'[^']*'|[^\s;|\"'-][^\s;|]*)\s+(?!-)"
               + _TOKEN, re.I),
]
# A byte copy: the verb in command position, and only arguments that leave the destination a separate byte copy
# (no link flags, no third operand, no `-c`: a clone replaces the file, so an overwrite would read as new).
_COPY_VERB = re.compile(r"(cp|Copy-Item|cpi)(?=[ \t])", re.I)
_COMMAND_START = re.compile(r"(?:^|[;&|\n({]|\b(?:do|then|else)[ \t])[ \t]*(?:[\w./]*/)?$")
_COPY_ARG = re.compile(r"""[ \t]+((?:"[^"\n]*"|'[^'\n]*'|\$\([^()\n]*\)|\$\{\w+\}|[^\s;&|<>(),'"{}])+)""")
_COPY_END = re.compile(r"[ \t\r]*(?:$|[;&|\n)}#]|\d*>)")
_CP_FLAG = re.compile(r"-[afpvX]+|--(?:(?:archive|force|verbose|preserve(?:=[\w,]+)?))?")
_PS_PARAMS = {"-path": "source", "-literalpath": "source", "-destination": "destination"}
_PS_SWITCHES = {"-force", "-passthru", "-verbose", "-confirm:$false"}
_APPENDING = re.compile(r">>|tee\s+-a\s|Add-Content", re.I)
_VAR = re.compile(r"\$\{(\w+)\}|\$(\w+)")
_HEREDOC = re.compile(r"(<<-?[ \t]*(['\"]?)(\w+)\2[^\n]*\n).*?^[ \t]*\3[ \t]*$", re.M | re.S)
_HERE_STRING = re.compile(r"@(['\"])\n.*?\n\1@", re.S)
_REMOVE_VERB = re.compile(
    r"(?:^|[;&|\n({]|\b(?:do|then|else)[ \t])[ \t]*(?:(?:sudo|command|git)[ \t]+)?(?:[\w./]*/)?"
    r"(rm|unlink|del|erase|ri|Remove-Item|mv|move|mi|ren|Move-Item|Rename-Item)(?=[ \t])", re.I
)
_MOVE_VERBS = {"mv", "move", "mi", "ren", "move-item", "rename-item"}
_WORD = r"""(?:"[^"\n]*"|'[^'\n]*'|\$\{\w+\}|[^\s;&|<>(),'"{}])+"""
_REDIRECT = re.compile(r"[ \t]*\d*(?:>>?|<)[ \t]*&?(?:" + _WORD + r")?")
_ARG = re.compile(r"[ \t]*,?[ \t]*(" + _WORD + r")")
_PS_ASSIGN = re.compile(r"\$(\w+)[ \t]*=[ \t]*(\"[^\"\n]*\"|'[^'\n]*')")
# An in-place edit leaves the bytes unknown, so earlier content must not be compared against a copy.
_IN_PLACE = re.compile(r"\b(?:sed|perl)[ \t]+-\w*i\b([^\n]*)")
_FIND = re.compile(r"\bfind[ \t]+" + _TOKEN + r"([^\n;|]*)")
_FIND_NAME = re.compile(r"-i?name[ \t]+" + _TOKEN)
_FIND_REMOVES = re.compile(r"[ \t]-delete\b|-exec(?:dir)?[ \t]+(?:\S*/)?(?:rm|unlink|mv)\b")
_XARGS_REMOVE = re.compile(r"\bxargs\b(?:[ \t]+-\S+(?:[ \t]+\{\})?)*[ \t]+(?:\S*/)?(?:rm|unlink|mv)\b")
_PYTHON = re.compile(r"\b(?:python[\d.]*|py)\b")
_PY_REMOVALS = (
    re.compile(r"\b(?:os\.(?:remove|unlink|rename|replace)|shutil\.move)\(\s*r?(['\"])(.+?)\1"),
    re.compile(r"\bPath\(\s*r?(['\"])(.+?)\1\s*\)\.(?:unlink|rename|replace)\("),
)
_GLOB = re.compile(r"[*?\[]")
# A command that prints one whole file, so its output shows the file's text. `sed -n 1,Np` is one only
# when the output stops short of N lines.
_GC_FLAG = r"(?:[ \t]+-(?:Raw|Encoding[ \t]+\w+))*"
_SHOW_FILE = re.compile(
    r"(?:cat|(?P<gc>Get-Content)" + _GC_FLAG + r"(?:[ \t]+-(?:LiteralPath|Path))?"
    r"|sed[ \t]+-n[ \t]+(?P<q>[\"']?)(?:1,(?P<end>\d+|\$))?p(?P=q))"
    r"[ \t]+(?P<file>" + _TOKEN[1:-1] + r")(?(gc)" + _GC_FLAG + r")", re.I)
_CUT_OUTPUT = re.compile(r"\d+ (?:tokens|chars|lines) truncated|\[\.\.\. omitted \d+|<persisted-output>")
_POSIX_WRAPPER = re.compile(r"^(?:\S*/)?(?:ba|z)?sh\s+-l?c\s+")
_READ_LINE = re.compile(r"\s*(\d+)(?:\t|→)(.*)")


def _unquote(token: str) -> str:
    return token[1:-1] if len(token) > 1 and token[0] == token[-1] and token[0] in "\"'" else token


def _shell_writes(command: str) -> list[str]:
    return [path for _, path, _, _ in _shell_write_events(command)]


def _copy_source(command: str, start: int, destination: str) -> "str | None":
    """The source word of the byte-copy command at `start` writing `destination`, or None when it is not one."""
    verb = _COPY_VERB.match(command, start)
    if not verb or not _COMMAND_START.search(command[:start]):
        return None
    words, pos = [], verb.end()
    while not _REDIRECT.match(command, pos) and (arg := _COPY_ARG.match(command, pos)):
        words.append(arg.group(1))
        pos = arg.end()
    if not _COPY_END.match(command, pos):
        return None
    named: dict[str, str] = {}
    positional: list[str] = []
    rest = iter(words)
    for word in rest:
        if word.lower() in _PS_PARAMS:
            named[_PS_PARAMS[word.lower()]] = next(rest, "")
        elif word.lower() in _PS_SWITCHES or (verb.group(1) == "cp" and _CP_FLAG.fullmatch(word)):
            continue
        elif word.startswith("-"):
            return None
        else:
            positional.append(word)
    source = named.get("source") or (positional.pop(0) if positional else None)
    target = named.get("destination") or (positional.pop(0) if positional else None)
    if positional or not source or not target or not _unquote(target).startswith(_unquote(destination)):
        return None
    return _unquote(source)


def _shell_write_events(command: str) -> list[tuple[int, str, bool, "str | None"]]:
    """`(position, path, appends, copy_source)` in command order for the paths a shell command writes through
    a redirect, tee, cp/mv/Copy-Item destination or *-Content/Out-File. `copy_source` is set only for a
    byte-copy command (never `mv`).

    Trap: scouts write their inventory with `printf > $D/A-inventory.md` and `cat >> ...` far more
    often than with Write, so a gate reading only Write calls finds no scout at all. Simple
    `NAME=value` assignments, `for v in a b; do` loop items and `cd` bases are expanded; anything
    subtler is left unexpanded and simply fails to match.
    """
    expand = _expander(command, {name: _unquote(val) for name, val in _PS_ASSIGN.findall(command)})
    # Heredoc and here-string bodies blanked in place: a copy written there is text, not a command.
    code = command
    for pattern in (_HEREDOC, _HERE_STRING):
        code = pattern.sub(lambda m: " " * len(m.group(0)) if pattern is _HERE_STRING
                           else m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), code)
    out: list[tuple[int, str, bool, "str | None"]] = []
    matches = sorted((m for pattern in _SHELL_TARGETS for m in pattern.finditer(command)), key=lambda m: m.start())
    for match in matches:
        head = match.group(0)
        appends = bool(_APPENDING.match(head)) or (head.lower().startswith("out-file")
                                                   and bool(re.match(r"[^\n;|]*-append", command[match.end():], re.I)))
        targets = expand(_unquote(match.group(1)))
        word = _copy_source(code, match.start(), match.group(1))
        sources: list = expand(word) if word else [None]
        if len(sources) != len(targets):
            sources = sources * len(targets) if len(sources) == 1 else [None] * len(targets)
        out += [(match.start(), t, appends, s) for t, s in zip(targets, sources)]
    return out


def _expander(command: str, env: "dict[str, str] | None" = None) -> Callable[[str], list[str]]:
    """A function giving every path a shell word of `command` may name."""
    env = {**(env or {}), **{name: _unquote(val) for name, val in _ASSIGN.findall(command)}}
    loops = {var: [_unquote(item) for item in items.split()] for var, items in _FOR.findall(command)}
    bases = [_unquote(d) for d in _CD.findall(command)]

    def expand(word: str) -> list[str]:
        target = _VAR.sub(lambda m: env.get(m.group(1) or m.group(2), m.group(0)), word)
        expanded = [target]
        for var, items in loops.items():
            if re.search(r"\$\{?" + var + r"\b", target):
                expanded = [re.sub(r"\$\{" + var + r"\}|\$" + var + r"\b", item, t) for t in expanded for item in items]
        out = []
        for t in expanded:
            out.append(t)
            if not re.match(r"^(?:[\\/~]|[A-Za-z]:)", t):
                out += [f"{base.rstrip('/')}/{t}" for base in bases]
        return out

    return expand


def _shell_removals(command: str) -> list[str]:
    """The paths or globs a shell command deletes, or moves or renames away.

    Heredoc bodies are not commands, except as the source of a python run.
    """
    raw = command
    command = _HERE_STRING.sub("", _HEREDOC.sub(r"\1", command)).replace("\\\n", " ")
    expand = _expander(command, {name: _unquote(val) for name, val in _PS_ASSIGN.findall(command)})
    out: list[str] = []
    for verb in _REMOVE_VERB.finditer(command):
        words, pos = [], verb.end()
        while True:
            if redirect := _REDIRECT.match(command, pos):
                pos = redirect.end()
                continue
            arg = _ARG.match(command, pos)
            if arg is None or arg.group(1).startswith("#"):
                break
            words.append(arg.group(1).replace('"', "").replace("'", ""))
            pos = arg.end()
        sources, destination = [], False
        for i, word in enumerate(words):
            if word.lower() == "-destination":
                destination = True
            elif not word.startswith("-") and (i == 0 or words[i - 1].lower() != "-destination"):
                sources.append(word)
        if verb.group(1).lower() in _MOVE_VERBS and not destination:
            sources = sources[:-1]
        out += [path for word in sources for path in expand(word)]
    words = _indirect_removals(command)
    if _PYTHON.search(command):
        words += [m.group(2) for pattern in _PY_REMOVALS for m in pattern.finditer(raw)]
    return out + [path for word in words for path in expand(word)]


def _find_targets(match: re.Match) -> list[str]:
    base = _unquote(match.group(1)).rstrip("/")
    names = [_unquote(n) for n in _FIND_NAME.findall(match.group(2))] or ["*"]
    return [name if base == "." else f"{base}/{name}" for name in names]


def _indirect_removals(command: str) -> list[str]:
    """What `find -delete`/`-exec rm` and `find|ls|echo ... | xargs rm` remove."""
    out = [t for m in _FIND.finditer(command) if _FIND_REMOVES.search(m.group(2)) for t in _find_targets(m)]
    for line in re.split(r"[\n;]|&&|\|\|", command):
        stages = line.split("|")
        for feeder, stage in zip(stages, stages[1:]):
            if not _XARGS_REMOVE.search(stage):
                continue
            if found := _FIND.search(feeder):
                out += _find_targets(found)
            elif listed := re.match(r"\s*(?:ls|echo|printf)\b(.*)", feeder):
                out += [_unquote(w) for w in re.findall(_TOKEN, listed.group(1)) if not w.startswith("-")]
    return out


def _shown_file(command: str, output) -> list[tuple]:
    """The "read" event of a command that printed one whole file."""
    match = _SHOW_FILE.fullmatch(command.strip())
    if not match or not isinstance(output, str) or _CUT_OUTPUT.search(output):
        return []
    end = match.group("end")
    if end and end != "$" and len(output.splitlines()) >= int(end):
        return []
    if match.group("gc"):
        output = output.replace("\r\n", "\n").removesuffix("\n")
    return [(_unquote(match.group("file")), "read", output, None)]


def _written_paths(path: Path) -> str:
    """Every file path the transcript's file-writing calls target, newline-joined: Write/Edit/MultiEdit
    `file_path`s plus the targets of Bash/PowerShell writes, deletes and moves.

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
                        paths += _shell_writes(args["command"]) + _shell_removals(args["command"])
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


def _tool_counts(path: Path, wanted: set[str], repo: "str | None" = None,
                 refused_calls: "dict[Path, int] | None" = None) -> dict[str, int]:
    """Attempts per wanted tool name: every `tool_use` block counts, whatever its tool_result.

    With `repo` set (an out-of-tree target), only calls whose `repo` argument names it count.
    `refused_calls[path]` receives how many of the counted calls have an error result.
    """
    counts: dict[str, int] = {}
    counted: list = []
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
                    if block.get("type") == "tool_result" and block.get("is_error"):
                        errored.add(block.get("tool_use_id"))
                    elif block.get("type") == "tool_use" and block.get("name") in wanted:
                        arg = (block.get("input") or {}).get("repo")
                        if repo is not None and not (isinstance(arg, str) and _repo_name(arg) == _repo_name(repo)):
                            continue
                        counts[block["name"]] = counts.get(block["name"], 0) + 1
                        counted.append(block.get("id"))
    except OSError:
        pass
    if refused_calls is not None:
        refused_calls[path] = sum(1 for call in counted if call is not None and call in errored)
    return counts


def _label_refused(entry: dict, counts: dict[str, int], refusals: int) -> None:
    """Label a chunk entry whose counted required searches were all refused or errored."""
    attempts = sum(counts.values())
    if attempts and refusals == attempts:
        entry["refused_searches"] = {"label": "all required searches refused or errored",
                                     "attempts": attempts, "refusals": refusals}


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
    hits = [p for p, text in transcripts
            if any(n in text for n in needles)
            or any(_GLOB.search(line) and _covers(line, needles) for line in text.split("\n"))]
    return sorted(hits, key=lambda p: (p.stat().st_mtime, str(p)))


def chunk_transcript(chunk: str, scratch: Path, transcripts: list[tuple[Path, str]]) -> Path | None:
    """The newest transcript that writes `<scratch>/<chunk>-inventory.md`."""
    writers = _chunk_writers(chunk, scratch, transcripts)
    return writers[-1] if writers else None


# An event is `(target, kind, new, old)`: kind is "truncate", "append", "edit", "copy" (a byte-copy command;
# old is its source path), "delete" (removed or moved away) or "read" (new is the whole file as shown, which
# does not witness its bytes; old is `_TRIMMED` when the harness also trimmed trailing whitespace); new/old
# are otherwise None when the transcript does not carry the bytes (a shell write or a Codex file change).
_TRIMMED = "trimmed"


def _read_text(content) -> "str | None":
    """The file text a whole-file Read result shows (`cat -n` prefix stripped), else None."""
    if isinstance(content, list):
        content = "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(content, str):
        return None
    lines = content.split("\n\n<system-reminder>")[0].removesuffix("\n").split("\n")
    out = []
    for number, line in enumerate(lines, 1):
        m = _READ_LINE.fullmatch(line.removesuffix("\r"))
        if not m or int(m.group(1)) != number:
            return None
        out.append(m.group(2))
    return "\n".join(out)


def _claude_events(path: Path) -> list[tuple]:
    """The events of a Claude transcript in call order, leaving out calls that errored."""
    calls: list[dict] = []
    errored: set = set()
    results: dict = {}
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
                    elif block.get("type") == "tool_result":
                        results[block.get("tool_use_id")] = block.get("content")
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
        elif name == "Read" and isinstance(target, str) and not {"offset", "limit", "pages"} & args.keys():
            if (text := _read_text(results.get(block.get("id")))) is not None:
                events.append((target, "read", text, None))
        elif name in _SHELL_TOOLS and isinstance(args.get("command"), str):
            output = results.get(block.get("id"))
            if isinstance(output, list):
                output = "".join(b.get("text", "") for b in output if isinstance(b, dict) and b.get("type") == "text")
            if isinstance(output, str):
                output = output.split("\n\n<system-reminder>")[0]
            events += [(t, kind, new, _TRIMMED) for t, kind, new, _ in _shown_file(args["command"], output)]
            # A keyed brief counts only when the output shows that key's own assignment block, with its stage.
            stages: dict[str, str] = {}
            if isinstance(output, str):
                for stage, key in _ASSIGNMENT.findall(output.replace("\r\n", "\n")):
                    stages.setdefault(key, stage)
            events += [(t, kind, new, stages[new[0]]) if kind == "brief" else (t, kind, new, old)
                       for t, kind, new, old in _command_events(args["command"]) if kind != "brief" or new[0] in stages]
    return events


def _brief_events(command: str) -> list[tuple[int, tuple]]:
    """`(position, ("", "brief", (key, scratch), None))` for each key each keyed brief command of `command` runs.

    A `$var` key takes its latest binding before the call: the items of a `for var in` or `foreach ($var in ...)`
    loop (only the last item once a `for` loop has closed), or the assigned value. A single-quoted key is literal.
    A key that cannot be worked out yields nothing.
    """
    code = command.replace("\\\n", "  ")
    for pattern in (_HEREDOC, _HERE_STRING):
        code = pattern.sub(lambda m: " " * len(m.group(0)) if pattern is _HERE_STRING
                           else m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), code)
    expand = _expander(command, {name: _unquote(val) for name, val in _PS_ASSIGN.findall(command)})
    # `(position, name, loop-body start or None, value)`; a loop's value is its space-separated items.
    bindings = sorted(
        [(m.start(1), m.group(1), None, m.group(2)) for p in (_ASSIGN, _PS_ASSIGN) for m in p.finditer(code)]
        + [(m.start(1), m.group(1), m.end(), m.group(2)) for m in _FOR.finditer(code)]
        + [(m.start(1), m.group(1), m.end(), " ".join(i.strip() for i in m.group(2).split(",")))
           for m in _PS_FOREACH.finditer(code)],
        key=lambda b: b[0])
    out = []
    for call in _BRIEF_CALL.finditer(code):
        words = _ARGUMENT.findall(call.group(1))
        options = {}
        for i, word in enumerate(words):
            name, eq, value = word.partition("=")
            if name in ("--key", "--scratch"):
                options[name] = value if eq else (words[i + 1] if i + 1 < len(words) else "")
        raw_key, scratch_word = options.get("--key", ""), _unquote(options.get("--scratch", ""))
        if _unquote(raw_key) and scratch_word:
            keys = [_unquote(raw_key)]
            if not raw_key.startswith("'") and (var := _VAR.fullmatch(keys[0])):
                name = var.group(1) or var.group(2)
                ran = [b for b in bindings if b[1] == name and b[0] < call.start()]
                keys, closed = [], False
                if ran:
                    _, _, body, value = ran[-1]
                    keys = [value] if body is None else value.split()
                    if body is not None:
                        inside = code[body:call.start()]
                        closed = len(_DONE.findall(inside)) > len(_DO.findall(inside))
                # One run-time item makes the whole list unknown: `$(cat f)` splits into words like `f)`.
                keys = [] if any(map(_runtime_named, keys)) else [_unquote(key) for key in keys]
                if closed:
                    keys = keys[-1:]
            scratch = expand(scratch_word)[0]
            out += [(call.start(), ("", "brief", (key, scratch), None)) for key in keys]
    return out


def _command_events(command: str) -> list[tuple]:
    writes = [(pos, (t, "copy" if source else "append" if a else "truncate", None, source))
              for pos, t, a, source in _shell_write_events(command)]
    writes += _brief_events(command)
    expand = _expander(command)
    writes += [(m.start(), (t, "append", None, None)) for m in _IN_PLACE.finditer(command)
               for word in re.findall(_TOKEN, m.group(1)) for t in expand(_unquote(word))]
    events = [event for _, event in sorted(writes, key=lambda w: w[0])]
    return events + [(t, "delete", None, None) for t in _shell_removals(command)]


def _entries(text: str) -> set[str]:
    """What an inventory text holds beyond the header stub: its `###` headings, else its other lines."""
    lines = [line.strip() for line in text.splitlines()]
    heads = {line for line in lines if line.startswith("### ")}
    return heads or {line for line in lines
                     if line and not line.startswith("# ") and line != "_Entries appended below._"}


_LOST = "overwritten without a prior .prev copy"
_LOSSY = "lossy"
_DELETED = "deleted"
_UNPROVEN = "preimage-unproven"
_IN_SESSION = "in-session"


def _names(target: str, needles: set[str]) -> bool:
    return any(n in "/" + _slashes(target) for n in needles)


def _removed(chunk: str, scratch: Path, events: list[tuple]) -> bool:
    """True when the events delete or move away `<chunk>-inventory.md` itself."""
    needles = _needles(scratch, f"{chunk}-inventory.md")
    return any(kind == "delete" and _covers(target, needles) for target, kind, _, _ in events)


def _covers(target: str, needles: set[str]) -> bool:
    """True when the path or glob `target` names one of the `needles` files itself."""
    path = "/" + _slashes(target)
    if not _GLOB.search(path):
        return path.endswith(tuple(needles))
    parts = path.split("/")
    for needle in needles:
        wanted = needle.lstrip("/").split("/")
        if len(parts) >= len(wanted) and all(map(fnmatch.fnmatchcase, wanted, parts[-len(wanted):])):
            return True
    return False


def _proof_sha(chunk: str, scratch: Path, transcript: Path) -> "str | None":
    """The inventory sha a gate proof recorded for the scout `transcript`, else None."""
    for path in scratch.resolve().glob(f"{chunk}-scout-proof.*.json"):
        try:
            proof = _read_object(path)
        except (OSError, RuntimeError, ValueError):
            continue
        if proof.get("transcript") == str(transcript) and isinstance(proof.get("sha256"), str):
            return proof["sha256"]
    return None


def _writer_losses(chunk: str, scratch: Path, legs: list[list[tuple]], paths: list[Path],
                   first: int = 0, proven: "dict[Path, bytes] | None" = None) -> list[tuple[Path, str]]:
    """`(writer, reason)` in order for every writer from index `first` that deleted or moved the inventory,
    or changed it without its own proven byte-exact `.prev` of the bytes the writers before it left.

    `legs[i]` are the events of `paths[i]`, oldest first; writers before `first` only supply the preimage.
    A later writer's copy never clears a loss. `proven` holds, per writer with a stage capture of this chunk,
    the pre-image bytes its receipt records (empty when no inventory existed).
    """
    out = []
    for i in range(first, len(legs)):
        until = _mtime(paths[i]) if i + 1 < len(legs) else float("inf")
        reason = _overwrote_without_prev(chunk, scratch, legs[:i], legs[i], paths[:i], until, paths[i],
                                         (proven or {}).get(paths[i]))
        if reason:
            out.append((paths[i], reason))
    return out


def _headline(losses: list[tuple[Path, str]]) -> str:
    return _DELETED if any(reason == _DELETED for _, reason in losses) else losses[0][1]


def _leaf(target: str) -> str:
    return target.replace("\\", "/").rsplit("/", 1)[-1]


def _prev_names(events: list[tuple], needles: set[str]) -> set[str]:
    """Lowercased leaves of the `.prev` paths the events name, as a target or as a copy's source."""
    return {_leaf(path).lower() for target, kind, _, old in events
            for path in ((target, old) if kind == "copy" else (target,)) if _names(path, needles)}


def _runtime_named(name: str) -> bool:
    """True when the name was built at run time (`$(date ...)`, `$stamp`), so it is not the name on disk."""
    return "$" in name or "`" in name


_ADDED_TIME = 0x10000000  # macOS ATTR_CMN_ADDEDTIME
_BIRTH_TIME = 0x800  # Linux STATX_BTIME


def _added_time(path: Path) -> "float | None":
    """macOS: when `path` was added to its directory."""
    attrs = struct.pack("=HH5I", 5, 0, _ADDED_TIME, 0, 0, 0, 0)
    out = ctypes.create_string_buffer(32)
    if ctypes.CDLL(None).getattrlist(os.fsencode(path), attrs, out, len(out), 0):
        return None
    _, seconds, nanos = struct.unpack_from("=Iqq", out.raw)
    return seconds + nanos / 1e9


def _statx_birth(path: Path) -> "float | None":
    """Linux: the filesystem's birth time, None where the libc or filesystem has none."""
    out = ctypes.create_string_buffer(256)
    statx = getattr(ctypes.CDLL(None), "statx", None)
    if statx is None or statx(-100, os.fsencode(path), 0, _BIRTH_TIME, out):  # -100: AT_FDCWD
        return None
    if not struct.unpack_from("=I", out.raw)[0] & _BIRTH_TIME:
        return None
    seconds, nanos = struct.unpack_from("=qI", out.raw, 80)  # stx_btime
    return seconds + nanos / 1e9


def _born(path: Path) -> float:
    """When the file at `path` was created, kept across an in-place overwrite; minus infinity when the
    platform cannot tell, so it never postdates a known time.
    """
    # Never mtime, POSIX ctime or macOS st_birthtime: `cp -p` sets or carries each of them.
    try:
        if os.name == "nt":
            stat = path.stat()
            born = getattr(stat, "st_birthtime", stat.st_ctime)
        else:
            born = _added_time(path) if sys.platform == "darwin" else _statx_birth(path)
    except OSError:
        born = None
    return float("-inf") if born is None else born


def _started(transcript: Path) -> "float | None":
    """When the writer of `transcript` started: a Codex `stdout.jsonl` is created at launch and carries no
    times; otherwise the first timestamped record. None when neither says.
    """
    if transcript.name == "stdout.jsonl":
        return _born(transcript)
    try:
        with transcript.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"timestamp"' not in line:
                    continue
                try:
                    stamp = json.loads(line)["timestamp"]
                    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    except OSError:
        pass
    return None


def _created(path: Path, earlier_names: set[str], since: "float | None") -> bool:
    """True when `path` is a file no earlier event named, born after `since`. An unknown `since` refuses."""
    return (since is not None and since > float("-inf") and path.is_file()
            and path.name.lower() not in earlier_names and _born(path) > since)


def _own_copies(chunk: str, scratch: Path, target: str, earlier_names: set[str], since: "float | None",
                until: float) -> list[Path]:
    """The `.prev` files on disk that `target` names and this writer created.

    A run-time name matches by glob: only files that appeared before `until` (the writer's end, when a
    later writer exists).
    """
    name = _leaf(target)
    if not _runtime_named(name):
        named = scratch / name
        return [named] if not capture_mod.is_stage_copy(name) and _created(named, earlier_names, since) else []
    found = sorted(scratch.glob(f"{chunk}-inventory.prev-*"))
    return [p for p in found if not capture_mod.is_stage_copy(p.name)
            and _created(p, earlier_names, since) and _born(p) <= until]


def _recopied(rest: list[tuple], name: str, inventory: set[str]) -> bool:
    """True when later events write over the `.prev` called `name` with anything but the same preimage."""
    if _runtime_named(name):
        return False
    changed = False
    for target, kind, _, old in rest:
        if kind in ("read", "delete"):
            continue
        if _names(target, inventory):
            changed = True
        elif _leaf(target).lower() == name.lower():
            if changed or kind != "copy" or not _covers(old, inventory):
                return True
    return False


def _lossy_copy(copies: list[Path], new, witness: "str | bytes | None", sha) -> "bool | None":
    """True when no `.prev` in `copies` equals the witnessed preimage byte for byte, False when one does,
    None when there is no witness or nothing to compare.

    `witness` is text an earlier write call carried; `sha` is a gate proof's digest, used when there is none.
    `new` stands in for a copy that is no longer on disk.
    """
    if witness is None and sha is None:
        return None
    try:
        found = [p.read_bytes() for p in copies]
    except OSError:
        return None
    if not found and new is not None:
        found = [new.encode("utf-8")]
    if not found:
        return None
    if witness is None:
        return not any(hashlib.sha256(data).hexdigest() == sha for data in found)
    return (witness if isinstance(witness, bytes) else witness.encode("utf-8")) not in found


def _rewritten(text: "str | None", kind: str, new, old) -> "str | None":
    """The inventory text after a write event, None once the transcript no longer carries its bytes."""
    if kind == "truncate":
        return new
    if kind == "edit" and new is not None:
        if not old and not text:
            return new
        if text is not None and old and old in text:
            return text.replace(old, new)
    return None


def _overwrote_without_prev(chunk: str, scratch: Path, earlier: list[list[tuple]], scored: list[tuple],
                            earlier_paths: "list[Path] | None" = None,
                            until: float = float("inf"), own: "Path | None" = None,
                            pre: "bytes | None" = None) -> "str | None":
    """Why the scored scout's handling of `<chunk>-inventory.md` fails, or None.

    "deleted": it deleted or moved the inventory. `_LOST`: it wrote the inventory before copying it while
    earlier transcripts, or its own read, show entries there, or it rewrote its own entries away. An
    earlier write whose bytes are unknown counts as holding entries.

    Its first `.prev` passes only when proven: a byte-copy command from the inventory, run before this
    writer's first inventory write, to a path this writer created, or bytes equal to the preimage (the
    inventory before this writer changed it) as witnessed by an earlier write call or by the proof of the
    last earlier writer. A read witnesses nothing. "lossy": the bytes differ from that witness. `_UNPROVEN`:
    no such proof, whether or not the inventory holds entries. A path is this writer's only when no earlier
    event names it; it is refused when born at or before the earlier writers' end, or before the start its
    own transcript `own` shows, and when neither dates the writer. `until` bounds when a run-time-named copy
    may appear.

    `pre`, the pre-image a stage capture proves, stands in for the missing worker copy: the first-write refusal
    is skipped and `pre`'s entries are exempt from the dropped-entry checks. A lossy worker copy still fails.
    """
    if _removed(chunk, scratch, scored):
        return _DELETED
    exempt = set() if pre is None else _entries(pre.decode("utf-8", "replace"))
    inventory = _needles(scratch, f"{chunk}-inventory.md")
    copy = _needles(scratch, f"{chunk}-inventory.prev-")
    held: set[str] = set()
    unknown = False
    content: str | None = None  # what is known to be there, reads included
    witness: str | None = None  # its exact bytes, from write calls only
    touched = False
    preimage: str | None = None  # `witness` as it stood when this writer first wrote the inventory

    def track(kind: str, new, old) -> None:
        nonlocal content, witness
        if kind == "read":
            if witness is not None and _entries(new) != _entries(witness):
                witness = None
            content = new
            return
        content, witness = _rewritten(content, kind, new, old), _rewritten(witness, kind, new, old)

    def apply(kind: str, new, old) -> None:
        nonlocal held, unknown
        track(kind, new, old)
        if kind == "read":
            return
        if kind == "delete":
            held, unknown = set(), False
        elif kind in ("truncate", "copy"):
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
            if _names(target, inventory):
                apply(kind, new, old)
    foreign = bool(held) or unknown
    earlier_names = {name for events in earlier for name in _prev_names(events, copy)}
    dates = [_mtime(p) for p in earlier_paths or []]
    if own and (start := _started(own)) is not None:
        dates.append(math.nextafter(start, -math.inf))  # a coarse clock ties a birth with the start
    since = max(dates, default=None)
    for i, (target, kind, new, old) in enumerate(scored):
        if kind not in ("read", "delete") and _names(target, copy):
            name = _leaf(target)
            named = earlier_names | _prev_names(scored[:i], copy)
            copies = _own_copies(chunk, scratch, target, named, since, until)
            if kind == "copy" and not touched and not _GLOB.search(old) and _covers(old, inventory):
                if copies and not _recopied(scored[i + 1:], name, inventory):
                    if pre is None:
                        return None
                    continue
            elif pre == b"":
                continue
            else:
                # The write call's own text stands in only for a literal name that left no file behind.
                gone = (not _runtime_named(name) and name.lower() not in named
                        and not (scratch / name).exists()
                        and not any(k == "delete" and _leaf(t) == name for t, k, _, _ in scored[i + 1:]))
                before = pre if pre is not None else preimage if touched else witness
                sha = None
                if before is None and earlier_paths:
                    sha = _proof_sha(chunk, scratch, earlier_paths[-1])
                lossy = _lossy_copy(copies, new if gone else None, before, sha)
                if lossy is not None:
                    if pre is None:
                        return _LOSSY if lossy else None
                    if lossy:
                        return _LOSSY
                    continue
            return _UNPROVEN
        if not _names(target, inventory):
            continue
        if pre is None and kind != "read" and not touched and (foreign or bool(_entries(content or ""))):
            return _LOST
        if kind == "truncate" and new is not None and any(e not in new for e in held - exempt):
            return _LOST
        if kind == "edit":
            gone = {e for e in _entries(old) if e not in new} - exempt
            if gone and (any(e.startswith("### ") for e in gone) or not _entries(new)):
                return _LOST
        if kind != "read" and not touched:
            touched, preimage = True, witness
        apply(kind, new, old)
    return None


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


def _engine_hub_for_root() -> Callable:
    """The engine's `hub_for_root`; a bare interpreter finds the engine through the plugin's resolver."""
    try:
        from coordinator_core.session_hub_path import hub_for_root
    except ImportError:
        sys.path.append(str(Path(__file__).resolve().parents[2] / "bin" / "lib"))
        from cc_invoke import resolve_engine_root

        sys.path.append(str(resolve_engine_root(__file__)))
        from coordinator_core.session_hub_path import hub_for_root
    return hub_for_root


def _fire_registry(repo: Path) -> Path:
    hub_for_root = _engine_hub_for_root()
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
    """The repo and artifact directory of the Codex fire that drove this scratch folder, None for any other."""
    record = _driving_fire(scratch, run_id)
    return None if record is None else _recorded_codex_fire(scratch, record)


def _in_pipeline_folder(scratch: Path) -> bool:
    return (scratch.parent.name == "warp" and scratch.parent.parent.name == "scratch"
            and scratch.name.startswith("pipeline-research-"))


def _scratch_fire(scratch: Path, run_id: "str | None" = None) -> "tuple[str, float | None]":
    """`(fire id, start time)` of the fire driving `scratch`, on every backend.

    With no fire record the id is `session-<run>`, `run` being the newest emitted script among the folder's
    own run and the re-emits declaring it. The start is the record's `started_at`, else that script's mtime.
    """
    record = _driving_fire(scratch, run_id)
    runs = [scratch.name, *_declaring_runs(scratch)]
    if record is not None:
        fire = record.get("fire_id")
        if (not isinstance(fire, str) or not _FIRE_ID.fullmatch(fire)
                or Path(record.get("repo_root") or "") != scratch.parents[2]):
            raise ValueError("fire registry record does not identify this checkout and a valid fire")
        start = _started_at(record)
        runs = [record.get("run_id"), *runs]
    else:
        start = None
    scripts = [scratch.parent / f"{run}.workflow.mjs" for run in runs if isinstance(run, str)]
    if record is None:
        scripts = sorted((s for s in scripts if s.is_file()), key=_mtime)[-1:]
        fire = "session-" + (scripts[0].name.removesuffix(".workflow.mjs") if scripts else scratch.name)
    if start is None:
        start = next((_mtime(s) for s in scripts if s.is_file()), None)
    return fire, start


def _driving_fire(scratch: Path, run_id: "str | None" = None) -> dict | None:
    """The registry record of the fire that drove this scratch folder, None for an in-session one with none.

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
        return _intake_record(repo, scratch.name, intake)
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
        return found[1]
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
    return outcome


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
    """The write and delete events of one Codex item."""
    kind = item.get("type")
    if kind == "file_change" and item.get("status") == "completed":
        changes = item.get("changes")
        events: list[tuple] = []
        for change in changes if isinstance(changes, list) else []:
            if not isinstance(change, dict) or not isinstance(change.get("path"), str):
                continue
            path, moved = change["path"], change.get("move_path")
            if isinstance(moved, str) and moved != path:
                events += [(path, "delete", None, None), (moved, "truncate", None, None)]
            elif change.get("kind") in ("add", "update"):
                events.append((path, "truncate", None, None))
            elif change.get("kind") == "delete":
                events.append((path, "delete", None, None))
        return events
    if kind == "command_execution" and type(item.get("exit_code")) is int and item["exit_code"] == 0:
        command = item.get("command")
        if isinstance(command, str):
            script = _unwrap(command)
            return _shown_file(script, item.get("aggregated_output")) + _command_events(script)
    return []


def _unwrap(command: str) -> str:
    """The script inside a Codex `pwsh -Command` or `sh -lc` command line."""
    if _POSIX_WRAPPER.match(command):
        try:
            return shlex.split(command)[-1]
        except ValueError:
            return command
    return _unquote(_POWERSHELL_COMMAND.sub("", command, count=1))


def _codex_events(path: Path) -> list[tuple]:
    return [event for item in _codex_items(path) for event in _codex_item_events(item)]


def _codex_transcript(path: Path, wanted: set[str], repo_arg: str | None) -> tuple[list[str], dict[str, int], int]:
    """`(written paths, counted calls per tool, how many of those calls failed or carried an error)`."""
    writes: list[str] = []
    counts: dict[str, int] = {}
    refusals = 0
    for item in _codex_items(path):
        writes += [event[0] for event in _codex_item_events(item) if event[1] not in ("read", "brief")]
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
                if item["status"] == "failed" or item.get("error"):
                    refusals += 1
    return writes, counts, refusals


def _codex_scouts(
    repo: Path, fire: Path, scratch: Path, wanted: set[str], repo_arg: str | None,
    writers: "dict[str, list[Path]] | None" = None, labels: "dict[Path, str] | None" = None,
    refused_calls: "dict[Path, int] | None" = None,
) -> dict[str, tuple[Path, dict[str, int]]]:
    """Per chunk, the last scout of this fire to write its inventory; `writers` collects all of them in order,
    `labels` each scout transcript's engine label, `refused_calls` each transcript's refused counted calls."""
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
            if labels is not None:
                labels[path] = label
            writes, counts, refusals = _codex_transcript(path, wanted, repo_arg)
            if refused_calls is not None:
                refused_calls[path] = refusals
            for raw in writes:
                relative_or_absolute = Path(raw.replace("\\", "/"))
                name = relative_or_absolute.name.lower()
                if _GLOB.search(name):
                    parent = (repo / relative_or_absolute.parent).resolve()
                    named = [t for t in targets if t.parent == parent and fnmatch.fnmatchcase(t.name.lower(), name)]
                elif name in leaves:
                    named = [t for t in [(repo / relative_or_absolute).resolve()] if t in targets]
                else:
                    continue
                for target in named:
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


def _resolves_to(raw: str, scratch: Path) -> bool:
    path = Path(raw.replace("\\", "/")).expanduser()
    try:
        return (path if path.is_absolute() else scratch.parents[2] / path).resolve() == scratch
    except (OSError, RuntimeError, ValueError):
        return False


def _bind(scratch: Path, writers: list[Path], events: Callable[[Path], list[tuple]],
          receipts: "dict[tuple[str, str], dict]",
          labels: "dict[Path, str] | None" = None) -> "dict[Path, dict[str, tuple[str, str] | str]]":
    """Per writer and chunk, the `(stage, key)` of the one keyed brief that owns the chunk, else the finding.

    An owner is a brief the writer ran before its first write to that chunk's inventory, whose receipt
    assigns the chunk. `_NOT_ASSIGNED`: its briefs before that write own only other chunks. `_NO_CAPTURE`:
    none has a receipt, or two keys own the chunk. `labels` gives Codex engine labels, which decide the
    stage; without them the brief's printed block does and each transcript is its own label. A receipt
    claimed under two labels binds neither.
    """
    inventories = {c: _needles(scratch, f"{c}-inventory.md") for c in CHUNKS}
    ran: "dict[Path, dict[str, set]]" = {}
    claims: "dict[tuple[str, str], set[str]]" = {}
    for path in writers:
        briefs: set = set()
        before: "dict[str, set]" = {}
        for target, kind, new, old in events(path):
            if kind == "brief":
                key, raw = new
                if _resolves_to(raw, scratch):
                    stage = old
                    if labels is not None:
                        stage = "rescout" if labels[path].startswith("rescout:") else "scout"
                    briefs.add((stage, key))
            elif kind != "read":
                for chunk, needles in inventories.items():
                    if chunk not in before and _covers(target, needles):
                        before[chunk] = set(briefs)
        # A chunk whose write no event shows takes the briefs run before the first write that one does.
        unseen = min(before.values(), key=len) if before else briefs
        ran[path] = {c: before.get(c, unseen) for c in CHUNKS}
        for claim in set().union(*ran[path].values()):
            claims.setdefault(claim, set()).add(labels[path] if labels is not None else str(path))

    def verdict(chunk: str, briefs: set) -> "tuple[str, str] | str":
        held = [b for b in briefs if b in receipts]
        owners = [b for b in held if chunk in receipts[b]["assigned"]]
        if len(owners) == 1 and len(claims[owners[0]]) == 1:
            return owners[0]
        return _NOT_ASSIGNED if not owners and any(len(claims[b]) == 1 for b in held) else _NO_CAPTURE

    return {path: {c: verdict(c, b) for c, b in chunks.items()} for path, chunks in ran.items()}


def _capture_view(scratch: Path, fire: str) -> "tuple[dict, dict[tuple[str, str], dict]]":
    """The fire's entry-capture state and its verified receipts; an unverifiable receipt makes it incomplete."""
    state = capture_mod.fire_state(scratch, fire)
    receipts = {}
    for stage, key in capture_mod.list_receipts(scratch, fire):
        receipt = capture_mod.read_receipt(scratch, fire, stage, key)
        if receipt is None:
            state = {**state, "state": "incomplete", "reason": f"the {stage}-{key} receipt or its .prev is altered"}
        else:
            receipts[stage, key] = receipt
    return state, receipts


def _capture_findings(
    scratch: Path, fire: str, earlier: "dict[str, list[Path]]", current: "dict[str, list[Path]]",
    events: Callable[[Path], list[tuple]], labels: "dict[Path, str] | None" = None,
) -> "tuple[dict[str, str], dict[str, tuple[str, str]], dict[str, dict[Path, bytes]]]":
    """`(halting, rescout, proven)` for one fire's writers against its stage capture.

    `halting[chunk]` is a finding no re-scout undoes; `rescout[chunk]` is `(finding, remedy)`;
    `proven[chunk]` maps a bound, assigned writer to the pre-image bytes its receipt records.
    """
    proven: "dict[str, dict[Path, bytes]]" = {}
    state, receipts = _capture_view(scratch, fire)
    writers = list(dict.fromkeys(p for c in CHUNKS for p in current.get(c, [])))
    if state["state"] == "incomplete":
        return dict.fromkeys(CHUNKS, _INCOMPLETE), {}, proven
    # A capture no keyed brief has written a receipt against binds no writer.
    if state["state"] == "absent" or not receipts:
        return (dict.fromkeys(CHUNKS, _NO_CAPTURE) if writers else {}), {}, proven
    bound = _bind(scratch, writers, events, receipts, labels)
    halting: "dict[str, str]" = {}
    rescout: "dict[str, tuple[str, str]]" = {}
    for chunk in CHUNKS:
        wrote = current.get(chunk, [])
        covered = False
        for i, path in enumerate(wrote):
            claim = bound[path][chunk]
            if claim == _NO_CAPTURE:
                if state["chunks"][chunk] is None and not earlier.get(chunk) and i == 0:
                    if not any(isinstance(c := bound[p][chunk], tuple) and c[0] == "rescout" for p in wrote[1:]):
                        rescout[chunk] = _ABSENT_UNBOUND, f"Chunk {chunk}: {_ABSENT_UNBOUND} (writer {path})"
                    continue
                halting[chunk] = _NO_CAPTURE
            elif claim == _NOT_ASSIGNED:
                halting[chunk] = _NOT_ASSIGNED
            else:
                prev = receipts[claim]["chunks"][chunk]["prev"]
                try:
                    proven.setdefault(chunk, {})[path] = b"" if prev is None else Path(prev).read_bytes()
                except OSError:
                    halting[chunk] = _INCOMPLETE
                covered = covered or claim[0] != "stub"
        assigned = [key for (stage, key), receipt in receipts.items()
                    if stage != "stub" and chunk in receipt["assigned"]]
        if assigned and not covered and chunk not in halting:
            finding = _UNBOUND if (scratch / f"{chunk}-inventory.md").is_file() else _MISSING
            rescout[chunk] = finding, f"Chunk {chunk}: {finding}; assigned to key {', '.join(sorted(assigned))}"
    return halting, rescout, proven


def _halt_remedy(chunk: str, reason: str, fire: str) -> str:
    why = {
        _NO_CAPTURE: "a writer is not bound to one stage capture of the chunk (no keyed brief before its first "
                     "write of it, two keys that own it, or one key claimed twice)",
        _NOT_ASSIGNED: "a writer wrote a chunk that no key it ran before the write owns",
        _INCOMPLETE: "the stage capture is incomplete or altered",
    }[reason]
    return f"Chunk {chunk}: {why}; a later scout does not clear this, use a new fire (fire {fire}, {reason})"


def _claude_writers(scratch: Path, transcripts: list[tuple[Path, str]], start: "float | None",
                    ) -> "tuple[dict[str, list[Path]], dict[str, list[Path]]]":
    """`(earlier, current)` writers per chunk: a transcript ended before `start` only supplies the preimage."""
    earlier: "dict[str, list[Path]]" = {}
    current: "dict[str, list[Path]]" = {}
    for chunk in CHUNKS:
        for path in _chunk_writers(chunk, scratch, transcripts):
            before = start is not None and _mtime(path) < start
            (earlier if before else current).setdefault(chunk, []).append(path)
    return earlier, current


def _carried_scouts(
    scratch: Path, current: Path, wanted: set[str], repo_arg: str | None,
    writers: "dict[str, list[Path]] | None" = None,
    refused: "dict[str, tuple[str, list[tuple[Path, str]]]] | None" = None,
    refused_calls: "dict[Path, int] | None" = None,
) -> dict[str, tuple[Path, dict[str, int]]]:
    """Per chunk, the newest scout of an earlier fire of this scratch whose proof matches the inventory,
    provided every writer of that chunk in that fire passes `_writer_losses`.

    "Earlier" is a fire record older than the current fire's and, where both records carry `started_at`,
    an earlier start: a record's mtime moves on every rewrite. A fire whose own evidence does not verify
    contributes nothing. The caller still applies the tool floor. `writers` collects every verified
    earlier fire's inventory writers, oldest fire first, proven or not; `refused` collects, per chunk,
    the source fire id and its losses; `refused_calls` collects, per earlier transcript, its refused
    counted calls.
    """
    history: list[tuple[float, dict[str, list[Path]], str]] = []
    seen: set[Path] = set()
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
            if bound is None or bound[1] == current or bound[1] in seen:
                continue
            wrote: dict[str, list[Path]] = {}
            labels: dict[Path, str] = {}
            scouts = _codex_scouts(*bound, scratch, wanted, repo_arg, wrote, labels, refused_calls)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            continue
        seen.add(bound[1])
        history.append((found[0], wrote, bound[1].name, labels))
        for chunk, (transcript, counts) in scouts.items():
            if chunk not in newest or _mtime(transcript) > _mtime(newest[chunk][0]):
                newest[chunk] = transcript, counts, bound[1].name
    history.sort(key=lambda h: h[0])
    if writers is not None:
        for _, wrote, _, _ in history:
            for chunk, paths in wrote.items():
                writers.setdefault(chunk, []).extend(paths)
    # Fires with a stage capture prove their writers' pre-images; the others keep the worker-copy rules.
    proven: dict[str, dict[Path, bytes]] = {}
    before_fire: dict[str, list[Path]] = {}
    for _, wrote, fire_id, labels in history:
        try:
            _, _, found_proven = _capture_findings(scratch, fire_id, before_fire, wrote, _codex_events, labels)
        except (capture_mod.CaptureRefused, OSError, ValueError):
            found_proven = {}
        for chunk, by_path in found_proven.items():
            proven.setdefault(chunk, {}).update(by_path)
        for chunk, paths in wrote.items():
            before_fire.setdefault(chunk, []).extend(paths)
    carried: dict[str, tuple[Path, dict[str, int]]] = {}
    for chunk, (transcript, counts, fire_id) in newest.items():
        prior: list[Path] = []
        for _, wrote, source_id, _ in history:
            if source_id == fire_id:
                break
            prior += wrote.get(chunk, [])
        paths = prior + wrote.get(chunk, [])
        try:
            legs = [_codex_events(p) for p in paths]
            losses = _writer_losses(chunk, scratch, legs, paths, len(prior), proven.get(chunk))
        except (OSError, ValueError):
            losses = [(transcript, "transcript unreadable")]
        if losses:
            if refused is not None:
                refused[chunk] = fire_id, losses
        elif _proven(scratch, chunk, fire_id, transcript):
            carried[chunk] = transcript, counts
    return carried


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


def _unread_capture(scratch: Path, run_id: "str | None") -> "tuple[str, dict[str, str]]":
    """`(fire, halting)` from the capture on disk alone, for when transcripts cannot be read."""
    try:
        fire = _scratch_fire(scratch, run_id)[0]
        state, receipts = _capture_view(scratch, fire)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, capture_mod.CaptureRefused):
        return "unresolved", dict.fromkeys(CHUNKS, _NO_CAPTURE)
    if state["state"] == "incomplete":
        reason = _INCOMPLETE
    else:
        reason = None if state["state"] == "complete" and receipts else _NO_CAPTURE
    return fire, dict.fromkeys(CHUNKS, reason) if reason else {}


def _lost_without_overlay(
    scratch: Path, projects: Path, run_id: "str | None",
) -> "tuple[dict[str, tuple[str, list[tuple[Path, str]]]], str, dict[str, str], dict[str, tuple[str, str]]]":
    """`(lost, fire, halting, rescout)` when no tool floor applies: `lost[chunk]` is `(fire, losses)` for an
    inventory a scout of this fire lost, lossily copied, deleted or left an unproven copy of, and `halting` and
    `rescout` are the stage-capture findings of a Codex or pipeline-research scratch folder.

    No overlay means no scout evidence is owed, so outside those folders unreadable evidence names no chunk.
    """
    scratch_abs = scratch.resolve()
    strict = _in_pipeline_folder(scratch_abs)
    try:
        bound = _codex_fire(scratch_abs, run_id)
        strict = strict or bound is not None
        labels: dict[Path, str] = {}
        earlier: dict[str, list[Path]] = {}
        current: dict[str, list[Path]] = {}
        if bound is None:
            transcripts = _claude_transcripts(scratch, projects)
            if strict:
                fire, start = _scratch_fire(scratch_abs, run_id)
                earlier, current = _claude_writers(scratch, transcripts, start)
            else:
                current = {c: w for c in CHUNKS if (w := _chunk_writers(c, scratch, transcripts))}
            events = _claude_events
        else:
            fire = bound[1].name
            _codex_scouts(*bound, scratch_abs, set(), None, current, labels)
            _carried_scouts(scratch_abs, bound[1], set(), None, earlier)
            events = _codex_events
        halting: dict[str, str] = {}
        rescout: dict[str, tuple[str, str]] = {}
        proven: dict[str, dict[Path, bytes]] = {}
        if strict:
            halting, rescout, proven = _capture_findings(
                scratch_abs, fire, earlier, current, events, labels if bound else None)
        else:
            fire = _IN_SESSION
        judged = _IN_SESSION if bound is None else fire
        lost = {}
        for chunk in CHUNKS:
            if not (own := current.get(chunk)):
                continue
            # Earlier fires' writers supply the preimage only: their losses are judged when their scout is carried.
            paths = earlier.get(chunk, []) + own
            if losses := _writer_losses(chunk, scratch, [events(p) for p in paths], paths,
                                        len(paths) - len(own), proven.get(chunk)):
                lost[chunk] = judged, losses
        return lost, fire, halting, rescout
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, capture_mod.CaptureRefused) as exc:
        print(f"advisory: .prev copy check for {scratch} not run: {exc}", file=sys.stderr)
        if not strict:
            return {}, _IN_SESSION, {}, {}
        fire, halting = _unread_capture(scratch_abs, run_id)
        return {}, fire, halting, {}


def _loss_remedies(chunk: str, fire: str, losses: list[tuple[Path, str]]) -> list[str]:
    again = "a new run" if fire == _IN_SESSION else "a new fire"
    return [f"{_prev_remedy(chunk, reason)}; do it in {again}, as a later scout does not clear this (fire {fire}, writer {writer}: {reason})"
            for writer, reason in losses]


def _prev_remedy(chunk: str, reason: str) -> str:
    if reason == _DELETED:
        return (f"Chunk {chunk}: a scout deleted or moved {chunk}-inventory.md; restore it from its .prev copy and "
                f"re-scout it, overwriting in place")
    if reason == _LOSSY:
        return (f"Chunk {chunk}: the {chunk}-inventory.prev-<UTC stamp>.md copy is not a byte-exact copy of the "
                f"inventory; re-scout it, copying with `cp -p` or `Copy-Item -LiteralPath`")
    if reason == _UNPROVEN:
        return (f"Chunk {chunk}: the {chunk}-inventory.prev-<UTC stamp>.md copy cannot be proven byte-exact; "
                f"re-scout it, copying with `cp -p` or `Copy-Item -LiteralPath` to a new .prev file")
    return (f"Chunk {chunk}: {chunk}-inventory.md was overwritten before any "
            f"{chunk}-inventory.prev-<UTC stamp>.md copy; re-scout it, copying the inventory first")


def gate_scout(brief: Path, scratch: Path, projects: Path, plugin_roots=None, resolve_key=None,
               run_id: "str | None" = None) -> dict:
    layers, unmatched, refused = _resolve(brief, plugin_roots, resolve_key)
    if refused:
        return refused
    families = [(layer["plugin"], fam) for layer in layers for fam in layer["families"]]
    if not families:
        checks: dict = {"reason": _no_families_reason(layers, unmatched)}
        lost_chunks, fire, halting, rescout = _lost_without_overlay(scratch, projects, run_id)
        entries: dict[str, dict] = {c: {"inventory_prev": _headline(losses)} for c, (_, losses) in lost_chunks.items()}
        lines = [line for c, (lost_fire, losses) in lost_chunks.items() for line in _loss_remedies(c, lost_fire, losses)]
        for chunk, reason in halting.items():
            entries.setdefault(chunk, {}).setdefault("inventory_prev", reason)
            lines.append(_halt_remedy(chunk, reason, fire))
        for chunk, (finding, line) in rescout.items():
            entries.setdefault(chunk, {})["missing"] = [finding]
            lines.append(line)
        failed = [c for c in CHUNKS if c in entries]
        if failed:
            checks["chunks"] = {c: entries[c] for c in failed}
        return _verdict(not failed, layers, lines, checks, failed)
    wanted = {t for _, fam in families for t in fam["tools"]}
    repo_arg = out_of_tree_repo(target_repo(brief)[0])
    try:
        bound = _codex_fire(scratch.resolve(), run_id)
        wrote: dict[str, list[Path]] = {}
        labels: dict[Path, str] = {}
        refused_calls: dict[Path, int] = {}
        codex = (_codex_scouts(*bound, scratch.resolve(), wanted, repo_arg, wrote, labels, refused_calls)
                 if bound else None)
        strict = bound is not None or _in_pipeline_folder(scratch.resolve())
        # Taken before carried scouts join `codex`: only this fire's own scouts earn a proof.
        own = set(codex or ())
        earlier: dict[str, list[Path]] = {}
        refusals: dict[str, tuple[str, list[tuple[Path, str]]]] = {}
        if codex is not None:
            carried = _carried_scouts(scratch.resolve(), bound[1], wanted, repo_arg, earlier, refusals,
                                      refused_calls)
            for chunk, scout in carried.items():
                if chunk not in codex and not _floor(scratch / f"{chunk}-inventory.md", scout[1], families)[0]:
                    codex[chunk] = scout
        halting: dict[str, str] = {}
        rescout: dict[str, tuple[str, str]] = {}
        proven: dict[str, dict[Path, bytes]] = {}
        fire = _IN_SESSION
        before_start: dict[str, list[Path]] = {}
        if codex is None:
            transcripts = _claude_transcripts(scratch, projects)
            if strict:
                fire, start = _scratch_fire(scratch.resolve(), run_id)
                before_start, current = _claude_writers(scratch, transcripts, start)
                halting, rescout, proven = _capture_findings(
                    scratch.resolve(), fire, before_start, current, _claude_events)
        else:
            fire = bound[1].name
            halting, rescout, proven = _capture_findings(
                scratch.resolve(), fire, earlier, wrote, _codex_events, labels)
            for chunk in rescout:
                if chunk not in own:
                    codex.pop(chunk, None)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, capture_mod.CaptureRefused) as exc:
        message = f"headless scout provenance for {scratch} is unresolved: {exc}"
        missing = {c: {"transcript": None, "missing": [message]} for c in CHUNKS}
        return _verdict(False, layers, [message], {"chunks": missing}, list(CHUNKS))
    chunks: dict[str, dict] = {}
    remedy: list[str] = []
    # Claude path: chunks with no inventory and no writer. Reported, but failed only when every chunk is one.
    unwritten: list[str] = []
    for chunk in CHUNKS:
        inventory = scratch / f"{chunk}-inventory.md"
        if codex is not None:
            transcript, counts = codex.get(chunk, (None, {}))
            if not inventory.is_file() or transcript is None:
                missing = _MISSING if not inventory.is_file() else _UNBOUND
                chunks[chunk] = {"transcript": None, "missing": [missing]}
                _label_refused(chunks[chunk], counts, refused_calls.get(transcript, 0))
                remedy.append(f"Chunk {chunk}: {missing}")
                if chunk in own:
                    before = earlier.get(chunk, [])
                    paths = before + wrote[chunk]
                    try:
                        losses = _writer_losses(chunk, scratch, [_codex_events(p) for p in paths], paths, len(before),
                                                proven.get(chunk))
                    except (OSError, ValueError):
                        losses = []
                    if losses:
                        chunks[chunk]["inventory_prev"] = _headline(losses)
                        remedy += _loss_remedies(chunk, bound[1].name, losses)
                elif chunk in refusals:
                    fire, losses = refusals[chunk]
                    chunks[chunk]["inventory_prev"] = _headline(losses)
                    remedy += [f"Chunk {chunk}: carried scout from fire {fire} refused: writer {writer} {reason}; "
                               "re-scout it" for writer, reason in losses]
                continue
        else:
            transcript = chunk_transcript(chunk, scratch, transcripts)
            if transcript is None and not inventory.is_file():
                chunks[chunk] = {"transcript": None, "missing": [_MISSING]}
                unwritten.append(chunk)
                continue
            if transcript is not None:
                counts = _tool_counts(transcript, wanted, repo_arg, refused_calls)
        if transcript is None:
            chunks[chunk] = {"transcript": None, "missing": [_UNNAMED]}
            remedy.append(f"Chunk {chunk}: no scout transcript found under {projects}; re-run its scout")
            continue
        short, exempt = _floor(inventory, counts, families)
        chunks[chunk] = {"transcript": str(transcript), "calls": counts, "short": short}
        _label_refused(chunks[chunk], counts, refused_calls.get(transcript, 0))
        if exempt:
            chunks[chunk]["exempt"] = exempt
        lost: list[tuple[Path, str]] = []
        if codex is None:
            paths = _chunk_writers(chunk, scratch, transcripts)
            lost = _writer_losses(chunk, scratch, [_claude_events(p) for p in paths], paths,
                                  len(before_start.get(chunk, [])), proven.get(chunk))
        elif chunk in own:
            before = earlier.get(chunk, [])
            paths = before + wrote[chunk]
            try:
                lost = _writer_losses(chunk, scratch, [_codex_events(p) for p in paths], paths, len(before),
                                      proven.get(chunk))
            except (OSError, ValueError) as exc:
                chunks[chunk]["missing"] = [f"scout transcript unreadable: {exc}"]
                remedy.append(f"Chunk {chunk}: scout transcript unreadable: {exc}")
        if lost:
            chunks[chunk]["inventory_prev"] = _headline(lost)
            remedy += _loss_remedies(chunk, _IN_SESSION if codex is None else bound[1].name, lost)
        if short:
            names = ", ".join(f"{s['family']} {s['calls']}/{s['min_calls']}" for s in short)
            on_repo = f" with repo={repo_arg!r}" if repo_arg else ""
            remedy.append(f"Chunk {chunk}: below the required tool calls ({names}); re-scout it using "
                          f"{', '.join(sorted(wanted))}{on_repo}")
        elif chunk in own and not lost and chunk not in halting and chunk not in rescout:
            _write_proof(scratch.resolve(), chunk, bound[1].name, transcript)
    for chunk, reason in halting.items():
        chunks[chunk].setdefault("inventory_prev", reason)
        remedy.append(_halt_remedy(chunk, reason, fire))
    for chunk, (finding, line) in rescout.items():
        missing = chunks[chunk].setdefault("missing", [])
        if not missing:
            missing.append(finding)
        remedy.append(line)
    unwritten = [c for c in unwritten if c not in halting and c not in rescout]
    if len(unwritten) == len(CHUNKS):
        return _verdict(False, layers, [f"no chunk inventories or scout transcripts found for {scratch}"],
                        {"chunks": chunks}, unwritten)
    failed = [c for c, info in chunks.items()
              if c not in unwritten and (info.get("short") or info.get("missing") or info.get("inventory_prev"))]
    return _verdict(not failed, layers, remedy, {"chunks": chunks}, failed)


def _short_on_disk(inventory: Path) -> bool:
    """True when the inventory is not a file of at least `MIN_INVENTORY_LINES` lines."""
    return not inventory.is_file() or len(inventory.read_bytes().splitlines()) < MIN_INVENTORY_LINES


def _scout_stdout(brief: Path, scratch: Path, projects: Path, plugin_roots=None,
                  run_id: "str | None" = None) -> str:
    """The text `scout` prints for these arguments."""
    verdict = gate_scout(brief, scratch, projects, plugin_roots, run_id=run_id)
    verdict["gate"] = _self_identity()
    return json.dumps(verdict)


def gate_scout_disk(brief: Path, scratch: Path, projects: Path, plugin_roots=None,
                    run_id: "str | None" = None) -> dict:
    """The repo pipeline's first-scout verdict `{ok, failed, remedy, checks, stdout}`.

    `failed` names the chunks to re-scout; `ok` is False only for a finding a re-scout cannot undo, or when
    a check did not yield a readable verdict (all chunks failed). `stdout` is the scout check's own output.
    """
    chunks_all = list(CHUNKS)
    remedy: list = []
    checks: dict = {}
    out = ""

    def closed(why: str) -> dict:
        return {"ok": False, "failed": chunks_all, "remedy": remedy + [f"gate failed closed: {why}"],
                "checks": checks, "stdout": out}

    try:
        short_disk = {c for c in chunks_all if _short_on_disk(scratch / f"{c}-inventory.md")}
    except OSError as exc:
        return closed(f"the disk check did not run: {exc}")
    try:
        out = _scout_stdout(brief, scratch, projects, plugin_roots, run_id)
    except Exception as exc:  # any failure of the check must still yield a verdict
        return closed(f"the scout check did not run: {type(exc).__name__}: {exc}")
    if not out.strip():
        return closed("the scout check did not run")
    try:
        verdict = json.loads(out)
    except ValueError:
        verdict = None
    if not isinstance(verdict, dict):
        return closed("the scout check printed anything other than one JSON object")
    if isinstance(verdict.get("remedy"), list):
        remedy = verdict["remedy"]
    if "ok" not in verdict or not isinstance(verdict.get("checks"), dict):
        return closed("the verdict lacks ok or checks")
    checks = verdict["checks"]
    gate = verdict.get("gate")
    if not isinstance(gate, dict) or os.path.normcase(str(gate.get("path"))) != os.path.normcase(
            _self_identity()["path"]):
        return closed("gate.path is missing or names another file")
    entries = checks.get("chunks", {})
    if not isinstance(entries, dict) or (
            "reason" not in checks and not all(isinstance(entries.get(c), dict) for c in chunks_all)):
        return closed("checks.chunks lacks an entry for a chunk of the brief")
    ok = not any(
        "inventory_prev" in entry or any(m not in _RESCOUTABLE for m in entry.get("missing", []))
        for entry in entries.values()
    )
    if not ok and not remedy:
        remedy = ["a scout check finding halts the run; see checks"]
    # Short on disk, short on the tool floor, or written by no scout of this fire: re-scout it.
    failed = [c for c in chunks_all if c in short_disk or (isinstance(entries.get(c), dict) and (
        entries[c].get("short") or any(m in _RESCOUTABLE for m in entries[c].get("missing", []))))]
    # The brief command reads this list to tell a rescout from a first scout.
    try:
        folder = scratch.resolve()
        fire = _scratch_fire(folder, run_id)[0] if ok else None
        if fire and (_in_pipeline_folder(folder) or capture_mod.fire_state(folder, fire)["state"] != "absent"):
            capture_mod.record_gate(folder, fire, failed)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, capture_mod.CaptureRefused) as exc:
        return closed(f"the gate record was not written: {exc}")
    return {"ok": ok, "failed": failed, "remedy": remedy, "checks": checks, "stdout": out}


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


def _evidence_capture(scratch: Path) -> "str | None":
    """Take or verify the fire capture under the fire id a keyed brief resolves; the one-line reason when it cannot."""
    try:
        folder = scratch.resolve()
        if not folder.is_dir():
            return f"scratch {folder} is not a directory"
        capture_mod.capture_fire(folder, _scratch_fire(folder)[0])
    except (ImportError, IndexError, OSError, RuntimeError, TypeError, ValueError, capture_mod.CaptureRefused) as exc:
        return " ".join(str(exc).split("\n"))
    return None


def gate_evidence(brief: Path, scratch: Path, backend: str, plugin_roots=None, resolve_key=None,
                  run_id: "str | None" = None) -> dict:
    layers, _, refused = _resolve(brief, plugin_roots, resolve_key)
    if refused:
        return refused | {"overlay_applies": True}
    overlay_applies = bool(layers)
    reason = None
    if backend != "codex" and any(layer["families"] for layer in layers):
        if backend not in ("claude", "unknown"):
            reason = f"the gate has no reader for {backend} scouts"
        else:
            try:
                _codex_fire(scratch.resolve(), run_id)
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                reason = str(exc)
    if reason is None:
        failure = _evidence_capture(scratch)
        if failure is None:
            return _verdict(True, layers, checks={"backend": backend}) | {"overlay_applies": overlay_applies}
        return _verdict(False, layers, [f"this fire's inventory backup could not be taken: {failure}"],
                        {"backend": backend}) | {"overlay_applies": overlay_applies}
    return _verdict(False, layers, [
        f"this run's scouts could not be checked against the installed research rules: {reason}; "
        "fire it on codex, or with the Workflow tool in a Claude session"], {"backend": backend}) | {"overlay_applies": overlay_applies}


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


def _assignment_block(receipt: dict) -> str:
    lines = ["## Your assignment", "", f"stage: {receipt['stage']}", f"key: {receipt['key']}", f"fire: {receipt['fire']}"]
    for chunk in receipt["assigned"]:
        entry = receipt["chunks"][chunk]
        lines.append(f"- {chunk}: inventory {entry['inventory']} | prev "
                     f"{entry['prev'] or 'none: no inventory existed'}")
    if not receipt["assigned"]:
        lines.append("no chunks assigned")
    return "\n".join(lines) + "\n"


def _take_assignment(stage: str, key: str, scratch: Path, brief_text: str) -> str:
    """Capture the writer's pre-images and return its assignment block; CaptureRefused when it cannot."""
    if not scratch.is_dir():
        raise capture_mod.CaptureRefused(f"scratch {scratch} is not a directory")
    fire = _scratch_fire(scratch)[0]
    if stage == "scout" and len(key) == 1 and key in CHUNKS and key in capture_mod.gate_failed(scratch, fire):
        stage = "rescout"
    if stage == "stub":
        if key != "stub":
            raise capture_mod.CaptureRefused(f"stage stub takes --key stub, not {key!r}")
        assigned = [c for c in CHUNKS if _short_on_disk(scratch / f"{c}-inventory.md")]
    else:
        assigned = capture_mod.assigned_chunks(brief_text, key)
    return _assignment_block(capture_mod.capture(scratch, fire, stage, key, assigned))


def _brief_command(stage: str, brief: Path, key: "str | None", scratch: "str | None", plugin_roots) -> int:
    """`brief`: the stage's rules, plus the backups and assignment block when the scope assigns scouts."""
    text = render_brief(stage, brief, plugin_roots)
    unknown = text.startswith("rules: unknown")
    given = key is not None or scratch is not None
    try:
        scope = brief.read_text(encoding="utf-8", errors="replace")
    except OSError:
        scope = ""
    table = capture_mod.has_scout_table(scope)
    if stage not in _CAPTURE_STAGES or not (given or table):
        sys.stdout.write(text)
        return 1 if unknown else 0
    try:
        if unknown:
            raise capture_mod.CaptureRefused(text.strip())
        if not table:
            raise capture_mod.CaptureRefused("the scope has no Chunks table with a Scout column")
        for name, value in (("--key", key), ("--scratch", scratch)):
            if not value or "{{" in value:
                raise capture_mod.CaptureRefused(f"{name} is missing or unsubstituted")
        block = _take_assignment(stage, key, Path(scratch).resolve(), scope)
    except (ImportError, IndexError, OSError, RuntimeError, TypeError, ValueError, capture_mod.CaptureRefused) as exc:
        print("no brief: " + " ".join(str(exc).split("\n")), file=sys.stderr)
        return 1
    sys.stdout.write(text + "\n" + block)
    return 0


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
    for name in ("brief", "evidence", "scout", "scout-gate", "synthesis"):
        p = sub.add_parser(name)
        p.add_argument("--brief", required=True, help="the brief file: scope.md (scout, synthesis, later stages)")
        p.add_argument("--plugin-root", action="append", default=[])
        if name == "brief":
            p.add_argument("--stage", required=True)
            p.add_argument("--key", help="the scout key of the scope's Chunks table, or `stub`")
            p.add_argument("--scratch")
        if name in ("evidence", "scout", "scout-gate"):
            p.add_argument("--scratch", required=True)
            p.add_argument("--run-id", default=None, help="the driving run id; empty or an unsubstituted {{..}} counts as absent")
        if name == "evidence":
            p.add_argument("--backend", required=True)
        if name == "scout-gate":
            p.add_argument("--backend", help="accepted for call parity; the scout check reads the backend itself")
        if name in ("scout", "scout-gate"):
            p.add_argument("--projects-root")
        if name == "synthesis":
            p.add_argument("--synthesis", required=True)
    args = ap.parse_args(argv)
    roots = layer_mod.installed_plugin_roots(args.plugin_root)
    brief = Path(args.brief)
    if args.cmd == "brief":
        return _brief_command(args.stage, brief, args.key, args.scratch, roots)
    if args.cmd == "scout-gate":
        sys.stdout.write(json.dumps(gate_scout_disk(
            brief, Path(args.scratch), projects_root(args.projects_root), roots, run_id=args.run_id)))
        return 0
    if args.cmd == "scout":
        sys.stdout.write(_scout_stdout(
            brief, Path(args.scratch), projects_root(args.projects_root), roots, run_id=args.run_id))
        return 0
    if args.cmd == "evidence":
        verdict = gate_evidence(brief, Path(args.scratch), args.backend, roots, run_id=args.run_id)
    else:
        verdict = gate_synthesis(brief, Path(args.synthesis), roots)
    verdict["gate"] = _self_identity()
    sys.stdout.write(json.dumps(verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
