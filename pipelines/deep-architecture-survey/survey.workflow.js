/**
 * survey.workflow.js — background Workflow for the /architecture-survey (deep-architecture-survey)
 * Phase-1/2/3 orchestration.
 *
 * Purpose: replace the hand-fired parallel `Agent` dispatch that self-destructs at scale
 * (state/audits/2026-07/2026-07-12-architecture-survey-dogfood-friction-log.md findings #6-#9, #13 — a
 * 21-agent first wave tripped an ACCOUNT-LEVEL rate limit, killed all 21, ZERO outputs landed,
 * and the resulting cooldown poisoned every later vehicle for minutes). This script owns the
 * WHOLE pipeline — chunking, Phase-1 inventory, Phase-2 analysis, Phase-3 synthesis — inside one
 * background Workflow so the EM's context never holds the wave-map (finding #13, the strongest
 * architectural argument for the rebuild).
 *
 * Shared Workflow-resume primitive (adopt the IDENTICAL shape as the twin
 * `distill-harvest.workflow.js`, coordinator/pipelines/artifact-distillation/ — do NOT diverge):
 *   - An expensive, journaled wave BEFORE a fragile synth wave.
 *   - Wave-1 returns STRUCTURED output (schema:) so clustering/joining happens in plain JS with
 *     zero agent cost — no LLM re-groups the chunk table.
 *   - Wave-2 is one-agent-owns-one-output-file (disjoint scratch paths — no write collisions).
 *   - resumeFromRunId is load-bearing: a rate-limit wipe of the analyst wave re-runs ONLY the
 *     failed analysts; the Phase-1 chunk-table wave returns from the journal for free.
 *   - The two waves are NEVER merged into one resumable unit (merging re-pays the expensive wave
 *     on every later wipe — see plan Anti-scope: "Do NOT collapse the deterministic-extraction
 *     wave into the agentic wave").
 *
 * Divergence from the distill twin (deliberate, per plan Cross-plan coordination): the ANALYST
 * fan-out here runs at a LOW hard cap (~4, sequential sub-batches, ramp), not
 * min(16, cores-2) — burst ARRIVAL-RATE is what trips the account cooldown (finding #8), not
 * merely wave size, so distill's wider cap is the wrong shape for this pipeline. See
 * § Concurrency below for the full rationale and the explicit backoff-on-429 this pipeline also
 * needs that distill's lane does not (distill relies on resumeFromRunId alone; survey needs
 * BOTH resumeFromRunId AND in-script backoff because the friction log shows the SAME account
 * cooldown can outlast the Workflow tool's own ~24s terminal-error retry — finding #9).
 *
 * Phase-0.5 consume-gate (C-integrate, agent-klabauter's naming, 2026-07-12; hoisted off the agent lane,
 * 2026-08-20 — coordinator/bin/survey-consume-gate.py). At the Phase 0->1 boundary this Workflow
 * consumes `INPUT.consumeGate`, the pre-run stdout of that EM-side, pure-stdlib Python script —
 * it evaluates the survey-side RAG-present predicate (single authority per
 * coordinator/docs/contracts/arch-engine-scripts.md § Single-authority RAG-present predicate:
 * "agent-klabauter cartography fires iff rag has NO NON-EMPTY INDEX for the repo"), and on RAG-absent
 * invokes the `cartography.*` ops directly in-process (a real filesystem/subprocess primitive,
 * unlike this Workflow script) and reads their JSON artifact back with a plain `json.load()` —
 * no windowed transport, because there is no agent reply to truncate. The Workflow itself does
 * NOT dispatch, invoke, or read anything for this phase; it only consumes the already-validated
 * payload. A rag-present gate carries the tree census (`chunk_table.source === "tree"`), consumed
 * with the census wave skipped, plus `structure_path` (handed to the synthesis agents). Only when
 * the payload is absent, malformed, or declined does it fall back to the Phase-0 agentic
 * census wave below — the same disposition a declined op produced before the hoist. See
 * `coordinator/docs/wiki/coordinator-tripwires/workflow-agent-as-file-handle.md` for why this
 * work never belonged behind `agent()` in the first place. Chunk-K retirement (agent-klabauter
 * consume-contract, 2026-07-12): the untested inline bash at the (retired)
 * `coordinator/commands/architecture-survey.md:104-120` refresh churn/emergent-set pass is
 * replaced by `cartography.churn` for `mode === 'refresh'` runs, also run by the script and
 * consumed here as `INPUT.consumeGate.churn_result`.
 *
 * Spec backlink: docs/plans/2026-07-12-survey-rebuild-agent-klabauter-reliant.md § chunk C-integrate;
 * coordinator/docs/contracts/arch-engine-scripts.md (I/O contract, budget table, fail-loud invariants).
 *
 * Spec backlink: docs/plans/2026-07-12-survey-rebuild-agent-klabauter-reliant.md chunk C3.
 * Doctrine: coordinator/docs/wiki/em-operating-model/workflow-orchestration.md (vehicle-choice, chunking,
 * commit-discipline, model-selection rules — this script follows all of them).
 * Templates: ${CLAUDE_PLUGIN_ROOT}/pipelines/deep-architecture-survey/agent-prompts/ (per-phase files; Phase 1/2/3
 * prompt bodies — this script inlines adapted copies scoped to schema-forced structured return;
 * C4's condense-analyst-pages helper and H2-anchor enforcement are invoked BY THE PHASE-3 OPUS
 * AGENT ITSELF, not by this Workflow script — see the CONDENSE_HOOK comment at the Phase-3
 * boundary below for why (no in-script filesystem primitive)).
 *
 * Negative-spec: this script does NOT hand-fire a wide Agent wave first (finding #9 — the first
 * burst poisons the well for every later vehicle) — even the Phase-0 census wave is sub-batched
 * at the SAME low cap as the analyst wave, because a wide FIRST wave is exactly what trips the
 * cooldown regardless of which phase it's in. Wave-2 (Phase-2 analyst) agents do NOT commit —
 * per workflow-orchestration.md § Commit discipline inside workflows, the EM commits from the
 * returned manifest after the run. Analysts Write incrementally (partial-work salvage, finding
 * #7) — a killed agent still leaves usable sections on disk.
 */

export const meta = {
  name: 'deep-architecture-survey',
  description: '/architecture-survey Phase 0-3: Phase-0.5 consume-gate (INPUT.consumeGate, script-produced) -> deterministic chunk census fallback -> EM-side symbols receipt (INPUT.symbolsReceipt) -> Sonnet analysis (LOW-cap sequential sub-batches + ramp + backoff) -> per-system Sonnet synthesis shards + one cross-system agent',
  phases: [
    { title: 'consume-gate', detail: 'consumes INPUT.consumeGate (EM-side script output: RAG-present predicate + cartography.* op results) — zero agent dispatch; a rag-present gate carries the tree census (chunk_table.source "tree") and the census wave is skipped, reached only when the gate is absent, malformed or declined' },
    { title: 'census', detail: 'LOW-cap sequential sub-batches: Haiku per directory-bucket returns structured file list (schema-forced, journaled) — costed fallback, run only when the consume-gate is absent, malformed or declined (a tree or cartography census skips it)' },
    { title: 'inventory', detail: 'consumes INPUT.symbolsReceipt written by the EM-side symbols step (preflight, cartography.symbols, whole-artifact coverage read) — zero agent dispatch, no agentic fallback on partial coverage' },
    { title: 'analysis', detail: 'LOW-cap sequential sub-batches: Sonnet per system, narrative analysis + boundary catalog (schema-forced)' },
    { title: 'refresh', detail: 'refresh only, LOW-cap: one agent per selected system that has a page, editing it in place from its reason file and writing an outcome file' },
    { title: 'synthesis', detail: 'LOW-cap Sonnet shard per system (systems/{name}.md), then one cross-system agent for the atlas-wide files' },
  ],
}


// args arrives as a JSON string even when the caller passes a JSON array/object — guard
// unconditionally.
const INPUT = typeof args === 'string' ? JSON.parse(args) : args


// Native Workflow scriptPath loads this script; args exactly {argsFile, argsSha256} is expanded
// by the PreToolUse loader from the leg's immutable UTF-8 JSON snapshot, never embedded in script.
// Top-level resumeFromRunId retries only the same leg with identical script and expanded args.
//   runId: 'YYYY-MM-DD-HHhMM',
//   repoRoot, mode, scaleTier, since, systemDirs, censusBuckets
//   selection: <survey_select_step.py stdout>       // refresh only; absent -> halt selection-required
//                                                   //   (changed_systems[].paged, reason/page/outcome paths,
//                                                   //    plans[].preview_path, stable_systems)
//   consumeGate: <survey-consume-gate.py stdout> | absent  // incl. structure_path | null (+ structure_unavailable_reason)
//   chunkTable: [...] | absent                     // leg 2 of the census-fallback flow
//   symbolsReceipt: <symbols-receipt.schema.json> | absent  // absent -> halt symbols-step-required
//   analystInventory: <survey_inventory_step.py stdout>  // per-system paths and counts
//   fileIndexMode: 'generated' | absent            // repo already maintains file-index.md
//   pluginRoot                                     // optional override
// Results travel by path: manifests carry *_path fields and counts, never census, chunk-table or
// analysis payloads.

