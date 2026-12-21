# Run objective loop

A run's objective is durable on disk, checked by code after each execute wave, and acted on at the
terminal gate. A run ends only on the exit set under Stop rule, never "unknown". The engine
owns the artifact, the falsifier run, the loop and the terminal gate; doctrine and agents consume the shapes below and never restate them.

## When the objective is checked

- **Every stage entry and every post-compaction resume** re-reads `state/warp/<run_id>/objective.json`
  before anything else.
- **Per wave:** the falsifier script alone runs (code, no model). An axis that needs judgement gets
  at most one Haiku call, made inline at the wave boundary; it is never its own wave and never an
  Opus or Sonnet agent.
- **Terminal gate:** after the last planned wave, when the falsifier reports any axis failing, the
  objective-reacher fires. It never fires between planned waves.

## `objective.json`

`state/warp/<run_id>/objective.json`, written once at sizing:

```
{verbatim, falsifier: {script, sha256}, axes: [{id, claim, baseline, threshold}], written_at}
```

`falsifier.script` is a repo-relative path.

## Falsifier line and exit rule

The falsifier prints one JSON line per axis carrying at least `{axis, base, now, threshold, pass}`,
where `axis` equals `axes[].id`. Extra fields are allowed. It exits 0 only if every axis passes.
A non-JSON line, a missing axis or a timeout counts as `not_met` for that axis, never
indeterminate.

## Reacher input and output

Input: `{objective_path, failing, diff_range base..head, budget_left_usd, iteration}`, where
`failing` is the `pass=false` lines. Output: `{delta_plan_path, rows}`. The engine runs those rows
in executor waves and re-runs the falsifier. The reacher never declares done; only the falsifier's
exit code decides.

## `objective-loop.jsonl`

The engine appends per-check and per-iteration lines to `state/warp/<run_id>/objective-loop.jsonl`:

```
{wave, iteration, axes, spend_usd, at}
```

## Stop rule

A run ends only on this exit set:

- (a) **met**: the falsifier exits 0 on every axis. Engine outcome `met`.
- (b) **impossible**: the goal cannot be achieved; the evidence is named. Engine outcome `impossible`.
- (c) **doctrine conflict**: achieving the goal would go against First Officer doctrine; escalated to
  the EM and PM, never worked around. Engine outcome `doctrine_conflict`.
- (d) **exhausted**: n attempts, the time budget or the token budget spent. Engine outcome
  `exhausted`: not terminal; the run enters a rethink stage (research how to succeed, then a new
  plan) and never closes `partial`. The rethink adds judgement, not agents.

`closed_partial` is never an objective-loop outcome; it belongs to the plan-status ladder only.

(b) impossible and (c) doctrine conflict are distinct, explicit outcomes, never folded into
`not_met`. The judge's verdict is `met` or `not_met`, never unknown or indeterminate; a clause it
cannot settle is `not_met`. The run writes its own
axes into `objective.json` early, from the ask, before any executor wave; it never sees an
experiment's hidden objective.

## Division from the remnant loop

The remnant loop (a `not_met` plan verdict hands its remnant to an executor, then is re-judged)
closes a `not_met` terminal-judge verdict on a plan. The reacher closes failing falsifier axes of a
run objective at the terminal gate. Neither substitutes for the other.
