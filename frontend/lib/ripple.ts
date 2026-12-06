// frontend/lib/ripple.ts
// Interaction-driven ripple feedback (final UI/UX polish, 2026-12-06).
//
// One delegated listener on the document, installed once from pages/_app.tsx. Any element with
// the `gw-ripple` class gets a short ripple from the pointer position when it is pressed.
//
// Correctness rules:
// - Purely visual. It never calls preventDefault or stopPropagation, so clicks, form submission
//   and keyboard activation run exactly as before, and it adds no delay.
// - Nothing happens on disabled, aria-disabled or aria-busy controls: the feedback reflects the
//   real state of the control.
// - Nothing happens under prefers-reduced-motion.
// - The ripple span is aria-hidden with pointer-events: none (styles/globals.css), so it never
//   changes the click target or the accessible name. It removes itself when its animation ends,
//   and at most two ripples stay in one control, so rapid presses don't pile up.
// - Keyboard presses (Enter / Space) on a focused control ripple from its centre.

const REDUCE = '(prefers-reduced-motion: reduce)';
const MAX_PER_HOST = 2;

const isInactive = (el: Element): boolean =>
  (el as HTMLButtonElement).disabled === true ||
  el.getAttribute('aria-disabled') === 'true' ||
  el.getAttribute('aria-busy') === 'true';

export function spawnRipple(host: HTMLElement, clientX?: number, clientY?: number): HTMLSpanElement | null {
  if (isInactive(host)) return null;
  const rect = host.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0) return null;
  const x = clientX === undefined ? rect.width / 2 : clientX - rect.left;
  const y = clientY === undefined ? rect.height / 2 : clientY - rect.top;
  // Big enough to reach the farthest corner from the press point.
  const r = Math.hypot(Math.max(x, rect.width - x), Math.max(y, rect.height - y));

  const existing = host.querySelectorAll(':scope > .gw-ripple-wave');
  for (let i = 0; i <= existing.length - MAX_PER_HOST; i++) existing[i].remove();

  const wave = document.createElement('span');
  wave.className = 'gw-ripple-wave';
  wave.setAttribute('aria-hidden', 'true');
  wave.style.left = `${x - r}px`;
  wave.style.top = `${y - r}px`;
  wave.style.width = wave.style.height = `${r * 2}px`;
  const done = () => wave.remove();
  wave.addEventListener('animationend', done, { once: true });
  window.setTimeout(done, 900); // safety net if animationend never fires
  host.appendChild(wave);
  return wave;
}

export function installRipple(doc: Document = document): () => void {
  const win = doc.defaultView;
  if (!win) return () => {};
  const reduced = () => win.matchMedia?.(REDUCE).matches ?? false;

  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0 || reduced()) return;
    const host = (e.target as Element | null)?.closest?.('.gw-ripple');
    if (host instanceof win.HTMLElement) spawnRipple(host, e.clientX, e.clientY);
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if ((e.key !== 'Enter' && e.key !== ' ') || e.repeat || reduced()) return;
    const host = (e.target as Element | null)?.closest?.('.gw-ripple');
    if (host instanceof win.HTMLElement && host === doc.activeElement) spawnRipple(host);
  };

  doc.addEventListener('pointerdown', onPointerDown, { passive: true });
  doc.addEventListener('keydown', onKeyDown);
  return () => {
    doc.removeEventListener('pointerdown', onPointerDown);
    doc.removeEventListener('keydown', onKeyDown);
  };
}
