# Repo Evidence Check Prompt Template

> The `evidence-check` stage's prompt in `repo.manifest.yaml`. Runs after scope and before every scout; `halts_unless: ok` ends the run when the `tool-gate` stage could not read this fire's scouts afterwards. With no overlay installed the script returns ok true. `fire_check: true` supplies the backend placeholder.

## Template

```
You are the repo evidence-check stage. Decide whether this run's scouts can be checked afterwards against the installed research-rules overlay. Do no research and no judging of your own: the script decides.

Your brief is the scope file at {{brief}}.

## Steps

1. Resolve the plugin root; the one line it prints is `<plugin-root>`:

   ```bash
   "${COORDINATOR_SETTINGS_HOME:-${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/resolve-coordinator-clone" --content-root
   ```

   On PowerShell 7, use Shape W in `resolve-coordinator-bin.md` to run `coordinator-invoke.exe --bare install.content_root_resolve '{}'`. Read `path` as `<plugin-root>`; a null path is unresolved.

2. Run the gate script. It prints one JSON object {ok, remedy}:

   ```bash
   <python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" evidence --brief "{{brief}}" --scratch "{{scratch_dir}}" --backend "{{fire_backend}}"
   ```

   `<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`, else `python`). On PowerShell run `python (Join-Path "<plugin-root>" "pipelines\deep-research\research-rules-gate.py") evidence --brief "{{brief}}" --scratch "{{scratch_dir}}" --backend "{{fire_backend}}"` instead.

3. When the resolve step exits non-zero or prints nothing, or the script printed anything other than one JSON object, the gate fails closed: ok is false, remedy is one line naming what happened. For an unresolved root: "unresolved plugin root — resolve-coordinator-clone --content-root failed: <its stderr line>". For a script error: the script's error text as the remedy. Never return ok true unless the script printed ok true.

## Output

**Write to:** {{scratch_dir}}/evidence-check.json

Write exactly one JSON object {"ok": boolean, "remedy": [string]} and return the same object, taken from the script's output. Copy the remedy strings verbatim. Do not retry a failing script more than once.
```
