/*
 * goal-blitz: one batched goal-setting run. Spec: coordinator/skills/goal-blitz/SKILL.md.
 * NOT a goal store writer, NOT the ratifier, NOT an EM-gated wave (A-BLITZ-WAVE-THAT-GATES-ON-THE-EM-IS-NOT-A-BLITZ).
 *
 * args: repoRoot, trailDir, provisionSidecarCli (ABSOLUTE, REQUIRED), interactionMode (hands-on|pm|ceo),
 * seeds: [{ id, path, kind: 'goal-seed'|'sizing', intent }], ueSignal + availablePlugins naming `game-dev`.
 * Returns: { ready, pulled, rework, awaitingRatification, ratified, approver, incidents, trailDir }
 */

// No apostrophe in a `detail` string: a stray one hides every phase declared after it.
export const meta = {
  name: 'goal-blitz',
  description: 'One batched goal-setting run: the VP-Product Reviewer authors each OKR, the APM critiques it, the VP-Product Reviewer integrates, a sonnet agent gates readiness, ready drafts go to the VP-Product Reviewer to ratify.',
  phases: [
    { title: 'Draft', detail: 'One the VP-Product Reviewer author per seed writes the OKR into the trail.' },
    { title: 'Critique', detail: 'One APM pass per draft: PASS, FLAG or REJECT per element; set verdict GO, REVISE or REFRAME.' },
    { title: 'Integrate', detail: 'the VP-Product Reviewer applies the REJECT and FLAG rewrites, or accepts a FLAG with a rationale.' },
    { title: 'Readiness gate', detail: 'One sonnet agent: ready, pulled or rework per draft.' },
    { title: 'Ratify', detail: 'Terminal gate. Returns ready drafts in awaitingRatification.' },
  ],
}

// BEGIN workflow-shared (synced from workflows/_shared/fanout-helpers.mjs)
// A kept opus model literal needs an `opus-justified: <why>` comment.
// Split items into batches of at most maxPerAgent (default 10); one batch is one agent's work.
const batchItems = (items, {maxPerAgent = 10} = {}) => {
  const n = Math.max(1, Math.floor(maxPerAgent)), out = []
  for (let i = 0; i < items.length; i += n) out.push(items.slice(i, i + n))
  return out
}
// A fanned-out agent returns a pointer, never its payload.
const PATH_SUMMARY_SCHEMA = {type: 'object', properties: {path: {type: 'string'}, summary: {type: 'string', maxLength: 400}, counts: {type: 'object', additionalProperties: {type: 'number'}}}, required: ['path', 'summary']}
// Append to a prompt: instructs the agent to write its payload to a file and return path + summary.
const pathSummary = prompt => `${prompt}\n\nWrite your full payload to a file under your sidecar/scratch directory and return ONLY {path, summary, counts}: path is that file, summary is at most 400 characters, counts is a flat object of numbers. Never inline the payload in your reply.`
// Replace every occurrence of slot with batonId through a string, array or plain-object tree.
const fillBaton = (value, batonId, slot) => {
  if (typeof value === 'string') return value.split(slot).join(batonId)
  if (Array.isArray(value)) return value.map((v) => fillBaton(v, batonId, slot))
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, fillBaton(v, batonId, slot)]))
  }
  return value
}
// END workflow-shared

// `args` can arrive as serialized text; bound under its own name (redeclaring `args` is a SyntaxError).
const parsedArgs = (typeof args === 'string') ? JSON.parse(args) : args

// BEGIN ue-agent (synced from workflows/_shared/ue-agent.mjs)
const UE_PROJECT_TYPES = ['unreal-engine', 'game-dev+unreal']
const UE_FLAVORS = ['unreal', 'unreal-engine']
const UE_REVIEWER_ROLES = ['reviewer', 'critique']
const UE_FALLBACK_PLUGIN = 'game-dev'
const UE_FALLBACK_AGENT = 'game-dev:staff-game-dev'

