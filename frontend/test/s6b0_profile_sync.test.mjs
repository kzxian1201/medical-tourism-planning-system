// frontend/test/s6b0_profile_sync.test.mjs
// S6-B0 profile sync: a saved profile must reach the next new plan without a reload.
//
// What runs for real: SessionProvider (contexts/SessionContext.tsx) and the
// useMedicalAgent hook, mounted with react-dom/client, including their state,
// effects, startNewPlan, saveUserProfile, fetchUserProfile, loadPlan and the
// request body sendMessage posts to /chat/stream.
// What is mocked: every firebase/* module (support/firebase-stub.mjs, an
// in-memory Firestore with merge + deleteField semantics), fetch, and a minimal
// DOM container. No real Firebase project, browser or backend is involved.
// The profile page's save payload is reproduced from pages/profile/index.tsx
// (handleSaveProfile) because that component needs Next.js routing to mount.
import { register } from 'node:module';
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';

register('./support/firebase-stub-hooks.mjs', import.meta.url);

process.env.NEXT_PUBLIC_FIREBASE_API_KEY = 'stub';
process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID = 'stub';
process.env.NEXT_PUBLIC_FIREBASE_APP_ID = 'app';
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

// Minimal DOM: enough for createRoot to mount a tree that renders nothing.
const noop = () => {};
const fakeDocument = { nodeType: 9, addEventListener: noop, removeEventListener: noop, activeElement: null };
fakeDocument.defaultView = globalThis;
fakeDocument.documentElement = { nodeType: 1, ownerDocument: fakeDocument };
globalThis.window = globalThis;
globalThis.document = fakeDocument;
globalThis.HTMLIFrameElement = class HTMLIFrameElement {};       // checked by React's commit phase
const local = new Map();
globalThis.localStorage = {
  getItem: (k) => (local.has(k) ? local.get(k) : null),
  setItem: (k, v) => local.set(k, String(v)),
  removeItem: (k) => local.delete(k),
};

const React = (await import('react')).default;
const { act } = await import('react');
const { createRoot } = await import('react-dom/client');
const firebase = await import('./support/firebase-stub.mjs');
const { SessionProvider, SessionContext } = await import('../contexts/SessionContext.tsx');
const { useMedicalAgent } = await import('../hooks/useMedicalAgent.ts');

const PROFILE_PATH = 'artifacts/app/users/u1/profile/public';
const STORED_PROFILE = {
  nationality: 'Malaysian', originCity: 'Kuala Lumpur', estimatedBudget: '5000',
  medicalPurpose: 'Knee replacement', medicalHistory: 'Asthma',
  dietaryNeeds: ['Halal'], accessibilityNeeds: [], medicalAllergies: [],
  departureDate: '2026-12-01', returnDate: '2026-12-20',
  origin_city: 'stale snake_case copy',             // removed by the page's deleteField()
};

let ctx;
let agent;
let root;
let requests;
let authorizations;
let sessionAuthorizations;
let issuedSessions;

function Probe() {
  ctx = React.useContext(SessionContext);
  agent = useMedicalAgent('http://backend.test');
  return null;
}

const container = () => ({
  nodeType: 1, nodeName: 'DIV', tagName: 'DIV', ownerDocument: fakeDocument,
  addEventListener: noop, removeEventListener: noop, childNodes: [], firstChild: null,
  appendChild: noop, removeChild: noop, insertBefore: noop, textContent: '',
});

const settle = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
};

async function signedIn() {
  root = createRoot(container());
  await act(async () => root.render(React.createElement(SessionProvider, null, React.createElement(Probe))));
  await act(async () => firebase.emitAuth({ uid: 'u1', email: 'u1@example.test' }));
  await settle();                                   // profile fetched, first plan auto-started
}

/** What pages/profile/index.tsx handleSaveProfile sends. */
const pagePayload = (form) => ({
  ...form,
  origin_city: firebase.deleteField(), estimated_budget_usd: firebase.deleteField(),
  dietary_needs: firebase.deleteField(), accessibility_needs: firebase.deleteField(),
  medical_allergies: firebase.deleteField(),
});

