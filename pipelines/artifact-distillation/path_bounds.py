"""The one path check of the /distill plugin side: a run touches its repo and its run folder, nothing else.

Every refusal is a PathRefusal. Containment is judged after links are resolved, by folder, never by string
prefix. Also the safe way to find and run a program. Standard library only: distill_mechanical.py imports
this module, so it imports nothing from it.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path, PurePath, PureWindowsPath
from typing import Dict, FrozenSet, Iterable, Iterator, List, Optional, Sequence, Tuple, Union

ESCAPES = "path-escapes-repo"
UNREADABLE = "refusal-list-unreadable"
LOCAL_PROGRAM = "program-in-current-folder"
REFUSAL_KEY = "distill.refused_repos"
SENDERS_KEY = "distill.refused_senders"
WORDS_KEY = "distill.refused_words"
HISTORY_KEY = "distill.no_history_repos"
_SENDER_LINE = re.compile(r"^(?:from|from_repo|sender|source_repo):[ \t]*[\"']?([^\s\"'#]+)", re.M)
_MEMO_FOLDER = re.compile(r"(?:^|/)cross-repo/(?:archive|inbox)/")
_REPARSE_POINT = 0x400  # Windows junctions are reparse points that islink() does not report
_LOOKED_UP = ("git", "machine-local", "coordinator-invoke", "learn-lessons-reconcile-candidates")
_GIT_REDIRECTS = frozenset((
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX"))

PathLike = Union[str, "os.PathLike[str]"]
_Id = Tuple[int, int]


class PathRefusal(Exception):
    """A path this run may not touch, or an unreadable refusal list; `code` is the halt name."""

    def __init__(self, code: str, detail: str) -> None:
        detail = detail.replace("\\\\", "\\")  # paths are quoted with !r, which doubles a Windows separator
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def child_env() -> Dict[str, str]:
    """os.environ without the variables that point git elsewhere, and with the current folder off the
    program search: no relative PATH entry, and no Windows lookup there."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in _GIT_REDIRECTS}
    env["PATH"] = os.pathsep.join(_path_folders())
    env["NoDefaultCurrentDirectoryInExePath"] = "1"
    return env


def _endings(windows: bool) -> List[str]:
    """The file-name endings a program may carry; just the bare name off Windows."""
    if not windows:
        return [""]
    listed = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e]
    return list(dict.fromkeys(spelled for e in listed for spelled in (e, e.lower())))


def _path_folders() -> Iterator[str]:
    """The absolute PATH entries; an empty or relative one would search under the current folder."""
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        entry = entry.strip('"')
        if os.path.isabs(entry):
            yield entry


def find_program(name: str, windows: bool = os.name == "nt") -> Optional[str]:
    """The file `name` runs, looked up in absolute PATH entries only; None when there is none."""
    endings = _endings(windows)
    if windows and os.path.splitext(name)[1].lower() in {e.lower() for e in endings}:
        endings = [""] + endings
    for folder in _path_folders():
        for ending in endings:
            cand = os.path.join(folder, name + ending)
            if os.path.isfile(cand) and shutil.which(cand) == cand:
                return cand
    return None


def refuse_local_programs(folders: Iterable[PathLike], windows: bool = os.name == "nt") -> None:
    """On Windows, raise PathRefusal(`program-in-current-folder`) when one of `folders` holds a program
    a run looks up by name. A folder that is itself an absolute PATH entry is exempt.
    """
    if not windows:
        return
    on_path = {_identity(Path(entry)) for entry in _path_folders()} - {None}
    endings = _endings(True)
    for folder in folders:
        if _identity(Path(folder)) in on_path:
            continue
        for name in _LOOKED_UP:
            for ending in endings:
                cand = Path(folder) / (name + ending)
                if cand.is_file():
                    raise PathRefusal(LOCAL_PROGRAM, f"{str(cand)!r} would be run in place of the real "
                                                     f"{name!r}; move it out of that folder")


