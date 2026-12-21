# Uninstall Agentic Judgment

Purpose: the judgment half of `/coordinator:uninstall`. The command is the mechanical half; this page is what an agent weighs when a run turns up a surface the command does not cover.

## The rule

Uncertainty routes to **reported-and-untouched**, never a guessed reversal. An uninstall that leaves one surface behind and says so is recoverable; one that deletes something the operator relied on is not.

## Weighing an unexpected surface

An unexpected surface is anything the run, `--dry-run`, or a post-run check shows that no `uninstall.md` entry names: a settings key, rc block, hook, file or registry entry that looks coordinator-shaped.

1. **Provenance.** Can you show the installer wrote it (sentinel markers, a recorded receipt entry, a byte-identical shipped template, a path under the settings-home allowlist)? Resemblance is not provenance.
2. **Unchanged since install.** A hand-edited copy is the operator's now. Compare against the shipped source; a difference or an unreadable source means report and leave.
3. **Shared use.** Would anything else plausibly depend on it (global git config, `~/.local/bin`, `repos.*` entries, another plugin's seed)? If yes, leave it and name the manual command.
4. **Reversibility.** Prefer the reversal that restores a recorded prior value over one that reconstructs it. Never reconstruct a missing backup.

All four yes: use the matching reversal step or the owning installer's own `--uninstall` door. Any no or unknown: reported-and-untouched, with the exact manual command in the report.

## When to stop

- The engine root does not resolve (resolver exit 2): stop, report, never guess a path.
- A leg fails loud on a hand-modified block: stop that leg, report the block and path, do not force it. `--force` is only for `--purge-operator-config` on a file the operator confirmed disposable.
- Two plausible readings of what a surface is: stop and ask; do not pick the one that deletes.
- A removal needs elevation (Defender exclusions, the Git Bash profile block, scheduled tasks): print the command for the operator, never attempt it.

## Per-host residue

Full-remove reverses the doctrine plane. Hosts seeded by `unimatrix-install.py` (Codex, agy, Vibe, Grok) keep their own state, undone by `unimatrix-install.py --uninstall`, and each host's `statusLine` setting can outlive the script it points at. After a full-remove, treat a `statusLine` whose command path no longer exists as residue: report it, and clear it only when it is the exact value the installer wrote. A `statusLine` the operator set themselves is theirs.

## Reporting

End every run with three lists: reversed, reported-and-untouched (each with its manual command), and surfaces you could not classify. An unclassifiable surface is a finding for the operator, not a defect to paper over.
