// frontend/test/e5b_b1_disclosure.test.mjs
// E-5B B1: demo-mode disclosure.
// - Global: the service-mode banner follows the backend's /health only. Demo shows a
//   persistent banner; an unknown or unreachable service is shown as unknown, never
//   as live; live shows nothing.
// - Item level: flight, hotel, logistics and budget amounts from synthetic items are
//   labelled synthetic; a missing value is Unknown, never synthetic; items without
//   is_mock_data are not labelled synthetic.
// - Final plan: a demo-specific disclaimer when any part of the plan is synthetic.
// Real workflow output: fixtures/e5a_demo_workflow.json (E-5A). Presentation only:
// the backend's amounts, value classes and totals are shown unchanged.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { readFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { planView, FinalizedPlanDisplay, renderCards, fixture } from './support/ui.mjs';

const serviceMode = await import('../lib/serviceMode.ts');
const { ServiceModeBannerView } = await import('../components/layouts/ServiceModeBanner.tsx');
const { parseHealth, fetchServiceMode, SERVICE_MODE_TEXT } = serviceMode;
const { toOptionCard, toPlanView, SOURCE_LABELS, AMOUNT_LABELS, VALUE_CLASS_LABELS, DEMO_PLAN_DISCLAIMER } = planView;

const demo = fixture('e5a_demo_workflow.json');
const nonDemo = fixture('e4_backend_catalogue.json').proposal;
const banner = (mode) => renderToStaticMarkup(React.createElement(ServiceModeBannerView, { mode }));
const renderPlan = (plan) => renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan, onReset: () => {} }));
const value = (rows, label) => rows?.find((r) => r.label === label)?.value;
const line = (view, label) => view.budget.lines.find((l) => l.label === label);
const HEALTH_DEMO = { status: 'ok', environment: 'dev', components: {}, demo_mode: true, scenario_id: 'gocare-demo-jakarta-kl-knee-v1' };

// ---------------------------------------------------------------------------
// Global service-mode banner
// ---------------------------------------------------------------------------

test('B1-01 /health decides the mode: only an explicit ready answer is demo or live', () => {
  assert.deepEqual(parseHealth(HEALTH_DEMO), { state: 'demo', scenarioId: 'gocare-demo-jakarta-kl-knee-v1' });
  assert.deepEqual(parseHealth({ ...HEALTH_DEMO, demo_mode: false, scenario_id: null }), { state: 'live' });
  for (const body of [null, 'ok', [], {}, { status: 'initializing', demo_mode: null },
    { status: 'initializing', demo_mode: true }, { status: 'ok' }, { status: 'ok', demo_mode: null },
    { status: 'ok', demo_mode: 'true' }, { status: 'ok', demo_mode: 1 }, { status: 'error', demo_mode: false }]) {
    assert.deepEqual(parseHealth(body), { state: 'unknown' }, JSON.stringify(body));
  }
});

test('B1-02 an unreachable, failing or slow service is unknown, never live', async () => {
  const reject = async () => { throw new TypeError('Failed to fetch'); };
  const status500 = async () => ({ ok: false, json: async () => HEALTH_DEMO });
  const notJson = async () => ({ ok: true, json: async () => { throw new SyntaxError('bad json'); } });
  const hang = (_url, { signal }) => new Promise((_, rejectFn) => signal.addEventListener('abort', () => rejectFn(new Error('aborted'))));
  for (const fetchImpl of [reject, status500, notJson]) {
    assert.deepEqual(await fetchServiceMode('http://127.0.0.1:8000', fetchImpl), { state: 'unknown' });
  }
  assert.deepEqual(await fetchServiceMode('http://127.0.0.1:8000', hang, 20), { state: 'unknown' });
  const seen = [];
  const ok = async (url) => { seen.push(url); return { ok: true, json: async () => HEALTH_DEMO }; };
  assert.equal((await fetchServiceMode('http://127.0.0.1:8000/', ok)).state, 'demo');
  assert.deepEqual(seen, ['http://127.0.0.1:8000/health']);
});

