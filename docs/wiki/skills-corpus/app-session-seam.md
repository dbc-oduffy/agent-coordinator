# The app-session seam — why it exists, and the mechanics its skill body doesn't carry

The app-session seam is the dedicated per-repo hook path for launching a Claude Code app session, kept separate from the generic post-command ceremony seam.

> Rationale wiki for `coordinator/skills/app-session/SKILL.md`. The skill states what to invoke
> and its result contract; this page carries why the surface is shaped the way it is.

## Why this is a separate surface, not an attachment to the post-command seam

The ceremony post-command hook seam is the existing generic per-repo
config-declared-command seam. Doctrine defaults to attach-not-parallel, so the divergence needs
stating rather than assumed. Every load-bearing invariant of that seam is the inverse of this one:

| | post-command seam | `app-session` |
|---|---|---|
| failure | always exit 0, advisory | must report failure |
| state | fire-and-forget | stateful across verbs |
| output | one prose line | structured census |
| keyed by | ceremony | verb + target |
| value shape | scalar command string | per-target structure |

Attaching `app-session` to the post-command seam would mean breaking that seam's most important
invariant — always-exit-0, advisory-only — to serve a consumer that needs the opposite: a launch
failure that silently reports success is a worse outcome than the two seams staying separate. A
shared hook path that sometimes must fail loud and sometimes must never fail loud is not an
attach-point, it is two contracts wearing one name.

The "prefer registration-seam over
parallel-surface" doctrine in the plugin extraction and distribution rationale does not cover this divergence. That entry's scope is a **cross-repo,
host-plugin registration boundary** — porting a feature from a host repo into a plugin/addon,
where a parallel front-end creates two registration paths a host runtime has to reconcile.
`app-session` and the post-command seam are both **in-repo sibling seams** in the same plugin, with no
host to reconcile a duplicate path and no registration relationship between them to duplicate.
There is no routing to duplicate — this is not the parallel-surface footgun that doctrine names.

## The Electron runtime resolver's `realpath` requirement

The launch op's `runtime` discriminator resolves electron the same way Node's
`createRequire(<repo>/package.json).resolve('electron')` does: `realpath`
`<root>/node_modules/electron`, read `path.txt`, join `dist/<path.txt contents>`.

`realpath` is load-bearing, not defensive belt-and-suspenders, because of how pnpm lays out
`node_modules`. A pnpm-managed repo's `node_modules/electron` is a **symlink** into
`node_modules/.pnpm/electron@<version>/…` — `createRequire().resolve()` traverses that symlink
implicitly as part of Node's module resolution, but `os.path.join` on the un-resolved path does
not: it silently builds a path under the symlink's *link* location rather than its target, which
either resolves to nothing or resolves to a stale/wrong copy depending on what else happens to
live there. On a flat npm layout `node_modules/electron` is a real directory, so `realpath` on it
is a no-op — the same code path is correct for both package managers, and dropping it is invisible
under npm and silently wrong under pnpm.

## Why adding `electron` as a dependency is wrong even when it works

The tempting fix — add `electron` to the tool's own `package.json` (or
just `pip`/`npm install` it into the environment doing the resolving) — is wrong **even when it
succeeds**, because it resolves a *different* Electron than the one the consuming repo actually
runs: a different version, built against a different native ABI. The op would return a real,
launchable Electron binary and be running the wrong one. A green result from the wrong anchor is
the failure mode here, not an error — there is no exception to catch, no red test to notice,
nothing to alert on. The only correct anchor is the consuming repo's own `node_modules`, resolved
from the consuming repo's root, never from the resolver's own install location.

## `path.txt` + `dist/` is an unpublished convention, not a documented API

`path.txt` and the `dist/` layout it points into are an **implementation convention internal to
the `electron` npm package**, not a documented, versioned API surface. `electron/index.js` itself
is exactly this logic — reading `path.txt` and joining `dist/`, which is why reading it directly
*reproduces* what the package does rather than working around it. That is also why it is fragile:
nothing obligates a future Electron major version to keep this layout, and there is no compat
guarantee to lean on. **Re-check this convention on every Electron major bump the target repo
takes**, the same way you'd re-check any internal-implementation dependency.

Two related edges the resolver must get right, both established by reading `electron/index.js`'s
`getElectronPath()` at source rather than by inference:

- **`ELECTRON_OVERRIDE_DIST_PATH` takes precedence over `path.txt`.** When set, the resolved path
  becomes `join(ELECTRON_OVERRIDE_DIST_PATH, <path.txt contents> || 'electron')` and `path.txt` is
  bypassed entirely. A resolver that ignores this env var returns the wrong binary for any repo
  that sets it.
- **The Python resolver does not auto-download**, unlike the JS idiom it is ported from.
  `getElectronPath()` calls `downloadElectron()` — a `spawnSync` of `install.js` — when the
  resolved binary is absent. A coordinator op that silently pulls ~100MB over the network on what
  looks like a read-only `census` call is a surprise nobody asked for; the Python resolver instead
  reports "electron not installed at `<path>`" and stops. This is a deliberate divergence, strictly
  safer than the idiom it is ported from, not merely a different way of doing the same thing.