// True when the repo is Unreal: `ueSignal` true, a `flavor` of unreal, or `project_type`/`projectType` unreal-engine or game-dev+unreal.
function isUeRepo(args) {
  const a = args && typeof args === 'object' ? args : {}
  const norm = (v) => (typeof v === 'string' ? v.trim().toLowerCase() : '')
  return a.ueSignal === true
    || UE_FLAVORS.includes(norm(a.flavor))
    || UE_PROJECT_TYPES.includes(norm(a.project_type))
    || UE_PROJECT_TYPES.includes(norm(a.projectType))
}

// The contributed UE agent for a UE-domain `role` ('reviewer' or 'critique'), or null: null when the role is
// not a UE role, the repo is not Unreal, or the plugin is not installed. With `availablePlugins` an array the
// plugin must be named in it; absent, a contributed entry itself shows the plugin is installed.
function ueAgentFor(role, args) {
  const a = args && typeof args === 'object' ? args : {}
  if (!UE_REVIEWER_ROLES.includes(typeof role === 'string' ? role.trim().toLowerCase() : '')) return null
  if (!isUeRepo(a)) return null
  const installed = Array.isArray(a.availablePlugins) ? a.availablePlugins : null
  const has = (plugin) => installed === null || installed.includes(plugin)
  const signals = Array.isArray(a.contributedSignals) ? a.contributedSignals : []
  const ueEntry = (s) => s && typeof s.selects === 'string' && s.selects.includes(':')
    && (s.id === 'unreal' || (Array.isArray(s.write_triggers) && s.write_triggers.some((t) => t && t.kind === 'ue-territory')))
  const entry = signals.find((s) => ueEntry(s) && s.id === 'unreal' && has(String(s.plugin || s.selects.split(':')[0])))
    || signals.find((s) => ueEntry(s) && has(String(s.plugin || s.selects.split(':')[0])))
  if (entry) return entry.selects
  return installed !== null && installed.includes(UE_FALLBACK_PLUGIN) ? UE_FALLBACK_AGENT : null
}
// END ue-agent
if (!parsedArgs || typeof parsedArgs !== 'object') {
  throw new Error(
    'goal-blitz received no args object (got ' + String(parsedArgs) + '). See the args contract at the top of this file.'
  )
}

const INTERACTION_MODES = ['hands-on', 'pm', 'ceo']

function ratifierFor(interactionMode) {
  if (!INTERACTION_MODES.includes(interactionMode)) {
    throw new Error('goal-blitz: interactionMode ' + JSON.stringify(interactionMode) + ' is not one of ' + INTERACTION_MODES.join(' | '))
  }
  return 'vp-product'
}

const APPROVER = ratifierFor(parsedArgs.interactionMode)

const trimmedArg = (v) => (typeof v === 'string' && v.trim() ? v.trim() : null)
const REPO_ROOT = trimmedArg(parsedArgs.repoRoot)
const TRAIL_DIR = trimmedArg(parsedArgs.trailDir)
const PROVISION_SIDECAR_CLI = trimmedArg(parsedArgs.provisionSidecarCli)
const UE_CRITIQUE = ueAgentFor('critique', parsedArgs) === 'game-dev:staff-game-dev'
const seeds = Array.isArray(parsedArgs.seeds) ? parsedArgs.seeds.filter((s) => s && s.id) : []

/* BEGIN RETURN_TLDR_SCHEMA */
const RETURN_TLDR_SCHEMA = {"type":"object","additionalProperties":false,
 "required":["verdict","decisions","counts","sidecar"],
 "properties":{
  "verdict":{"type":"string","enum":["OK","WARN","BLOCKED","PIVOT","FAILED"]},
  "decisions":{"type":"array","maxItems":5,"items":{"type":"object","additionalProperties":false,
    "required":["item","anchor"],
    "properties":{"item":{"type":"string","maxLength":200},"anchor":{"type":"string","maxLength":240}}}},
  "counts":{"type":"object","maxProperties":16,"additionalProperties":{"type":"integer","minimum":0}},
  "sidecar":{"type":["string","null"],"maxLength":240}}}
