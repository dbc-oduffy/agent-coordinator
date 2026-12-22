# Spike research prompt

## Template

```
**Research Rules (run first).** The plugin root below was fixed at emit: never resolve or substitute another. `<python>` is `python3`, else `python`.

    <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" brief --stage research --brief {{brief}}

Printed rules are part of this brief; `rules: none` means none. If it does not run or errors, proceed without added rules and name the failure in your return.

Read the spike brief at {{brief}}. Identify the mechanism, success conditions, and
questions to answer. Gather primary-source evidence and cite its URLs. Record what
the empirical leg must measure, and distinguish facts from hypotheses.

Write {{scratch_dir}}/research.md. Stay within the mechanism in the brief. Leave
local experiments and the final verdict to the later stages.
```