## Relationship to the platform's `run` skill

`run` is a taken platform primitive: the harness's built-in `run` skill states a preference for a
project skill over its own built-in fallbacks (CLI, server, TUI, Electron, browser-driven,
library). That preference is stated by the platform, not a verified registration relationship —
the exact discovery mechanism `run` uses to find a project skill is unconfirmed. `app-session`
does not compete with `run` for that discovery slot; the two solve different shapes of problem.
`run` is one-shot — start it, look at it. `app-session` is a stateful, multi-verb
census/launch/teardown lifecycle scoped to a target with per-repo config, spanning calls rather
than a single invocation. That's also why the skill isn't named `run`, `run-app`, or
`run-desktop` — `app-session` names the lifecycle itself, not the launch verb `run` already owns.

## Windows constraints carried into the engine ops

These govern the engine-side implementation, not this skill's own body, but are recorded here
because they shape what "correct" means for census/launch/teardown on this platform:

- **PID recycling makes a bare `Get-Process -Id` liveness probe a tripwire**
  (`coordinator/docs/wiki/portability/bash-on-windows-gotchas.md`). The shipped handle format closes this: its
  second identity field, `start_epoch`, exists precisely so census re-validates PID *and* start
  time together — a stranger process that has recycled a recorded PID reports as not-live rather
  than as the session's own target, because its start time won't match.
- **Never blanket-kill a runtime shared with concurrent sessions; match the specific command
  line** (`coordinator/docs/wiki/concurrent-em-git-operations/concurrent-em-hazards.md`). A machine often runs several
  concurrent EM sessions, some of which may have the same Electron binary running for unrelated
  purposes — teardown that kills by binary name or by a loose PID match takes down a sibling
  session's work.
- **Session death does not reap spawned workers, and Windows spawns need `CREATE_NO_WINDOW`
  explicitly** (`coordinator/docs/wiki/claude-md-surfaces/claude-code-platform-gotchas.md`).
- **The lifecycle stays request-scoped per verb,** with state persisted to disk between calls
  rather than held in a running process. A session-scoped subprocess this skill starts and later
  tears down is not a resident daemon, and it is not license to propose a resident supervisor
  process for this capability.

## The validate verb

**A verb, not a skill.** `validate` is launch plus a route sweep plus teardown over the same
target config, so it reuses the op family's config resolution, handle store and teardown. A
separate skill calling `app-session` would re-derive all three across a process boundary.

**Result shape.** `app_session.validate` starts a detached runner
(`_app_session_validate_run.py`) and returns `Started` plus a `run_dir`. The runner writes
`result.json`, `report.json` and the PNGs under that directory. The CLI polls `result.json`, so a
consumer reads the CLI's final JSON, never the op's return. CLI exits: 0 clean or not configured,
4 when `defect_count > 0`, 5 when `ok: false` or the `--wait` lapsed.

**The guard is the engine's; isolation is the repo's.** The engine owns the guard: a per-worktree
lock refuses (or, with `--wait`, waits on) a second validate in the same tree, and a live
`app-session launch` server in the same worktree blocks the build. Only the repo knows its build
tool's output knob, so isolation is per-repo config: the target's literal `env` or `build`
command carries the output dir, and `build_isolated: true` lifts the launch-conflict leg. A build
the op family did not start is invisible to the guard by design.

**Config keys.** Beside `runtime` and `command`, a target may carry: `build`, `start`, `port`,
`ready_path`, `ready_timeout_s`, `build_timeout_s`, `build_isolated`, `env`, `request_headers`,
`routes` and `variants` (each variant a name mapped to overrides such as `env`). The reader
(`cs_read_local_md_mapping`) parses block-form nested mappings only, no sequences or flow maps,
so `routes` is a name-to-path mapping, never a list; a route is a path string or a mapping with
`path` and `expect_status`. Route paths start with `/`.

**Defect filter.** A `requestfailed` event whose failure text is `net::ERR_ABORTED` on a URL
carrying `_rsc=` is a Next.js navigation abort, not a failed response, and is not recorded. Any
other request failure and any response with status >= 400 is.

**Secrets.** `report.json` carries `env_keys` and never an env value.

**Browser.** The headless browser is the optional `browser` pip extra, a one-time operator
install, never auto-installed; a stage `browser` result carries the install command.

## Durable fact: the handle contract lives at the git common dir, not `<repo_root>/.git`

Launch handles persist as JSON at `<git-common-dir>/coordinator-app-sessions/<key>.json`, holding
`{key, pid, start_epoch, argv, cwd, launched_at}`. The handle contract is the engine's, accepted here unchanged, not designed on this side.

The anchor is the **git common dir**, not a naive `<repo_root>/.git`. In a linked worktree `.git`
is a *file* (pointing at the common dir), not a directory, so a naive join against it produces a
path that cannot be created. Anchoring at the common dir instead of a per-worktree `.git` also
gives the behavior you'd actually want from a lifecycle tool: a `launch` issued from one worktree
and a `teardown` issued from a sibling worktree of the same repo see the same recorded processes,
because they resolve to the same handle directory.