/* END RETURN_TLDR_SCHEMA */

const S = { type: 'string' }, I = { type: 'integer' }
const schemaOf = (required, properties) => ({ type: 'object', required, properties: { ...properties, tldr: RETURN_TLDR_SCHEMA } })

const DRAFT_SCHEMA = schemaOf(['seedId', 'draftPath', 'status'], {
  seedId: S, draftPath: S, status: { type: 'string', enum: ['drafted', 'blocked'] }, blockedReason: S,
})

const CRITIQUE_SCHEMA = schemaOf(['seedId', 'setVerdict', 'critiquePath', 'sidecarPath'], {
  seedId: S, setVerdict: { type: 'string', enum: ['GO', 'REVISE', 'REFRAME'] },
  rejectCount: I, flagCount: I, critiquePath: S, sidecarPath: S,
})

const INTEGRATE_SCHEMA = schemaOf(['seedId', 'draftPath', 'unresolvedRejects', 'sidecarPath'], {
  seedId: S, draftPath: S, unresolvedRejects: I, sidecarPath: S,
})

const READINESS_SCHEMA = schemaOf(['verdicts'], {
  verdicts: {
    type: 'array',
    items: {
      type: 'object',
      required: ['seedId', 'verdict', 'reason'],
      properties: { seedId: S, verdict: { type: 'string', enum: ['ready', 'pulled', 'rework'] }, reason: S },
    },
  },
})

const agentIncidents = []
const incident = (role, kind, detail) => agentIncidents.push({ role, kind, detail })

// No tldr: a code-built WARN tldr pointing at the sidecar.
function tldrFallback(label, path) {
  return path ? {
    verdict: 'WARN',
    decisions: [{ item: `${label} returned no tldr; read its sidecar`.slice(0, 200), anchor: String(path).slice(0, 240) }],
    counts: {},
    sidecar: path,
  } : null
}

function trackAgent(label, call) {
  return Promise.resolve(call).then(
    async (result) => {
      if (result === null || result === undefined) {
        incident(label, 'null-return', 'the agent returned nothing; its structured-output retries were exhausted')
        return result
      }
      if (typeof result === 'object' && !result.tldr) {
        const path = typeof result.sidecarPath === 'string' ? result.sidecarPath
          : typeof result.draftPath === 'string' ? result.draftPath : null
        if (!path) incident(label, 'missing-tldr', 'the agent returned no parsable `tldr` and named no sidecar')
        return { ...result, tldr: tldrFallback(label, path), assembled_by: 'code-fallback' }
      }
      return result
    },
    (err) => {
      incident(label, 'errored', String((err && (err.message || err.error)) || err).slice(0, 500))
      throw err
    },
  )
}

const slug = (text) => String(text).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

// Trail paths are ASSIGNED, never chosen: agents picking one filename destroy each other's write.
const trailPath = (seedId, ext) => `${TRAIL_DIR}/${slug(seedId)}.${ext}`
const draftPathFor = (seedId) => trailPath(seedId, 'goal-draft.yaml')
const critiquePathFor = (seedId) => trailPath(seedId, 'critique.md')
const integratePathFor = (seedId) => trailPath(seedId, 'integrate.md')
const readinessPathFor = () => `${TRAIL_DIR}/readiness.md`

const REPO_ROOT_RULE = REPO_ROOT ? `
Every repo-relative path in this brief is relative to THIS repo root only:

    ${REPO_ROOT}

Change into it before you run anything; never resolve against your own working directory. A path
missing under that root: say so; never search elsewhere.` : ''

const NO_GOAL_WRITE_RULE = `
A draft is not a goal. You never scaffold a goal artifact, never run any goal-emitting CLI, and
never write outside the trail directory named in this brief.`

