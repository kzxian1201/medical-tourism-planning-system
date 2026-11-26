# File change register

2026-11-22. **No application file has been changed.** Sections 2-7 list expected changes (PROPOSED). Actual changes are appended in section 8 with before and after hashes.

`agentic/` is `ai_service/src/agentic/`. New paths do not exist yet.

## 1. Documentation created in Wave 0
The eight files in this folder.

## 2. Wave 1: authentication foundation (unwired)

| File | Change |
|---|---|
| `agentic/auth/__init__.py` (new) | Exports only |
| `agentic/auth/identity.py` (new) | Frozen `VerifiedIdentity`; error types *invalid* and *unavailable* |
| `agentic/auth/settings.py` (new) | Project id, skew, timeout; strict values; refuses `FIREBASE_AUTH_EMULATOR_HOST`; conflicting settings fail |
| `agentic/auth/firebase_verifier.py` (new) | `TokenVerifier` interface and SDK implementation with wrapper checks, off the event loop |
| `agentic/auth/route.py` (new) | Route class that authenticates before the body is read (CT-07); **not attached** |
| `requirements.txt` | One pinned dependency, if approved |
| `ai_service/test/agentic/auth_support.py` (new) | Synthetic provider, local RSA keys; test tree only |
| `ai_service/test/agentic/test_auth_settings.py`, `test_auth_verifier.py`, `test_auth_route.py` (new) | Wave 1 tests on a throwaway app, not `main.app` |

Not touched: `ai_service/main.py`, `agentic/env.py`, `agentic/config.py`, frontend, existing tests.

## 3. Wave 2: cutover

| File | Change | WP |
|---|---|---|
| `ai_service/main.py` `:59-100, 103, 629-679, 711-744` | Protected router, startup checks, identity argument, gate, `POST /sessions`, handle instead of `session_id`, log references | 03, 05, 06, 08, 10, 18 |
| `agentic/session_registry.py` (new) | Interface and memory implementation | 07 |
| `agentic/graph/server.py` `:59-86` | Registry paired with the saver in use | 10 |
| `agentic/callbacks.py` `:80, 95-113, 139, 222` | Hashed reference; no raw error text | 10, 18 |
| `agentic/models/api.py` `:18-26` | UUID session id, limits, `user_id` handling, session response models | 05 |
| `scripts/gen_frontend_types.py` and `frontend/types/generated/contract.*` | Regenerated contract | 05 |
| `frontend/lib/backendClient.ts` (new) | Token header, one refresh, error mapping | 04 |
| `frontend/hooks/useMedicalAgent.ts` `:151-208` | Uses the client; no `user_id`; abort on sign-out | 04 |
| `frontend/contexts/SessionContext.tsx` `:231, 255, 397-466` | Token getter; `POST /sessions`; 404 handling; no console ids or email | 04, 09 |
| `frontend/pages/plan/index.tsx`, `history.tsx` | Messages for 401, 404 | 09 |
| `ai_service/test/agentic/conftest.py` and existing tests | Auth override and test registry: 16 files create a `TestClient`, 11 post to `/chat/stream`, 16 call helpers directly, 15 use `thread_id` (VERIFIED counts; overlapping) | 21 (CT-10) |
| `ai_service/test/agentic/test_auth_api.py`, `test_session_ownership.py`, `test_thread_isolation.py`, `test_route_inventory.py` (new) | Wave 2 tests | 22 |
| `frontend/test/auth_client.test.mjs` (new) | AT-44 | 22 |
| `e2e/test_b3_demo_journey.py` | Header presence, `POST /sessions`, allow-list | 22 |
| `langgraph.json` / `get_studio_graph` | Disposition of NF-01 (owner choice) | - |

## 4. Wave 3

| File | Change |
|---|---|
| `agentic/session_lock.py` (new) | Single-process lock and a response type that always releases |
| `ai_service/main.py` gate | Acquire before the response; 409 |
| `frontend/lib/backendClient.ts` | 409 message |
| `ai_service/test/agentic/test_session_lock.py` (new) | AT-28 to AT-30, AT-51 |

## 5. Wave 4

| File | Change |
|---|---|
| `ai_service/main.py`, `agentic/session_registry.py` | Deletion routes, tombstone |
| `agentic/audit.py` (new) | Lifecycle and denial events |
| `frontend/contexts/SessionContext.tsx` `:185-202, 578-602`; `frontend/pages/profile/index.tsx` `:408-422` | Credentials, order, true status |
| `ai_service/test/agentic/test_lifecycle.py`, `frontend/test/account_deletion.test.mjs` (new) | AT-31, AT-36 to AT-43 |

## 6. Wave 5

| File | Change |
|---|---|
| `agentic/graph/subgraphs/medical_subgraph.py:207-218`, `travel_subgraph.py:84` | No `user_id` or `session_id` in prompts |
| `agentic/graph/graph.py:83`, `agentic/tools/medical_knowledge_base_tool.py:148` | No user text in logs |
| `agentic/env.py:42-54` | Strict values (AUTH-OD-20) |
| `ai_service/main.py:86-100` | CORS, docs routes, limits |
| `README.md` | Launch and demo configuration |
| Tests | AT-23, AT-33 to AT-35, AT-47, AT-49 |

## 7. Wave 6

| File | Change |
|---|---|
| `ai_service/evaluation/agent_eval/agent_scenarios_v1_2.json`, `build_scenarios_v1_2.py`, `run_agent_eval_v1_2.py`, results (new) | New version |
| `ai_service/test/agentic/test_agent_eval_v1_2.py` (new) | Frozen-label checks |
| `docs/gap-register.md`, acceptance records | After acceptance only |

**Never changed:** `agent_scenarios_v1.json`, `agent_scenarios_v1_1.json`, their runners and results, RAG artefacts, `security-assessment/`, `authentication-architecture/`, `.env*`, the knowledge base, migrations for the retry ledger.

## 8. Actual changes
| Wave | File | Before | After | Note |
|---|---|---|---|---|
| 0 | `docs/execution/2026-11-22/authentication-master-execution/*` | - | See `IMPLEMENTATION_PROGRESS.md` | Documentation only |
