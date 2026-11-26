// frontend/test/c1_final_plan.test.mjs
// C1 - final plan and history (design v2 P1-1, P1-2, P2-2, P2-3, P2-4, P2-7, P2-8; decisions D3, D4).
// Matrix rows F01-F06, S01-S07, N07, N09-N14, A01-A04, Z01.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView, renderPlan, renderHistory, visibleText } from './support/ui.mjs';

const { toPlanView } = planView;
const fmt = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 0 });
const text = (plan) => visibleText(renderPlan(plan));
const count = (s, sub) => s.split(sub).length - 1;

/** A FinalProposal-shaped plan (only the fields the view reads). */
const proposal = (over = {}) => ({
  document_title: 'Knee replacement plan', status: 'plan_finalized', medical_plan: { selected_plan: {
    clinic_name: 'KL Ortho', treatment_name: 'Knee', clinic_location: 'KL', required_recovery_days: 7,
    estimated_cost: { min: 3000, max: 3000, currency: 'USD' }, brief_description: null } },
  financial_summary: {}, total_estimated_budget: { amount: 4200, currency: 'USD' },
  flights: null, accommodation: null, logistics: null, next_steps: ['Book flights', 'Pack'], disclaimer: 'Not medical advice.',
  ...over });
const hotel = (h) => ({ accommodation: { selected_accommodation: { id: 'h-1', name: 'Inn', location: 'Bukit Bintang',
  city: 'KL', accommodation_type: 'Hotel', cost_per_night: null, total_cost_estimate: null, ...h } } });
const legacy = (over = {}) => ({ document_title: 'MediJourney Itinerary', status: 'Plan_Finalized', next_steps: [], disclaimer: '', ...over });
const NOT_BOOKED = 'Included in plan · not booked';

// P1-1 logistics wording (gap markers removed by Stage 0 DB-2) --------------------------------------------------------------------
test('C1-F01 pickup + SIM suggestions: "Included in plan · not booked" x2, no booking claims', () => {
  const t = text(proposal({ logistics: { plan: { airport_pick_up_details: { mode: 'taxi' }, sim_card_assistance_info: { provider: 'X' } } } }));
  assert.equal(count(t, NOT_BOOKED), 2);
  assert.doesNotMatch(t, /Scheduled|Arranged|✅/);
});
test('C1-F02 no logistics: "Not included" x2, no "Self-arranged", "Not needed", "❌"', () => {
  const t = text(proposal());
  assert.equal(count(t, 'Not included'), 2);
  assert.doesNotMatch(t, /Self-arranged|Not needed|❌/);
});
test('C1-F03 logistics disclaimer line', () => {
  assert.ok(text(proposal()).includes('GoWell MY suggests options only; it does not book or confirm these services.'));
});
test('C1-F04 legacy airportPickupService "yes": "Included in plan · not booked"', () => {
  assert.ok(text(legacy({ localLogistics: { airportPickupService: 'yes' } })).includes(NOT_BOOKED));
});
test('C1-F05 no hotel / no flight: "No hotel selected." / "No flight selected."', () => {
  const t = text(proposal());
  assert.ok(t.includes('No hotel selected.') && t.includes('No flight selected.'));
  assert.doesNotMatch(t, /reserved|pending arrangement/);
});
test('C1-F06 5 statuses x logistics present/absent: no booking words except the exact allowed phrases', () => {
  for (const status of ['plan_finalized', 'needs_review', 'draft', 'blocked', 'failed']) {
    for (const logistics of [null, { plan: { airport_pick_up_details: { mode: 'taxi' }, sim_card_assistance_info: {} } }]) {
      const t = text(proposal({ status, logistics, disclaimer: '' }))
        .replaceAll(NOT_BOOKED, '').replace('it does not book or confirm these services', '');
      assert.doesNotMatch(t, /\b(scheduled|arranged|reserved|confirmed|booked)\b|self-arranged/i, `${status}`);
    }
  }
});

