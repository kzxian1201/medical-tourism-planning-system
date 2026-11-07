// C1 - formatMoney (design v2 P0-1, decision D1). Matrix rows M01-M18.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gap } from './support/gap.mjs';
import { planView } from './support/ui.mjs';

const { formatMoney } = planView;
const fmt = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 0 });
// Like JSON.stringify, but keeps NaN / Infinity readable in test names (JSON would print null).
const show = (v) => JSON.stringify(v, (k, x) => (typeof x === 'number' && !Number.isFinite(x) ? `__${x}__` : x))
  ?.replace(/"__(-?\w+)__"/g, '$1') ?? String(v);
const expectNA = (row, label, values) => {
  for (const v of values) gap(label, `C1-${row} formatMoney(${show(v)}) is "N/A"`, () => assert.equal(formatMoney(v), 'N/A'));
};

test('C1-M01 formatMoney(null | undefined | "") is "N/A"', () => {
  for (const v of [null, undefined, '']) assert.equal(formatMoney(v), 'N/A');
});
expectNA('M02', 'P0-1', [true, false]);
expectNA('M03', 'P0-1', [{ amount: null }]);
expectNA('M04', 'P0-1', [{ min: null, max: null }]);
expectNA('M05', 'P0-1', [{ amount: NaN }, { amount: Infinity }]);
expectNA('M06', 'P0-1', [NaN, Infinity]);
expectNA('M07', 'P0-1', [{ min: 5, max: 1 }]);
test('C1-M08 formatMoney({min:1} | {} | [] | {max:2}) is "N/A"', () => {
  for (const v of [{ min: 1 }, {}, [], { max: 2 }]) assert.equal(formatMoney(v), 'N/A');
});
expectNA('M09', 'P0-1 (D1)', [{ amount: '12' }]);
expectNA('M10', 'P0-1', [' ']);
test('C1-M11 a non-blank string is shown as is', () => assert.equal(formatMoney('USD 5'), 'USD 5'));
test('C1-M12 numbers: 0 and 1200.6', () => {
  assert.equal(formatMoney(0), `USD ${fmt(0)}`);
  assert.equal(formatMoney(1200.6), `USD ${fmt(1200.6)}`);
});
test('C1-M13 Money with currency', () => assert.equal(formatMoney({ amount: 1200, currency: 'MYR' }), `MYR ${fmt(1200)}`));
test('C1-M14 Money without currency defaults to USD', () => assert.equal(formatMoney({ amount: 1200 }), `USD ${fmt(1200)}`));
gap('P0-1', 'C1-M15 Money with currency "" defaults to USD', () => {
  assert.equal(formatMoney({ amount: 1200, currency: '' }), `USD ${fmt(1200)}`);
});
test('C1-M16 MoneyRange min < max', () => assert.equal(formatMoney({ min: 100, max: 200 }), `USD ${fmt(100)} – ${fmt(200)}`));
test('C1-M17 MoneyRange min = max with currency', () => assert.equal(formatMoney({ min: 100, max: 100, currency: 'EUR' }), `EUR ${fmt(100)}`));

const FORTY = [null, undefined, '', ' ', 'x', 'USD 5', 0, -1, 1.5, 1e21, NaN, Infinity, -Infinity, true, false,
  [], [1], ['x'], {}, { amount: null }, { amount: 1 }, { amount: '12' }, { amount: NaN }, { amount: [] },
  { amount: {} }, { amount: 5, currency: 'MYR' }, { amount: 5, currency: '' }, { amount: 5, currency: 3 },
  { min: 1 }, { max: 2 }, { min: 1, max: 2 }, { min: 5, max: 1 }, { min: null, max: null }, { min: '1', max: 2 },
  { min: 1, max: 2, currency: null }, { en: 'x' }, { a: { b: [1] } }, { amount: true }, { min: [], max: {} },
  { amount: 1, min: 2, max: 3 }];
gap('P0-1', `C1-M18 formatMoney never throws and returns a string for ${FORTY.length} values`, () => {
  assert.equal(FORTY.length, 40);
  for (const v of FORTY) assert.equal(typeof formatMoney(v), 'string', show(v));
});
