# Changelog

All notable changes to agent-coordinator are documented here.

## [Unreleased]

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
