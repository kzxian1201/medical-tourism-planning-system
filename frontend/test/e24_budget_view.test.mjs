// frontend/test/e24_budget_view.test.mjs
// E-2.4 Budget Lite presentation. The final plan must never show a made-up or
// complete-looking total: the backend says whether the estimate is complete
// (budget_status) and where each amount comes from (value_class); the page shows
// exactly that. fixtures/e24_backend_proposals.json is FinalProposal JSON produced
// by the real backend budget code (E-2.2), so these tests also check that frontend
// and backend agree.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { planView, FinalizedPlanDisplay, fixture } from './support/ui.mjs';

const { toPlanView, toBudgetView, BUDGET_UNKNOWN, VALUE_CLASS_LABELS } = planView;
const backend = fixture('e24_backend_proposals.json');
const render = (plan) => renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan, onReset: () => {} }));
const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');

const proposal = (financial_summary, total_estimated_budget = null) => ({
  document_title: 'Plan', status: 'plan_finalized', medical_plan: {}, flights: {}, accommodation: {}, logistics: {},
  financial_summary, total_estimated_budget, next_steps: [], disclaimer: '',
});

test('E24-01 incomplete backend estimate: labelled as known costs so far, never as a total', () => {
  const view = toPlanView(backend.incomplete_myr_hotel);
  assert.equal(view.budget.complete, false);
  assert.equal(view.budget.statusLabel, 'Incomplete estimate');
  assert.equal(view.budget.headlineLabel, 'Known costs so far (incomplete)');
  assert.equal(view.budget.headline, 'USD 10,500');
  assert.equal(view.total, view.budget.headline);
});

test('E24-02 the return flight and other uncounted parts are listed as missing', () => {
  const { missing } = toPlanView(backend.incomplete_myr_hotel).budget;
  assert.ok(missing.includes('Return flight (the flight search is one-way)'));
  assert.ok(missing.includes('Outbound flight'));        // its currency was not stated
  assert.ok(missing.includes('Accommodation'));          // MYR, not converted
});

test('E24-03 components keep their own currency; a MYR hotel is shown in MYR and not counted', () => {
  const hotel = toPlanView(backend.incomplete_myr_hotel).budget.lines.find((l) => l.label === 'Accommodation');
  assert.equal(hotel.amount, 'MYR 4,750');               // 19 nights x 250 MYR
  assert.equal(hotel.counted, false);
  assert.match(hotel.note, /not converted/);
});

test('E24-04 an amount without a stated currency is shown as reported, with no currency', () => {
  const flight = toPlanView(backend.incomplete_myr_hotel).budget.lines.find((l) => l.label === 'Outbound flight');
  assert.equal(flight.amount, '250 (currency not stated)');
  assert.equal(flight.counted, false);
});

test('E24-05 model-reported amounts are labelled unverified; nothing is labelled verified', () => {
  const lines = toPlanView(backend.incomplete_myr_hotel).budget.lines;
  const treatment = lines.find((l) => l.label === 'Treatment');
  assert.equal(treatment.source, 'Reported by the planning assistant · not verified');
  assert.equal(treatment.amount, 'USD 9,000 – 12,000');
  assert.ok(lines.every((l) => !/(^|[^n])verified/i.test(l.source.replace('not verified', ''))));
});

test('E24-06 over budget on known costs: said plainly', () => {
  const { budget } = toPlanView(backend.over_budget);
  assert.equal(budget.comparison, 'The known costs alone already exceed your budget of USD 3,000.');
});

test('E24-07 incomplete and under budget so far: not called within budget', () => {
  assert.equal(toPlanView(backend.incomplete_myr_hotel).budget.comparison,
    'Not yet comparable with your budget of USD 20,000: the estimate is incomplete.');
});

test('E24-08 no counted amount: "Not known yet", never USD 0', () => {
  const view = toPlanView(proposal({ budget_status: 'incomplete', estimated_total: null, components: [],
    missing_components: ['medical', 'flight', 'accommodation', 'return flight'] }));
  assert.equal(view.budget.headline, BUDGET_UNKNOWN);
  assert.equal(view.budget.headlineLabel, 'Total not available');
  assert.doesNotMatch(render(view && proposal({ budget_status: 'incomplete' })), /USD 0\b/);
});

test('E24-09 only an explicit "complete" status makes a complete estimate', () => {
  const complete = toBudgetView(proposal({ budget_status: 'complete', within_budget: true,
    budget_range: { min: 5000, max: 5000, currency: 'USD' } }, { amount: 4000, currency: 'USD' }));
  assert.equal(complete.complete, true);
  assert.equal(complete.headlineLabel, 'Indicative total (not a quote)');
  assert.equal(complete.comparison, 'Within your budget of USD 5,000.');

  // A plan from before E-2 (no status) is not presented as complete.
  const old = toBudgetView(proposal({}, { amount: 4200, currency: 'USD' }));
  assert.equal(old.complete, false);
  assert.equal(old.statusLabel, 'Completeness not recorded');
  assert.equal(old.headlineLabel, 'Known costs so far (incomplete)');
});

