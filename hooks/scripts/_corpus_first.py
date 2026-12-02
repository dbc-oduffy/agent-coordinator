"""Declared-corpus-first leaf: repo declaration loader, topic and band tests, session ledger.

Contract: coordinator/contract/corpus-first-declaration.md. Fail-open invariant: every function
returns None / False / no-op on any error, and a repo with no declaration gets no refusal. Trap: this
module spawns no child process and touches no network; the spawn census walks it from its hosts.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

DECLARATION_REL = (".claude", "corpus-first.json")
LEDGER_REL = ("state", "corpus-first-ledger.jsonl")
ROTATED_SUFFIX = ".old"
MAX_LEDGER_BYTES = 1_048_576
ROW_VERSION = 1
ROW_KEYS = ("v", "ts", "session_id", "tool", "query", "declared_band", "empty")
DEFAULT_BAND_PARAMS = ("source", "bands")
MIN_TOKEN_LEN = 4
MIN_SHARED_TOKENS = 2
CORPUS_TOOLS = frozenset({"project_semantic_search", "project_rag_blended_query", "project_band_search"})
MAX_QUERY_CHARS = 200
STOPWORDS = frozenset(
    "about after also been from have into just like more most only other over some such than that "
    "their them then there these they this those very what when where which while will with would "
    "your docs doc documentation guide how does".split()
)

_URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_cache: dict[str, tuple[float, dict | None]] = {}


def ledger_path() -> Path:
    """Return `<settings_home>/state/corpus-first-ledger.jsonl`."""
    env = os.environ.get("COORDINATOR_SETTINGS_HOME")
    home = Path(env) if env else Path.home() / ".coordinator-claude-settings"
    return home.joinpath(*LEDGER_REL)


def _repo_root(cwd) -> Path | None:
    try:
        start = Path(cwd).resolve()
    except (TypeError, ValueError, OSError):
        return None
    for d in (start, *start.parents):
        if (d / ".git").exists():
            return d
    return None


def _str_list(value, lower: bool = True) -> list[str] | None:
    if not isinstance(value, list):
        return None
    out = []
    for item in value:
        if not isinstance(item, str):
            return None
        item = item.strip()
        if item:
            out.append(item.lower() if lower else item)
    return out


def _parse(raw) -> dict | None:
    if not isinstance(raw, dict) or raw.get("v") != 1:
        return None
    bands = _str_list(raw.get("bands"))
    if not bands:
        return None
    params = _str_list(raw.get("band_params", list(DEFAULT_BAND_PARAMS)), lower=False)
    topics = _str_list(raw.get("topic_terms", []))
    hosts = _str_list(raw.get("doc_hosts", []))
    if params is None or topics is None or hosts is None:
        return None
    remedy = raw.get("remedy", "")
    entry = raw.get("entry_point", "")
    domain = raw.get("domain", "")
    if not all(isinstance(x, str) for x in (remedy, entry, domain)):
        return None
    return {
        "v": 1,
        "domain": domain,
        "bands": bands,
        "band_params": params or list(DEFAULT_BAND_PARAMS),
        "topic_terms": topics,
        "doc_hosts": hosts,
        "remedy": remedy,
        "entry_point": entry,
    }


def load_declaration(cwd) -> dict | None:
    """Return the validated declaration for the repo holding `cwd`, or None.

    None covers: no `.git` ancestor, no file, unreadable or malformed file, wrong `v`, empty `bands`.
    Cached per process by path and mtime.
    """
    try:
        root = _repo_root(cwd)
        if root is None:
            return None
        path = root.joinpath(*DECLARATION_REL)
        mtime = path.stat().st_mtime
        key = str(path)
        hit = _cache.get(key)
        if hit is not None and hit[0] == mtime:
            return hit[1]
        try:
            decl = _parse(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            decl = None
        _cache[key] = (mtime, decl)
        return decl
    except Exception:
        return None


def _host_matches(host: str, declared: str) -> bool:
    return host == declared or host.endswith("." + declared)


def is_declared_topic(decl, text) -> bool:
    """True when `text` holds a declared topic term (case-insensitive, word-bounded) or a declared doc-host URL."""
    try:
        if not decl or not isinstance(text, str) or not text:
            return False
        for term in decl.get("topic_terms", []):
            if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.IGNORECASE):
                return True
        hosts = decl.get("doc_hosts", [])
        if hosts:
            for url in _URL_RE.findall(text):
                host = (urlparse(url).hostname or "").lower()
                if any(_host_matches(host, h) for h in hosts):
                    return True
        return False
    except Exception:
        return False


def names_declared_band(decl, tool_input) -> bool:
    """True when any `band_params` value in `tool_input` (str, comma list, or list) starts with a declared prefix."""
    try:
        if not decl or not isinstance(tool_input, dict):
            return False
        prefixes = tuple(decl.get("bands", []))
        for param in decl.get("band_params", list(DEFAULT_BAND_PARAMS)):
            value = tool_input.get(param)
            items = value if isinstance(value, list) else [value]
            for item in items:
                if not isinstance(item, str):
                    continue
                for part in item.split(","):
                    if part.strip().lower().startswith(prefixes):
                        return True
        return False
    except Exception:
        return False


def _rotate_if_large(path: Path) -> None:
    try:
        if path.stat().st_size > MAX_LEDGER_BYTES:
            os.replace(path, path.with_name(path.name + ROTATED_SUFFIX))
    except OSError:
        return


def record(session_id, tool, query, declared_band, empty) -> None:
    """Append one ledger row for a corpus query outcome. Never raises."""
    try:
        if not isinstance(session_id, str) or not session_id:
            return
        row = {
            "v": ROW_VERSION,
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "session_id": session_id,
            "tool": tool if isinstance(tool, str) else None,
            "query": (query if isinstance(query, str) else "")[:MAX_QUERY_CHARS],
            "declared_band": bool(declared_band),
            "empty": bool(empty),
        }
        line = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
        path = ledger_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _rotate_if_large(path)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except Exception:
        return


def _read_rows(path: Path) -> list[dict]:
    rows: list[dict] = []
    for p in (path.with_name(path.name + ROTATED_SUFFIX), path):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def _content_tokens(text) -> set[str]:
    if not isinstance(text, str):
        return set()
    return {t for t in _TOKEN_RE.findall(text.lower()) if len(t) >= MIN_TOKEN_LEN and t not in STOPWORDS}


def _shares_enough(want: set[str], have: set[str]) -> bool:
    need = min(MIN_SHARED_TOKENS, len(want), len(have))
    return need > 0 and len(want & have) >= need


def empty_declared_query_for(session_id, text) -> bool:
    """True when this session recorded an empty declared-band query sharing at least MIN_SHARED_TOKENS content tokens with `text` (or every token of the shorter side)."""
    try:
        if not isinstance(session_id, str) or not session_id:
            return False
        want = _content_tokens(text)
        if not want:
            return False
        for row in _read_rows(ledger_path()):
            if (
                row.get("session_id") == session_id
                and row.get("declared_band") is True
                and row.get("empty") is True
                and _shares_enough(want, _content_tokens(row.get("query")))
            ):
                return True
        return False
    except Exception:
        return False