// P1-2 legacy status ---------------------------------------------------------------------------
for (const [label, doc] of [['no status', legacy({ status: undefined })], ['status null', legacy({ status: null })],
                            ['status 7', legacy({ status: 7 })], ['status "  "', legacy({ status: '  ' })]]) {
  gap('P1-2', `C1-S01/S02 legacy ${label}: status "unknown", label "Status not recorded"`, () => {
    const v = toPlanView(JSON.parse(JSON.stringify(doc)));
    assert.deepEqual([v.status, v.statusLabel], ['unknown', 'Status not recorded']);
  });
}
test('C1-S03 legacy "Plan_Finalized" keeps "Plan finalized"', () => {
  assert.equal(toPlanView(legacy()).statusLabel, 'Plan finalized');
});
test('C1-S04 legacy unknown status keeps the underscore fallback', () => {
  assert.equal(toPlanView(legacy({ status: 'on_hold' })).statusLabel, 'on hold');
});
test('C1-S05 the 5 ProposalStatus labels are unchanged', () => {
  const want = { plan_finalized: 'Plan finalized', needs_review: 'Needs your review', draft: 'Incomplete',
                 blocked: 'Not supported', failed: 'Could not be completed' };
  for (const [status, label] of Object.entries(want)) assert.equal(toPlanView(proposal({ status })).statusLabel, label);
});
gap('P1-2', 'C1-S06 history card for a legacy plan without status shows "Status not recorded"', () => {
  assert.ok(visibleText(renderHistory({ document_title: 'old' })).includes('Status: Status not recorded'));
});
test('C1-S07 history card without a final report says the finished plan is not saved', () => {
  assert.ok(visibleText(renderHistory(undefined)).includes('Status: Finished plan not saved'));
});

// P2-2 / P2-3 / P2-4 (D3) ----------------------------------------------------------------------
gap('P2-2', 'C1-N07 legacy medical without recovery_period: view recovery "" (page shows N/A)', () => {
  const v = toPlanView(legacy({ itinerary_details: { medical: { hospital_name: 'KL Ortho', procedure_name: 'Knee' } } }));
  assert.equal(v.medical.recovery, '');
});
gap('P2-3', 'C1-N09 final plan hotel with name "": "Hotel name not provided"', () => {
  assert.ok(text(proposal(hotel({ name: '' }))).includes('Hotel name not provided'));
});
gap('P2-4 (D3)', 'C1-N10 hotel total only: costBasis "total", "Estimated cost: USD 300"', () => {
  const p = proposal(hotel({ total_cost_estimate: { amount: 300, currency: 'USD' } }));
  assert.equal(toPlanView(p).hotel.costBasis, 'total');
  assert.ok(text(p).includes(`Estimated cost: USD ${fmt(300)}`));
});
gap('P2-4 (D3)', 'C1-N11 nightly only: costBasis "per_night", "Estimated nightly rate: USD 60 / night"', () => {
  const p = proposal(hotel({ cost_per_night: { amount: 60, currency: 'USD' } }));
  assert.equal(toPlanView(p).hotel.costBasis, 'per_night');
  assert.ok(text(p).includes(`Estimated nightly rate: USD ${fmt(60)} / night`));
});
gap('P2-4 (D3)', 'C1-N12 no valid price ({amount:"60"} is invalid, D1): costBasis "none", "Estimated cost: N/A"', () => {
  const p = proposal(hotel({ cost_per_night: { amount: '60', currency: 'USD' } }));
  assert.equal(toPlanView(p).hotel.costBasis, 'none');
  assert.ok(text(p).includes('Estimated cost: N/A'));
});
gap('P2-4 (D3)', 'C1-N13 total and nightly both valid: total wins, no nightly line, no computed total', () => {
  const p = proposal(hotel({ total_cost_estimate: { amount: 300, currency: 'USD' }, cost_per_night: { amount: 60, currency: 'USD' } }));
  const t = text(p);
  assert.ok(t.includes(`Estimated cost: USD ${fmt(300)}`));
  assert.ok(!t.includes('nightly'));
  for (const n of [120, 180, 240, 360, 420]) assert.ok(!t.includes(`USD ${fmt(n)}`), `computed ${n}`);
});
gap('P2-4 (D3)', 'C1-N14 legacy estimated_cost_usd 450: costBasis "total", "Estimated cost: USD 450"', () => {
  const p = legacy({ itinerary_details: { accommodations: { hotel_name: 'Inn', location: 'KL', room_type: 'Double', estimated_cost_usd: 450 } } });
  assert.equal(toPlanView(p).hotel.costBasis, 'total');
  assert.ok(text(p).includes(`Estimated cost: USD ${fmt(450)}`));
});

