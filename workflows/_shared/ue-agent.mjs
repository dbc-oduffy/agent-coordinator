// Canonical UE-agent resolver. Workflow scripts cannot import, so the block between the BEGIN/END
// markers is spliced byte-for-byte into each UE-touching script; the export line below stays out of the block.
// The agent name comes from a plugin-contributed review-signals entry (plugin_review_signals.py scan
// output, passed as `contributedSignals`); DoE names no plugin agent beyond the game-dev fallback.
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
export { isUeRepo, ueAgentFor }
