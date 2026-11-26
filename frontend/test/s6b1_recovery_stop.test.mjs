// frontend/test/s6b1_recovery_stop.test.mjs
// S6-B1 F2 - a travel pause stopped by the deterministic medical recovery check
// (InterruptPayload.recovery_stop) shows no generic Regenerate/retry action, only the
// recovery message. Every ordinary pause keeps Regenerate. A recovery BLOCK arrives as
// a failed result and keeps its New Plan action. Server-renders the real components.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { renderCards, renderPlan, visibleText } from './support/ui.mjs';

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const FLIGHT = { id: 'fl-1', duration: '3h', airline_names: 'AirAsia', segments: [], total_cost: { amount: 250, currency: 'USD' } };
const HOTEL = { id: 'h-1', name: 'Bukit Bintang Suites', location: 'Bukit Bintang', cost_per_night: { amount: 60, currency: 'USD' } };
const RECOVERY_MESSAGE = 'The recovery time could not be checked: No treatment date is on file. Add or correct these dates '
  + 'on your Profile page, then start a new plan. Retrying the check will not change this.';
const travel = (over = {}) => ({ planning_type: 'travel_arrangements', output: [FLIGHT, HOTEL], message: null,
                                 recovery_stop: null, ...over });

test('S6B1-RS1 contract: InterruptPayload.recovery_stop is "incomplete" | "block" | null', () => {
  const body = read('types/generated/contract.ts').match(/export interface InterruptPayload \{([\s\S]*?)\n\}/)[1];
  assert.match(body, /\n\s*recovery_stop: \("incomplete" \| "block"\) \| null;/);
});

test('S6B1-RS2 recovery INCOMPLETE pause: no Regenerate, the recovery message is shown', () => {
  const html = renderCards(travel({ recovery_stop: 'incomplete', message: RECOVERY_MESSAGE }));
  const text = visibleText(html);
  assert.doesNotMatch(text, /Regenerate/);
  assert.doesNotMatch(text, /force retry/i);
  assert.ok(text.includes('No treatment date is on file'));
  assert.ok(text.includes('Profile page'));
});

test('S6B1-RS3 recovery stop with no cards: no "force retry" link either', () => {
  const text = visibleText(renderCards(travel({ output: [], recovery_stop: 'incomplete', message: RECOVERY_MESSAGE })));
  assert.doesNotMatch(text, /force retry|Regenerate/i);
  assert.ok(text.includes('Profile page'));
});

test('S6B1-RS4 ordinary verifier REVISE pause keeps Regenerate and its message', () => {
  const message = 'The flight and hotel need changes before going further: hotel is far. Regenerate the travel options, '
    + 'and say what to change if you like.';
  const text = visibleText(renderCards(travel({ message })));
  assert.match(text, /🔄\s*Regenerate/);
  assert.ok(text.includes(message));
});

test('S6B1-RS5 every other ordinary pause keeps its Regenerate action', () => {
  const medical = { planning_type: 'medical_plans', output: [{ id: 'kl-1', clinic_name: 'KL Ortho' }], message: null, recovery_stop: null };
  const logistics = { planning_type: 'travel_logistics', output: [{ id: 'svc-sim', name: 'Local SIM card' }], message: null, recovery_stop: null };
  for (const payload of [medical, travel(), logistics]) {
    assert.match(visibleText(renderCards(payload)), /Regenerate/, payload.planning_type);
  }
  // Older payloads without the field behave exactly as before.
  const { recovery_stop, ...legacy } = travel();
  assert.match(visibleText(renderCards(legacy)), /Regenerate/);
  assert.match(visibleText(renderCards({ ...legacy, output: [] })), /force retry/i);
});

test('S6B1-RS6 recovery BLOCK result keeps New Plan and offers no Regenerate', () => {
  const block = 'Travel plan failed verification: The return date leaves 1 day(s) after the treatment date; the selected '
    + 'plan allows 7 day(s) for recovery. The trip dates do not satisfy this scheduling check.';
  const text = visibleText(renderPlan({
    document_title: 'GoCare Itinerary', status: 'failed', medical_plan: null, flights: null, accommodation: null,
    logistics: null, financial_summary: null, total_estimated_budget: null, disclaimer: block,
    next_steps: [`${block} Retrying the check will not change this.`],
  }));
  assert.match(text, /New Plan/);
  assert.doesNotMatch(text, /Regenerate/);
});