// P2-7 text lists (legacy dietary, next steps) -----------------------------------------------
const dietaryOf = (v) => toPlanView(legacy({ localLogistics: { specificDietaryPreferences: v } })).logistics.dietary;
// Text of the "Dietary Needs" field: between its label and the next section heading (whose icon is 📋).
const dietaryField = (plan) => /Dietary Needs (.*?) 📋 Recommended Next Steps/u.exec(text(plan))[1];
const dietaryShown = (v) => dietaryField(legacy({ localLogistics: { specificDietaryPreferences: v } }));
gap('P2-7', 'C1-A01 legacy "Halal" is kept: dietary ["Halal"], page shows "Halal"', () => {
  assert.deepEqual(dietaryOf('Halal'), ['Halal']);
  assert.equal(dietaryShown('Halal'), 'Halal');
});
test('C1-A01b-1 legacy "" shows "Not specified"', () => assert.equal(dietaryShown(''), 'Not specified'));
gap('P2-7', 'C1-A01b-2 legacy "  " gives [] and "Not specified"', () => {
  assert.deepEqual(dietaryOf('  '), []);
  assert.equal(dietaryShown('  '), 'Not specified');
});
gap('P2-7', 'C1-A01c legacy mixed list keeps only non-blank strings', () => {
  const v = ['Halal', '', '  ', 3, null, { x: 1 }, 'Vegan'];
  assert.deepEqual(dietaryOf(v), ['Halal', 'Vegan']);
  assert.equal(dietaryShown(v), 'Halal, Vegan');
});
test('C1-A01d legacy without the key (the real legacy case) shows "Not specified"', () => {
  assert.equal(dietaryField(legacy({ localLogistics: {} })), 'Not specified');
});
test('C1-A01e legacy localLogistics as the old backend stored it (TravelLogisticsOutput dump) renders', () => {
  const dump = { status: 'success', airport_pick_up_details: { mode: 'taxi' }, local_transport_suggestions: [],
    additional_local_services_suggestions: [], dietary_recommendations: [{ name: 'Halal food court' }],
    sim_card_assistance_info: { provider: 'X' }, leisure_activity_suggestions: [], message: 'ok', error: null };
  const v = toPlanView(legacy({ localLogistics: dump }));
  // P2-9, documented, not fixed. `sources` added by E-5B B1 (legacy plans: none).
  assert.deepEqual(v.logistics, { pickup: false, simCard: false, dietary: [], sources: [] });
  assert.doesNotThrow(() => renderPlan(legacy({ localLogistics: dump })));
});
gap('P2-7', 'C1-A02 proposal without next_steps renders (nextSteps [])', () => {
  const p = proposal(); delete p.next_steps;
  assert.deepEqual(toPlanView(p).nextSteps, []);
  renderPlan(p);
});
gap('P2-7', 'C1-A03 next_steps as a string is kept as one step', () => {
  assert.deepEqual(toPlanView(proposal({ next_steps: 'Call the clinic' })).nextSteps, ['Call the clinic']);
  assert.ok(text(proposal({ next_steps: 'Call the clinic' })).includes('1. Call the clinic'));
});
gap('P2-7', 'C1-A04 next_steps ["a", 3, null, "b"] keeps ["a","b"]', () => {
  assert.deepEqual(toPlanView(proposal({ next_steps: ['a', 3, null, 'b'] })).nextSteps, ['a', 'b']);
});

// P2-8 (D4) -------------------------------------------------------------------------------------
for (const plan of [null, 'x', 5]) {
  gap('P2-8 (D4)', `C1-Z01 plan ${JSON.stringify(plan)}: "This plan could not be displayed." with "New Plan"`, () => {
    const t = text(plan);
    assert.ok(t.includes('This plan could not be displayed.') && t.includes('New Plan'));
  });
}
