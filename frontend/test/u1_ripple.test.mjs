// Final UI/UX polish (2026-12-06): lib/ripple.ts is purely visual. These tests use small
// DOM stand-ins (the suite has no DOM library) to pin the correctness rules:
// no ripple on disabled / aria-disabled / aria-busy controls, at most two waves per control,
// nothing under reduced motion or for non-primary buttons, and the listener never calls
// preventDefault or stopPropagation (so clicks, submission and keyboard activation are untouched).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnRipple, installRipple } from '../lib/ripple.ts';

class FakeEl {
  constructor(attrs = {}, props = {}) {
    this.attrs = attrs; this.children = []; this.style = {}; this.listeners = {};
    this.rect = { left: 100, top: 50, width: 200, height: 40 };
    Object.assign(this, props);
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getBoundingClientRect() { return this.rect; }
  querySelectorAll() { return this.children.filter((c) => c.className === 'gw-ripple-wave'); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
  closest(sel) { return sel === '.gw-ripple' ? this.host ?? null : null; }
}

function withDom(fn, { reduced = false } = {}) {
  const docListeners = {};
  const win = {
    HTMLElement: FakeEl,
    matchMedia: () => ({ matches: reduced }),
    setTimeout: () => 0,
  };
  const doc = {
    defaultView: win, activeElement: null,
    createElement: () => new FakeEl(),
    addEventListener: (t, f) => { docListeners[t] = f; },
    removeEventListener: (t) => { delete docListeners[t]; },
  };
  const saved = { document: globalThis.document, window: globalThis.window };
  globalThis.document = doc; globalThis.window = win;
  try { return fn({ doc, docListeners }); } finally { globalThis.document = saved.document; globalThis.window = saved.window; }
}

test('U1a ripple starts at the press point and is big enough to reach the far corner', () => withDom(() => {
  const host = new FakeEl();
  const wave = spawnRipple(host, 110, 60); // 10px, 10px inside the control
  assert.ok(wave);
  assert.equal(wave.attrs['aria-hidden'], 'true');
  const r = Math.hypot(190, 30);
  assert.equal(wave.style.width, `${r * 2}px`);
  assert.equal(wave.style.left, `${10 - r}px`);
}));

test('U1b no ripple on disabled, aria-disabled or aria-busy controls', () => withDom(() => {
  assert.equal(spawnRipple(new FakeEl({}, { disabled: true }), 1, 1), null);
  assert.equal(spawnRipple(new FakeEl({ 'aria-disabled': 'true' }), 1, 1), null);
  assert.equal(spawnRipple(new FakeEl({ 'aria-busy': 'true' }), 1, 1), null);
}));

test('U1c rapid presses keep at most two waves in one control', () => withDom(() => {
  const host = new FakeEl();
  for (let i = 0; i < 6; i++) spawnRipple(host, 120, 60);
  assert.equal(host.children.length, 2);
}));

test('U1d the listener never prevents or stops the event, and skips reduced motion and non-primary buttons', () => {
  const press = (opts, reduced) => withDom(({ doc, docListeners }) => {
    const host = new FakeEl();
    const target = new FakeEl(); target.host = host;
    const cleanup = installRipple(doc);
    let prevented = false; let stopped = false;
    docListeners.pointerdown({ button: 0, clientX: 120, clientY: 60, target, ...opts,
      preventDefault: () => { prevented = true; }, stopPropagation: () => { stopped = true; } });
    cleanup();
    assert.equal(prevented, false); assert.equal(stopped, false);
    assert.equal(docListeners.pointerdown, undefined, 'cleanup removes the listener');
    return host.children.length;
  }, { reduced });
  assert.equal(press({}, false), 1);
  assert.equal(press({ button: 2 }, false), 0);
  assert.equal(press({}, true), 0);
});
