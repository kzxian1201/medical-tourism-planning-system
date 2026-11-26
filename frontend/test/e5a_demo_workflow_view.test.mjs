// frontend/test/e5a_demo_workflow_view.test.mjs
// E-5A frontend contract: the real demo-mode workflow output, rendered by the real
// mapping layer and components. fixtures/e5a_demo_workflow.json is the backend's own
// output from the shared synthetic scenario (Jakarta -> Kuala Lumpur, knee replacement,
// USD), produced through the FastAPI app with GOCARE_DEMO_MODE=1; the backend test
// test_e5a_workflow.py::test_the_frontend_fixture_is_the_output_of_this_workflow fails
// if the fixture drifts from what the workflow produces.
// This is a rendering contract check, not a browser test.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { planView, FinalizedPlanDisplay, renderCards, fixture } from './support/ui.mjs';

const { toOptionCard, toPlanView, SOURCE_LABELS, AMOUNT_LABELS, RECOVERY_STATUS_LABELS, FALLBACK_MONEY } = planView;
const demo = fixture('e5a_demo_workflow.json');
const renderPlan = (plan) => renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan, onReset: () => {} }));
const CLAIMS = /\b(booked|confirmed|reserved|scheduled|arranged|guaranteed)\b/gi;
const unnegatedClaims = (html) => [...html.matchAll(CLAIMS)]
  .filter((m) => !/(not |no )$/i.test(html.slice(Math.max(0, m.index - 4), m.index)))
  .map((m) => m[0]);

test('E5A-01 the fixture is the shared synthetic scenario', () => {
  assert.equal(demo.scenario, 'gocare-demo-jakarta-kl-knee-v1');
  assert.deepEqual(demo.medical_cards.output.map((o) => o.id), ['demo-med-1', 'demo-med-2']);
  assert.equal(demo.proposal.status, 'plan_finalized');
});

test('E5A-02 every medical detail on the option cards is labelled synthetic, and a missing cost is Unknown', () => {
  for (const [i, option] of demo.medical_cards.output.entries()) {
    const card = toOptionCard(option, i);
    assert.equal(card.id, option.id);
    assert.ok(card.title.includes('(synthetic)'), card.title);
    for (const row of card.sources) {
      // E-5B B1: a missing value is Unknown, never synthetic; a synthetic amount is not a real price.
      const expected = row.label !== 'Estimated cost' ? SOURCE_LABELS.synthetic
        : option.estimated_cost ? AMOUNT_LABELS.synthetic : AMOUNT_LABELS.unknown;
      assert.equal(row.value, expected, `${option.id} ${row.label}`);
    }
  }
  const html = renderCards(demo.medical_cards);
  assert.equal(html.split('data-sources="medical"').length - 1, 2);
  assert.ok(!html.includes(SOURCE_LABELS.kb));                      // nothing claims the knowledge base
});

test('E5A-03 unknown prices on cards are shown as not available, never as zero', () => {
  const byId = Object.fromEntries([...demo.medical_cards.output, ...demo.travel_cards.output]
    .map((o, i) => [o.id, toOptionCard(o, i)]));
  assert.equal(byId['demo-med-2'].price, FALLBACK_MONEY);
  assert.equal(byId['demo-fl-2'].price, FALLBACK_MONEY);
  assert.ok(!byId['demo-htl-2'].price.match(/\b0(\.00)?\b/), byId['demo-htl-2'].price);
  for (const card of Object.values(byId)) assert.doesNotMatch(card.price, /(^|\D)0\.00(\D|$)|\$0(\D|$)/, card.id);
});

test('E5A-04 the travel and logistics cards render with their real ids', () => {
  const travel = renderCards(demo.travel_cards);
  assert.deepEqual(demo.travel_cards.output.map((o, i) => toOptionCard(o, i).id),
    ['demo-fl-1', 'demo-fl-2', 'demo-htl-1', 'demo-htl-2']);
  assert.deepEqual(demo.logistics_cards.output.map((o, i) => toOptionCard(o, i).id), ['demo-svc-1', 'demo-diet-1']);
  assert.ok(travel.includes('Demo Air (synthetic)'));
});

test('E5A-05 the final plan shows the Strict A PASS from the explicit treatment date', () => {
  const view = toPlanView(demo.proposal);
  assert.equal(view.recovery.status, 'pass');
  assert.equal(view.recovery.statusLabel, RECOVERY_STATUS_LABELS.pass);
  const page = renderPlan(demo.proposal);
  assert.ok(page.includes(RECOVERY_STATUS_LABELS.pass));
  assert.ok(page.includes('2026-12-03'));                            // the treatment date, as entered
});

test('E5A-06 the budget stays incomplete; the return flight is listed as missing', () => {
  const { budget } = toPlanView(demo.proposal);
  assert.equal(budget.complete, false);
  assert.equal(budget.statusLabel, 'Incomplete estimate');
  assert.equal(budget.headlineLabel, 'Known costs so far (incomplete)');
  assert.ok(budget.missing.some((m) => m.startsWith('Return flight')));
  assert.match(budget.comparison, /^Not yet comparable/);
  const insurance = budget.lines.find((l) => l.label === 'Travel insurance');
  assert.equal(insurance.amount, 'Unknown');
});

test('E5A-07 unknown fare and hotel rate stay unknown in the final plan, never zero', () => {
  const view = toPlanView(demo.proposal_unknown_prices);
  for (const label of ['Outbound flight', 'Accommodation']) {
    const line = view.budget.lines.find((l) => l.label === label);
    assert.equal(line.amount, 'Unknown', label);
    assert.equal(line.counted, false, label);
  }
  assert.equal(view.flight.cost, FALLBACK_MONEY);
  const page = renderPlan(demo.proposal_unknown_prices);
  // A standalone zero amount only ("10,420.00 USD" is not a zero).
  assert.doesNotMatch(page, /(?<![\d,.])(\$0(\.00)?(?![\d.,])|USD 0(\.00)?(?![\d.,])|0(\.00)? USD)/);
  assert.ok(page.includes('Known costs so far'));
});

test('E5A-08 option cards and the final plan agree on the selected plan and its labels', () => {
  const selected = demo.proposal.medical_plan.selected_plan;
  const card = demo.medical_cards.output.find((o) => o.id === selected.id);
  assert.deepEqual(toPlanView(demo.proposal).medical.sources, toOptionCard(card, 0).sources);
  assert.equal(toPlanView(demo.proposal).medical.facility, card.clinic_name);
});

test('E5A-09 nothing on the final page or the cards claims a booking or confirmation', () => {
  for (const [name, html] of [['plan', renderPlan(demo.proposal)], ['plan-unknown', renderPlan(demo.proposal_unknown_prices)],
    ['medical', renderCards(demo.medical_cards)], ['travel', renderCards(demo.travel_cards)],
    ['logistics', renderCards(demo.logistics_cards)]]) {
    assert.deepEqual(unnegatedClaims(html), [], name);
  }
});
