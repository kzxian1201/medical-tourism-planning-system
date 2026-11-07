// R3-A: card ids, approval clicks and React keys against the backend O-2 behaviour.
// payloads_r3_o2.json carries, per payload, the ids from backend _card_ids() and, per card,
// what the backend does with a click on it (_require_id + _pick_card + _check_logistics_approval).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView, fixture, optionCards, clickCard, keyedLists, FinalizedPlanDisplay } from './support/ui.mjs';

const O2 = fixture('payloads_r3_o2.json');
const NAMES = Object.keys(O2);
const { toOptionCard } = planView;
const ids = (payload) => payload.output.map((o, i) => toOptionCard(o, i).id);

// Sets in which toOptionCard() throws for at least one item (P0): no card, id, key or click
// exists for that list at all, so these checks are expected to fail until P0 is fixed.
const CRASH_SETS = ['malformed_price', 'accessibility'];
// Sets whose ids collide as React keys (equal strings, or objects/arrays that stringify alike).
const DUP_SETS = ['ids', 'object_valued', 'audited', 'M1 id vs clinic_name, second plan has no id',
  'M3 two plans without ids, same clinic', "T1 hotel id vs other hotel's name, second hotel id empty",
  'T3 flight id equals a hotel id'];
const declare = (gapId, name, title, body) => CRASH_SETS.includes(name) ? gap('P0', title, body)
  : gapId ? gap(gapId, title, body) : test(title, body);

/** Backend verdict for card i: accepted position, or null when a click on it is rejected. */
function verdict(entry, i) {
  if (entry.backend_acceptance) return 'accept' in entry.backend_acceptance[i] ? entry.backend_acceptance[i].accept : null;
  const e = entry.recorded_expect[String(i + 1)];
  return e === undefined ? undefined : e === 'reject' ? null : e - 1;
}

// 6. Frontend ids == backend O-2 ids ---------------------------------------------------------
for (const name of NAMES) {
  declare(null, name, `R3A-06 ids match backend _card_ids(): ${name}`, () => {
    assert.deepEqual(ids(O2[name].payload), O2[name].backend_card_ids);
    if (O2[name].recorded_frontend_ids) assert.deepEqual(ids(O2[name].payload), O2[name].recorded_frontend_ids);
  });
}

// 5. No misleading approval interactions -----------------------------------------------------
for (const name of NAMES) {
  const entry = O2[name];
  const rejected = entry.payload.output.map((_, i) => i).filter((i) => verdict(entry, i) === null);
  if (rejected.length) {
    declare('P2-5/P2-6', name, `R3A-05a cards the backend would reject offer no click: ${name} (cards ${rejected.map((i) => i + 1)})`, () => {
      for (const i of rejected) assert.equal(clickCard(entry.payload, i), null, `card ${i + 1} id ${JSON.stringify(entry.backend_card_ids[i])}`);
    });
  }
  declare(null, name, `R3A-05b every offered click sends the raw id and selects its own card: ${name}`, () => {
    entry.payload.output.forEach((_, i) => {
      const sent = clickCard(entry.payload, i);
      if (sent === null) return;
      assert.equal(sent.type, 'select');
      assert.deepEqual(sent.selected_id, entry.backend_card_ids[i]);                 // never stringified
      const v = verdict(entry, i);
      if (v !== null && v !== undefined) assert.equal(v, i, `card ${i + 1} would select card ${v + 1}`);
    });
  });
}
test('R3A-05c numeric id 5 and clinic "5" stay distinct (no wrong selection through String(id))', () => {
  const e = O2.ids; const five = e.backend_card_ids.indexOf(5); const str = e.backend_card_ids.indexOf('5');
  assert.ok(five >= 0 && str >= 0);
  assert.equal(verdict(e, five), null);
  assert.equal(verdict(e, str), str);
  const sent = clickCard(e.payload, five);
  if (sent) assert.equal(sent.selected_id, 5);
});

// 7. Duplicate React keys ----------------------------------------------------------------------
const hasDup = (keys) => new Set(keys).size !== keys.length;
for (const name of NAMES) {
  declare(DUP_SETS.includes(name) ? 'P2-6' : null, name, `R3A-07a option-card keys are unique: ${name}`, () => {
    const keys = optionCards(O2[name].payload).map((c) => c.key);
    assert.ok(!hasDup(keys), `keys ${JSON.stringify(keys)}`);
  });
}
const steps = (next_steps) => keyedLists(FinalizedPlanDisplay({ plan: { status: 'draft', medical_plan: null,
  financial_summary: {}, next_steps, disclaimer: '' }, onReset() {} }))[0];
gap('P2-6', 'R3A-07b repeated next steps get unique keys', () => {
  assert.ok(!hasDup(steps(['Book flights', 'Book flights', 'Pack'])));
});
test('R3A-07c distinct next steps have unique keys', () => {
  assert.ok(!hasDup(steps(['Book flights', 'Pack'])));
});