const RUN_ID = INPUT.runId
const REPO_ROOT = INPUT.repoRoot
const PLUGIN_ROOT = INPUT.pluginRoot || '\${CLAUDE_PLUGIN_ROOT}'
const MODE = INPUT.mode || 'first-run'
const SCALE_TIER = INPUT.scaleTier || 'full'
const CENSUS_BUCKETS = INPUT.censusBuckets || []
const SYMBOLS_RECEIPT = INPUT.symbolsReceipt || null
const ANALYST_INVENTORY = INPUT.analystInventory?.systems || {}
const GENERATED_FILE_INDEX = INPUT.fileIndexMode === 'generated'
// survey_select_step.py JSON (schema survey-selection/1); refresh requires it, bootstrap ignores it.
const SELECTION = (INPUT.selection && Array.isArray(INPUT.selection.changed_systems)) ? INPUT.selection : null
const CHANGED_BY_NAME = new Map((SELECTION ? SELECTION.changed_systems : []).map((c) => [c.name, c]))
const STABLE_SYSTEMS = SELECTION && Array.isArray(SELECTION.stable_systems) ? SELECTION.stable_systems : []

// external-constraint: engine-gap run 8b3057 shared scratch-and-build helper not shipped; read the run dir the select step reports once it ships.
const SCRATCH_DIR = `${REPO_ROOT}/state/scratch/deep-architecture-survey/${RUN_ID}`

// ---------------------------------------------------------------------------------------------
// Concurrency — LOW hard cap (~4), sequential sub-batches, ramp. (findings #6, #8, #9, #13)
// ---------------------------------------------------------------------------------------------
// Burst ARRIVAL-RATE is what trips the account-level cooldown, not merely wave width — a
// concurrency-cap OPTION passed to a single parallel() call does not bound arrival rate if the
// tool still fires all N `agent()` calls at once internally. This script therefore does the
// capping itself: split the work array into ramped sub-batches (sizes below) and `await` each
// sub-batch's `parallel()` call to completion before starting the next — batches are NEVER
// in flight concurrently. RAMP_SCHEDULE starts smaller than the steady-state cap and grows
// only after a batch fully succeeds, so a cold-account first batch never risks the full cap.
// RAMP_SCHEDULE is the one source of truth for the steady-state cap.
const RAMP_SCHEDULE = [2, 3, 4] // first batch=2, second=3, steady-state=4 thereafter

function rampSizeFor(batchIndex) {
  return RAMP_SCHEDULE[Math.min(batchIndex, RAMP_SCHEDULE.length - 1)]
}

function chunkArray(items, sizeFn) {
  const out = []
  let i = 0
  let batchIndex = 0
  while (i < items.length) {
    const size = sizeFn(batchIndex)
    out.push(items.slice(i, i + size))
    i += size
    batchIndex += 1
  }
  return out
}

// ---------------------------------------------------------------------------------------------
// Exponential-backoff-on-429 — deep enough to outlast a multi-minute account cooldown.
// ---------------------------------------------------------------------------------------------
// The friction log's empirical floor is an OBSERVED ~8-minute cooldown (finding #10: "After an
// 8-min cooldown, the sequential-sub-batch-of-4 Workflow drained all 17 remaining analysts, 0
// failures"). The Workflow tool's own default terminal-error retry exhausts in ~24s (finding
// #9) — far too shallow. This wrapper retries a sub-batch's `parallel()` call with exponential
// backoff whose CUMULATIVE wait exceeds 8 minutes before giving up, so a sub-batch that lands on
// an already-hot account rides out the cooldown instead of failing immediately.
//
// Backoff schedule (seconds): 30, 60, 120, 240, 300 (capped) — cumulative ~11.5 min > 8 min floor.
const BACKOFF_SCHEDULE_MS = [30_000, 60_000, 120_000, 240_000, 300_000]

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

// Detect a rate-limit / throttle failure from a settled agent() result. A throttled agent
// typically returns null/undefined (per the `.filter(Boolean)` convention this pipeline shares
// with the distill twin) or an object explicitly flagging a provider throttle — check both
// shapes defensively since the exact throttle signal is provider-surfaced, not schema-owned.
function looksThrottled(result) {
  if (!result) return true
  if (result.rate_limited === true) return true
  if (typeof result.error === 'string' && /rate.?limit|429|temporarily limiting/i.test(result.error)) return true
  return false
}

// Runs one sub-batch of thunks via parallel(), retrying the WHOLE sub-batch under exponential
// backoff if every member looks throttled (a sub-batch where SOME agents succeeded and some
// merely failed for unrelated reasons is not re-run wholesale here — the caller's failed-id
// bookkeeping re-dispatches only the missing ones on the NEXT top-level Workflow resume via
// resumeFromRunId, per the shared primitive's contract).
async function runBatchWithBackoff(thunks, label) {
  let lastResults = []
  for (let attempt = 0; attempt <= BACKOFF_SCHEDULE_MS.length; attempt += 1) {
    // Preserve raw (pre-.filter(Boolean)) results so we can discriminate
    // "every failure looks like a provider throttle" from "some agents crashed for unrelated
    // reasons" before committing to a full ~11.5min backoff schedule. Wiring
    // looksThrottled here means a non-throttle failure (e.g. a schema violation) does not pay
    // the full backoff — only a sub-batch where EVERY settled result looks throttled does.
    const rawResults = await parallel(thunks)
    lastResults = rawResults.filter(Boolean)
    const allLookThrottled = thunks.length > 0 && rawResults.every((r) => looksThrottled(r))
    if (!allLookThrottled) return lastResults
    if (attempt === BACKOFF_SCHEDULE_MS.length) {
      log(`${label}: exhausted backoff schedule (cumulative ~${BACKOFF_SCHEDULE_MS.reduce((a, b) => a + b, 0) / 1000}s) — all agents still throttled, giving up on this sub-batch`)
      return lastResults
    }
    const waitMs = BACKOFF_SCHEDULE_MS[attempt]
    log(`${label}: sub-batch fully throttled (attempt ${attempt + 1}), backing off ${waitMs / 1000}s before retry`)
    await sleep(waitMs)
  }
  return lastResults
}

// Drains `items` through `thunkFor` in ramped, sequential, backoff-protected sub-batches. This
// is the single low-level primitive every phase below uses — it is what makes "never hand-fire
// a wide wave" (finding #9's anti-scope) structurally true rather than a convention someone has
// to remember.
async function drainLowCap(items, thunkFor, phaseLabel) {
  const batches = chunkArray(items, rampSizeFor)
  const allResults = []
  for (let b = 0; b < batches.length; b += 1) {
    const batch = batches[b]
    log(`${phaseLabel}: sub-batch ${b + 1}/${batches.length} (${batch.length} agents, ramp size ${rampSizeFor(b)})`)
    const thunks = batch.map((item) => () => thunkFor(item))
    const results = await runBatchWithBackoff(thunks, `${phaseLabel} sub-batch ${b + 1}`)
    allResults.push(...results)
  }
  return allResults
}

const COMMON = `Repo: ${REPO_ROOT}. Do NOT git commit (EM commits from the returned manifest). ` +
  `No out-of-scope edits — this pipeline is RESEARCH ONLY, do not modify source files. ` +
  `Keep your task under ~10 minutes; if bigger, do the core and report what remains.`

// ---------------------------------------------------------------------------------------------
// Phase "0.5" — the consume-gate (C-integrate; hoisted off the agent lane, 2026-08-20). Consumes
// `INPUT.consumeGate`, the stdout of `coordinator/bin/survey-consume-gate.py` — an EM-side,
// pure-stdlib script the caller runs BEFORE this Workflow is invoked and passes through as a
// pure pass-through (see coordinator/commands/architecture-survey.md § Phase 0). This Workflow
// dispatches zero agents for this phase: it only reads the already-validated payload. Under
// rag-present the payload's chunk_table is the tree census (`source: "tree"`) and the census wave
// is skipped; the Workflow falls back to the Phase-0 agentic census wave only when
// `INPUT.consumeGate` is absent, malformed, or declined (`{ok: false, declined_reason}`, per the script's failure contract) — the same
// disposition a declined op produced before the hoist. See
// coordinator/docs/wiki/coordinator-tripwires/workflow-agent-as-file-handle.md for why this work
// never belonged behind `agent()`.
//
// Chunk-K retirement (agent-klabauter consume-contract, 2026-07-12): the untested inline bash at the
// (retired) coordinator/commands/architecture-survey.md:104-120 refresh churn/emergent-set pass
// (churned-all.txt / catalogued.txt diff, with its collation / deleted-at-HEAD / source-dir-
// prefilter footguns) is replaced by `cartography.churn` for mode === 'refresh' runs, invoked by
// the script above and consumed here as `INPUT.consumeGate.churn_result`. Per the C5 contract's
// Decision-application-boundary invariant, that op returns computed sets ONLY — the chunk-K
// threshold decision (emergent non-empty OR churn > 50% of catalogued) is THIS pipeline's call,
// not the op's, and no code here applies it: `churn_result` is only ever reported into
// `consumeGateStatus.churn_result` below, a documented gate that does not fire, pre-existing and
// out of scope.
// ---------------------------------------------------------------------------------------------