/** The profile page: load, edit, save. Returns what saveUserProfile returned. */
async function editAndSave(changes) {
  let loaded;
  await act(async () => { loaded = await ctx.fetchUserProfile('u1'); });
  let ok;
  await act(async () => { ok = await ctx.saveUserProfile('u1', pagePayload({ ...loaded, ...changes })); });
  await settle();
  return ok;
}

async function startNewPlan() {
  await act(async () => { await ctx.startNewPlan(); });   // as the "New Plan" buttons call it
  await settle();
  return ctx.sessionState;
}

/** Every stream request carries the signed-in user's token and a server-issued session id. */
function assertAuthorized(uid) {
  assert.match(authorizations.at(-1) ?? '', new RegExp(`^Bearer token-${uid}-\\d+$`));
  assert.ok(issuedSessions.includes(requests.at(-1).session_id));
  assert.equal('user_id' in requests.at(-1), false);
}

/** The user_profile the backend receives for a message in `session`. */
async function sentProfile(session, text = 'I need a knee replacement') {
  await act(async () => { await agent.sendMessage(text, session); });
  assertAuthorized(session.userId);
  return requests.at(-1).session_state.user_profile;
}

beforeEach(() => {
  firebase.store.clear();
  firebase.writes.length = 0;
  firebase.reads.length = 0;
  firebase.deletes.length = 0;
  firebase.control.failNextSetDoc = false;
  firebase.control.holdNextSetDoc = null;
  firebase.control.failNextDeleteDoc = false;
  firebase.control.holdNextDeleteDoc = null;
  local.clear();
  firebase.store.set(PROFILE_PATH, structuredClone(STORED_PROFILE));
  requests = [];
  authorizations = [];
  sessionAuthorizations = [];
  issuedSessions = [];
  globalThis.fetch = async (url, init) => {
    const authorization = init.headers.Authorization;
    if (url.endsWith('/sessions')) {
      sessionAuthorizations.push(authorization);
      issuedSessions.push(crypto.randomUUID());
      return { ok: true, status: 201, json: async () => ({ session_id: issuedSessions.at(-1) }) };
    }
    assert.ok(url.endsWith('/chat/stream'), url);
    requests.push(JSON.parse(init.body));
    authorizations.push(authorization);
    return { ok: true, status: 200, body: { getReader: () => ({ read: async () => ({ done: true }) }) } };
  };
});

afterEach(async () => {
  await act(async () => root.unmount());
});

test('S6B0-PS1 saved treatmentDate reaches the next new plan request without a reload', async () => {
  await signedIn();
  const before = ctx.sessionState;
  assert.ok(before.sessionId, 'first plan auto-started');
  assert.equal(before.profileData.treatmentDate, undefined);

  assert.equal(await editAndSave({ treatmentDate: '2026-12-05' }), true);
  const plan = await startNewPlan();
  const sent = await sentProfile(plan);

  assert.notEqual(plan.sessionId, before.sessionId);
  assert.equal(requests.at(-1).session_id, plan.sessionId);
  assert.equal(sent.treatmentDate, '2026-12-05');                  // exactly what was entered
  // Not inferred or replaced; the other dates and fields are intact.
  assert.equal(sent.departureDate, '2026-12-01');
  assert.equal(sent.returnDate, '2026-12-20');
  const { origin_city, ...kept } = STORED_PROFILE;
  assert.deepEqual(sent, { ...kept, treatmentDate: '2026-12-05' });
  assert.equal('origin_city' in sent, false);                        // deleteField() honoured
  assert.deepEqual(ctx.profileData, firebase.store.get(PROFILE_PATH)); // context == stored doc
});

test('S6B0-PS2 a failed save leaves the context and the next plan unchanged', async () => {
  await signedIn();
  await act(async () => { await ctx.fetchUserProfile('u1'); });
  const contextBefore = ctx.profileData;

  firebase.control.failNextSetDoc = true;
  let ok;
  await act(async () => { ok = await ctx.saveUserProfile('u1', pagePayload({ ...STORED_PROFILE, treatmentDate: '2026-12-05' })); });
  await settle();

  assert.equal(ok, false);
  assert.equal(ctx.profileData, contextBefore);                      // same object: no state change
  assert.equal((await sentProfile(await startNewPlan())).treatmentDate, undefined);
});

