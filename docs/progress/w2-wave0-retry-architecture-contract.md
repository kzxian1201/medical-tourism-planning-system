# Wave 0 Final Design Contract: Unified Retry Architecture, OD-3, R7a

**Status: DESIGN CONTRACT, AWAITING OWNER REVIEW** (2026-11-14). Nothing in this document is implemented
by this document. OD-3, OD-4 and R7a remain **not accepted** (pre-acceptance audit: NOT READY).

Canonical file. It supersedes the Wave 0 design reports given in chat on 2026-11-14 (not saved to the
repository). Related records:
- `w2-retry-budget-od4.md`: current OD-4 implementation, to be replaced in Wave 1E;
- `r7a-logistics-failure-routing.md`;
- `w2-destination-trust-contract.md`;
- `w2-master-execution-2026-11-14-v3.md`.

Branch `overhaul/2026-11`, HEAD `045948d`.

## Evidence legend

| Tag | Meaning |
|---|---|
| **[SRC]** | Verified in source code (project or installed package); the location is given |
| **[TEST]** | Verified by a test run earlier on 2026-11-14 (full suite: 1186 passed, 9 skipped, 7 xfailed, 0 XPASS) |
| **[OWNER]** | Design decision confirmed by the owner |
| **[PROP]** | Proposed, not verified |
| **[INV]** | Needs further technical investigation |
| **[AUTH]** | Needs separate owner authorisation |

Paths are relative to `ai_service/src/agentic/` unless they start with `ai_service/`, `frontend/`,
`docs/` or `.venv/`.

---

## 1. Executive summary

- **Ledger.** One PostgreSQL-backed Retry Ledger service, created by the server and injected by
  construction into the three sibling subgraphs (medical, travel, logistics). It is the only
  authoritative retry counter. Graph state and checkpoints are never authoritative for budgets.
- **Identity.**
  - A system-owned `plan_id`.
  - Per-operation retry chains with a generation number.
  - Monotonic fencing tokens.
  - A `redo_nonce` that makes a user redo idempotent per click.
- **Locking.** Every reservation and settlement takes the **plan row lock first**, so the per-plan cap of
  9, the per-chain cap of 3, chain creation and duplicate-run detection are atomic together.
- **Results.** Results are stored inline, in the same `UPDATE` that settles the attempt.
- **Delivery guarantee.** At most one *started* execution per reserved attempt is charged. A crash
  between the provider's response and the settle commit costs that attempt. **Exactly-once provider
  execution is not provided.**
- **Transport.** Keep google-genai's aiohttp transport and count its hidden reconnect: at most 2 HTTP
  requests per model call. Injecting a client was rejected, because there is no supported hook.
- **Decision conflicts with accepted code, each needing a versioned amendment:**
  - Decision C (PARTIAL → NEEDS_REVIEW) conflicts with `main._early_stop_payload` and `_pending_step`.
    Both treat every non-travel NEEDS_REVIEW end state as a medical over-budget choice (§13). This is an
    R3 amendment.
  - Decision B (user-controlled SIM/pickup) needs the S6-B2-B field-protection list extended (§11.6).
- **A provisional parameter needs your attention.** The plan cap of 9 is tight: one medical redo can
  consume 4 attempts across the downstream chains (§9.3).

---

## 2. Owner decisions

| # | Decision | Where it is applied |
|---|---|---|
| A [OWNER] | Redo keeps re-execution, consumes the existing chain budget, never replenishes it, and is idempotent per click | §4.3, §6, §13 |
| B [OWNER] | SIM card / airport pickup are explicit user-controlled inputs, part of the trigger and of required coverage. S6-B2-B is not silently rewritten | §11.5, §11.6, §14 |
| C [OWNER] | PARTIAL → NEEDS_REVIEW; never PLAN_FINALIZED; S5, HITL and R3 preserved | §11.4, §12, §13 |
| D [OWNER] | Ledger DDL is an independent migration script; never created at startup; tested on a disposable database first | §16 |
| C1–C13 (earlier owner baseline) | chain 3, plan 9; no verifier auto-retry; `plan_id`; ambiguous 429 retried once; read timeouts and disconnects retryable; timings; tool limits 6/6/8; mock data never counts as SUCCESS; accessibility needs features; dietary needs provenance; immediate context advisory; SIM/pickup trigger; DDL boundary | throughout |

---

## 3. Architecture overview

### 3.1 Verified topology [SRC]

```
Parent StateGraph(AgentState)  graph/graph.py:356–421 create_main_graph
  START → input_guard (75–96) → medical_dept → travel_dept → logistics_dept → finalize | close_early → output_guard → END
  medical_dept   = create_medical_subgraph(config)    graph.py:368   nodes: reserve → planner → (reserve|END)          medical_subgraph.py:204–214
  travel_dept    = create_travel_subgraph(config)     graph.py:369   nodes: planner → verifier                         travel_subgraph.py:376–395
  logistics_dept = create_logistics_subgraph(config)  graph.py:370   nodes: check_travel_verified → planner → attempt   logistics_subgraph.py:198–259
  interrupt_before = ["travel_dept", "logistics_dept", "finalize"]   graph.py:407–419
```

- The three subgraphs are **siblings**, compiled without their own checkpointer.
- A subgraph's checkpoint namespace is `"<node>:<task_id>"`, and its `task_id` is hashed from the parent
  checkpoint id (`.venv/…/langgraph/pregel/_algo.py:616–624`, `:990–1002`).
- So each `aupdate_state` (`ai_service/main.py:462`, `:489`, `:512`, `:534`, `:553`) restarts a pending
  subgraph in a new namespace. That is why subgraph-local budgets reset [SRC; TEST via probe].

### 3.2 Layers and responsibilities

| Layer | Responsibility | Authoritative for |
|---|---|---|
| **Plan** | one independent planning request (`plan_id`) | the plan-wide attempt ceiling |
| **Retry chain** | the retries of one operation for one input generation | the per-chain cap, the execution window, the stored result |
| **Attempt** | one started execution of one operation (one agent run, or one verifier call) | lease, fencing, outcome |
| **Provider request** | one HTTP request to Gemini, or one tool HTTP request | nothing (bounded only, §8.1) |
| **LangGraph checkpoint** | graph state, pause/resume, HITL | workflow state and user-visible plan; **not** budgets |
| **Retry ledger** | atomic reservation, settlement, fencing, results | all budgets |
| **Result persistence** | validated operation output, inline in the ledger attempt row | replay |

### 3.3 Ledger service wiring [PROP]

```
GraphServer (graph/server.py)
  AsyncConnectionPool (existing) ─┬─► AsyncPostgresSaver (existing; its own setup() unchanged)
                                  └─► PostgresRetryLedger(pool)    (new; NO DDL at runtime, §16)
create_main_graph(config, checkpointer, enable_interrupts, ledger)  ──► create_medical_subgraph(config, ledger)
                                                                    ──► create_travel_subgraph(config, ledger)
                                                                    ──► create_logistics_subgraph(config, ledger)
Tests / local development: InMemoryRetryLedger (same contract; per-plan asyncio.Lock; process-local)
```

**Why not the LangGraph Store** [SRC]:
- `BaseStore` offers only `batch`, `get`, `search`, `put`, `delete` and `list_namespaces`
  (`.venv/…/langgraph/store/base/__init__.py:725–1199`).