function phaseZeroFiveConsumeGate() {
  phase('consume-gate')
  const consumeGate = INPUT.consumeGate

  let ragPresent = false
  let churnResult = null
  let chunkTablePayload = null
  let structurePath = null
  let structureUnavailableReason = null
  if (consumeGate && typeof consumeGate === 'object') {
    ragPresent = !!consumeGate.rag_present
    churnResult = consumeGate.churn_result || null
    chunkTablePayload = consumeGate.chunk_table || null
    if (typeof consumeGate.structure_path === 'string' && consumeGate.structure_path) {
      structurePath = consumeGate.structure_path
    } else {
      structureUnavailableReason = consumeGate.structure_unavailable_reason || 'consume-gate output carries no structure_path'
    }
  }

  let censusResults = null
  let censusSource = null
  let censusWaveSkipped = false
  let cartographyUsed = false
  let cartographyOversizedSignal = 'unavailable'

  if (chunkTablePayload && chunkTablePayload.ok) {
    censusResults = chunkTablePayload.censusShapedResults
    censusSource = chunkTablePayload.source === 'tree' ? 'tree' : 'cartography'
    censusWaveSkipped = true
    cartographyUsed = censusSource === 'cartography'
    cartographyOversizedSignal = chunkTablePayload.oversizedSignalAvailable ? 'available' : 'unavailable'
    if (censusSource === 'tree') {
      log(`consume-gate: consumed INPUT.consumeGate — tree census consumed (rag_present=${ragPresent}, ${censusResults.length} system(s), oversized signal ${cartographyOversizedSignal}) — census wave skipped`)
    } else {
      log(`consume-gate: consumed INPUT.consumeGate — cartography.chunk_table extraction succeeded (${censusResults.length} system(s), artifact at ${chunkTablePayload.chunkTablePath}, oversized signal ${cartographyOversizedSignal}) — skipping the agentic census wave entirely`)
    }
  } else if (chunkTablePayload && !chunkTablePayload.ok) {
    log(`consume-gate: INPUT.consumeGate declined the census path (${chunkTablePayload.declined_reason}) — falling back to the agentic census wave`)
  } else if (!consumeGate || typeof consumeGate !== 'object') {
    log('consume-gate: INPUT.consumeGate absent or malformed — falling back to the agentic census wave')
  } else {
    log(`consume-gate: consumed INPUT.consumeGate — rag_present=${ragPresent}, carries no census chunk_table — falling back to the agentic census wave`)
  }

  if (structurePath) {
    log(`consume-gate: structure_path ${structurePath} — handed to the synthesis agents`)
  } else {
    log(`consume-gate: structure_unavailable_reason: ${structureUnavailableReason} — synthesis proceeds without structure.json`)
  }

  return {
    ragPresent, churnResult, censusResults, censusSource, censusWaveSkipped, cartographyUsed,
    cartographyOversizedSignal, structurePath, structureUnavailableReason,
  }
}

// ---------------------------------------------------------------------------------------------
// Phase "census" — deterministic-shaped structural extraction (the costed agentic fallback when
// the consume-gate above is absent, malformed or declined; a rag-present gate carries the tree
// census and a rag-absent one the cartography census, and either skips this wave). Returns a per-bucket file list + line counts as
// STRUCTURED data; clustering into the Phase-1 chunk table happens in plain JS below, zero
// agent cost, exactly matching the pattern the distill twin uses for nugget->topic clustering.
// ---------------------------------------------------------------------------------------------

const CENSUS_SCHEMA = {
  type: 'object',
  required: ['bucket_id', 'files'],
  properties: {
    bucket_id: { type: 'string' },
    files: {
      type: 'array',
      items: {
        type: 'object',
        required: ['path', 'loc'],
        properties: {
          path: { type: 'string' },
          loc: { type: 'number' },
          oversized: { type: 'boolean' }, // true when loc > 800 (C4's Read-pagination flag)
        },
      },
    },
    anomalies: { type: 'array', items: { type: 'string' } },
  },
}

function censusBriefFor(bucket) {
  return COMMON + `

You are a Haiku structural-census agent (Phase-0 of the /architecture-survey Workflow).

Your assigned bucket: ${bucket.bucketId} — ${bucket.description}
Directories/files to enumerate: ${JSON.stringify(bucket.dirs)}

List every SOURCE file under your assigned directories (use \`find\` / \`ls\` — do not read file
contents, this is enumeration only) and its line count (\`wc -l\`). Flag any file with loc > 800
as oversized: true (feeds the Phase-1 Read-pagination guard). Do NOT analyze, summarize, or
evaluate any file — this is mechanical enumeration, the same shape a deterministic agent-klabauter
\`arch-census\` op will eventually replace (${PLUGIN_ROOT}/docs/contracts/arch-engine-scripts.md).

Return the structured object with your full file list, and also Write that same object as JSON to
${SCRATCH_DIR}/census/${bucket.bucketId}.json (create the directory if missing): the EM-side
symbols step reads the per-bucket files from there, not from your reply.`
}

async function phaseZeroCensus() {
  phase('census')
  if (CENSUS_BUCKETS.length === 0) {
    log('census: no censusBuckets provided — INPUT already carries a precomputed chunk table (e.g. a C-integrate-consumed cartography.* payload); skipping census wave')
    return []
  }
  const results = await drainLowCap(
    CENSUS_BUCKETS,
    (bucket) => agent(censusBriefFor(bucket), {
      schema: CENSUS_SCHEMA,
      agentType: 'coordinator:lean-shell',
      phase: 'census',
      label: bucket.bucketId,
      model: 'haiku',
    }),
    'census'
  )
  return results
}

// Census oversized-set verification leg. One union invocation over every bucket's dirs: the agent
// is handed directories only and returns threshold-crossing paths plus one integer, so neither
// side can truncate and nothing the census claimed ever reaches it.
const CENSUS_OVERSIZED_THRESHOLD = 801 // matches CARTOGRAPHY_OVERSIZED_THRESHOLD

const CENSUS_REMEASURE_SCHEMA = {
  type: 'object',
  required: ['oversizedPaths', 'totalFiles'],
  properties: {
    oversizedPaths: { type: 'array', items: { type: 'string' } },
    totalFiles: { type: 'number' },
  },
}

function censusRemeasureBriefFor(dirs) {
  return COMMON + `

You are a mechanical command-runner (Phase-0 census verification of the /architecture-survey
Workflow). Do NOT judge, summarize, or analyze anything, and do NOT read file contents yourself.

Run exactly this command and capture its stdout. Copy it verbatim, including the quoted heredoc
delimiter (<<'PY') and the closing PY line:

  python3 - <<'PY'
import json, os
dirs = json.loads(r'''${JSON.stringify(dirs)}''')
skip = {".git", "node_modules", "__pycache__"}
paths = []
for d in dirs:
    if os.path.isfile(d):
        paths.append(d)
        continue
    for root, names, files in os.walk(d):
        names[:] = [n for n in names if n not in skip]
        for f in files:
            paths.append(os.path.join(root, f).replace(os.sep, "/"))
paths = sorted(set(paths))
over = []
for p in paths:
    try:
        with open(p, "rb") as fh:
            n = fh.read().count(b"\\n")
    except OSError:
        continue
    if n >= ${CENSUS_OVERSIZED_THRESHOLD}:
        over.append(p)
print(json.dumps({"oversizedPaths": over, "totalFiles": len(paths)}))
PY

Parse that stdout as JSON and return its two fields unchanged. On any non-zero exit, report the
failure and return no counts — do NOT estimate, infer, or reconstruct them by other means. Do not
write any output file.`
}

async function remeasureCensusOversized(dirs) {
  const results = await runBatchWithBackoff(
    [() => agent(censusRemeasureBriefFor(dirs), {
      schema: CENSUS_REMEASURE_SCHEMA,
      agentType: 'coordinator:lean-shell',
      phase: 'census',
      label: 'census-oversized-remeasure',
      model: 'haiku',
    })],
    'census oversized-remeasure'
  )
  return results[0] || null
}

// Pure: overwrites each census file's `oversized` with membership in the measured set. Returns
// the corrected results and the paths whose flag flipped. No agent() call, no logging.
function reconcileCensusLoc(censusResults, measuredOversizedPaths) {
  const measured = new Set(measuredOversizedPaths || [])
  const divergences = []
  const corrected = censusResults.map((bucket) => ({
    ...bucket,
    files: (bucket.files || []).map((f) => {
      const truth = measured.has(f.path)
      if (!!f.oversized !== truth) divergences.push(f.path)
      return { ...f, oversized: truth }
    }),
  }))
  return { corrected, divergences }
}