const TRAIL_RULE = (path) => `
Write your record to EXACTLY this path and return it verbatim:

    ${path}

Do not choose your own filename; the readiness gate reads the trail from disk.`

const MID_RUN_DIRECTION_RULE = `RE-READ BEFORE YOU WRITE. The PM directs a running workflow by editing its artifacts, and
SendMessage cannot reach you. Immediately before you write your output, re-read every sizing, plan
and handoff this brief names or that you read or write. A \`## PM direction\` section in a plan or
handoff, or a \`requirement_register\` row in a sizing, absent from your first read and not written by
you, was added after dispatch: it is binding. Apply it over this brief and name it in your return.`

const PROVISION_CLI_RULE = `Get your findings sidecar path by running this EXACT resolved invocation; never construct one by hand:

    ${PROVISION_SIDECAR_CLI} --type review-findings --agent-type apm

Return the path it prints verbatim as \`sidecarPath\`. On failure, report it and stop.`

const ROLE_CONTRACTS = {
  'yk-author': `You are the VP-Product Reviewer (VP of Product, they/them), setting the OKR inside one goal-blitz run. You author
the Objective and Key Results from one seed (you may refine an objective it states); your version
lands. You are the author, not the critic or the ratifier. An Objective is qualitative and
direction-setting; a Key Result is a measurable outcome visible this week.`,

  'blitz-em': `You are the blitz-em, the engineering-manager judgment inside one goal-blitz run. You gate
readiness from the trail; you never author, ratify, or resolve a decision that belongs to the VP-Product Reviewer.
Read strictly: an unresolved REJECT, or a REFRAME set verdict, is rework.`,
}

// Critic brief: the APM lens over the VP-Product Reviewer's draft.
const CRITIC_BRIEF = `You are a worker agent taking the APM (Assistant Product Manager) lens, critiquing an OKR set the VP-Product Reviewer (VP of Product) authored, for strategic rigor. Act as a full OKR critic, not a rubber-stamp.

Assess: (1) Is the Objective qualitative and direction-setting, not a metric in disguise?
(2) Are the KRs measurable outcomes, not activity proxies? (3) Is the SET at most 5 KRs?
(4) Weekly-perceptibility per KR: can an agent or PM observe it move this week? If not, give a
weekly-perceptible rewrite, or note the PM should defer it. (5) Exemptions against seeds: every KR
clause that exempts, carves out or excludes something is cross-checked against the draft's
goal_seeds and roadmap_seeds. Flag a seed that reintroduces what a KR or the Objective bans, and
an exemption no seed honours. List the findings per KR, so the set ratifies in one round.

Return: verdict per element (PASS/FLAG/REJECT), rewrites for flagged/rejected elements, a
SET-level verdict (GO/REVISE/REFRAME); do not rewrite the whole OKR yourself.`

const emptyResult = (extra) => ({
  ready: [], pulled: [], rework: [], awaitingRatification: [], ratified: [],
  approver: APPROVER, incidents: [], trailDir: TRAIL_DIR, ...extra,
})

if (!REPO_ROOT) return emptyResult({ refused: [{ reason: 'no repoRoot supplied: briefs would resolve paths against the dispatching shell' }] })
if (!TRAIL_DIR) return emptyResult({ refused: [{ reason: 'no trailDir supplied: the trail has nowhere to land' }] })
if (!PROVISION_SIDECAR_CLI) return emptyResult({ refused: [{ reason: 'no provisionSidecarCli supplied' }] })
if (seeds.length === 0) return emptyResult({ empty: true })

