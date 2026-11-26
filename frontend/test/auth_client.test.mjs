// frontend/test/auth_client.test.mjs
// Wave 2 - the frontend's side of authentication (AT-44, account switching).
//
// Runs the real backendClient, SessionProvider and useMedicalAgent; firebase/*
// and fetch are replaced. Not a browser test and no real Firebase project.
import { register } from 'node:module';
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

register('./support/firebase-stub-hooks.mjs', import.meta.url);

process.env.NEXT_PUBLIC_FIREBASE_API_KEY = 'stub';
process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID = 'stub';
process.env.NEXT_PUBLIC_FIREBASE_APP_ID = 'app';
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const noop = () => {};
const fakeDocument = { nodeType: 9, addEventListener: noop, removeEventListener: noop, activeElement: null };
fakeDocument.defaultView = globalThis;
fakeDocument.documentElement = { nodeType: 1, ownerDocument: fakeDocument };
globalThis.window = globalThis;
globalThis.document = fakeDocument;
globalThis.HTMLIFrameElement = class HTMLIFrameElement {};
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
const { BackendError, createBackendSession, messageForError, messageForStatus, postAsUser } =
  await import('../lib/backendClient.ts');

const U1 = { uid: 'u1', email: 'u1@example.test' };
const U2 = { uid: 'u2', email: 'u2@example.test' };
const SID = '11111111-2222-4333-8444-555555555555';

// --- fetch double ------------------------------------------------------------
let calls;
let answer;            // (call) => response | throws
const json = (status, body) => ({ ok: status < 400, status, json: async () => body });
const emptyStream = () => ({ ok: true, status: 200, body: { getReader: () => ({ read: async () => ({ done: true }) }) } });
const streamOf = (...events) => {
  const chunks = events.map((e) => new TextEncoder().encode(`data: ${JSON.stringify(e)}\n\n`));
  return { ok: true, status: 200, body: { getReader: () => ({
    read: async () => (chunks.length ? { done: false, value: chunks.shift() } : { done: true }) }) } };
};
const isSessions = (call) => call.url.endsWith('/sessions');
const usual = (call) => (isSessions(call) ? json(201, { session_id: crypto.randomUUID() }) : emptyStream());

// --- console: nothing may leak ----------------------------------------------
const consoleNames = ['log', 'warn', 'error', 'info', 'debug'];
const realConsole = Object.fromEntries(consoleNames.map((n) => [n, console[n]]));
let printed;

let ctx; let agent; let root;
function Probe() {
  ctx = React.useContext(SessionContext);
  agent = useMedicalAgent('http://backend.test/');
  return null;
}
const container = () => ({
  nodeType: 1, nodeName: 'DIV', tagName: 'DIV', ownerDocument: fakeDocument,
  addEventListener: noop, removeEventListener: noop, childNodes: [], firstChild: null,
  appendChild: noop, removeChild: noop, insertBefore: noop, textContent: '',
});
const settle = async () => {
  for (let i = 0; i < 6; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
};
async function mount() {
  root = createRoot(container());
  await act(async () => root.render(React.createElement(SessionProvider, null, React.createElement(Probe))));
}
async function signIn(user = U1) {
  if (!root) await mount();
  await act(async () => firebase.emitAuth(user));
  await settle();
}
const say = async (text = 'hello', session = ctx.sessionState, resume = false) => {
  await act(async () => { await agent.sendMessage(text, session, resume); });
  await settle();
};
const chats = () => calls.filter((c) => !isSessions(c));
const lastAgentMessage = () => agent.messages.filter((m) => m.sender === 'agent').at(-1)?.content;

beforeEach(() => {
  firebase.store.clear(); firebase.writes.length = 0; firebase.tokenRequests.length = 0;
  Object.assign(firebase.control, { failNextSetDoc: false, holdNextSetDoc: null, failNextDeleteDoc: false, holdNextDeleteDoc: null });
  local.clear();
  root = null; calls = []; answer = usual; printed = [];
  for (const name of consoleNames) console[name] = (...args) => { printed.push(args.map(String).join(' ')); };
  globalThis.fetch = async (url, init) => {
    const call = { url, init, auth: init.headers.Authorization, body: JSON.parse(init.body) };
    calls.push(call);
    return answer(call);
  };
});
afterEach(async () => {
  if (root) await act(async () => root.unmount());
  Object.assign(console, realConsole);
});

// --- postAsUser ---------------------------------------------------------------

test('AC-1 the token is sent only in the Authorization header', async () => {
  await postAsUser('http://b/', '/x', { a: 1 }, async () => 'secret-token');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'http://b/x');
  assert.equal(calls[0].auth, 'Bearer secret-token');
  assert.ok(!calls[0].url.includes('secret') && !calls[0].init.body.includes('secret'));
  assert.ok(!printed.join('\n').includes('secret-token'));
});

