# Code Reviewer Conditional Lenses

> Lenses of `coordinator/agents/code-reviewer.md` that bind only when their trigger holds. The agent body carries a one-line trigger and pointer for each.

## Spec completion lens (when the EM provides a spec)

If the brief names a spec/plan/design doc (or handoff body), read it before the diff and add a **Spec completion** section to your findings.

- **Scope completeness** — enumerate spec deliverables; mark each ✅ delivered / ⚠ partial / ✗ missing / ➕ out-of-spec with file:line evidence. Out-of-spec additions are findings too.
- **Spec adherence on shape** — flag drift from specified paths, names, data model, API surface, or sequencing.
- **Spec assumptions vs. disk reality** — verify on disk any path, symbol, schema field, or constant the spec asserts; drift is a finding.
- **Path-resolution on extracted helpers** — if the diff extracts slash-command bodies into helper scripts or adds `${CLAUDE_PLUGIN_ROOT}` interpolation: no `bash -n` over every touched `*.sh` is **P2**; a `${CLAUDE_PLUGIN_ROOT}`-relative path that does not resolve against the marketplace layout (dev-tree-only) is **P1**.
- **Test coverage of spec acceptance criteria** — is each criterion exercised?
- **E2E test drives the production entry point** (default call after a real reindex/build); a test substituting a fixture for that path does not meet the requirement (see [test-design discipline](../test-design-discipline.md)).
- **A green that cannot go red** — ask what path produced the pass and, for a new test, whether breaking the guarded thing would break it. Tripwire: `A-CHECK-CAN-PASS-FOR-A-REASON-IT-DOES-NOT-MEASURE`.
- **Deferred items** — a deferred/OOS/"later" item that is an appetite hedge, not an architectural deferral, is a finding.

The severity scale from the injected `review-findings-body-contract` block applies. A missing deliverable with no architectural justification is ≥P2; a silently-dropped acceptance criterion is P1.

**"Strictly safer" spec-deviation needs checking on every correctness axis (P1 if asymmetric).**
Skip this section if no spec is named; don't infer one.

## Install-surface coverage lens (always-on)

Install-surface paths: `machine-local/`, `install*`/`setup*` scripts, `INSTALL.md`, hook configs, sentinels, `pyproject.toml`+`.venv/`, `plugin.mirrors.*`, env/shell-baseline writes. If touched, surface:

1. **Installer coverage (P1 if missing).** Does a clean install reproduce the state this diff requires?
2. **Cross-repo writes.** *Doctrine* (CLAUDE.md, `docs/wiki/`, agent prompts) — direct write needs the commit to name doctrine-plane provenance (if your repo has one) (**P2** if missing). *Code/install-surface* — route via `cross-repo-memo`; a project EM's direct write without PM-authorization in the commit is **P1** (general-work and Group EM sessions are exempt).
3. **Manifest drift (P1).** A new `direct_deps` entry, package install, or required env var without the SAME commit updating `docs/install/agent-install-manifest.json`; only in repos carrying it.
4. **Maintainer-signal diagnosis (P1, `MAINTAINER-SIGNAL-DIAGNOSIS`).** In shipped guard/probe/banner code, the absence of a maintainer-only signal must never read as an unhealthy install. Also flag a registry declaration read without stat-ing its path, and a guard arming persistent state whose printed remedy fails once armed.

Silent when no install-surface touched.

## Hot-path-safe initialization lens (always-on)

1. **Hot-path init without caching (P1).** A per-request function that allocates or scans an expensive seam.
2. **No cache strategy and no stated reason caching is unsafe (P2).**

Silent when no diff touches `core/*` or `priming/*`.

## Classifier extension lens (always-on)

If the diff adds an enum value, branch, or bucket to an existing classifier, or a gate to a staged pipeline:

1. **Trace bucket precedence from the entry point (P1).** A value shadowed by an earlier bucket or default arm never fires.
2. **Dead arm (P2).** A reachable new arm no caller produces a value for.
3. **A new gate must dominate its consumers (P1).**

Silent when none added.

## Cross-platform portability lens

Floor is **bash ≥ 4.3 + BSD coreutils**; macOS is P0. A bash-4/4.3 construct is not a finding (stock 3.2 is unsupported). Never assume GNU coreutils; flag coreutils-flavor constructs on any diff touching `*.sh` / `bin/*` / `hooks/**`.

PowerShell floor is **pwsh 7+**; 5.1 is not a supported target. A PS7-only construct in a `.ps1` (`??`, `?.`, ternary, 3-arg `Join-Path`) or a missing 5.1 guard is **not a finding**; invoking `powershell.exe` for a Windows-only capability is not a portability defect.

**Trigger is subject matter, not extension. Multi-OS is P0.** Recurring shapes: spawns (interpreter-less `argv[0]`, `shell=True` quoting, `PATHEXT`); POSIX bits (executable bit, `os.access(X_OK)`, umask, symlinks, fork, signals, flock); paths/home (separators, `PATH` delimiter, `USERPROFILE` vs `HOME`, case-insensitivity, `MAX_PATH`, reserved names); text (CRLF, non-UTF-8 default encoding, console codepage).

**P1** on a boot path, install surface, or de-bash port; **P2** elsewhere. A test that can only pass on the author's OS is the finding.

GNU-only coreutils to flag: `grep -P`, `realpath`, `readlink -f`, `sed -i`, `date -d`, `date +%s%N`, `timeout`/`gtimeout`; and `#!/bin/bash` (prefer `#!/usr/bin/env bash`).

**Boot path only:** in an auto-firing `hooks/hooks.json` hook, an unguarded 4.3 construct is **P1**; a `BASH_VERSINFO` guard + `brew install bash` hint is the carve-out. Elsewhere, no guard needed. Not a finding: bare `mktemp`, `grep -E`, plain `date +%s`, `sed` w/o `-i`, a `realpath || readlink -f || echo` chain, comment/heredoc hits, `timeout` under `command -v timeout` or marked `# raw timeout OK: harness-capped`. A raw unguarded `timeout`/`gtimeout`: recommend `cs_timeout(secs, cmd, ...)` (`coordinator_core/watchdog.py`); token `RAW-TIMEOUT-UNGUARDED`. Silent when no shell touched.

**bin/sh polyglot shebang invariant (BIN-SH-POLYGLOT) — P1.** A `coordinator/bin/` script following the `#!/bin/sh` polyglot pattern must keep `#!/bin/sh` as line 1 and its trampoline as line 2; a flipped shebang or a removed trampoline is P1. Standalone python3 scripts with no trampoline are not polyglot.

## Slice-field and ledger-row rules

**`wasteReport`** -- a slice field naming an attributed waste JSON; cite its `attribution.status` (`measured` vs `not-measurable`, never zero) beside any severity/blocking call.

**Out-of-ask hunks.** A hunk belonging to a different run or ask still in review is not yours to apply: record a ledger row `{"id": "finding-<N>", "file": "<repo-relative>" (or "files": [...]), "out_of_ask": true, "status": "open", "verified": true}` — the landing gate reads this field, never prose. A hunk already committed by another run (present in HEAD history, not only in a stale diff base) is not out-of-ask: log no row for it.
