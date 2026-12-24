"""What each architecture-atlas page describes: its paths, directories and tied code names.

Standard library plus yaml; reads the atlas directory only, never git. All paths returned are
repo-root-relative with forward slashes. Consumed by survey_select_step.py.
"""
from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml

INDEX_ROW_RE = re.compile(r"^\|\s*\[([^\]]+)\]\([^)]*\)\s*\|\s*`([^`]+)`")
_FILE_INDEX_RE = re.compile(
    r"^\s*(?:[-*]\s+|\|\s*)?`?([^\s`|>]+)`?\s*->\s*`?([A-Za-z0-9._-]+)`?\s*\|?\s*$"
)
# Links are relative to the page's place in the repo, which holds for a copied atlas too.
_PAGE_DIR = "docs/architecture/systems"
_ATLAS_ROOT = "docs/architecture"
_PATH_KEY = re.compile(r"^(entry_points|path|paths|file|files|.*_(path|paths|file|files))$")
_SPAN_RE = re.compile(r"(`+)(.+?)\1", re.S)
_LINK_RE = re.compile(r"\]\(\s*<?([^)\s>]+)>?[^)]*\)")
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_LINES_RE = re.compile(r":(\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*)$")
_IDENT_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
_MODULE_RE = re.compile(r"[A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*)*")
_PATHISH_RE = re.compile(r"[\w.@+*?\[\]/-]+")
_FILE_EXT_RE = re.compile(
    r"\.(py|pyi|js|mjs|cjs|jsx|ts|tsx|md|mdc|json|jsonl|yaml|yml|toml|ini|cfg|sh|bash|ps1|cmd|bat|"
    r"txt|html|css|sql|rs|go|c|cc|cpp|h|hpp|cs|lock|uproject|uplugin)$"
)
_CODE_EXTS = frozenset({
    ".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".sh", ".bash", ".ps1", ".rs", ".go", ".c", ".cc", ".cpp", ".cs",
})
_PLAIN_FILES = frozenset({
    "Makefile", "Dockerfile", "LICENSE", "SHA256SUMS", ".gitignore", ".gitattributes",
})
_MAX_RANGE = 5000


@dataclass
class PageFacts:
    """One page's description.

    `paths` maps a cited file to its cited line numbers (ranges expanded). Before
    resolve_bare_names it may hold bare or partial file names. `directories` holds directories and
    globs. `names_by_path` holds the code identifiers written in the same block as a path.
    `modules` holds every backticked name that may be a code file written without its extension.
    `page_path` is the page's file, under the atlas directory as given; its name can differ from `name`.
    """

    name: str
    retired: bool = False
    paths: dict[str, list[int]] = field(default_factory=dict)
    directories: set[str] = field(default_factory=set)
    names_by_path: dict[str, set[str]] = field(default_factory=dict)
    modules: set[str] = field(default_factory=set)
    page_path: Path | None = None


def _expand_braces(text: str) -> list[str]:
    m = re.search(r"\{([^{}]*,[^{}]*)\}", text)
    if not m:
        return [text]
    out: list[str] = []
    for choice in m.group(1).split(","):
        out.extend(_expand_braces(text[:m.start()] + choice.strip() + text[m.end():]))
    return out


