// frontend/test/e4_catalogue_labels.test.mjs
// E-4 Medical catalogue provenance. Every medical detail on option cards and on the
// final plan says where it comes from. KB seed data is never shown as a quote, model
// output is never shown as verified, and nothing is ever labelled "verified".
// fixtures/e4_backend_catalogue.json: the real backend's medical option payload and
// final proposal (graph run with a fixture knowledge base), so frontend and backend agree.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { planView, FinalizedPlanDisplay, renderCards, fixture } from './support/ui.mjs';

const { toOptionCard, toPlanView, medicalSources, SOURCE_LABELS, AMOUNT_LABELS, MEDICAL_CONFIRM_NOTE } = planView;
const backend = fixture('e4_backend_catalogue.json');
const [kbPlan, aiPlan, syntheticPlan] = backend.medical_cards_payload.output;
const value = (rows, label) => rows.find((r) => r.label === label)?.value;
const KB_DATED = `${SOURCE_LABELS.kb} (seed record dated 2024-07-24, not a verification date)`;
const renderPlan = (plan) => renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan, onReset: () => {} }));

test('E4-01 a plan whose hospital and treatment are in the knowledge base: seed-data labels with the record date', () => {
  const sources = toOptionCard(kbPlan, 0).sources;
  assert.equal(value(sources, 'Facility name'), KB_DATED);
  assert.equal(value(sources, 'Treatment name'), KB_DATED);
  assert.equal(value(sources, 'Estimated cost'), SOURCE_LABELS.estimate);   // the price is the model's, not the KB's
  assert.equal(value(sources, 'Recovery days'), SOURCE_LABELS.recovery);
});

test('E4-02 a plan not in the knowledge base: reported by the planning assistant; missing values are Unknown', () => {
  const sources = toOptionCard(aiPlan, 1).sources;
  assert.equal(value(sources, 'Facility name'), SOURCE_LABELS.ai);
  assert.equal(value(sources, 'Treatment name'), KB_DATED);                     // "Knee replacement" is in the KB
  assert.equal(value(sources, 'Estimated cost'), AMOUNT_LABELS.unknown);           // E-5B B1 amount wording
  assert.equal(value(sources, 'Recovery days'), SOURCE_LABELS.unknown);
});

test('E4-03 synthetic demo data is labelled as such everywhere, even when it matches the KB', () => {
  assert.ok(syntheticPlan.catalogue_match.hospital);                       // matched by name...
  for (const row of toOptionCard(syntheticPlan, 2).sources) {
    // ...but shown as synthetic; an amount says it is not a real price (E-5B B1).
    const expected = row.label === 'Estimated cost' ? AMOUNT_LABELS.synthetic : SOURCE_LABELS.synthetic;
    assert.equal(row.value, expected, row.label);
  }
});

test('E4-04 the model\'s own provenance never raises a label; nothing is labelled verified', () => {
  assert.equal(kbPlan.provenance.source, 'model claims verified registry');
  for (const [i, plan] of backend.medical_cards_payload.output.entries()) {
    const html = renderCards({ ...backend.medical_cards_payload, output: [plan] });
    assert.ok(!html.includes('model claims verified registry'), `${i}`);
    for (const row of toOptionCard(plan, i).sources) {
      assert.doesNotMatch(row.value.replace(/not (clinically )?verified/g, ''), /verified/i, `${i} ${row.label}`);
    }
  }
});

test('E4-05 option cards and the final plan use the same labels for the selected plan', () => {
  const selected = backend.proposal.medical_plan.selected_plan;
  assert.equal(selected.id, kbPlan.id);
  assert.deepEqual(toPlanView(backend.proposal).medical.sources, toOptionCard(kbPlan, 0).sources);
});

test('E4-06 the rendered cards and final page show the sources and the confirmation note', () => {
  const cards = renderCards(backend.medical_cards_payload);
  assert.equal(cards.split('data-sources="medical"').length - 1, 3);
  assert.ok(cards.includes(KB_DATED) && cards.includes(SOURCE_LABELS.synthetic));
  const page = renderPlan(backend.proposal);
  assert.ok(page.includes('data-sources="medical"') && page.includes(KB_DATED));
  assert.ok(page.includes(MEDICAL_CONFIRM_NOTE));
});

