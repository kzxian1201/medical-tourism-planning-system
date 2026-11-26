// frontend/test/s6b0_treatment_date.test.mjs
// S6-B0 - treatment date data contract (frontend side).
// The backend model is the source of truth: scripts/gen_frontend_types.py writes
// contract.schema.json, and `npm run gen:types` (json2ts) turns it into contract.ts.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const schema = JSON.parse(read('types/generated/contract.schema.json'));
const tripContext = schema.$defs.TripContext;

test('S6B0-F1 schema: TripContext.treatment_date is an optional string (null when not given)', () => {
  assert.deepEqual(tripContext.properties.treatment_date, {
    anyOf: [{ type: 'string' }, { type: 'null' }],
    default: null,
  });
  assert.ok(tripContext.required.includes('treatment_date'), 'the backend always serialises the field');
});

test('S6B0-F2 schema: departure_date and return_date are unchanged optional strings', () => {
  for (const name of ['departure_date', 'return_date']) {
    assert.deepEqual(tripContext.properties[name], { anyOf: [{ type: 'string' }, { type: 'null' }], default: null });
  }
});

test('S6B0-F3 profile form: optional date input bound to treatmentDate, no default value', () => {
  const page = read('pages/profile/index.tsx');
  assert.match(page, /<InputField label="Treatment Date \(Optional[^"]*\)" type="date" name="treatmentDate" value=\{profileData\.treatmentDate \|\| ''\}/);
  assert.match(page, /treatmentDate: profile\.treatmentDate \|\| '',/);  // only what the user saved
  assert.doesNotMatch(page, /treatmentDate:\s*profile\.(departure|return)/i);
  assert.doesNotMatch(page, /!profileData\.treatmentDate/);             // not a required field
});

// Was strict gap S6B0-G1 until contract.ts was regenerated with the official
// `npm run gen:types` (json-schema-to-typescript 16.0.0, 2026-11-11).
test('S6B0-G1 contract.ts: TripContext declares treatment_date: string | null', () => {
  const contract = read('types/generated/contract.ts');
  const body = contract.match(/export interface TripContext \{([\s\S]*?)\n\}/)[1];
  assert.match(body, /\n\s*treatment_date: string \| null;/);
});
