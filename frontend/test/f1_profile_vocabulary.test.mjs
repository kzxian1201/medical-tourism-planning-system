// frontend/test/f1_profile_vocabulary.test.mjs
// F1 (final architecture sprint, 2026-12-04): profile pick-lists cannot bypass the live data gate.
// The seed records are QUARANTINED_PENDING_RIGHTS (backend runtime_record_register.json), so no frontend source may
// import ai_service/src/data, and the pick-list vocabulary may not name any KB provider or property.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const REPO = fileURLToPath(new URL('../..', import.meta.url));
const SOURCE_DIRS = ['pages', 'components', 'contexts', 'hooks', 'lib'];
const files = (dir) => readdirSync(dir).flatMap((n) => {
  const p = join(dir, n);
  return statSync(p).isDirectory() ? files(p) : /\.(tsx?|jsx?|mjs)$/.test(n) ? [p] : [];
});
const vocab = readFileSync(join(ROOT, 'lib', 'profileVocabulary.ts'), 'utf8');
const register = JSON.parse(readFileSync(join(REPO, 'ai_service', 'src', 'agentic', 'policies',
  'runtime_record_register.json'), 'utf8'));

test('no frontend source imports the quarantined seed data', () => {
  for (const dir of SOURCE_DIRS) {
    for (const f of files(join(ROOT, dir))) {
      assert.doesNotMatch(readFileSync(f, 'utf8'), /(from|import\(|require\()\s*['"][^'"]*ai_service\/src\/data\//, f);
    }
  }
});

test('the profile page takes its pick-lists from the project-authored vocabulary', () => {
  const page = readFileSync(join(ROOT, 'pages', 'profile', 'index.tsx'), 'utf8');
  assert.match(page, /from '\.\.\/\.\.\/lib\/profileVocabulary'/);
  assert.doesNotMatch(page, /treatmentsData|accommodationsData/);
});

test('the vocabulary names no excluded provider and no KB provider or property', () => {
  const values = [...vocab.matchAll(/'([^']+)'/g)].map((m) => m[1].toLowerCase());
  for (const word of ['kpj', 'gleneagles']) {
    assert.ok(!values.some((v) => v.includes(word)), word);
  }
  const named = register.records.filter((r) => ['hospital', 'accommodation'].includes(r.category) && r.name);
  assert.ok(named.length >= 16);
  for (const r of named) {
    const name = r.name.toLowerCase();
    assert.ok(!values.some((v) => v.includes(name) || name.includes(v) && v.split(' ').length > 2), r.entity_id);
  }
});

test('register v1.1 has no LIVE_APPROVED record, so no live provider choice exists', () => {
  assert.equal(register.version, '1.1');
  assert.equal(register.lifecycle.live_approved_records, 0);
  assert.ok(register.records.every((r) => r.disposition !== 'LIVE_APPROVED' && r.runtime_eligible === false));
});
