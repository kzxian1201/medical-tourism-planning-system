// R3-A frontend compatibility audit: option-card rendering with real backend payloads.
// Fixtures: payloads_fd5434a.json = what the Windows backend (fd5434a) sends today;
//           payloads_r3_o2.json  = what the R3 O-1/O-2 backend (sandbox, not applied) sends.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView, renderCards, fixture } from './support/ui.mjs';

const WIN = fixture('payloads_fd5434a.json');
const O2 = fixture('payloads_r3_o2.json');
const { toOptionCard } = planView;
const fmt = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 0 });
const only = (payload, ...idx) => ({ ...payload, output: idx.map((i) => payload.output[i]) });
const card = (set, i) => toOptionCard(O2[set].payload.output[i], i);
const BAD_TEXT = /undefined|\[object Object\]|NaN|>null</;

// 1. Malformed price values ----------------------------------------------------
// fd5434a coerces only items that validate as MedicalPlanOption; the rest are sent raw
// (e.g. {"name":"SIM card","estimated_cost":true}), so P0 is reachable on Windows today.
gap('P0-1', 'R3A-01a fd5434a payload (today) with malformed prices renders', () => {
  assert.doesNotThrow(() => renderCards(WIN.malformed_price.payload));
});
gap('P0-1', 'R3A-01b O-1 payload with malformed prices renders every card', () => {
  const html = renderCards(O2.malformed_price.payload);
  for (const item of O2.malformed_price.payload.output) assert.ok(html.includes(item.name), item.name);
});
for (const i of [1, 2, 3, 6]) {
  const item = O2.malformed_price.payload.output[i];
  gap('P0-1', `R3A-01c one malformed price (${JSON.stringify(item)}) does not hide the good card`, () => {
    const html = renderCards(only(O2.malformed_price.payload, 0, i));
    assert.ok(html.includes('Good taxi'));
  });
}
for (const i of [4, 5]) {
  const item = O2.malformed_price.payload.output[i];
  gap('P0-1', `R3A-01d invalid price ${JSON.stringify(item)} shows N/A, not a made-up value`, () => {
    assert.equal(card('malformed_price', i).price, 'N/A');
  });
}
test('R3A-01e a valid price keeps its formatting', () => {
  assert.equal(card('malformed_price', 0).price, `USD ${fmt(25)}`);
  assert.equal(card('malformed_price', 7).price, 'N/A');           // [] -> N/A today already
});

// 2. accessibility_features with unexpected types --------------------------------
const ACC = O2.accessibility.payload.output;
for (const [i, why] of [[0, 'a string'], [1, 'an object'], [2, 'a number']]) {
  gap('P0-2', `R3A-02a accessibility_features as ${why} renders`, () => {
    const html = renderCards(only(O2.accessibility.payload, i));
    assert.ok(html.includes(ACC[i].name));
  });
}
gap('P2', 'R3A-02b accessibility_features ["ramp", 3, null] shows only the text entries', () => {
  assert.equal(card('accessibility', 3).description, 'ramp');
});
test('R3A-02c accessibility_features null renders with an empty description', () => {
  assert.equal(card('accessibility', 4).description, '');
  assert.doesNotThrow(() => renderCards(only(O2.accessibility.payload, 4)));
});
test('R3A-02d fd5434a payload with the same items renders (coerced today)', () => {
  assert.doesNotThrow(() => renderCards(WIN.accessibility.payload));
});

// 3. Object-valued fields ------------------------------------------------------------
const OBJ = O2.object_valued.payload.output;
for (const [i, field] of [[0, 'hotel name'], [1, 'clinic_location'], [3, 'airline_names'], [4, 'segments_summary']]) {
  gap('P0-2', `R3A-03a object-valued ${field} (${JSON.stringify(OBJ[i])}) renders`, () => {
    assert.doesNotThrow(() => renderCards(only(O2.object_valued.payload, i)));
  });
}
gap('P2', 'R3A-03b object-valued clinic_name does not show "[object Object]"', () => {
  const html = renderCards(only(O2.object_valued.payload, 2));
  assert.doesNotMatch(html, /\[object Object\]/);
});
gap('P0-2', 'R3A-03d fd5434a payload (today) with an object-valued clinic_location renders', () => {
  assert.doesNotThrow(() => renderCards(WIN.object_valued.payload));
});
test('R3A-03c object-valued description in a generic item is skipped, not rendered', () => {
  const html = renderCards(only(O2.object_valued.payload, 5));
  assert.ok(html.includes('Guide'));
  assert.doesNotMatch(html, /\[object Object\]/);
});

// 4. Missing optional fields ------------------------------------------------------------
const MISS = O2.missing_optional.payload.output;
gap('P2-2', 'R3A-04a medical item without recovery days: "Recovery time not provided."', () => {
  assert.equal(card('missing_optional', 0).description, 'Recovery time not provided.');
});
for (const i of [1, 2]) {
  gap('P2-1', `R3A-04b clinic_name ${JSON.stringify(MISS[i].clinic_name)}: "Clinic name not provided"`, () => {
    assert.equal(card('missing_optional', i).title, 'Clinic name not provided');
  });
}
for (const i of [3, 4]) {
  gap('P2-3', `R3A-04c hotel without a name (${JSON.stringify(MISS[i])}): "Hotel name not provided"`, () => {
    assert.equal(card('missing_optional', i).title, 'Hotel name not provided');
  });
}
test('R3A-04d flight without data, empty item and description-only item keep safe fallbacks', () => {
  assert.equal(card('missing_optional', 5).title, 'Flight');
  assert.deepEqual([card('missing_optional', 6).title, card('missing_optional', 6).id], ['Option 7', 'option-7']);
  assert.deepEqual([card('missing_optional', 7).title, card('missing_optional', 7).description],
                   ['Option 8', 'Walk to the clinic']);
});
gap('P2', 'R3A-04e no card shows "undefined", "null", "NaN" or "[object Object]"', () => {
  assert.doesNotMatch(renderCards(O2.missing_optional.payload), BAD_TEXT);
});

// 8. Raw O-1 logistics dicts are not shown as medical options ------------------------------
const label = (o) => ['name', 'title', 'service_name', 'activity', 'restaurant_name']
  .map((k) => o[k]).find((v) => typeof v === 'string' && v.trim());
const MEDICAL_LOOK = /days of recovery/;
function assertNotMedical(sent, raw) {
  sent.forEach((item, i) => {
    if (raw[i] && typeof raw[i] === 'object' && 'clinic_name' in raw[i]) return;   // medical by its own keys
    const c = toOptionCard(item, i);
    assert.notEqual(c.title, 'Unknown', `item ${i + 1} ${JSON.stringify(raw[i])}`);
    assert.doesNotMatch(c.description, MEDICAL_LOOK, `item ${i + 1}`);
    const generic = !['airline_names', 'segments', 'total_cost_estimate', 'cost_per_night'].some((k) => k in raw[i]);
    if (generic) assert.equal(c.title, label(raw[i]) || `Option ${i + 1}`, `item ${i + 1}`);
  });
}
test('R3A-08a O-1 payload: the 19 audited logistics dicts render as themselves', () => {
  assertNotMedical(O2.audited.payload.output, O2.audited.payload.output);
  assert.doesNotThrow(() => renderCards(O2.audited.payload));
});
gap('O-1 (backend, not applied)', 'R3A-08b fd5434a payload: the same dicts arrive as "Unknown" medical options', () => {
  assertNotMedical(WIN.audited.payload.output, O2.audited.payload.output);
});
