// frontend/test/c1_ids_clicks.test.mjs
// C1 - card ids, click spy, unusable / duplicate ids (design v2 P2-5, P2-6; G1). Matrix rows P05, P06,
// K01, K03b, K08 and the explicit click-spy check. P01-P04, K02-K07 are in r3a_card_ids.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView, fixture, optionCards, clickCard, renderCards, visibleText, PlanSummaryDisplay } from './support/ui.mjs';
import { oracleCardId } from './support/oracle.mjs';

const O2 = fixture('payloads_r3_o2.json');
const RENDERABLE = Object.keys(O2).filter((n) => !['malformed_price', 'accessibility'].includes(n));
const { toOptionCard } = planView;

test('C1-P00 recorded vectors: toOptionCard ids equal the frozen oracle', () => {
  for (const name of Object.keys(O2)) {
    O2[name].payload.output.forEach((item, i) => {
      let id; try { id = toOptionCard(item, i).id; } catch { return; }
      assert.deepEqual(id, oracleCardId(item, i), `${name} card ${i + 1}`);
    });
  }
});
test('C1-P05 optionCardId(x, i) equals toOptionCard(x, i).id for every vector item', () => {
  assert.equal(typeof planView.optionCardId, 'function');
  for (const name of RENDERABLE) O2[name].payload.output.forEach((item, i) =>
    assert.deepEqual(planView.optionCardId(item, i), toOptionCard(item, i).id));
});
gap('C4 (new API)', 'C1-P06 toOptionCards(list) keeps every id of list.map(toOptionCard)', () => {
  assert.equal(typeof planView.toOptionCards, 'function');
  for (const name of RENDERABLE) {
    const list = O2[name].payload.output;
    assert.deepEqual(planView.toOptionCards(list).map((c) => c.id), list.map((item, i) => toOptionCard(item, i).id));
  }
});
gap('P2-5', 'C1-K01 non-string ids (5, true, ["x"], []) are not selectable; unique strings are', () => {
  assert.equal(typeof planView.toOptionCards, 'function');
  const cards = planView.toOptionCards(O2.edge.payload.output);
  cards.forEach((c) => assert.equal(c.selectable, typeof c.id === 'string' && c.id !== '' &&
    cards.filter((d) => d.id === c.id).length === 1, JSON.stringify(c.id)));
});
gap('P2-5', 'C1-K03b a non-selectable card reads "Can\'t be selected" and explains why', () => {
  const t = visibleText(renderCards(O2.ids.payload));
  assert.ok(t.includes("Can't be selected"));
  assert.ok(t.includes('This option has no usable reference. Use Regenerate.'));
});
gap('P2-6', 'C1-K08 duplicate cards say they cannot be told apart', () => {
  const t = visibleText(renderCards(O2['M3 two plans without ids, same clinic'].payload));
  assert.equal(t.split('Two options share the same reference, so neither can be selected. Use Regenerate.').length - 1, 2);
});
test('C1-SPY click spy: one call per click with the exact payload, none without a click (all renderable fixtures)', () => {
  let clicks = 0;
  for (const name of RENDERABLE) {
    const p = O2[name].payload; const cards = optionCards(p);
    const calls = []; PlanSummaryDisplay({ content: { planning_type: p.planning_type, payload: p }, onSelect: (d) => calls.push(d) });
    assert.equal(calls.length, 0, `${name}: called without a click`);
    cards.forEach((card, i) => {
      if (!card.button || card.button.disabled) return;
      const sent = clickCard(p, i); clicks++;
      assert.deepEqual(sent, { type: 'select', selected_id: O2[name].backend_card_ids[i], display_name: toOptionCard(p.output[i], i).title });
    });
  }
  assert.ok(clicks >= 70, `only ${clicks} clicks exercised`);
});