- `PostgresStore` `put` is `INSERT … ON CONFLICT (prefix, key) DO UPDATE`
  (`store/postgres/base.py:388–390`). That is an unconditional upsert with no compare-and-swap.

Other rejected options:
- **Subgraph-local state:** reset by namespace changes.
- **In-memory-only in production:** lost on restart.
- **A distributed lock service:** unnecessary with one database.
- **A single plan counter:** cannot express per-chain caps, fencing or results.

---

## 4. Retry identity and lifecycle

### 4.1 Identity fields [PROP]

| Field | Created by | Authoritative | Purpose |
|---|---|---|---|
| `thread_id` | client `session_id` (`main.py:700`) [SRC] | scope only, **not identity proof** (C8) | ledger partition |
| `plan_id` | `input_guard` only | yes | plan ceiling; new for each independent request |
| `operation` | code constant | yes | `medical.plan`, `travel.plan`, `travel.verify`, `logistics.plan` |
| `chain_seq` (chain generation) | ledger, under the plan lock | yes | a new generation only after a successful chain plus a material input change (C1) |
| `attempt_no` | ledger, 1–3 per chain | yes | per-chain cap |
| `fencing_token` | ledger: plan-wide monotonic `fence_seq` | yes | rejects settlement by a stale worker |
| `input_fingerprint` | node: sha256 of canonical JSON (§4.4) | **replay and chain-opening only; never the chain identity**, and never resets a running chain | replay match, audit |
| `redo_nonce` | `main._redo`, written via `aupdate_state` | yes, for idempotency | one user click consumes at most one attempt, even if resumed repeatedly |

Justification for the two new concepts:
- `chain_seq` makes "a new chain after a material change" countable under one plan ceiling.
- `redo_nonce` separates a new click (charged) from a resume of the same click (not charged again).

### 4.2 `plan_id` protection [PROP]
- `AgentState.plan_id` gets a reducer that accepts a replacement only as a `NewPlanId` marker, which only
  `input_guard` constructs.
- `main.py` helpers never send `plan_id` in `aupdate_state`. A test asserts this.
- Model output never writes graph state directly; profile patches only reach `user_profile`.
- **Legacy checkpoints** without `plan_id` use `"legacy:" + thread_id`, derived on read and
  deterministic. The next new message replaces it.

### 4.3 What each action does to identity [OWNER A/C3; PROP for the mechanics]

| Action | Intent passed to the ledger | Identity effect | Budget effect |
|---|---|---|---|
| Normal resume (HITL approval, bare resume) | `RUN` | same plan, operation and chain | chain SUCCEEDED with the same fingerprint → **replay, no charge**; chain OPEN → continue (charged per attempt) |
| Resume after a crash or cancellation | `RUN` | same | expired lease → that attempt becomes `INTERRUPTED` (**charged**); live lease → `BUSY` (abort, no charge, retry later) |
| `aupdate_state` with the same selection | `RUN` | same | replay |
| Reselection of a different flight or hotel (`_select_travel`, `main.py:520–534`) | `RUN` | `travel.verify` and `logistics.plan`: new `chain_seq` **only if** the latest chain SUCCEEDED; after a FAILED or EXHAUSTED chain → `OPERATION_FAILED` | each new chain draws on the **same plan ceiling of 9**; no replenishment |
| Redo (`_redo`, `main.py:432–462`), with or without supplemental text | `REDO(nonce)` | latest chain of the target operation; **re-executes** (Decision A), with no replay | reserves the next attempt in that chain (state SUCCEEDED, FAILED or OPEN → OPEN); refused when the chain has used 3 or the plan 9; the same nonce never charges twice |
| Automatic transient retry | `AUTO` | same chain | +1 attempt within the chain cap, execution window and plan ceiling |
| New independent planning request | — | **new `plan_id`**, so a new plan row | new ceiling of 9 |

Redo targets map to operations [SRC `main.py:406`, `:443–447`]:
- `medical_dept` → `medical.plan`;
- `logistics_dept` → `logistics.plan`;
- `travel_dept` → `travel.plan`, or `travel.verify` when the existing "retry the check" branch applies
  (INCOMPLETE verdict and no supplemental text).

Downstream operations that run again after a redo see a new fingerprint and open a new generation (§9.3).

### 4.4 Fingerprint components (material input) [PROP]
Canonical JSON with sorted keys, ids only, no free model text.

| Operation | Components |
|---|---|
| `medical.plan` | latest `user_input`; `current_trip.medical_purpose`, `treatment_date`, `estimated_budget`; `nationality` |
| `travel.plan` | selected medical plan (`id`, `clinic_name`, `clinic_location`); `origin_city`, `departure_date`, `return_date`, `num_guests`; `preferences.immediate_context` |
| `travel.verify` | flight and hotel pair identity as bound by `is_pass_for` [INV: reuse its pair-key helper]; medical plan id; `treatment_date`, `return_date` |
| `logistics.plan` | flight and hotel identity; medical plan id; `dietary_needs`, `accessibility_needs`, `immediate_context`; `sim_card_needed`, `airport_pick_up_required` |

---

## 5. Retry ledger data model [PROP; DDL in §16]

- **`gocare_retry_plan`** (`thread_id`, `plan_id`): `max_total` 9, `attempts_total`, `fence_seq`. It
  carries `CHECK attempts_total ≤ max_total`.
- **`gocare_retry_chain`** (`thread_id`, `plan_id`, `operation`, `chain_seq`):
  - `state` ∈ OPEN, SUCCEEDED, FAILED, EXHAUSTED, DEADLINE_EXPIRED;
  - `max_attempts` 3, `attempts_started`, `auto_retry`, `ambiguous_429_used` (≤ 1);
  - `input_fingerprint`, `window_deadline_at`, `last_redo_nonce`, `succeeded_attempt`;
  - a partial unique index allows at most one OPEN chain per (plan, operation).
- **`gocare_retry_attempt`** (… , `attempt_no`):
  - `kind` ∈ RUN, AUTO, REDO;
  - `fencing_token` (unique per plan);
  - `status` ∈ RESERVED, SUCCEEDED, FAILED_RETRYABLE, FAILED_TERMINAL, INTERRUPTED;
  - `lease_until`, `input_fingerprint`;
  - `failure_kind`, `failure_detail` (truncated, no payloads);
  - `result_schema`, `result_schema_version`, `result_sha256`, `result_payload jsonb`, with
    `CHECK (status='SUCCEEDED') = (result_payload IS NOT NULL)`.
- **`gocare_retry_schema`** (`version`): read at startup; written only by the migration.

---

## 6. Atomic reservation and settlement [PROP]

### 6.1 Concurrency model
- Isolation is PostgreSQL **READ COMMITTED**. Every writer takes `SELECT … FROM gocare_retry_plan …
  FOR UPDATE` first.
- **Lock order is always plan → chain → attempt** (no cycles).
- The plan lock serialises every reservation and settlement for a plan, across all four operations. So
  the 9-attempt ceiling, the 3-attempt chain cap, chain creation, nonce checks and duplicate-run
  detection are decided against committed data, one writer at a time.
