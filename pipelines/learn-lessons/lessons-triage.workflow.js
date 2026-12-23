/**
 * lessons-triage.workflow.js — the learn-lessons triage leg: over `lessons_mechanical.py prepare`
 * payloads, at most MAX_SYNTH_CALLS batches, each at most three single-turn no-tool calls (triage,
 * one re-ask for lessons left without a verdict, refute) under a hard token budget.
 *
 * The stop is pre-admission: a single admitted call whose real usage exceeds its projection can end
 * spend over budget_tokens by that overrun; the next admit() then refuses everything after it.
 * Every call passes the admit() gate first: spend plus the call's projected cost must fit
 * args.budget_tokens, else the call is not made and its rows are handed back `budget-exhausted`.
 * Spend is the call's reported usage input+output; a result without usage is charged twice its
 * projection and flagged unmeasured, never zero. The two mechanical legs (prepare, finalize) run
 * outside. The return carries only a path and counts: finalize reads the verdicts from the run
 * journal, measures the charge from the agent transcripts, and writes the file `results_path` names.
 *
 * Mirrors lessons_contract.BudgetLedger's stop and charge rules and TRIAGE_SCHEMA (the schema arrives
 * in args.prepared.synth).
 */

export const meta = {
  name: 'lessons-triage',
  description: '/learn-lessons triage: <=3 batches, at most three single-turn no-tool Sonnet calls each (triage, one re-ask, refute), under a hard token budget',
  phases: [
    { title: 'load', detail: 'no agent: args.prepared supplies the payloads, schema and packed triage cap; args.budget_tokens can explicitly override that cap' },
    { title: 'triage', detail: 'per payload in sequence: one triage call, then at most one re-ask for lessons without a verdict, each admitted only within budget_tokens' },
    { title: 'refute', detail: 'at most one call per triaged batch, same ledger; a refused refute hands the batch back budget-exhausted. finalize reads verdicts and measured tokens from the run journal' },
  ],
}

const INPUT = typeof args === 'string' ? JSON.parse(args) : args
const PREPARED = (INPUT && INPUT.prepared) || null

const MAX_SYNTH_CALLS = 3
const DEFAULT_BUDGET = 600000
const CHECKPOINT_PERCENTS = [25, 50, 75]
const TRIAGE_OUTPUT_TOKENS_PER_LESSON = 250
const REFUTE_OUTPUT_TOKENS_PER_LESSON = 120
// Verdict, target and evidence of one refute row not yet written.
const UNANSWERED_ROW_TOKENS = 100

const REFUTE_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['verdicts'],
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        additionalProperties: false,
        required: ['id', 'verdict', 'reason'],
        properties: {
          id: { type: 'string', minLength: 1 },
          verdict: { type: 'string', enum: ['upheld', 'overturned'] },
          reason: { type: 'string' },
        },
      },
    },
  },
}

// Pure: 4 bytes per token, rounded up; text is measured as UTF-8 bytes.
function estimateTokens(text) {
  const s = typeof text === 'string' ? text : JSON.stringify(text)
  let bytes = 0
  for (const ch of s) {
    const c = ch.codePointAt(0)
    bytes += c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4
  }
  return Math.ceil(bytes / 4)
}

// Pure: the measured input+output of a usage block, or null when either side is absent.
function measuredTotal(usage) {
  if (!usage || typeof usage !== 'object') return null
  const side = (snake, camel) => {
    const v = usage[snake] !== undefined ? usage[snake] : usage[camel]
    return typeof v === 'number' && Number.isFinite(v) && v >= 0 ? v : null
  }
  const input = side('input_tokens', 'inputTokens')
  const output = side('output_tokens', 'outputTokens')
  return input === null || output === null ? null : input + output
}

// Pure: splits an agent() return into its schema value and usage. The schemas forbid extra keys, so a
// `usage` key is never model data.
function unwrap(ret) {
  if (ret && typeof ret === 'object' && !Array.isArray(ret) && 'usage' in ret) {
    const { usage, result, ...rest } = ret
    return { usage, value: result !== undefined ? result : rest }
  }
  return { usage: null, value: ret }
}