test('S6B0-PS3 an empty treatmentDate stays empty (the backend reads it as missing)', async () => {
  await signedIn();
  assert.equal(await editAndSave({ treatmentDate: '2026-12-05' }), true);
  assert.equal(await editAndSave({ treatmentDate: '' }), true);
  const sent = await sentProfile(await startNewPlan());
  assert.equal(sent.treatmentDate, '');
  assert.equal(sent.departureDate, '2026-12-01');
});

test('S6B0-PS4 saving does not change a plan that is already running or paused', async () => {
  await signedIn();
  const running = ctx.sessionState;

  assert.equal(await editAndSave({ treatmentDate: '2026-12-05' }), true);

  // The current session is untouched in memory and in its next request...
  assert.equal(ctx.sessionState.sessionId, running.sessionId);
  assert.equal(ctx.sessionState.profileData.treatmentDate, undefined);
  assert.equal((await sentProfile(ctx.sessionState, '{"type":"select","selected_id":"kl-1"}')).treatmentDate, undefined);

  // ...and when it is reopened later (e.g. a paused plan from the history page).
  await startNewPlan();
  let loaded;
  await act(async () => { loaded = await ctx.loadPlan(running.sessionId, 'u1'); });
  await settle();
  assert.equal(loaded, true);
  assert.equal(ctx.sessionState.sessionId, running.sessionId);
  assert.equal(ctx.sessionState.profileData.treatmentDate, undefined);
  assert.equal((await sentProfile(ctx.sessionState)).treatmentDate, undefined);
});

test('S6B0-PS5 a save finishing after sign-out does not bring the profile back', async () => {
  await signedIn();
  let release;
  firebase.control.holdNextSetDoc = new Promise((r) => { release = r; });
  let pending;
  await act(async () => { pending = ctx.saveUserProfile('u1', pagePayload({ ...STORED_PROFILE, treatmentDate: '2026-12-05' })); });

  await act(async () => firebase.emitAuth(null));                    // signed out meanwhile
  await settle();
  release();
  await act(async () => { assert.equal(await pending, true); });
  await settle();

  assert.equal(ctx.profileData, null);
});

test('S6B0-PS6 save makes no extra profile read and does not toggle profile loading', async () => {
  await signedIn();
  await act(async () => { await ctx.fetchUserProfile('u1'); });
  const plan = ctx.sessionState.sessionId;
  const writesBefore = firebase.writes.length;
  const readsBefore = firebase.reads.length;
  const loadingSeen = [];
  const watch = setInterval(() => loadingSeen.push(ctx.isProfileLoading), 0);
  await act(async () => { await ctx.saveUserProfile('u1', pagePayload({ ...STORED_PROFILE, treatmentDate: '2026-12-05' })); });
  await settle();
  clearInterval(watch);

  assert.equal(firebase.writes.length, writesBefore + 1);            // exactly the profile write
  assert.equal(firebase.writes.at(-1).path, PROFILE_PATH);
  assert.equal(firebase.reads.length, readsBefore);                  // no re-read of the profile
  assert.ok(!loadingSeen.includes(true));
  assert.equal(ctx.isProfileLoading, false);
  assert.equal(ctx.sessionState.sessionId, plan);                    // the save starts no plan
  assert.equal(ctx.profileData.treatmentDate, '2026-12-05');
});

// ---------------------------------------------------------------------------
// Profile wipe ("wipe system memory" on the profile page -> deleteUserProfile)
// ---------------------------------------------------------------------------

/** The form the profile page shows after a successful wipe (pages/profile/index.tsx). */
const WIPED_FORM = {
  profilePhotoUrl: '', isPersonalizationEnabled: true, nationality: '', originCity: '', treatmentDate: '',
  estimatedBudget: '', medicalPurpose: '', medicalHistory: '', dietaryNeeds: [], accessibilityNeeds: [], medicalAllergies: [],
};

async function wipe() {
  let ok;
  await act(async () => { ok = await ctx.deleteUserProfile('u1'); });
  await settle();
  return ok;
}

