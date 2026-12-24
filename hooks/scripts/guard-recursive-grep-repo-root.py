"""PreToolUse Bash|PowerShell guard for box-degrading recursive searches.

Deny root/large-tree grep storms and non-scoped rg/ripgrep/embedded
`claude.exe -n` searches. Ignore-bypass flags are denied even on scoped rg paths.
Scoped searches, git grep and stdin filtering remain available. No tree walks.
A `git grep` with no pathspec in a repo with a very large index gets advice, never a deny.
Contract: stdin JSON; deny or `additionalContext` via hookSpecificOutput, exit 0;
malformed input fails open.
"""

from __future__ import annotations

import json
import os
import re
import sys

from _runaway_patterns import classify_search_target

TRIPWIRE = "DENY-RECURSIVE-GREP-REPO-ROOT"
_GREPS = {"grep", "egrep", "fgrep", "ggrep"}
_WRAPPERS = {"command", "builtin", "exec", "sudo", "nohup", "time", "env", "nice", "setsid",
             "timeout", "{", "!", "then", "do", "else", "if", "while", "until"}
_SHELLS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell"}
_SHORT_ARG = set("efmABCdD")
_LONG_ARG = {"include", "exclude", "exclude-from", "exclude-dir", "file", "regexp", "max-count",
             "after-context", "before-context", "context", "label", "directories", "devices",
             "binary-files", "group-separator"}
_RG_SHORT_ARG = set("efgtTrmABCjEM")
_RG_LONG_ARG = {"regexp", "file", "glob", "iglob", "type", "type-not", "type-add", "type-clear",
                "max-count", "after-context", "before-context", "context", "context-separator",
                "threads", "encoding", "engine", "replace", "max-depth", "max-filesize",
                "ignore-file", "pre", "pre-glob", "sort", "sortr", "color", "colors",
                "max-columns", "path-separator", "hostname-bin", "hyperlink-format", "field-match-separator",
                "field-context-separator", "regex-size-limit", "dfa-size-limit"}
_XARGS_ARG = set("IniPLdEsaJ")
_MAX_DIR_TARGETS = 3
_LARGE_TREES = {"corpus", "node_modules", ".venv", "venv", "intermediate", "deriveddatacache",
                "saved", "binaries"}
_LARGE_SUFFIXES = ("appdata/local/coordinator", "appdata/local/temp", ".agent-coordinator-settings",
                   "state/warp", "state/workstreams", "tmp/coordinator", "temp/coordinator")
_ESCAPED = set(" \t\"';&|()<>$`")
_ROOTISH = re.compile(r"^(?:\.{1,2}[\\/]+)*\.{1,2}[\\/]*$")
_DRIVE_ROOT = re.compile(r"^(?:[A-Za-z]:)?[\\/]*$|^/[A-Za-z]/?$")
_REDIR = re.compile(r"^(?:\d*>>?&?|&>>?|\d*<<?<?-?)$")
_REDIR_ATTACHED = re.compile(r"^(?:\d*[<>]|&>)")


class _Literal(str):
    """A token whose first `<`, `>` or `&` was quoted or escaped: an argument, never a redirect."""


def _strip_heredocs(text: str) -> str:
    out: list[str] = []
    end: str | None = None
    for line in text.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        m = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line)
        if m and "<<<" not in line:
            end = m.group(1)
    return "\n".join(out)


