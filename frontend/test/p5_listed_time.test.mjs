// frontend/test/p5_listed_time.test.mjs
// Phase 5 (11.4): flight times are shown readably, but never converted to a time zone the
// data does not state. Only a bare local date-time is reformatted; everything else is kept.
import { test } from 'node:test';
import assert from 'node:assert/strict';

const { formatListedTime, isBareLocalTime } = await import('../lib/listedTime.ts');

test('P5-T1 a bare local date-time is reformatted as text, with no conversion', () => {
  assert.equal(formatListedTime('2026-12-01T08:00'), '1 Dec 2026, 08:00');
  assert.equal(formatListedTime('2026-12-01T18:05:00'), '1 Dec 2026, 18:05');
  assert.ok(isBareLocalTime('2026-12-01T08:00'));
});

test('P5-T2 values with an explicit zone or offset are left exactly as given', () => {
  for (const v of ['2026-12-01T08:00Z', '2026-12-01T08:00+08:00', '2026-12-01T08:00:00.000-05:00']) {
    assert.equal(formatListedTime(v), v);
    assert.equal(isBareLocalTime(v), false);
  }
});

test('P5-T3 placeholders and malformed values are left unchanged', () => {
  for (const v of ['TBD', '', '2026-13-01T08:00', '2026-12-01T25:00', '08:00', 'tomorrow']) {
    assert.equal(formatListedTime(v), v);
  }
  assert.equal(formatListedTime(undefined), '');
  assert.equal(formatListedTime(null), '');
});