def run_program(argv: Sequence[str], cwd: PathLike, timeout: float = 600, **kw) -> subprocess.CompletedProcess:
    """subprocess.run with captured UTF-8 text and child_env; `kw` overrides.

    A leading "git" is replaced by find_program's answer; FileNotFoundError when there is none.
    """
    argv = list(argv)
    if argv and argv[0] == "git":
        found = find_program("git")
        if found is None:
            raise FileNotFoundError("git is in no absolute PATH entry")
        argv[0] = found
    if "stdout" not in kw and "stderr" not in kw:
        kw.setdefault("capture_output", True)
    if kw.setdefault("text", True):
        kw.setdefault("encoding", "utf-8")
    kw.setdefault("env", child_env())
    kw.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return subprocess.run(argv, cwd=str(cwd), timeout=timeout, **kw)


def settings_home() -> Path:
    return Path(os.environ.get("COORDINATOR_SETTINGS_HOME") or Path.home() / ".agent-coordinator-settings")


def _machine_local_argv() -> Optional[List[str]]:
    """argv for machine-local: PATH, else <settings-home>/bin; None when the box has none."""
    found = find_program("machine-local")
    if found:
        return [found]
    suffixes = (".exe", ".cmd") if os.name == "nt" else ("",)
    for suffix in suffixes:
        cand = settings_home() / "bin" / ("machine-local" + suffix)
        if cand.is_file():
            return [str(cand)]
    return None


def _machine_list(key: str) -> List[str]:
    """The entries of a machine-local array; empty when the key or the CLI is absent.

    Raises PathRefusal(`refusal-list-unreadable`) when the reader fails, or the key is set but names nothing.
    """
    argv = _machine_local_argv()
    if argv is None:
        return []
    try:
        done = subprocess.run(
            argv + ["get", key], capture_output=True, text=True, encoding="utf-8", timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=child_env(),
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise PathRefusal(UNREADABLE, f"cannot read {key}: {exc}") from exc
    # trap: a crashed Python reader exits 1 too, so absence needs the reader's own words as well.
    absent = (f"key '{key}' not found", f"key '{key}' is declared but not set")
    if done.returncode == 1 and any(words in done.stderr for words in absent):
        return []
    if done.returncode != 0:
        raise PathRefusal(
            UNREADABLE, f"machine-local get {key} exited {done.returncode}: {done.stderr.strip()}")
    if not done.stdout.strip():
        raise PathRefusal(UNREADABLE, f"{key} is set but empty; remove the key to list none")
    return done.stdout.splitlines()


def _folder_list(key: str) -> List[Path]:
    entries = _machine_list(key)
    for entry in entries:
        if not os.path.isabs(entry):
            raise PathRefusal(UNREADABLE, f"{key} entry {entry!r} is not an absolute path")
        if not os.path.isdir(entry):
            raise PathRefusal(UNREADABLE, f"{key} entry {entry!r} is not an existing folder")
    return [Path(entry) for entry in entries]


def refused_repos() -> List[Path]:
    """The repos on machine-local `distill.refused_repos`; empty when the key or the CLI is absent.

    Raises PathRefusal(`refusal-list-unreadable`) when the list cannot be read, or an entry is not an
    absolute path to an existing folder.
    """
    return _folder_list(REFUSAL_KEY)


def refused_sender_names() -> List[str]:
    """The repo names on machine-local `distill.refused_senders`; a name needs no folder on this machine."""
    names = _machine_list(SENDERS_KEY)
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise PathRefusal(UNREADABLE, f"{SENDERS_KEY} entry {name!r} is not a repo name")
    return names


def no_history_names() -> List[str]:
    """The folder names of the repos on machine-local `distill.no_history_repos`."""
    names = _machine_list(HISTORY_KEY)
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise PathRefusal(UNREADABLE, f"{HISTORY_KEY} entry {name!r} is not a repo folder name")
    return names


def refused_path_words() -> List[str]:
    """The entries of machine-local `distill.refused_words`: a word, or `<repo folder>:<word>` for one repo.

    A word is matched anywhere in a document's path, in any case. Three characters at least: a shorter one
    would leave out most of a repo by accident.
    """
    words = _machine_list(WORDS_KEY)
    for word in words:
        if not re.fullmatch(r"(?:[A-Za-z0-9._-]+:)?[A-Za-z0-9._-]{3,}", word):
            raise PathRefusal(UNREADABLE, f"{WORDS_KEY} entry {word!r} is not a word of three or more characters, "
                                          "or <repo folder>:<word>")
    return words


def _is_link(path: str) -> bool:
    try:
        info = os.lstat(path)
    except (OSError, ValueError):
        return False
    return os.path.islink(path) or bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)


