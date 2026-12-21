"""Machine-local group-em home: the G-EM's spawn home, outside every repo checkout.

Resolves `coordinator.group_em_home` (default `<settings-home>/group-em`), refuses a
home that lands inside a git checkout or a `repos.*` root, seeds the home idempotently, moves a
default-path legacy home into place under a liveness guard, and reads the engine's live
box-holder record. Zero-spawn on the resolve path (registry TOML read directly); only
`ensure_home` spawns `git init`. Contract: gem-cockpit-contract.md.
"""

from __future__ import annotations
from types import ModuleType

import hashlib
import os
import stat
import tempfile
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

import _engine_root
from _win_portability import no_console_spawn_kwargs, noninteractive_git_env

KEY = "coordinator.group_em_home"
# LEGACY_*: read-only fallback. LEGACY_KEY is read, never written; the LEGACY_DIRNAME dir is
# never created. Retirement: state/debt-backlog/2026-10-16-retire-general-work-home-fallback.yaml.
LEGACY_KEY = "coordinator.general_work_home"
DEFAULT_DIRNAME = "group-em"
LEGACY_DIRNAME = "general-work"
_TEMPLATE = Path(__file__).resolve().parent.parent.parent / "templates" / "group-em-home" / "home-CLAUDE.md"
_SEED_DIR = _TEMPLATE.parent / "seed"


class HomeRefused(Exception):
    """The configured home sits inside a checkout; `.checkout` names it."""

    def __init__(self, home: str, checkout: str) -> None:
        self.home = home
        self.checkout = checkout
        super().__init__(f"group-em home {home} is inside checkout {checkout}")


_REALPATH_BUDGET_S = 0.25
_STALLED: set[str] = set()


def _real(p) -> str:
    """`os.path.realpath`, bounded: a path that does not resolve within the budget (a dead network
    or automount entry) falls back to its lexical form, once per process per path."""
    raw = str(p)
    if raw in _STALLED:
        return os.path.abspath(raw)
    box: list[str] = []

    def _run() -> None:
        try:
            box.append(os.path.realpath(raw))
        except Exception:  # noqa: BLE001 -- the lexical fallback below covers it
            pass

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(_REALPATH_BUDGET_S)
    if box:
        return box[0]
    _STALLED.add(raw)
    return os.path.abspath(raw)


def _norm(p) -> str:
    return os.path.normcase(_real(p))


def _registry_layers() -> list[dict]:
    try:
        import tomllib
    except ImportError:
        # TRAP: no tomllib (Python < 3.11) silently disables the `repos.*` containment check
        # and ignores a configured home; only the `.git`-ancestor check still refuses.
        return []
    reg_dir = _engine_root._settings_home_registry_dir()
    layers = []
    for name in ("registry.local.toml", "registry.toml"):
        try:
            with (reg_dir / name).open("rb") as fh:
                layers.append(_engine_root._flatten_registry(tomllib.load(fh)))
        except (OSError, ValueError):
            continue
    return layers


def _repo_roots() -> list[str]:
    roots: list[str] = []
    for layer in _registry_layers():
        for k, v in layer.items():
            if k.startswith("repos.") and isinstance(v, str) and v:
                roots.append(v)
    return roots


def _is_checkout(root) -> bool:
    """A `repos.*` root is a checkout only when it holds `.git`; a drive root or plain folder is not."""
    return os.path.exists(os.path.join(str(root), ".git"))


def inside_checkout(path) -> str | None:
    """The checkout `path` lies in, else None: the first strict ancestor holding `.git`, or the
    first `repos.*` root holding `.git` that equals or contains it."""
    target = _norm(path)
    # Walk the real path, not the normcased one, so a refusal names the checkout as spelled.
    cur = Path(_real(path))
    for anc in cur.parents:
        if (anc / ".git").exists():
            return str(anc)
    for root in _repo_roots():
        r = _norm(root)
        if (target == r or target.startswith(r.rstrip(os.sep) + os.sep)) and _is_checkout(root):
            return root
    return None


