// frontend/test/s6b1_profile_dates_sync.test.mjs
// S6-B1 - departure and return dates follow the same profile lifecycle as the
// treatment date: a saved profile reaches the next new plan request unchanged, a
// wipe removes them, a failed save changes nothing, and a running plan keeps its
// snapshot. Runs the real SessionProvider and useMedicalAgent; firebase/*, fetch
// and the DOM are stubs (same harness as s6b0_profile_sync.test.mjs).
import { register } from 'node:module';
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';

register('./support/firebase-stub-hooks.mjs', import.meta.url);
process.env.NEXT_PUBLIC_FIREBASE_API_KEY = 'stub';
process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID = 'stub';
process.env.NEXT_PUBLIC_FIREBASE_APP_ID = 'app';
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const noop = () => {};
const fakeDocument = { nodeType: 9, addEventListener: noop, removeEventListener: noop, activeElement: null };
fakeDocument.defaultView = globalThis;
globalThis.window = globalThis;
globalThis.document = fakeDocument;
globalThis.HTMLIFrameElement = class HTMLIFrameElement {};
const local = new Map();
globalThis.localStorage = {
  getItem: (k) => (local.has(k) ? local.get(k) : null), setItem: (k, v) => local.set(k, String(v)),
  removeItem: (k) => local.delete(k),
};

const React = (await import('react')).default;
const { act } = await import('react');
const { createRoot } = await import('react-dom/client');
const firebase = await import('./support/firebase-stub.mjs');
const { SessionProvider, SessionContext } = await import('../contexts/SessionContext.tsx');
const { useMedicalAgent } = await import('../hooks/useMedicalAgent.ts');

const PROFILE_PATH = 'artifacts/app/users/u1/profile/public';
const STORED = { nationality: 'Malaysian', originCity: 'Kuala Lumpur', medicalPurpose: 'Knee replacement' };
const DATES = { departureDate: '2026-12-01', returnDate: '2026-12-20', treatmentDate: '2026-12-03' };

let ctx; let agent; let root; let requests; let authorizations; let issuedSessions;
function Probe() { ctx = React.useContext(SessionContext); agent = useMedicalAgent('http://backend.test'); return null; }
const container = () => ({ nodeType: 1, nodeName: 'DIV', tagName: 'DIV', ownerDocument: fakeDocument,
  addEventListener: noop, removeEventListener: noop, childNodes: [], firstChild: null,
  appendChild: noop, removeChild: noop, insertBefore: noop, textContent: '' });
const settle = async () => { for (let i = 0; i < 5; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };

async function signedIn() {
  root = createRoot(container());
  await act(async () => root.render(React.createElement(SessionProvider, null, React.createElement(Probe))));
  await act(async () => firebase.emitAuth({ uid: 'u1', email: 'u1@example.test' }));
  await settle();
}
async function save(fields) {
  let loaded; let ok;
  await act(async () => { loaded = await ctx.fetchUserProfile('u1'); });
  await act(async () => { ok = await ctx.saveUserProfile('u1', { ...loaded, ...fields }); });
  await settle();
  return ok;
}
async function newPlan() { await act(async () => { await ctx.startNewPlan(); }); await settle(); return ctx.sessionState; }
async function sent(session) {
  await act(async () => { await agent.sendMessage('I need a knee replacement', session); });
  assert.match(authorizations.at(-1) ?? '', new RegExp(`^Bearer token-${session.userId}-\\d+$`));
  assert.ok(issuedSessions.includes(requests.at(-1).session_id));
  return requests.at(-1).session_state.user_profile;
}

beforeEach(() => {
  firebase.store.clear(); firebase.writes.length = 0; firebase.reads.length = 0; firebase.deletes.length = 0;
  Object.assign(firebase.control, { failNextSetDoc: false, holdNextSetDoc: null, failNextDeleteDoc: false, holdNextDeleteDoc: null });
  local.clear();
  firebase.store.set(PROFILE_PATH, { ...STORED });
  requests = [];
  authorizations = [];
  issuedSessions = [];
  globalThis.fetch = async (url, init) => {
    const authorization = init.headers.Authorization;
    if (url.endsWith('/sessions')) {
      issuedSessions.push(crypto.randomUUID());
      return { ok: true, status: 201, json: async () => ({ session_id: issuedSessions.at(-1) }) };
    }
    assert.ok(url.endsWith('/chat/stream'), url);
    requests.push(JSON.parse(init.body));
    authorizations.push(authorization);
    return { ok: true, status: 200, body: { getReader: () => ({ read: async () => ({ done: true }) }) } };
  };
});
afterEach(async () => { await act(async () => root.unmount()); });

test('S6B1-PD1 saved trip dates reach the next new plan request exactly as entered', async () => {
  await signedIn();
  const running = ctx.sessionState;
  assert.equal(await save(DATES), true);
  const profile = await sent(await newPlan());
  assert.deepEqual({ departureDate: profile.departureDate, returnDate: profile.returnDate,
                     treatmentDate: profile.treatmentDate }, DATES);
  assert.equal(profile.nationality, 'Malaysian');                              // other fields intact
  assert.equal(running.profileData.departureDate, undefined);                  // the earlier plan's snapshot
});

test('S6B1-PD2 a wipe removes the dates from the next new plan', async () => {
  await signedIn();
  assert.equal(await save(DATES), true);
  let ok;
  await act(async () => { ok = await ctx.deleteUserProfile('u1'); });
  await settle();
  assert.equal(ok, true);
  assert.deepEqual(await sent(await newPlan()), {});
});

test('S6B1-PD3 a failed save leaves the dates out of the next new plan', async () => {
  await signedIn();
  firebase.control.failNextSetDoc = true;
  assert.equal(await save(DATES), false);
  const profile = await sent(await newPlan());
  assert.equal(profile.departureDate, undefined);
  assert.equal(profile.returnDate, undefined);
});