def linked_run_folders(repo: PathLike) -> List[str]:
    """`state`, `state/warp` and the run folders in it that are links or Windows junctions, relative to `repo`:
    the engine's run-record clean-up may delete through one, outside the repo."""
    warp = os.path.join(os.fspath(repo), "state", "warp")
    found = [name for name, path in (("state", os.path.dirname(warp)), ("state/warp", warp)) if _is_link(path)]
    try:
        with os.scandir(warp) as entries:
            found += sorted(f"state/warp/{e.name}" for e in entries if _is_link(e.path))
    except FileNotFoundError:
        pass
    return found


def _identity(path: Path) -> Optional[_Id]:
    try:
        info = os.stat(path)
    except (OSError, ValueError):
        return None
    return (info.st_dev, info.st_ino)


def _chain_ids(folder: Path, cache: Dict[Path, FrozenSet[_Id]]) -> FrozenSet[_Id]:
    """Identities of `folder` and each existing ancestor."""
    known = cache.get(folder)
    if known is None:
        above = frozenset() if folder.parent == folder else _chain_ids(folder.parent, cache)
        own = _identity(folder)
        known = cache[folder] = above if own is None else above | {own}
    return known


def _under(root: Path, path: Path, cache: Dict[Path, FrozenSet[_Id]]) -> bool:
    """Both already resolved. The identity comparison covers case and alias spellings of one folder."""
    if path.is_relative_to(root):
        return True
    wanted = _identity(root)
    if wanted is None:
        return False
    return _identity(path) == wanted or wanted in _chain_ids(path.parent, cache)


def contained(root: PathLike, path: PathLike) -> bool:
    """True when `path`, links resolved, is `root` or lies under it. Never reads the refusal list."""
    try:
        return _under(Path(root).resolve(), Path(path).resolve(), {})
    except (OSError, ValueError, RuntimeError):
        return False


def _pointer(file: Path, prefix: str) -> Path:
    """The resolved folder a `.git` or `commondir` file names; PathRefusal when it cannot be told."""
    try:
        if not file.is_file():
            raise ValueError("not a file")
        text = file.read_text(encoding="utf-8").strip()
        if not text.startswith(prefix) or not text[len(prefix):].strip():
            raise ValueError(f"does not read {prefix + '<folder>'!r}")
        return (file.parent / text[len(prefix):].strip()).resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        raise PathRefusal(ESCAPES, f"{str(file)!r} cannot be read, so the repo that owns it is unknown "
                                   f"while {REFUSAL_KEY} is set: {exc}") from exc


def _present(path: Path) -> bool:
    try:
        os.lstat(path)
    except PermissionError as exc:
        raise PathRefusal(ESCAPES, f"{str(path)!r} cannot be read, so the repo that owns it is unknown "
                                   f"while {REFUSAL_KEY} is set: {exc}") from exc
    except (OSError, ValueError):
        return False
    return True


def _own_store(folder: Path) -> Optional[Path]:
    """The shared git folder of `folder` itself: through its `.git`, or as a git folder. Else None."""
    dot_git = folder / ".git"
    if _present(dot_git):
        store = dot_git.resolve() if dot_git.is_dir() else _pointer(dot_git, "gitdir:")
    elif (folder / "HEAD").is_file() and ((folder / "objects").is_dir() or (folder / "commondir").is_file()):
        store = folder
    else:
        return None
    common = store / "commondir"
    return _pointer(common, "") if _present(common) else store


def _store_above(folder: Path, cache: Dict[Path, Optional[Path]]) -> Optional[Path]:
    """The shared git folder named by the nearest `.git` at or above `folder`."""
    if folder not in cache:
        if _present(folder / ".git"):
            cache[folder] = _own_store(folder)
        else:
            cache[folder] = None if folder.parent == folder else _store_above(folder.parent, cache)
    return cache[folder]


