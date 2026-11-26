// frontend/test/e3_recovery_view.test.mjs
// E-3 Medical recovery disclosure. The final plan shows the backend's recovery
// check (S6-B1, Strict A) exactly as decided: what was compared, what is missing,
// and that it is a date check, not medical clearance. fixtures/e3_backend_recovery.json
// is FinalProposal JSON from real graph runs (PASS, BLOCK, INCOMPLETE), so these
// tests also check that frontend and backend agree.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { planView, FinalizedPlanDisplay, fixture } from './support/ui.mjs';

const { toPlanView, toRecoveryView, RECOVERY_STATUS_LABELS, RECOVERY_DISCLAIMER, RECOVERY_BASIS,
  EARLIEST_RETURN_LABEL } = planView;
const backend = fixture('e3_backend_recovery.json');
const render = (plan) => renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan, onReset: () => {} }));
const row = (view, label) => view.rows.find((r) => r.label === label)?.value;

test('E3-01 PASS: status, the compared dates, required and available days, and the earliest accepted return', () => {
  const v = toPlanView(backend.pass).recovery;
  assert.equal(v.status, 'pass');
  assert.equal(v.statusLabel, RECOVERY_STATUS_LABELS.pass);
  assert.equal(row(v, 'Treatment date'), '2026-12-03');
  assert.equal(row(v, 'Departure date'), '2026-12-01');
  assert.equal(row(v, 'Return date'), '2026-12-20');
  assert.equal(row(v, 'Required recovery'), '7 days');
  assert.equal(row(v, 'Time after treatment'), '17 days');
  assert.equal(row(v, EARLIEST_RETURN_LABEL), '2026-12-10');        // 3 Dec + 7 days
  assert.deepEqual(v.missing, []);
  assert.equal(v.basis, RECOVERY_BASIS);
  assert.equal(v.summary, backend.pass.medical_recovery.message);    // the backend's own wording
});

test('E3-02 BLOCK: shown as not fitting, with the short window', () => {
  const v = toPlanView(backend.block).recovery;
  assert.equal(v.status, 'block');
  assert.equal(v.statusLabel, 'Trip dates do not fit the recovery period');
  assert.equal(row(v, 'Time after treatment'), '5 days');
  assert.equal(row(v, EARLIEST_RETURN_LABEL), '2026-12-22');        // after the 20 Dec return
});

test('E3-03 INCOMPLETE: missing information listed, never shown as passing', () => {
  const v = toPlanView(backend.incomplete).recovery;
  assert.equal(v.status, 'incomplete');
  assert.equal(v.statusLabel, 'Recovery check incomplete: information missing');
  assert.equal(row(v, 'Treatment date'), 'Not on file');
  assert.equal(row(v, 'Time after treatment'), 'Not on file');
  assert.equal(row(v, EARLIEST_RETURN_LABEL), undefined);            // not computed without a treatment date
  assert.deepEqual(v.missing, backend.incomplete.medical_recovery.gaps);
  assert.ok(v.missing.some((g) => g.includes('treatment date')));
});

