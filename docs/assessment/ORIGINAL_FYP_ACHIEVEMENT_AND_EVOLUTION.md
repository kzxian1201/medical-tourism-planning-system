# Original FYP Achievement & Evolution Report

**Baseline source:** `docs/reference/<original FYP report>.pdf` (owner-held, filename withheld: it contains personal student information) (281 pages). It was read for the abstract, §1.2 problem statements, §1.4 objectives, §1.5 solution, §1.7 scope and limitations, §5.1 architecture, §7.1 test plan, and Chapter 8 (achievements, limitations, recommendations). `docs/reference/original-fyp` is an empty file and contributed nothing.

**Current source:** the repository as of 2026-11-28 (`00`) and today's evidence (`02`–`08`).

## 1. The original FYP in brief

| Item | Original (FYP report) |
|---|---|
| Problems (§1.2) | 1. Misinformation in medical travel. 2. Complex decision-making due to fragmented information. 3. Lack of personalised recommendations. |
| Objectives (§1.4) | 1. Provide reliable and verifiable medical tourism information. 2. Integrate fragmented medical travel data into a unified platform. 3. Deliver personalised, context-aware recommendations using agentic AI. |
| Solution (§1.5) | An "LLM-based single-agent system": a central Planning Agent (Google Gemini) delegates to a Medical Planning Tool, Travel Arrangement Tool and Travel Logistics Tool, each with sub-tools |
| Architecture (§5.1) | Planning Agent → main tools → sub-tools; SQLite RAG knowledge base (hospitals, treatments, doctors, visa, accommodation) ingested from JSON; Google Serper (web), Amadeus (flights and hotels), WeatherAPI; Firebase (auth, sync); React/Next.js frontend |
| Target user (§1.7.1) | The international medical tourist |
| Testing (§7) | Backend-only unit tests (sub-tools) and integration tests (main tools, Planning Agent). **"End-to-end integration of the frontend and AI Agent" was explicitly not tested** (Table 7.3). |
| Claimed achievement (§8.1) | All three objectives "achieved". Information is "as accurate as possible" (manual checks plus API providers). HITL: options for each part, the user decides. |
| Stated limitations (§8.2) | 1. The agent could not be fully integrated with the frontend (null or non-string responses crash the frontend; no type validation). 2. Session management and persistence (missing UserID/SessionID on writes; profile updates and history failing; state lost on refresh). 3. Data limits (manually collected, not publicly reusable; web-research fallback; accuracy "sometimes not very high"). 4. No booking or payment. |
| Recommendations (§8.3) | Short term: strict response validation, a standard non-null error format, friendly error cards; mandatory UserID/SessionID pre-checks; robust state management; try/catch on every DB write. Long term: partner with certified hospitals and providers; more APIs; booking and payment; an end-to-end travel assistant. |

## 2. Objective → current product traceability matrix