test('S6B0-WS1 a wiped profile is not sent to the next new plan; earlier plans keep theirs', async () => {
  await signedIn();
  assert.equal(await editAndSave({ treatmentDate: '2026-12-05' }), true);
  const running = await startNewPlan();                              // started with the full profile
  assert.equal(running.profileData.treatmentDate, '2026-12-05');

  assert.equal(await wipe(), true);
  assert.equal(firebase.store.has(PROFILE_PATH), false);             // deleted in Firestore
  assert.deepEqual(firebase.deletes, [PROFILE_PATH]);
  assert.deepEqual(ctx.profileData, {});                             // what a fetch of a missing doc gives

  // The plan that is running (or paused) keeps its snapshot, in memory and in requests.
  assert.equal(ctx.sessionState.sessionId, running.sessionId);
  assert.equal(ctx.sessionState.profileData.treatmentDate, '2026-12-05');
  assert.equal((await sentProfile(ctx.sessionState, '{"type":"select","selected_id":"kl-1"}')).treatmentDate,
               '2026-12-05');

  // A new plan, without a reload, gets none of the wiped fields.
  const fresh = await startNewPlan();
  assert.deepEqual(await sentProfile(fresh), {});

  // Reopening the older plan still shows its own snapshot.
  let loaded;
  await act(async () => { loaded = await ctx.loadPlan(running.sessionId, 'u1'); });
  await settle();
  assert.equal(loaded, true);
  assert.equal(ctx.sessionState.profileData.treatmentDate, '2026-12-05');
  assert.equal(ctx.sessionState.profileData.nationality, 'Malaysian');
});

test('S6B0-WS2 saving after a wipe sends only the new values, nothing wiped comes back', async () => {
  await signedIn();
  assert.equal(await editAndSave({ treatmentDate: '2026-12-05' }), true);
  assert.equal(await wipe(), true);

  let ok;
  const form = { ...WIPED_FORM, nationality: 'Indonesian', originCity: 'Medan', treatmentDate: '2027-01-10' };
  await act(async () => { ok = await ctx.saveUserProfile('u1', pagePayload(form)); });
  await settle();
  assert.equal(ok, true);

  const sent = await sentProfile(await startNewPlan());
  assert.deepEqual(sent, form);                                      // e.g. no departureDate, medicalPurpose 'Knee...'
  assert.deepEqual(ctx.profileData, firebase.store.get(PROFILE_PATH));
});

test('S6B0-WS3 a failed wipe leaves the context and the next plan unchanged', async () => {
  await signedIn();
  assert.equal(await editAndSave({ treatmentDate: '2026-12-05' }), true);
  const contextBefore = ctx.profileData;

  firebase.control.failNextDeleteDoc = true;
  assert.equal(await wipe(), false);

  assert.equal(firebase.store.has(PROFILE_PATH), true);              // still stored...
  assert.equal(ctx.profileData, contextBefore);                      // ...and the context says so (same object)
  assert.equal((await sentProfile(await startNewPlan())).treatmentDate, '2026-12-05');
});

test('S6B0-WS4 a wipe finishing after sign-out does not create a profile', async () => {
  await signedIn();
  let release;
  firebase.control.holdNextDeleteDoc = new Promise((r) => { release = r; });
  let pending;
  await act(async () => { pending = ctx.deleteUserProfile('u1'); });

  await act(async () => firebase.emitAuth(null));
  await settle();
  release();
  await act(async () => { assert.equal(await pending, true); });
  await settle();

  assert.equal(ctx.profileData, null);
});

const U2_PATH = 'artifacts/app/users/u2/profile/public';
const U2_PROFILE = { nationality: 'Thai', originCity: 'Bangkok', treatmentDate: '2027-03-03' };

test('S6B0-WS5 a wipe of user u1 finishing after switching to u2 does not clear u2', async () => {
  await signedIn();
  firebase.store.set(U2_PATH, { ...U2_PROFILE });
  let release;
  firebase.control.holdNextDeleteDoc = new Promise((r) => { release = r; });
  let pending;
  await act(async () => { pending = ctx.deleteUserProfile('u1'); });

  await act(async () => firebase.emitAuth({ uid: 'u2', email: 'u2@example.test' }));
  await settle();
  assert.deepEqual(ctx.profileData, U2_PROFILE);
  release();
  await act(async () => { assert.equal(await pending, true); });
  await settle();

  assert.deepEqual(ctx.profileData, U2_PROFILE);
});