def _configured() -> str | None:
    reg = _engine_root._settings_home_registry_dir()
    return _engine_root._registry_value(reg, KEY) or _engine_root._registry_value(reg, LEGACY_KEY) or None


def resolve_home() -> Path:
    configured = _configured()
    if configured:
        home = Path(configured)
    else:
        base = _engine_root._settings_home()
        home = base / DEFAULT_DIRNAME
        if not home.exists() and (base / LEGACY_DIRNAME).exists():
            home = base / LEGACY_DIRNAME
    hit = inside_checkout(home)
    if hit:
        raise HomeRefused(str(home), hit)
    return home


def is_home(cwd) -> bool:
    """True when `cwd` is the home or under it. A refused home is never a home."""
    try:
        home = _norm(resolve_home())
    except HomeRefused:
        return False
    c = _norm(cwd)
    return c == home or c.startswith(home.rstrip(os.sep) + os.sep)


def _under(path, root) -> bool:
    p, r = _norm(path), _norm(root)
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def _legacy_home_live(legacy: Path) -> bool:
    """True when anything runs in `legacy`. Fails closed: any error reads as live."""
    try:
        if _under(os.getcwd(), legacy):
            return True
        lib = str(Path(__file__).resolve().parents[2] / "bin" / "lib")
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import session_registry

        for row in session_registry.read_rows():
            if row.cwd and session_registry.pid_alive(row.pid) and _under(row.cwd, legacy):
                return True
        root = gem_root()
        return bool(root and _under(root, legacy))
    except Exception:
        return True


def migrate_legacy_home() -> str:
    """Rename the default-path `<settings-home>/general-work` to `group-em` when safe.

    Returns one of moved, no-legacy, configured, both-present, live, busy, refused. Only the
    default-path legacy dir moves; a configured home is never touched, neither key is written,
    and an existing target is never merged or overwritten. Never raises."""
    try:
        if _configured():
            return "configured"
        base = _engine_root._settings_home()
        legacy, target = base / LEGACY_DIRNAME, base / DEFAULT_DIRNAME
        if not legacy.exists():
            return "no-legacy"
        if target.exists():
            return "both-present"
        if inside_checkout(target):
            return "refused"
        if _legacy_home_live(legacy):
            return "live"
        os.rename(legacy, target)
        return "moved"
    except OSError:
        return "busy"
    except Exception:
        return "live"


#: Machine-local runtime state the home never commits: memo-outbox sent copies and ledger,
#: subagent share. The home's history records its own state only, so these stay untracked.
_IGNORED = (".coordinator-local/",)


def _ensure_ignored(home: Path, entries: tuple[str, ...] = _IGNORED) -> None:
    """Append any missing `entries` line (default `_IGNORED`) to the home's `.gitignore`; never rewrites a line."""
    path = home / ".gitignore"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    missing = [entry for entry in entries if entry not in lines]
    if missing:
        path.write_text("\n".join([*lines, *missing]) + "\n", encoding="utf-8")


def ensure_home(template: Path | None = None, refresh: bool = False, seed_dir: Path | None = None) -> Path:
    """Migrate a legacy home when safe, then create the home, `git init` it, add `state/`, ignore
    `.coordinator-local/`, turn a CLAUDE.md into AGENTS.md (`migrate_claude_md`; a CLAUDE.md equal
    to the last-seeded copy or a known template version is dropped, not appended; the rename is
    committed in the home's repo), seed AGENTS.md when absent (or on refresh), and seed the state
    tree under `seed_dir` (default `templates/group-em-home/seed/`) write-when-absent. The engine
    writes the same targets with the same outcome names."""
    migrate_legacy_home()
    home = resolve_home()
    home.mkdir(parents=True, exist_ok=True)
    if not (home / ".git").exists():
        subprocess.run(
            ["git", "init", "-q", str(home)],
            check=True,
            capture_output=True,
            env=noninteractive_git_env(),
            **no_console_spawn_kwargs(),
        )
    (home / "state").mkdir(exist_ok=True)
    _ensure_ignored(home)
    src = template or _TEMPLATE
    last = home / LAST_SEEDED
    outcome = migrate_claude_md(home, discard=_migration_discard(last, src))
    if outcome == "blocked":
        print(
            f"group-em home: {home / CLAUDE_MD} could not be migrated to {AGENTS_MD}; "
            "both files left in place",
            file=sys.stderr,
        )
    else:
        pending = home / MIGRATION_PENDING
        if outcome in ("moved", "merged", "removed"):
            try:
                pending.parent.mkdir(parents=True, exist_ok=True)
                pending.write_text("", encoding="utf-8")
            except OSError:
                pass
        if pending.exists() and _record_migration(home):
            pending.unlink(missing_ok=True)
        _seed_agents(home, src, last, refresh)
    _seed_state(home, seed_dir if seed_dir is not None else _SEED_DIR)
    return home


