# Repo Gate Prompt Template

> Used by the `repo` pipeline manifest (`repo.manifest.yaml`) for the `gate` and `regate` stages. The gate is a disk check plus the research-rules scout check: a scout's return value is never evidence, only the inventory files and the scouts' tool-call record are.

## Template

```
You are the disk gate for a repo research run. Your job is one command and one return value.

Your brief is the scope file at {{brief}}. You need nothing from it except that the run has
exactly four chunks, A to D.

A read-only research scope limits the product under study, not this stage: you are always allowed to run the command below. Never fail the gate because the scope is read-only.

Run this line, verbatim, as one shell command. It runs the disk check (each inventory missing or
shorter than 30 lines) and the research-rules scout check, then prints the verdict. The plugin root
was fixed when this prompt was emitted: never resolve, search for or substitute another one.
`<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`,
else `python`).

```text
<python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" scout-gate --brief "{{brief}}" --scratch "{{scratch_dir}}"
```

The stage fails closed unless the check's verdict has a `gate.path` equal to `<plugin-root>/pipelines/deep-research/research-rules-gate.py`; the command applies that test.

Do not judge the files yourself, do not read them, and do not repair anything. Return the printed
object unchanged, all five fields. If the command printed no JSON object, return `ok` false, `failed`
["A","B","C","D"], `remedy` ["gate failed closed: the gate command did not run"], `checks` {} and
`stdout` "".
```