// Deterministic in-JS clustering of census files into Phase-1 sub-chunks by directory/prefix,
// at zero agent cost.
function buildChunkTable(censusResults) {
  const SUBCHUNK_SIZE = 10 // midpoint of the 8-12-file sub-chunk rule
  const chunks = []
  for (const bucket of censusResults) {
    const files = (bucket.files || []).map((f) => f.path)
    const oversized = (bucket.files || []).filter((f) => f.oversized).map((f) => f.path)
    if (files.length === 0) continue
    const subChunkCount = Math.ceil(files.length / SUBCHUNK_SIZE)
    for (let i = 0; i < subChunkCount; i += 1) {
      const slice = files.slice(i * SUBCHUNK_SIZE, (i + 1) * SUBCHUNK_SIZE)
      const subChunkLabel = subChunkCount > 1 ? String.fromCharCode(65 + i) : '—' // A, B, C... or — for single-chunk systems
      chunks.push({
        systemName: bucket.owner || bucket.bucket_id,
        subChunkLabel,
        files: slice,
        oversizedFiles: oversized.filter((p) => slice.includes(p)),
      })
    }
  }
  return chunks
}


// Groups Phase-1 chunks back up by systemName for the Phase-2 one-analyst-per-system dispatch.
function groupChunksBySystem(chunks) {
  const bySystem = new Map()
  for (const c of chunks) {
    if (!bySystem.has(c.systemName)) bySystem.set(c.systemName, [])
    bySystem.get(c.systemName).push(c)
  }
  return [...bySystem.entries()].map(([systemName, systemChunks]) => ({ systemName, chunks: systemChunks }))
}


// Receipt halts the EM-side symbols step (survey_symbols_step.py) may write; each is returned as
// this run's `halted` label verbatim. Schema: symbols-receipt.schema.json.
const RECEIPT_HALTS = [
  'symbol-extract-missing',
  'symbols-artifact-preexists',
  'symbols-producer-failed',
  'symbols-coverage-truncated',
  'symbols-extractor-unavailable',
]

// Deduped, request-ordered file list across every Phase-1 sub-chunk — the single
// `cartography.symbols` invocation's `files` param.
function buildSymbolsFileList(chunkTable) {
  const seen = new Set()
  const files = []
  for (const chunk of chunkTable) {
    for (const f of chunk.files) {
      if (!seen.has(f)) {
        seen.add(f)
        files.push(f)
      }
    }
  }
  return files
}

// Phase "inventory": consumes INPUT.symbolsReceipt, the receipt the EM-side symbols step
// (survey_symbols_step.py) wrote after running the preflight, the pre-existence check and
// `cartography.symbols`, and reading the artifact whole. No agent runs here: the Workflow has no
// filesystem or subprocess primitive, so a Haiku "file handle" for that work is the
// workflow-agent-as-file-handle tell. No agentic fallback on partial coverage either: a stop here
// writes no atlas rather than narrowing the tree silently. Unsupported extensions are the one
// narrowing that is allowed, because no producer claims them and nothing can be installed to fix it.
//
// Returns { halted, ... } (a distinct label, detail logged) or { symbolsArtifactPath, ... }.
function phaseOneSymbolsExtraction(chunkTable) {
  phase('inventory')
  const files = buildSymbolsFileList(chunkTable)

  const receipt = SYMBOLS_RECEIPT
  if (!receipt || typeof receipt !== 'object') {
    log('inventory: INPUT.symbolsReceipt absent — the EM-side symbols step has not run for this chunk table; halting so the caller runs it and re-invokes')
    return { halted: 'symbols-step-required' }
  }

  if (receipt.halt || receipt.ok !== true) {
    const label = RECEIPT_HALTS.includes(receipt.halt) ? receipt.halt : 'symbols-producer-failed'
    const sample = (receipt.unavailable_sample || []).map((u) => `${u.path} (${u.reason})`).join('; ')
    log(`inventory: symbols step halted with ${receipt.halt || 'no halt label on a not-ok receipt'}${label !== receipt.halt ? ` (reported as ${label})` : ''}${sample ? ` — affected: ${sample}` : ''}${receipt.coverage_note ? ` — coverage_note: ${receipt.coverage_note}` : ''}`)
    return { halted: label }
  }

  if (typeof receipt.total_files !== 'number' || receipt.total_files !== files.length) {
    log(`inventory: symbols artifact carries ${receipt.total_files} file entries, chunk table requests ${files.length} — truncation/containment fault, stopping (no agentic fallback)`)
    return { halted: 'symbols-coverage-truncated' }
  }

  // `unavailable` (a claimed extension whose extractor is absent) is a fixable install fault and
  // stops the run; `unsupported` (no producer claims the extension) narrows the inventory.
  if (receipt.unavailable_count > 0) {
    log(`inventory: ${receipt.unavailable_count} of ${files.length} requested file(s) could not be attempted by an extractor that claims them — stopping rather than narrowing the tree silently (no agentic fallback)`)
    return { halted: 'symbols-extractor-unavailable' }
  }

  const inventoriedCount = receipt.total_files - receipt.unsupported_count
  if (receipt.unsupported_count > 0) {
    const breakdown = (receipt.unsupported_extensions || []).map((e) => `${e.ext} x${e.count}`).join(', ')
    log(`inventory: NARROWED PASS — ${receipt.unsupported_count} of ${files.length} requested file(s) carry extensions no symbol producer claims and are excluded; ${inventoriedCount} file(s) are inventoried. Excluded by extension: ${breakdown}`)
  } else {
    log(`inventory: symbols step covered all ${receipt.total_files} requested file(s), artifact at ${receipt.artifact_path}`)
  }

  return {
    symbolsArtifactPath: receipt.artifact_path,
    chunkTablePath: receipt.chunk_table_path || null,
    totalFiles: receipt.total_files,
    inventoriedCount,
    excludedByExtension: receipt.unsupported_extensions || [],
  }
}

// ---------------------------------------------------------------------------------------------
// Phase "analysis" — Sonnet system analysis, one agent per system, reading ALL its sub-chunk
// inventories. Same LOW-cap sequential-sub-batch treatment as Phase-1 — this is exactly the
// wave that tripped the account-level rate limit in the friction log (21 Sonnet analysts fired
// at once, findings #6-#9).
// ---------------------------------------------------------------------------------------------

const CENSUS_DIR = `${SCRATCH_DIR}/census`

const ANALYSIS_SCHEMA = {
  type: 'object',
  required: ['analysis_path'],
  properties: {
    // market-intel signal #1 / AC3: RETURNED path is authoritative, not the suggested one.
    analysis_path: { type: 'string' },
    boundary_count: { type: 'number' },
    partial: { type: 'boolean' },
    anomalies: { type: 'array', items: { type: 'string' } },
  },
}

function previewBlockFor(system) {
  const previews = (system.plans || []).map((p) => `- preview_path: ${p.preview_path} (plan ${p.path})`).join('\n')
  return `
### Plan previews (script first, bounded previews)
${previews || '(no plan previews supplied for this system)'}
Read at most 10000 characters of any plan, from the preview_path entries above; do not browse docs/plans, archive or docs/decisions beyond these previews.
`
}

function analysisBriefFor(system) {
  const suggestedPath = `${SCRATCH_DIR}/${system.systemName}-phase2-sonnet.md`
  const inventory = ANALYST_INVENTORY[system.systemName]

  return COMMON + `

You are a Sonnet system-analysis agent (Phase-2 of the /architecture-survey Workflow).

System: ${system.systemName}
${previewBlockFor(system)}
Scale tier: ${SCALE_TIER} (narrative tier: describe boundaries/roles in prose rather than
enumerate every symbol; full/hybrid tier: standard per-function analysis).

### Phase-1 Symbol Inventory
This system has ${inventory.files} paths, with ${inventory.inventoried} inventoried and
${inventory.unsupported} unsupported. Extension counts: ${JSON.stringify(inventory.common_extensions || {})}.
Use ${inventory.rows_path}, which has one JSONL row per file, with symbol counts and bounded examples.
Read at most 40 rows at a time or filter the JSONL by path or symbol name before reading it.
Use source files and Project RAG symbol and relationship queries to confirm boundaries, callers and callees.
Cover the whole system. Use the inventory to account for paths outside the capabilities of the symbol extractor.


Produce the full system analysis per the Phase-2 Discovery template in
${PLUGIN_ROOT}/pipelines/deep-architecture-survey/agent-prompts/phase-2-discovery.md: System Narrative, Information
Flow Diagram (ASCII, max 100 chars wide), Boundary Catalog (exhaustive — every entry point and
boundary crossing you find), Key Architectural Observations (Strengths/Concerns/Notable
Patterns — no grade, this is discovery not audit), Summary (top 3-5 aspects).

**Enforce stable H2 section anchors** (##  System Narrative, ## Information Flow Diagram,
## Boundary Catalog, ## Key Architectural Observations, ## Summary) exactly as named — the
Phase-3 condense-analyst-pages helper (C4) extracts sections by matching these H2 headers
verbatim; a wrong header level or reworded heading breaks that extraction.

Write your complete analysis to: ${suggestedPath}. Return the real path as analysis_path. This
is RESEARCH ONLY — do not modify any source file.`
}

