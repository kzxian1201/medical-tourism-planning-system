// frontend/test/w2_3_budget_stop.test.mjs
// W2-3 - the medical step stopped because the profile budget can't be used (invalid,
// unsupported currency, or a currency that can't be compared with the cost). The backend
// sends an InterruptPayload with planning_type "medical_plans", no options and the
// reason in `message` (ai_service/test/agentic/test_w2_3_budget_validation.py). It must
// not show the travel "missing details" or the logistics template, and it offers no
// retry link (redoing the step reuses the same profile). Server-renders the real component.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderCards, visibleText } from './support/ui.mjs';

// Exact messages produced by the backend (medical_subgraph.invalid_budget_message /
// currency_mismatch_message).
const INVALID = "The budget on your profile can't be used: it is zero. Correct the budget on your Profile page "
  + '(or clear it), then send your request again.';
const MISMATCH = 'Your budget is in MYR, but the estimated treatment cost is in USD. GoCare does not convert '
  + 'currencies, so the budget could not be checked and travel planning has stopped. Enter the budget in USD on '
  + 'your Profile page, then send your request again.';
const stop = (message) => ({ planning_type: 'medical_plans', output: [], message, recovery_stop: null });

for (const [id, message] of [['W23-F1', INVALID], ['W23-F2', MISMATCH]]) {
  test(`${id} budget stop shows its own title and the backend message, not the travel or logistics template`, () => {
    const text = visibleText(renderCards(stop(message)));
    assert.match(text, /BUDGET NEEDS ATTENTION/);
    assert.ok(text.includes(visibleText(message)), 'the backend message is shown in full');
    assert.doesNotMatch(text, /CRITICAL TRAVEL DETAILS|Departure City|LOGISTICS PREFERENCES|Dietary Restrictions/);
  });
}

test('W23-F3 budget stop offers no retry or regenerate action', () => {
  const text = visibleText(renderCards(stop(INVALID)));
  assert.doesNotMatch(text, /force retry|Regenerate|Select This Option/i);
});

test('W23-F4 budget stop without a message still points to the Profile page', () => {
  const text = visibleText(renderCards(stop(null)));
  assert.match(text, /BUDGET NEEDS ATTENTION/);
  assert.match(text, /Profile page/);
});

test('W23-F5 travel and logistics empty pauses are unchanged', () => {
  const travel = visibleText(renderCards({ planning_type: 'travel_arrangements', output: [], message: null, recovery_stop: null }));
  assert.match(travel, /CRITICAL TRAVEL DETAILS REQUIRED/);
  assert.match(travel, /force retry/i);
  const logistics = visibleText(renderCards({ planning_type: 'travel_logistics', output: [], message: null, recovery_stop: null }));
  assert.match(logistics, /LOGISTICS PREFERENCES REQUIRED/);
  assert.match(logistics, /force retry/i);
});