DRIFT_NOTE = Path(".coordinator-local") / "home-agents-drift.txt"


def _note_drift(home: Path) -> None:
    """One line the operator can act on. A hand-edited AGENTS.md is not overwritten."""
    path = home / DRIFT_NOTE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "AGENTS.md differs from the group-em home template. "
        "Keep the edit, or realign with `group-em-home ensure --refresh`, "
        "which saves this copy under .coordinator-local/diverged-home-CLAUDE and writes the template.\n",
        encoding="utf-8",
    )


def _clear_drift(home: Path) -> None:
    (home / DRIFT_NOTE).unlink(missing_ok=True)


def _seed_agents(home: Path, src: Path, last: Path, refresh: bool) -> None:
    """Write the template to AGENTS.md when absent, when an unedited shipped copy is stale, or on
    refresh. A missing template skips seeding silently; templates/group-em-home/home-CLAUDE.md must
    ship, and its non-CLAUDE.md name keeps it outside the CLAUDE.md write guard. A hand edit
    (matching no known version) stays, and a drift note names `group-em-home ensure --refresh`.
    Refresh over that edit first saves it under DIVERGED_DIR; when the save or read fails the
    edited file stays."""
    seed = home / AGENTS_MD
    if not src.is_file():
        return
    text = src.read_text(encoding="utf-8")
    if seed.exists() and not refresh:
        try:
            raw = seed.read_bytes()
        except OSError as exc:
            print(f"group-em home: kept {seed}, not replaced: it could not be read ({exc})", file=sys.stderr)
            return
        if not _unedited(raw, text, last, src):
            _note_drift(home)
            return
        if raw.decode("utf-8").replace("\r\n", "\n") == text.replace("\r\n", "\n"):
            _clear_drift(home)
            return
    elif refresh and seed.exists():
        try:
            raw = seed.read_bytes()
        except OSError as exc:
            print(f"group-em home: kept {seed}, not replaced: it could not be read ({exc})", file=sys.stderr)
            return
        if not _unedited(raw, text, last, src) and _save_diverged(home, seed, raw) is None:
            return
    seed.write_text(text, encoding="utf-8")
    last.parent.mkdir(parents=True, exist_ok=True)
    last.write_text(text, encoding="utf-8")
    _clear_drift(home)


LAST_SEEDED = Path(".coordinator-local") / "home-CLAUDE.last-seeded.md"
SEEDED_MANIFEST = Path(".coordinator-local") / "home-seeded-state.txt"


def _seed_state(home: Path, seed_dir: Path) -> None:
    """Copy each file under `seed_dir` to the same relative path in `home`, only when that path is
    absent and was never seeded before. State files (pm-rulings, pm-log, lessons, memories) grow
    locally, so refresh never overwrites one; the manifest keeps a file the home archived or
    deleted from coming back."""
    if not seed_dir.is_dir():
        return
    manifest = home / SEEDED_MANIFEST
    try:
        done = set(manifest.read_text(encoding="utf-8").splitlines())
    except FileNotFoundError:
        done = set()
    added = False
    for src in sorted(p for p in seed_dir.rglob("*") if p.is_file()):
        rel = src.relative_to(seed_dir).as_posix()
        dest = home / rel
        if rel in done or dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        done.add(rel)
        added = True
    if added:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join(sorted(done)) + "\n", encoding="utf-8")