test('B1-03 the banner: demo is persistent and explicit, unknown is shown, live shows nothing', () => {
  const demoHtml = banner({ state: 'demo', scenarioId: 'gocare-demo-jakarta-kl-knee-v1' });
  assert.ok(demoHtml.includes(SERVICE_MODE_TEXT.demo) && demoHtml.includes('gocare-demo-jakarta-kl-knee-v1'));
  assert.ok(demoHtml.includes('data-service-mode="demo"') && demoHtml.includes('sticky'));
  const unknownHtml = banner({ state: 'unknown' });
  assert.ok(unknownHtml.includes(SERVICE_MODE_TEXT.unknown) && unknownHtml.includes('data-service-mode="unknown"'));
  assert.ok(banner({ state: 'checking' }).includes(SERVICE_MODE_TEXT.checking));
  assert.equal(banner({ state: 'live' }), '');
});

test('B1-04 the banner is mounted for every page and depends on nothing but the service mode', () => {
  const app = readFileSync(new URL('../pages/_app.tsx', import.meta.url), 'utf8');
  assert.match(app, /<ServiceModeBanner backendUrl=\{backendUrl\} \/>/);
  // Rendered above the layout, outside any page or auth-page branch.
  assert.ok(app.indexOf('<ServiceModeBanner') < app.indexOf('<MainLayout'));
  // Its only input is the mode: item metadata cannot hide it.
  assert.deepEqual(Object.keys(ServiceModeBannerView({ mode: { state: 'demo', scenarioId: null } }).props), ['role', 'data-service-mode', 'className', 'children']);
});

// ---------------------------------------------------------------------------
// Item-level labels on option cards
// ---------------------------------------------------------------------------

test('B1-05 synthetic flight and hotel cards say so; a missing price is Unknown, not synthetic', () => {
  const cards = Object.fromEntries(demo.travel_cards.output.map((o, i) => [o.id, toOptionCard(o, i)]));
  for (const id of ['demo-fl-1', 'demo-fl-2', 'demo-htl-1', 'demo-htl-2']) {
    assert.equal(value(cards[id].sources, 'Source'), SOURCE_LABELS.synthetic, id);
  }
  assert.equal(value(cards['demo-fl-1'].sources, 'Price'), AMOUNT_LABELS.synthetic);
  assert.equal(value(cards['demo-fl-2'].sources, 'Price'), AMOUNT_LABELS.unknown);
  assert.equal(value(cards['demo-htl-1'].sources, 'Price'), AMOUNT_LABELS.synthetic);
  assert.equal(value(cards['demo-htl-2'].sources, 'Price'), AMOUNT_LABELS.unknown);
  const html = renderCards(demo.travel_cards);
  assert.equal(html.split('data-sources="flight"').length - 1, 2);
  assert.equal(html.split('data-sources="hotel"').length - 1, 2);
});

test('B1-06 synthetic logistics cards say so; they carry no price, so the price is Unknown', () => {
  for (const [i, item] of demo.logistics_cards.output.entries()) {
    const card = toOptionCard(item, i);
    assert.equal(value(card.sources, 'Source'), SOURCE_LABELS.synthetic, item.id);
    assert.equal(value(card.sources, 'Price'), AMOUNT_LABELS.unknown, item.id);
  }
  assert.equal(renderCards(demo.logistics_cards).split('data-sources="logistics"').length - 1, 2);
});

test('B1-07 items without is_mock_data true are never labelled synthetic', () => {
  const flight = { id: 'fl-1', airline_names: 'AirAsia', segments: [], total_cost: { amount: 250, currency: 'USD' } };
  const hotel = { id: 'h-1', name: 'Inn', cost_per_night: { amount: 60, currency: 'USD' } };
  for (const provenance of [undefined, null, {}, { is_mock_data: false }, { is_mock_data: 'true' }, { is_mock_data: 1 }]) {
    assert.equal(toOptionCard({ ...flight, provenance }, 0).sources, undefined, JSON.stringify(provenance));
    assert.equal(toOptionCard({ ...hotel, provenance }, 0).sources, undefined, JSON.stringify(provenance));
    assert.equal(toOptionCard({ id: 'svc', name: 'Taxi', provenance }, 0).sources, undefined);
  }
  assert.equal(toOptionCard({ id: 'svc', name: 'Taxi', is_mock_data: false }, 0).sources, undefined);
});

// ---------------------------------------------------------------------------
// Budget wording
// ---------------------------------------------------------------------------