async function phaseTwoAnalysis(systems) {
  phase('analysis')
  if (systems.length === 0) {
    log('analysis: no systems to dispatch')
    return []
  }
  return drainLowCap(
    systems,
    (system) => agent(analysisBriefFor(system), {
      schema: ANALYSIS_SCHEMA,
      agentType: 'coordinator:executor',
      phase: 'analysis',
      label: system.systemName,
      model: 'sonnet',
    }).then((r) => (r ? { ...r, system_name: system.systemName } : r)),
    'analysis'
  )
}

// ---------------------------------------------------------------------------------------------
// Phase "refresh" — one agent per selected system that has a page. Reasons, answers and page text
// travel by path only; the reply carries counts and section names.
// ---------------------------------------------------------------------------------------------

const EMPTY_TREE_SHA = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'

const PAGE_SCHEMA = {
  type: 'object',
  required: ['outcome_path', 'outcome', 'reasons_answered', 'sections_edited'],
  properties: {
    outcome_path: { type: 'string' },
    outcome: { type: 'string', enum: ['edited', 'still-true'] },
    reasons_answered: { type: 'number' },
    sections_edited: { type: 'array', items: { type: 'string' } },
  },
}

const laneFor = (entry) => (entry.all_unsure ? 'check-first' : 'page-edit')
// A page whose reasons name no file at all is read from the system's inventory instead.
const namesNoFile = (entry) => entry.offered_files === 0 && entry.removed_files === 0

function systemSlugs() {
  return [...new Set([...Object.keys(ANALYST_INVENTORY), ...STABLE_SYSTEMS])]
}

function pageRefreshBriefFor(system) {
  const entry = CHANGED_BY_NAME.get(system.systemName)
  const inventory = ANALYST_INVENTORY[system.systemName]
  const lane = laneFor(entry)
  const laneRule = lane === 'check-first'
    ? 'Check every reason against the page before any edit. If the page is still true, do not write to it.'
    : 'Answer each reason, then edit. A page that proves still true is also left alone.'
  const firstRead = SELECTION.base_sha === EMPTY_TREE_SHA
    ? 'base_sha is the empty tree: read each of these files itself.'
    : `The first read of each is \`git diff ${SELECTION.base_sha} ${SELECTION.head_sha} -- <file>\`.`
  const reading = namesNoFile(entry)
    ? `The reasons name no file and no changed file is known. Use the system inventory ${inventory.rows_path}
(one JSONL row per file, ${inventory.files} paths); read at most 40 rows at a time.`
    : `Your reading list is \`offered_files\` in the reason file (${entry.offered_files} file(s)).
${firstRead}
Read each path in \`removed_files\` (${entry.removed_files} file(s)) with \`git show ${SELECTION.base_sha}:<file>\`.`

  return COMMON + `

You are the page agent (refresh lane of the /architecture-survey Workflow) for one existing atlas
page. You are a LEAF agent — do NOT spawn further agents. The page is an atlas document, not source.

System: ${system.systemName}
Lane: ${lane}. ${laneRule}
Page: ${entry.page_path}
Reason file (${entry.reasons_total} reason(s)): ${entry.reasons_path}
Outcome file (you write it): ${entry.outcome_path}

Follow the edit rules in ${PLUGIN_ROOT}/pipelines/deep-architecture-survey/agent-prompts/phase-2r-refresh.md.
Read the page and the reason file from those paths.

### Reading
${reading}
Open another file only when it calls, or is called by, a changed name and you need it to confirm a
claim. List each in callers_read.
${previewBlockFor(system)}
### Editing
Change only passages a reason makes false or incomplete, with the Edit tool. Never rewrite the page
with Write, reword or reorder other text, rename a heading, or touch last_attested,
connected_systems or cross_system_connections. If you edit the page, set last_mapped.

For any passage or dependencies entry you change:
${PATH_RULE}
Use exact system slugs from the system inventory, including unchanged systems.
System inventory slugs: ${JSON.stringify(systemSlugs())}
List every outgoing dependency on another system under dependencies, using those slugs, and put
anything else under external_dependencies.
Label declaration-only and untraced edges so they are distinguishable from verified calls.

### Outcome file
JSON: {system, outcome, answers: [{index, verdict, evidence}], sections_edited, callers_read}.
outcome is "edited" or "still-true". One answer per reason, index being its 0-based position in
\`reasons\`; verdict is "still-true" or "page-changed"; evidence is a file and line and what it shows.

Return only {outcome_path, outcome, reasons_answered, sections_edited}; the answers stay in the file.`
}

async function phasePageRefresh(systems) {
  if (systems.length === 0) return []
  phase('refresh')
  return drainLowCap(
    systems,
    (system) => agent(pageRefreshBriefFor(system), {
      schema: PAGE_SCHEMA,
      agentType: 'coordinator:executor',
      phase: 'refresh',
      label: `refresh-${system.systemName}`,
    }).then((r) => (r ? { ...r, system_name: system.systemName } : r)),
    'page refresh'
  )
}

// ---------------------------------------------------------------------------------------------
// Phase "synthesis" — one Sonnet shard per system (each writes systems/{name}.md, drained at the
// LOW cap with backoff), then one cross-system agent for the atlas-wide files. One agent over all
// systems overflows its context at scale; the shard count is the system count.
//
// CONDENSE_HOOK (review-corrected, findings #6/#7): this Workflow script has NO in-script
// filesystem primitive (agent/parallel/phase/log is the whole API — see the file header docstring
// and workflow-orchestration.md) — it can never itself Read `analysis_path` off disk to inline
// real content. Every phase boundary in this script (see the identical pattern at the Phase-1 ->
// Phase-2 boundary above) therefore passes a PATH REFERENCE, not pasted content, and relies on
// the RECEIVING agent (which has Read access) to read the file itself. The Phase-3 synthesis
// brief below follows the SAME pattern deliberately: it passes analysis_path references, not
// pasted text, and instructs the Opus agent to Read each path directly and apply the
// condense-analyst-pages extraction (agent-prompts/condense-analyst-pages.md) itself
// when the combined analyst-page content is large. This is the actual, working flow — the C4
// helper's stated caller is this dispatch's Opus agent, not the Workflow script.
// ---------------------------------------------------------------------------------------------

const SYNTHESIS_SCHEMA = {
  type: 'object',
  required: ['artifacts_written', 'systems_count'],
  properties: {
    artifacts_written: { type: 'array', items: { type: 'string' } },
    systems_count: { type: 'number' },
    one_sided_connections: { type: 'array', items: { type: 'string' } },
    notes: { type: 'string' },
  },
}

const SHARD_MODEL = 'sonnet'
// The cross-system agent reads every system page and writes the atlas-wide files; its model is
// the one knob a caller may turn up for a large atlas.
const ANALYSIS_RESULTS_PATH = `${SCRATCH_DIR}/analysis-results.json`

const PATH_RULE = `Cite repository files by their exact path from the repository root (no leading
slash or dot segment, drive letter, home prefix, or ellipsis). Use the source evidence for that
path. For external components, historical snapshots, and runtime-only records, name the owner
and cite an external link or the local code that defines the contract.`

const SYNTHESIS_CONDENSE = `If the analyst pages you Read are large (approaching ~80K tokens / ~300KB combined), apply the
condense-analyst-pages extraction in ${PLUGIN_ROOT}/pipelines/deep-architecture-survey/agent-prompts/condense-analyst-pages.md
to each page: drop the \`## Information Flow Diagram\` H2 section,
keep everything else verbatim. This is text extraction only; do not re-author any analyst's judgment.`

// The run's structure.json travels by path, never inlined; null -> synthesis derives as before.
function structureBlock() {
  if (STRUCTURE_PATH) {
    return `System facts: ${STRUCTURE_PATH} (this run's structure.json from project-rag/SCIP) — Read it (Read tool) and draw system facts from it rather than re-deriving them.`
  }
  return `structure.json is unavailable this run (${STRUCTURE_UNAVAILABLE_REASON}); derive system facts as before.`
}

// Shard: one system's atlas page. A shard writes exactly docs/architecture/systems/{name}.md.
function synthesisShardBriefFor(system) {
  return COMMON + `

You are a Sonnet system-page synthesis agent (Phase-3 shard of the /architecture-survey Workflow).
You are a LEAF agent — do NOT spawn further agents.

System: ${system.system_name}
Phase-2 analysis: ${system.analysis_path} — Read it directly (Read tool); the Workflow script that
dispatched you has no filesystem access.
${structureBlock()}
${SYNTHESIS_CONDENSE}

Write ONE file: docs/architecture/systems/${system.system_name}.md, following the per-system page
template and YAML-frontmatter conventions in
${PLUGIN_ROOT}/pipelines/deep-architecture-survey/agent-prompts/phase-3.md (last_mapped:, mode:,
entry_points:, dependencies:). Mode: ${MODE}. last_attested is carried
forward from the existing page at that path if one exists and is never written by the survey. No
grade or status fields — this is discovery, not weekly-architecture-audit.

${PATH_RULE}
Use exact system slugs from the system inventory, including unchanged systems during refresh.
System inventory slugs: ${JSON.stringify(systemSlugs())}
List every outgoing dependency on another system under dependencies, using those slugs, and put
anything else under external_dependencies. Do not write connected_systems or
cross_system_connections; atlas_anchor_write.py writes both. If the existing page has a
connected_systems key, remove it.
Label declaration-only and untraced edges so they are distinguishable from verified calls.

Do NOT write any other file, any code, or modify any source file. Return artifacts_written
listing the path you wrote, and systems_count 1.`
}

