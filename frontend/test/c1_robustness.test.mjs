// frontend/test/c1_robustness.test.mjs
// C1 - JSON property tests (design v2 G4, P0-3, P2-7, P2-8). Matrix rows R04a, R04b, Z02.
// Inputs are JSON-compatible only (JSON.parse round trip); no getters, Proxies or class instances.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView, renderPlan } from './support/ui.mjs';
import { oracleCardId } from './support/oracle.mjs';
import { jsonOptionItems, jsonPlanDocs } from './support/seeded.mjs';

const { toOptionCard, toPlanView } = planView;
const ITEMS = jsonOptionItems(2000, 20261105);
const DOCS = jsonPlanDocs(1000, 20261106);
const tryCard = (item, i) => { try { return toOptionCard(item, i); } catch { return undefined; } };

test('C1-R04a 2,000 JSON items: toOptionCard never throws and every display field is a string', () => {
  ITEMS.forEach((item, i) => {
    const c = toOptionCard(item, i);
    for (const k of ['title', 'price', 'location', 'description']) assert.equal(typeof c[k], 'string', `item ${i} ${k}`);
  });
});
test('C1-R04b 2,000 JSON items: every card id equals the frozen oracle (value and type)', () => {
  let compared = 0;
  ITEMS.forEach((item, i) => {
    const c = tryCard(item, i);
    if (c === undefined) return;                // a crash is R04a's concern; ids are compared wherever a card exists
    assert.deepEqual(c.id, oracleCardId(item, i), `item ${i} ${JSON.stringify(item)}`);
    compared++;
  });
  assert.ok(compared > 1000, `only ${compared} cards could be built`);
});
test('C1-R04c the oracle itself is total over the same 2,000 items', () => {
  ITEMS.forEach((item, i) => assert.doesNotThrow(() => oracleCardId(item, i)));
});
gap('P2-7/P2-8', 'C1-Z02 1,000 JSON plan documents: toPlanView never throws and FinalizedPlanDisplay renders each', () => {
  DOCS.forEach((doc, i) => {
    toPlanView(doc);
    renderPlan(doc);
  });
});
