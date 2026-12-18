/*
 * roadmap-blitz: one batched roadmap run. Spec: coordinator/skills/roadmap-blitz/SKILL.md.
 * Synthesize, Substantiate, Review, Approve (the single gate), Stage. NOT a stager, committer,
 * approval.json writer, PM-asker (hands-on returns `awaitingApproval`), retirer, EM-gated wave
 * (A-BLITZ-WAVE-THAT-GATES-ON-THE-EM-IS-NOT-A-BLITZ), plan-blitz, or stub sizer.
 *
 * args and Returns: the SKILL.md spec; gate_report_path is null on every path that did not stage.
 */

// No apostrophe in a `detail` string: a stray one hides every phase declared after it.
export const meta = {
  name: 'roadmap-blitz',
  description: 'One batched roadmap run: planner synthesizes, haiku scouts research, reviewers apply findings, one approval gate, then stage.',
  phases: [
    { title: 'Synthesize', detail: 'One roadmap-planner writes inventory, clusters and reconciliation.' },
    { title: 'Substantiate', detail: 'Haiku scouts (4 clusters per batch, at most 8 at once), then the planner authors OVERVIEW and peer-team asks.' },
    { title: 'Review', detail: 'Sequential, or one chatty wave when args.chatty and args.chattyReview are set.' },
    { title: 'Approve', detail: 'The single gate. The APM clears pm and ceo modes; hands-on returns awaitingApproval.' },
    { title: 'Stage', detail: 'The planner runs roadmap.blitz_stage, then fills each staged stub.' },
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
  throw new Error('roadmap-blitz received no args object (got ' + String(parsedArgs) + ')')
}

const INTERACTION_MODES = ['hands-on', 'pm', 'ceo']

function approverFor(interactionMode) {
  if (!INTERACTION_MODES.includes(interactionMode)) {
    throw new Error('roadmap-blitz: interactionMode ' + JSON.stringify(interactionMode) + ' is not one of ' + INTERACTION_MODES.join(' | '))
  }
  return interactionMode === 'hands-on' ? 'pm' : 'apm'
}

const APPROVER = approverFor(parsedArgs.interactionMode)
if (typeof parsedArgs.approver === 'string' && parsedArgs.approver.trim() && parsedArgs.approver.trim() !== APPROVER) {
  throw new Error('roadmap-blitz: supplied approver ' + JSON.stringify(parsedArgs.approver) + ' disagrees with approverFor = ' + APPROVER)
}

const str = (v) => (typeof v === 'string' && v.trim() ? v.trim() : null)
const REPO_ROOT = str(parsedArgs.repoRoot)
const SIZING = str(parsedArgs.sizing)
const TRAIL_DIR = str(parsedArgs.trailDir)
const PROVISION_SIDECAR_CLI = str(parsedArgs.provisionSidecarCli)
const PLUGIN_ROOT = str(parsedArgs.pluginRoot)
const SCOUT_CAP = 8
const SCOUT_BATCH = 4

function balancedGroups(items, max) {
  if (!items.length) return []
  const k = Math.ceil(items.length / max), base = Math.floor(items.length / k), extra = items.length % k
  const out = []
  let at = 0
  for (let g = 0; g < k; g++) {
    const size = base + (g < extra ? 1 : 0)
    out.push(items.slice(at, at + size))
    at += size
  }
  return out
}

const RUN_ID = str(parsedArgs.runId) ||
  (SIZING ? SIZING.split('/').pop().replace(/\.ya?ml$/, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') : null)
const RUN_ID_OK = !!RUN_ID && /^[a-z0-9][a-z0-9-]*$/.test(RUN_ID)
const ROADMAP_DIR = `state/roadmap/${RUN_ID}`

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

const S = { type: 'string' }, I = { type: 'integer' }, B = { type: 'boolean' }
const schemaOf = (required, properties) => ({ type: 'object', required, properties: { ...properties, tldr: RETURN_TLDR_SCHEMA } })
const strList = { type: 'array', items: S }

const SYNTH_SCHEMA = schemaOf(['status', 'clusters', 'ownedRetirements', 'conflicts'], {
  status: { type: 'string', enum: ['synthesized', 'blocked'] },
  blockedReason: S,
  clusters: {
    type: 'array',
    items: {
      type: 'object',
      required: ['id', 'title', 'verdict', 'external'],
      properties: { id: S, title: S, verdict: { type: 'string', enum: ['KEEP', 'MERGE', 'DEFER', 'DROP', 'MOVE'] }, external: B },
    },
  },
  ownedRetirements: strList, conflicts: I, crossesRepo: B, flavor: S,
})

const SCOUT_SCHEMA = schemaOf(['corpusPaths'], {
  corpusPaths: {
    type: 'array',
    items: { type: 'object', required: ['clusterId', 'path'], properties: { clusterId: S, path: S } },
  },
})

const OVERVIEW_SCHEMA = schemaOf(['overviewPath', 'peerTeamAsks', 'crossesRepo'], {
  overviewPath: S, peerTeamAsks: I, crossesRepo: B, flavor: S,
})

const REVIEW_SCHEMA = schemaOf(['sidecarPath', 'verdict'], { sidecarPath: S, verdict: S })

const APPROVAL_SCHEMA = schemaOf(['verdict', 'approver', 'ruling', 'ruling_ref'], {
  verdict: { type: 'string', enum: ['approved', 'declined'] }, approver: { type: 'string', enum: ['apm'] }, ruling: S, ruling_ref: S,
})

const FILL_SCHEMA = schemaOf([], {
  stageReply: { type: 'object' }, refused: B, refusal: S, filled: I, paths: strList, owedRetirements: strList,
})

const agentIncidents = []

function tldrFallback(label, sidecarPath) {
  if (!sidecarPath) return null
  return {
    verdict: 'WARN',
    decisions: [{ item: `${label} returned no tldr; read its sidecar`.slice(0, 200), anchor: String(sidecarPath).slice(0, 240) }],
    counts: {},
    sidecar: sidecarPath,
  }
}

function trackAgent(label, call) {
  return Promise.resolve(call).then(
    async (result) => {
      if (result === null || result === undefined) {
        incident(label, 'null-return', 'the agent returned nothing; its structured-output retries were exhausted')
        return result
      }
      if (typeof result === 'object' && !result.tldr) {
        const path = ['sidecarPath', 'overviewPath'].map((k) => result[k]).find((v) => typeof v === 'string') || null
        const fallbackTldr = tldrFallback(label, path)
        if (fallbackTldr === null) {
          incident(label, 'missing-tldr', 'the agent returned no parsable `tldr` and no sidecar path')
        }
        return fallbackTldr === null ? { ...result, tldr: null } : { ...result, tldr: fallbackTldr, assembled_by: 'code-fallback' }
      }
      return result
    },
    (err) => {
      errIncident(label, err)
      throw err
    },
  )
}

const slug = (text) => String(text).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

const corpusPathFor = (clusterId) => `${ROADMAP_DIR}/research-corpus/${slug(clusterId)}.md`
const reviewPathFor = (role) => `${TRAIL_REL}/review-${slug(role)}.md`

const SIDECAR_HEREDOC_RULE = (label) => `
Your sidecar dir is \`.coordinator-local/workflow-sidecars/roadmap-blitz/${RUN_ID}/${slug(label)}/\` (\`mkdir -p\` it;
run notes go there). If the harness denies the Write tool on a path this brief declares
("Subagents should return findings as text"), write it with a quoted Bash heredoc
\`cat > <path> <<'EOF'\` and name it in your report. A path already written with Write stays on
Write/Edit (a heredoc overwrite is blob drift).`

const REPO_ROOT_RULE = REPO_ROOT ? `
Every repo-relative path in this brief is relative to THIS repo root only:

    ${REPO_ROOT}

Change into it before you run anything; never resolve against your own working directory. A path
missing under that root: say so; never search elsewhere for a substitute.` : ''

const CLI_RESOLUTION_RULE = `
Every coordinator CLI named in this brief is invoked BY ABSOLUTE PATH through the settings home,
never as a bareword (none is reliably on PATH). On a POSIX host:

    "\${COORDINATOR_SETTINGS_HOME:-\${CLAUDE_HOME:-$HOME}/.agent-coordinator-settings}/bin/<cli>"

On a PowerShell host, set it when unset, then call the \`.exe\`:

    if (-not $env:COORDINATOR_SETTINGS_HOME) { $env:COORDINATOR_SETTINGS_HOME = Join-Path ($env:CLAUDE_HOME ?? $HOME) ".agent-coordinator-settings" }
    & "$env:COORDINATOR_SETTINGS_HOME\\bin\\<cli>.exe" <args>

A CLI that still fails is a finding (\`snippets/resolve-coordinator-bin.md\`): report it verbatim; never
invent a substitute or hand-author its record.`

const qualifyAgentType = (t) => (t.includes(':') ? t : `coordinator:${t}`)

const SIDECAR_RULE = (role) => PROVISION_SIDECAR_CLI
  ? `Get your findings sidecar path by running this EXACT resolved invocation; never construct one by hand:

    ${PROVISION_SIDECAR_CLI} --type review-findings --agent-type ${qualifyAgentType(role)}

Use the path it prints; on failure, report it verbatim and stop.`
  : `Provision your findings sidecar with the resolved \`coordinator-doc-new --type review-findings
--agent-type ${qualifyAgentType(role)} --slice ${role}
--scope ${['OVERVIEW.md', 'peer-team-asks.md', 'clusters.md', 'reconciliation.md'].map((file) => `${ROADMAP_DIR}/${file}`).join(',')}\`
and use the path it prints; never invent a path.`

const WRITE_SCOPE_RULE = `
Write only inside the roadmap directory and the trail named in this brief, and the one record this
brief assigns you. Never scaffold or number a stub, run any stub-emitting CLI, or write a plan,
baton, sizing or goal artifact: staging belongs to the one engine call the Stage planner runs.`

const ROLE_CONTRACTS = {
  planner: `You are the roadmap-planner inside one roadmap-blitz run: you author the planning artifacts
for ONE roadmap and nothing else. You never size, approve, stage or execute, and never dispatch
another agent. The single Approve gate after review replaces the interactive PM rounds; do not
stop to ask the PM or the EM.`,
  scout: `You are a research scout inside one roadmap-blitz run. You research the clusters of one
batch and write one corpus file per cluster; you edit no other roadmap artifact.`,
}

const pluginPath = (rel) => `${PLUGIN_ROOT || '<plugin-root>'}/${rel}`

const PLUGIN_ROOT_RULE = PLUGIN_ROOT ? '' : `
No \`pluginRoot\` was bound: \`<plugin-root>/...\` in this brief is under the coordinator plugin root
(resolve it per \`snippets/resolve-coordinator-bin.md\`); a repo-relative \`coordinator/...\` path
does not exist in a consumer repo.`

const FRICTION_RULE = `
Close your record with one line \`Friction: <what this brief should have told you>\` (\`none\` is fine).`

const MID_RUN_DIRECTION_RULE = `RE-READ BEFORE YOU WRITE. The PM directs a running workflow by editing its artifacts, and
SendMessage cannot reach you. Immediately before you write your output, re-read every sizing, plan
and handoff this brief names or that you read or write. A \`## PM direction\` section in a plan or
handoff, or a \`requirement_register\` row in a sizing, absent from your first read and not written by
you, was added after dispatch: it is binding. Apply it over this brief and name it in your return.`

const OBJECTIVE_RULE = `When state/warp/<run_id>/objective.json exists, read it first and carry its axes; never report "unknown".`

const COMMON = `${REPO_ROOT_RULE}\n${CLI_RESOLUTION_RULE}${PLUGIN_ROOT_RULE}${FRICTION_RULE}\n${MID_RUN_DIRECTION_RULE}\n${OBJECTIVE_RULE}`

// Chatty review wave (args.chatty and args.chattyReview): concurrent reviewers.
const fillPeers = (brief, peersSlot, slotTypes) =>
  brief.split(peersSlot).join(slotTypes.map(([slot, type]) => `${slot} = ${type}`).join('\n'))
const incident = (role, kind, detail) => agentIncidents.push({ role, kind, detail })
const errIncident = (role, err) => incident(role, 'errored', String((err && (err.message || err.error)) || err).slice(0, 500))

const WAVE_STAGE_SCHEMA = { type: 'object', properties: { done: { type: 'boolean' } } }
const SURVEY_SCHEMA = {
  type: 'object',
  required: ['continuations'],
  properties: {
    continuations: {
      type: 'array',
      items: { type: 'object', required: ['role'], properties: { role: { type: 'string' }, agent_id: { type: ['string', 'null'] } } },
    },
  },
}

const LENS_TEXT = {
  'staff-eng': 'Staff-level reviewer, exacting; assume defects exist. Judge correctness, architecture, naming, documentation and tests. A bespoke build where a fleet capability exists carries the burden of argument. Judge against each PM verbatim in the brief; a named deferral of the ask\'s own case is a finding. Cite file:line.',
  'eng-director': 'Director of Engineering, a peer of staff-eng in rigor: correctness, architecture, cross-team and cross-repo boundaries (name what each side owes), build-vs-ask, share-vs-duplicate; does a deferral assume human implementation cost? Cite file:line.',
  'staff-ux': 'UX flow reviewer, a skeptical first-time user: trust, clarity, error recovery, accessibility.',
  'staff-data-sci': 'Data and ML reviewer: statistical validity, methodology, data quality, evaluation only.',
  'senior-front-end': 'Front-end reviewer: UI uses existing tokens, components and patterns; `!important` is a P0 blocker.',
}

const batchedReviewBrief = (reviewers) => {
  const roles = reviewers.map((r) => r.split(':')[1])
  return `You are reviewing a roadmap authored inside one roadmap-blitz run. Read ${ROADMAP_DIR}/OVERVIEW.md,
peer-team-asks.md, clusters.md and reconciliation.md, plus the research files they cite.

You carry ${roles.length} review lens${roles.length > 1 ? 'es' : ''}, one after another: ${roles.join(', ')}. Each lens's role
text is inlined here; you read no role file. Judge as that role would:
${roles.map((r) => `- ${r}: ${LENS_TEXT[r] || 'judge as that role would'}`).join('\n')}

Judge the roadmap: coverage of the sizing ${SIZING}, cluster boundaries, ordering, and whether any
cluster is a unit of dispatch masquerading as a unit of coverage. Then APPLY your findings to the
roadmap files; nothing downstream reads a finding only in your summary. Findings you cannot
resolve go in OVERVIEW under the cluster's \`### Contested\` heading. A
\`**blocked_by:**\` line in clusters.md carries only cluster ids, or none: never a parenthetical or
prose, since blitz_stage parses every id on it as an edge. Put a dependency note on its own separate
line. You never approve, never stage, and never write outside ${ROADMAP_DIR}/ and your sidecar.

${SIDECAR_RULE(roles[0])}
${COMMON}
${SIDECAR_HEREDOC_RULE(`review:${roles[0]}`)}
Write one review record per lens to EXACTLY these paths (the Approve gate reads them) and return the
provisioned findings sidecar path as \`sidecarPath\`. Return verdict BLOCKED if any lens blocks the roadmap:

${roles.map((role) => `    ${reviewPathFor(role)}`).join('\n')}`
}

function withRole(agentType) {
  return agentType ? { agentType } : {}
}

async function chattyStage(label, prompt, schema) {
  try {
    return await agent(prompt, { model: 'sonnet', label: `chatty-stage:${label}`, effort: 'low', agentType: 'coordinator:lean-editor', phase: 'Review', schema })
  } catch (err) {
    errIncident(label, err)
    return null
  }
}

async function chattyReviewWave(reviewers) {
  const raw = parsedArgs.chatty === true ? parsedArgs.chattyReview : null
  if (!raw || typeof raw !== 'object' || !raw.roster || !Array.isArray(raw.roster.members)) return null
  const slots = raw.roster.members.map((m) => m.role).filter((r) => /^review-\d+$/.test(r))
  if (!reviewers.length || reviewers.length > slots.length) return null

  const wave = fillBaton(raw, RUN_ID, raw.batonSlot || '{BATON}')
  const brief = () => batchedReviewBrief(reviewers) + fillPeers(wave.memberBriefs[slots[0]], wave.peersSlot || '{PEERS}', [[slots[0], 'lean-editor']])
  const lenses = reviewers.map((r) => r.split(':')[1]).join('+')
  const dispatch = (text) => trackAgent(`review:${lenses}`, agent(text, {
    model: 'sonnet', effort: 'low', agentType: 'coordinator:lean-editor', label: `chatty-review:${lenses}`, phase: 'Review', schema: REVIEW_SCHEMA,
  })).catch((err) => {
    errIncident(`chatty-review:${lenses}`, err)
    return null
  })

  if (!(await chattyStage('chatty-overseer', wave.overseerPrompt, WAVE_STAGE_SCHEMA))) {
    incident('chatty-overseer', 'wave-unavailable', 'the overseer returned nothing; the reviewers run sequentially')
    return null
  }
  let settled = await dispatch(brief())

    const survey = await agent(wave.surveyPrompt, { model: 'sonnet', label: 'chatty-stage:chatty-survey', effort: 'low', agentType: 'coordinator:lean-editor', phase: 'Review', schema: SURVEY_SCHEMA })
    .catch((err) => {
      errIncident('chatty-survey', err)
      return null
    })
  if (((survey && survey.continuations) || []).some((c) => c.role === slots[0])) {
    const nonce = `${RUN_ID}-${slots[0]}-cont`
    const next = await dispatch(brief() + String(wave.continuationBriefs[slots[0]]).split(wave.nonceSlot || '{NONCE}').join(nonce))
    if (next) settled = next
  }

  await chattyStage('chatty-summary', wave.summaryPrompt, WAVE_STAGE_SCHEMA)
  return settled
}

function emptyResult(extra) {
  return {
    gate_report_path: null, roadmapId: RUN_ID, roadmapDir: RUN_ID ? ROADMAP_DIR : null, approver: APPROVER,
    approval: null, awaitingApproval: false, stage: null, owedRetirements: [], incidents: agentIncidents,
    trailDir: TRAIL_DIR, ...extra,
  }
}

if (!REPO_ROOT) return emptyResult({ refused: [{ reason: 'no repoRoot supplied: briefs would resolve paths against the dispatching shell' }] })
if (!SIZING) return emptyResult({ refused: [{ reason: 'no sizing supplied' }] })
if (!TRAIL_DIR) return emptyResult({ refused: [{ reason: 'no trailDir supplied: the review sidecars have nowhere to land' }] })
const TRAIL_ROOT = REPO_ROOT.replace(/\\/g, '/').replace(/\/+$/, '')
const TRAIL_ABS = TRAIL_DIR.replace(/\\/g, '/')
const TRAIL_REL = (TRAIL_ABS.startsWith(TRAIL_ROOT + '/') ? TRAIL_ABS.slice(TRAIL_ROOT.length + 1) : TRAIL_ABS).replace(/\/+$/, '')
if (!TRAIL_REL.startsWith('scratch/') || TRAIL_REL.split('/').includes('..')) return emptyResult({ refused: [{ reason: 'trailDir ' + JSON.stringify(TRAIL_DIR) + ' does not resolve to a repo-relative path under scratch/' }] })
if (!RUN_ID_OK) return emptyResult({ refused: [{ reason: 'runId ' + JSON.stringify(RUN_ID) + ' does not match ^[a-z0-9][a-z0-9-]*$' }] })

const CORPUS = Array.isArray(parsedArgs.corpus) && parsedArgs.corpus.length
  ? parsedArgs.corpus.filter((p) => typeof p === 'string' && p.trim())
  : null
const CORPUS_RULE = CORPUS
  ? `The input corpus, one repo-relative path each:\n${CORPUS.map((p) => `  - ${p}`).join('\n')}`
  : `The input corpus is the sizing ${SIZING}, the baton its \`baton:\` field names, and every path its
\`premise.evidence\` cites. Derive the list from the sizing; never widen it by sweeping the repo.`

let synth = null
let overview = null
let approval = null
let owedRetirements = []

const RESUME_APPROVAL = parsedArgs.approval === undefined || parsedArgs.approval === null ? null : parsedArgs.approval
const RESUMING = RESUME_APPROVAL !== null
if (RESUMING) {
  if (APPROVER !== 'pm') return emptyResult({ refused: [{ reason: 'approval supplied but interactionMode ' + parsedArgs.interactionMode + ' clears at apm: only a hands-on run resumes from a recorded approval' }] })
  if (typeof RESUME_APPROVAL !== 'object' || Array.isArray(RESUME_APPROVAL)) return emptyResult({ refused: [{ reason: 'approval supplied but holds no readable approval record' }] })
  if (RESUME_APPROVAL.approver !== 'pm') return emptyResult({ approval: RESUME_APPROVAL, refused: [{ reason: 'the recorded approval names approver ' + JSON.stringify(RESUME_APPROVAL.approver) + ', not pm' }] })
  if (RESUME_APPROVAL.verdict !== 'approved') return emptyResult({ approval: RESUME_APPROVAL, refused: [{ reason: 'the recorded PM verdict is ' + JSON.stringify(RESUME_APPROVAL.verdict) + ', not approved; nothing is staged' }] })
  approval = RESUME_APPROVAL
}

if (!approval) {
  synth = await trackAgent('roadmap-planner:synthesize', agent(
    `${ROLE_CONTRACTS.planner}

Run roadmap-planning Phase 1, Steps 1 through 4, over the corpus below, into ${ROADMAP_DIR}/.
Read ${pluginPath('skills/roadmap-planning/SKILL.md')} § Phase 1 and follow it. The accepted sizing is ${SIZING}.

${CORPUS_RULE}

Write exactly these files:
  - ${ROADMAP_DIR}/inventory.md. Its rows MARK each input that is a live plan under docs/plans/.
  - ${ROADMAP_DIR}/clusters.md. It opens with the line
    \`Stub slug prefix: <short word, never date-led, unique across open roadmaps>\` (blitz_stage refuses
    a collision). Each cluster is a \`## <id> — <title>\` heading with a \`**loe:**\` line (the
    whole-baton t-shirt read; required), a \`**blocked_by:**\` line (only cluster ids, or none: no
    parentheticals or prose, since blitz_stage parses every id on it as an edge; a note goes on its
    own separate line), and an \`**external:**\` yes or no line: yes only when the cluster needs the
    web, no when the repo is the research.
  - ${ROADMAP_DIR}/reconciliation.md. One verdict per cluster (MERGE, DEFER, KEEP, DROP, MOVE).
  - ${ROADMAP_DIR}/COORDINATOR-RESOLUTIONS.md only when inputs conflict.

Return \`clusters\` (id, title, verdict, external), \`ownedRetirements\` (the live plans the inventory
marked), and \`conflicts\` (count).
${WRITE_SCOPE_RULE}
${COMMON}
${SIDECAR_HEREDOC_RULE('roadmap-planner:synthesize')}`,
    { model: 'opus', effort: 'high', /* opus-justified: planner authors the roadmap; opus-ruling: G-EM-2026-10-27-R3 */ agentType: 'coordinator:roadmap-planner',
      label: 'roadmap-planner:synthesize', phase: 'Synthesize', schema: SYNTH_SCHEMA },
  ))
  if (!synth || synth.status !== 'synthesized') return emptyResult({ refused: [{ reason: (synth && synth.blockedReason) || 'the roadmap-planner returned no synthesis' }] })
  owedRetirements = synth.ownedRetirements || []

  const researchable = synth.clusters.filter((c) => c.verdict === 'KEEP' || c.verdict === 'MERGE')
  // External and repo clusters never share a scout.
  const groups = [
    ...balancedGroups(researchable.filter((c) => c.external), SCOUT_BATCH),
    ...balancedGroups(researchable.filter((c) => !c.external), SCOUT_BATCH),
  ]
  const scouts = []
  for (let i = 0; i < groups.length; i += SCOUT_CAP) {
    const wave = groups.slice(i, i + SCOUT_CAP)
    const done = await parallel(wave.map((group) => () => {
      const scoutPrompt = `${ROLE_CONTRACTS.scout}

Research these ${group.length} cluster(s) for the roadmap at ${ROADMAP_DIR}/. Read ${ROADMAP_DIR}/clusters.md
for each cluster, and the corpus files it cites.
${group[0].external
  ? 'These clusters are marked external: yes. Research them on the web and cite each source by URL.'
  : 'These clusters are marked external: no. The repo is the research: read the code, plans and wikis each touches and cite each by repo-relative path; do not search the web.'}

Clusters and the EXACT path each one's record is written to:
${group.map((c) => `  - ${c.id} (${c.title}) -> ${corpusPathFor(c.id)}`).join('\n')}

Write one file per cluster: current state, constraints, prior art, open questions.
${COMMON}
${SIDECAR_HEREDOC_RULE(`scout:${group[0].id}+${group.length}`)}
Return \`corpusPaths\`: one {clusterId, path} per cluster, the path verbatim as assigned.`
      return trackAgent(`scout:${group[0].id}+${group.length}`, group[0].external
        ? agent(scoutPrompt, { model: 'haiku', effort: 'low', agentType: 'coordinator:research-scout',
          label: `scout:${group[0].id}+${group.length}`, phase: 'Substantiate', schema: SCOUT_SCHEMA })
        : agent(scoutPrompt, { model: 'haiku', effort: 'low', agentType: 'coordinator:repo-scout',
          label: `scout:${group[0].id}+${group.length}`, phase: 'Substantiate', schema: SCOUT_SCHEMA }),
      ).catch(() => null)
    }))
    scouts.push(...done)
  }
  const gotPaths = new Set(scouts.filter(Boolean).flatMap((s) => (s.corpusPaths || []).map((p) => p.clusterId)))
  const missingScouts = researchable.filter((c) => !gotPaths.has(c.id)).map((c) => c.id)

  overview = await trackAgent('roadmap-planner:overview', agent(
    `${ROLE_CONTRACTS.planner}

Run roadmap-planning Phase 1.5, Steps 2 and 3. The corpus is in ${ROADMAP_DIR}/research-corpus/.
${missingScouts.length ? `These clusters have no research file (their scout failed); say so in their Contested section, never invent research: ${missingScouts.join(', ')}.` : ''}

Write:
  - ${ROADMAP_DIR}/OVERVIEW.md: one section per KEEP cluster, headed by NAME and never by number,
    each with a \`### Contested\` subsection. Frontmatter \`status: draft\`; the Approve phase stamps the final status.
  - ${ROADMAP_DIR}/peer-team-asks.md: present even when empty, as \`- None identified at authoring time.\`
    Template: ${pluginPath('skills/roadmap-planning/residue/peer-team-ask-format.md')}.

Return \`peerTeamAsks\` (the count), \`crossesRepo\` (true when any cluster crosses a repo boundary),
and \`flavor\` (data, ux or front-end when a domain reviewer should read the roadmap, else empty).
${WRITE_SCOPE_RULE}
${COMMON}
${SIDECAR_HEREDOC_RULE('roadmap-planner:overview')}`,
    { model: 'opus', effort: 'high', /* opus-justified: planner authors the roadmap; opus-ruling: G-EM-2026-10-27-R3 */ agentType: 'coordinator:roadmap-planner',
      label: 'roadmap-planner:overview', phase: 'Substantiate', schema: OVERVIEW_SCHEMA },
  ))
  if (!overview) return emptyResult({ owedRetirements, refused: [{ reason: 'the roadmap-planner returned no OVERVIEW' }] })

  const needsDirector = overview.peerTeamAsks > 0 || overview.crossesRepo || synth.crossesRepo
  const DOMAIN_REVIEWER = { data: 'coordinator:staff-data-sci', ux: 'coordinator:staff-ux', 'front-end': 'coordinator:senior-front-end' }
  const flavor = (overview.flavor || synth.flavor || '').toLowerCase()
  const reviewers = [needsDirector ? 'coordinator:eng-director' : 'coordinator:staff-eng']
  if (DOMAIN_REVIEWER[flavor]) reviewers.push(DOMAIN_REVIEWER[flavor])
  const ueReview = ueAgentFor('reviewer', { ...parsedArgs, flavor }) === 'game-dev:staff-game-dev'

  const missingReviews = []
  const blockedReviews = []
  const roles = reviewers.map((r) => r.split(':')[1])
  const waveReview = await chattyReviewWave(reviewers)
  const review = waveReview || await trackAgent(`review:${roles.join('+')}`, agent(
    batchedReviewBrief(reviewers),
    { model: 'sonnet', effort: 'low', agentType: 'coordinator:lean-editor', label: `review:${roles.join('+')}`, phase: 'Review', schema: REVIEW_SCHEMA },
  ))
  if (!review) missingReviews.push(...roles)
  else if (review.verdict === 'BLOCKED') blockedReviews.push(...roles)
  if (ueReview) {
    // invariant: the model guard reads agentType only as a quoted literal inside the options object.
    const ue = await trackAgent('review:staff-game-dev', agent(
      `You are the Unreal Engine reviewer of a roadmap authored inside one roadmap-blitz run. Read ${ROADMAP_DIR}/OVERVIEW.md,
peer-team-asks.md, clusters.md and reconciliation.md, plus the research they cite. Judge the engine-facing
clusters, their ordering and their UE assumptions; apply your findings to the roadmap files. You never
approve or stage, and never write outside ${ROADMAP_DIR}/ and your sidecar.

${SIDECAR_RULE('staff-game-dev')}
${COMMON}
${SIDECAR_HEREDOC_RULE('review:staff-game-dev')}
Write one review record to EXACTLY this path and return the findings sidecar path as \`sidecarPath\`.
Return verdict BLOCKED if the roadmap cannot stand:

    ${reviewPathFor('staff-game-dev')}`,
      { effort: 'low', agentType: 'game-dev:staff-game-dev', label: 'review:staff-game-dev', phase: 'Review', schema: REVIEW_SCHEMA },
    ))
    if (!ue) missingReviews.push('staff-game-dev')
    else if (ue.verdict === 'BLOCKED') blockedReviews.push('staff-game-dev')
  }
  if (blockedReviews.length) {
    incident(`review:${blockedReviews.join(',')}`, 'review-blocked', 'reviewer returned BLOCKED; the run halts before the approval gate')
    return emptyResult({ owedRetirements, refused: [{ reason: 'review returned BLOCKED for ' + blockedReviews.join(', ') + '; nothing is staged' }] })
  }
  if (missingReviews.length) {
    return emptyResult({ owedRetirements, refused: [{ reason: 'review returned nothing for ' + missingReviews.join(', ') + '; an unreviewed roadmap is never cleared' }] })
  }
}


if (!approval) {
  if (APPROVER === 'pm') return emptyResult({ awaitingApproval: true, owedRetirements, roadmapOverview: `${ROADMAP_DIR}/OVERVIEW.md` })

  const decision = await trackAgent('apm:approve', agent(
    `You are the APM, clearing the single approval gate of one roadmap-blitz run for the PM.

Read ${ROADMAP_DIR}/OVERVIEW.md, ${ROADMAP_DIR}/peer-team-asks.md and the review records under
${TRAIL_DIR}/. Return \`approved\` when the roadmap is coherent, its contested items are named, and no
review finding is left open that a stub author would trip on; else \`declined\`. Return
\`approver: "apm"\`, \`ruling\` (your verdict in one statement, recorded verbatim) and \`ruling_ref\` (the
repo-relative path of the record the ruling rests on). You edit nothing; the engine records the approval.
${REPO_ROOT_RULE}
${MID_RUN_DIRECTION_RULE}
${OBJECTIVE_RULE}`,
    { model: 'opus', /* opus-justified: approval gate clears or refuses the roadmap; opus-ruling: G-EM-2026-10-27-R3 */ agentType: 'coordinator:apm', label: 'apm:approve', phase: 'Approve', schema: APPROVAL_SCHEMA },
  ))
  if (!decision) return emptyResult({ owedRetirements, refused: [{ reason: 'the APM returned no verdict; nothing is staged' }] })
  approval = { verdict: decision.verdict, approver: 'apm', ruling: decision.ruling, ruling_ref: decision.ruling_ref }
}

if (approval.verdict !== 'approved') return emptyResult({ approval, owedRetirements, declined: true })

const stageApproval = approval.approver === 'pm'
  ? { verdict: approval.verdict, approver: 'pm', utterance: approval.utterance }
  : { verdict: approval.verdict, approver: approval.approver, ruling: approval.ruling, ruling_ref: approval.ruling_ref }
const stageCall = { roadmap: ROADMAP_DIR, approval: stageApproval, trail_dir: TRAIL_REL, interaction_mode: parsedArgs.interactionMode }

const fill = await trackAgent('roadmap-planner:fill-stubs', agent(
  `${ROLE_CONTRACTS.planner}

Two steps, in order.

STEP 1. Run the engine op with exactly this request (roadmap, approval, trail_dir, interaction_mode) and return its JSON reply as \`stageReply\` (the
op may reply bare or wrapped as { result: {...} }; return the payload):

    <resolved coordinator-invoke> roadmap.blitz_stage '${JSON.stringify(stageCall)}'

An op refusal, or a reply whose \`approval_record\` is null, is an incident: set \`refused: true\`,
put the message in \`refusal\`, fill no stub.

STEP 2. Follow the "Fill-stubs brief" section of ${pluginPath('agents/roadmap-planner.md')} over the
stubs the reply from step 1 names. OVERVIEW: ${ROADMAP_DIR}/OVERVIEW.md; index: ${ROADMAP_DIR}/STUB-INDEX.md.
${COMMON}
${SIDECAR_HEREDOC_RULE('roadmap-planner:fill-stubs')}
${RESUMING ? `Also return \`owedRetirements\`: the docs/plans/ paths ${ROADMAP_DIR}/inventory.md marks as live source plans (empty when none or the file is absent).\n` : ''}Return \`stageReply\` (step 1), \`paths\` (every repo-relative path you wrote in step 2) and \`filled\`
(the count of stubs filled). You never commit or stage.`,
  { model: 'sonnet', effort: 'medium', agentType: 'coordinator:roadmap-planner',
    label: 'roadmap-planner:fill-stubs', phase: 'Stage', schema: FILL_SCHEMA },
))

if (RESUMING && fill && Array.isArray(fill.owedRetirements)) owedRetirements = fill.owedRetirements
else if (RESUMING && fill) agentIncidents.push({
  role: 'roadmap-planner:fill-stubs',
  kind: 'missing-owed-retirements',
  detail: 'resume fill returned no owedRetirements array; owed retirements are unreported',
})

const rawStageReply = fill && !fill.refused && fill.stageReply ? fill.stageReply : null
const wrapped = rawStageReply && rawStageReply.gate_report_path === undefined ? fill.stageReply.result : null
const stageReply = wrapped && typeof wrapped === 'object' ? wrapped : rawStageReply
if (!stageReply || !stageReply.gate_report_path) {
  if (fill && fill.refused) {
    incident('roadmap-planner:fill-stubs', 'stage-refused', String(fill.refusal || '').slice(0, 500))
  }
  return emptyResult({ approval, owedRetirements, stage: stageReply, staged: false })
}
if (!stageReply.approval_record) {
  incident('roadmap-planner:fill-stubs', 'stage-refused', 'the stage reply carries approval_record: null; no stub was filled')
  return emptyResult({ approval, owedRetirements, stage: stageReply, staged: false, refused: [{ reason: 'the stage reply carries approval_record: null; nothing is staged' }] })
}
if (!(fill.paths && fill.paths.length)) {
  incident('roadmap-planner:fill-stubs', 'no-fill', 'the planner returned no written paths; the staged stubs stay skeletal')
}

return {
  gate_report_path: stageReply.gate_report_path,
  staged: true,
  roadmapId: stageReply.roadmap_id || RUN_ID,
  roadmapDir: ROADMAP_DIR,
  approver: APPROVER,
  approval,
  awaitingApproval: false,
  stage: stageReply,
  uncommitted: fill.paths || [],
  owedRetirements,
  incidents: agentIncidents,
  trailDir: TRAIL_DIR,
}