// Hard token stop: admit() refuses a call whose projected cost would push measured spend past the budget.
class BudgetLedger {
  constructor(budgetTokens) {
    this.budget_tokens = budgetTokens
    this.spent = 0
    this.calls = 0
    this.unmeasured = 0
    this.checkpoints = []
    this.checkpoint_lines = []
    this.refused = []
    this.by_call = []
  }
  get remaining() { return Math.max(this.budget_tokens - this.spent, 0) }
  // `need` is what must still fit, when it is more than the call's own projection.
  admit(projected, label, need = projected) {
    const ok = this.spent + need <= this.budget_tokens
    if (!ok) this.refused.push({ label, projected, spent: this.spent })
    return ok
  }
  record(usage, projected, label) {
    let total = measuredTotal(usage)
    const measured = total !== null
    if (!measured) {
      total = 2 * projected
      this.unmeasured += 1
    }
    this.by_call.push({ label, projected, charged: total, measured })
    this.spent += total
    this.calls += 1
    if (this.budget_tokens > 0) {
      const pct = (100 * this.spent) / this.budget_tokens
      for (const mark of CHECKPOINT_PERCENTS) {
        if (pct >= mark && !this.checkpoints.includes(mark)) {
          this.checkpoints.push(mark)
          this.checkpoint_lines.push(`${mark}% checkpoint: ${this.spent}/${this.budget_tokens} tokens spent after ${this.calls} call(s)`)
        }
      }
    }
    return total
  }
  toDict() {
    return {
      budget_tokens: this.budget_tokens,
      spent: this.spent,
      remaining: this.remaining,
      calls: this.calls,
      unmeasured_calls: this.unmeasured,
      checkpoints: [...this.checkpoints],
      checkpoint_lines: [...this.checkpoint_lines],
      refused: [...this.refused],
      by_call: [...this.by_call],
    }
  }
}

// Pure: the lesson ids a payload carries, in order.
function payloadIds(payload) {
  const rows = payload && (Array.isArray(payload.lessons) ? payload.lessons : Array.isArray(payload.rows) ? payload.rows : null)
  if (rows) return rows.map((r) => (r && typeof r === 'object' ? r.id : r)).filter((id) => typeof id === 'string' && id)
  return Array.isArray(payload && payload.ids) ? payload.ids.filter((id) => typeof id === 'string' && id) : []
}

function triageBriefFor(payload) {
  return `You are the single-turn triage step of /learn-lessons. You have no tools: do not read, ` +
    `search or run anything. Everything you may use is in the payload below; any path in it is a ` +
    `citation, never something to open.

Return the schema object: exactly one verdicts[] entry per lesson id in the payload, id copied ` +
    `exactly, verdict one of the schema's enum, target the wiki page or file the verdict acts on ('' ` +
    `when none), evidence at most 12 words citing the payload, tests the test names a code-edit verdict ` +
    `needs ([] otherwise). A wiki-append or dedupe target must be copied exactly from that lesson's ` +
    `homes[], the only pages that exist for it; when no home fits, the verdict is wiki-new with the page to ` +
    `create as target. A lesson's prior_art lines quote rules that already exist: when one states the lesson's ` +
    `rule, the verdict is discard with target '' and that line's path in evidence. ` +
    `A lesson you cannot judge from the payload is left out of verdicts, never guessed.

Payload:
${JSON.stringify(payload)}
`
}

const ID_HASH_SUFFIX = /-[0-9a-f]{12}$/

