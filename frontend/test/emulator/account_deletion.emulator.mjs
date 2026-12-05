// frontend/test/emulator/account_deletion.emulator.mjs
// Firebase Local Emulator Suite test of account-data deletion (2026-12-05). NOT part of `npm test` / CI.
//
//   npx firebase emulators:exec --project demo-gowell-e2e --config test/emulator/firebase.json \
//     "node --import ./test/support/register.mjs --test test/emulator/account_deletion.emulator.mjs"
//
// Runs the real lib/accountData.ts (what SessionContext.deleteAccount calls) with the real Firebase JS SDK against
// the Auth, Firestore and Storage emulators of a demo- project (no live resource can be reached: demo- projects are
// emulator-only). Firestore uses the repository's real firestore.rules; Storage uses test-only rules (the deployed
// Storage rules are not in the repository). Refuses to run unless all three emulator hosts are set.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { initializeApp, deleteApp, getApps } from 'firebase/app';
import { getAuth, connectAuthEmulator, createUserWithEmailAndPassword, signOut } from 'firebase/auth';
import { getFirestore, connectFirestoreEmulator, doc, setDoc, getDoc, collection, getDocs } from 'firebase/firestore';
import { getStorage, connectStorageEmulator, ref, uploadBytes, getMetadata, deleteObject } from 'firebase/storage';
import { deleteAccountData } from '../../lib/accountData.ts';

const PROJECT = process.env.GCLOUD_PROJECT;
const APP_ID = '1:343780397006:web:c9d9ced287b5033081e59f';     // the web app id pinned in firestore.rules (public)
const [AUTH, FS, ST] = ['FIREBASE_AUTH_EMULATOR_HOST', 'FIRESTORE_EMULATOR_HOST', 'FIREBASE_STORAGE_EMULATOR_HOST']
  .map((k) => process.env[k]);

before(() => {
  assert.ok(AUTH && FS && ST, 'all three emulator hosts must be set (run through firebase emulators:exec)');
  assert.ok(PROJECT && PROJECT.startsWith('demo-'), 'a demo- project id is required (emulator-only)');
});

// Close every client app (also after a failed test), so the process can exit.
after(async () => { await Promise.allSettled(getApps().map((a) => deleteApp(a))); });

let n = 0;
async function client() {
  const app = initializeApp({ apiKey: 'demo-key', projectId: PROJECT, appId: APP_ID,
                              storageBucket: `${PROJECT}.appspot.com` }, `c${n++}`);
  const auth = getAuth(app);
  connectAuthEmulator(auth, `http://${AUTH}`, { disableWarnings: true });
  const db = getFirestore(app);
  const [fh, fp] = FS.split(':');
  connectFirestoreEmulator(db, fh, Number(fp));
  const storage = getStorage(app);
  const [sh, sp] = ST.split(':');
  connectStorageEmulator(storage, sh, Number(sp));
  return { app, auth, db, storage };
}

async function userWithData(c, { photo = true, locked = false, sessions = 2 } = {}) {
  const email = `e2e-${Date.now()}-${n}@example.test`;
  const cred = await createUserWithEmailAndPassword(c.auth, email, 'emulator-only-password');
  const uid = cred.user.uid;
  for (let i = 0; i < sessions; i++) {
    await setDoc(doc(c.db, `artifacts/${APP_ID}/users/${uid}/sessions/s${i}`), { title: `plan ${i}` });
  }
  await setDoc(doc(c.db, 'artifacts', APP_ID, 'users', uid, 'profile', 'public'), { displayName: 'Synthetic' });
  if (photo) {
    await uploadBytes(ref(c.storage, `profile_photos/${uid}`), new Uint8Array([137, 80, 78, 71]),
                      { contentType: 'image/png', customMetadata: locked ? { locked: 'true' } : {} });
  }
  return { uid, email, cred };
}

async function photoExists(storage, uid) {
  try { await getMetadata(ref(storage, `profile_photos/${uid}`)); return true; }
  catch (e) { if (e.code === 'storage/object-not-found') return false; throw e; }
}