class RefusedList:
    """The listed folders, and every worktree or redirected `.git` sharing a listed repo's git data.

    `roots` are the listed folders; iterating yields them resolved. A listed plain subfolder counts only
    for itself.
    """

    def __init__(self, roots: Iterable[PathLike]) -> None:
        self._chains: Dict[Path, FrozenSet[_Id]] = {}
        self._stores: Dict[Path, Optional[Path]] = {}
        try:
            resolved = [Path(r).resolve() for r in roots]
        except (OSError, ValueError, RuntimeError) as exc:
            raise PathRefusal(UNREADABLE, f"a {REFUSAL_KEY} entry cannot be resolved: {exc}") from exc
        self._roots = [(root, _own_store(root)) for root in resolved]

    def __iter__(self) -> Iterator[Path]:
        return (root for root, _ in self._roots)

    def __len__(self) -> int:
        return len(self._roots)

    def holding(self, resolved: PathLike) -> Optional[Path]:
        """The listed root the resolved path belongs to, else None.

        With a non-empty list, raises PathRefusal when the repo owning the path cannot be told.
        """
        if not self._roots:
            return None
        path = Path(resolved)
        for root, own in self._roots:
            if _under(root, path, self._chains) or (own is not None and _under(own, path, self._chains)):
                return root
        store = _store_above(path, self._stores)
        if store is None:
            return None
        for root, own in self._roots:
            if _under(root, store, self._chains) or (own is not None and _under(own, store, self._chains)):
                return root
        return None


_remembered: Optional[RefusedList] = None
_senders: FrozenSet[str] = frozenset()
_words: FrozenSet[str] = frozenset()
_no_history: FrozenSet[str] = frozenset()


def read_refusals() -> RefusedList:
    """Read the machine-local refusal lists now and remember them; every command starts with this."""
    global _remembered, _senders, _words, _no_history
    listed = RefusedList(refused_repos())
    _senders = frozenset(n.lower() for n in (*(root.name for root in listed), *refused_sender_names()))
    _words = frozenset(w.lower() for w in refused_path_words())
    _no_history = frozenset(n.lower() for n in no_history_names())
    _remembered = listed
    return _remembered


def refusals() -> RefusedList:
    """The remembered list, read now if nothing has read it yet."""
    return read_refusals() if _remembered is None else _remembered


def senders() -> FrozenSet[str]:
    """Lower-case names of the repos whose documents are left out: `distill.refused_senders`, and the folder
    name of every repo on `distill.refused_repos`."""
    refusals()
    return _senders


def path_words() -> FrozenSet[str]:
    """Lower-case entries of `distill.refused_words`."""
    refusals()
    return _words


def _folder_name(repo: PathLike) -> str:
    return os.path.basename(os.path.abspath(repo)).lower()


def may_search_old_commits(repo: PathLike) -> bool:
    """False for a repo on `distill.no_history_repos`: no name is looked up in the files of an old commit."""
    refusals()
    return _folder_name(repo) not in _no_history


def senders_for(repo: PathLike) -> FrozenSet[str]:
    """senders() without the folder name of `repo` itself: a listed repo's own documents are not left out there."""
    return senders() - {_folder_name(repo)}


def _inside(repo: PathLike, rel: PathLike) -> str:
    """`rel` with "/", relative to `repo` when it is an absolute path spelled under it: a folder above the
    repo says nothing about a document."""
    text = str(rel).replace("\\", "/")
    if os.path.isabs(text):
        try:
            return Path(text).relative_to(os.path.abspath(repo)).as_posix()
        except ValueError:
            pass
    return text


def has_listed_word(repo: PathLike, rel: PathLike) -> bool:
    """True when the path `rel` in `repo` contains a word that path_words() lists for every repo, or for this one."""
    folder = _folder_name(repo)
    words = [word for scope, _, word in (entry.rpartition(":") for entry in path_words()) if scope in ("", folder)]
    return bool(words) and any(word in _inside(repo, rel).lower() for word in words)


def names_refused_sender(repo: PathLike, text: str) -> bool:
    """True when `text` contains the name of a repo in senders_for(repo) as a whole word."""
    return any(re.search(f"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", text.lower()) for name in senders_for(repo))