test('B1-08 budget amounts from synthetic items are synthetic; unknown and system estimates keep their labels', () => {
  const view = toPlanView(demo.proposal);
  assert.equal(line(view, 'Treatment').source, AMOUNT_LABELS.synthetic);
  assert.equal(line(view, 'Outbound flight').source, AMOUNT_LABELS.synthetic);
  assert.equal(line(view, 'Accommodation').source, AMOUNT_LABELS.synthetic);
  assert.equal(line(view, 'Local transport & transfers').source, VALUE_CLASS_LABELS.system_estimate);
  assert.equal(line(view, 'Travel insurance').source, AMOUNT_LABELS.unknown);
});

test('B1-09 an unknown amount stays Unknown even when its item is synthetic', () => {
  const view = toPlanView(demo.proposal_unknown_prices);
  for (const label of ['Outbound flight', 'Accommodation']) {
    assert.equal(line(view, label).source, AMOUNT_LABELS.unknown, label);
    assert.equal(line(view, label).amount, 'Unknown', label);
  }
  assert.equal(line(view, 'Treatment').source, AMOUNT_LABELS.synthetic);
});

test('B1-10 the backend budget is shown as it is: amounts, counting, status and totals unchanged', () => {
  for (const plan of [demo.proposal, demo.proposal_unknown_prices]) {
    const view = toPlanView(plan);
    const components = plan.financial_summary.components;
    assert.deepEqual(view.budget.lines.map((l) => l.counted), components.map((c) => c.counted_in_total === true));
    assert.equal(view.budget.complete, false);
    assert.equal(view.budget.statusLabel, 'Incomplete estimate');
    assert.ok(view.budget.missing.some((m) => m.startsWith('Return flight')));
  }
  assert.equal(line(toPlanView(demo.proposal), 'Treatment').amount, 'USD 9,000 – 11,000');
});

test('B1-11 a plan with no synthetic items keeps the assistant-reported wording', () => {
  const view = toPlanView(nonDemo);
  for (const l of view.budget.lines) assert.notEqual(l.source, AMOUNT_LABELS.synthetic, l.label);
  assert.equal(AMOUNT_LABELS.ai, VALUE_CLASS_LABELS.ai_reported_unverified);
  assert.notEqual(AMOUNT_LABELS.synthetic, AMOUNT_LABELS.unknown);
  assert.notEqual(AMOUNT_LABELS.synthetic, AMOUNT_LABELS.ai);
  assert.notEqual(AMOUNT_LABELS.unknown, AMOUNT_LABELS.ai);
});

// ---------------------------------------------------------------------------
// Final plan
// ---------------------------------------------------------------------------

test('B1-12 the final plan shows the demo disclaimer and synthetic sources on every section', () => {
  const view = toPlanView(demo.proposal);
  assert.equal(view.demoNotice, DEMO_PLAN_DISCLAIMER);
  assert.equal(value(view.flight.sources, 'Source'), SOURCE_LABELS.synthetic);
  assert.equal(value(view.hotel.sources, 'Source'), SOURCE_LABELS.synthetic);
  assert.equal(value(view.logistics.sources, 'Source'), SOURCE_LABELS.synthetic);
  const page = renderPlan(demo.proposal);
  assert.ok(page.includes('data-demo-notice') && page.includes(DEMO_PLAN_DISCLAIMER));
  for (const kind of ['medical', 'flight', 'hotel', 'logistics']) assert.ok(page.includes(`data-sources="${kind}"`), kind);
  assert.ok(page.includes(demo.proposal.disclaimer));                   // the backend's own disclaimer is kept
});

test('B1-13 plans without synthetic data, and legacy plans, show no demo disclaimer or synthetic rows', () => {
  for (const plan of [nonDemo, { itinerary_details: { medical: { hospital_name: 'Old Hospital' } } }]) {
    const view = toPlanView(plan);
    assert.equal(view.demoNotice, null);
    assert.deepEqual(view.flight?.sources ?? [], []);
    assert.deepEqual(view.hotel?.sources ?? [], []);
    assert.deepEqual(view.logistics.sources, []);
    assert.ok(!renderPlan(plan).includes('data-demo-notice'));
  }
});