// Cross-system agent: the four atlas-wide files plus analysis-results.json, after the shards.
function synthesisCrossSystemBriefFor(systems) {
  const newLine = (s) => `- ${s.system_name}: analysis ${s.analysis_path}, page docs/architecture/systems/${s.system_name}.md`
  const pageLine = (r) => `- ${r.system_name}: page ${CHANGED_BY_NAME.get(r.system_name).page_path}, outcome ${r.outcome_path}`
  const section = (title, lines) => `${title} (${lines.length}):\n${lines.join('\n') || '(none)'}`
  const editedPages = pageResults.filter((r) => r.outcome === 'edited')
  const stillTruePages = pageResults.filter((r) => r.outcome === 'still-true')
  const list = MODE === 'refresh'
    ? [
      section('Edited pages', editedPages.map(pageLine)),
      section('New pages', systems.map(newLine)),
      section('Checked and still true, pages unchanged', stillTruePages.map(pageLine)),
    ].join('\n') + '\nSet last_mapped in systems-index.md even when every page is still true: the next refresh starts from it.'
    : systems.map(newLine).join('\n')
  const stableBlock = (MODE === 'refresh' && SELECTION)
    ? `\nThis is a REFRESH scoped to the changed systems above. Stable systems (${STABLE_SYSTEMS.length}) were not re-analysed and their pages are not rewritten: ${JSON.stringify(STABLE_SYSTEMS)}.\nRead the existing pages this brief assigns and update the rows and connections the changed systems touch. Read a stable system's page under docs/architecture/systems/ to validate connections without rewriting it.\n`
    : ''
  const fileIndexInstructions = GENERATED_FILE_INDEX
    ? 'The repository generates docs/architecture/file-index.md. Leave that artifact to its generator. Use the per-system census counts below for the discovery index and distinguish its scope from the generated file index.'
    : 'Write docs/architecture/file-index.md from the census, covering each tracked file in scope.'
  const censusCounts = Object.entries(ANALYST_INVENTORY).map(([name, row]) =>
    `- ${name}: ${row.files} paths, ${row.inventoried} inventoried, ${row.unsupported} unsupported`).join('\n')
  const changedNames = [...editedPages, ...systems].map((s) => s.system_name)
  const changedFlag = (MODE === 'refresh' && SELECTION && changedNames.length > 0)
    ? ` --changed ${changedNames.join(',')}`
    : ''
  const resultsShape = MODE === 'refresh'
    ? `[{system_name, analysis_path, outcome_path}], null where one does not apply, for the systems
above`
    : `[{system_name, analysis_path}] for the systems
above`
  return COMMON + `

You are the cross-system synthesis agent (Phase-3 of the /architecture-survey Workflow). You are a
LEAF agent — do NOT spawn further agents. The per-system pages already exist${MODE === 'refresh' ? '' : ', one shard each'}.

Changed/synthesised systems: ${systems.length + pageResults.length}
${list}
${stableBlock}
First, before reading any page or writing any file, run
\`python3 "${PLUGIN_ROOT}/pipelines/deep-architecture-survey/atlas_anchor_write.py" --repo-root "${REPO_ROOT}"${changedFlag}\`
It writes connected_systems and its count on the system pages from their dependencies. You never
edit a system page by hand. On exit 2 it wrote nothing: report its message under notes.

Then read the system pages and analyses above directly (Read tool), and write the files below from them.
${structureBlock()}
${SYNTHESIS_CONDENSE}

Write these files per ${PLUGIN_ROOT}/pipelines/deep-architecture-survey/agent-prompts/phase-3.md:
docs/architecture/systems-index.md, docs/architecture/cross-system-map.md,
docs/architecture/connectivity-matrix.md. Include every census system in systems-index.md. Validate
cross-system connections bidirectionally across the system pages.

${fileIndexInstructions}
${censusCounts}

Run \`python3 "${PLUGIN_ROOT}/pipelines/deep-architecture-survey/atlas_anchor_reciprocity.py" --repo-root "${REPO_ROOT}"\`
as a read-only check. Record any one-sided pair under one_sided_connections and invalid paths
under notes for the EM's postflight. Per-system pages are read-only
for this agent. A directional dependency can have a backlink without a reverse dependency.

${PATH_RULE}

Finally write ${ANALYSIS_RESULTS_PATH} as JSON: ${resultsShape} (the Workflow returns its path, never its content). Do NOT write code or modify source
files. Return artifacts_written listing every path you wrote, including that JSON file.`
}

const EMPTY_ARTIFACTS = (r) => !r || !Array.isArray(r.artifacts_written) || r.artifacts_written.length === 0

// Returns { shardResults, failedShards, emptyShards, crossSystem } or null when there is nothing
// to synthesize. Shards drain through the same LOW-cap ramp + backoff as analysis; the
// cross-system agent runs after every shard finished.
async function phaseThreeSynthesis(analysisResults) {
  phase('synthesis')
  if (analysisResults.length === 0 && pageResults.length === 0) {
    log('synthesis: no analysis results to synthesize — halting')
    return null
  }
  // A refresh of paged systems only has no shard; the cross-system agent still runs.
  const shardResults = await drainLowCap(
    analysisResults,
    (system) => agent(synthesisShardBriefFor(system), {
      schema: SYNTHESIS_SCHEMA,
      agentType: 'coordinator:executor',
      phase: 'synthesis',
      label: `synth-${system.system_name}`,
    }).then((r) => (r ? { ...r, system_name: system.system_name } : r)),
    'synthesis shards'
  )
  const failedShards = analysisResults
    .map((s) => s.system_name)
    .filter((name) => !shardResults.some((r) => r.system_name === name))
  const emptyShards = shardResults.filter(EMPTY_ARTIFACTS).map((r) => r.system_name)
  if (failedShards.length > 0 || emptyShards.length > 0) {
    return { shardResults, failedShards, emptyShards, crossSystem: null }
  }

  const crossResults = await runBatchWithBackoff(
    [() => agent(synthesisCrossSystemBriefFor(analysisResults), {
      schema: SYNTHESIS_SCHEMA,
      agentType: 'coordinator:executor',
      phase: 'synthesis',
      label: 'cross-system-synthesis',
    })],
    'synthesis cross-system'
  )
  return { shardResults, failedShards, emptyShards, crossSystem: crossResults[0] || null }
}

// ---------------------------------------------------------------------------------------------
// Orchestration — anti-scope reminder: NEVER hand-fire a wide wave first (finding #9). Every
// wave below — including the consume-gate and census waves — goes through
// drainLowCap/runBatchWithBackoff.
// ---------------------------------------------------------------------------------------------

if (MODE === 'refresh' && !SELECTION) {
  // A refresh with no deterministic selection would regenerate every page: a corpus fan-out.
  return {
    phase_reached: 'selection',
    halted: 'selection-required',
    run_id: RUN_ID,
    resume_hint: 'Run survey_select_step.py (pipelines/deep-architecture-survey) and carry its JSON as `selection` in a new leg input file; recompute argsSha256 and start a fresh native run via scriptPath and args {argsFile, argsSha256}. Bootstrap mode needs no selection.',
  }
}
if (MODE === 'refresh') {
  // An entry from an older selector would silently take the whole-system route.
  const PAGE_PATHS = ['page_path', 'reasons_path', 'page_before_path', 'outcome_path']
  const lacking = SELECTION.changed_systems
    .filter((c) => typeof c.paged !== 'boolean' || (c.paged && PAGE_PATHS.some((key) => typeof c[key] !== 'string' || !c[key])))
    .map((c) => c.name)
  if (lacking.length > 0) {
    return {
      phase_reached: 'selection',
      halted: 'selection-reasons-missing',
      run_id: RUN_ID,
      systems_missing_reasons: lacking,
      resume_hint: 'Re-run survey_select_step.py under a new run id and carry its JSON unedited as `selection` in a new leg input file.',
    }
  }
}

// Per-phase agent-call counts, reported in every manifest so the run's spend is checkable.
let censusAgentCalls = 0
let analysisAgentCalls = 0
let refreshAgentCalls = 0
let pageResults = []
let newPagesWritten = []
const selectionChurnDivergence = []