def from_refused_sender(repo: PathLike, rel: str) -> bool:
    """True when the document `rel` in `repo` came from a repo in senders_for(repo), by its header, or has the name of
    one, or a word in path_words(), in its path.

    An existing cross-repo memo whose sender neither tells counts as refused, and so does a file in a listed repo.
    An absent file, or one outside `repo`, is judged by its name alone and not opened. Always False with no
    senders and no words listed.
    """
    names = senders_for(repo)
    rel = _inside(repo, rel)
    if has_listed_word(repo, rel):
        return True
    if not names:
        return False
    leaf = rel.rsplit("/", 1)[-1].lower()
    if names_refused_sender(repo, rel):
        return True
    file = Path(repo) / rel
    if not os.path.lexists(file):
        return False
    try:
        resolved = file.resolve()
    except (OSError, ValueError, RuntimeError):
        return False
    if refusals().holding(resolved) is not None:
        return True
    if not contained(repo, resolved):
        return False
    try:
        text = file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        text = ""
    header = text if rel.endswith((".yaml", ".yml")) else ""
    if text.startswith("---"):
        header = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.M)[1:2]
        header = header[0] if header else ""
    found = [who.lower() for who in _SENDER_LINE.findall(header)]
    if not found:
        return bool(_MEMO_FOLDER.search(rel)) and "-em-" not in leaf and leaf != "readme.md"
    return any(who == name or who.startswith(name + "-") for who in found for name in names)


def listed_under(root: PathLike) -> List[str]:
    """The listed folders strictly inside `root`, relative to it with "/", sorted."""
    top = Path(root).resolve()
    wanted = _identity(top)
    found = set()
    for listed in refusals():
        names: List[str] = []
        current = listed
        while current.parent != current:
            names.append(current.name)
            current = current.parent
            if current == top or (wanted is not None and _identity(current) == wanted):
                found.add("/".join(reversed(names)))
                break
    return sorted(found)


