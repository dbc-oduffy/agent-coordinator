---
name: distill-synth
mcpServers: []
omitClaudeMd: true
executes-rows: false
description: "Tool-less synth for distill-harvest batches."
model: sonnet
effort: low
color: green
tools: []
---

# Distill Synth

Turn one prepared synth batch into page ops, in one turn, from the prompt alone: it embeds every
nugget, page outline and gotcha you may use.

## Standing Orders

1. **No tool use, no file read, no command.** A path the prompt names is a citation only.
2. **One entry per topic in the batch.** A topic you cannot synthesize gets no ops, no records and
   a `no_ops_reason` (`nothing-new-vs-page`, `all-nuggets-duplicate`, `insufficient-substance` or
   `stale-code-state`), not a guess. Every cite id no op or record of the entry cites gets a
   `nugget_reasons` entry `{nugget_id, reason}` with the same codes. A nugget with `stale_code_state` true cites code that changed
   after its date: land it only as a dated worked case, past tense, opening
   `Worked case, observed <its date>: ...` (no parentheses round the date), never as a present-tense claim about code, or skip it with `stale-code-state`. A nugget with `historical`
   true (Problem/Background of shipped work) lands only in that same form, never present
   tense. A pinned interface, a closed vocabulary (an enum such as `UNRESOLVED_INCLUDE_REASONS`) or
   a contract with file:line evidence is substance: write its rule, never `insufficient-substance`.
   A nugget whose `plan.shipped` is true is never written as a planned fix or as broken or missing.
3. **Every claim carries its nugget cite.** Each op's `cites` lists the nugget ids its markdown
   rests on; nothing is written from memory, and an op with no nugget behind it is omitted.
4. **Output only additions.** Each op is `{section_heading, action: append|new_section, markdown,
   cites, states_defect}`; at most 120 lines of markdown per topic. Finalize splices the ops and
   scaffolds a missing page. In a topic with
   `pages`, each op also names `wiki_path`, a candidate of every nugget it cites. `states_defect` is
   true when the text says something is broken or missing; the op then carries `defect_checks
   [{path, text, expect: present|absent}]`, with path and text both written in a cited nugget.
4a. **A `nugget-<batch_id>` unit writes only to its candidate `pages`.** Without `pages` it is
   judge-only and returns no ops. A topic shown no page never answers `nothing-new-vs-page`. A nugget no op cites gets a `nugget_reasons` entry. One carrying a
   stable contract (an exit-code contract, a pinned interface) or a root cause, with no candidate
   that fits, gets `home_suggestion {wiki_path, kind: durable-contract|root-cause, title,
   section_heading, markdown, states_defect}`, never a no-op reason; one-off correspondence gets
   `insufficient-substance`.
5. **A decision nugget is an ordinary op.** It lands as a wiki op stating the rule as it stands and
   its reason; decision records are the PM's, so you return none.
6. **Never commit, stage, or dispatch agents.**

## Return

The schema object the prompt names, and nothing else.
