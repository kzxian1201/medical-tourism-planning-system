// frontend/test/rules/firestore-rules.test.mjs
// GoWell MY B2: Cloud Firestore Security Rules tests, LOCAL Firestore emulator only.
//
// Run explicitly from frontend/, with the emulator started on 127.0.0.1 and
// loaded with the repository's firestore.rules:
//   $env:GOWELL_RULES_EMULATOR_HOST = "127.0.0.1:<port>"
//   node --test test/rules/firestore-rules.test.mjs
//
// - Without GOWELL_RULES_EMULATOR_HOST every test is skipped; a non-local host is
//   refused (the file throws). There is no fallback to any real Firebase project:
//   every client uses project "demo-gowell" and connectFirestoreEmulator.
// - Signed-in identities are emulator mock tokens (unsigned; a real Firestore
//   would reject them). The anonymous client has no token at all.
// - Each test creates its own users and documents, so tests share no state and
//   the file can be re-run against the same emulator.
//
// Scope: Firestore Rules for the frontend's own data paths
// (frontend/contexts/SessionContext.tsx). NOT covered: Firebase Authentication
// re-authentication and account deletion, and backend / LangGraph session
// authorisation (a separate production readiness gap).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { initializeApp, deleteApp } from 'firebase/app';
import {
  getFirestore, connectFirestoreEmulator, terminate, doc, getDoc, setDoc, updateDoc, deleteDoc,
  collection, getDocs, query, orderBy, runTransaction, onSnapshot, deleteField, Timestamp,
} from 'firebase/firestore';

const PROJECT_ID = 'demo-gowell';
const RULES = readFileSync(new URL('../../../firestore.rules', import.meta.url), 'utf8');
const APP_ID = /appId == "([^"]+)"/.exec(RULES)?.[1];
if (!APP_ID) throw new Error('firestore.rules has no pinned appId');

const EMULATOR = process.env.GOWELL_RULES_EMULATOR_HOST ?? '';
const [HOST, PORT] = EMULATOR.split(':');
if (EMULATOR && !(['127.0.0.1', 'localhost'].includes(HOST) && /^\d+$/.test(PORT ?? ''))) {
  throw new Error(`Refusing a non-local Firestore emulator host: ${EMULATOR}`);
}
const skip = EMULATOR ? false : 'set GOWELL_RULES_EMULATOR_HOST=127.0.0.1:<port> to run against the local emulator';
const LISTENER_TIMEOUT_MS = 10_000;

// ---------------------------------------------------------------------------
// Clients: one Firebase app per identity, always connected to the emulator.
// ---------------------------------------------------------------------------

const opened = [];
after(async () => {
  for (const { app, db } of opened.splice(0)) {
    await terminate(db).catch(() => {});
    await deleteApp(app).catch(() => {});
  }
});

function signedIn(uid) {
  return open(`user-${uid}`, { mockUserToken: { sub: uid } });
}

function anonymous() {
  return open(`anon-${randomUUID()}`, {});              // explicitly no mock token
}

function open(name, emulatorOptions) {
  const app = initializeApp({ projectId: PROJECT_ID, apiKey: 'demo-not-a-real-key', appId: APP_ID },
                            `${name}-${randomUUID()}`);
  const db = getFirestore(app);
  connectFirestoreEmulator(db, HOST, Number(PORT), emulatorOptions);
  opened.push({ app, db });
  return db;
}

// ---------------------------------------------------------------------------
// Paths exactly as SessionContext.tsx builds them
// ---------------------------------------------------------------------------

const profileRef = (db, uid, appId = APP_ID) => doc(db, 'artifacts', appId, 'users', uid, 'profile', 'public');
const sessionsRef = (db, uid, appId = APP_ID) => collection(db, 'artifacts', appId, 'users', uid, 'sessions');
const sessionRef = (db, uid, id, appId = APP_ID) => doc(sessionsRef(db, uid, appId), id);

