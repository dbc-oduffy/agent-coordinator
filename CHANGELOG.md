# Changelog

All notable changes to agent-coordinator are documented here.

## [Unreleased]

## [0.1.3] — 2026-12-02

- **Grok:** a session start delivers the EM payload. A hand edit past the small-change lane still gets the engine reminder.
- **Group EM:** a slot's CPU, RAM and VRAM are the requesting EM's declared budgets, with modest headroom inside each figure. Install updates an unedited home; a hand edit stays until `group-em-home ensure --refresh`.

## [0.1.2] — 2026-12-02

- **Loops:** a `/loop` defaults to 120 minutes between wakes and is refused under 90.
- **Workflows:** each workflow agent runs on the model its agent type declares, in inline and file-based scripts alike.
- **Skills:** the skill text loaded into every session is cut to fit the fleet size budget. After a compaction, a session is told which skills changed on disk since it loaded them.
- **Messaging:** a bare `-<name>` address in SendMessage is resolved over Unimatrix. The Group EM no longer passes messages between EMs.
- **Research:** a research run checks the domain's declared corpus before searching the web. Results stay in a working area until promoted into a corpus.
- **Halts:** the EM diagnoses and clears a halt itself. A halt is no longer escalated to the PM because of how many times or how long it has halted.

## [0.1.1] — 2026-12-01

- **Unreal detection:** a repo is Unreal when its root `coordinator.local.md` declares it, or when it declares nothing and holds a `.uproject` at its root. `.claude/coordinator.local.md` is no longer read for a declaration. The Unreal launch notices and the project-rag tier follow that rule, never the box's installs.
- **Agents:** subagents and non-Claude stages start with the least context and tools they need.
- **Repo setup:** seeds the absolute-path lint gate.
- **Decision records:** a record needs the PM's quoted words.
- **Install:** asks for the user's name only when it is unclear.

## [0.1.0] — 2026-11-30

- **First release:** install as `coordinator@agent-coordinator`. Ships with agent-klabauter 0.1.0; each engine floor is a (repo, version) pair.
- **Guards:** the doctrine-edit guard is on by default. Agent edits to the instruction files a session always loads need approval. Which instruction file names are covered depends on the installed agent-klabauter engine. To turn it off: `machine-local set coordinator.feature.doctrine_edit_gate off`.
- **Families:** Muse is a model family for workflow stages.
- **Tests:** pytest runs without `-n` use parallel workers by default.