def _line_numbers(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        low, _, high = part.partition("-")
        first = int(low)
        last = int(high) if high else first
        out.extend(range(first, min(max(first, last), first + _MAX_RANGE) + 1))
    return out


def _is_file_name(token: str) -> bool:
    base = token.rsplit("/", 1)[-1]
    return base in _PLAIN_FILES or bool(_FILE_EXT_RE.search(base))


def _add_path(facts: PageFacts, path: str, lines: Iterable[int]) -> None:
    facts.paths[path] = sorted(set(facts.paths.get(path, [])) | set(lines))


def _take_token(facts: PageFacts, word: str) -> tuple[list[str], set[str]]:
    """Record one word as a path or directory; return the file paths added and any `::` names."""
    word = word.strip("()<>\"'").rstrip(",;:.").strip("()\"'")
    word, sep, symbol = word.partition("::")
    names = set(_IDENT_RE.findall(symbol.split("(")[0])) if sep else set()
    lines: list[int] = []
    m = _LINES_RE.search(word)
    if m:
        lines, word = _line_numbers(m.group(1)), word[:m.start()]
    files: list[str] = []
    for token in _expand_braces(word):
        if token.startswith("./"):
            token = token[2:]
        if not token or token.startswith(("/", "-", "~")) or "//" in token:
            continue
        if not _PATHISH_RE.fullmatch(token):
            continue
        is_dir = token.endswith("/")
        token = token.rstrip("/")
        if token == _ATLAS_ROOT or token.startswith(_ATLAS_ROOT + "/"):
            continue
        glob = any(ch in token for ch in "*?[")
        if glob:
            if "/" in token:
                facts.directories.add(token)
        elif not is_dir and _is_file_name(token):
            _add_path(facts, token, lines)
            files.append(token)
        elif is_dir or "/" in token:
            facts.directories.add(token)
    return files, names


def _blocks(body: str) -> Iterable[str]:
    """Paragraphs, bullets, table rows and headings; fenced code is skipped."""
    block: list[str] = []
    fence = ""
    for line in body.splitlines():
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
            continue
        single = stripped.startswith(("|", "#"))
        opens_fence = stripped.startswith(("```", "~~~"))
        if block and (not stripped or single or opens_fence or _BULLET_RE.match(line)):
            yield "\n".join(block)
            block = []
        if opens_fence:
            fence = stripped[:3]
        elif single:
            yield line
        elif stripped:
            block.append(line)
    if block:
        yield "\n".join(block)


def _read_block(facts: PageFacts, block: str) -> None:
    files: list[str] = []
    names: set[str] = set()
    for _ticks, span in _SPAN_RE.findall(block):
        span = re.sub(r"\{[^{}]*\}", lambda m: re.sub(r"\s+", "", m.group(0)), span.strip())
        span = re.sub(r"(?<=\d),\s+(?=\d)", ",", span)
        bare = span[:-2] if span.endswith("()") else span
        if _MODULE_RE.fullmatch(bare) and not _is_file_name(bare):
            facts.modules.update(part for part in bare.split(".") if not part.startswith("__"))
        if _IDENT_RE.fullmatch(bare) and not _is_file_name(bare):
            name = bare.rsplit(".", 1)[-1]
            if len(name) >= 4:
                names.add(name)
            continue
        for word in span.split():
            added, symbols = _take_token(facts, word)
            files.extend(added)
            names.update(s for s in symbols if len(s) >= 4)
    for target in _LINK_RE.findall(_SPAN_RE.sub("", block)):
        if "://" in target or target.startswith(("#", "/", "mailto:")):
            continue
        target, _, anchor = target.partition("#")
        line = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", anchor)
        path = posixpath.normpath(posixpath.join(_PAGE_DIR, target))
        if path.startswith(".."):
            continue
        if line:
            path += ":" + "-".join(g for g in line.groups() if g)
        if target.endswith("/"):
            path += "/"
        files.extend(_take_token(facts, path)[0])
    if names:
        for path in files:
            facts.names_by_path.setdefault(path, set()).update(names)


def _split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    body = text[end + 4:]
    try:
        data = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        data = None
    return (data if isinstance(data, dict) else {}), body


def load_pages(atlas_dir: Path | str) -> dict[str, PageFacts]:
    """Facts for every `systems/*.md` page, retired ones included, keyed by system name."""
    pages: dict[str, PageFacts] = {}
    for page in sorted((Path(atlas_dir) / "systems").glob("*.md")):
        frontmatter, body = _split_frontmatter(page.read_text(encoding="utf-8-sig", errors="replace"))
        name = str(frontmatter.get("system") or page.stem)
        retired = str(frontmatter.get("status")).lower() == "retired"
        facts = PageFacts(name=name, retired=retired, page_path=page)
        for key, value in frontmatter.items():
            if not _PATH_KEY.match(str(key)):
                continue
            for entry in value if isinstance(value, list) else [value]:
                if isinstance(entry, str):
                    for word in entry.split():
                        _take_token(facts, word)
        for block in _blocks(body):
            _read_block(facts, block)
        pages[name] = facts
    return pages


def _clean_dirs(value: object) -> list[str]:
    if not isinstance(value, (str, list, tuple)):
        raise ValueError(f"not a directory or list of directories: {value!r}")
    values = [value] if isinstance(value, str) else value
    out: list[str] = []
    for item in values:
        for path in _expand_braces(str(item)):
            path = path.rstrip("/")
            if path and path not in out:
                out.append(path)
    return out


def load_system_dirs(
    atlas_dir: Path | str, override: Mapping | Path | str | None = None
) -> dict[str, list[str]]:
    """System name to directories: `override`, else the index root column, else file-index.md.

    `override` is a mapping or a JSON file, either bare or under a `system_dirs` key. Systems with
    no page are kept; unpaged_systems names them. Raises ValueError on a non-object override.
    """
    atlas = Path(atlas_dir)
    if override:
        data = override
        if not isinstance(data, Mapping):
            data = json.loads(Path(data).read_text(encoding="utf-8"))
        if isinstance(data, Mapping) and isinstance(data.get("system_dirs"), Mapping):
            data = data["system_dirs"]
        if not isinstance(data, Mapping):
            raise ValueError(f"{override}: not a system-to-dirs object")
        return {str(k): _clean_dirs(v) for k, v in data.items()}
    index = atlas / "systems-index.md"
    dirs: dict[str, list[str]] = {}
    if index.is_file():
        for line in index.read_text(encoding="utf-8", errors="replace").splitlines():
            m = INDEX_ROW_RE.match(line)
            if m:
                dirs[m.group(1)] = _clean_dirs(m.group(2))
    if dirs:
        return dirs
    found: dict[str, set[str]] = {}
    file_index = atlas / "file-index.md"
    if file_index.is_file():
        for line in file_index.read_text(encoding="utf-8", errors="replace").splitlines():
            m = _FILE_INDEX_RE.match(line)
            if m:
                path = m.group(1)
                # A repo-root file has no parent directory, so it stands for itself.
                found.setdefault(m.group(2), set()).add(posixpath.dirname(path) or path)
    return {name: sorted(paths) for name, paths in found.items()}


def unpaged_systems(
    pages: Mapping[str, PageFacts], system_dirs: Mapping[str, list[str]]
) -> list[str]:
    """Systems that have directories but no page."""
    return sorted(set(system_dirs) - set(pages))


def _under(path: str, dirs: Iterable[str]) -> bool:
    return any(path == d or path.startswith(d + "/") for d in dirs)


@dataclass
class KnownPaths:
    """Known files and their directories, indexed by base name for resolve_bare_names."""

    files: set[str]
    dirs: set[str]
    files_by_base: dict[str, list[str]]
    dirs_by_base: dict[str, list[str]]
    files_by_stem: dict[str, list[str]]


def _by_base(paths: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for path in paths:
        out.setdefault(posixpath.basename(path), []).append(path)
    return out


def module_stem(path: str) -> str | None:
    """The name a page may use for a code file without its extension; None for any other file."""
    stem, ext = posixpath.splitext(posixpath.basename(path))
    return stem if ext in _CODE_EXTS else None


def index_known_paths(paths: Iterable[str]) -> KnownPaths:
    """Index `paths` once, for reuse across every page resolved against them."""
    files = set(paths)
    dirs: set[str] = set()
    for path in files:
        parent = posixpath.dirname(path)
        while parent and parent not in dirs:
            dirs.add(parent)
            parent = posixpath.dirname(parent)
    by_stem: dict[str, list[str]] = {}
    for path in files:
        stem = module_stem(path)
        if stem:
            by_stem.setdefault(stem, []).append(path)
    return KnownPaths(files, dirs, _by_base(files), _by_base(dirs), by_stem)


def resolve_bare_names(
    facts: PageFacts, system_dirs: Mapping[str, list[str]], known_paths: Iterable[str] | KnownPaths
) -> PageFacts:
    """A new PageFacts with bare and partial names replaced by every matching known file or dir.

    A bare file name matches only inside the system's directories and is dropped when nothing
    matches. A partial path prefers matches inside them, and is kept as written when nothing
    matches, since it may name a removed file. A name in `modules` cites each code file of that name
    inside the system's directories, and nothing elsewhere.
    """
    index = known_paths if isinstance(known_paths, KnownPaths) else index_known_paths(known_paths)
    known, known_dirs = index.files, index.dirs
    own = system_dirs.get(facts.name, [])

    def suffix(token: str, by_base: dict[str, list[str]]) -> list[str]:
        hits = [p for p in by_base.get(posixpath.basename(token), []) if p.endswith("/" + token)]
        return sorted([p for p in hits if _under(p, own)] or hits)

    def matches(token: str) -> list[str]:
        if "/" not in token:
            hits = sorted(p for p in index.files_by_base.get(token, []) if _under(p, own))
            return hits or ([token] if token in known else [])
        if token in known:
            return [token]
        return suffix(token, index.files_by_base) or [token]

    out = PageFacts(name=facts.name, retired=facts.retired, page_path=facts.page_path)

    def carry(source: str, target: str) -> None:
        _add_path(out, target, facts.paths.get(source, []))
        if facts.names_by_path.get(source):
            out.names_by_path.setdefault(target, set()).update(facts.names_by_path[source])

    for token in facts.paths:
        for target in matches(token):
            carry(token, target)
    for name in facts.modules:
        for target in index.files_by_stem.get(name, []):
            if _under(target, own):
                _add_path(out, target, [])
    for token in facts.directories:
        if token in known:
            carry(token, token)
        elif token in known_dirs or any(ch in token for ch in "*?["):
            out.directories.add(token)
        else:
            out.directories.update(suffix(token, index.dirs_by_base) or [token])
    return out