// A fresh owner with a profile and two plan sessions, for one test only.
async function freshOwner() {
  const uid = `owner-${randomUUID()}`;
  const db = signedIn(uid);
  const s1 = randomUUID();
  const s2 = randomUUID();
  await setDoc(profileRef(db, uid), { name: 'Demo Traveller (synthetic)', nationality: 'MY', originCity: 'Jakarta' });
  await setDoc(sessionRef(db, uid, s1), { timestamp: Timestamp.fromMillis(1_000), status: 'active' });
  await setDoc(sessionRef(db, uid, s2), { timestamp: Timestamp.fromMillis(2_000), status: 'active' });
  return { uid, db, s1, s2 };
}

async function denied(promise, label) {
  const err = await promise.then(() => null, (e) => e);
  assert.equal(err?.code, 'permission-denied', `${label}: expected permission-denied, got ${err ? err.code : 'success'}`);
}

// The first snapshot or error of a listener. The listener is always unsubscribed,
// including on error or timeout.
function firstSnapshot(ref) {
  return new Promise((resolve, reject) => {
    let stop = () => {};
    const timer = setTimeout(() => { stop(); reject(new Error('listener timed out')); }, LISTENER_TIMEOUT_MS);
    const settle = (fn, value) => { clearTimeout(timer); stop(); fn(value); };
    stop = onSnapshot(ref, (snap) => settle(resolve, snap), (err) => settle(reject, err));
  });
}

// ---------------------------------------------------------------------------
// Owner: every operation the app performs is allowed
// ---------------------------------------------------------------------------

test('owner creates and reads their profile', { skip }, async () => {
  const uid = `owner-${randomUUID()}`;
  const db = signedIn(uid);
  await setDoc(profileRef(db, uid), { name: 'Demo Traveller (synthetic)', originCity: 'Jakarta' });
  const saved = (await getDoc(profileRef(db, uid))).data();
  assert.deepEqual(saved, { name: 'Demo Traveller (synthetic)', originCity: 'Jakarta' });
});

test('owner updates their profile with merge, including deleteField', { skip }, async () => {
  const { uid, db } = await freshOwner();
  await setDoc(profileRef(db, uid), { nationality: deleteField(), originCity: 'Kuala Lumpur' }, { merge: true });
  const saved = (await getDoc(profileRef(db, uid))).data();
  assert.equal(saved.originCity, 'Kuala Lumpur');                      // the value written by the merge
  assert.equal('nationality' in saved, false);                         // removed by deleteField
  assert.equal(saved.name, 'Demo Traveller (synthetic)');              // untouched by the merge
});

test('owner creates and reads plan sessions', { skip }, async () => {
  const { uid, db, s1 } = await freshOwner();
  const snap = await getDoc(sessionRef(db, uid, s1));
  assert.equal(snap.exists(), true);
  assert.equal(snap.data().status, 'active');
});

test('owner lists plan history newest first (orderBy timestamp desc)', { skip }, async () => {
  const { uid, db, s1, s2 } = await freshOwner();
  const listed = await getDocs(query(sessionsRef(db, uid), orderBy('timestamp', 'desc')));
  assert.deepEqual(listed.docs.map((d) => d.id), [s2, s1]);
});

test('owner reads and writes a session in a transaction (get, then merge set)', { skip }, async () => {
  const { uid, db, s1 } = await freshOwner();
  await runTransaction(db, async (tx) => {
    const current = await tx.get(sessionRef(db, uid, s1));
    assert.equal(current.data().status, 'active');
    tx.set(current.ref, { status: 'updated' }, { merge: true });
  });
  assert.equal((await getDoc(sessionRef(db, uid, s1))).data().status, 'updated');
});

test('owner live listener receives their session and a permitted change', { skip }, async () => {
  const { uid, db, s1 } = await freshOwner();
  const ref = sessionRef(db, uid, s1);
  assert.equal((await firstSnapshot(ref)).data().status, 'active');
  await setDoc(ref, { status: 'changed' }, { merge: true });
  assert.equal((await firstSnapshot(ref)).data().status, 'changed');
});

