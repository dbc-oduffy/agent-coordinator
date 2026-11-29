"""PreToolUse hook (Bash|PowerShell|Write|Edit|MultiEdit|NotebookEdit): refuse a write of a file
directly in the user's home root (`~/x`, `C:\\Users\\<u>\\x`); scratch has a sanctioned home.

Denied, PROVEN targets only: a shell output redirect (`>`, `>>`, `2>`, `&>`), `tee`, `Out-File`,
`Set-Content`, `Add-Content` or `New-Item -ItemType File` whose target resolves to a direct child
of home, spelled `~/x`, `$HOME/x`, `${HOME}/x`, `$env:USERPROFILE\\x`, `%USERPROFILE%\\x`,
`/c/Users/<u>/x`, `C:\\Users\\<u>\\x`, or a bare relative name after `cd ~` (or with the hook cwd
at home); a Write/Edit/NotebookEdit whose path is a direct child of home.
Allowed: anything in a subdirectory of home (including `~/.coordinator-temp/`), the allowlisted
dotfiles and p4 files, reads, and any target holding an unresolved variable, glob or substitution.

Contract: stdin is the PreToolUse JSON; a deny is the hookSpecificOutput envelope on stdout,
exit 0. Fails open (silent exit 0) on anything unparseable. Tripwire AN-AGENT-WRITE-TO-THE-HOME-ROOT-IS-REFUSED.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import sys

TRIPWIRE = "AN-AGENT-WRITE-TO-THE-HOME-ROOT-IS-REFUSED"
_ALLOW_NAMES = {
    ".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".zshrc", ".zshenv", ".zprofile",
    ".zlogin", ".profile", ".gitconfig", ".git-credentials", ".gitignore_global", ".claude.json",
    ".python_history", ".bash_history", ".zsh_history", ".viminfo", ".lesshst", ".npmrc", ".netrc",
    ".wslconfig", ".condarc", ".inputrc", ".vimrc", ".tmux.conf", "p4tickets.txt", "p4trust.txt",
    "desktop.ini", "ntuser.dat",
}
_ALLOW_RE = re.compile(r"^\.claude\.json(\.|$)|^\.[A-Za-z0-9_-]+rc$|_history$", re.IGNORECASE)
_HOME_VARS = re.compile(
    r"^(?:~|\$\{?HOME\}?|\$\{?USERPROFILE\}?|\$\{?env:(?:USERPROFILE|HOME)\}?|%USERPROFILE%|%HOME%)(?=[\\/])",
    re.IGNORECASE)
_DYNAMIC = re.compile(r"[$`*?\[\]%{}()]|^~")
_SHELLS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell"}
_WRAPPERS = {"command", "builtin", "exec", "sudo", "nohup", "time", "env", "nice", "setsid", "timeout",
             "{", "!", "then", "do", "else", "if", "while", "until"}
_PS_WRITERS = {"out-file", "set-content", "add-content", "new-item", "ni"}
_PS_PATH_FLAGS = {"-path", "-filepath", "-literalpath", "-lp"}
_HOME_WORDS = {"~", "$home", "${home}", "$env:userprofile", "${env:userprofile}", "$env:home",
               "$userprofile", "%userprofile%"}
_ESCAPED = set(" \t\"';&|()<>$`")
_MAX_DEPTH = 2
_WIN = sys.platform == "win32"


def _split(text: str) -> list[tuple[list[str], list[bool]]]:
    """Segments of (tokens, single_quoted_flags); heredoc bodies dropped, quotes stripped."""
    out: list[str] = []
    end = None
    for line in text.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        m = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line)
        if m and "<<<" not in line:
            end = m.group(1)
    text = "\n".join(out)
    segs: list[tuple[list[str], list[bool]]] = []
    toks: list[str] = []
    flags: list[bool] = []
    cur: list[str] = []
    in_tok = False
    single = False
    quote = ""

    def end_tok() -> None:
        nonlocal cur, in_tok, single
        if in_tok:
            toks.append("".join(cur))
            flags.append(single)
        cur, in_tok, single = [], False, False

    def end_seg() -> None:
        nonlocal toks, flags
        end_tok()
        if toks:
            segs.append((toks, flags))
        toks, flags = [], []

    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote:
            if c == quote:
                quote = ""
            else:
                cur.append(c)
        elif c in "'\"":
            quote, in_tok = c, True
            single = single or c == "'"
        elif c == "\\" and not _WIN and i + 1 < n and text[i + 1] in _ESCAPED:
            i += 1
            cur.append(text[i])
            in_tok = True
        elif c in " \t\r":
            end_tok()
        elif c in "\n;|(){}":
            if c in "(){}" and in_tok:
                cur.append(c)
            else:
                end_seg()
        elif c == "&" and not (cur and cur[-1] in "<>") and text[i + 1:i + 2] != ">":
            end_seg()
        else:
            cur.append(c)
            in_tok = True
        i += 1
    end_seg()
    return segs


def _homes() -> set[str]:
    cands = {os.path.expanduser("~"), os.environ.get("HOME", ""), os.environ.get("USERPROFILE", "")}
    return {h for h in (_norm(c) for c in cands if c) if h and _absolute(h)}


def _norm(p: str) -> str:
    p = p.replace("\\", "/")
    if _WIN:
        m = re.match(r"^/(?:cygdrive/)?([A-Za-z])(/.*)?$", p)
        if m:
            p = f"{m.group(1)}:{m.group(2) or '/'}"
    p = posixpath.normpath(p) if p else p
    return p.casefold() if _WIN or re.match(r"^[A-Za-z]:", p) else p


def _absolute(p: str) -> bool:
    return p.startswith("/") or bool(re.match(r"^[A-Za-z]:/", p))


def _expand(raw: str, home: str) -> str | None:
    """`raw` with a leading home variable replaced by `home`; None when the rest is dynamic."""
    m = _HOME_VARS.match(raw)
    rest = raw[m.end():] if m else raw
    if _DYNAMIC.search(rest):
        return None
    return home + rest if m else raw


def _is_home_child(raw: str, base: str | None, homes: set[str], home_raw: str) -> bool:
    if not raw or raw.endswith(("/", "\\")):
        return False
    exp = _expand(raw, home_raw)
    if exp is None:
        return False
    p = exp.replace("\\", "/")
    if not _absolute(_norm(p)):
        if base is None:
            return False
        p = base + "/" + p
    parent, name = posixpath.split(_norm(p))
    if not name or name in (".", "..") or parent not in homes:
        return False
    return name.casefold() not in _ALLOW_NAMES and not _ALLOW_RE.search(name)


def _head(tokens: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            i += 1
        elif t in _WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-") and len(tokens[i]) > 1:
                i += 1
        else:
            break
    if i >= len(tokens):
        return "", []
    name = re.split(r"[\\/]", tokens[i])[-1].lower()
    return (name[:-4] if name.endswith(".exe") else name), tokens[i + 1:]


_REDIR = re.compile(r"^(?:\d*>>?|&>>?|>\|)$")
_REDIR_ATTACHED = re.compile(r"^(?:\d*>>?|&>>?)(?![&>])(.+)$")


def _targets(name: str, args: list[str], flags: list[bool]) -> list[tuple[str, bool]]:
    """(target text, literal-single-quoted) pairs this command writes."""
    found: list[tuple[str, bool]] = []
    for k, t in enumerate(args):
        if _REDIR.match(t) and k + 1 < len(args):
            found.append((args[k + 1], flags[k + 1]))
        else:
            m = _REDIR_ATTACHED.match(t)
            if m:
                found.append((m.group(1), False))
    if name == "tee":
        found += [(t, False) for t in args if not t.startswith("-") and not _REDIR.match(t)
                  and not _REDIR_ATTACHED.match(t)]
    elif name in _PS_WRITERS:
        found += _ps_targets(name, args)
    return found


def _ps_targets(name: str, args: list[str]) -> list[tuple[str, bool]]:
    low = [a.lower() for a in args]
    path = None
    leaf = None
    positional = []
    k = 0
    while k < len(args):
        a = low[k]
        if a in _PS_PATH_FLAGS and k + 1 < len(args):
            path = args[k + 1]
            k += 2
        elif a == "-name" and k + 1 < len(args):
            leaf = args[k + 1]
            k += 2
        elif a.startswith("-") and len(a) > 1:
            k += 2 if a in ("-itemtype", "-type", "-value", "-encoding", "-width", "-stream") else 1
        else:
            positional.append(args[k])
            k += 1
    path = path if path is not None else (positional[0] if positional else None)
    if path is None:
        return []
    if name in ("new-item", "ni"):
        kind = ""
        for k, a in enumerate(low):
            if a in ("-itemtype", "-type") and k + 1 < len(low):
                kind = low[k + 1]
        if kind != "file":
            return []
        if leaf is not None:
            path = path.rstrip("\\/") + "/" + leaf
    return [(path, False)]


def _cd_target(name: str, args: list[str]) -> str | None:
    if name in ("cd", "pushd", "chdir", "set-location", "sl") and args:
        rest = [a for a in args if not a.startswith("-") or a.lower() in ("-path", "-literalpath")]
        rest = [a for a in rest if a.lower() not in ("-path", "-literalpath")]
        return rest[0] if rest else None
    return None


def _scan(command: str, cwd: str | None, homes: set[str], home_raw: str, depth: int = 0) -> str | None:
    base = _norm(cwd) if cwd else None
    for tokens, flags in _split(command):
        name, args = _head(tokens)
        if not name:
            continue
        aflags = flags[len(tokens) - len(args):]
        dest = _cd_target(name, args)
        if dest is not None:
            if dest.rstrip("/\\").lower() in _HOME_WORDS:
                base = _norm(home_raw)
            else:
                e = _expand(dest, home_raw)
                base = _norm(e) if e is not None and _absolute(_norm(e)) else None
            continue
        if name in _SHELLS and depth < _MAX_DEPTH:
            for k, t in enumerate(args[:-1]):
                if re.match(r"^-[A-Za-z]*c$", t) or t.lower() in ("-command", "-c"):
                    hit = _scan(args[k + 1], base, homes, home_raw, depth + 1)
                    if hit:
                        return hit
            continue
        for target, literal in _targets(name, args, aflags):
            if literal and re.search(r"[$%]", target):
                continue
            if _is_home_child(target, base, homes, home_raw):
                return target
    return None


def _deny_reason(target: str) -> str:
    return (
        f"[guard] {TRIPWIRE}: a write to the home root ({target[:120]}) is refused; throwaway files "
        "do not belong directly in the user's home folder. Write it under "
        "`<scratch_root>/<repo>/...` (`machine-local get paths.scratch_root`); its maker deletes it "
        "after use. If it must sit in the home folder, use `~/.coordinator-temp/` (auto-pruned "
        f"after 24h). Tripwire: {TRIPWIRE}."
    )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            return 0
        tool = payload.get("tool_name")
        tin = payload.get("tool_input")
        if not isinstance(tin, dict):
            return 0
        homes = _homes()
        if not homes:
            return 0
        home_raw = os.path.expanduser("~")
        cwd = payload.get("cwd")
        cwd = cwd if isinstance(cwd, str) and cwd else None
        target = None
        if tool in ("Bash", "PowerShell"):
            command = tin.get("command")
            if isinstance(command, str):
                target = _scan(command, cwd, homes, home_raw)
        elif tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            path = tin.get("file_path") or tin.get("notebook_path")
            if isinstance(path, str) and _is_home_child(path, _norm(cwd) if cwd else None, homes, home_raw):
                target = path
        if not target:
            return 0
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": _deny_reason(target),
        }}))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
