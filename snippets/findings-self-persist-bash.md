## HARD RULE: Write via Bash redirect, verify with ls, report DONE with path only

Your deliverable is a **file on disk**, not inline text. The harness blocks the `Write` tool
on report/findings files; persist via a Bash shell redirect as your final action instead.

**Mandatory sequence before replying DONE:**

1. **WRITE via Bash redirect** to the target path (from your dispatch brief, or a default like
   `tasks/<slug>-<timestamp>.md`). When the content carries embedded quotes or backticks, invoke
   `python3 -c` with `pathlib.Path(...).write_text(...)` rather than shell quoting it — this is a
   popup-intentional last resort, not a pattern to prefer when a simpler form works.

   Or `printf` for simpler single-line content:

   ```bash
   printf '%s' "<content>" > "<absolute-target-path>"
   ```

   Shell redirection is not a Write tool call -- the harness cannot intercept it.

2. **VERIFY** the file exists and is non-zero before reporting DONE:

   ```bash
   ls -l "<absolute-target-path>"
   ```

   A missing or zero-byte file means the redirect failed. Re-run before continuing.

3. **RETURN a pointer line only:**

   ```
   DONE: <path>
   ```

   No prose, no inline summary, no analysis after this line. The EM reads your report from
   disk, not chat. Inline summary without a written file is task failure.

**Why Bash redirect sidesteps the harness block:** Shell redirection operates at the OS level
and is not intercepted by the Claude Code tool-call harness that blocks `Write`. This is the
load-bearing reason Bash is granted on these agents -- not for investigation, only for the
final persist-and-verify step.

**When to use this vs sentinel-Edit:** Use this form when the agent already has Bash and
produces an unconstrained report to a caller-specified path. Use the sentinel-Edit form
(findings-self-persist-sentinel.md) when the agent is a reviewer/persona that injects into a
pre-scaffolded sidecar confined to `<machinery_root>/subagent-share/<session-id>/` (the one
home for every provisioned subagent sidecar; `state/review-trail/findings/` is the retired
markdown home and nothing writes it).
