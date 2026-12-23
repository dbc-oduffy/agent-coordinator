'use strict';
/**
 * lessons-triage workflow: runs the real script text under stubbed Workflow globals and pins the
 * measured hard budget stop, the single-turn no-tool call shape, and the triage-then-refute pairing.
 *
 * Run: node --test coordinator/pipelines/learn-lessons/tests/lessons-triage.test.js
 */

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const SOURCE = fs.readFileSync(path.join(__dirname, '..', 'lessons-triage.workflow.js'), 'utf8');
const CONTRACT = fs.readFileSync(path.join(__dirname, '..', 'lessons_contract.py'), 'utf8');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const RUNNABLE = SOURCE.replace(/^export const meta/m, 'const meta');
const SCHEMA = { type: 'object', title: 'TRIAGE_SCHEMA stand-in' };

function lessons(prefix, n, pad = 400) {
  return Array.from({ length: n }, (_, i) => ({ id: `${prefix}-${i + 1}`, body: 'x'.repeat(pad) }));
}

function payloads(count, perBatch = 4, pad = 400) {
  return Array.from({ length: count }, (_, i) => ({
    batch_id: `b${i + 1}`,
    lessons: lessons(`l${i + 1}`, perBatch, pad),
  }));
}

// A stub agent: records every call; usage(call) supplies the reported usage (or undefined for none).
// Honest usage: input is the brief's own size, output is 100 tokens per lesson id, both under the workflow's projection.
const honestUsage = (call) => ({
  input_tokens: Math.ceil(Buffer.byteLength(call.brief, 'utf8') / 4),
  output_tokens: 100 * new Set([...call.brief.matchAll(/"id":"([^"]+)"/g)].map((m) => m[1])).size,
});

const idsIn = (brief) => [...new Set([...brief.matchAll(/"id":"([^"]+)"/g)].map((m) => m[1]))];
const row = (id, verdict = 'discard') => ({ id, verdict, target: '', evidence: 'e', tests: [] });
const labels = (calls) => calls.map((c) => c.opts.label);

// `answer(label, ids)` overrides one call's verdict rows; undefined keeps the default answer.
async function run({ budget, batches = payloads(3), usage = honestUsage, prepared = {}, rawArgs = {}, verdictFor = () => 'discard', answer = () => undefined }) {
  const calls = [];
  const reported = [];
  const logs = [];
  const agent = async (brief, opts) => {
    const call = { brief, opts, n: calls.length + 1 };
    calls.push(call);
    const unique = idsIn(brief);
    const given = answer(opts.label, unique);
    const body = given !== undefined ? { verdicts: given } : !opts.label.startsWith('refute')
      ? { verdicts: unique.map((id) => row(id, verdictFor(id))) }
      : { verdicts: unique.map((id) => ({ id, verdict: 'upheld', reason: 'r' })) };
    const u = usage(call);
    if (u !== undefined) reported.push(u.input_tokens + u.output_tokens);
    return u === undefined ? body : { ...body, usage: u };
  };
  const input = {
    ...(budget === undefined ? {} : { budget_tokens: budget }),
    ...rawArgs,
    prepared: { runId: 'r1', synth: { payloads: batches, schema: SCHEMA }, ...prepared },
  };
  const fn = new AsyncFunction('args', 'agent', 'phase', 'log', 'parallel', RUNNABLE);
  const result = await fn(JSON.stringify(input), agent, () => {}, (m) => logs.push(m), async () => {
    throw new Error('the workflow must not fan out: admission depends on measured spend');
  });
  return { result, calls, logs, reported };
}

test('budget stop: a run given budget_tokens N ends with measured spend <= N and hands the rest back budget-exhausted', async () => {
  for (const budget of [500, 3000, 5000, 6000, 9000, 14000, 20000]) {
    const { result, reported } = await run({ budget });
    const ledger = result.budget_ledger;
    assert.ok(ledger.spent <= budget, `budget ${budget}: spent ${ledger.spent}`);
    assert.equal(ledger.spent, reported.reduce((a, b) => a + b, 0), 'spend is the reported input+output, summed');
    assert.equal(ledger.budget_tokens, budget);
    const handed = result.handed_back['budget-exhausted'] || 0;
    const refuted = 4 * result.batches.filter((r) => r.status === 'refuted').length;
    assert.equal(handed + refuted, 12, 'every lesson is refuted or handed back');
    assert.deepEqual(Object.keys(result.handed_back).filter((k) => k !== 'budget-exhausted'), []);
    if (budget <= 3000) assert.ok(handed > 0, `budget ${budget} cannot clear the queue`);
  }
});

test('budget stop: once a call is refused, no later batch is admitted even if it would fit', async () => {
  const batches = [payloads(1, 2, 100)[0], payloads(1, 6, 4000)[0], payloads(1, 1, 10)[0]];
  const full = await run({ budget: 600000, batches: [batches[0]] });
  const budget = full.result.budget_ledger.spent + 800;
  const { result, calls } = await run({ budget, batches });
  assert.deepEqual(calls.map((c) => c.opts.label), ['triage-1', 'refute-1'], 'batch 1 fits and is refuted; the big batch 2 is refused and the tiny batch 3 is never tried');
  assert.deepEqual(result.batches.map((r) => r.status), ['refuted', 'budget-exhausted', 'budget-exhausted']);
  assert.deepEqual(result.handed_back, { 'budget-exhausted': 7 });
  assert.equal(result.budget_ledger.refused.length, 1);
});

test('budget stop: budget 0 admits no call', async () => {
  const { result, calls } = await run({ budget: 0 });
  assert.equal(calls.length, 0);
  assert.equal(result.budget_ledger.spent, 0);
  assert.deepEqual(result.handed_back, { 'budget-exhausted': 12 });
});

test('default packed triage carries the slice ceiling while explicit budgets retain their cap', async () => {
  const prepared = { budget_tokens: 12000, slice_budget_tokens: 600000 };
  const batches = payloads(1, 2);
  const normal = await run({ prepared, batches });
  assert.equal(normal.calls.length, 2);
  assert.equal(normal.result.budget_ledger.budget_tokens, 12000);
  assert.equal(normal.result.budget_ledger.slice_budget_tokens, 600000);

  const explicit = await run({ prepared, batches, budget: 0 });
  assert.equal(explicit.calls.length, 0);
  assert.equal(explicit.result.budget_ledger.budget_tokens, 0);
  assert.equal(explicit.result.budget_ledger.slice_budget_tokens, undefined);
});

test('budget stop: an underestimated triage call that overspends makes the refute refused, never an unrefuted close', async () => {
  const { result, calls } = await run({
    budget: 9000,
    batches: payloads(2),
    usage: (c) => (c.opts.label === 'triage-1' ? { input_tokens: 8800, output_tokens: 100 } : { input_tokens: 10, output_tokens: 10 }),
  });
  assert.deepEqual(calls.map((c) => c.opts.label), ['triage-1']);
  assert.equal(result.batches[0].status, 'budget-exhausted');
  assert.equal(result.counts.answered, 4, 'the triage verdicts still count');
  assert.deepEqual(result.handed_back, { 'budget-exhausted': 8 }, 'the batch whose refute was refused is handed back');
  assert.ok(result.budget_ledger.spent <= 9000);
});

test('every admitted triage call is followed by its refute call; calls are single-turn, no-tool, sonnet, schema-forced', async () => {
  const { result, calls } = await run({ budget: 600000 });
  assert.deepEqual(calls.map((c) => c.opts.label), ['triage-1', 'refute-1', 'triage-2', 'refute-2', 'triage-3', 'refute-3']);
  const agentDefinition = fs.readFileSync(path.join(__dirname, '..', '..', '..', 'agents', 'distill-synth.md'), 'utf8');
  assert.match(agentDefinition, /^model: sonnet$/m);
  assert.match(agentDefinition, /^tools: \[\]$/m);
  for (const c of calls) {
    assert.equal(c.opts.model, undefined);
    assert.equal(c.opts.agentType, 'coordinator:distill-synth');
    assert.ok(c.opts.schema, 'schema passed');
    assert.ok(/You have no tools/.test(c.brief));
  }
  assert.deepEqual(calls[0].opts.schema, SCHEMA, 'triage uses the prepared TRIAGE_SCHEMA');
  assert.ok(/copied exactly from that lesson's homes\[\]/.test(calls[0].brief), 'triage may name only a listed home');
  assert.ok(/verdict is wiki-new/.test(calls[0].brief), 'and proposes a create when none fits');
  assert.ok(/nor in its homes\[\]/.test(calls[1].brief), 'refute accepts a listed home the lesson did not name');
  const refuteEnum = calls[1].opts.schema.properties.verdicts.items.properties.verdict.enum;
  assert.deepEqual(refuteEnum, ['upheld', 'overturned']);
  assert.ok(calls[1].brief.includes('"verdict":"discard"'), 'the refute call sees the triage verdicts');
  assert.ok(calls[1].brief.includes('l1-1'), 'and that batch lesson bodies');
  assert.ok(!calls[1].brief.includes('l2-1'), 'but not another batch');
  assert.ok(result.batches.every((r) => r.status === 'refuted'));
  assert.deepEqual(result.handed_back, {});
});

test('calls never exceed 3 x MAX_SYNTH_CALLS; payloads past the cap are handed back deferred-over-cap', async () => {
  const { result, calls } = await run({
    budget: 600000,
    batches: payloads(5, 2),
    answer: (label, ids) => (label.startsWith('triage') ? [row(ids[0])] : undefined),
  });
  assert.equal(calls.length, 9);
  assert.equal(result.batches.length, 3);
  assert.deepEqual(result.handed_back, { 'deferred-over-cap': 4 });
  assert.equal(result.counts.lessons, 10);
  assert.equal(result.counts.unanswered, 4);
});

test('a result with no usage is charged twice its projection and flagged unmeasured, never zero', async () => {
  const { result, calls } = await run({ budget: 600000, batches: payloads(1), usage: () => undefined });
  assert.equal(calls.length, 2);
  const ledger = result.budget_ledger;
  assert.equal(ledger.unmeasured_calls, 2);
  assert.ok(ledger.spent > 0);
  const expected = calls.reduce((n, c) => n + 2 * (Math.ceil(Buffer.byteLength(c.brief, 'utf8') / 4) + (c.opts.label.startsWith('triage') ? 250 : 120) * 4), 0);
  assert.equal(ledger.spent, expected);
});

test('a usage block missing one side is unmeasured, camelCase usage is measured', async () => {
  const partial = await run({ budget: 600000, batches: payloads(1), usage: () => ({ input_tokens: 100 }) });
  assert.equal(partial.result.budget_ledger.unmeasured_calls, 2);
  const camel = await run({ budget: 600000, batches: payloads(1), usage: () => ({ inputTokens: 100, outputTokens: 50 }) });
  assert.equal(camel.result.budget_ledger.unmeasured_calls, 0);
  assert.equal(camel.result.budget_ledger.spent, 300);
});

test('25/50/75 percent checkpoint lines are written to the ledger and logged', async () => {
  const { result, logs } = await run({ budget: 16000, batches: payloads(3, 1, 50), usage: () => ({ input_tokens: 1800, output_tokens: 200 }) });
  const ledger = result.budget_ledger;
  assert.deepEqual(ledger.checkpoints, [25, 50, 75]);
  assert.equal(ledger.checkpoint_lines.length, 3);
  assert.ok(/^25% checkpoint/.test(ledger.checkpoint_lines[0]));
  for (const line of ledger.checkpoint_lines) assert.ok(logs.includes(line));
});

test('a failed triage call is charged and its rows handed back triage-failed; deferred rows ride through', async () => {
  const agentNull = async () => null;
  const fn = new AsyncFunction('args', 'agent', 'phase', 'log', 'parallel', RUNNABLE);
  const result = await fn(JSON.stringify({
    budget_tokens: 600000,
    prepared: { runId: 'r2', synth: { payloads: payloads(1, 2), schema: SCHEMA }, deferred: [{ id: 'd-1' }, 'd-2'] },
  }), agentNull, () => {}, () => {}, async () => []);
  assert.deepEqual(result.handed_back, { 'triage-failed': 2, deferred: 2 });
  assert.equal(result.calls, 1, 'a batch whose triage failed is not asked again');
  assert.equal(result.budget_ledger.unmeasured_calls, 1);
  assert.ok(result.budget_ledger.spent > 0);
});

test('halts: missing prepared, missing payloads and a negative or non-numeric budget make no call', async () => {
  const fn = (a) => new AsyncFunction('args', 'agent', 'phase', 'log', 'parallel', RUNNABLE)(
    JSON.stringify(a), async () => { throw new Error('no call expected'); }, () => {}, () => {}, async () => []);
  assert.equal((await fn({})).halted, 'prepared-missing');
  assert.equal((await fn({ prepared: { synth: { schema: SCHEMA } } })).halted, 'synth-payloads-missing');
  assert.equal((await fn({ budget_tokens: -1, prepared: { synth: { payloads: [], schema: SCHEMA } } })).halted, 'invalid-budget');
  assert.equal((await fn({ budget_tokens: '250k', prepared: { synth: { payloads: [], schema: SCHEMA } } })).halted, 'invalid-budget');
});

test('default budget and call cap match lessons_contract.py', () => {
  const py = (name) => Number(new RegExp(`^${name} = (\\d+)`, 'm').exec(CONTRACT)[1]);
  assert.equal(Number(/const MAX_SYNTH_CALLS = (\d+)/.exec(SOURCE)[1]), py('MAX_SYNTH_CALLS'));
  assert.equal(Number(/const DEFAULT_BUDGET = (\d+)/.exec(SOURCE)[1]), py('LESSONS_SLICE_TOKENS'));
  assert.deepEqual(/const CHECKPOINT_PERCENTS = \[([^\]]+)\]/.exec(SOURCE)[1].split(',').map(Number), /CHECKPOINT_PERCENTS = \(([^)]+)\)/.exec(CONTRACT)[1].split(',').map(Number));
});

test('the script touches no engine op, filesystem or process: no brief, roots, require or import()', () => {
  assert.ok(!/learn_lessons_pipeline|learn_lessons_roots|learn-lessons-roots/.test(SOURCE.replace(/\/\*[\s\S]*?\*\//, '')));
  assert.ok(!/\brequire\(|\bimport\(|child_process|node:fs/.test(SOURCE));
  const code = SOURCE.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  assert.equal((code.match(/\bagent\(/g) || []).length, 3, 'three agent() sites: triage, re-ask and refute');
});

test('the check sees only verdicts finalize cannot prove, as slim rows; wiki-new and wiki-append pass upheld unchecked', async () => {
  const kinds = { 1: 'wiki-new', 2: 'wiki-append', 3: 'discard', 4: 'script-edit' };
  const batches = payloads(1, 4, 5000);
  const { result, calls } = await run({ batches, verdictFor: (id) => kinds[id.split('-').pop()] });
  const refute = calls.filter((c) => c.opts.label.startsWith('refute'));
  assert.equal(refute.length, 1);
  const checked = [...new Set([...refute[0].brief.matchAll(/"id":"([^"]+)"/g)].map((m) => m[1]))].sort();
  assert.deepEqual(checked, ['l1-3', 'l1-4']);
  assert.ok(!refute[0].brief.includes('x'.repeat(301)), 'the check gets an excerpt, never the full body');
  assert.equal(result.batches[0].status, 'refuted');
});

test('the triage and refute briefs both carry and name a lesson prior_art', async () => {
  const line = 'coordinator/docs/wiki/t-tripwires/x.md: the rule line';
  const batches = [{ batch_id: 'b1', lessons: [{ id: 'l1-1', body: 'x', prior_art: [line] }] }];
  const { calls } = await run({ batches });
  for (const call of calls) {
    assert.ok(call.brief.includes(line), call.opts.label);
    assert.ok(call.brief.replaceAll('"prior_art":', '').includes('prior_art'), call.opts.label);
  }
  assert.equal(calls.length, 2);
});

test('a batch whose verdicts are all finalize-proven makes no refute call', async () => {
  const { result, calls } = await run({ batches: payloads(1, 3), verdictFor: () => 'wiki-new' });
  assert.equal(calls.filter((c) => c.opts.label.startsWith('refute')).length, 0);
  assert.equal(result.batches[0].status, 'refuted');
  assert.equal(result.counts.answered, 3);
});

const A = '2026-12-01-alpha-probe-aaaaaaaaaaaa';
const B = '2026-12-01-beta-sweep-bbbbbbbbbbbb';
const B_ALTERED = '2026-12-01-beta-sweeping-bbbbbbbbbbbb';
const TWIN_1 = '2026-12-01-twin-one-cccccccccccc';
const TWIN_2 = '2026-12-01-twin-two-cccccccccccc';
const named = (ids) => [{ batch_id: 'b1', lessons: ids.map((id) => ({ id, title: `title of ${id}`, body: `body of ${id}` })) }];
const only = (label, rows) => (l) => (l === label ? rows : undefined);

test('an altered id is repaired, an omitted one is asked for once more, and the return holds no lesson id', async () => {
  const { result, calls } = await run({
    batches: named([A, B]),
    answer: only('triage-1', [row(B_ALTERED)]),
    prepared: { run_dir: '/run' },
  });
  assert.deepEqual(labels(calls), ['triage-1', 'reask-1', 'refute-1']);
  assert.deepEqual(idsIn(calls[1].brief), [A], 'the re-ask carries only the omitted lesson');
  assert.equal(calls[1].opts.phase, 'triage');
  assert.deepEqual(calls[1].opts.schema, SCHEMA);
  assert.deepEqual(idsIn(calls[2].brief).sort(), [A, B]);
  assert.ok(calls[2].brief.includes(`"id":"${B}","title":"title of ${B}","excerpt":"body of ${B}"`));
  assert.deepEqual(result.counts, { lessons: 2, answered: 2, repaired: 1, rejected: 0, reasked: 1, unanswered: 0 });
  assert.equal(result.results_path, '/run/synth-results.json');
  assert.deepEqual(result.budget_ledger.by_call.map((c) => [c.label, c.measured]), [['triage-1', true], ['reask-1', true], ['refute-1', true]]);
  assert.equal(result.budget_ledger.by_call.reduce((n, c) => n + c.charged, 0), result.budget_ledger.spent);
  assert.ok(!/alpha-probe|beta-sweep/.test(JSON.stringify(result)));
});

test('nothing missing means no re-ask; an exact row beats an altered one', async () => {
  const { result, calls } = await run({ batches: named([A, B]), answer: only('triage-1', [row(A), row(B), row(B_ALTERED)]) });
  assert.deepEqual(labels(calls), ['triage-1', 'refute-1']);
  assert.deepEqual(result.counts, { lessons: 2, answered: 2, repaired: 0, rejected: 1, reasked: 0, unanswered: 0 });
  assert.equal(result.results_path, null);
});

test('contested lessons stay out of the re-ask: a shared suffix and two claims on one lesson', async () => {
  const shared = await run({
    batches: named([A, TWIN_1, TWIN_2]),
    answer: only('triage-1', [row('2026-12-01-twin-cccccccccccc')]),
  });
  assert.deepEqual(idsIn(shared.calls[1].brief), [A]);
  assert.deepEqual(shared.result.counts, { lessons: 3, answered: 1, repaired: 0, rejected: 1, reasked: 1, unanswered: 2 });

  const twice = await run({ batches: named([A, B]), answer: only('triage-1', [row(A), row(B), row(B)]) });
  assert.deepEqual(labels(twice.calls), ['triage-1', 'refute-1']);
  assert.deepEqual(idsIn(twice.calls[1].brief), [A]);
  assert.deepEqual(twice.result.counts, { lessons: 2, answered: 1, repaired: 0, rejected: 2, reasked: 0, unanswered: 1 });
});

test('a re-ask answering an id it was not asked for is rejected, and a second omission is not asked again', async () => {
  const { result, calls } = await run({
    batches: named([A, B]),
    answer: (l) => (l === 'triage-1' ? [row(B)] : l === 'reask-1' ? [row(B)] : undefined),
  });
  assert.deepEqual(labels(calls), ['triage-1', 'reask-1', 'refute-1']);
  assert.deepEqual(result.counts, { lessons: 2, answered: 1, repaired: 0, rejected: 1, reasked: 1, unanswered: 1 });
});

test('a triage with no resolved row and a silent re-ask makes no refute call', async () => {
  const { result, calls } = await run({ batches: named([A]), answer: () => [] });
  assert.deepEqual(labels(calls), ['triage-1', 'reask-1']);
  assert.equal(result.batches[0].status, 'refuted');
  assert.equal(result.counts.unanswered, 1);
});

test('refute rows resolve strictly: two claims on one lesson are both rejected', async () => {
  const upheld = (id) => ({ id, verdict: 'upheld', reason: 'r' });
  const { result } = await run({ batches: named([A, B]), answer: only('refute-1', [upheld(A), upheld(B), upheld(B_ALTERED)]) });
  assert.equal(result.counts.rejected, 2);
  assert.equal(result.counts.repaired, 0);
});

// The re-ask reservation: spend after triage, then the pieces the gate must hold back.
async function reaskSizes(batches) {
  const { result, calls } = await run({ budget: 600000, batches, usage: () => undefined, answer: only('triage-1', [row(A)]) });
  const [triage, reask, refute] = result.budget_ledger.by_call;
  assert.deepEqual(labels(calls).slice(0, 3), ['triage-1', 'reask-1', 'refute-1']);
  return { spent: triage.charged, reask: reask.projected, refute: refute.projected };
}

test('a re-ask is admitted only when twice its projection fits beside the refute; refused, the batch is still refuted', async () => {
  const batches = named([A, B]);
  const s = await reaskSizes(batches);
  const probe = { batches, usage: () => undefined, answer: only('triage-1', [row(A)]) };

  const tight = await run({ ...probe, budget: s.spent + s.reask + s.refute + 150 });
  assert.deepEqual(labels(tight.calls), ['triage-1', 'refute-1']);
  assert.deepEqual(tight.result.budget_ledger.refused.map((r) => [r.label, r.projected]), [['reask-1', s.reask]]);
  assert.equal(tight.result.batches[0].status, 'refuted');
  assert.equal(tight.result.counts.reasked, 0);

  const roomy = await run({ ...probe, budget: s.spent + 2 * s.reask + s.refute + 150 });
  assert.deepEqual(labels(roomy.calls), ['triage-1', 'reask-1', 'refute-1']);
});

test('a re-ask is refused to keep a later batch its triage', async () => {
  const one = named([A, B]);
  const two = [...one, { batch_id: 'b2', lessons: lessons('l2', 4, 4000) }];
  const s = await reaskSizes(one);
  const budget = s.spent + 2 * s.reask + s.refute + 150;
  const { result, calls } = await run({ budget, batches: two, usage: () => undefined, answer: only('triage-1', [row(A)]) });
  assert.deepEqual(labels(calls).slice(0, 2), ['triage-1', 'refute-1']);
  assert.equal(result.budget_ledger.refused[0].label, 'reask-1');
});
