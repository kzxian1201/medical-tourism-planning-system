// frontend/test/wsd_ui_claims.test.mjs
// WS-D - UI claims denylist and finished-plan state consistency (WS-07 F103-U1..U4 and
// RM-P7-WS07-10; WS-04 RM-P7-WS04-08).
//
// U1  source denylist: no banned overclaim in any frontend source file a user can see.
// U2  rendered denylist: the finished plan, the history card, the footer and the loading
//     spinner never render a banned phrase, and never render "GoCare".
// U3  "Within your budget" only on the backend's within_budget === true for a complete estimate.
// U4  a recovery outcome of "incomplete" (or no check) never renders as passed.
// Plus: the planning disclaimer and the "kept only in this tab" note are always shown, and
// the dead Firestore transaction write path (handleAgentResponse) is gone.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { planView, renderPlan, renderHistory, visibleText, fixture } from './support/ui.mjs';

const { toPlanView, toBudgetView, toRecoveryView, RECOVERY_STATUS_LABELS, RECOVERY_NOT_PASSED_NOTE,
  PLANNING_DISCLAIMER, PLAN_NOT_SAVED_NOTE } = planView;

const ROOT = fileURLToPath(new URL('..', import.meta.url));
// User-visible frontend source. types/generated is produced from the backend and excluded.
const SOURCE_DIRS = ['pages', 'components', 'contexts', 'hooks', 'lib'];
const sourceFiles = (dir) => readdirSync(dir).flatMap((name) => {
  const p = join(dir, name);
  return statSync(p).isDirectory() ? sourceFiles(p) : /\.(tsx?|jsx?)$/.test(name) ? [p] : [];
});
const SOURCES = SOURCE_DIRS.flatMap((d) => sourceFiles(join(ROOT, d)))
  .map((p) => ({ file: relative(ROOT, p).replaceAll('\\', '/'), text: readFileSync(p, 'utf8') }));

// Phrases no frontend file may contain (case-insensitive).
const BANNED = [
  /visa checks?\b/i,                      // no visa check exists
  /\bdestroyed\b/i,                       // account deletion does not delete backend data
  /financial circuit breakers?/i,
  /fly-safe/i,
  /zero-hallucination/i,
  /verified safe|medically approved|medical(ly)? cleared|cleared to fly|safe to fly/i,
  /connected to global medical networks/i,
  /cross-verified|fail-safe/i,
  /browse and load your previously generated/i,
  /recently saved/i,
];
const BRAND_OLD = /GoCare/;
const WITHIN = /within your budget/i;

const offenders = (re, { allow = () => false } = {}) => SOURCES.flatMap(({ file, text }) =>
  text.split(/\r?\n/).map((line, i) => ({ file, n: i + 1, line })).filter(({ line }) => re.test(line) && !allow(line)))
  .map(({ file, n, line }) => `${file}:${n}: ${line.trim()}`);

// ---------------------------------------------------------------------------- U1 source
test('WSD-U1a no banned overclaim phrase in frontend source', () => {
  assert.ok(SOURCES.length > 20, 'source files found');
  for (const re of BANNED) assert.deepEqual(offenders(re), [], String(re));
});

test('WSD-U1b no "GoCare" in frontend source except the display-title rewrite of backend titles', () => {
  const allow = (line) => line.includes('const brandTitle');
  assert.deepEqual(offenders(BRAND_OLD, { allow }), []);
});

