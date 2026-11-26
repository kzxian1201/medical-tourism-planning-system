// frontend/test/s6b0_firebase_sdk.test.mjs
// S6-B0: mergeSavedProfile against the REAL installed Firebase SDK (no stub).
// Node resolves the SDK's node build (@firebase/firestore/dist/index.node.mjs).
// `--conditions=browser` does NOT change that (the "node" condition is matched
// first); the browser build Next.js bundles (dist/index.esm.js) was checked
// separately with a loader redirect (S6-B0 audit, 2026-11-11).
// Nothing here connects to Firebase: the sentinels are plain local objects.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import * as firestore from 'firebase/firestore';

const { FieldValue, deleteField, serverTimestamp, arrayUnion, arrayRemove, increment } = firestore;
const { mergeSavedProfile } = await import('../contexts/SessionContext.tsx');
const require = createRequire(import.meta.url);

test('S6B0-SDK0 installed versions', () => {
  // Recorded so a later upgrade shows up here first.
  assert.equal(require('firebase/package.json').version, '12.3.0');
  assert.equal(require('@firebase/firestore/package.json').version, '4.9.2');
});

test('S6B0-SDK1 FieldValue is a runtime export and deleteField() is an instance of it', () => {
  assert.equal(typeof FieldValue, 'function');
  const sentinel = deleteField();
  assert.ok(sentinel instanceof FieldValue);
  assert.equal(typeof sentinel.isEqual, 'function');
  assert.equal(sentinel.isEqual(deleteField()), true);              // a fresh call compares equal
});

test('S6B0-SDK2 other sentinels are FieldValues but not equal to deleteField()', () => {
  for (const sentinel of [serverTimestamp(), arrayUnion('x'), arrayRemove('x'), increment(1)]) {
    assert.ok(sentinel instanceof FieldValue);
    assert.equal(sentinel.isEqual(deleteField()), false);
    assert.equal(deleteField().isEqual(sentinel), false);
  }
});

test('S6B0-SDK3 mergeSavedProfile removes fields sent as the real deleteField()', () => {
  const prev = { nationality: 'Malaysian', origin_city: 'stale', treatmentDate: '2026-12-01' };
  const next = mergeSavedProfile(prev, { treatmentDate: '2026-12-05', origin_city: deleteField() });
  assert.deepEqual(next, { nationality: 'Malaysian', treatmentDate: '2026-12-05' });
  assert.deepEqual(prev, { nationality: 'Malaysian', origin_city: 'stale', treatmentDate: '2026-12-01' });
});

test('S6B0-SDK4 mergeSavedProfile leaves the context alone for other real sentinels', () => {
  const prev = { nationality: 'Malaysian' };
  for (const sentinel of [serverTimestamp(), arrayUnion('x'), increment(1)]) {
    assert.equal(mergeSavedProfile(prev, { nationality: 'Thai', updatedAt: sentinel }), prev);
  }
});

test('S6B0-SDK5 plain values, Dates and nulls are kept; a profile that is not loaded stays unloaded', () => {
  const when = new Date('2026-11-11T00:00:00Z');
  assert.deepEqual(mergeSavedProfile({}, { a: null, b: when, c: ['Halal'] }), { a: null, b: when, c: ['Halal'] });
  assert.equal(mergeSavedProfile(null, { a: 1 }), null);
});