// Refresh only, and only once the chunk table exists: what each system was offered and what came of it.
function refreshFields() {
  if (MODE !== 'refresh') return {}
  const census = new Map(groupChunksBySystem(chunkTable)
    .map((s) => [s.systemName, new Set(s.chunks.flatMap((c) => c.files)).size]))
  const outcomes = new Map(pageResults.map((r) => [r.system_name, r]))
  const row = (name) => {
    const entry = CHANGED_BY_NAME.get(name)
    const systemFiles = census.has(name) ? census.get(name) : null
    if (!entry) {
      return { system: name, lane: 'not-selected', offered_files: 0, system_files: systemFiles, reasons_total: 0, outcome: null }
    }
    return {
      system: name,
      lane: entry.paged ? laneFor(entry) : 'new-page',
      offered_files: entry.paged && !namesNoFile(entry) ? entry.offered_files : systemFiles,
      system_files: systemFiles,
      reasons_total: entry.reasons_total,
      outcome: outcomes.get(name)?.outcome || null,
    }
  }
  const withOutcome = (outcome) => pageResults.filter((r) => r.outcome === outcome).map((r) => r.system_name)
  return {
    refresh_files: [...new Set([...CHANGED_BY_NAME.keys(), ...STABLE_SYSTEMS])].map(row),
    checked_stable_systems: withOutcome('still-true'),
    pages_written: [...withOutcome('edited'), ...newPagesWritten],
    unanswered_reasons: pageResults
      .filter((r) => r.reasons_answered < CHANGED_BY_NAME.get(r.system_name).reasons_total)
      .map((r) => r.system_name),
  }
}

function selectionManifest(synthesisCalls) {
  return {
    agent_calls: {
      census: censusAgentCalls, analysis: analysisAgentCalls, synthesis: synthesisCalls,
      ...(MODE === 'refresh' ? { refresh: refreshAgentCalls } : {}),
    },
    changed_systems: SELECTION ? SELECTION.changed_systems.map((c) => c.name) : null,
    stable_systems: STABLE_SYSTEMS,
    selection_churn_divergence: selectionChurnDivergence,
    ...refreshFields(),
  }
}

// Phase-0.5 consume-gate (C-integrate; hoisted off the agent lane). Consumes INPUT.consumeGate,
// produced by coordinator/bin/survey-consume-gate.py before this Workflow was invoked. Absent,
// malformed, or declined -> the agentic census wave below runs unchanged, the same disposition a
// declined op produced before the hoist.
const gate = phaseZeroFiveConsumeGate()
const churnResult = gate.churnResult

let censusResults = gate.censusResults
let failedCensusBuckets = []
let cartographyUsed = gate.cartographyUsed
let cartographyOversizedSignal = gate.cartographyOversizedSignal
const STRUCTURE_PATH = gate.structurePath
const STRUCTURE_UNAVAILABLE_REASON = gate.structureUnavailableReason

if (!gate.censusWaveSkipped) {
  censusResults = await phaseZeroCensus()
  censusAgentCalls = CENSUS_BUCKETS.length
  failedCensusBuckets = CENSUS_BUCKETS
    .map((b) => b.bucketId)
    .filter((id) => !censusResults.some((r) => r.bucket_id === id))

  // Ratified behaviour: correct-and-log. The census's self-reported `oversized` is overwritten by
  // the measured set and each flipped path is logged; only a failed measurement halts.
  if (censusResults.length > 0) {
    const unionDirs = [...new Set(CENSUS_BUCKETS.flatMap((b) => b.dirs || []))]
    censusAgentCalls += 1
    const measured = await remeasureCensusOversized(unionDirs)
    const hasFiles = censusResults.some((r) => (r.files || []).length > 0)
    if (!measured || !Array.isArray(measured.oversizedPaths) || typeof measured.totalFiles !== 'number' || (measured.totalFiles === 0 && hasFiles)) {
      log('census: oversized-set re-measure failed to return a usable count — stopping (no agentic fallback)')
      return {
        phase_reached: 'census',
        halted: 'census-verification-failed',
        run_id: RUN_ID,
        census_dir: CENSUS_DIR,
        census_bucket_count: censusResults.length,
        failed_census_buckets: failedCensusBuckets,
      }
    }
    const reconciled = reconcileCensusLoc(censusResults, measured.oversizedPaths)
    censusResults = reconciled.corrected
    log(`census: re-measured ${measured.totalFiles} file(s), ${measured.oversizedPaths.length} oversized; corrected ${reconciled.divergences.length} divergent oversized flag(s)${reconciled.divergences.length ? ': ' + reconciled.divergences.join(', ') : ''}`)
  }
}

const chunkTable = censusResults.length > 0 ? buildChunkTable(censusResults) : (INPUT.chunkTable || [])

// Consume-gate observability, folded into every returned manifest below so a resumed/inspected
// run always shows whether cartography.* or the agentic fallback produced the chunk table.
const consumeGateStatus = {
  rag_present: gate.ragPresent,
  cartography_used: cartographyUsed,
  census_source: gate.censusSource || 'agentic',
  structure_path: STRUCTURE_PATH,
  structure_unavailable_reason: STRUCTURE_UNAVAILABLE_REASON,
  // Measured, never inferred from which branch ran: the deterministic path carries the signal
  // whenever the producer reply came back with an `oversized` list, and an older producer that
  // ignores `oversized_threshold` is the one case that still reports unavailable. Reporting which
  // branch fired instead of what the payload carried is what let a live capability read as a
  // producer gap for two weeks. Emitted on both branches rather than only when unavailable: a
  // missing key reads as "not checked", which is the ambiguity this exists to remove.
  oversized_signal: gate.censusWaveSkipped ? cartographyOversizedSignal : 'available',
  churn_result: churnResult,
}

if (chunkTable.length === 0) {
  return {
    phase_reached: 'census',
    halted: 'empty-chunk-table',
    run_id: RUN_ID,
    ...consumeGateStatus,
    census_dir: CENSUS_DIR,
    census_bucket_count: censusResults.length,
    failed_census_buckets: failedCensusBuckets,
  }
}

// Pointer facts shared by every manifest from here on: counts and paths, never the payloads.
const chunkTablePath = (SYMBOLS_RECEIPT && SYMBOLS_RECEIPT.chunk_table_path) || null
const payloadPointers = {
  census_dir: CENSUS_DIR,
  chunk_table_path: chunkTablePath,
  chunk_table_size: chunkTable.length,
  census_bucket_count: censusResults.length,
}

if (MODE === 'refresh') {
  const present = new Set(chunkTable.map((chunk) => chunk.systemName))
  const missing = SELECTION.changed_systems.map((system) => system.name).filter((name) => !present.has(name))
  if (missing.length > 0) {
    return {
      phase_reached: 'selection',
      halted: 'selection-census-mismatch',
      run_id: RUN_ID,
      missing_changed_systems: missing,
      ...consumeGateStatus,
      ...payloadPointers,
      ...selectionManifest(0),
      resume_hint: 'Reconcile omitted or retired systems in the selector and census before refreshing the atlas.',
    }
  }
  if (CHANGED_BY_NAME.size === 0) {
    return {
      phase_reached: 'selection',
      no_changes: true,
      run_id: RUN_ID,
      mode: MODE,
      ...consumeGateStatus,
      ...selectionManifest(0),
      note: 'The selector found no changed systems.',
    }
  }
}

const symbolsExtraction = phaseOneSymbolsExtraction(chunkTable)
if (symbolsExtraction.halted) {
  // 'symbols-step-required' is the census-fallback leg-1 end: the EM runs the symbols step over
  // census_dir and re-invokes with chunkTable + symbolsReceipt. Every other label is the receipt's
  // own halt, passed through verbatim.
  return {
    phase_reached: 'inventory',
    halted: symbolsExtraction.halted,
    run_id: RUN_ID,
    ...consumeGateStatus,
    ...payloadPointers,
    ...refreshFields(),
    failed_census_buckets: failedCensusBuckets,
    symbols_receipt: SYMBOLS_RECEIPT
      ? { halt: SYMBOLS_RECEIPT.halt || null, artifact_path: SYMBOLS_RECEIPT.artifact_path || null, total_files: SYMBOLS_RECEIPT.total_files, requested_files: SYMBOLS_RECEIPT.requested_files, unavailable_count: SYMBOLS_RECEIPT.unavailable_count, unsupported_count: SYMBOLS_RECEIPT.unsupported_count }
      : null,
    resume_hint: 'No agentic fallback exists for this stop. symbols-step-required: run the EM-side symbols step (--census-dir for the census-fallback path), read the receipt at the printed path and its chunk_table_path JSON array, write them as symbolsReceipt and chunkTable in a new leg input file, recompute argsSha256 and start a fresh native run via scriptPath and args {argsFile, argsSha256}. Any other label: resolve the named producer/coverage gap, then re-run the symbols step.',
  }
}

// In-JS regroup verifies per-system counts while dispatch prompts carry inventory paths.
const systemsGrouped = groupChunksBySystem(chunkTable)
const allSystemsWithFiles = systemsGrouped.map((s) => ({
  systemName: s.systemName,
  files: [...new Set(s.chunks.flatMap((c) => c.files))],
}))

// Refresh narrows analysis and synthesis to the selection's changed systems; bootstrap keeps
// every system. Each changed system carries its selector-written plan previews (paths only).
const systemsWithFiles = (MODE === 'refresh' && SELECTION)
  ? allSystemsWithFiles
    .filter((s) => CHANGED_BY_NAME.has(s.systemName))
    .map((s) => ({ ...s, plans: CHANGED_BY_NAME.get(s.systemName).plans || [] }))
  : allSystemsWithFiles