test('WSD-U1c "Within your budget" appears once, in planView, behind within_budget === true on a complete estimate', () => {
  const hits = offenders(WITHIN);
  assert.equal(hits.length, 1, hits.join('\n'));
  assert.match(hits[0], /^lib\/planView\.ts:/);
  const src = SOURCES.find((s) => s.file === 'lib/planView.ts').text;
  const at = src.search(/`Within your budget/);
  const guard = src.slice(Math.max(0, at - 200), at);
  assert.match(guard, /if \(summary\.within_budget === true && summary\.budget_status === 'complete' && budget\) \{\s*return $/);
});

test('WSD-U1d finished plans: no dead Firestore transaction write path, and the persistence blocker is documented', () => {
  const ctx = SOURCES.find((s) => s.file === 'contexts/SessionContext.tsx').text;
  assert.doesNotMatch(ctx, /runTransaction/);
  assert.doesNotMatch(ctx, /const handleAgentResponse/);
  assert.match(ctx, /D-A0 \/[\s/]*P7-OD-04/);
  const history = SOURCES.find((s) => s.file === 'pages/plan/history.tsx').text;
  assert.match(history, /Finished plans are not saved here or to your account/);
});

// ---------------------------------------------------------------------------- U2 rendered
const proposal = (over = {}, summary = {}) => ({
  document_title: 'GoCare Itinerary', status: 'plan_finalized',
  medical_plan: { selected_plan: { id: 'm-1', clinic_name: 'KL Ortho', treatment_name: 'Knee', clinic_location: 'KL',
    required_recovery_days: 7, estimated_cost: { min: 3000, max: 3000, currency: 'USD' }, brief_description: null } },
  financial_summary: { budget_status: 'incomplete', components: [], missing_components: ['return flight'], notes: [],
    within_budget: null, budget_range: { min: 5000, max: 5000, currency: 'USD' }, ...summary },
  total_estimated_budget: { amount: 4200, currency: 'USD' },
  flights: null, accommodation: null, logistics: null, medical_recovery: null,
  next_steps: ['Book flights'], disclaimer: 'Not medical advice.', ...over });

const backend = { ...fixture('e3_backend_recovery.json'), ...fixture('e24_backend_proposals.json') };
const fixturePlans = [...Object.entries(backend),
  ['e5a', fixture('e5a_demo_workflow.json').proposal], ['e4', fixture('e4_backend_catalogue.json').proposal]];

test('WSD-U2a rendered finished plans (real backend fixtures) contain no banned phrase', () => {
  for (const [name, plan] of fixturePlans) {
    const t = visibleText(renderPlan(plan));
    for (const re of BANNED) assert.doesNotMatch(t, re, `${name} ${re}`);
  }
});

test('WSD-U2b the frontend never shows "GoCare": a backend "GoCare Itinerary" title is shown as GoWell MY', () => {
  const t = visibleText(renderPlan(proposal()));
  assert.doesNotMatch(t, BRAND_OLD);
  assert.ok(t.startsWith('GoWell MY Itinerary'), t.slice(0, 40));
  assert.ok(t.includes('GoWell MY suggests options only'));
  assert.equal(toPlanView({ document_title: '', status: 'plan_finalized' }).title, 'Your GoWell MY Plan');
  assert.doesNotMatch(visibleText(renderHistory(undefined)), BRAND_OLD);
});

test('WSD-U2c the history card does not imply a stored plan', () => {
  const t = visibleText(renderHistory(undefined));
  assert.ok(t.includes('Status: Finished plan not saved'));
  assert.ok(t.includes('Date not recorded'));
  assert.doesNotMatch(t, /In progress|Recently Saved|View Full Details/);
});

test('WSD-U2d footer and loading spinner: GoWell MY, no security or zero-hallucination claims', async () => {
  const { default: LoadingSpinner } = await import('../components/ui/LoadingSpinner.tsx');
  for (const messageType of ['auth', 'profile-load', 'default', 'medical_dept', undefined]) {
    const t = visibleText(renderToStaticMarkup(React.createElement(LoadingSpinner, { messageType })));
    assert.doesNotMatch(t, /secure|encryption|vault|zero-hallucination|certified|accreditation|clinical safety|Stage:/i, t);
  }
  const footer = SOURCES.find((s) => s.file === 'components/layouts/Footer.tsx').text;
  assert.match(footer, /GoWell MY\. All rights reserved\./);
  const header = SOURCES.find((s) => s.file === 'components/layouts/Header.tsx').text;
  assert.match(header, />GoWell<\/span>\s*<span className="text-white">MY<\/span>/);
});

test('WSD-U2e every finished plan shows the planning disclaimer and the "kept only in this tab" note', () => {
  const legacy = { document_title: 'Old plan', status: 'Plan_Finalized', next_steps: [], disclaimer: '' };
  for (const [name, plan] of [...fixturePlans, ['minimal', proposal()], ['legacy', legacy]]) {
    const html = renderPlan(plan);
    const t = visibleText(html);
    assert.ok(t.includes(PLANNING_DISCLAIMER), name);
    assert.ok(t.includes(PLAN_NOT_SAVED_NOTE), name);
    assert.match(PLANNING_DISCLAIMER, /not medical advice/);
  }
});

// ---------------------------------------------------------------------------- U3 budget
const comparisonOf = (summary) => toBudgetView(proposal({}, summary)).comparison;

test('WSD-U3a "Within your budget" needs within_budget === true on a complete estimate', () => {
  assert.equal(comparisonOf({ budget_status: 'complete', within_budget: true }), 'Within your budget of USD 5,000.');
  for (const within_budget of [null, undefined, false, 'true', 1, {}]) {
    assert.doesNotMatch(comparisonOf({ budget_status: 'complete', within_budget }), WITHIN, String(within_budget));
  }
  // true on an incomplete (or unrecorded) estimate only means the known costs fit so far.
  for (const budget_status of ['incomplete', null, undefined, 'unknown']) {
    const c = comparisonOf({ budget_status, within_budget: true });
    assert.doesNotMatch(c, WITHIN, String(budget_status));
    assert.match(c, /Not yet comparable/);
  }
  // No budget given: nothing to compare with.
  assert.equal(comparisonOf({ budget_status: 'complete', within_budget: true, budget_range: null }),
    'Not checked against a budget.');
});

test('WSD-U3b rendered: budget-OK text and the "complete" status only for the guarded case', () => {
  const ok = renderPlan(proposal({}, { budget_status: 'complete', within_budget: true }));
  assert.ok(visibleText(ok).includes('Within your budget of USD 5,000.'));
  assert.ok(ok.includes('data-budget-status="complete"'));
  for (const summary of [{ budget_status: 'incomplete', within_budget: true }, { budget_status: 'complete', within_budget: null },
    { budget_status: 'incomplete', within_budget: false }]) {
    const html = renderPlan(proposal({}, summary));
    assert.doesNotMatch(visibleText(html), WITHIN, JSON.stringify(summary));
    if (summary.budget_status !== 'complete') assert.ok(html.includes('data-budget-status="not-complete"'));
  }
  for (const [name, plan] of fixturePlans) {
    const s = plan.financial_summary ?? {};
    if (!(s.within_budget === true && s.budget_status === 'complete')) {
      assert.doesNotMatch(visibleText(renderPlan(plan)), WITHIN, name);
    }
  }
});

test('WSD-U3c missing components are listed whenever the estimate is incomplete', () => {
  const t = visibleText(renderPlan(proposal()));
  assert.ok(t.includes('Incomplete estimate'));
  assert.ok(t.includes('Not included yet: Return flight (the flight search is one-way).'));
});

// ---------------------------------------------------------------------------- U4 recovery
const recoveryBox = (html) => {
  const start = html.indexOf('data-recovery-status=');
  return `<div ${html.slice(start, html.indexOf('Medical Procedure', start))}`;
};

test('WSD-U4a recovery "incomplete" is never passed: view flags, label, note', () => {
  const v = toRecoveryView(backend.incomplete.medical_recovery);
  assert.equal(v.status, 'incomplete');
  assert.equal(v.passed, false);
  assert.equal(v.notPassedNote, RECOVERY_NOT_PASSED_NOTE);
  assert.notEqual(v.statusLabel, RECOVERY_STATUS_LABELS.pass);
  assert.equal(toRecoveryView(null).passed, false);
  assert.equal(toRecoveryView({ outcome: 'PASS' }).passed, false);   // only the exact backend value passes
  assert.equal(toRecoveryView(backend.pass.medical_recovery).passed, true);
  assert.equal(toRecoveryView(backend.pass.medical_recovery).notPassedNote, '');
  assert.equal(toRecoveryView(backend.block.medical_recovery).passed, false);
});

test('WSD-U4b rendered "incomplete": no tick, no pass label, no success colour; the not-passed note and gaps are shown', () => {
  const html = renderPlan(backend.incomplete);
  const box = recoveryBox(html);
  assert.ok(box.startsWith('<div data-recovery-status="incomplete"'));
  assert.ok(box.includes('data-recovery-not-passed'));
  assert.ok(visibleText(box).includes(RECOVERY_NOT_PASSED_NOTE));
  assert.doesNotMatch(box, /✓|emerald/);
  assert.ok(!visibleText(box).includes(RECOVERY_STATUS_LABELS.pass));
  const gaps = backend.incomplete.medical_recovery.gaps;
  assert.ok(gaps.length > 0);
  for (const gap of gaps) assert.ok(visibleText(box).includes(gap), gap);
  assert.ok(visibleText(box).includes(backend.incomplete.medical_recovery.message));
});

test('WSD-U4c recovery copy never implies medical clearance; the heading is a trip-date check', () => {
  for (const [name, plan] of fixturePlans) {
    const box = visibleText(recoveryBox(renderPlan(plan)));
    assert.ok(box.startsWith('Trip-date recovery check'), name);
    assert.ok(box.includes('It is not medical clearance or fitness-to-fly advice'), name);
    assert.doesNotMatch(box, /verified safe|medically approved|cleared to fly|safe to fly|fit to fly/i, name);
  }
});