test('F1-01 a plan saved before E-2 (no status) with a 0 total shows "Not known yet", not USD 0', () => {
  const legacy = proposal({ currency: 'USD', components: [], estimated_total: { amount: 0, currency: 'USD' }, notes: [] },
    { amount: 0, currency: 'USD' });
  const budget = toBudgetView(legacy);
  assert.equal(budget.headline, BUDGET_UNKNOWN);
  assert.equal(budget.headlineLabel, 'Total not available');
  assert.equal(budget.statusLabel, 'Completeness not recorded');      // disclosure kept
  assert.equal(budget.complete, false);
  assert.doesNotMatch(render(legacy), /USD 0\b/);
});

test('F1-02 with an explicit "incomplete" status a counted 0 is real and shown', () => {
  const budget = toBudgetView(proposal({ budget_status: 'incomplete', estimated_total: { amount: 0, currency: 'USD' } },
    { amount: 0, currency: 'USD' }));
  assert.equal(budget.headline, 'USD 0');
  assert.equal(budget.headlineLabel, 'Known costs so far (incomplete)');
  assert.equal(budget.statusLabel, 'Incomplete estimate');
});

test('F1-03 an explicit "complete" estimate is shown as before, including a real 0', () => {
  for (const amount of [4000, 0]) {
    const budget = toBudgetView(proposal({ budget_status: 'complete' }, { amount, currency: 'USD' }));
    assert.equal(budget.headline, `USD ${amount.toLocaleString()}`);
    assert.equal(budget.headlineLabel, 'Indicative total (not a quote)');
    assert.equal(budget.statusLabel, 'Complete estimate');
  }
});

test('F1-04 a plan saved before E-2 with a non-zero total keeps its incomplete display', () => {
  const budget = toBudgetView(proposal({}, { amount: 4200, currency: 'USD' }));
  assert.equal(budget.headline, 'USD 4,200');
  assert.equal(budget.headlineLabel, 'Known costs so far (incomplete)');
  assert.equal(budget.statusLabel, 'Completeness not recorded');
});

test('E24-10 a KB seed range is labelled as seed data with its date, not as a quote', () => {
  const line = toBudgetView(proposal({ budget_status: 'incomplete', components: [{
    category: 'medical', value_class: 'seed_range', counted_in_total: true, source_date: '2024-05-22',
    estimated_cost: { amount: 13000, currency: 'USD' }, cost_range: { min: 10000, max: 16000, currency: 'USD' },
  }] })).lines[0];
  assert.equal(line.source, `${VALUE_CLASS_LABELS.seed_range} (2024-05-22)`);
  assert.equal(line.amount, 'USD 10,000 – 16,000');
});

test('E24-11 the rendered final page shows the status, missing parts and sources', () => {
  const html = render(backend.incomplete_myr_hotel);
  for (const s of ['Known costs so far (incomplete)', 'Incomplete estimate', 'Budget Estimate',
    'Return flight (the flight search is one-way)', 'not in the total', 'not verified', 'MYR 4,750']) {
    assert.ok(html.includes(s), s);
  }
  assert.ok(!html.includes('Total Estimated Budget'));
});

test('E24-12 malformed budget data never throws and never invents an amount', () => {
  for (const fs of [null, 7, 'x', [], { components: 'x', notes: 5, missing_components: [1, null, 'flight'] },
    { components: [null, 3, { category: 'flight', estimated_cost: { amount: 'NaN', currency: 'USD' } }] }]) {
    const view = toPlanView(proposal(fs, { amount: 'lots', currency: 'USD' }));
    assert.equal(view.budget.headline, BUDGET_UNKNOWN);
    assert.ok(view.budget.lines.every((l) => l.amount === 'Unknown'));
    render(proposal(fs));
  }
});

test('E24-13 legacy saved plans keep their old view', () => {
  const view = toPlanView({ total_estimated_budget_usd: 4200, itinerary_details: {} });
  assert.equal(view.budget, null);
  assert.equal(view.total, 'USD 4,200');
});

test('E24-14 the generated contract lets the total be null and carries the budget status', () => {
  const ts = read('types/generated/contract.ts');
  assert.match(ts, /total_estimated_budget: Money \| null;/);
  assert.match(ts, /budget_status: BudgetStatus \| null;/);
  assert.match(ts, /missing_components: string\[\];/);
});