test('E4-07 plans stored before E-4 (no catalogue_match) are never shown as KB data', () => {
  const { catalogue_match, ...old } = kbPlan;
  const sources = medicalSources(old);
  assert.equal(value(sources, 'Facility name'), SOURCE_LABELS.ai);
  assert.equal(value(sources, 'Treatment name'), SOURCE_LABELS.ai);
});

test('E4-08 malformed or partial match data falls back to "reported", never to KB', () => {
  for (const match of [null, 'x', 7, [], { hospital: 'Sunway' }, { hospital: { name: '' } }, { hospital: { entity_id: 'h' } }]) {
    assert.equal(value(medicalSources({ ...kbPlan, catalogue_match: match }), 'Facility name'), SOURCE_LABELS.ai, JSON.stringify(match));
  }
  // A record without a valid date keeps the KB label without a date.
  const undated = medicalSources({ ...kbPlan, catalogue_match: { hospital: { name: 'Sunway Medical Centre', last_updated: 'soon' } } });
  assert.equal(value(undated, 'Facility name'), SOURCE_LABELS.kb);
});

test('E4-09 an unknown clinic or treatment name is Unknown, not a default', () => {
  const sources = medicalSources({ clinic_name: 'Unknown', treatment_name: '  ', catalogue_match: kbPlan.catalogue_match });
  assert.equal(value(sources, 'Facility name'), SOURCE_LABELS.unknown);
  assert.equal(value(sources, 'Treatment name'), SOURCE_LABELS.unknown);
  assert.equal(value(medicalSources(null), 'Estimated cost'), AMOUNT_LABELS.unknown);
});

test('E4-10 legacy saved plans say their source was not recorded', () => {
  const view = toPlanView({ itinerary_details: { medical: { hospital_name: 'Old Hospital', procedure_name: 'Knee' } } });
  assert.deepEqual(view.medical.sources, [{ label: 'Source', value: SOURCE_LABELS.legacy }]);
});

test('E4-11 flight and hotel cards are unchanged: no medical source rows; card ids unchanged', () => {
  const flight = { id: 'fl-1', airline_names: 'AirAsia', segments: [], total_cost: { amount: 250, currency: 'USD' } };
  const hotel = { id: 'h-1', name: 'Inn', cost_per_night: { amount: 60, currency: 'USD' } };
  assert.equal(toOptionCard(flight, 0).sources, undefined);
  assert.equal(toOptionCard(hotel, 0).sources, undefined);
  assert.deepEqual(backend.medical_cards_payload.output.map((o, i) => toOptionCard(o, i).id), ['kb-1', 'ai-1', 'syn-1']);
});

test('E4-12 a knowledge-base match is a name match: the label says so, scopes out other details, and the date is not a verification date', () => {
  const sources = toOptionCard(kbPlan, 0).sources;
  assert.deepEqual(sources.map((r) => r.label), ['Facility name', 'Treatment name', 'Estimated cost', 'Recovery days']);
  for (const label of ['Facility name', 'Treatment name']) {
    const text = value(sources, label);
    assert.match(text, /^Name listed in the GoWell MY knowledge base/, label);
    assert.match(text, /other details are not from this record/, label);
    assert.match(text, /seed record dated 2024-07-24, not a verification date/, label);
    assert.doesNotMatch(text, /verified (on|as of)|checked on|last verified|confirmed/i, label);
  }
  assert.match(SOURCE_LABELS.ai, /^Name reported by the planning assistant/);
  // The final page says the match covers names only and other details need confirming.
  const page = renderPlan(backend.proposal);
  assert.ok(MEDICAL_CONFIRM_NOTE.startsWith('Knowledge-base matches cover names only.'));
  assert.ok(page.includes('Knowledge-base matches cover names only.'));
  // The facility description on the card carries no KB label of its own.
  const card = toOptionCard(kbPlan, 0);
  assert.ok(!String(card.description ?? '').includes('knowledge base'));
});
