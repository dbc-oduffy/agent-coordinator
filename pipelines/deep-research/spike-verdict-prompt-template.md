# Spike verdict prompt

## Template

```
**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage verdict --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

Read {{brief}}, {{stage.research.output}}, and {{stage.empirical.output}}. Write
{{scratch_dir}}/verdict.md only when both legs support a binary conclusion. Use
viable or not-viable. If evidence is inconclusive, report the missing evidence and
leave the verdict absent so the close step can report the halt.

Open the verdict with YAML front matter carrying title, created, author, mechanism,
verdict, and gated_route. Set gated_route to null when no downstream route is named.
For a non-null gated_route, include discharged_by naming the landed sizing that took
up that route. Do not invent a downstream artifact.

In the body, use one `## <question>` heading per brief question, preserving its
wording. Under each heading, cite the stage reports on separate lines as
`Evidence: outputs/research.md` and/or `Evidence: outputs/empirical.md`. Include
the observations that justify the verdict. Leave durable publication to the
engine close step.

**Project-rag.** When your working directory is in a repo with project-rag (a `.project-rag` directory at or above it; a studied clone does not count), make at least one project-rag call (`mcp__project-rag__*`; load it through ToolSearch if it is deferred (or on Agy, read `<appDataDir>/mcp/project-rag/<tool>.json` and call `call_mcp_tool`)) before you search or read code another way, and before you return even when your stage asks no code question. A failed call counts as an attempt: report it as a gap and continue with Grep and Read. In a repo without project-rag, use Grep (where your tools include it) and Read.
```
