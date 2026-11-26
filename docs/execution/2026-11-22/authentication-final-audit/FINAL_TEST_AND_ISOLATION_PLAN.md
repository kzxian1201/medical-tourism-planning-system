# Final test and isolation plan

2026-11-22. Nothing here has been run. **No approved OS-level isolation exists.** Network isolation is **not proven** for any test in this plan, and no result will say otherwise.

## 1. Categories

| # | Category | Environment and dependencies | RAM free at start | External connectivity | Data | Permitted? | Expected evidence | Stop |
|---|---|---|---|---|---|---|---|---|
| 1 | Pure unit | Scratch runner, `.venv` Python, no `agentic` import | 3 GB (gate) | None | Keys in memory | After AUTH-OD-24 | JUnit, log, hashes | `agentic` or `.env` loaded; any guard record |
| 2 | Offline component (SDK verifier, registry, run owner) | As 1, plus the installed SDK; certificate request stubbed | 3 GB | None | `uid-A`, `uid-B`, `demo-gowell` | After AUTH-OD-24 and 26 | Same | Same; K1 fails (V-14) |
| 3 | Offline application integration | `TestClient`, MemorySaver, scripted agents or fakes, test `conftest.py` with its database guard | 3 GB; files in batches | None intended | Synthetic | After AUTH-OD-24; Wave 2 on | Same, plus new `log/` files listed | Unexpected repository change; guard record |
| 4 | Filesystem (Studio absence, no leaked files, frozen hashes) | Read only, or scratch copies | 3 GB if Python starts | None | Synthetic | After AUTH-OD-24 | Listings, hashes | Any write outside scratch and `log/` |
| 5 | Network isolation | OS-level boundary | - | None | - | **BLOCKED** unless the owner runs the script of section 4 | Owner's output | - |
| 6 | Firebase emulator | **Firestore rules emulator only** (existing 11 tests, cached JAR, Java). **Auth emulator: not applicable**, because the verifier refuses emulator mode by design | 3 GB | Loopback | `demo-gowell` | Not needed; rules do not change. Separate approval | 11/11 | Port conflict with 8080 |
| 7 | PostgreSQL integration | Disposable cluster on 55432, never 5432 | 3 GB | Loopback | Synthetic | **BLOCKED**: separate approval | DB-01, AT-27, V-1 | Any URI not on 55432 |
| 8 | Browser E2E (B3) | Frontend, demo backend, Playwright, synthetic account | 3 GB or more, nothing else running | Real Firebase demo project | Synthetic account; writes documents | **Owner-run only**, after Wave 2 | Owner's output | Any non-allow-listed host |
| 9 | Live model | Keys, cost | - | Providers | - | **Prohibited** | - | - |
| 10 | Independent security review | A person other than the author | - | - | - | **BLOCKED** (AUTH-OD-18) | Signed report | - |

## 2. Offline execution boundary OEB-1 (for approval in AUTH-OD-24)

**Applies to categories 1 to 4.**

| Control | Rule |
|---|---|
| Process | One pytest process per batch; scratch working folder, `--basetemp`, `--junitxml` and console log outside the repository; `-B`; no cache provider |
| Environment | Started from an allow-list (system paths, temp, `PYTHONPATH`), plus only the variables a test needs. No `GOOGLE_*`, `FIREBASE_*`, `LANGSMITH_*`, proxies or real keys; `GOOGLE_API_KEY=dummy` where configuration needs one; `POSTGRES_URI` empty |
| `.env` | `PYTHON_DOTENV_DISABLED=1` and a working folder without `.env`. First batch proves it by recording opened file names; if `.env` is opened, stop |
| Database | `psycopg` blocked in categories 1 and 2. In category 3 the existing guard stays; tests that need the driver are listed and left out of the batch, reported NOT_EXECUTED |
| Network | Python socket guard refuses and records non-loopback connects and name lookups. **Evidence, not a boundary**: native code is not covered (Phase 2A) |
| Plugins | Autoload off; `pytest_asyncio`, `pytest_mock` and, if needed, `anyio` loaded by name |
| Models | Scripted agents or existing fakes |
| Repository | Status, diff hash, `log/` and evaluation listings before and after. Expected change: new files in `log/` in category 3 only |
| RAM | Read before each batch; below 3 GB the batch is not started |
| Statement | Every result carries: "offline by configuration; network isolation not proven" |

**What OEB-1 does not allow:** Studio, U3, a listening server, 5432, real tokens, real accounts, package installation.

## 3. Method notes
- Category 1 uses `--noconftest`, because `ai_service/test/conftest.py` imports the server (NF-11).
- Disconnect tests (AT-52) drive the ASGI app directly with a fake `receive` and `send`, so no socket or server is needed. `send` can be made to pause, which is how part (b) is reached.
- Keys are generated per session; the SDK's certificate fetch is stubbed at the `requests` adapter so that SDK code paths run unmodified.
- Timing: "no write after release" is sampled after several loop cycles and after 2 s; it shows absence in those samples, not for all interleavings.
- Full backend suite: file batches, RAM read between batches. Frontend: `node --test` files, no build in the same batch.

## 4. Owner-run isolation option (AUTH-OD-24 alternative)
1. I prepare a script in scratch; you read it.
2. You turn off all network adapters and stop the PostgreSQL service.
3. You run the script, then restore both.
4. Evidence: adapter and service state, test output. This shows no external network and no local PostgreSQL were available. It needs your administrator action, and this session is offline meanwhile.

## 5. Resource facts
1.581 GB free at 16:17. The SonarLint Java process uses 1.3 GB and VS Code about 1.9 GB. Closing VS Code would probably pass the gate (INFERRED); that is your choice, and unsaved work comes first. Earlier today free RAM varied between about 1.2 and 4.7 GB.