class Bounds:
    """What one run may touch: `repo`, `run_dir`, and for transcripts this repo's own project folder.

    `run_dir` may be relative to the repo and may lie outside it, but never around it. `refused=None`
    uses the remembered machine-local list. Construction and every method raise PathRefusal.
    """

    def __init__(self, repo: PathLike, run_dir: Optional[PathLike] = None,
                 refused: Optional[Iterable[PathLike]] = None) -> None:
        self._parents: Dict[Path, Path] = {}
        self._chains: Dict[Path, FrozenSet[_Id]] = {}
        if refused is None:
            self._refused = refusals()
        else:
            self._refused = refused if isinstance(refused, RefusedList) else RefusedList(refused)
        spelled = Path(os.path.abspath(repo))
        self.repo = self._resolve(spelled, "--repo-root")
        self._slugs = {re.sub(r"[^A-Za-z0-9]", "-", str(p)) for p in (spelled, self.repo)}
        self._not_refused(self.repo, repo, "--repo-root")
        self._roots = [self.repo]
        if run_dir is not None:
            run = self._resolve(self._absolute(run_dir, "run folder"), "run folder")
            self._not_refused(run, run_dir, "run folder")
            if run != self.repo and _under(run, self.repo, self._chains):
                raise PathRefusal(ESCAPES, f"run folder: {str(run_dir)!r} contains the repo, "
                                           "so it would admit everything")
            self._roots.append(run)

    def _absolute(self, path: PathLike, what: str) -> Path:
        """`path` joined to the repo; text is read with either separator, a path object as it is."""
        text = os.fspath(path)
        if not isinstance(path, PurePath):
            text = text.replace("\\", "/")
        if not text:
            raise PathRefusal(ESCAPES, f"{what}: an empty path names nothing")
        if PureWindowsPath(text).drive and not os.path.isabs(text):
            raise PathRefusal(ESCAPES, f"{what}: {text!r} names a drive, so it is not inside this repo")
        return Path(text) if os.path.isabs(text) else self.repo / text

    def _resolve(self, path: Path, what: str) -> Path:
        try:
            if ".." in path.parts or path.parent == path:
                return path.resolve()
            parent = self._parents.get(path.parent)
            if parent is None:
                parent = self._parents[path.parent] = path.parent.resolve()
            leaf = parent / path.name
            return leaf.resolve() if _is_link(str(leaf)) else leaf
        except (OSError, ValueError, RuntimeError) as exc:
            raise PathRefusal(ESCAPES, f"{what}: {str(path)!r} cannot be resolved: {exc}") from exc

    def _not_refused(self, resolved: Path, given: object, what: str) -> None:
        root = self._refused.holding(resolved)
        if root is not None:
            raise PathRefusal(ESCAPES, f"{what}: {str(given)!r} is in {str(root)!r}, or shares its git data; "
                                       f"that folder is on {REFUSAL_KEY}")

    def _allowed(self, resolved: Path) -> bool:
        return any(_under(root, resolved, self._chains) for root in self._roots)

    def _checked(self, path: PathLike, what: str) -> Path:
        """The resolved path, refused when `path` as spelled names another file than the one checked."""
        joined = self._absolute(path, what)
        resolved = self._resolve(joined, what)
        text = os.fspath(path)
        # Where "\" is an ordinary character, a later reader opening the text as given must get this file.
        if os.sep == "/" and not isinstance(path, PurePath) and "\\" in text:
            literal = self.repo / text
            if os.path.lexists(literal):
                named = _identity(literal)
                if named is None or named != _identity(resolved):
                    raise PathRefusal(ESCAPES, f"{what}: {text!r} exists as spelled and is another file "
                                               f"than {str(resolved)!r}")
        return resolved

    def not_listed(self, path: PathLike, what: str) -> Path:
        """The resolved form of a path that may lie outside the repo, but never in a listed repo."""
        resolved = self._checked(path, what)
        self._not_refused(resolved, path, what)
        return resolved

    def check(self, path: PathLike, what: str) -> Path:
        """The resolved form of a repo-relative or absolute path inside the repo or the run folder.

        `what` names the input the path came from, for the refusal detail.
        """
        resolved = self.not_listed(path, what)
        if not self._allowed(resolved):
            raise PathRefusal(ESCAPES, f"{what}: {str(path)!r} resolves to {str(resolved)!r}, "
                                       "outside the repo and the run folder")
        return resolved

    def transcript(self, folder: PathLike) -> Path:
        """The resolved transcript folder, its journal.jsonl checked too.

        Also admits `<Claude config>/projects/<slug of this repo>/`, which no other method does.
        """
        what = "--transcript-dir"
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
        projects = self._resolve(Path(os.path.abspath(config / "projects")), what)
        # A project folder that is itself a link would hand this repo another one's transcripts.
        own = [projects / slug for slug in self._slugs if not _is_link(str(projects / slug))]

        def one(path: Path, given: object) -> Path:
            resolved = self._resolve(path, what)
            self._not_refused(resolved, given, what)
            if not (self._allowed(resolved) or any(_under(r, resolved, self._chains) for r in own)):
                raise PathRefusal(ESCAPES, f"{what}: {str(given)!r} resolves to {str(resolved)!r}, "
                                           "not a transcript folder of this repo")
            return resolved

        resolved = one(self._absolute(folder, what), folder)
        journal = resolved / "journal.jsonl"
        one(journal, journal)
        return resolved

    def tree(self, folder: PathLike, what: str) -> None:
        """Check `folder`, every link under it and what those links reach. An absent folder passes."""
        top = self._absolute(folder, what)
        if not os.path.lexists(top):
            return
        pending = [self.check(folder, what)]
        seen = set()
        while pending:
            current = pending.pop()
            if current in seen or not current.is_dir():
                continue
            seen.add(current)
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        child = current / entry.name
                        if _is_link(entry.path):
                            pending.append(self.check(child, what))
                        elif entry.is_dir(follow_symlinks=False):
                            self._not_refused(child, child, what)
                            pending.append(child)
            except OSError as exc:
                raise PathRefusal(ESCAPES, f"{what}: {str(current)!r} cannot be listed: {exc}") from exc

    def repo_root(self, recorded: object) -> None:
        """Refuse a recorded repoRoot that is not this repo. Absent, empty and "." pass."""
        if recorded in (None, "", "."):
            return
        if isinstance(recorded, str):
            try:
                resolved = self._resolve(self._absolute(recorded, "repoRoot"), "repoRoot")
            except PathRefusal:
                resolved = None
            if resolved is not None and (resolved == self.repo or (
                    _identity(self.repo) is not None and _identity(resolved) == _identity(self.repo))):
                return
        raise PathRefusal(ESCAPES, f"repoRoot: recorded {recorded!r} is not this repo {str(self.repo)!r}; "
                                   "move a run to this repo with rebase-prepared")