// Pure: places model rows on the allowed ids. An exact id wins; else a 12-hex suffix carried by exactly
// one allowed id is a repair. One lesson takes one row: a lone exact row beats repairs, otherwise two or
// more claims get none; `strict` (refute) gives none to any lesson claimed twice. A lesson with no row
// that a rejected ambiguous or duplicate row could have meant is contested, else missing.
// lessons_mechanical.py applies the same rule.
function resolveRows(rows, ids, strict = false) {
  const allowed = new Set(ids)
  const claims = new Map()
  const rejected = []
  const meant = new Set()
  for (const row of Array.isArray(rows) ? rows : []) {
    if (!row || typeof row !== 'object' || typeof row.id !== 'string') continue
    let id = allowed.has(row.id) ? row.id : null
    if (id === null) {
      const suffix = ID_HASH_SUFFIX.exec(row.id)
      const hits = suffix ? ids.filter((i) => i.endsWith(suffix[0])) : []
      if (hits.length !== 1) {
        rejected.push({ id: row.id, reason: hits.length ? 'ambiguous-id' : 'not-in-manifest' })
        for (const hit of hits) meant.add(hit)
        continue
      }
      id = hits[0]
    }
    if (!claims.has(id)) claims.set(id, [])
    claims.get(id).push(row)
  }
  const kept = []
  const repairs = []
  for (const [id, claimed] of claims) {
    const exact = claimed.filter((r) => r.id === id)
    const winner = claimed.length === 1 ? claimed[0] : !strict && exact.length === 1 ? exact[0] : null
    for (const r of claimed) if (r !== winner) rejected.push({ id: r.id, reason: 'duplicate-id' })
    if (winner === null) {
      meant.add(id)
      continue
    }
    if (winner.id !== id) repairs.push({ returned: winner.id, id })
    kept.push({ ...winner, id })
  }
  const placed = new Set(kept.map((r) => r.id))
  const open = ids.filter((id) => !placed.has(id))
  return { rows: kept, repairs, rejected, contested: open.filter((id) => meant.has(id)), missing: open.filter((id) => !meant.has(id)) }
}

// Verdicts the check skips: finalize proves their target on disk (a wiki-append target must be one of
// the lesson's homes[] and index-reachable; a wiki-new page must not pre-exist, and a sibling wiki-new
// naming the same new page appends to it), so a model check adds cost, not safety.
const UNCHECKED_VERDICTS = ['wiki-new', 'wiki-append']
const REFUTE_EXCERPT_CHARS = 300

// Pure: the slim rows the check judges -- the lesson's title, a body excerpt and homes beside its verdict;
// never the full payload a second time.
function refuteRowsFor(payload, verdicts) {
  const rows = payload && Array.isArray(payload.lessons) ? payload.lessons : []
  const byId = new Map(rows.filter((r) => r && typeof r === 'object').map((r) => [r.id, r]))
  return verdicts.map((v) => {
    const l = byId.get(v.id) || {}
    return {
      id: v.id, title: l.title || '', excerpt: String(l.body || '').slice(0, REFUTE_EXCERPT_CHARS),
      homes: l.homes || [], prior_art: l.prior_art || [], verdict: v.verdict, target: v.target || '', evidence: v.evidence || '',
    }
  })
}

function refuteBriefFor(payload, verdicts) {
  return `You are the single-turn refute step of /learn-lessons, the adversarial check on a triage. ` +
    `You have no tools: do not read, search or run anything. For each row below, try to refute its ` +
    `verdict from the lesson's title and excerpt: a verdict the lesson does not support, a target that is ` +
    `neither named by the lesson nor in its homes[], or a close the evidence does not justify is 'overturned'; otherwise 'upheld'. A discard is justified when a ` +
    `prior_art line of the row states the lesson's rule, and not when that line only shares its topic.

Return the schema object: exactly one verdicts[] entry {id, verdict, reason} per row, id ` +
    `copied exactly, reason at most 12 words.

Rows:
${JSON.stringify(refuteRowsFor(payload, verdicts))}
`
}

function haltOf(halted, detail) {
  return { phase_reached: 'load', halted, detail }
}

