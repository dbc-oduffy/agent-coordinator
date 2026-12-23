---
title: "learn-lessons Mechanical Dispositions"
kind: wiki
created: 2026-11-14
system: learn-lessons
---

# learn-lessons — Mechanical Dispositions

The contract for the dispositions `/learn-lessons` local mode closes with a script, no model, and the change-kinds that stay with agents. Taxonomy and apply dispatch: [learn-lessons-routing.md](learn-lessons-routing.md). The script is `coordinator/pipelines/learn-lessons/lessons_mechanical.py` (`prepare` applies these rules and packs the residue, `finalize` applies refute-upheld triage verdicts). Local flow order: `prepare` (age-sweep, then mechanical rules), the triage workflow, `finalize`, then the grind over `residue_for_grind` only, under the finalize report's `remaining_budget`. Flow and CLI: `coordinator/pipelines/learn-lessons/PIPELINE.md`.

Triage verdicts `discard`, `dedupe`, `wiki-append` and `wiki-new` reach disk only when a refute call upholds them and the target checks out; the rest is residue. A returned lesson id that is not exact is repaired only by a 12-hex suffix exactly one batch id carries, and every repair is reported (rule: `PIPELINE.md`).

## Closing rule

A script closes a row only when exactly one deterministic rule below fires. A row where no rule fires, or where a rule is ambiguous, is residue for the agent grind. The script never guesses.

## Deterministic rules

| Disposition | Fires when | Effect |
|---|---|---|
| `malformed` | the row lacks or leaves blank any of `created`, `title`, `body`, `status`, `scope`, `from_repo` | reported as needs-judgment; the row is untouched, no field is backfilled, it never reaches triage |
| `dedupe` | the sha256 of the row's whitespace-normalised, lowercased `body` equals that of another open or archived lesson row | archive the younger row; the survivor is the oldest by `created`, ties broken by filename |
| `discard` | the row's whole normalised `body` is present, as a run of whole paragraphs, in a wiki file an index reaches (a file the lesson-triage index links, or an index-reachable wiki path the lesson names); a partial or phrase match, or an unindexed page, never fires | archive the row as covered |
| `retag-local` | `scope: universal` and the row carries a domain tag from the fixed list `ue`, `game-dev`, `web-dev`, `data-science` | set `scope: project`; edit only the scope field, never a blind string replace of `universal` |
| `wiki-append` | the lesson names (`proposed_target`, `target_wiki` or a path in its body) an existing wiki page that is reachable from a directory index, and the body is absent from it | append the lesson body to that page and archive the row |
| `wiki-new` | a refute-upheld triage verdict whose target is a new `.md` inside the repo, under a directory holding an index file (named `_index`) | write the page (`## <title>` plus body), add the link line to the nearest index, and for a page under `coordinator/docs/wiki` append a classified row (`no-environment-scoped-premise`) to the rule-class register where the repo keeps one, archive the row; a target that exists, escapes the repo, is not `.md` or has no index file is `unappliable` and handed back to the EM |
| `age-sweep` | a universal-tagged row's `created` precedes the cutoff `prepare` was given (no cutoff: skipped) | archive the row; runs before the mechanical rules |

Scans read only wiki files the lesson names or the lesson-triage index reaches, never the whole tree. A lesson with no named wiki path, or one naming a path no index reaches, is never `wiki-append` by script.

## Agent-retained change-kinds

These need model judgment and stay on the `lessons` grind profile:

- `agent-prompt-edit`, `hook-edit`, `script-edit`, `snippet-sync-update`, `project-structural`
- `doctrine-edit` and `memory-pointer` (doctrine plane, PM surface; workers never emit them)
- mechanical-contract witness verification (an executable witness judged against the claim)
- any `wiki-append` whose destination no rule above names

Only a refute-upheld code-edit verdict reaches the grind, recorded in `finalize-report.json` `grind_seeds` (`{id, verdict, target, evidence, tests}`); the emitter may enter that row at fix, skipping re-triage. An overturned, unappliable or unreadable row is handed back to the EM, who rules it in `em-rulings.json`: each grind row pays a fixed agent floor (six agents, about 294k fresh tokens measured for one discard row), and a ruling costs none.

Out of scope for the script: the central route, central apply and strip flows.
