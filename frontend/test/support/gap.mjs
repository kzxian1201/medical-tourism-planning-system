// frontend/test/support/gap.mjs
// Strict expected failure, like pytest xfail(strict=True) with our `gap` marker.
// A gap test passes while its body fails, and fails once the body passes
// ("remove the marker"). RUNXFAIL=1 runs the bodies plainly to show the real errors.
import { test } from 'node:test';

export function gap(id, name, body) {
  test(`[gap ${id}] ${name}`, async () => {
    if (process.env.RUNXFAIL === '1') return body();
    try { await body(); } catch { return; }
    throw new Error(`gap ${id} is fixed - remove the marker`);
  });
}
