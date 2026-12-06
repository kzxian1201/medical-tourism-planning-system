// frontend/test/p4_composer_route.test.mjs
// Phase 4 regression: what the Concierge composer sends at each kind of pause.
// The budget stop (medical step, no options) used to send typed text as a logistics redo,
// which the backend refuses (REDO_AT_BUDGET_STOP). The composer is now closed there; the
// travel and logistics "missing details" pauses keep their redo, and free text never
// becomes a choice at a pause with options.
import { test } from 'node:test';
import assert from 'node:assert/strict';

const { composerRoute, composerPayload, isEmptyPause } = await import('../lib/composerRoute.ts');

const pause = (planning_type, output = [], extra = {}) => ({ planning_type, output, ...extra });
const option = { id: 'x', name: 'Option' };

test('P4-CR1 no pause: an ordinary message, not a resume', () => {
  assert.deepEqual(composerRoute(null), { kind: 'message' });
  assert.deepEqual(composerPayload(composerRoute(null), 'Knee replacement in KL'),
    { userInput: 'Knee replacement in KL', isResume: false });
});

test('P4-CR2 budget stop: composer closed, nothing is sent (never a logistics redo)', () => {
  const stop = pause('medical_plans', [], { message: "The budget on your profile can't be used." });
  const route = composerRoute(stop);
  assert.deepEqual(route, { kind: 'closed', reason: 'budget' });
  assert.equal(composerPayload(route, 'my budget is 5000'), null);
});

test('P4-CR3 a pause with options never takes free text as a choice', () => {
  for (const type of ['medical_plans', 'travel_arrangements', 'travel_logistics']) {
    const route = composerRoute(pause(type, [option]));
    assert.deepEqual(route, { kind: 'closed', reason: 'choose' }, type);
    assert.equal(composerPayload(route, 'pick the first one'), null, type);
  }
});

test('P4-CR4 travel missing details: redo of travel_dept with the text (payload unchanged)', () => {
  const route = composerRoute(pause('travel_arrangements'));
  assert.deepEqual(route, { kind: 'redo', target_node: 'travel_dept' });
  assert.deepEqual(JSON.parse(composerPayload(route, 'Flying from Kota Kinabalu').userInput),
    { type: 'redo', target_node: 'travel_dept', supplemental_input: 'Flying from Kota Kinabalu' });
  assert.equal(composerPayload(route, 'x').isResume, true);
});

test('P4-CR5 logistics missing needs: redo of logistics_dept with the text (payload unchanged)', () => {
  const route = composerRoute(pause('travel_logistics', null));
  assert.deepEqual(route, { kind: 'redo', target_node: 'logistics_dept' });
  assert.deepEqual(JSON.parse(composerPayload(route, 'Halal food').userInput),
    { type: 'redo', target_node: 'logistics_dept', supplemental_input: 'Halal food' });
});

test('P4-CR6 empty means no options: null or []', () => {
  assert.equal(isEmptyPause(pause('travel_logistics', null)), true);
  assert.equal(isEmptyPause(pause('travel_logistics', [])), true);
  assert.equal(isEmptyPause(pause('travel_logistics', [option])), false);
  assert.equal(isEmptyPause(null), false);
});

// 2026-12-06: the IC-2 city stop is a medical-step stop (medical_stop 'city_mismatch'). It used to arrive as an
// empty travel pause, so typed text went out as a travel redo for a trip with no treatment.
test('P4-CR7 city stop: composer closed with its own reason, nothing is sent (never a travel redo)', () => {
  const stop = pause('medical_plans', [], { medical_stop: 'city_mismatch', message: 'No proposed clinic is in Kuala Lumpur.' });
  const route = composerRoute(stop);
  assert.deepEqual(route, { kind: 'closed', reason: 'city' });
  assert.equal(composerPayload(route, 'Johor Bahru is fine, continue'), null);
});

test('P4-CR8 budget stop with its marker, and an older medical stop without one, both stay the budget reason', () => {
  assert.deepEqual(composerRoute(pause('medical_plans', [], { medical_stop: 'budget' })), { kind: 'closed', reason: 'budget' });
  assert.deepEqual(composerRoute(pause('medical_plans', [], { medical_stop: null })), { kind: 'closed', reason: 'budget' });
});

test('P4-CR9 a medical stop marker never opens the composer, even with options present', () => {
  const route = composerRoute(pause('medical_plans', [option], { medical_stop: 'city_mismatch' }));
  assert.deepEqual(route, { kind: 'closed', reason: 'choose' });
});