def _segments(text: str) -> list[tuple[str, list[str]]]:
    """[(separator-before, tokens)] with quotes stripped; quoted separators stay in tokens."""
    segs: list[tuple[str, list[str]]] = []
    tokens: list[str] = []
    cur: list[str] = []
    in_tok = False
    literal = False
    quote = ""
    sep = ""
    i, n = 0, len(text)

    def end_tok() -> None:
        nonlocal in_tok, cur, literal
        if in_tok:
            tokens.append(_Literal("".join(cur)) if literal else "".join(cur))
        cur, in_tok, literal = [], False, False

    def add_literal(char: str) -> None:
        nonlocal literal
        if char in "<>&" and not any(x in "<>&" for x in cur):
            literal = True
        cur.append(char)

    def end_seg(new_sep: str) -> None:
        nonlocal tokens, sep
        end_tok()
        if tokens:
            segs.append((sep, tokens))
        tokens, sep = [], new_sep

    while i < n:
        c = text[i]
        if quote:
            if c == quote:
                quote = ""
            elif c == "\\" and quote == '"' and i + 1 < n and text[i + 1] in '"\\$`':
                i += 1
                add_literal(text[i])
            else:
                add_literal(c)
        elif c in "'\"":
            quote, in_tok = c, True
        elif c == "\\" and i + 1 < n and text[i + 1] in _ESCAPED:
            i += 1
            add_literal(text[i])
            in_tok = True
        elif c in " \t\r":
            end_tok()
        elif c == "\n" or c == ";" or c in "()`":
            end_seg("")
        elif c == "|":
            if text[i + 1:i + 2] == "|":
                i += 1
                end_seg("||")
            else:
                end_seg("|")
        elif c == "&":
            if text[i + 1:i + 2] == "&":
                i += 1
                end_seg("&&")
            elif cur and cur[-1] in "<>" or (not in_tok and i + 1 < n and text[i + 1] == ">"):
                cur.append(c)
                in_tok = True
            else:
                end_seg("&")
        else:
            cur.append(c)
            in_tok = True
        i += 1
    end_seg("")
    return segs


