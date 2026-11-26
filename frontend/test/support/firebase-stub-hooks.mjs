// frontend/test/support/firebase-stub-hooks.mjs
// Test-only loader hook: every firebase/* import resolves to ./firebase-stub.mjs.
// Registered by the test files that need it, never globally.
const STUB = new URL('./firebase-stub.mjs', import.meta.url).href;

export async function resolve(specifier, context, next) {
  if (/^firebase\/(app|auth|firestore|storage)$/.test(specifier)) {
    return { url: STUB, shortCircuit: true };
  }
  return next(specifier, context);
}