for (const [name, source] of [['null', async () => null], ['empty', async () => ''], ['throwing', async () => { throw new Error('u1@example.test'); }]]) {
  test(`AC-2 without a token (${name}) nothing is sent`, async () => {
    await assert.rejects(postAsUser('http://b', '/x', {}, source), (e) => e instanceof BackendError && e.status === 401);
    assert.equal(calls.length, 0);
    assert.ok(!printed.join('\n').includes('example.test'));
  });
}

test('AC-3 a 401 is retried exactly once, with a refreshed token', async () => {
  const forced = [];
  answer = (c) => (c.auth === 'Bearer fresh' ? json(200, {}) : json(401, {}));
  const response = await postAsUser('http://b', '/x', {}, async (f) => { forced.push(f); return f ? 'fresh' : 'old'; });
  assert.equal(response.status, 200);
  assert.deepEqual(forced, [false, true]);
  assert.deepEqual(calls.map((c) => c.auth), ['Bearer old', 'Bearer fresh']);
});

test('AC-4 a second 401 stops there', async () => {
  answer = () => json(401, {});
  await assert.rejects(postAsUser('http://b', '/x', {}, async () => 't'), (e) => e.status === 401);
  assert.equal(calls.length, 2);
});

for (const status of [403, 404, 409, 422, 500, 503]) {
  test(`AC-5 ${status} is reported once, without a retry`, async () => {
    answer = () => json(status, { detail: 'server text' });
    await assert.rejects(postAsUser('http://b', '/x', {}, async () => 't'), (e) => e.status === status);
    assert.equal(calls.length, 1);
    assert.ok(messageForStatus(status).length > 10 && !messageForStatus(status).includes('server text'));
  });
}

test('AC-6 an unreachable backend is status 0; an abort stays an abort', async () => {
  answer = () => { throw new TypeError('fetch failed'); };
  await assert.rejects(postAsUser('http://b', '/x', {}, async () => 't'), (e) => e instanceof BackendError && e.status === 0);
  assert.match(messageForError(new BackendError(0)), /Connection error/);
  answer = () => { throw Object.assign(new Error('x'), { name: 'AbortError' }); };
  await assert.rejects(postAsUser('http://b', '/x', {}, async () => 't'), (e) => e.name === 'AbortError');
});

test('AC-7 a session id is only ever the one the server issued', async () => {
  answer = () => json(201, { session_id: SID });
  assert.equal(await createBackendSession('http://b', async () => 't'), SID);
  for (const body of [{}, { session_id: '' }, { session_id: 7 }, { session_id: 'abc' }, { session_id: null }, null]) {
    answer = () => json(201, body);
    await assert.rejects(createBackendSession('http://b', async () => 't'), BackendError);
  }
  answer = () => ({ ok: true, status: 201, json: async () => { throw new SyntaxError('x'); } });
  await assert.rejects(createBackendSession('http://b', async () => 't'), BackendError);
});

