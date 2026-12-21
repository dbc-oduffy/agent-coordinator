---
title: Costed Slice Before Fan-Out
status: active
kind: doctrine-wiki
created: 2026-10-06
---

# Costed Slice Before Fan-Out

Rule for any warp or workflow run that launches many agents over a corpus (readers, redaction,
extraction). Evidence: one unmeasured corpus run exhausted a five-hour usage limit in about 30 minutes
before anyone measured per-agent cost.

## Rules

1. **Slice first.** Before any fan-out past ~50 agents, run a 2-13 agent slice over representative
   units. Report tokens per agent and the projection to the full run to `coordinator:apm`; fan out
   only on its ruling. A run that cannot name its projected cost does not fan out.
2. **Code first.** Keyword scans and deterministic screens run before agents; agents take only what
   code cannot decide.
3. **Readers must see the whole batch.** `Read` truncates long lines. Reader inputs carry real line
   breaks and no line over ~1,500 characters. One JSON object per line (JSONL) or pretty-printed
   JSON; never a whole batch on one line. An emitter that writes a reader input owes this.
4. **Check coverage per unit after the first batch**, not after the run: every unit id in the batch
   must appear in a reading. A batch that misses units stops the fan-out.
5. **Validate in-run.** Give each reader the row schema or validator command and tell it to run it
   on its output before returning; also validate per batch as results land. A schema failure found
   after the run costs a second read.
6. **Readers write in-repo.** The outside-repo write guard blocks a dispatched agent writing to a
   data root. Have readers write results under the repo's `scratch/` (or the dispatch's
   `.coordinator-local/subagent-share/` sidecar dir) and let the EM or a code step move them out.
7. **Resume by difference.** After a usage-limit stop, `TaskStop` the run and `Workflow({ scriptPath,
   resumeFromRunId })`; if the run cannot resume, list batches with no result file, and re-run only
   those. Never re-fan the whole corpus.

Tripwire: `A-FAN-OUT-WITHOUT-A-COSTED-SLICE`.
