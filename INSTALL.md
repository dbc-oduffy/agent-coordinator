<!-- GENERATED FILE: do not edit. -->

# Installing agent-coordinator

Written for the agent installing this repo (see `AGENTS.md`, this file's sibling at the repo
root, for the entry point) — a human reads it too. Follow the document for the agent type doing
the install, or the all-hosts path below to cover every family on the box in one pass; each is
a **two-leg install, and both legs are yours**: agent-coordinator is the
doctrine; the coordinator engine (`agent-klabauter`) is a **hard co-requisite** most
state-mutating flows fail without. An install that stops after leg 1 is incomplete — do not
report it as done.

**First-time install:** read Requirements in your host playbook, then Step 1 to acquire the
sources. Run the environment and engine scripts before activation; restart only after both
succeed, then run the default setup verifier. Existing installs start with Step 0's `--plan`.

After activation, check cadence discovery in the [Codex](install/codex.md#what-lands)
and [Muse](install/muse.md#skills) native skill catalogs. Record discovery and
ceremony results separately.

## Install every host on the box

One install covers every agent family on the box. Follow one playbook end to end, then add
only the other families' Step 5 legs; never re-run the shared legs or the questionnaire per
host. Every supported family is wired whether or not its CLI is on the box yet, so a family
installed later works with no rerun. A family is **detected** when its CLI answers
`--version` in the shell: `claude`, `codex`, `agy`, `grok`, `muse`, `vibe`.

**Shared legs, run once:**

1. **Sources** (Step 1a, 1b and 1e): the agent-coordinator clone and the engine clone.
2. **Environment wiring** (Step 2), with the one `--plan` and one `--answers` document.
3. **Engine** (Step 3).

In Step 2, include the host decisions emitted by `--plan` in the same questionnaire as
the other emitted decisions. Use the emitted options and defaults. Host decision IDs are
`codex_runtime`, `agy_runtime`, `grok_runtime`, `muse_runtime` and `vibe_runtime`; each is
answered `enrol` or `skip`. An `enrol` for an absent CLI is staged by the installer and
enrolled when the CLI appears; only `skip` leaves a family unwired. Vibe's host key
is `mistral`. Build `--answers` from the plan's `answers_shape`. Claude Code's leg is the
plugin install of Step 1d. A
decision the `--plan` output omits means that engine revision cannot enrol the family: record
it as unavailable and still run the family's Step 5 leg.

**Host legs, one per detected family:** run each family's Step 1d where its playbook has a
plugin install (Claude Code, Grok), then its Step 5 leg, activation and verifier from its own
playbook. A family enrolled but not yet detected needs no leg now; report it as staged, not
as not-done:

- Claude Code: [Step 5 — Unimatrix cross-box messaging](install/claude-code.md#step-5--unimatrix-cross-box-messaging)
- Codex: [Step 5 — Configure the host](install/codex.md#step-5--configure-the-host)
- agy (Gemini / Antigravity): [Step 5 — Configure the host](install/agy.md#step-5--configure-the-host)
- Grok: [Step 5 — Unimatrix for Grok](install/grok.md#step-5--unimatrix-for-grok)
- Muse Code: [Step 5 — Configure the host](install/muse.md#step-5--configure-the-host)
- Mistral Vibe: [Step 5 — Configure the Mistral Vibe profile](install/mistral.md#step-5--configure-the-mistral-vibe-profile)

`claude-coordinator` runs the Claude Code leg, then launches through its shim.

**Unsupported families:** an agent family not listed above, or a listed one whose engine
revision lacks its host decision or `--host` leg, is unsupported by this path. Do not
improvise a leg or hand-write its configuration: name the family and the engine revision
under the not-done list and hand it to the engine owner.

## Pick your agent

- [Installing agent-coordinator with Claude Code](install/claude-code.md)
- [Installing agent-coordinator with Codex](install/codex.md)
- [Installing agent-coordinator with agy (Gemini / Antigravity)](install/agy.md)
- [Installing agent-coordinator with Grok](install/grok.md)
- [Installing agent-coordinator with Muse Code](install/muse.md)
- [Installing agent-coordinator with Mistral Vibe](install/mistral.md)
- [Installing agent-coordinator with claude-coordinator (Claude Code via the coordinator shim)](install/claude-coordinator.md)