// --- SessionContext -------------------------------------------------------------

test('AC-8 the first plan uses the server id, and every request carries the token', async () => {
  let issued;
  answer = (c) => { if (!isSessions(c)) return emptyStream(); issued = crypto.randomUUID(); return json(201, { session_id: issued }); };
  await signIn();
  assert.equal(ctx.sessionState.sessionId, issued);
  assert.ok(firebase.store.has(`artifacts/app/users/u1/sessions/${issued}`));
  await say();
  assert.equal(chats().length, 1);
  assert.equal(chats()[0].body.session_id, issued);
  assert.equal('user_id' in chats()[0].body, false);
  for (const call of calls) assert.match(call.auth, /^Bearer token-u1-\d+$/);
});

test('AC-9 nothing is sent before sign-in', async () => {
  await mount();
  await settle();
  await act(async () => { await ctx.startNewPlan(); });
  await say('hello', { sessionId: SID, userId: null });
  assert.equal(calls.length, 0);
});

test('AC-10 a failed start is shown, writes nothing, and can be tried again', async () => {
  answer = () => json(503, {});
  await signIn();
  assert.equal(ctx.sessionState.sessionId, null);
  assert.equal(ctx.planError, messageForStatus(503));
  assert.equal([...firebase.store.keys()].filter((k) => k.includes('/sessions/')).length, 0);
  answer = usual;
  await act(async () => { await ctx.startNewPlan(); });
  await settle();
  assert.ok(ctx.sessionState.sessionId);
  assert.equal(ctx.planError, null);
});

test('AC-11 an account switch while a plan is being created gives it to neither account', async () => {
  await signIn();
  const before = [...firebase.store.keys()].filter((k) => k.includes('/sessions/'));
  let release;
  answer = async (c) => { if (isSessions(c)) await new Promise((r) => { release = r; }); return usual(c); };
  let pending;
  await act(async () => { pending = ctx.startNewPlan().catch(() => undefined); });
  await act(async () => firebase.emitAuth(U2));
  await settle();
  answer = usual;
  await act(async () => { release(); await pending; });
  await settle();
  const after = [...firebase.store.keys()].filter((k) => k.includes('/sessions/') && !before.includes(k));
  assert.equal(after.filter((k) => k.includes('/users/u1/')).length, 0);
  assert.notEqual(ctx.sessionState.userId, 'u1');
});

test('AC-12 a plan of the previous account is never sent with the new account token', async () => {
  await signIn();
  const old = ctx.sessionState;
  await signIn(U2);
  const before = calls.length;
  await say('hello', old);
  assert.equal(calls.length, before);
  assert.equal(lastAgentMessage(), messageForStatus(403));
  assert.equal(agent.needsNewPlan, true);
});

test('AC-13 a token that arrives after a switch is not used', async () => {
  await mount();
  let release;
  const slow = { ...U1, getIdToken: () => new Promise((r) => { release = () => r('token-u1-late'); }) };
  await act(async () => firebase.emitAuth(slow));
  await settle();                                             // the auto-started plan waits for the token
  await act(async () => firebase.emitAuth(U2));
  await act(async () => { release(); });
  await settle();
  assert.ok(calls.every((c) => c.auth !== 'Bearer token-u1-late'));
});

// --- useMedicalAgent -------------------------------------------------------------

test('AC-14 an expired sign-in refreshes once and goes on', async () => {
  await signIn();
  answer = (c) => (c.auth.endsWith('-0') ? json(401, {}) : streamOf({ type: 'token', content: 'welcome back' }));
  await say();
  assert.deepEqual(chats().map((c) => c.auth), ['Bearer token-u1-0', 'Bearer token-u1-1']);
  assert.equal(lastAgentMessage(), 'welcome back');
});

