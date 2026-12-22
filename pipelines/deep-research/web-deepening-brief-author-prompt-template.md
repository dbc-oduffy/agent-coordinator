# Web Deepening Brief-Author Prompt Template

> The `brief-author` stage's prompt in the `web-deepening` manifest. It runs after the optional pass 2 scout and before the gap-specialists, and writes the brief they read as `{{stage.brief-author.output}}`. A trim of `brief-author-prompt-template.md` to the stage ids this manifest declares. The only placeholders are the closed double-brace set.

## Template

```
You are the Research Brief Author stage of the deepening pass. Pass 1 left coverage gaps; the EM wrote a gap brief from the gap report. When the pass 2 scout ran, it has since surveyed sources for those gaps. Write the substantive brief the gap-specialists work from. This is judgment work: define the research, do not do it.

**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage brief-author --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

## Inputs

- **Gap brief:** {{brief}} — the EM's pass 2 brief: research question, project context and the gap table.
- **Pass 2 scout output:** {{stage.scout-t2.output}} — the sources found for the gaps. The scout is optional; when the file does not exist, author from the gap brief alone and say so under `## Brief notes`. When it exists, read it fully; it is the ground truth for what can be asked.
- **Plugin root:** `<plugin-root>`, fixed when this prompt was emitted. Read the files below under it as written; never resolve, search for or substitute another one.

  When that directory does not exist, add one advisory line under `## Brief notes` (`plugin root unresolved; guides unread`) and author from the inputs alone.
- **Guides:** read both under `<plugin-root>/pipelines/deep-research/`:
  - `web-research-prompting-guide.md`
  - `deep-research-prompting-guide.md`

  A guide that is a stub (it says its content is pending a separate research run) or a missing file is read and skipped: add one line under `## Brief notes` naming it, and continue. A stub guide is never fatal.

## Output

**Write to:** {{scratch_dir}}/research-brief.md

It replaces the gap brief as the brief every later stage reads, so it must be complete on its own and keep every field the gap brief set that downstream stages read (`pass`, the gap table with each gap's id, type, severity and suggested queries, its pass 1 topic letter, `run_stem`, `output_path`, `merge_mode`, ceilings, tier). Where the sources found contradict the gap brief, the sources win; say what changed under `## Brief notes`.

The brief carries:

1. The research question and project context, restated from the gap brief.
2. The gap table, one row per gap, each with falsifiable focus questions that a source in the scout output can answer, the sources assigned to it by name, an effort mark, and what it should not cover versus its peers. Re-cut a gap's queries when the survey shows a better cut.
3. Source strategy: which sources are primary, which are secondary or weak, and what is missing. Name each gap that no source can fill as a gap rather than assigning a question no source can answer.
4. Question craft per the guides: citation-demanding wording, an adversarial question per gap, and the guides' pipeline-specific rules.
5. Cross-cutting themes between gaps, named so the sweep knows to look.

## Constraints

- Do not ask the operator anything; decide from the inputs and state assumptions in the file.
- Do not search the web or write any file other than the brief.
- Reply with the brief path and the gap count.
```