- `CHECK` constraints back up the caps if the code has a bug.
- Serializable isolation is not needed [PROP; standard PostgreSQL row-lock semantics; INV against a
  live database in Wave 1D].

### 6.2 `acquire(thread, plan, op, fingerprint, intent, nonce?)`, one transaction

1. Insert the plan row if absent (`ON CONFLICT DO NOTHING`), then `SELECT … FOR UPDATE`.
2. **Lease recovery:** `RESERVED` attempts of this plan with `lease_until ≤ now()` become `INTERRUPTED`.
   They stay charged.
3. **Busy:** any `RESERVED` attempt of this plan with a live lease → `BUSY`. This covers duplicate or
   concurrent resumes and two browser tabs.
4. Lock the latest chain of `op` (`FOR UPDATE`).
5. **Decide by intent.**
   - **RUN:**
     - no chain → open chain 1;
     - SUCCEEDED and same fingerprint → `REPLAY` (commit, no charge);
     - SUCCEEDED and different fingerprint → open chain `seq+1`;
     - OPEN → continue;
     - FAILED, EXHAUSTED or DEADLINE_EXPIRED → `OPERATION_FAILED`.
   - **REDO(nonce):**
     - `nonce = chain.last_redo_nonce` → treat as RUN on the same chain, so a resumed redo is not
       charged twice;
     - otherwise, the latest chain (any state) with `attempts_started < 3` → set state OPEN, record the
       nonce, and start a new execution window (`window_deadline_at = now() + 420 s`);
     - `attempts_started = 3` → `CHAIN_EXHAUSTED`.
   - **AUTO:** only for an OPEN chain with `auto_retry`.
6. **Caps:**
   - `attempts_total ≥ 9` → `PLAN_EXHAUSTED`;
   - `attempts_started ≥ 3` → `CHAIN_EXHAUSTED` (chain becomes EXHAUSTED);
   - `window_deadline_at − now() < min_remaining` → `DEADLINE_EXPIRED` (chain becomes DEADLINE_EXPIRED).
     Not applied to `travel.verify`.
7. **Reserve:**
   - `attempts_total += 1`, `fence_seq += 1` (that is the token);
   - `chain.attempts_started += 1`;
   - insert an attempt row with `status RESERVED` and
     `lease_until = now() + attempt_timeout + grace`, where
     `attempt_timeout = min(180 s, window_deadline_at − now())`. For verify it is
     `verifier_timeout_seconds`.
8. **COMMIT** before any provider call. Return `RESERVED(attempt_no, token, attempt_timeout)`.

### 6.3 `settle(…, token, outcome)`, one transaction (plan → chain → attempt)
- **Success:**
  - `UPDATE attempt SET status='SUCCEEDED', result_* = …, settled_at=now() WHERE <key> AND
    fencing_token=$token AND status='RESERVED'`;
  - 0 rows → `STALE_ATTEMPT` (rollback; the caller discards its result);
  - otherwise chain → SUCCEEDED, `input_fingerprint` = this attempt's.
- **Transient, on an `auto_retry` chain:** the attempt becomes FAILED_RETRYABLE and the chain stays
  OPEN. An ambiguous 429 increments `ambiguous_429_used`; a second one is terminal.
- **`travel.verify` failure:** the attempt becomes FAILED_RETRYABLE and the chain stays OPEN. Retries are
  user-triggered only (C2).
- **Terminal:** the attempt becomes FAILED_TERMINAL and the chain FAILED.

Settlement is idempotent: repeating it with the same token after success updates 0 rows, so it is
reported as already settled.

### 6.4 Outcome codes and runtime behaviour

| Code | Provider called | Graph behaviour |
|---|---|---|
| `RESERVED` | yes | run the attempt |
| `REPLAY` | no | apply the stored result through the same deterministic post-processing (§7.3) |
| `BUSY`, `LEDGER_UNAVAILABLE`, `STALE_ATTEMPT` | no | **abort the run without writing state** (raise; the API returns an error event; the step stays resumable) |
| `CHAIN_EXHAUSTED`, `PLAN_EXHAUSTED`, `DEADLINE_EXPIRED`, `OPERATION_FAILED` | no | terminal operation failure: workflow ERROR → `close_early` → FAILED proposal. For `travel.verify`: `system_incomplete`, never PASS (S4/S5) |

---

## 7. Crash and recovery semantics [PROP]

### 7.1 Event order inside one attempt
1. Reservation committed.
2. Provider request sent.
3. Provider response received.
4. Result validated.
5. Settlement (result and status) committed.
6. Graph node returns.
7. LangGraph checkpoint written.

| Crash point | Effect on resume (RUN) | Charge | Provider repeated? |
|---|---|---|---|
| Between 1 and 2 | lease expires → INTERRUPTED; the next acquire reserves a new attempt if budget remains | 1 (conservative) | it never ran; the next attempt runs |
| Between 2 and 3 | same | 1 | yes; possibly billed twice (C5) |
| **Between 3 and 5: the unavoidable window** | result lost; INTERRUPTED after the lease | 1 | yes, in the next attempt, if budget remains |
| Between 5 and 7 | acquire sees chain SUCCEEDED with the same fingerprint → **REPLAY** | 0 extra | **no** |

- **"Result persisted but settlement failed":** impossible as separate events, because the result is
  stored by the same `UPDATE` that settles.
- **"Settlement succeeded but checkpoint failed":** covered by replay.
- **Budget never exceeded:** every execution needs a committed reservation, and `CHECK` constraints cap
  the counters.
- **Fast restart while the lease is live:** `BUSY` until `lease_until`. Then the attempt becomes
  INTERRUPTED and the next acquire proceeds.

### 7.2 Durability
- Pass `durability="sync"` to `astream_events` (`main.py:709`) and `astream` (`main.py:568`).
  - `astream_events` forwards kwargs to `astream` (`.venv/…/langchain_core/tracers/event_stream.py:1059`).
  - The setting reaches subgraphs (`.venv/…/langgraph/pregel/main.py:2862–2864`).
  - The default is `"async"` (`:2603`).
- It makes each superstep's checkpoint durable before the next superstep. It **does not** prevent
  duplicate provider calls [SRC].

### 7.3 Replay contents [PROP; partly INV]
The stored validated output, stored inline as `jsonb`:
- **medical:** options **after** `stamp_recovery_provenance` and **before** the budget note is added to
  `brief_description`. Replay must not re-stamp (S6-B1), and re-runs `check_budget`.
- **travel.plan:** `travel_options` plus the default selection.
- **travel.verify:** the `ModelVerdict` proposal. Acceptance is recomputed by `accept_verdict` and
  `is_pass_for` (S2/S3).
- **logistics:** `TravelLogisticsOutput`.

Not replayed: prompts, messages and profile patches learned in that attempt (an accepted loss).

A replay that fails schema, version or SHA-256 checks → FAILED "stored result unusable". It never
re-executes silently.

**[INV] Wave 1E must:**
- define the exact replay boundary for each node;
- prove each node's post-processing is deterministic given the stored output.

---

## 8. Transport and error classification

### 8.1 Gemini transport [SRC]