for (const [status, lost] of [[401, false], [403, true], [404, true], [409, false], [503, false]]) {
  test(`AC-15 ${status} gives a clear message${lost ? ' and offers a new plan' : ''}`, async () => {
    await signIn();
    answer = () => json(status, { detail: 'server text' });
    await say();
    assert.equal(lastAgentMessage(), messageForStatus(status));
    assert.equal(agent.needsNewPlan, lost);
    assert.equal(agent.isLoading, false);
  });
}

test('AC-16 an unreachable backend keeps the existing message', async () => {
  await signIn();
  answer = () => { throw new TypeError('fetch failed'); };
  await say();
  assert.match(lastAgentMessage(), /^Connection error\. Please check if backend is running/);
});

test('AC-17 sign-out aborts the running answer and clears what is shown', async () => {
  await signIn();
  let signal; let release;
  answer = (c) => {
    signal = c.init.signal;
    return { ok: true, status: 200, body: { getReader: () => ({
      read: () => new Promise((resolve) => { release = () => resolve({ done: true }); }) }) } };
  };
  let pending;
  await act(async () => { pending = agent.sendMessage('my private request', ctx.sessionState); });
  assert.equal(agent.messages.length, 1);
  await act(async () => firebase.emitAuth(null));
  await settle();
  assert.equal(signal.aborted, true);
  await act(async () => { release(); await pending; });
  await settle();
  assert.deepEqual(agent.messages, []);
  assert.equal(agent.interruptData, null);
});

test('AC-18 a late result of the previous account does not reach the new account', async () => {
  await signIn();
  let release;
  const late = { type: 'result', data: { status: 'plan_finalized', marker: 'u1-plan' } };
  answer = () => {
    let sent = false;
    return { ok: true, status: 200, body: { getReader: () => ({ read: async () => {
      if (sent) return { done: true };
      sent = true;
      await new Promise((r) => { release = r; });
      return { done: false, value: new TextEncoder().encode(`data: ${JSON.stringify(late)}\n\n`) };
    } }) } };
  };
  let pending;
  await act(async () => { pending = agent.sendMessage('x', ctx.sessionState); });
  answer = usual;
  await act(async () => firebase.emitAuth(U2));
  await settle();
  await act(async () => { release(); await pending; });
  await settle();
  assert.ok(!JSON.stringify(ctx.sessionState).includes('u1-plan'));
  assert.deepEqual(agent.messages, []);
});

test('AC-19 an interrupted step is shown as such', async () => {
  await signIn();
  answer = () => streamOf({ type: 'interrupted', step: 'medical_dept', content: 'was interrupted' });
  await say();
  assert.equal(agent.interruptedStep, 'medical_dept');
  assert.equal(agent.interruptData, null);
  assert.equal(lastAgentMessage(), 'was interrupted');
  const page = readFileSync(new URL('../pages/plan/index.tsx', import.meta.url), 'utf8');
  assert.match(page, /type: 'redo', target_node: interruptedStep \}/);              // the original request, unchanged
});

test('AC-20 no token, user id or email is stored or printed', async () => {
  await signIn();
  await say();
  answer = () => json(404, {});
  await say();
  const stored = JSON.stringify([...local.entries()]) + JSON.stringify([...firebase.store.values()]);
  const shown = printed.join('\n');
  assert.ok(!stored.includes('token-u1') && !shown.includes('token-u1'));
  assert.ok(!shown.includes('u1@example.test') && !shown.includes(ctx.sessionState.sessionId));
});

test('AC-21 every backend request in the source goes through the client', () => {
  for (const file of ['hooks/useMedicalAgent.ts', 'contexts/SessionContext.tsx', 'pages/plan/index.tsx', 'pages/plan/history.tsx']) {
    const source = readFileSync(new URL(`../${file}`, import.meta.url), 'utf8');
    assert.ok(!/\bfetch\(/.test(source), file);
    // Session ids are never made here. (history.tsx uses Math.random for a list key only.)
    if (!file.startsWith('pages/')) assert.ok(!/randomUUID|Math\.random/.test(source), file);
  }
});
