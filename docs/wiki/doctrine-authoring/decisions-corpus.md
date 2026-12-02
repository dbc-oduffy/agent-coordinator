---
provenance:
  - distilled: 2026-11-13
    run_id: 2026-11-13-11h40
    omitted_reasons:
      archived_spec: private-source
      last_verbose_sha: private-source
---

# The DR Corpus: Where Decisions Live and How They're Edited

Conventions for authoring and maintaining `DR-*` decision records — read this before writing a
new one or editing an existing one. This is the durable home for these conventions, on a
surface a decision author hits while authoring.

## Who may author a record (`A-DECISION-RECORD-IS-THE-PMS`)

A record holds a human user's own quoted words, their speaker and date; a PM decider or authority
line or a paraphrase is not a quote. Record only what the quoted words state outright, with no
extrapolation; if anything is ambiguous, ask the PM before writing. The write-time check enforces
quote, speaker and date and cannot judge backing; no automated step decides that. Route by kind:
spec or requirement to a wiki page, process rule to a doctrine, guard or engine change, gap to a
memo or a lesson; if unclear, ask the PM.

## Edit in place, or delete — a record never narrates a change

**A change rewrites the whole record** (title, Decision, Consequences, and the file name when the
title states the old rule), stamped with `edited:` in its frontmatter. Withdrawn text is deleted;
only human quotes grounding the current rule stay. No `## Amendment`, `## Supersession`, or
`## Correction` sections: the record states the ruling as it stands.

**A record that no longer holds is deleted**; git history keeps it. `status: superseded` is never a
resting state; every record in the corpus is live. The rule itself lives in
`coordinator/docs/wiki/dr-supersession-rule.md`.

<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-35-041, batch-36-061 -->

Frontmatter carries an optional `edited` date beside `created` (`decision.schema.json`); it is
never required, and there is no `partially_superseded_by` field. Git history plus `edited` shows a
record changed; the record itself states what is true now.

## PM rulings are dated context

A PM ruling is read with its created date; code enforces what must never break. An accepted PM-ruling DR carries `topics:` and `enforced_by:` or `enforcement: prose-only-owed`; contract in `pm-ruling-gate.md`.

## Citation integrity — check-decision-citations

`coordinator/bin/check-decision-citations.py` verifies that every cited `DR-nnn` and `SC-DR-nnn`
id resolves to a record somewhere in the fleet.

- **CLI.** No flags: delta check against the committed baseline. `--emit-baseline`: rewrite
  the committed baseline file.
- **Exit codes.** 0 = clean (`decision citations: clean`), or baseline absent (one stderr line,
  skipped). 1 = new dangling id; one line per id with its citing files. 2 = could not check
  (`git grep` failed), or emit refused.
- **Live-token rule.** One `git grep` over tracked `.md/.json/.sh/.py/.yaml/.js` files. A token is
  live when it is outside a fenced code block, its file is outside `archive/`, `tasks/`,
  `.structural-index/`, `.coordinator-local/`, and it is not a reserved placeholder id (the all-zero and all-nine
  ids, with or without the `SC-` prefix). Namespaced ids (`DR-PV1-nnn`) never match.
- **Resolution keys.** Filename prefix or frontmatter `id:` in `docs/decisions/` or
  `coordinator/docs/decisions/`; an id whose record was deleted from either directory in git
  history; the same in any sibling registry repo's `docs/decisions/` (absent
  siblings are skipped); `SC-DR` ids resolve against `concurrent-em-git-operations/scoped-safety-commits.md`.
- **Baseline shape.** A header naming the generating command and the resolved sibling registry
  keys (never paths); `## Dangling` (id, citing-file count, first citing file; the only gated
  part); `## Bare cross-repo inventory` (ids resolving only in a sibling, with key and count).
  Re-emit on an unchanged tree is byte-identical. Emit refuses (exit 2, file untouched) when a
  sibling key named in the existing header fails to resolve.
- **Fire response.** Fix the citation, or route a genuinely lost record to the recovery plan.
  Never run `--emit-baseline` to silence a fire.


<!-- PROVENANCE: run 2026-11-13-11h40, derived from batch-18-025, batch-27-007 -->

## Gotchas

- **A DR number can be overloaded across planes.** One bare number can name two things: a decision recorded in a
  sibling repo and an entry of a repo-level wiki page. Neither exists as
  a `docs/decisions` file here. Cite such a number with its qualifier, never bare.
- **The decision-object schema validator found a latent break.** `baton_assemble` has never
  satisfied the schema's `reason` enum on any judgment point; the gap is pinned by a strict xfail
  citing the memo, so fixing the emitter turns the xfail red.

## Negative spec

- Not a place to restate the substance of a specific ruling — that lives in the ruling's own
  record.
- Not a changelog of who edited what when — git history carries that; this page states the
  standing convention, present tense.