const hasExplicitBudget = INPUT && INPUT.budget_tokens !== undefined
const rawBudget = hasExplicitBudget ? INPUT.budget_tokens : PREPARED && PREPARED.budget_tokens
const BUDGET = rawBudget === undefined || rawBudget === null ? DEFAULT_BUDGET : rawBudget

if (!PREPARED || typeof PREPARED !== 'object' || Array.isArray(PREPARED)) {
  return haltOf('prepared-missing', 'lessons-triage: args.prepared must be the parsed prepared.json object')
}
if (typeof BUDGET !== 'number' || !Number.isFinite(BUDGET) || BUDGET < 0) {
  return haltOf('invalid-budget', `lessons-triage: budget_tokens must be a non-negative number, got ${JSON.stringify(BUDGET)}`)
}
phase('load')
const SYNTH = PREPARED.synth
if (!SYNTH || !Array.isArray(SYNTH.payloads) || !SYNTH.schema) {
  return haltOf('synth-payloads-missing', 'lessons-triage: args.prepared.synth needs payloads[] and schema')
}

const ledger = new BudgetLedger(Math.floor(BUDGET))
const defaultSliceBudget = !hasExplicitBudget && Number.isInteger(PREPARED.slice_budget_tokens)
  && PREPARED.slice_budget_tokens >= BUDGET && PREPARED.slice_budget_tokens <= DEFAULT_BUDGET
  ? PREPARED.slice_budget_tokens : null
const PAYLOADS = SYNTH.payloads.slice(0, MAX_SYNTH_CALLS)
const handedBack = {}
const batches = []
const counts = { lessons: 0, answered: 0, repaired: 0, rejected: 0, reasked: 0, unanswered: 0 }
const handBack = (n, reason) => { if (n) handedBack[reason] = (handedBack[reason] || 0) + n }
const tally = (resolved) => {
  counts.repaired += resolved.repairs.length
  counts.rejected += resolved.rejected.length
}
const triageProjection = (brief, n) => estimateTokens(brief) + TRIAGE_OUTPUT_TOKENS_PER_LESSON * n
const refuteProjection = (brief, n) => estimateTokens(brief) + REFUTE_OUTPUT_TOKENS_PER_LESSON * n
const usable = (value) => Boolean(value && Array.isArray(value.verdicts))

for (const overflow of SYNTH.payloads.slice(MAX_SYNTH_CALLS)) {
  counts.lessons += payloadIds(overflow).length
  handBack(payloadIds(overflow).length, 'deferred-over-cap')
}