def _head(tokens: list[str]) -> tuple[str, list[str]]:
    """Command name (basename) and its argv after env assignments and wrapper words."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            i += 1
        elif t in _WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-") and len(tokens[i]) > 1:
                i += 1
            if t == "timeout" and i < len(tokens):
                i += 1
        else:
            break
    if i >= len(tokens):
        return "", []
    name = re.split(r"[\\/]", tokens[i])[-1].lower()
    if name.endswith(".exe"):
        name = name[:-4]
    return name, tokens[i + 1:]


def _drop_redirects(args: list[str]) -> list[str]:
    out: list[str] = []
    skip = False
    for t in args:
        if skip:
            skip = False
        elif isinstance(t, _Literal):
            out.append(t)
        elif _REDIR.match(t):
            skip = True
        elif _REDIR_ATTACHED.match(t):
            continue
        else:
            out.append(t)
    return out


def _grep_parse(args: list[str], ripgrep: bool = False) -> tuple[bool, list[str]]:
    """Return recursion (ignore bypass for rg) and targets, excluding option values."""
    recursive = False
    pattern_given = False
    positionals: list[str] = []
    i = 0
    only_pos = False
    while i < len(args):
        t = args[i]
        i += 1
        if only_pos or t == "-" or not t.startswith("-"):
            positionals.append(t)
        elif t == "--":
            only_pos = True
        elif t.startswith("--"):
            name, eq, val = t[2:].partition("=")
            if (ripgrep and (name == "no-ignore" or name.startswith("no-ignore-"))
                    or not ripgrep and name in ("recursive", "dereference-recursive")):
                recursive = True
            if name in ("regexp", "file"):
                pattern_given = True
            if ripgrep and name == "files":
                pattern_given = True
            if name in (_RG_LONG_ARG if ripgrep else _LONG_ARG) and not eq:
                val = args[i] if i < len(args) else ""
                i += 1
            if not ripgrep and name == "directories" and val == "recurse":
                recursive = True
        else:
            j = 1
            while j < len(t):
                ch = t[j]
                if ch in ("u" if ripgrep else "rR"):
                    recursive = True
                elif ch in (_RG_SHORT_ARG if ripgrep else _SHORT_ARG):
                    val = t[j + 1:]
                    if not val:
                        val = args[i] if i < len(args) else ""
                        i += 1
                    if ch in "ef":
                        pattern_given = True
                    if not ripgrep and ch == "d" and val == "recurse":
                        recursive = True
                    break
                j += 1
    return recursive, (positionals if pattern_given else positionals[1:])


def _norm(path: str) -> str:
    p = path.replace("\\", "/")
    if os.name == "nt":
        m = re.match(r"^/([A-Za-z])(/.*)?$", p)
        if m:
            p = f"{m.group(1).upper()}:{m.group(2) or '/'}"
    return p


def _holds_git(path: str) -> bool:
    return os.path.exists(os.path.join(path, ".git"))


def _root_target(target: str, cwd: str | None) -> bool:
    """True when grepping/finding from `target` is a repo-root / whole-tree walk."""
    if target == "":
        return False
    if _ROOTISH.match(target) or _DRIVE_ROOT.match(target):
        return True
    if target in ("~", "$HOME", "${HOME}", "$PWD", "${PWD}") or "--show-toplevel" in target:
        return True
    if "$" in target or "`" in target:
        return False
    p = _norm(target)
    if p == "~" or p.startswith("~/"):
        p = os.path.expanduser(p)
    base = p.rsplit("/", 1)[-1]
    if base in ("*", ".*"):
        parent = p[: len(p) - len(base)].rstrip("/") or ("/" if p.startswith("/") else ".")
        if parent in (".", ""):
            return _resolve_holds_git(".", cwd)
        return _root_target(parent, cwd)
    return _resolve_holds_git(p, cwd)


def _resolve_holds_git(p: str, cwd: str | None) -> bool:
    try:
        if not os.path.isabs(p):
            if not cwd:
                return False
            p = os.path.join(_norm(cwd), p)
        return _holds_git(p)
    except (OSError, ValueError):
        return False


def _large_name(target: str) -> bool:
    if "$" in target or "`" in target:
        return False
    p = _norm(target).rstrip("/").lower()
    return p.rsplit("/", 1)[-1] in _LARGE_TREES or p == "/tmp" or any(
        p == s or p.endswith("/" + s) for s in _LARGE_SUFFIXES)


def _dir_target(target: str, cwd: str | None) -> bool:
    """True when `target` is an existing directory (one stat)."""
    if not target or "$" in target or "`" in target or any(c in target for c in "*?["):
        return False
    try:
        p = _norm(target)
        if p == "~" or p.startswith("~/"):
            p = os.path.expanduser(p)
        if not os.path.isabs(p):
            if not cwd:
                return False
            p = os.path.join(_norm(cwd), p)
        return os.path.isdir(p)
    except (OSError, ValueError):
        return False


def _storm_label(targets: list[str], cwd: str | None) -> str | None:
    """Deny label for a recursive grep whose target set is large without naming a root."""
    if any(_large_name(t) for t in targets):
        return "recursive grep over a known-large tree"
    if sum(1 for t in targets if _dir_target(t, cwd)) >= _MAX_DIR_TARGETS:
        return f"recursive grep over {_MAX_DIR_TARGETS}+ directories at once"
    return None


def _shallow_find(args: list[str]) -> bool:
    for i, t in enumerate(args[:-1]):
        if t == "-maxdepth" and args[i + 1].isdigit():
            return int(args[i + 1]) <= 2
    return False


def _find_roots(args: list[str]) -> list[str]:
    roots: list[str] = []
    for t in args:
        if t in ("-H", "-L", "-P", "-E", "-X", "-x", "-d", "-s"):
            continue
        if t.startswith(("-", "!", ",")):
            break
        roots.append(t)
    return roots or ["."]


def _walks_root(args: list[str], cwd: str | None) -> bool:
    return not _shallow_find(args) and any(_root_target(r, cwd) for r in _find_roots(args))


def _check_argv(name: str, args: list[str], cwd: str | None, prev: tuple[str, str, list[str]],
                depth: int) -> str | None:
    """Deny label for one command, or None. `prev` = (separator, name, args) of the prior segment."""
    if name in {"rg", "ripgrep"} or name == "claude" and "-n" in args:
        bypass, targets = _grep_parse(_drop_redirects(args), ripgrep=True)
        if bypass:
            return "ripgrep with ignore rules disabled"
        if not targets and prev[0] == "|" and "--files" not in args:
            return None
        if any(classify_search_target(t, cwd) != "scoped" for t in targets or ["."]):
            return "ripgrep over a non-scoped search target"
        return _storm_label(targets, cwd)
    if name in _GREPS:
        recursive, targets = _grep_parse(_drop_redirects(args))
        if recursive and (not targets or any(_root_target(t, cwd) for t in targets)):
            return "recursive grep over a repo root"
        if recursive:
            return _storm_label(targets, cwd)
        return None
    if name == "find":
        for k, t in enumerate(args):
            if t in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(args):
                inner = re.split(r"[\\/]", args[k + 1])[-1].lower().removesuffix(".exe")
                if inner in _GREPS and _walks_root(args, cwd):
                    return "find over a repo root running grep on every file"
        return None
    if name == "xargs":
        rest = _xargs_command(args)
        inner_name, inner_args = _head(rest)
        if inner_name in _GREPS:
            if prev[0] == "|" and prev[1] == "find" and _walks_root(prev[2], cwd):
                return "find over a repo root piped into xargs grep"
            return _check_argv(inner_name, inner_args, cwd, ("", "", []), depth)
        return None
    if name in _SHELLS and depth < 3:
        for k, t in enumerate(args[:-1]):
            if re.match(r"^-[A-Za-z]*c$", t) or t.lower() in ("-command", "-c"):
                return _check_text(args[k + 1], cwd, depth + 1)
        return None
    if name == "eval" and depth < 3:
        return _check_text(" ".join(args), cwd, depth + 1)
    return None


def _xargs_command(args: list[str]) -> list[str]:
    i = 0
    while i < len(args) and args[i].startswith("-") and len(args[i]) > 1:
        t = args[i]
        i += 1
        if t[1] in _XARGS_ARG and len(t) == 2:
            i += 1
    return args[i:]


def _check_text(command: str, cwd: str | None, depth: int = 0) -> str | None:
    prev: tuple[str, str, list[str]] = ("", "", [])
    for sep, tokens in _segments(_strip_heredocs(command)):
        name, args = _head(tokens)
        if not name:
            continue
        label = _check_argv(name, args, cwd, (sep, prev[1], prev[2]) if sep == "|" else ("", "", []), depth)
        if label:
            return label
        prev = (sep, name, _drop_redirects(args))
    return None


_LARGE_INDEX_BYTES = 25 * 1024 * 1024
_GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                   "--super-prefix", "--attr-source"}
_GIT_GREP_SHORT_ARG = set("efABCmO")
_GIT_GREP_LONG_ARG = {"max-depth", "max-count", "threads", "context", "after-context",
                      "before-context"}
_CD_SUBSHELL = re.compile(r"(?<![^\s;&|$=])\(\s*(?:cd|pushd)\s(?:(?!grep)[^()])*\)")
_ADVICE = ("`git grep` with no path reads every tracked file under its directory, which is slow in a repo this large. "
           "Use project-rag (`project_symbol`, `project_semantic_search`) for symbols and concepts, "
           "or `git grep <pattern> -- <paths>` for literal text.")


def _resolve_path(path: str, cwd: str | None) -> str | None:
    """Absolute form of a literal path, or None when it cannot be known without running a shell."""
    if not path or "$" in path or "`" in path:
        return None
    p = _norm(path)
    if p == "~" or p.startswith("~/"):
        p = os.path.expanduser(p)
    if not os.path.isabs(p):
        if not cwd:
            return None
        p = os.path.join(_norm(cwd), p)
    return os.path.normpath(p)


def _index_size(directory: str, git_dir: str | None) -> int:
    """Bytes in the index of the repo holding `directory`; 0 when there is none to read."""
    try:
        if git_dir:
            return os.path.getsize(os.path.join(git_dir, "index"))
        if not os.path.isdir(directory):
            return 0
        while True:
            dot = os.path.join(directory, ".git")
            if os.path.isdir(dot):
                return os.path.getsize(os.path.join(dot, "index"))
            if os.path.isfile(dot):
                with open(dot, encoding="utf-8") as handle:
                    line = handle.readline(4096).strip()
                if not line.startswith("gitdir:"):
                    return 0
                return os.path.getsize(os.path.join(directory, _norm(line[7:].strip()), "index"))
            parent = os.path.dirname(directory)
            if parent == directory:
                return 0
            directory = parent
    except (OSError, ValueError):
        return 0


def _git_grep_positionals(args: list[str]) -> list[str] | None:
    """Possible revisions or paths after the pattern; None on a `--` pathspec, a pathspec file or no pattern."""
    before: list[str] = []
    after: list[str] = []
    pattern_given = False
    dashed = False
    i = 0
    while i < len(args):
        t = args[i]
        i += 1
        if dashed:
            after.append(t)
        elif t == "--":
            dashed = True
        elif t == "-" or not t.startswith("-"):
            before.append(t)
        elif t.startswith("--"):
            name, eq, _ = t[2:].partition("=")
            if name == "pathspec-from-file":
                return None
            if name in _GIT_GREP_LONG_ARG and not eq:
                i += 1
        else:
            for j in range(1, len(t)):
                if t[j] in _GIT_GREP_SHORT_ARG:
                    pattern_given = pattern_given or t[j] in "ef"
                    if j + 1 == len(t) and t[j] != "O":
                        i += 1
                    break
    if not pattern_given:
        if before:
            before = before[1:]
        elif after:
            after = after[1:]
        else:
            return None
    return None if after else before


def _unscoped_large_git_grep(args: list[str], cwd: str | None) -> bool:
    """True for a `git [global options] grep` with no pathspec in a repo with a very large index."""
    run, git_dir, i = cwd, None, 0
    while i < len(args) and args[i].startswith("-"):
        name, eq, val = args[i].partition("=")
        i += 1
        if name in _GIT_VALUE_OPTS:
            if not eq:
                val = args[i] if i < len(args) else ""
                i += 1
            if name == "-C":
                run = _resolve_path(val, run)
            elif name == "--git-dir":
                git_dir = val
    if i >= len(args) or args[i] != "grep":
        return False
    revs = _git_grep_positionals(args[i + 1:])
    if revs is None:
        return False
    directory = _resolve_path(run or "", None)
    if directory is None:
        return False
    for rev in revs:
        if (any(c in rev for c in "*?[$`") or rev.startswith(":") or ":" in rev.rstrip(":")
                or os.path.exists(os.path.join(directory, _norm(rev)))):
            return False
    if git_dir is not None:
        git_dir = _resolve_path(git_dir, directory)
        if git_dir is None:
            return False
    return _index_size(directory, git_dir) > _LARGE_INDEX_BYTES


def _wants_git_grep_advice(command: str, cwd: str | None, depth: int = 0) -> bool:
    """True when any command in `command`, shell bodies included, earns the large-repo advice."""
    text = re.sub(r"(?<=[ \t])[\\`]\r?\n", " ", _strip_heredocs(command))
    text = _CD_SUBSHELL.sub(" ", text)  # its `cd` does not outlive the subshell
    for _, tokens in _segments(text):
        if len(tokens) > 2 and tokens[0].startswith("$") and tokens[1] == "=":
            tokens = tokens[2:]
        name, args = _head(tokens)
        args = _drop_redirects(args)
        if name in ("cd", "chdir", "sl", "set-location", "pushd", "push-location"):
            dirs = [a for a in args if not a.startswith("-")]
            cwd = _resolve_path(dirs[0], cwd) if dirs else None if args else os.path.expanduser("~")
        elif name == "git":
            if _unscoped_large_git_grep(args, cwd):
                return True
        elif name in _SHELLS and depth < 3:
            for k, t in enumerate(args[:-1]):
                if re.match(r"^-[A-Za-z]*c$", t) or t.lower() == "-command":
                    body = " ".join(args[k + 1:]) if name in ("pwsh", "powershell") else args[k + 1]
                    if _wants_git_grep_advice(body, cwd, depth + 1):
                        return True
                    break
        elif name == "eval" and depth < 3:
            if _wants_git_grep_advice(" ".join(args), cwd, depth + 1):
                return True
    return False


def _deny_reason(label: str, command: str) -> str:
    snippet = " ".join(command.split())[:140]
    return (
        f"[guard] {TRIPWIRE}: {label} is denied. Grep storms (many `grep -r` reading whole repo "
        f"trees, .git packs included) fill the file cache and wedge the box; this is a standing "
        f"box-poison class, not a style note. Command: {snippet}\n"
        "Use instead: project-rag (`project_symbol`, `project_semantic_search`, `project_referencers`); "
        "or `git grep <pattern> -- <pathspec>` (tracked files only; works in every session "
        "and every dispatched subagent); or `rg <pattern> <subpath>` (honours .gitignore). Sessions "
        "that hold the Grep tool (not all dispatched subagents do) may use it too. A recursive grep "
        "scoped to one or two small subdirectories that hold no .git still runs, e.g. `grep -rn X coordinator/hooks`. "
        f"--exclude-dir=.git does not lift the deny. Tripwire: {TRIPWIRE}."
    )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            return 0
        command = (payload.get("tool_input") or {}).get("command")
        if not isinstance(command, str) or not re.search(r"grep|rg|claude", command, re.IGNORECASE):
            return 0
        cwd = payload.get("cwd")
        cwd = cwd if isinstance(cwd, str) and cwd else os.getcwd()
        label = _check_text(command, cwd)
        if not label:
            if _wants_git_grep_advice(command, cwd):
                sys.stdout.write(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": _ADVICE,
                }}))
            return 0
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": _deny_reason(label, command),
        }}))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
