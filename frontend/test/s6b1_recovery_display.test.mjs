// frontend/test/s6b1_recovery_display.test.mjs
// S6-B1 - recovery days may be null (the planner gave no usable value) and the
// generated contract says so. Missing recovery days read "Recovery period not
// provided", never "null days". The system-owned recovery_days_attested flag is not
// part of the frontend contract.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { planView } from './support/ui.mjs';

const { toOptionCard, toPlanView, RECOVERY_NOT_PROVIDED } = planView;
const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const proposal = (days) => ({
  document_title: 'Plan', status: 'plan_finalized',
  medical_plan: { selected_plan: { clinic_name: 'KL Ortho', treatment_name: 'Knee', clinic_location: 'KL',
    required_recovery_days: days, estimated_cost: null, brief_description: null } },
  financial_summary: {}, total_estimated_budget: null, flights: null, accommodation: null, logistics: null,
  next_steps: [], disclaimer: '',
});

test('S6B1-F1 contract.ts: MedicalPlanOption.required_recovery_days is number | null', () => {
  const contract = read('types/generated/contract.ts');
  const body = contract.match(/export interface MedicalPlanOption \{([\s\S]*?)\n\}/)[1];
  assert.match(body, /\n\s*required_recovery_days: number \| null;/);
});

test('S6B1-F2 the system-owned attestation flag is not in the frontend contract', () => {
  assert.doesNotMatch(read('types/generated/contract.ts'), /recovery_days_attested/);
  assert.doesNotMatch(read('types/generated/contract.schema.json'), /recovery_days_attested/);
});

test('S6B1-F3 option card: null or missing recovery days read "Recovery period not provided"', () => {
  assert.equal(RECOVERY_NOT_PROVIDED, 'Recovery period not provided');
  for (const option of [{ clinic_name: 'K', required_recovery_days: null }, { clinic_name: 'K' }]) {
    const description = toOptionCard(option, 0).description;
    assert.equal(description, RECOVERY_NOT_PROVIDED);
    assert.doesNotMatch(description, /null|undefined/);
  }
});

test('S6B1-F4 final plan: null recovery days read "Recovery period not provided"', () => {
  const view = toPlanView(proposal(null));
  assert.equal(view.medical.recovery, RECOVERY_NOT_PROVIDED);
  assert.doesNotMatch(view.medical.recovery, /null/);
});

test('S6B1-F5 real values, explicit zero included, are shown as before', () => {
  assert.equal(toOptionCard({ clinic_name: 'K', required_recovery_days: 0 }, 0).description, 'About 0 days of recovery.');
  assert.equal(toOptionCard({ clinic_name: 'K', required_recovery_days: 7 }, 0).description, 'About 7 days of recovery.');
  assert.equal(toPlanView(proposal(0)).medical.recovery, '0 days');
  assert.equal(toPlanView(proposal(7)).medical.recovery, '7 days');
});

test('S6B1-F6 profile form: optional departure and return date inputs, no defaults', () => {
  const page = read('pages/profile/index.tsx');
  for (const [label, name] of [['Departure Date', 'departureDate'], ['Return Date', 'returnDate']]) {
    assert.match(page, new RegExp(`<InputField label="${label} \\(Optional\\)" type="date" name="${name}" value=\\{profileData\\.${name} \\|\\| ''\\}`));
    assert.match(page, new RegExp(`${name}: profile\\.${name} \\|\\| '',`));       // only what the user saved
    assert.doesNotMatch(page, new RegExp(`!profileData\\.${name}`));                 // not required
  }
  assert.doesNotMatch(page, /(departureDate|returnDate): profile\.(treatment|return|departure)Date(?! \|\|)/);
});