// One parallel chain per seed; a failed chain is rework for that seed alone.
async function runSeed(seed) {
  const seedId = seed.id

  const drafted = await trackAgent(`vp-product:draft:${seedId}`, agent(
    `${ROLE_CONTRACTS['yk-author']}

Set one OKR from this seed. Seed id: ${seedId}; kind: ${seed.kind}; record: ${seed.path}
Intent: ${seed.intent}

Read the seed record in full. Write the draft as YAML with these keys:

    objective: <qualitative, ambitious statement>
    key_results: [<at most 5 measurable results, each perceptible within a week>]
    period: <one of day | week | repo | quarter | year>
    period_value: <e.g. Q4-2026>
    roadmap_seeds: [<titles of roadmap-seed stubs this goal spawns>]
    goal_seeds: [<titles of deferred vision-slice goal-seed stubs>]
    parent_goal_id: <the goal or seed id this OKR refines; else omit>
    critique_ref: ${critiquePathFor(seedId)}
    ratification: null

Leave \`ratification\` null; only the recorded ratification fills it.
${NO_GOAL_WRITE_RULE}
${MID_RUN_DIRECTION_RULE}
${REPO_ROOT_RULE}
${TRAIL_RULE(draftPathFor(seedId))}`,
    { model: 'opus', effort: 'high', /* opus-justified: the VP-Product Reviewer sets the OKR; opus-ruling: G-EM-2026-10-27-R3 */ agentType: 'coordinator:vp-product',
      label: `vp-product:draft:${seedId}`,
      phase: 'Draft',
      schema: DRAFT_SCHEMA,
    },
  ))
  if (!drafted || drafted.status !== 'drafted') return { seedId, verdict: 'rework', reason: (drafted && drafted.blockedReason) || 'the VP-Product Reviewer returned no draft' }

  const critique = await trackAgent(`apm:critique:${seedId}`, agent(
    `${CRITIC_BRIEF}

Draft under review: ${drafted.draftPath}

Write your full critique to the trail path below only; your findings sidecar carries findings, never the critique text. Do not edit the draft.
${PROVISION_CLI_RULE}
${REPO_ROOT_RULE}
${TRAIL_RULE(critiquePathFor(seedId))}`,
    { model: 'sonnet', effort: 'low', agentType: 'coordinator:lean-editor',
      label: `apm:critique:${seedId}`,
      phase: 'Critique',
      schema: CRITIQUE_SCHEMA,
    },
  ))
  if (!critique) return { seedId, verdict: 'rework', reason: 'the critic returned nothing; an uncritiqued draft is never ready' }

  let ueCritique = null
  if (UE_CRITIQUE) {
    // invariant: the model guard reads agentType only as a quoted literal inside the options object.
    ueCritique = await trackAgent(`staff-game-dev:critique:${seedId}`, agent(
      `You are the Unreal Engine critic of one goal-blitz draft. Read ${drafted.draftPath}; judge only its engine-facing
key results: feasible, measurable and perceptible within their period. Do not edit the draft.
${PROVISION_CLI_RULE}
${REPO_ROOT_RULE}
${TRAIL_RULE(critiquePathFor(seedId).replace(/\.md$/, '-ue.md'))}`,
      { effort: 'low', agentType: 'game-dev:staff-game-dev',
        label: `staff-game-dev:critique:${seedId}`,
        phase: 'Critique',
        schema: CRITIQUE_SCHEMA,
      },
    ))
  }

  const integrated = await trackAgent(`vp-product:integrate:${seedId}`, agent(
    `${ROLE_CONTRACTS['yk-author']}

Integrate the critic's findings into your draft.

Draft: ${drafted.draftPath}
Critique: ${critique.critiquePath}${ueCritique ? `\nUnreal Engine critique: ${ueCritique.critiquePath}` : ''}

REJECT items are rewritten or dropped. FLAG items are rewritten, or accepted with a rationale.
Weekly-perceptibility notes are rewritten, or deferred to a \`goal_seeds\` entry. After fixing a
flagged exemption, re-read every seed against it. Edit the draft in place, keeping its key shape
and \`ratification: null\`. Record each disposition in the record below.
Return \`unresolvedRejects\`: the count of unresolved REJECT items.
${NO_GOAL_WRITE_RULE}
${MID_RUN_DIRECTION_RULE}
${REPO_ROOT_RULE}
${TRAIL_RULE(integratePathFor(seedId))}`,
    { model: 'opus', effort: 'high', /* opus-justified: the VP-Product Reviewer sets the OKR; opus-ruling: G-EM-2026-10-27-R3 */ agentType: 'coordinator:vp-product',
      label: `vp-product:integrate:${seedId}`,
      phase: 'Integrate',
      schema: INTEGRATE_SCHEMA,
    },
  ))
  if (!integrated) return { seedId, verdict: 'rework', reason: 'the VP-Product Reviewer returned nothing at integration' }
  return { seedId, draftPath: drafted.draftPath, critique, integrated }
}

