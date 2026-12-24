---
title: "Mixed-model workflows -- per-stage family routing in a Claude-led run"
status: active
---

# Mixed-model workflows

A Claude-led workflow can run an individual stage on another model family. Routing is a capability, not a default.

Mechanism: per-stage family routing is opt-in and runs out of process. It describes the opt-in per-stage family mechanism, with the 4-family spike run as evidence. The spike proves per-stage family routing is a capability without changing any default.

## Rules

- **Opt-in only.** A stage runs a non-Claude family only when its stage brief names a family. A brief that names none runs Claude, as before.
- **No default family on an agent.** No agent definition carries a default family; the family comes from the stage brief alone.
- **Default routing is unchanged.** Naming a family for one stage does not change any other stage, agent or tier map.
- **The stage returns a record, not its output.** The family-stage-runner agent returns one record shaped by `coordinator/schemas/family-stage-result.schema.json`: `family`, `stage` (`size`, `plan`, `review`, `write`, `scout`, `research`, `other`), `exit_code`, `output_path` (repo-relative, under `scratch/`), `verdict` (`OK`, `WARN`, `BLOCKED`, `FAILED`) and an optional `blocked_reason`. The output itself lives in the file `output_path` names.
- **Role binding.** `coordinator/pipelines/stage-family-binding.yaml` declares one role-to-family map (scout grok, research grok, review codex) with `fallback: claude`, dispatched through `coordinator:family-stage-runner`. It applies only when the run's brief names the binding; a `BLOCKED` or `FAILED` record reruns that stage on Claude, a step the workflow takes and records, never the runner.
- **Lean start.** A family stage starts with only the tools, MCP servers, skills and doctrine it needs, per the worker-start-context rule.
- **Prior art.** `coordinator:external-reviewer` already runs the codex CLI out of process; a family stage follows the same out-of-process shape.
- **CLI discovery.** A vendor CLI installed after a session starts (for example, grok at `$HOME/.grok/bin`, agy at `~/.local/bin/agy` or `$HOME/.gemini/antigravity-cli/bin/agy` on POSIX and `%LOCALAPPDATA%\Programs\Antigravity\bin` on Windows, muse at `%LOCALAPPDATA%\Programs\muse\muse.cmd` on Windows and `~/.local/bin/muse` on POSIX, or vibe at `~/.local/bin/vibe`) can be absent from that session's `PATH`, so the runner prepends the vendor's own bin directory before resolving the CLI with `command -v` and treats a still-unresolved CLI as `BLOCKED`.
- **A model family runs each role at a Claude tier.** A model family (Claude, Codex, ...) runs executor at Sonnet, reviewer and planner at Opus, scout at Haiku. The model is whatever `model-for-role <family> <role>` prints, and an unverified slot is BLOCKED. When a stage sets reasoning effort, the value is one of `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`; a stage that omits effort does not pick one.
- **Codex runs on Sol.** The Codex EM, planner and reviewer (the Opus tier) are Sol. Astra compares to Fable, costs about twice Opus, and is not a default for any role. Catalogue slugs come from `model-for-role codex <role>`, the engine map's.
- **Grok roles.** The engine role table and the family-stage Grok launch use the same slugs: planning `grok-4.7`, execution `grok-4.7-build-fast`, small/fast `grok-4.5`. Stage `other` launches `grok-4.7`. Fable and mythos stay unset. `grok-build` is not a routing target. A family-stage brief that sets effort appends `--reasoning-effort` with one of `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, or `max`. A brief that omits effort does not add the flag. A headless Grok EM plans on `grok-4.7` at `high`.
- **Agy roles.** `model-tiers.json` (`model_tiers.py`, `agy`) maps Opus (Tier 3) → `gemini-4-carbon` and Sonnet/Haiku (Tiers 2/1) → `gemini-helium`
  (`agyModel="gemini-4-hydrogen"` or `"gemini-4-neon"` in `_EXPLICIT_STANDARD`), paired with `--effort` from `coordinator/agent-effort-registry.yaml` when set; default Agy EM effort is `medium` (`AGY_EM_EFFORT`, `agy-coordinator.py`). Inside an Agy session's native `invoke_subagent`, the `Model` enum accepts `inherit` (default), `pro` (frontier), `flash` (workhorse), and `flash_lite` (fast).