test('owner deletion removes sessions, profile, photo, then the auth user; nothing is left behind', async () => {
  const c = await client();
  const u = await userWithData(c);
  assert.equal(await photoExists(c.storage, u.uid), true);
  const result = await deleteAccountData(c.db, c.storage, APP_ID, u.uid);
  assert.deepEqual(result, { sessionsDeleted: 2, photo: 'deleted' });
  assert.equal((await getDocs(collection(c.db, `artifacts/${APP_ID}/users/${u.uid}/sessions`))).size, 0);
  assert.equal((await getDoc(doc(c.db, 'artifacts', APP_ID, 'users', u.uid, 'profile', 'public'))).exists(), false);
  assert.equal(await photoExists(c.storage, u.uid), false);
  await c.auth.currentUser.delete();
  assert.equal(c.auth.currentUser, null);
  await deleteApp(c.app);
});

test('repeating the deletion is safe (idempotent): no photo is "absent", not an error', async () => {
  const c = await client();
  const u = await userWithData(c);
  await deleteAccountData(c.db, c.storage, APP_ID, u.uid);
  assert.deepEqual(await deleteAccountData(c.db, c.storage, APP_ID, u.uid), { sessionsDeleted: 0, photo: 'absent' });
  await c.auth.currentUser.delete();
  await deleteApp(c.app);
});

test('a user without a photo is deleted cleanly', async () => {
  const c = await client();
  const u = await userWithData(c, { photo: false, sessions: 0 });
  assert.deepEqual(await deleteAccountData(c.db, c.storage, APP_ID, u.uid), { sessionsDeleted: 0, photo: 'absent' });
  await c.auth.currentUser.delete();
  await deleteApp(c.app);
});

test('another signed-in user cannot delete or read the owner\'s photo or data (rules)', async () => {
  const owner = await client();
  const o = await userWithData(owner);
  const other = await client();
  await userWithData(other, { photo: false, sessions: 0 });
  await assert.rejects(deleteObject(ref(other.storage, `profile_photos/${o.uid}`)), { code: 'storage/unauthorized' });
  await assert.rejects(getDoc(doc(other.db, 'artifacts', APP_ID, 'users', o.uid, 'profile', 'public')),
                       (e) => e.code === 'permission-denied');
  // the other user running the deletion code against the owner's uid is refused at the first Firestore read
  await assert.rejects(deleteAccountData(other.db, other.storage, APP_ID, o.uid), (e) => e.code === 'permission-denied');
  assert.equal(await photoExists(owner.storage, o.uid), true);
  await deleteAccountData(owner.db, owner.storage, APP_ID, o.uid);
  await owner.auth.currentUser.delete();
  await other.auth.currentUser.delete();
  await deleteApp(owner.app); await deleteApp(other.app);
});

test('signed-out deletion is refused by the rules', async () => {
  const c = await client();
  const u = await userWithData(c);
  const uid = u.uid;
  await signOut(c.auth);
  await assert.rejects(deleteAccountData(c.db, c.storage, APP_ID, uid), (e) => e.code === 'permission-denied');
  await deleteApp(c.app);
});

test('partial failure: a refused photo delete is logged, the rest completes, and the orphaned photo is detectable',
  async () => {
    const c = await client();
    const u = await userWithData(c, { locked: true });
    const warnings = [];
    const result = await deleteAccountData(c.db, c.storage, APP_ID, u.uid, (m, code) => warnings.push(code));
    assert.deepEqual(result, { sessionsDeleted: 2, photo: 'refused' });
    assert.deepEqual(warnings, ['storage/unauthorized']);
    assert.equal((await getDoc(doc(c.db, 'artifacts', APP_ID, 'users', u.uid, 'profile', 'public'))).exists(), false);
    assert.equal(await photoExists(c.storage, u.uid), true);           // the orphan the current design leaves
    await c.auth.currentUser.delete();
    await deleteApp(c.app);
  });