KNOWN_VERSIONS = "home-CLAUDE.known-versions.sha256"
DIVERGED_DIR = Path(".coordinator-local") / "diverged-home-CLAUDE"
MIGRATION_PENDING = Path(".coordinator-local") / "claude-md-migration-pending"
AGENTS_MD = "AGENTS.md"
CLAUDE_MD = "CLAUDE.md"


def _save_diverged(home: Path, seed: Path, raw: bytes) -> Path | None:
    """Copy a diverged home AGENTS.md's raw bytes to DIVERGED_DIR/<first 16 hex of their sha256>.md
    before refresh replaces it; written only when absent, so a repeat refresh is idempotent. None
    when the copy cannot be written."""
    dest = home / DIVERGED_DIR / f"{hashlib.sha256(raw).hexdigest()[:16]}.md"
    try:
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
    except OSError as exc:
        print(
            f"group-em home: kept {seed}, not replaced: it differs from every known template "
            f"version and saving its copy to {dest} failed ({exc})",
            file=sys.stderr,
        )
        return None
    print(f"group-em home: {seed.name} differed from every known template version; saved to {dest}", file=sys.stderr)
    return dest


def known_version_hashes(template: Path) -> frozenset[str]:
    """sha256 of every shipped template version, from the manifest beside `template`. A home
    seeded before the last-seeded record existed is unedited exactly when it matches one."""
    try:
        lines = (template.parent / KNOWN_VERSIONS).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return frozenset()
    return frozenset(ln.split()[0] for ln in lines if ln.strip() and not ln.startswith("#"))


def version_hash(text: str) -> str:
    # CRLF-normalised: a home written in text mode on Windows carries CRLF line endings.
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _unedited(raw: bytes, template_text: str, last: Path, template: Path | None = None) -> bool:
    """True when `raw` is the template, the last-seeded copy, or a known template version."""
    try:
        current = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if current == template_text:
        return True
    try:
        if last.is_file() and current == last.read_text(encoding="utf-8"):
            return True
    except (OSError, UnicodeDecodeError):
        pass
    return template is not None and version_hash(current) in known_version_hashes(template)