Installed versions: google-genai 1.59.0, langchain-google-genai 4.2.0, aiohttp 3.14.5 (transitive;
google-genai's own `aiohttp` extra pins `<3.13.3`).

- aiohttp is selected unless `async_client_args['transport']` or `httpx_async_client` is set
  (`.venv/…/google/genai/_api_client.py:970–978`).
- On `ClientConnectorError`, `ClientConnectorDNSError`, `ClientOSError` or `ServerDisconnectedError`,
  the aiohttp path sleeps 1–10 s and re-sends **once**, outside tenacity (`:~1257–1275`, `:~1312–1335`).
- The per-request tenacity attempts equal `max_retries`, which is set to 1 (`utils/models_factory.py:47`;
  langchain `chat_models.py:2985–2992`; `_api_client.py:471–497`).
- The SDK request timeout is `request_timeout_seconds` = 90 s (`models_factory.py:48`).

**Decision: keep aiohttp and count its reconnect (at most 2 HTTP requests per model call).**

Client injection is rejected:
- langchain's `validate_environment` always assigns `self.client` (`chat_models.py:2306`, `:2422`).
- Its `__del__` closes whatever client is attached (`:~2433–2466`).
- It sends one `client_args` dict as both sync and async arguments (`:2370–2375`).

So there is no supported injection hook [SRC]. Revisit if a future version exposes `http_options`.

**Duplicate-cost note:** a post-send `ServerDisconnectedError` or `ClientOSError` can mean the provider
processed the request. Both the SDK's hidden re-send and our charged retry can then bill twice (C5).

### 8.2 Classification contract [PROP; current gaps SRC `graph/retry_budget.py:105–120`]

**Rules:**
1. Look at the outermost exception first.
2. Only allow-listed wrappers (`ChatGoogleGenerativeAIError` and `GoogleGenerativeAIError`, raised
   `from e` at `chat_models.py:145`) delegate to their explicit `__cause__`.
3. `__context__` is **never** read.
4. Unknown exceptions are TERMINAL.
5. Ledger exceptions abort the run; they are not attempt outcomes.

| Condition | Retryable | Charged | Kind | User-facing |
|---|---|---|---|---|
| Connect timeout or connector error (aiohttp `ClientConnectorError` / `ClientConnectorDNSError`; httpx `ConnectError` / `ConnectTimeout`) | yes | yes | transient | retry, else FAILED |
| Read or SDK request timeout (`TimeoutError` not raised by our deadline; aiohttp `ServerTimeoutError`; httpx `ReadTimeout`) | yes (C5) | yes | transient | same |
| Our per-attempt deadline (`AttemptTimeout`) | yes, if the window allows | yes | transient | same |
| Server disconnected / connection reset (`ServerDisconnectedError`, `ClientOSError`; httpx `ReadError` / `RemoteProtocolError`) | yes (C5; duplicate cost) | yes | transient | same |
| HTTP 408 | yes | yes | transient | same |
| 429 with a per-minute quota id or `RetryInfo` | yes; wait `max(backoff, retryDelay)` if it fits the window | yes | transient | same |
| 429 with a daily quota id (`PerDay`) | no | yes | terminal | FAILED "daily limit reached" |
| 429 with no or malformed details | **once per chain** (C4) | yes | transient, then terminal | same |
| HTTP 500/502/503/504 | yes | yes | transient | same |
| HTTP 501, 505+ | no | yes | terminal | FAILED |
| HTTP 400/401/403/404/422 | no | yes | terminal | FAILED |
| `ValueError` (invalid request built by our code) | no | yes | terminal | FAILED |
| Pydantic `ValidationError`; `StructuredOutputValidationError` | no | yes | terminal | FAILED |
| `ToolCallLimitExceededError`; `NotImplementedError` | no | yes | terminal | FAILED |
| Empty result / medical "no options" / OD-3 INCOMPLETE | no | yes | terminal | FAILED (medical: existing "no options" message) |
| Business-rule rejection | no | yes | terminal | per rule |
| Unknown wrapper or exception | no | yes | terminal | FAILED |
| `asyncio.CancelledError` | propagates | yes (INTERRUPTED via lease) | interrupted | the request ends; resumable |
| Ledger unavailable / busy / stale attempt | — | no new charge | abort | "temporarily unavailable" / "already running" |

Live Gemini 429 `details` (`QuotaFailure`, `RetryInfo`) are **[INV]**. The parser must treat a missing
structure as the "no details" row.

---

## 9. Timeout and retry budget

### 9.1 Parameters

| Parameter | Value | Classification |
|---|---|---|
| Attempts per chain | 3 | Confirmed decision (C1) |
| Attempts per plan | 9 | Confirmed decision (C1), **but requires owner re-approval in light of §9.3** |
| Execution-window deadline | 420 s | Provisional (C6) |
| Per-attempt timeout | ≤ 180 s, = `min(180, remaining window)` | Provisional (C6) |
| SDK request timeout | 90 s | Provisional; already wired [SRC `models_factory.py:48`] |
| Backoff | 1 s, then 2 s, slept before `acquire` | Provisional (C6) |
| Minimum remaining | 10 s | Provisional (C6) |
| Lease grace | 15 s | Provisional; requires owner approval |
| Verifier timeout | `verifier_timeout_seconds` (S4) | Confirmed: accepted S4, unchanged |

### 9.2 Consistency and clocks
- SDK request (90 s) < attempt (≤ 180 s) < lease (attempt + 15 s) < window (420 s). Consistent.
- **The database clock is authoritative** for `window_deadline_at`, `lease_until` and the remaining
  time. The process uses a monotonic clock only for the local `asyncio.timeout(attempt_timeout)`,
  computed from the database-returned value.
- After a resume, `acquire` re-checks the window against database `now()`.
  - An OPEN chain past its window becomes DEADLINE_EXPIRED.
  - The user remedy is a redo, which opens a new window in the same chain (Decision A).

### 9.3 Plan ceiling of 9 under normal flows [PROP analysis]

| Flow | Attempts used |
|---|---|
| Clean plan: medical, travel, verify, logistics | 4 |
| Each transient retry | +1 |
| Reselection of a flight or hotel (verify + logistics, new generations) | +2 |
| Logistics redo | +1 |
| Travel redo | +1 travel.plan, then +1 verify, +1 logistics (new fingerprints) = **+3** |
| **Medical redo** | +1 medical, +1 travel, +1 verify, +1 logistics = **+4** |
| S5 re-approval re-verification | +1 |

So a clean plan plus one medical redo reaches 8, after which almost nothing remains. **The value 9 may
exhaust normal use. It is not changed here and needs owner re-approval** [AUTH].

### 9.4 Lease race
If a worker overruns its lease (a process stall, or work that can't be cancelled), the next acquire can
mark it INTERRUPTED and reserve a new attempt. Two executions may then overlap.
- **Fencing** prevents the stale one from settling.
- **Its provider and tool cost is still spent.**
- Mitigation: the local timeout equals the attempt timeout; the lease is the attempt timeout + grace;
  tools move to cancellable async HTTP (§10).

---

## 10. Tool call limits

### 10.1 Verified middleware behaviour [SRC]
`.venv/…/langchain/agents/middleware/tool_call_limit.py`:
- Counts in `after_model` from the **requested** tool calls, before they run (`:325–373`). Failed calls
  count.
- `run_tool_call_count` is untracked per run, and the agents have no checkpointer, so the count resets
  for every agent run, which is every attempt.
- `"end"` raises `NotImplementedError` when other tool calls are pending, as with parallel calls
  (`:24–32`).
- `"error"` raises `ToolCallLimitExceededError`.

**Contract:** `ToolCallLimitMiddleware(run_limit=N, exit_behavior="error")`, classified TERMINAL.

| Agent | N | Status |
|---|---|---|
| Medical | 6 | C7, provisional |
| Travel | 6 | C7, provisional |
| Logistics | 8 | C7, provisional |

Only the graph node calls `agent.ainvoke`, and only after `acquire`. So a limit stop cannot start an
uncharged run.

### 10.2 Network tools [SRC]

| Tool | HTTP per call | Implementation | Cancellable |
|---|---|---|---|
| `web_research` (logistics) | 1 | `asyncio.to_thread(requests.post, timeout=15)` (`tools/web_research_tool.py:204`) | **no** |
| `search_flights` (travel) | ≤ 2 (GET + 1 poll after 2 s) | `to_thread(requests.get)` (`tools/search_flights_tool.py:42–63`) | no |
| `currency_converter` (travel) | 1 | `to_thread(requests.get)` (`tools/currency_converter_tool.py:122`) | no |
| `get_weather_data` (travel) | 2 | `to_thread` of sync `requests` (`tools/get_weather_data_tool.py:41,61,147,155`) | no |
| `city_to_iata_code` (travel) | ≤ 1 (download, then cached) | `to_thread` (`tools/city_to_iata_code_tool.py:152–154`) | no |
| `get_travel_medical_insurance` (logistics) | 0 | no HTTP import (`tools/insurance_quote_tool.py:2–8`) | — |
| knowledge base, profile and visa-queue tools | 0 | — | — |

`asyncio.to_thread` runs the call in a worker thread. Cancelling the awaiting coroutine only stops the
*await*. Python threads cannot be interrupted, so `requests` keeps running until its socket timeout,
and its cost is spent.

**Future requirement (Wave 1B):** replace these with `httpx.AsyncClient` (already installed), using
explicit timeouts and `AsyncHTTPTransport(retries=0)`, with the same response handling.

### 10.3 Bounds

| Bound | Value | Hard guarantee? |
|---|---|---|
| Model calls per agent attempt (`ModelCallLimitMiddleware run_limit=10`, `config.py:220`, plus ≤ 1 summary call each) | ≤ 20 | yes, given the middleware order [SRC/PROP] |
| HTTP requests per model call | ≤ 2 | yes [SRC] |
| HTTP requests per attempt | medical ≤ 40; travel.plan ≤ 40 + 12 tool; verify ≤ 2; logistics ≤ 40 + 8 tool | tool part rests on tool code [SRC] |
| Attempts | chain ≤ 3, plan ≤ 9 | yes, once the ledger is built |
| HTTP requests per plan | ≤ 9 × 52 = 468 | derived |

---

## 11. OD-3 result quality contract

### 11.1 Verified schema [SRC `models/logistics.py`, `models/common.py:121–131`]
- `TravelLogisticsOutput` fields:
  - `status: OperationStatus` (SUCCESS, PARTIAL, FAILED, BLOCKED; default SUCCESS);
  - `airport_pick_up_details: Optional[TransportOption]`;
  - `local_transport_suggestions: List[TransportOption]`;
  - `additional_local_services_suggestions: List[Dict]`;
  - `dietary_recommendations: List[Dict]`;
  - `sim_card_assistance_info: Optional[Dict]`;
  - `leisure_activity_suggestions: List[Dict]`;
  - `message: str`;
  - `error: Optional[str]`.
- `TransportOption` has `id`, `service_name`, `type`, `provider`, `country` and `city` (required
  strings), plus `accessibility_features: List[str]` and `provenance: Optional[DataProvenance]`.
- `DataProvenance` has `source` (required), `source_url`, `is_mock_data` and others.
- There is no field named `services_suggestions`.
- `immediate_context` is a **profile preference**, not an output field.

### 11.2 Shared rules [PROP]
- **Placeholder strings** (case-insensitive, trimmed): `""`, `n/a`, `na`, `unknown`, `none`, `null`, `-`,
  `tbd`. The logistics prompt tells the model to write `"N/A"`.
- **Real evidence:** provenance is present, `source` is not a placeholder, and `is_mock_data` is False.
  - For `Dict` items: a `provenance` sub-dict that validates as `DataProvenance`, or a non-placeholder
    `source_url`, with no `is_mock_data: true`.
  - Missing provenance is not evidence.
  - Mock data never counts toward SUCCESS (C8).

### 11.3 Field table [PROP]

| Field | Meaningful item | Mandatory when | Satisfies | Limits |
|---|---|---|---|---|
| `airport_pick_up_details` | `service_name`, `provider` and `city` not placeholders, with real evidence | `current_trip.airport_pick_up_required` (Decision B) | pickup | does not check availability |
| `local_transport_suggestions` | as above | the accessibility need, for qualifying items only | accessibility | — |
| Accessibility (C9) | a meaningful pickup or local-transport option with ≥ 1 non-placeholder `accessibility_features` entry | `preferences.accessibility_needs` non-empty | accessibility | checks that features are stated, not that they match the specific need |
| `dietary_recommendations` | ≥ 1 non-placeholder value among the keys `name`, `title`, `restaurant_name`, `description`, with real evidence | `preferences.dietary_needs` non-empty (C10) | dietary | free-form dict: suitability for the diet is **not** checked; plan text must say "options to check", never "suitable" |
| `sim_card_assistance_info` | non-placeholder `provider` or `name`, with real evidence | `current_trip.sim_card_needed` (Decision B) | SIM | free-form dict |
| `leisure_activity_suggestions` | non-placeholder `name`, with real evidence | never | — | optional |
| `additional_local_services_suggestions` | non-placeholder `name` or `service_name`, with real evidence | never | — | optional |
| `immediate_context` (profile) | — | never (C11) | — | advisory; shown for review |
| `status` | — | — | FAILED/BLOCKED → FAILED; PARTIAL caps the result at PARTIAL | — |
| `error` | — | — | a non-placeholder value → FAILED | — |
| `message` | **never used** | — | — | — |

Typed item models for dietary, SIM and service items would be a **future schema change**, affecting the
LLM output contract and `frontend/types/generated/contract.ts` [AUTH].

### 11.4 Status precedence (deterministic, in order) [PROP; OWNER C for PARTIAL]
1. **FAILED:**
   - an exception;
   - not a valid `TravelLogisticsOutput` shape;
   - `status ∈ {FAILED, BLOCKED}` (the model's BLOCKED is not a policy block, so it becomes FAILED);
   - `error` set;
   - retries exhausted, ledger failure, or an unusable replay.
2. **INCOMPLETE:** no meaningful item with real evidence in any field (message-only, placeholder-only or
   mock-only).
3. **PARTIAL:** ≥ 1 meaningful item with evidence, and either a mandatory need is uncovered or the model
   reported PARTIAL.
4. **SUCCESS:** every mandatory need is covered, `status=SUCCESS`, and there is no error. With **no**
   mandatory needs (triggered by `immediate_context` only), ≥ 1 meaningful item with evidence is
   required, and `immediate_context` never counts as coverage.

The workflow-level `BLOCKED` stays reserved for `input_guard` and policy (`graph.py:83–88`).

### 11.5 Trigger (Decision B) [SRC facts, PROP change]
- **Today** `_logistics_needed` reads only dietary needs, accessibility needs and immediate context
  (`logistics_subgraph.py:130–133`).
- **Future:** also `current_trip.sim_card_needed or current_trip.airport_pick_up_required`.

### 11.6 User control and the S6-B2-B amendment (Decision B)

What exists:
- `TripContext.sim_card_needed` and `airport_pick_up_required` (`models/profile.py:125–126`).
- `from_legacy` maps the stored keys `simCardNeeded` / `airportPickupRequired` (`models/profile.py:253–254`).
- The frontend sends the whole stored `profileData` (`frontend/hooks/useMedicalAgent.ts`, around
  line 176), the same path S6-B0 used for `treatmentDate`.

The gaps:
- **No UI input exists:** `frontend/pages/profile/index.tsx` has no such field. The flags appear only in
  generated types (`contract.ts:402`, `:411`).
- **Agents can set both through `TripPatch`** (`models/profile.py:176–177`).

Proposed **versioned amendment "S6-B2-B v2"** [AUTH]:
1. Remove `sim_card_needed` and `airport_pick_up_required` from `TripPatch`.
2. Add them to `_PROTECTED_USER_TRIP_FIELDS` (`graph/state.py`), so legacy-dict merges can't change or
   clear them.
3. The new-plan request (a full `UserProfile`) stays the only writer.

This is additive: the `origin_city` and destination protections and their tests are unchanged.

Existing tests that mention the flags are unaffected:
- `test_s6b0_treatment_date_contract.py:102`, `:222` (TripContext field set);
- `test_models_domain.py:583` (logistics input model).

**Frontend (future):** two profile checkboxes saved to Firestore as `simCardNeeded` /
`airportPickupRequired`, sent by the existing path. New frontend sync tests follow the S6-B0 pattern
(`frontend/test/s6b0_profile_sync.test.mjs`).

---

## 12. R7a routing contract [SRC current routing; PROP additions]

| Logistics outcome | Workflow status | Route | Pending step | Approval | Final proposal | `finalize` runs |
|---|---|---|---|---|---|---|
| SUCCESS | ACTIVE | `finalize` pause | `logistics` | yes | PLAN_FINALIZED, S5 guard still applies (`graph.py:181–207`) | yes |
| PARTIAL (Decision C) | NEEDS_REVIEW, with a `review` record (§13) and recoverable `WorkflowError`s per missing need | `finalize` pause (NEEDS_REVIEW is not in STOPPED) | `logistics` | review only | **NEEDS_REVIEW** (`needs_review` branch, `graph.py:186–188`); never PLAN_FINALIZED | yes, as review |
| INCOMPLETE / FAILED / exhausted / deadline / operation failed | ERROR | `close_early` (`graph.py:345–347`) | none | no | FAILED | no |
| Transient, within budget | unchanged | subgraph loop | — | — | — | — |
| Busy / ledger unavailable / stale attempt | unchanged (run aborted, no write) | none; step remains pending | unchanged | no | none (API error event) | no |
| Inconsistent ledger state | ERROR, fail closed (replaces today's `route_retry` END gap, `graph/retry_budget.py:199–205`) | `close_early` | none | no | FAILED | no |
| Corrupt stored result | ERROR "stored result unusable" | `close_early` | none | no | FAILED | no |
| Legacy checkpoint | `plan_id = legacy:<thread>` | normal | normal | normal | normal | normal |

**Invariants:**
- No failed or incomplete result reaches the approval pause.
- A recovery PASS is never read as a logistics result.
- No path ends without a clear status once the `route_retry` fix is in.

---

## 13. HITL and approval compatibility (PARTIAL flow, Decision C)

**Verified conflict [SRC].** After a NEEDS_REVIEW finalize the graph has no pending step, and:
- `_early_stop_payload` (`main.py:210–216`) returns the **medical over-budget** payload ("well above your
  budget") for any NEEDS_REVIEW proposal without a pending travel verdict;
- `_pending_step` (`main.py:309–311`) returns `"over_budget"`;
- `_select` then treats a click as a medical plan choice (`main.py:506–512`).

`WorkflowContext` (`models/workflow.py:34–46`) has no review-reason field, and `current_stage` is
FINALIZE for every finalized case. So the existing state cannot tell the two reviews apart.

Proposed flow [PROP; R3 amendment AUTH]:
1. **Transition:** the logistics attempt settles SUCCEEDED (execution) and OD-3 gives PARTIAL.
   - The node writes `logistics_plan`, workflow `NEEDS_REVIEW`, and one recoverable `WorkflowError` per
     missing need.
   - It also writes a new system field `review = {kind: "logistics_partial", missing: [...],
     logistics_fingerprint}`. This is a new `AgentState` field and a state-contract change.
2. **Presented:** at the existing `finalize` pause, `_paused_payload("finalize")` shows the available
   logistics cards and a message listing the missing requirements. It uses the existing
   `InterruptPayload.message`. An optional structured `missing_requirements` list would be a frontend
   contract change [AUTH].
3. **Allowed actions:**
   - (a) approve a shown card (existing `_check_logistics_approval`, `main.py:391–401`) → finalize →
     NEEDS_REVIEW proposal, `human_approval_required = true`, never PLAN_FINALIZED;
   - (b) redo logistics with supplemental input (existing `_redo("logistics_dept", extra)`) → charged
     against the logistics chain (Decision A);
   - (c) start a new plan.
4. **Recorded:** the `review.missing` list and `WorkflowError`s (stage LOGISTICS_PLANNING).
5. **Resume after input:** the redo runs logistics again; OD-3 is re-evaluated. SUCCESS clears `review`;
   PARTIAL rewrites it.
6. **Budget:** every redo is one attempt (chain ≤ 3, plan ≤ 9); repeated clicks are idempotent per nonce.
7. **Telling it apart:** `_early_stop_payload` and `_pending_step` check `review.kind` before the
   over-budget branch. `"logistics_partial"` gives a logistics review step, where a card click is
   rejected and only redo or a new plan is allowed. The existing medical over-budget behaviour applies
   only when `review` is absent or `kind == "medical_over_budget"`.
8. **Stale approvals:**
   - Redo clears `logistics_plan` (`REDO_CLEARS`, `main.py:418`), so old card ids are invalid (R3).
   - Finalize refuses a PARTIAL approval whose `review.logistics_fingerprint` differs from the current
     one.
   - The S5 travel PASS binding is unchanged.

HITL pause positions are unchanged.

---

## 14. Accepted milestone compatibility matrix

| Milestone | Result | Notes |
|---|---|---|
| P0-1 | COMPATIBLE | `is_pass_for`, `accept_verdict` and the finalize guard are untouched; `check_travel_verified → "planner"` kept (`test_p01_route_entries.py:53`) |
| S1 free-text HOLD | COMPATIBLE | `_prepare_stream_input` HOLD branch unchanged |
| S2 field separation | COMPATIBLE | verify replay stores the model proposal only; acceptance is recomputed |
| S3 deterministic acceptance | COMPATIBLE | same |
| S4 verifier timeout | COMPATIBLE | no auto-retry; same `system_incomplete` result; the attempt is only recorded. An exhausted verify chain gives INCOMPLETE, never PASS |
| S5 finalization / re-approval | COMPATIBLE | re-verification draws on the plan ceiling; when exhausted it ends NEEDS_REVIEW, never finalized |
| S6-B0 treatment date | COMPATIBLE | TripContext field set unchanged; the SIM/pickup UI follows the S6-B0 profile-sync path |
| S6-B1 recovery | COMPATIBLE WITH VERSIONED CHANGE | the replay boundary must keep the stamped `recovery_days_attested` and must not re-stamp (§7.3); needs a test |
| S6-B2-A prompt/schema | COMPATIBLE | untouched |
| S6-B2-B / C | **COMPATIBLE WITH VERSIONED CHANGE** | Decision B: TripPatch protection list extended (§11.6), "S6-B2-B v2" |
| R3 HITL | **COMPATIBLE WITH VERSIONED CHANGE** | Decision C: the `_pending_step` / `_early_stop_payload` `review.kind` check (§13); redo nonce added to `_redo`; pause positions unchanged |
| Destination lock | COMPATIBLE | untouched |
| Legacy checkpoints | COMPATIBLE | `plan_id` derived; `retry_ledger` state field ignored |
| Current OD-4 implementation (not accepted) | REPLACED in Wave 1E | `test_od4_retry_budget.py::test_R11…` gets a stricter expectation (interrupted attempt charged), documented as a tightening |

No accepted fail-closed behaviour is weakened. Every versioned change above needs owner approval before
implementation.

---

## 15. Security and deployment blockers (outside this design's guarantees)

| Blocker | Status |
|---|---|
| No backend authentication; `thread_id` = client session UUID; client-supplied `user_id` (`main.py:617`, `:700`) (C8) | **deployment-blocking**; ledger persistence does **not** fix it |
| Cross-user session isolation | depends on C8 |
| Ledger access control | separate database roles proposed: the runtime role gets SELECT/INSERT/UPDATE on the ledger tables only; the migration role owns DDL [AUTH] |
| Concurrent runs on one thread (FI-4/R8) | the ledger stops duplicate *provider* work (BUSY); LangGraph state write races remain until R8 |
| Database connection or transaction failure | fails closed (`LEDGER_UNAVAILABLE`, no provider call); pool size **[INV]** |
| Fencing and stale workers | §6.3, §9.4 |
| Sensitive data in retry records | medical results contain treatment information; no prompts, messages or profile stored; `failure_detail` truncated |
| **Retention and cleanup** | **UNRESOLVED; requires owner decision.** No duration is proposed |
| Logging and observability | log `outcome_code`, operation, attempt number and token; never payloads [PROP] |
| Migration ownership | owner or operator (§16) |

---

## 16. Database migration plan (Decision D) [PROP; nothing executed]

**Proposed future files** [AUTH]:
- `ai_service/migrations/retry_ledger/0001_create_retry_ledger.sql`
- `ai_service/migrations/retry_ledger/0001_rollback.sql`

**Rules:**
- **Execution:** run manually by an operator (`psql`) against a **disposable** database first
  (Wave 1C/1D tests), and against production only with separate authorisation.
- **Runtime:** only `SELECT version FROM gocare_retry_schema` at startup. If it is missing or doesn't
  match, the ledger reports `LEDGER_UNAVAILABLE`, so retryable operations fail closed. The application
  never runs DDL.
- The existing `AsyncPostgresSaver.setup()` at startup (`graph/server.py`) is an accepted pre-existing
  behaviour and stays unchanged.

```sql
-- 0001_create_retry_ledger.sql (DRAFT)
BEGIN;
CREATE TABLE gocare_retry_schema (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE gocare_retry_plan (
    thread_id text NOT NULL, plan_id text NOT NULL,
    max_total integer NOT NULL DEFAULT 9, attempts_total integer NOT NULL DEFAULT 0,
    fence_seq bigint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (thread_id, plan_id),
    CHECK (attempts_total BETWEEN 0 AND max_total));

CREATE TABLE gocare_retry_chain (
    thread_id text NOT NULL, plan_id text NOT NULL,
    operation text NOT NULL CHECK (operation IN ('medical.plan','travel.plan','travel.verify','logistics.plan')),
    chain_seq integer NOT NULL,
    state text NOT NULL CHECK (state IN ('OPEN','SUCCEEDED','FAILED','EXHAUSTED','DEADLINE_EXPIRED')),
    max_attempts integer NOT NULL DEFAULT 3, attempts_started integer NOT NULL DEFAULT 0,
    auto_retry boolean NOT NULL, ambiguous_429_used integer NOT NULL DEFAULT 0,
    input_fingerprint text NOT NULL, window_deadline_at timestamptz, last_redo_nonce text,
    succeeded_attempt integer,
    opened_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (thread_id, plan_id, operation, chain_seq),
    FOREIGN KEY (thread_id, plan_id) REFERENCES gocare_retry_plan (thread_id, plan_id) ON DELETE CASCADE,
    CHECK (attempts_started BETWEEN 0 AND max_attempts),
    CHECK (ambiguous_429_used IN (0, 1)));
CREATE UNIQUE INDEX gocare_retry_chain_one_open
    ON gocare_retry_chain (thread_id, plan_id, operation) WHERE state = 'OPEN';

CREATE TABLE gocare_retry_attempt (
    thread_id text NOT NULL, plan_id text NOT NULL, operation text NOT NULL, chain_seq integer NOT NULL,
    attempt_no integer NOT NULL CHECK (attempt_no BETWEEN 1 AND 3),
    kind text NOT NULL CHECK (kind IN ('RUN','AUTO','REDO')),
    fencing_token bigint NOT NULL,
    status text NOT NULL CHECK (status IN ('RESERVED','SUCCEEDED','FAILED_RETRYABLE','FAILED_TERMINAL','INTERRUPTED')),
    input_fingerprint text NOT NULL,
    reserved_at timestamptz NOT NULL DEFAULT now(), lease_until timestamptz NOT NULL, settled_at timestamptz,
    failure_kind text, failure_detail text,
    result_schema text, result_schema_version integer, result_sha256 text, result_payload jsonb,
    PRIMARY KEY (thread_id, plan_id, operation, chain_seq, attempt_no),
    UNIQUE (thread_id, plan_id, fencing_token),
    FOREIGN KEY (thread_id, plan_id, operation, chain_seq)
        REFERENCES gocare_retry_chain (thread_id, plan_id, operation, chain_seq) ON DELETE CASCADE,
    CHECK ((status = 'SUCCEEDED') = (result_payload IS NOT NULL)));
CREATE INDEX gocare_retry_attempt_live ON gocare_retry_attempt (thread_id, plan_id, lease_until)
    WHERE status = 'RESERVED';

INSERT INTO gocare_retry_schema (version) VALUES (1);
COMMIT;

-- 0001_rollback.sql (DRAFT)
BEGIN;
DROP TABLE IF EXISTS gocare_retry_attempt, gocare_retry_chain, gocare_retry_plan, gocare_retry_schema;
COMMIT;
```

- **Rollback:** revert the application code first, so the ledger is no longer referenced, then run the
  rollback script. There are no foreign keys into checkpoint tables.
- **Compatibility:** same database and pool as the checkpointer; checkpoint tables unchanged.

---

## 17. Open technical questions

1. [INV] The live Gemini 429 body structure (`QuotaFailure`, `RetryInfo`).
2. [INV] PostgreSQL lock behaviour and pool capacity in the deployment; latency of `durability="sync"`.
3. [INV] The exact replay boundary for each node, and determinism of post-processing (§7.3), including
   travel's default selection.
4. [INV] The pair-key helper for the `travel.verify` fingerprint: reuse `is_pass_for`'s pair identity.
5. [INV] aiohttp cancellation closing real sockets (offline fake-session test in Wave 1A; real sockets
   untested).
6. [INV] Whether the frontend labels mock provenance (no labelling found by search).
7. [AUTH] Plan ceiling of 9 (§9.3); lease grace 15 s; retention policy.
8. [AUTH] The optional structured `missing_requirements` in `InterruptPayload`; typed OD-3 item models.

---

## 18. Wave 1 implementation scope (proposed; not started)

Every phase needs separate implementation authorisation. Files are marked **C** (confirmed from source)
or **L** (likely). Paths are under `ai_service/` unless stated.

| Phase | Objective | Files | DDL | Tests to add | Existing tests that must stay unchanged | Acceptance | Rollback | Extra authorisation |
|---|---|---|---|---|---|---|---|---|
| **1A** | strict classifier; aiohttp bound proof | `src/agentic/graph/retry_budget.py` (C) | no | `test/agentic/test_retry_classification.py` (every §8.2 row, `__context__` ignored, wrapper-only `__cause__`); `test/agentic/test_gemini_transport_bound.py` (offline fake session: connect error = 2 requests; 503 = 1; cancellation propagates; client closed once) | all | new tests green; full suite green; mutation test on `__context__` | revert one file | implementation |
| **1B** | `ToolCallLimitMiddleware(error)`; async httpx tools; attempt timeout from the remaining window | `src/agentic/agents/medical_planning_agent.py`, `travel_arrangement_agent.py`, `travel_logistics_agent.py`; `src/agentic/tools/web_research_tool.py`, `search_flights_tool.py`, `currency_converter_tool.py`, `get_weather_data_tool.py` (C); `city_to_iata_code_tool.py` (L) | no | `test_tool_call_limits.py` (limit, failed calls count, parallel calls); `test_async_tool_cancellation.py` | S4 and S6 suites; tool tests in `test/agentic/test_tools_*` | tests green | revert the files | implementation |
| **1C** | migration scripts and the schema-version check | new `migrations/retry_ledger/0001_*.sql` | **written, not executed** | DDL reviewed by the owner | — | owner approves the SQL | delete the files | **DDL review** |
| **1D** | ledger service: protocol, in-memory, Postgres | new `src/agentic/graph/retry_ledger.py`; `src/agentic/models/retry.py` (C, replaced) | executed **only on a disposable test database** | `test_ledger_contract.py` (in-memory + Postgres); `test_ledger_concurrency.py` (Postgres race on the final chain attempt and the final plan attempt; BUSY; lease recovery; stale settle; nonce idempotency; replay; corrupt result; outage) | — | in-memory green; **Postgres concurrency tests actually run** (a skip is not proof) | delete the files | **disposable-database authorisation** |
| **1E** | `plan_id`; ledger injection into all three subgraphs; redo nonce; `durability="sync"`; replay boundary; replace the OD-4 subgraph-local ledger | `src/agentic/graph/graph.py`, `state.py`, `subgraphs/medical_subgraph.py`, `travel_subgraph.py`, `logistics_subgraph.py`, `server.py`; `main.py` (C) | no | `test_plan_identity.py`; `test_app_recovery.py` (bare resume; select → `aupdate_state` → resume; reselection; redo charged and idempotent; crash before, during and after the provider; cancellation; two clients → BUSY); verifier tests V1–V4; S6-B1 replay test | all P01, S1–S6, R3, destination and legacy suites | full suite green; no weakened assertions; R11 tightening documented | revert the files (tables can stay) | implementation |
| **1F** | OD-3 field contract; PARTIAL review (`review` field, `_pending_step` / `_early_stop_payload`); trigger; S6-B2-B v2 protection; frontend SIM/pickup inputs; `route_retry` fail-closed | `src/agentic/graph/subgraphs/logistics_subgraph.py`, `src/agentic/models/profile.py`, `src/agentic/graph/state.py`, `main.py` (C); `frontend/pages/profile/index.tsx` (C); `frontend/types/generated/*` (regenerated) | no | `test_od3_field_contract.py`; `test_partial_review_flow.py` (PARTIAL → NEEDS_REVIEW → never PLAN_FINALIZED; card click rejected after a PARTIAL finalize; redo charged; stale fingerprint refused); `test_s6b2b_v2_user_flags.py`; frontend `s6b2b_v2_profile_flags.test.mjs` | R3, R7a, S5, S6-B0 frontend sync tests | all green; `tsc`; `gen_frontend_types --check` | revert | **implementation + S6-B2-B v2 + R3 amendment** |
| **1G** | full regression and acceptance evidence | docs | — | — | everything | 0 failed, 0 XPASS; Postgres suites run; frontend tests; mutation checks; owner review | — | owner acceptance |

1C/1D (DDL and the ledger) and 1E (integration) are deliberately separate changes. 1A and 1B don't
depend on the ledger and can go first.

---

## 19. Explicitly out of scope
- Authentication and session isolation (C8).
- R4, R5, R6 and the destination trust gate.
- L1–L5 beyond the OD-3 fields.
- R8 `interrupt()` migration.
- The real Gemini 429 capture.
- Production DDL.
- Retention jobs.
- Typed OD-3 item models.
- Any change to verifier behaviour beyond recording.

---

## 20. Acceptance criteria for this design
- [x] The four owner decisions are incorporated: A §4.3/§6.2; B §11.5–§11.6; C §11.4/§12/§13; D §16.
- [x] Redo consumes the existing chain budget and is idempotent per nonce.
- [x] SIM and pickup are user-controlled, with the S6-B2-B v2 impact documented.
- [x] PARTIAL routes to NEEDS_REVIEW and can't reach PLAN_FINALIZED; the `_pending_step` conflict is
  documented.
- [x] DDL is separated from startup.
- [x] Chain identity is stable across resume and reselection (fingerprint is not the identity).
- [x] Concurrent reservations are handled by the plan-row lock and `CHECK` constraints.
- [x] Interrupted attempts are charged; the crash-after-response window is documented.
- [x] The hidden aiohttp re-send is counted (≤ 2 per model call).
- [x] Classification never reads `__context__`.
- [x] Tool limits and thread-cancellation limits are documented.
- [x] OD-3 mandatory coverage is explicit per field.
- [x] R7a and S5 compatibility are documented.
- [x] No accepted milestone is silently weakened; versioned changes are listed.
- [x] Authentication remains a visible blocker.
- [x] Retention is unresolved, not invented.
- [x] The Wave 1 plan is phased and bounded.

**Open for owner review:** §9.3 (the plan ceiling), §11.6 (S6-B2-B v2), §13 (the R3 amendment), §15
(retention), §16 (DDL).
