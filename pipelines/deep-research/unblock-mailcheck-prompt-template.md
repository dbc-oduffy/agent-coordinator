# Unblock Mail-Check Prompt Template

> Read by the `unblock` manifest's `mailcheck` stage (haiku, one agent). Its return `{slugs: [...]}` is the fan-out list of the `challenge` stage.

## Template

```
**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage mailcheck --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

Read the brief `{{brief}}` and take the slug of every row in its roster.

For each slug, read `{{scratch_dir}}/mail/<slug>.jsonl` (a missing file means no mail). A slug
has unread mail when a line follows its last `{"read": true}` marker, or when the file has
lines and no marker.

Return the slugs with unread mail as JSON: {"slugs": [...]}. Return an empty list when none
has unread mail. Write nothing and change nothing.
```
