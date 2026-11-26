// frontend/test/ws_c_recovery_evidence.test.mjs
// Strict Q6 (P7-RM-23): the finished plan shows where the required recovery days came
// from, labels synthetic evidence, and never presents the planner's estimate as the basis.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { planView, renderPlan, visibleText, fixture } from './support/ui.mjs';

const { toRecoveryView, EVIDENCE_LABEL, SYNTHETIC_EVIDENCE_NOTE, PLANNER_ESTIMATE_LABEL, RECOVERY_BASIS } = planView;
const row = (view, label) => view.rows.find((r) => r.label === label)?.value;

test('Q6-F1 a pass shows its evidence record and labels synthetic evidence', () => {
  const proposal = fixture('e5a_demo_workflow.json').proposal;
  const view = toRecoveryView(proposal.medical_recovery);
  assert.equal(view.status, 'pass');
  assert.match(row(view, EVIDENCE_LABEL), /TEST-ONLY-demo-med-1/);
  assert.ok(row(view, EVIDENCE_LABEL).includes(SYNTHETIC_EVIDENCE_NOTE));
  assert.equal(row(view, PLANNER_ESTIMATE_LABEL), '14 days');
  assert.ok(visibleText(renderPlan(proposal)).includes(SYNTHETIC_EVIDENCE_NOTE));
});

test('Q6-F2 no evidence record is incomplete and says so; the estimate is marked unused', () => {
  const view = toRecoveryView({
    outcome: 'incomplete', rule: 'recovery_evidence_unavailable', message: 'No reviewed recovery evidence.',
    gaps: ['No reviewed recovery evidence is on file for the selected treatment.'],
    evidence_id: null, evidence_synthetic: false, planner_estimate_days: 0, required_days: null,
  });
  assert.equal(view.passed, false);
  assert.equal(row(view, EVIDENCE_LABEL), 'None on file');
  assert.equal(row(view, 'Required recovery'), 'Not on file');      // 0 from the planner is not a requirement
  assert.equal(row(view, PLANNER_ESTIMATE_LABEL), '0 days');
  assert.match(RECOVERY_BASIS, /never used/);
});

test('Q6-F3 a reviewed (non-synthetic) record is shown without the synthetic label', () => {
  const view = toRecoveryView({ outcome: 'pass', evidence_id: 'EV-1', evidence_synthetic: false, required_days: 7 });
  assert.equal(row(view, EVIDENCE_LABEL), 'EV-1');
});