const invalidInventory = systemsWithFiles.filter((system) => {
  const inventory = ANALYST_INVENTORY[system.systemName]
  return !inventory || typeof inventory.rows_path !== 'string' || !inventory.rows_path
    || inventory.files !== system.files.length || inventory.inventoried + inventory.unsupported !== inventory.files
})
if (invalidInventory.length || (INPUT.analystInventory?.source_commit || null) !== (SYMBOLS_RECEIPT.source_commit || null)) {
  return {
    phase_reached: 'inventory',
    halted: 'analyst-inventory-required',
    run_id: RUN_ID,
    missing_or_mismatched_systems: invalidInventory.map((system) => system.systemName),
    ...consumeGateStatus,
    ...payloadPointers,
    ...selectionManifest(0),
    resume_hint: 'Run survey_inventory_step.py over the matching symbols receipt and write its result as analystInventory in a new immutable leg file before launching.',
  }
}

if (MODE === 'refresh' && SELECTION) {
  log(`selection: refresh scoped to ${systemsWithFiles.length} changed system(s); ${STABLE_SYSTEMS.length} stable page(s) are neither analysed, synthesised nor inlined`)
  for (const c of SELECTION.changed_systems) {
    const first = (c.reasons || [])[0]
    if (first) log(`selection: ${c.name} — ${first.kind} (${first.certainty}) ${first.path || ''}`)
  }
}

// A refreshed system with a page goes to one page agent; every other system is analysed and synthesised.
const pagedSystems = MODE === 'refresh'
  ? systemsWithFiles.filter((s) => CHANGED_BY_NAME.get(s.systemName).paged)
  : []
const unpagedSystems = systemsWithFiles.filter((s) => !pagedSystems.includes(s))

// Divergence between the selector and the consume-gate's file churn is logged, never a halt.
analysisAgentCalls = unpagedSystems.length
if (MODE === 'refresh' && SELECTION && churnResult && typeof churnResult === 'object') {
  const churned = new Set()
  for (const [key, value] of Object.entries(churnResult)) {
    if (key === 'excluded_by_prefilter' || key === 'deleted_at_head' || !Array.isArray(value)) continue
    for (const p of value) if (typeof p === 'string') churned.add(p)
  }
  for (const s of allSystemsWithFiles) {
    if (!STABLE_SYSTEMS.includes(s.systemName)) continue
    const hits = s.files.filter((f) => churned.has(f))
    if (hits.length > 0) {
      selectionChurnDivergence.push({ system: s.systemName, churned_paths: hits.length })
      log(`selection: divergence — ${s.systemName} is stable per the selector but ${hits.length} of its file(s) are churned per consumeGate.churn_result`)
    }
  }
}

const analysisResults = await phaseTwoAnalysis(unpagedSystems)
const failedAnalysisSystems = unpagedSystems
  .map((s) => s.systemName)
  .filter((name) => !analysisResults.some((r) => r.system_name === name))

if (analysisResults.length === 0 && unpagedSystems.length > 0) {
  return {
    phase_reached: 'analysis',
    halted: 'all-analysis-agents-failed',
    run_id: RUN_ID,
    ...consumeGateStatus,
    ...selectionManifest(0),
    ...payloadPointers,
    symbols_artifact_path: symbolsExtraction.symbolsArtifactPath,
    symbols_inventoried_count: symbolsExtraction.inventoriedCount,
    symbols_excluded_by_extension: symbolsExtraction.excludedByExtension,
    failed_analysis_systems: failedAnalysisSystems,
    resume_hint: 'Re-invoke this Workflow with resumeFromRunId set to run_id above; only failed analysis agent()s re-run.',
  }
}

if (failedAnalysisSystems.length > 0) {
  // Partial analysis failure: report and let the caller resume rather than synthesizing an
  // incomplete atlas. Wave-1 (census) and completed Wave-2 (the symbols extraction + the
  // analysis agents that DID succeed) all replay from the journal for free on resume — only the
  // failed analysis agent()s re-run (the shared Workflow-resume primitive's load-bearing property).
  return {
    phase_reached: 'analysis',
    halted: 'analysis-partial-failure',
    run_id: RUN_ID,
    ...consumeGateStatus,
    ...selectionManifest(0),
    ...payloadPointers,
    symbols_artifact_path: symbolsExtraction.symbolsArtifactPath,
    symbols_inventoried_count: symbolsExtraction.inventoriedCount,
    symbols_excluded_by_extension: symbolsExtraction.excludedByExtension,
    completed_analysis_systems: analysisResults.map((r) => r.system_name),
    failed_analysis_systems: failedAnalysisSystems,
    resume_hint: 'Re-invoke this Workflow with resumeFromRunId set to run_id above; only failed analysis agent()s re-run.',
  }
}

refreshAgentCalls = pagedSystems.length
pageResults = await phasePageRefresh(pagedSystems)
const failedRefreshSystems = pagedSystems
  .map((s) => s.systemName)
  .filter((name) => !pageResults.some((r) => r.system_name === name))
if (failedRefreshSystems.length > 0) {
  return {
    phase_reached: 'refresh',
    halted: 'page-refresh-failed',
    run_id: RUN_ID,
    ...consumeGateStatus,
    ...selectionManifest(0),
    ...payloadPointers,
    symbols_artifact_path: symbolsExtraction.symbolsArtifactPath,
    completed_analysis_systems: analysisResults.map((r) => r.system_name),
    failed_refresh_systems: failedRefreshSystems,
    resume_hint: 'Re-invoke this Workflow with resumeFromRunId set to run_id above; only the failed page agent()s re-run.',
  }
}

const synthesisResult = await phaseThreeSynthesis(analysisResults)
newPagesWritten = (synthesisResult?.shardResults || []).filter((r) => !EMPTY_ARTIFACTS(r)).map((r) => r.system_name)
const synthesisAgentCalls = analysisResults.length +
  (synthesisResult && synthesisResult.failedShards.length === 0 && synthesisResult.emptyShards.length === 0 ? 1 : 0)
const synthesisPointers = {
  ...consumeGateStatus,
  ...selectionManifest(synthesisAgentCalls),
  ...payloadPointers,
  symbols_artifact_path: symbolsExtraction.symbolsArtifactPath,
  symbols_inventoried_count: symbolsExtraction.inventoriedCount,
  symbols_excluded_by_extension: symbolsExtraction.excludedByExtension,
  completed_analysis_systems: analysisResults.map((r) => r.system_name),
}

const crossSystemWrites = synthesisResult?.crossSystem?.artifacts_written
const reportedIndexWrite = GENERATED_FILE_INDEX && Array.isArray(crossSystemWrites)
  && crossSystemWrites.some((path) => typeof path === 'string' && path.replaceAll('\\', '/').endsWith('docs/architecture/file-index.md'))
if (reportedIndexWrite) {
  return {
    phase_reached: 'synthesis',
    halted: 'generated-file-index-written-by-agent',
    run_id: RUN_ID,
    ...synthesisPointers,
    resume_hint: 'Compare the agent write with the tracked index, reconcile it with the repository generator, then recheck the atlas artifacts.',
  }
}

if (!synthesisResult || synthesisResult.failedShards.length > 0 || (synthesisResult.emptyShards.length === 0 && !synthesisResult.crossSystem)) {
  return {
    phase_reached: 'synthesis',
    halted: 'synthesis-agent-failed',
    run_id: RUN_ID,
    ...synthesisPointers,
    failed_synthesis_systems: synthesisResult ? synthesisResult.failedShards : analysisResults.map((r) => r.system_name),
    cross_system_ran: !!(synthesisResult && synthesisResult.crossSystem),
    resume_hint: 'Re-invoke this Workflow with resumeFromRunId set to run_id above; only the failed synthesis agent()s re-run.',
  }
}

// A synthesis agent that returns without naming a single artifact wrote nothing the EM can commit;
// reporting done:true over it would ship an empty atlas.
const emptySynthesis = [...synthesisResult.emptyShards, ...(synthesisResult.crossSystem && EMPTY_ARTIFACTS(synthesisResult.crossSystem) ? ['cross-system'] : [])]
if (emptySynthesis.length > 0) {
  return {
    phase_reached: 'synthesis',
    halted: 'synthesis-wrote-no-artifacts',
    run_id: RUN_ID,
    ...synthesisPointers,
    empty_synthesis_agents: emptySynthesis,
    resume_hint: 'Re-invoke this Workflow with resumeFromRunId set to run_id above; inspect the named synthesis agents before trusting a re-run.',
  }
}

const artifactsWritten = [
  ...synthesisResult.shardResults.flatMap((r) => r.artifacts_written),
  ...synthesisResult.crossSystem.artifacts_written,
]

return {
  done: true,
  run_id: RUN_ID,
  mode: MODE,
  scale_tier: SCALE_TIER,
  systems_count: analysisResults.length + pageResults.length,
  ...synthesisPointers,
  failed_census_buckets: failedCensusBuckets,
  analysis_results_path: ANALYSIS_RESULTS_PATH,
  failed_analysis_systems: failedAnalysisSystems,
  synthesis: {
    artifacts_written: artifactsWritten,
    one_sided_connections: [
      ...synthesisResult.shardResults.flatMap((r) => r.one_sided_connections || []),
      ...(synthesisResult.crossSystem.one_sided_connections || []),
    ],
    notes: synthesisResult.crossSystem.notes || null,
  },
}
