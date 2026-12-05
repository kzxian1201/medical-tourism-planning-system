// frontend/test/p6_account_deletion_photo.test.mjs
// Privacy (master completion sprint, 2026-12-05): closing an account also deletes the uploaded
// profile photo (Firebase Storage profile_photos/{uid}), which was previously left behind.
// Source-level checks. 2026-12-05 (later): the data steps moved, unchanged, to lib/accountData.ts so that the
// Firebase Emulator test (test/emulator/account_deletion.emulator.mjs) runs them against real emulators.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const read = (p) => readFileSync(fileURLToPath(new URL(p, import.meta.url)), 'utf8');
const src = read('../contexts/SessionContext.tsx');
const lib = read('../lib/accountData.ts');
const start = src.indexOf('const deleteAccount = useCallback');
const body = src.slice(start, src.indexOf('}, [firebaseUserId, handleAuthError, reauthenticateUser]);', start));

test('deleteAccount deletes the uploaded profile photo of the signed-in user', () => {
  assert.ok(start > 0 && body.length > 0, 'deleteAccount not found');
  assert.match(src, /import \{ deleteAccountData \} from '\.\.\/lib\/accountData'/);
  assert.match(body, /deleteAccountData\(dbInstance, storageInstance, appId, firebaseUserId\)/);
  assert.match(lib, /import \{[^}]*\bdeleteObject\b[^}]*\} from 'firebase\/storage'/);
  assert.match(lib, /deleteObject\(ref\(storage, `profile_photos\/\$\{uid\}`\)\)/);
});

test('the data is deleted after re-authentication and before the auth user is deleted', () => {
  const reauth = body.indexOf('reauthenticateUser(');
  const data = body.indexOf('deleteAccountData(');
  const user = body.indexOf('currentUser.delete()');
  assert.ok(reauth >= 0 && reauth < data && data < user);
  const sessions = lib.indexOf('getDocs(');
  const profile = lib.indexOf("'profile', 'public'");
  const photo = lib.indexOf('deleteObject(');
  assert.ok(sessions >= 0 && sessions < profile && profile < photo);
});

test('a missing photo is not an error and a refused delete does not stop account deletion', () => {
  assert.match(lib, /storage\/object-not-found/);
  const tryBlock = lib.slice(lib.indexOf('try {', lib.indexOf('if (storage)')));
  assert.match(tryBlock, /catch \(photoError: any\)/);
  assert.doesNotMatch(tryBlock, /throw photoError/);
});