test('E3-04 the three outcomes have distinct labels and distinct page styles', () => {
  const labels = new Set(['pass', 'block', 'incomplete', 'not_checked'].map((s) => RECOVERY_STATUS_LABELS[s]));
  assert.equal(labels.size, 4);
  const styles = ['pass', 'block', 'incomplete'].map((s) => {
    const html = render(backend[s]);
    assert.ok(html.includes(`data-recovery-status="${s}"`), s);
    return /data-recovery-status="[^"]+" class="([^"]+)"/.exec(html)[1];
  });
  assert.equal(new Set(styles).size, 3);
});

test('E3-05 no check: "Recovery not checked", no dates, never a pass', () => {
  for (const raw of [undefined, null, {}, 'pass', { outcome: 'PASS' }, { outcome: 'ok' }, 7, []]) {
    const v = toRecoveryView(raw);
    assert.equal(v.status, 'not_checked', JSON.stringify(raw));
    assert.deepEqual(v.rows, []);
    assert.equal(v.disclaimer, RECOVERY_DISCLAIMER);
  }
  const proposalWithout = { ...backend.pass, medical_recovery: null };
  assert.equal(toPlanView(proposalWithout).recovery.status, 'not_checked');
});

test('E3-06 the page says it is a date check, not medical clearance, for every outcome', () => {
  for (const s of ['pass', 'block', 'incomplete']) {
    const html = render(backend[s]);
    assert.ok(html.includes('not medical clearance'), s);
    assert.ok(html.includes('not clinically verified'), s);
  }
  assert.ok(render({ ...backend.pass, medical_recovery: null }).includes('not medical clearance'));
});

test('E3-07 malformed values are shown as "Not on file", never invented', () => {
  const v = toRecoveryView({ outcome: 'pass', treatment_date: '2026-02-30x', departure_date: 20261201,
    return_date: '', required_days: -1, available_days: 1.5, gaps: [null, 3, ' ', 'Real gap'], message: { x: 1 } });
  assert.ok(v.rows.every((r) => r.value === 'Not on file'));
  assert.deepEqual(v.missing, ['Real gap']);
  assert.equal(v.summary, '');
});

test('E3-08 a 0-day requirement is a real value, not missing', () => {
  const v = toRecoveryView({ outcome: 'pass', treatment_date: '2026-12-03', required_days: 0, available_days: 0 });
  assert.equal(row(v, 'Required recovery'), '0 days');
  assert.equal(row(v, EARLIEST_RETURN_LABEL), '2026-12-03');
});

test('E3-09 legacy saved plans visibly say "Recovery not checked"', () => {
  const legacy = { total_estimated_budget_usd: 4200, itinerary_details: {} };
  const v = toPlanView(legacy).recovery;
  assert.equal(v.status, 'not_checked');
  assert.deepEqual(v.rows, []);                                       // nothing invented
  const html = render(legacy);
  assert.ok(html.includes('data-recovery-status="not_checked"') && html.includes('Recovery not checked'));
});

test('E3-11 new-format proposal with medical_recovery null or missing visibly says "Recovery not checked"', () => {
  const withNull = { ...backend.pass, medical_recovery: null };
  const { medical_recovery, ...missing } = backend.pass;
  for (const plan of [withNull, missing]) {
    assert.equal(toPlanView(plan).recovery.status, 'not_checked');
    const html = render(plan);
    assert.ok(html.includes('data-recovery-status="not_checked"') && html.includes('Recovery not checked'));
    assert.ok(!html.includes('Trip dates fit the recovery period'));
  }
});

test('E3-12 a check for another plan than the selected one is never shown (not even PASS)', () => {
  const mismatch = { ...backend.pass, medical_recovery: { ...backend.pass.medical_recovery, medical_plan_id: 'other-plan' } };
  assert.equal(backend.pass.medical_plan.selected_plan.id, 'kl-1');
  assert.equal(toPlanView(mismatch).recovery.status, 'not_checked');
  assert.ok(render(mismatch).includes('Recovery not checked'));
  // A stopped plan has no selected-plan section: its own check is still shown.
  assert.equal(backend.block.medical_plan.selected_plan, null);
  assert.equal(toPlanView(backend.block).recovery.status, 'block');
});

test('E3-13 PASS, BLOCK and INCOMPLETE keep their backend outcome on the page', () => {
  for (const s of ['pass', 'block', 'incomplete']) {
    assert.equal(toPlanView(backend[s]).recovery.status, s);
    assert.ok(render(backend[s]).includes(`data-recovery-status="${s}"`), s);
  }
});

test('E3-14 the earliest accepted return matches the backend rule: PASS iff return >= it', () => {
  for (const s of ['pass', 'block']) {
    const v = toPlanView(backend[s]).recovery;
    const earliest = row(v, EARLIEST_RETURN_LABEL);
    const ret = backend[s].medical_recovery.return_date;
    assert.equal(ret >= earliest, s === 'pass', s);                   // ISO dates compare as strings
  }
});

test('E3-10 the generated contract carries the recovery check', () => {
  const ts = readFileSync(new URL('../types/generated/contract.ts', import.meta.url), 'utf8');
  assert.match(ts, /medical_recovery: MedicalRecoveryCheck \| null;/);
  assert.match(ts, /export type RecoveryOutcome = "pass" \| "block" \| "incomplete";/);
});
