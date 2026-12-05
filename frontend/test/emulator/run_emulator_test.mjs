// frontend/test/emulator/run_emulator_test.mjs  (2026-12-05; manual, not CI)
//   node test/emulator/run_emulator_test.mjs
// The Firebase CLI only reads rules inside the config's directory, so this builds a temporary emulator project:
// firebase.json + the repository's firestore.rules (byte-for-byte copy, sha256 printed) + the emulator-only Storage
// rules, then runs account_deletion.emulator.mjs under `firebase emulators:exec` for the demo-gowell-e2e project.
import { mkdtempSync, copyFileSync, readFileSync, rmSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const frontend = join(here, '..', '..');
const repoRules = join(frontend, '..', 'firestore.rules');
const dir = mkdtempSync(join(tmpdir(), 'gowell-emu-'));
try {
  for (const f of ['firebase.json', 'storage.emulator.rules']) copyFileSync(join(here, f), join(dir, f));
  copyFileSync(repoRules, join(dir, 'firestore.rules'));
  console.log('firestore.rules sha256', createHash('sha256').update(readFileSync(repoRules)).digest('hex'));
  const test = 'node --import ./test/support/register.mjs --test test/emulator/account_deletion.emulator.mjs';
  const r = spawnSync('npx', ['--no-install', 'firebase', 'emulators:exec', '--project', 'demo-gowell-e2e', '--config',
                              join(dir, 'firebase.json'), '--only', 'auth,firestore,storage', JSON.stringify(test)],
                      { cwd: frontend, stdio: 'inherit', shell: true });
  process.exitCode = r.status ?? 1;
} finally {
  rmSync(dir, { recursive: true, force: true });
}