| Original FYP problem / objective | Original implementation | Current GoWell MY implementation | Current evidence | Remaining gap | Assessment |
|---|---|---|---|---|---|
| **O1 / P1: reliable and verifiable information** | Manually searched data plus API providers; the LLM synthesised the plan; the report states accuracy was "sometimes not very high" | Deterministic **provenance and freshness labels** on every KB value; "Synthetic demo data · not a real price" chips; unknown values shown as unknown (never 0); the **strict recovery rule** (no approved evidence → INCOMPLETE; the planner's estimate is never used); a fail-closed data-rights qualification pipeline | `05B` (source validity and provenance completeness 1.0; abstention 10/10); `01` §2.4–2.5; recording 2:48–3:19 | **No permissioned real provider data in the runtime** (Active KB LLM-rewritten; 0/416 evidenced fields; recovery registry empty; the MOH 68-row beds slice is not integrated) | **Advanced in method, not in data.** The system now refuses to present unverified facts as verified, which is a real advance over the FYP. It still cannot *provide* verified Malaysian medical facts. The FYP's "achieved" claim for O1 is not supported by current evidence for real data. |
| **O2 / P2: unified platform for fragmented data** | One agent with three tools; a single plan output | One workspace: medical → travel → logistics → finalized plan, with a consolidated budget summary ("Known costs so far (incomplete)"); typed state carries selections across stages; finalization is bound to the verified flight and hotel | Replay scenario 1 (full journey); `01` §2.6 | Travel and logistics tools are **stubbed** (no live providers); one-way flight search; the plan isn't saved | **Achieved for workflow integration** (offline and demo). Real-data integration is not achieved. |
| **O3 / P3: personalised, context-aware recommendations with agentic AI** | The Planning Agent used profile data and asked for confirmation | Profile-driven planning (treatment, dates, budget, accessibility, dietary needs); HITL at three pauses plus over-budget approval; the user can redo or regenerate; free text never resumes; rejected or stale options aren't reused; the deterministic intent check asks when the treatment is unknown | DRY L01–L10 (18 PASS / 0 FAIL); `test_w2_destination_intent_lock.py`, `test_s6b2b_origin_city.py`, redo tests | **Live model behaviour unmeasured**; the travel planner receives the whole profile; domestic MYR budgets unsupported | **Advanced and offline-verified** for constraint preservation and human authority. Recommendation *quality* is unverified. |
| **Limitation 1: frontend–agent integration (null and non-string responses)** | Not integrated end to end; frontend crashes | One SSE contract (`/chat/stream`) with typed events; a generated JSON-schema contract (`types/generated/contract.ts`, CI-checked: **matches today**); a frontend P0 hardening that option cards and money values never crash (C2); friendly error and refusal messages | `02` rows 2, 5, 6; FE `c1_robustness`, `c1_money`, `c1_option_cards` | Signed-in browser E2E (B3) not run on the current tree | **Substantially solved at contract and unit level.** Not proven in a real browser session. |
| **Limitation 2: session and user-ID consistency** | Missing UserID/SessionID on writes; async races | The server owns identity: the verified Firebase uid replaces any body identity (mismatch → 403); sessions are keyed by (uid, session id); unknown or foreign → 404; one run per session | `test_session_ownership.py`, `test_auth_api.py`, `test_thread_isolation.py`; real HTTP 401 today | Firestore rules not re-verified with the emulator | **Solved at the backend** (offline + local HTTP). The client side is partly verified. |
| **Limitation 3: profile and history persistence** | Profile writes failed; history failed to load; state lost on refresh | The profile is saved to Firestore with merge semantics (tested); history lists session metadata; **the finished plan is deliberately not saved** and the UI says so; backend sessions are in memory | FE `s6b0_profile_sync`; `06` §4 | Finished-plan persistence (owner decision); durable checkpoints unverified; lost on restart | **Partly solved and honestly disclosed.** Profile persistence improved. Plan persistence is still missing. |
| **Limitation 4: data source coverage and reliability** | Manual data, not reusable | Rights-qualification tooling (fail-closed); KPJ data prohibited after INC-01; 30 public sources catalogued; the MOH CC BY beds slice | `05B` §1; pre-evaluation qualification records | No rights-cleared text corpus (0 passages) | **Not solved.** Governance tooling exists; the data does not. |
| **Limitation 5: booking and payment** | Not included | Not included (scope boundary stated on the homepage) | Recording 0:14–1:14 | — | **Unchanged by design** (correct for scope) |
| **Testing gap: no frontend–agent E2E or UAT** | Backend unit and integration only | 2,903 backend tests; 340 frontend tests; offline API E2E through the real FastAPI app; agent DRY evaluation; a replay of real runs | `02`, `04` | Real browser E2E, live model, UAT | **Much stronger offline evidence.** Real-environment evidence is still missing. |

## 3. Evolution summary

| Dimension | FYP (2025) | GoWell MY (Nov 2026) |
|---|---|---|
| Agent control | The LLM orchestrates tools (single agent) | Code orchestrates (LangGraph); LLM planners inside steps; deterministic gates between steps |
| Human authority | Options offered; the user chooses | Enforced: interrupts plus server-side validation of each choice against the paused step; explicit over-budget approval |
| Safety rules | Prompt-level | Code-level (budget 20%, currency never guessed, strict recovery evidence, verified-pair finalization) |
| Truthfulness | "As accurate as possible" | Provenance labels; "Synthetic demo data"; unknown ≠ 0; INCOMPLETE instead of a guess |
| Users | International medical tourists | International **and** domestic (owner, 28 Nov). Domestic is not yet fully supported (USD-only budget). |
| Evidence | Manual test tables | Automated regression and evaluation frameworks with frozen specs and reproducible artefacts |

**Bottom line:** GoWell MY genuinely advances the FYP's engineering objectives:
- **integration robustness**, through a typed contract;
- **identity and session ownership**, through server-side verification;
- **human authority over each step**;
- **honest handling of uncertainty**.

It does **not yet** deliver the FYP's information objective with real, verifiable Malaysian provider data. The FYP's own claim to have achieved Objective 1 is not supported by current evidence.