let exhausted = false
for (let i = 0; i < PAYLOADS.length; i++) {
  const payload = PAYLOADS[i]
  const ids = payloadIds(payload)
  const batchId = (payload && payload.batch_id) || `batch-${String(i + 1).padStart(2, '0')}`
  const close = (status) => {
    batches.push({ batch_id: batchId, status })
    if (status !== 'refuted') handBack(ids.length, status)
  }
  counts.lessons += ids.length
  if (exhausted) {
    close('budget-exhausted')
    continue
  }

  phase('triage')
  const triageLabel = `triage-${i + 1}`
  const triageBrief = triageBriefFor(payload)
  const triageProjected = triageProjection(triageBrief, ids.length)
  if (!ledger.admit(triageProjected, triageLabel)) {
    exhausted = true
    log(`${triageLabel}: refused, projected ${triageProjected} tokens would pass budget ${ledger.budget_tokens} (spent ${ledger.spent})`)
    close('budget-exhausted')
    continue
  }
  const triageRet = await agent(triageBrief, {
    schema: SYNTH.schema, agentType: 'coordinator:distill-synth', phase: 'triage', label: triageLabel,
  })
  const triage = unwrap(triageRet)
  ledger.record(triage.usage, triageProjected, triageLabel)
  if (!usable(triage.value)) {
    close('triage-failed')
    continue
  }
  const first = resolveRows(triage.value.verdicts, ids)
  tally(first)
  const rows = [...first.rows]

  if (first.missing.length > 0) {
    const reaskLabel = `reask-${i + 1}`
    const lessonRows = Array.isArray(payload.lessons) ? payload.lessons : []
    const reaskBrief = triageBriefFor({ ...payload, lessons: lessonRows.filter((l) => l && first.missing.includes(l.id)) })
      + 'These lessons came back from an earlier call without a usable verdict.\n'
    const reaskProjected = triageProjection(reaskBrief, first.missing.length)
    // Every call may be charged twice its projection; the reserve keeps this batch its refute and
    // each later batch its triage.
    const inHand = [...rows.filter((v) => !UNCHECKED_VERDICTS.includes(v.verdict)), ...first.missing.map((id) => ({ id, verdict: '' }))]
    const refuteReserve = refuteProjection(refuteBriefFor(payload, inHand), inHand.length)
      + UNANSWERED_ROW_TOKENS * first.missing.length
    const laterReserve = PAYLOADS.slice(i + 1)
      .reduce((n, p) => n + 2 * triageProjection(triageBriefFor(p), payloadIds(p).length), 0)
    if (ledger.admit(reaskProjected, reaskLabel, 2 * reaskProjected + refuteReserve + laterReserve)) {
      counts.reasked += first.missing.length
      const reaskRet = await agent(reaskBrief, {
        schema: SYNTH.schema, agentType: 'coordinator:distill-synth', phase: 'triage', label: reaskLabel,
      })
      const reask = unwrap(reaskRet)
      ledger.record(reask.usage, reaskProjected, reaskLabel)
      if (usable(reask.value)) {
        const second = resolveRows(reask.value.verdicts, first.missing)
        tally(second)
        rows.push(...second.rows)
      }
    } else {
      log(`${reaskLabel}: refused, projected ${reaskProjected} tokens does not fit beside the reserved calls in budget ${ledger.budget_tokens} (spent ${ledger.spent})`)
    }
  }
  counts.answered += rows.length

  phase('refute')
  const checked = rows.filter((v) => !UNCHECKED_VERDICTS.includes(v.verdict))
  if (checked.length === 0) {
    close('refuted')
    continue
  }
  const refuteLabel = `refute-${i + 1}`
  const refuteBrief = refuteBriefFor(payload, checked)
  const refuteProjected = refuteProjection(refuteBrief, checked.length)
  if (!ledger.admit(refuteProjected, refuteLabel)) {
    exhausted = true
    log(`${refuteLabel}: refused, projected ${refuteProjected} tokens would pass budget ${ledger.budget_tokens} (spent ${ledger.spent})`)
    close('budget-exhausted')
    continue
  }
  const refuteRet = await agent(refuteBrief, {
    schema: REFUTE_SCHEMA, agentType: 'coordinator:distill-synth', phase: 'refute', label: refuteLabel,
  })
  const refute = unwrap(refuteRet)
  ledger.record(refute.usage, refuteProjected, refuteLabel)
  if (!usable(refute.value)) {
    close('refute-failed')
    continue
  }
  tally(resolveRows(refute.value.verdicts, ids, true))
  close('refuted')
}

counts.unanswered = counts.lessons - counts.answered
for (const line of ledger.checkpoint_lines) log(line)
for (const d of Array.isArray(PREPARED.deferred) ? PREPARED.deferred : []) {
  const id = d && typeof d === 'object' ? d.id : d
  if (typeof id === 'string' && id) handBack(1, 'deferred')
}

return {
  phase_reached: 'triage-complete',
  run_id: PREPARED.runId || (INPUT && INPUT.runId) || null,
  results_path: PREPARED.run_dir ? `${PREPARED.run_dir}/synth-results.json` : null,
  counts,
  batches,
  handed_back: handedBack,
  calls: ledger.calls,
  budget_ledger: { ...ledger.toDict(), ...(defaultSliceBudget === null ? {} : { slice_budget_tokens: defaultSliceBudget }) },
}