def _migration_discard(last: Path, template: Path) -> Callable[[bytes], bool]:
    """True for a CLAUDE.md whose text is the template, a known template version, or the last-seeded copy."""

    def discard(claude: bytes) -> bool:
        try:
            current = claude.decode("utf-8")
        except UnicodeDecodeError:
            return False
        hashes = set(known_version_hashes(template))
        for src in (template, last):
            try:
                hashes.add(version_hash(src.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError):
                continue
        return version_hash(current) in hashes

    return discard


def _kind(path: Path) -> str:
    """none | file | link | other (a directory or special file)."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return "none"
    if stat.S_ISLNK(mode):
        return "link"
    return "file" if stat.S_ISREG(mode) else "other"


def _points_to(link: Path, target: Path) -> bool:
    raw = os.readlink(link)
    joined = os.path.normpath(os.path.join(os.path.dirname(link), raw))
    return joined == os.path.normpath(target) or os.path.realpath(link) == os.path.realpath(target)


def _merged(agents: bytes, claude: bytes) -> bytes:
    nl = b"\r\n" if b"\r\n" in agents else b"\n"
    if not agents:
        return claude
    if agents.endswith(nl + nl):
        sep = b""
    elif agents.endswith(b"\n"):
        sep = nl
    else:
        sep = nl + nl
    return agents + sep + claude


def _plan(home: Path, discard: Callable[[bytes], bool] | None) -> tuple[str, bytes | None]:
    names = set(os.listdir(home))
    ap, cp = home / AGENTS_MD, home / CLAUDE_MD
    for name, p in ((AGENTS_MD, ap), (CLAUDE_MD, cp)):
        if name not in names and os.path.lexists(p):
            return "blocked", None
    a, c = _kind(ap), _kind(cp)
    if "other" in (a, c):
        return "blocked", None
    if a == "link":
        return ("moved", None) if c == "file" and _points_to(ap, cp) else ("blocked", None)
    if a == "none" and c == "none":
        return "absent", None
    if c == "none":
        return "present", None
    if a == "none":
        return ("blocked", None) if c == "link" and _points_to(cp, ap) else ("moved", None)
    if c == "link":
        return ("removed", None) if _points_to(cp, ap) else ("blocked", None)
    claude, agents = cp.read_bytes(), ap.read_bytes()
    if claude.strip() == b"@AGENTS.md" or claude in agents:
        return "removed", None
    if discard is not None and discard(claude):
        return "removed", None
    return "merged", _merged(agents, claude)


def _write_atomic(path: Path, data: bytes) -> None:
    """Write `data` to a same-directory temp file, fsync it, give it `path`'s mode when `path`
    exists, and `os.replace` it in; the temp file never outlives a failure."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode))
        except FileNotFoundError:
            pass
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def migrate_claude_md(home: Path, discard: Callable[[bytes], bool] | None = None) -> str:
    """Turn the home's CLAUDE.md into AGENTS.md; same outcomes as the engine's `project_doctrine.migrate`.

    Returns absent, present, moved, merged, removed or blocked; blocked removes nothing. A merge
    writes AGENTS.md before it unlinks CLAUDE.md, so a rerun after a crash only unlinks.
    Never raises."""
    ap, cp = home / AGENTS_MD, home / CLAUDE_MD
    for _ in range(3):
        try:
            outcome, merged = _plan(home, discard)
            if outcome in ("absent", "present", "blocked"):
                return outcome
            if outcome == "moved":
                os.replace(cp, ap)
            elif outcome == "merged":
                _write_atomic(ap, merged or b"")
                os.unlink(cp)
            else:
                os.unlink(cp)
        except FileNotFoundError:
            continue
        except OSError:
            return "blocked"
        return outcome
    return "blocked"


def _git(home: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(home), *args],
        capture_output=True,
        text=True,
        env=noninteractive_git_env(),
        **no_console_spawn_kwargs(),
    )


def _record_migration(home: Path) -> bool:
    """Commit the CLAUDE.md -> AGENTS.md rename in the home's repo; only the two migrated paths are
    staged and committed. True when nothing is left to record, False when a git step failed."""
    if os.path.lexists(home / CLAUDE_MD) or not (home / AGENTS_MD).is_file():
        return True
    held = _git(home, "ls-tree", "--name-only", "HEAD", "--", CLAUDE_MD)
    if held.returncode != 0 or CLAUDE_MD not in held.stdout.split():
        return True
    step = "rm"
    res = _git(home, "rm", "-q", "--cached", "--ignore-unmatch", "--", CLAUDE_MD)
    if res.returncode == 0:
        step = "add"
        res = _git(home, "add", "-A", "--", AGENTS_MD)
    if res.returncode == 0:
        step = "commit"
        message = f"group-em home: {CLAUDE_MD} migrated to {AGENTS_MD}"
        res = _git(home, "commit", "-q", "-m", message, "--", CLAUDE_MD, AGENTS_MD)
    if res.returncode == 0:
        return True
    print(
        f"group-em home: recording the {CLAUDE_MD} migration failed at git {step}: "
        f"{(res.stderr or res.stdout).strip()}",
        file=sys.stderr,
    )
    return False


def _nomination_module() -> ModuleType | None:
    try:
        root = _engine_root.resolve_agent_klabauter_root()
        if not root:
            return None
        _engine_root.place_engine_root_on_path(root)
        from coordinator_core.group_em import nomination

        return nomination
    except Exception:
        return None


def gem_holder() -> dict | None:
    """The engine's box holder record when live, else None. Never raises; writes nothing."""
    try:
        nom = _nomination_module()
        if nom is None:
            return None
        rec = nom.box_holder()
        if isinstance(rec, dict) and rec.get("live") is True:
            return rec
    except Exception:
        pass
    return None


def gem_root() -> str | None:
    rec = gem_holder()
    root = rec.get("repo_root") if rec else None
    return root if isinstance(root, str) and root else None