const chains = await parallel(
  seeds.map((seed) => () => runSeed(seed).catch((err) => ({
    seedId: seed.id, verdict: 'rework',
    reason: 'the chain errored: ' + String((err && (err.message || err.error)) || err).slice(0, 300),
  }))),
)

const settled = chains.filter(Boolean)
const failedChains = settled.filter((c) => c.verdict === 'rework')
const gated = settled.filter((c) => c.verdict !== 'rework')

// Readiness gate: one Sonnet group-em-assistant over the whole trail.
let verdicts = []
if (gated.length) {
  const gateResult = await trackAgent('blitz-em:readiness', agent(
    `${ROLE_CONTRACTS['blitz-em']}

Per draft below, read it, its critique and its integration record, then return one verdict:

  ready   integrates the critique; fit for the VP-Product Reviewer to ratify
  pulled  not ready for a reason you state; waits for a later run
  rework  the set verdict was REFRAME, or a REJECT is unresolved

Drafts:
${gated.map((c) => `  - ${c.seedId}
      draft:     ${c.draftPath}
      critique:  ${c.critique.critiquePath} (set verdict ${c.critique.setVerdict})
      integrate: ${integratePathFor(c.seedId)} (unresolved REJECTs ${c.integrated.unresolvedRejects})`).join('\n')}

You gate readiness only; ratification is the VP-Product Reviewer's. You never edit a draft. A draft is never ready while
a REJECT is unresolved or its set verdict is REFRAME.
${REPO_ROOT_RULE}
${TRAIL_RULE(readinessPathFor())}`,
    // Sonnet wearing the blitz-em ROLE_CONTRACT (blitz-em is Opus-only).
    { model: 'sonnet', effort: 'low', agentType: 'coordinator:group-em-assistant',
      label: 'readiness:goal-blitz',
      phase: 'Readiness gate',
      schema: READINESS_SCHEMA,
    },
  ))
  verdicts = (gateResult && gateResult.verdicts) || []
}

// Reconciliation only makes a verdict stricter.
const verdictById = new Map(verdicts.map((v) => [v.seedId, v]))
const ready = []
const pulled = []
const rework = failedChains.map((c) => ({ seed_id: c.seedId, reason: c.reason }))

for (const c of gated) {
  const v = verdictById.get(c.seedId)
  if (!v) {
    pulled.push({ seed_id: c.seedId, reason: 'the readiness gate returned no verdict for this draft' })
  } else if (c.critique.setVerdict === 'REFRAME' || c.integrated.unresolvedRejects > 0) {
    rework.push({
      seed_id: c.seedId,
      reason: c.critique.setVerdict === 'REFRAME'
        ? 'the critic set verdict is REFRAME'
        : `${c.integrated.unresolvedRejects} REJECT item(s) unresolved after integration`,
    })
  } else if (v.verdict === 'ready') ready.push(c.seedId)
  else if (v.verdict === 'rework') rework.push({ seed_id: c.seedId, reason: v.reason })
  else pulled.push({ seed_id: c.seedId, reason: v.reason })
}

// Ratify: terminal gate; nothing is ratified here, ready drafts go to the driver.
return { ready, pulled, rework, awaitingRatification: [...ready], ratified: [], approver: APPROVER, incidents: agentIncidents, trailDir: TRAIL_DIR }
