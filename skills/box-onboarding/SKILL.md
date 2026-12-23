---
name: box-onboarding
engine-role: none
description: "macOS box to multibox fleet: Homebrew python3, Remote Login, Unimatrix, home repo."
allowed-tools: ["Read", "Bash", "Glob", "Grep"]
argument-hint: "[box role: secondary | tertiary | headless]"
disable-model-invocation: true
---

# Box Onboarding (macOS)

A one-time act, run on the box being admitted, top to bottom. It is not a G-EM turn: the one
network-wide G-EM (any box may hold it; `coordinator/skills/group-em/references/multibox.md`, "One
G-EM") reaches the box over Unimatrix. Onboarding gives it a box to place work on ("Placement") and see
on the roster ("Federated roster"); admitting any one job stays the target box's verdict ("Local
admission per box").

Rules: no hostname, IP, drive letter or user path; identity comes from `machine-local` and the box registry. No key body, fingerprint or vault content is ever written to a tracked file
(`coordinator/docs/wiki/multibox-key-custody.md`). A step waiting on a row not yet landed ends
`GUARDED-STOP` naming that row; a stop is not a failure, record it and continue.

Transport is the home Wi-Fi LAN, or the WireGuard tunnel off-network
(`coordinator/docs/wiki/unimatrix-mechanism.md`, "Transport"). `<klabauter-clone>` is the engine clone
from `machine-local get repos.agent_klabauter`; `<home-repo>` is the owner's private home repo.

## Steps

**Steps run over non-interactive ssh** call the box interpreter by absolute path, never bare `python3`
(sshd's PATH resolves it to the Xcode Command Line Tools stub): `$(brew --prefix)/bin/python3`, or the
pyenv shim path. The same rule binds the forced command in an `authorized_keys` line (step 5).

1. **Homebrew python3.** Install Homebrew if absent, then `brew install python3 git gh` and
   `brew install --cask 1password-cli`. Done when `python3 --version` prints 3.x from `$(brew --prefix)/bin`.

2. **Remote Login.** `sudo systemsetup -setremotelogin on`; `sudo systemsetup -getremotelogin` prints
   `Remote Login: On`. If refused: System Settings > General > Sharing.

3. **Install agent-coordinator per `INSTALL.md`** (Steps 0-3, using the all-hosts path when Codex, Agy, Grok, Vibe or Muse CLIs are present), then clone the engine (Step 1e); done
   when `claude plugin list` shows `agent-coordinator` after a restart (and `agy plugin list --json` / host runtime checks pass for each enrolled host).

4. **Engine: clone, setup, probe.** `<klabauter-clone>` exists from step 3.
   - `python3 <klabauter-clone>/scripts/setup.py --i-am-agent`, then
     `python3 <klabauter-clone>/scripts/setup.py --check --i-am-agent`.
     Done when the last prints `check: all items verified`. Engine deps land in
     `<settings-home>/engine-site` (no venv); never `--break-system-packages`.
   - **Peer inbound (required, every box and OS):** `crossSessionInbound=accept` in the Claude config
     dir's `settings.json`, seeded by `seed-cross-session-inbound.py --apply` per
     `coordinator/commands/install.md` "Cross-session inbound" (sets it only when unset); done when it
     reads `accept` (`cross-session-inbound-defaults-to-accept`).
   - **Capability probe:** `python3 -m coordinator_core.group_em.box_probe` writes `capability` (`os`,
     `arch`, `cpu_count`, `ram_mb`, `python`, `gpu`, `has_p4`, `has_ue`) into
     `<home>/state/group-em/box.json`. `has_ue` is true only with `UE_ROOT` or `UNREAL_ENGINE_ROOT` set
     before the probe; a `has_ue` false box never receives UE work (UE-capable box:
     `percolate-onboarding-residue.md`).

5. **Issue keys per the custody page.** Keys are named `<role>: <from> → <to>`. Roles:
   `Unimatrix-01` full shell, break-glass; `Unimatrix-Zero` comms relay only; `Unimatrix-02` project-rag
   tunnel only (no shell). One key per box pair; Unimatrix-01 is a full mesh. `unimatrix-install.py`
   mints the pair, file and control keys as files; mint a key it has no flag for in 1Password.
   Never import an OpenSSH key.
   - **PM step, before anything uses `op`:** grant Full Disk Access to the host terminal (System
     Settings > Privacy & Security), then restart it.
   - Mint (no installer flag): `op item create --category 'SSH Key' --title "<role>: <from> → <to>" --vault <team-vault> --ssh-generate-key ed25519`.
   - For a vault-minted key, the initiating box reads the private half to disk, mode 600 (`.../public key` for the public half):
     `op read "op://<team-vault>/<role>: <from> → <to>/private key?ssh-format=openssh" > ~/.ssh/<key-file>; chmod 600 ~/.ssh/<key-file>`.
   - **Relay (Unimatrix-Zero) membership joins by pairing** (step 6), not a hand-installed line; the
     line below is the fallback for a member box that cannot reach a signer.
   - The far-side `authorized_keys` line is installed by that box's EM or G-EM (SendMessage or a pasted
     line), never by the PM by hand; `unimatrix-install.py` prints it. Both directions of every pair
     get it, each far-side:
     `restrict,from="<LAN /24>,<tunnel /24>",command="<absolute interpreter> <absolute relay path>"`
     (`unimatrix-mechanism.md`, "Keys"). Refuse a single-address `from=` and a bare `python3`. A
     Windows far side differs: `percolate-onboarding-residue.md`.
   - A re-minted key replaces the old line far-side; compare `ssh-keygen -lf` on both ends before
     testing and delete the superseded private key (`A-UNIMATRIX-KEY-IS-A-PASSPHRASELESS-FILE-VERIFIED-BY-FINGERPRINT`).
   - This box's own engine key: `box_key.ensure_key` mints it; pin each peer's key with op
     `groupem.box_key_pin` (both directions). DHCP reservation uses the private Wi-Fi MAC.

6. **Unimatrix install, on both boxes of the pair** (either box can hold the network's one G-EM). Skip
   when the boxes share a Claude account: native `/rc` is the first route
   (`A-SAME-ACCOUNT-CROSS-BOX-USES-NATIVE-RC-FIRST`). Check mode refuses outside the verified Claude Code
   range (`A-UNIMATRIX-INSTALL-REFUSES-OUTSIDE-THE-VERIFIED-CLAUDE-RANGE`); `--force` only warns.
   - Run `<plugin-root>/bin/unimatrix-install.py` through the plugin-local ladder in
     `coordinator/snippets/resolve-coordinator-bin.md` (§ CLIs with no launcher): check mode first,
     then `--install` once it prints `in verified range` (pass `--hosts claude,codex,agy,grok,muse,mistral` or enroll each detected host's `*_runtime` decision in Step 2 so non-Claude sessions join the box's Unimatrix router).
   - Add the `unimatrix-mechanism.md` "Transport" ssh alias block to `~/.ssh/config` and the alias to
     machine-local `unimatrix.far_boxes`; `HostName` is the far box's `<box>.local` name, never an
     address (`A-UNIMATRIX-FAR-BOX-ALIAS-NAMES-THE-BOX-NEVER-ITS-IP`); a Linux near box needs `nss-mdns`.
   - The relay key follows the custody page (`A-UNIMATRIX-KEY-IS-A-FORCED-COMMAND-RELAY-KEY`).
   - **Join by pairing** (`unimatrix-mechanism.md`, "Joining by pairing"); run `unimatrix-pair.py`
     through the same ladder:
     1. Member box, once: `unimatrix-pair.py pin <signer-pubfile>`; the new box pins the same signer.
     2. New box: `unimatrix-pair.py request --box <box> --cidr <LAN /24> --cidr <tunnel /24>` prints a
        join request; send it to a member box (SendMessage or paste).
     3. Member box: `unimatrix-pair.py approve <request-file|->`; read the printed box, host, user,
        `from_cidrs` and fingerprint, then approve the 1Password prompt.
     4. New box: `unimatrix-pair.py fetch <member-host>` verifies the signed snapshot.
     5. Removal: `unimatrix-pair.py revoke <box>` on a member box.
   - Fallback when pairing is unavailable: `unimatrix-install.py --pair <alias>` prints the line the far
     side installs.
   - **Existing-box backfill:** install and verify both directions against every box already on the
     roster; a pair holding one direction gets the missing key and line now.

7. **Clone the G-EM home (owner has a private home repo).** Clone `<home-repo>` into this box's
   resolved home path (`group-em-home.py`) on the same shared branch: one history across boxes
   (`A-GROUP-EM-HOME-IS-A-GIT-REPO-WITH-A-PRIVATE-REMOTE`). `remote_opt_out`: skip.

8. **Verify reach, then register.** From the box holding the G-EM standing, LAN first (tunnel off);
   try the tunnel address only when the LAN address is unreachable.
   - **Roster probe, both directions:** `ssh -o BatchMode=yes <alias> roster` from each box of the pair
     to the other, for every existing box; expect JSON lines or an empty roster and exit `0`. A failing
     direction is not onboarded.
   - SSH no-op: `ssh -o BatchMode=yes <box-alias> true`. Expect exit `0`.
   - Tunnel pin refuses a shell: `ssh -o BatchMode=yes -i <tunnel-key> <box-alias> true` must fail.
   - Tunnel MCP initialize over the `Unimatrix-02` key must answer `200` (probe: `percolate-onboarding-residue.md`); never route compute through it.
   - **Register (operator act, once reachable):** op `groupem.box_register` with the box's
     `{kind: ssh, host: <LAN address or tunnel endpoint>, invoke}` transport writes the registry row
     (`box_registry.ensure_identity` mints `box.json`).
   - **Roster and placement:** op `groupem.box_roster` lists the box with its heartbeat; op
     `groupem.box_place` with `{"run": "<label>", "requirement": {"has_ue": true, "min_ram_mb": 60000}}`
     must select it.
   - **Machine-local `box.*` keys:** after registration, on the box itself, run
     `python3 -m coordinator_core.group_em.box_probe` (writes `capability` into
     `<home>/state/group-em/box.json` and prints the record), then write each key from that output.
     The engine reads `box.json` only; these keys serve the machine-local registry.
     - `machine-local set box.id <box_id>`: `box_id` from `box.json` (the registry consumes only this key).
     - `machine-local set box.os <os>`: `capability.os`.
     - `machine-local set box.ram_mb <ram_mb>`: `capability.ram_mb`.
     - `machine-local set box.has_ue <has_ue>`: `capability.has_ue` (`true` / `false`).
     - Verify: `machine-local keys` lists all four `box.*` keys; `machine-local get box.id` equals `box_id`.

9. **Record the result.** One line per step, `PASS` / `FAIL` / `GUARDED-STOP`, in the box's
   onboarding handoff; steps 5, 6 and 8 record each direction of each pair separately.
   A `GUARDED-STOP` names the row it waits on.

## After onboarding

After step 8, verify the new box with the [live-peers delivery check](../live-peers/SKILL.md#when-a-delivery-check-is-requested):
send a fresh nonce and have the recipient return it over the same transport; record the exact peer name
and box for each leg. Same-account route: the "Cross-box SendMessage" bullet in [Multibox](../group-em/references/multibox.md).