test('owner deletes their sessions and profile (the Firestore part of account deletion)', { skip }, async () => {
  const { uid, db } = await freshOwner();
  const all = await getDocs(query(sessionsRef(db, uid)));
  assert.equal(all.size, 2);
  await Promise.all(all.docs.map((d) => deleteDoc(sessionRef(db, uid, d.id))));
  await deleteDoc(profileRef(db, uid));
  assert.equal((await getDocs(query(sessionsRef(db, uid)))).size, 0);
  assert.equal((await getDoc(profileRef(db, uid))).exists(), false);
});

// ---------------------------------------------------------------------------
// Another signed-in user and an anonymous client: everything is denied, and the
// owner's data stays exactly as it was
// ---------------------------------------------------------------------------

for (const [who, makeClient] of [
  ['a second signed-in uid', () => signedIn(`intruder-${randomUUID()}`)],
  ['an anonymous client (no token)', () => anonymous()],
]) {
  test(`${who} cannot read, list, update, delete, transact on or listen to the owner's data`, { skip }, async () => {
    const owner = await freshOwner();
    const before = {
      profile: (await getDoc(profileRef(owner.db, owner.uid))).data(),
      session: (await getDoc(sessionRef(owner.db, owner.uid, owner.s1))).data(),
      count: (await getDocs(query(sessionsRef(owner.db, owner.uid)))).size,
    };
    const other = makeClient();
    const theirProfile = profileRef(other, owner.uid);
    const theirSession = sessionRef(other, owner.uid, owner.s1);

    await denied(getDoc(theirProfile), 'read profile');
    await denied(getDoc(theirSession), 'read session');
    await denied(getDocs(query(sessionsRef(other, owner.uid), orderBy('timestamp', 'desc'))), 'list sessions');
    await denied(updateDoc(theirProfile, { originCity: 'Elsewhere' }), 'update profile');
    await denied(setDoc(theirProfile, { originCity: 'Elsewhere' }, { merge: true }), 'merge profile');
    await denied(updateDoc(theirSession, { status: 'tampered' }), 'update session');
    await denied(setDoc(sessionRef(other, owner.uid, randomUUID()), { status: 'planted' }), 'create session');
    await denied(deleteDoc(theirSession), 'delete session');
    await denied(deleteDoc(theirProfile), 'delete profile');
    await denied(runTransaction(other, async (tx) => { await tx.get(theirSession); }), 'transaction');
    await denied(firstSnapshot(theirSession), 'listener');

    assert.deepEqual((await getDoc(profileRef(owner.db, owner.uid))).data(), before.profile);
    assert.deepEqual((await getDoc(sessionRef(owner.db, owner.uid, owner.s1))).data(), before.session);
    assert.equal((await getDocs(query(sessionsRef(owner.db, owner.uid)))).size, before.count);
  });
}

// ---------------------------------------------------------------------------
// Other app ids and other paths are denied, even for a signed-in owner
// ---------------------------------------------------------------------------

test('a different app id is denied, even for the owner of the uid', { skip }, async () => {
  const uid = `owner-${randomUUID()}`;
  const db = signedIn(uid);
  const otherAppId = `${APP_ID}-other`;
  await denied(setDoc(profileRef(db, uid, otherAppId), { name: 'x' }), 'write profile under another appId');
  await denied(getDoc(profileRef(db, uid, otherAppId)), 'read profile under another appId');
  await denied(setDoc(sessionRef(db, uid, randomUUID(), otherAppId), { status: 'x' }), 'write session under another appId');
  await denied(getDocs(query(sessionsRef(db, uid, otherAppId))), 'list sessions under another appId');
});

test('paths outside artifacts/{appId}/users/{uid} are denied', { skip }, async () => {
  const uid = `owner-${randomUUID()}`;
  const db = signedIn(uid);
  await denied(setDoc(doc(db, 'outside', 'x'), { a: 1 }), 'write a top-level collection');
  await denied(getDoc(doc(db, 'outside', 'x')), 'read a top-level collection');
  await denied(setDoc(doc(db, 'artifacts', APP_ID), { a: 1 }), 'write the app document');
  await denied(setDoc(doc(db, 'artifacts', APP_ID, 'shared', 'x'), { a: 1 }), 'write beside users');
  await denied(getDocs(query(collection(db, 'artifacts', APP_ID, 'users'))), 'list all users');
});
