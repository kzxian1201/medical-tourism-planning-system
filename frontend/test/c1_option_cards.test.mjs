// frontend/test/c1_option_cards.test.mjs
// C1 - option cards (design v2 P0-2, P2-1..P2-3b). Matrix rows C01-C05, R02, N01-N08, N15.
// Rows already covered by R3-A tests (C06, R01, R03, R03w, N04, N08, N16) live in r3a_option_cards.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView, renderCards } from './support/ui.mjs';

const { toOptionCard } = planView;
const fmt = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 0 });
const safe = (item) => { const c = toOptionCard(item, 0); for (const k of ['title', 'price', 'location', 'description']) assert.equal(typeof c[k], 'string', k); return c; };

for (const v of ['ramp', { ramp: true }, 5]) {
  test(`C1-C01 hotel card with accessibility_features ${JSON.stringify(v)}: no throw, string fields`, () => {
    safe({ cost_per_night: null, name: 'Inn', notes: '', accessibility_features: v });
  });
}
test('C1-C02 hotel card with name {en:"Inn"}: title "Hotel name not provided"', () => {
  assert.equal(safe({ cost_per_night: null, name: { en: 'Inn' } }).title, 'Hotel name not provided');
});
test('C1-C03 medical card with clinic_location {city:"KL"}: location ""', () => {
  assert.equal(safe({ clinic_name: 'K', clinic_location: { city: 'KL' } }).location, '');
});
test('C1-C04 medical card with estimated_cost true: price "N/A"', () => {
  assert.equal(safe({ clinic_name: 'K', estimated_cost: true }).price, 'N/A');
});
test('C1-C05 flight card with object airline_names / segments_summary: "Flight" / ""', () => {
  const c = safe({ segments: [], airline_names: { code: 'MH' }, segments_summary: { legs: 2 } });
  assert.deepEqual([c.title, c.location], ['Flight', '']);
});
test('C1-R02 a valid list renders and shows its price', () => {
  const html = renderCards({ planning_type: 'travel_logistics', output: [{ name: 'A', price: 10 }, { name: 'B' }] });
  assert.ok(html.includes(`USD ${fmt(10)}`) && html.includes('>A<') && html.includes('>B<'));
});
test('C1-N01b clinic_name null keeps the fallback id "option-1"', () => {
  assert.equal(toOptionCard({ clinic_name: null }, 0).id, 'option-1');
});
gap('P2-1', 'C1-N02 clinic_name "  " (blank): title "Clinic name not provided"', () => {
  assert.equal(toOptionCard({ clinic_name: '  ' }, 0).title, 'Clinic name not provided');
});
test('C1-N03 clinic_name "Unknown" (backend default) is shown as sent', () => {
  assert.equal(toOptionCard({ clinic_name: 'Unknown' }, 0).title, 'Unknown');
});
test('C1-N05 required_recovery_days 0 (D2): "About 0 days of recovery."', () => {
  assert.equal(toOptionCard({ clinic_name: 'K', required_recovery_days: 0 }, 0).description, 'About 0 days of recovery.');
});
for (const v of ['14', -3, null]) {
  gap('P2-2', `C1-N06 required_recovery_days ${JSON.stringify(v)}: "Recovery time not provided."`, () => {
    assert.equal(toOptionCard({ clinic_name: 'K', required_recovery_days: v }, 0).description, 'Recovery time not provided.');
  });
}
gap('P2-3b', 'C1-N15 hotel card without any price: "N/A" (not "N/A / night")', () => {
  assert.equal(toOptionCard({ name: 'Inn', cost_per_night: null, total_cost_estimate: null }, 0).price, 'N/A');
});
