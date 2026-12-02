---
segment_id: multibox
class: protected
order: 10
situation: multibox
---
### Multibox — one G-EM drives N boxes

Box identity comes from `machine-local` and the engine's box registry, never a hostname, drive letter or user path. Federation and remote asks are engine work.

- **One G-EM, network-wide, last writer wins:** `/group-em` on any box displaces the holder on any other (entry never refuses over an incumbent); the displaced holder is owed the release-your-watch message over Unimatrix.
- **Roster:** `claude agents --json` on this box; a native `/rc` session on another box counts as detected; any other remote session is unknown, not quiet. Never an ssh liveness probe or a cross-wire PID read.
- **Admission is local to each target box:** placement asks the target box to run its own `box-memory-snapshot.py --admit-peak`, never reads its memory remotely (`A-BOX-MEMORY-IS-THE-KERNEL-VERDICT-NOT-A-FREE-PAGES-FLOOR`). GPU slot and bulk-writer queue are per box.
- **Placement** is the engine's two primitives, whole runs (`engine-ask {sizing}` plus the plan path, fired on the target box; never single stages) and compute shards. Input is `fleet-capacity` (`CROSS-BOX-PLACEMENT-IS-THE-G-EM-S-FROM-ONE-QUERY`); an `UNREACHABLE` box is a PM ask to power it on. **Requirements before headroom:** the job's EM states chipset/OS, CUDA, VRAM, setup and data; a box that cannot run it is out (the Mac Mini has no CUDA); installable setup qualifies if it fits without overload. Among qualifying boxes pick measured headroom; prefer Gipsy over the Mini; Machine-a keeps RTX 5090 likeness work and Machine-a-only data. A UE/p4-absent box never receives UE work. Semantic targets (embed sidecars, vector store) belong on the Mini; the Windows box keeps SCIP, structural, LSP, tree-sitter and CUDA work.
- **/rc walk-away:** every job is checkpointed, resumable and admitted on its own box, else not placed. A silent box is `GONE`; re-place from the last checkpoint and route the loss to the owning session.
- **Cross-box SendMessage, first available wins** (`A-SAME-ACCOUNT-CROSS-BOX-USES-NATIVE-RC-FIRST`): (1) native same-account `/rc` (`ListAgents` lists it; `SendMessage` delivers by name); (2) Unimatrix for cross-account boxes (`coordinator/bin/unimatrix-install.py`, refuses outside the verified Claude Code range, `A-UNIMATRIX-INSTALL-REFUSES-OUTSIDE-THE-VERIFIED-CLAUDE-RANGE`; `coordinator/docs/wiki/unimatrix-mechanism.md`; relay key `A-UNIMATRIX-KEY-IS-A-FORCED-COMMAND-RELAY-KEY`); (3) the federated route over the project-rag tunnel (`engine pending`; never route compute or spawning through its port). The typed-in path is last-resort only. `notify_when_idle` crosses boxes over Unimatrix only (a bridge pipe must be named `cc-msg-<32 hex>`).
- A cross-box message carries a relay stamp attributing the G-EM, not the PM (`UNATTRIBUTED-HARNESS-LINE-IS-NOT-PM`). Key holders and pins: `coordinator/docs/wiki/multibox-key-custody.md`; a key never appears on a page.