test('S6B0-PS7 a save for u1 finishing after switching to u2 does not change u2', async () => {
  await signedIn();
  firebase.store.set(U2_PATH, { ...U2_PROFILE });
  let release;
  firebase.control.holdNextSetDoc = new Promise((r) => { release = r; });
  let pending;
  await act(async () => { pending = ctx.saveUserProfile('u1', pagePayload({ ...STORED_PROFILE, treatmentDate: '2026-12-05' })); });

  await act(async () => firebase.emitAuth({ uid: 'u2', email: 'u2@example.test' }));
  await settle();
  release();
  await act(async () => { assert.equal(await pending, true); });
  await settle();

  assert.deepEqual(ctx.profileData, U2_PROFILE);
});

// ---------------------------------------------------------------------------
// R1: a write finishing in the SAME tick as an auth change, before React has
// re-rendered or run any effect for that change (the window the audit found).
// ---------------------------------------------------------------------------

/**
 * Start a u1 save or wipe, then inside ONE act scope: change auth, let the write
 * finish, and await it. React renders nothing until the scope ends, so the write's
 * continuation runs while the committed tree still says u1 - asserted via ctx.userId.
 */
async function finishDuringAuthChange(kind, nextUser) {
  let release;
  const gate = new Promise((r) => { release = r; });
  if (kind === 'save') firebase.control.holdNextSetDoc = gate;
  else firebase.control.holdNextDeleteDoc = gate;
  let pending;
  await act(async () => {
    pending = kind === 'save'
      ? ctx.saveUserProfile('u1', pagePayload({ ...STORED_PROFILE, treatmentDate: '2027-01-01' }))
      : ctx.deleteUserProfile('u1');
  });
  assert.equal(ctx.userId, 'u1');

  const window = {};
  await act(async () => {
    firebase.emitAuth(nextUser);
    window.atRelease = ctx.userId;
    release();
    window.result = await pending;
    window.atCompletion = ctx.userId;
  });
  await settle();
  // The write completed while React still had u1 committed: the old effect-based
  // ref would still have said u1 here.
  assert.equal(window.atRelease, 'u1');
  assert.equal(window.atCompletion, 'u1');
  assert.equal(window.result, true);
  assert.equal(ctx.userId, nextUser ? nextUser.uid : null);   // and the switch did happen afterwards
}

const U2 = { uid: 'u2', email: 'u2@example.test' };

test('S6B0-RS1 u1 save finishing in the same tick as a switch to u2 never reaches u2', async () => {
  await signedIn();
  firebase.store.set(U2_PATH, { ...U2_PROFILE });

  await finishDuringAuthChange('save', U2);

  assert.equal(firebase.store.get(PROFILE_PATH).treatmentDate, '2027-01-01');   // u1's write did persist
  assert.deepEqual(ctx.profileData, U2_PROFILE);                                 // u2 context untouched
  const sent = await sentProfile(await startNewPlan());
  assert.deepEqual(sent, U2_PROFILE);                                            // no u1 field, no u1 date
  assertAuthorized('u2');                                                        // identity comes from u2's token
  assert.match(sessionAuthorizations.at(-1), /^Bearer token-u2-\d+$/);
});

test('S6B0-RS2 u1 wipe finishing in the same tick as a switch to u2 does not clear u2', async () => {
  await signedIn();
  firebase.store.set(U2_PATH, { ...U2_PROFILE });

  await finishDuringAuthChange('wipe', U2);

  assert.equal(firebase.store.has(PROFILE_PATH), false);                         // u1 really deleted
  assert.deepEqual(ctx.profileData, U2_PROFILE);
  assert.deepEqual(await sentProfile(await startNewPlan()), U2_PROFILE);
});

test('S6B0-RS3 save finishing in the same tick as sign-out leaves no profile', async () => {
  await signedIn();
  await finishDuringAuthChange('save', null);
  assert.equal(ctx.profileData, null);
});

test('S6B0-RS4 wipe finishing in the same tick as sign-out leaves no profile', async () => {
  await signedIn();
  await finishDuringAuthChange('wipe', null);
  assert.equal(ctx.profileData, null);
});
