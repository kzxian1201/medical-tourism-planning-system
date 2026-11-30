# 09 — Consolidated Gap Register and Readiness Decision (2026-11-28)

This register supersedes `docs/gap-register.md` (21 Nov) **for readiness purposes only**. It consolidates the pre-UI/UX closure register (`v1.0-evidence-20261123/pre-uiux-production-readiness-closure-20261126/07_…csv`, PG-01..38) with today's findings. The older PG ids are cited where a gap continues.

**Gap types:** CD confirmed defect · MI missing implementation · MV missing verification · EL environment limitation · DL data limitation · PL permission limitation · FC future capability.

## 1. P0 — Critical

**None confirmed.** No defect makes the current portfolio demonstration misleading, unsafe or materially broken, **provided the documented disclosures are used** (`artifacts/demo/GoWell_MY_Demo_Script.md` §0, and the frozen claim set `pre-uiux…/09`, `10`).

## 2. P1 — Important (before a controlled pilot)

| ID | Area | Gap | Type | Evidence | User / business impact | Recommended action | Portfolio blocker? | Pilot blocker? | Production blocker? |
|---|---|---|---|---|---|---|---|---|---|
| G-P1-01 | Persistence | The finished plan is not saved (browser tab only) | MI | `SessionContext.tsx:289-296`; `PLAN_NOT_SAVED_NOTE` | The user loses the plan on reload; history shows no finished plans | Owner decision D-A0 / P7-OD-04 (FP-* options), then implement | No (disclosed on screen) | **Yes** | Yes |
| G-P1-02 | E2E | The signed-in browser journey (B3) has not been verified on the current tree | MV / PL | `03` | Frontend ↔ backend integration with real auth is unproven | Owner-run B3 in an isolated Firebase test project (`03` §4) | No (disclose) | **Yes** | Yes |
| G-P1-03 | Product / budget | **Domestic (MYR) budgets are unsupported.** The profile accepts USD only; MYR against a USD price is refused; there is no conversion (PG-38) | MI | `profile/index.tsx:336`; replay scenario 4; DRY L05 | Malaysian domestic travellers, a primary group, must think in USD | Owner decision: accept a MYR budget with MYR-priced data, **or** approved conversion with disclosed rates. The 20% tolerance stays unchanged either way. | No (disclose) | **Yes** | Yes |
| G-P1-04 | Copy | The hero says "Plan a medical trip **to** Malaysia", which frames the product for international travellers only | CD (copy) | `pages/index.tsx` hero; recording at 0:14 | Domestic users may think the product isn't for them | Owner copy decision (UX Writing Guide), e.g. "…a medical trip **in** Malaysia…" | No | Should | Should |
| G-P1-05 | UX | A blocked or unrecognised request is rendered as a full "GoWell MY Itinerary" ("Status: Not supported", "Print this plan", "Still to check"), with the clarifying question at the bottom | CD (UX) | `pages/plan/index.tsx:186` renders every `result` via `FinalizedPlanDisplay`; `planView.ts:561`; recording 4:11–4:30 | A refusal looks like a plan; the actual question is easy to miss | A refusal / clarification view for `status=blocked` (a Notice with the message and "New plan"), with an FE test. Needs a design decision; see `REMEDIATION_CHANGE_LOG.md` §2. | No (narrate in the demo) | **Yes** | Yes |
| G-P1-06 | Privacy | The Privacy Policy claims "explicit consent". The only mechanism is one Terms + Privacy checkbox: unrecorded, not health-specific. Legal pages are drafts (PG-36). | MI / CD (claim) | `privacy-policy.tsx:21`; `register.tsx:133-141` | A consent claim that the implementation does not support | Recorded, versioned, health-data-specific consent; legal review | No (page marked Draft) | **Yes** | Yes |
| G-P1-07 | Privacy | **Account deletion leaves the profile photo in Firebase Storage** (`profile_photos/{uid}`) | CD | `SessionContext.tsx:458-464, 487-497` (no `deleteObject`) | Personal data survives account deletion | Delete the Storage object in `deleteAccount` (needs the Firebase emulator or a test project to verify) | No | **Yes** | Yes |
| G-P1-08 | Accessibility | No AccessLint run, contrast measurement, screen-reader pass, 200% zoom or real-device test | MV | `08` §2; Phase 5 §13 | Unknown barriers | Run `accessibility-audit` (WCAG-EM) on the signed-in flows | No (claim no conformance) | **Yes** | Yes |
| G-P1-09 | AI evaluation | Live-model quality, latency and cost have never been measured | PL | `04` §3; 1 skipped test | Real behaviour unknown | Authorisation file (model ids, prices, `max_cost`), then a bounded L01–L10 live pass | No (disclose "offline only") | **Yes** | Yes |
| G-P1-10 | Data | No permissioned real provider data in the runtime. The Active KB is LLM-rewritten; 0/416 fields evidenced; the recovery registry is empty; the MOH 68-row beds slice is not integrated. | DL / PL | `05B` §1 | No verified hospital, treatment, price or recovery facts | Rights-cleared sources (EXT-03/04); activate the deterministic KB rebuild (DATA-02) | No (synthetic, labelled) | **Yes** | Yes |
| G-P1-11 | RAG evaluation | Formal E1 (method) and E2 (answer quality) are BLOCKED | DL / PL | `05A`, `05B` | No defensible method choice or faithfulness figure | EXT-01..04, OD-10/10b/11 | No (claim "framework built") | **Yes** | Yes |
| G-P1-12 | Persistence | Checkpoint durability is not verified (15 Postgres tests skipped); the session registry is memory-only and single-process | MV / MI | `06` §4 | Restarts lose every paused session | Disposable-DB verification; registry durability decision | No | **Yes** | Yes |
| G-P1-13 | Security | The prompts have no untrusted-content guidance (PG-37); model susceptibility to injection is untested | MI / MV | `06` §2 | Model output could be steered (the gates still hold) | Add prompt guidance plus live injection scenarios | No | **Yes** | Yes |
| G-P1-14 | Privacy | Backend planning data is not deleted on account deletion; no retention policy; logs are not redacted | MI | `06` §3 | Data lifecycle is undefined | Retention policy; Wave 4 deletion; a redaction layer | No | **Yes** | Yes |
| G-P1-15 | Security | Firestore rules were not re-verified with the emulator on the current tree | MV / EL | `02` row 12 | An ownership regression would go unnoticed | Run `frontend/test/rules` with the emulator | No | **Yes** | Yes |
| G-P1-16 | Delivery | The Phase 3–5 work is uncommitted; the branch is 11 commits ahead of origin and unpushed; no green remote CI has been observed (D-8) | EL / process | `00` §1; `10` | Risk of losing work; CI unverified on Linux | Owner-approved commit (`10`), push, observe CI | **Yes, until committed** (risk of loss) | Yes | Yes |

## 3. P2 — Future (production and commercialisation)

| ID | Area | Gap | Type | Portfolio | Pilot | Production |
|---|---|---|---|---|---|---|
| G-P2-01 | Scale | Multi-instance operation (each worker has its own registry and checkpoints) | MI | No | No | **Yes** |
| G-P2-02 | Operations | CI/CD to an environment, deployment, rollback, observability dashboards, SLA, incident response | MI | No | Partly (monitoring and incident handling) | **Yes** |
| G-P2-03 | Governance | Medical and legal review; data governance; real-user outcome validation | MI | No | Partly | **Yes** |
| G-P2-04 | Privacy / context | The travel planner receives the full profile, medical history included (`travel_subgraph.py:87`) | MI | No | Should | Yes |
| G-P2-05 | Product | One-way flight search, so the budget is never "complete" (D-14, disclosed) | MI | No | Should | Yes |
| G-P2-06 | Hygiene | The dormant non-strict `policies/recovery.py` has no runtime consumer (PG-35) | CD (hygiene) | No | No | Should |
| G-P2-07 | Scope | Booking and payment: excluded by design (FYP limitation 1; current scope) | FC | No | No | No (out of scope) |
| G-P2-08 | Code quality | 7 pre-existing TypeScript errors in `LiquidGlassModal.tsx` (CI reports, doesn't enforce) | CD | No | No | Should |
| G-P2-09 | Operations | The default CORS list is the localhost:3000 origins only; other origins need `CORS_ORIGINS` (fails closed) | EL | No | Config item | Config item |
| G-P2-10 | Docs | `docs/reference/original-fyp` is an empty 0-byte file; README test/status lines are dated 25 Nov | CD (docs) | No | No | No |

## 4. Readiness decisions (separate per stage; no overall percentage)

### Stage 1: Portfolio / reproducible demo → **READY WITH DOCUMENTED LIMITATIONS**

| Criterion | Evidence | Met? |
|---|---|---|
| Complete product experience | Real frontend (public pages) plus a replay of real backend runs covering all three pauses, the over-budget approval, the recovery stop, the currency refusal, the clarification and free text at a pause | Yes (signed-in live run: owner-run only) |
| Reproducible core journeys | Capture test plus the replay builder plus the recorder script; deterministic | Yes |
| Understandable agent workflow | `01` diagram; decision traces in the replay | Yes |
| Offline regression evidence | 2903/0/16 backend, 340/340 frontend, tsc, lint, build (`02`) | Yes |
| Evaluation evidence | Agent DRY 18/0/2; agent eval v2.0.1 unchanged; RAG method (synthetic, NO WINNER) and RAG metrics (retrieval only) | Yes, labelled |
| Clear limitations | This register; the on-screen banner and labels; the closing card | Yes |
| Truthful demo and documentation | Captions guarded (the recorder aborts if the banner isn't demo mode); claim set `pre-uiux…/10` | Yes |

**Conditions:**
1. Use the disclosures in the demo script.
2. Don't claim live-model, E2E, RAG-quality, verified-data or persistence results.
3. Commit the work (G-P1-16) before presenting.

### Stage 2: Controlled pilot → **NOT READY**

Blocked by G-P1-01, 02, 03, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14 and 15. Most of these are permission or data limitations outside engineering control (Firebase test project, model authorisation and pricing, rights-cleared data, a disposable DB, legal review).

### Stage 3: Production → **NOT READY**

Everything in Stage 2, plus G-P2-01, 02 and 03 (multi-instance, operations, governance and medical/legal review).

## 5. Addendum (2026-11-28, after publication; the register above is unchanged)

| ID | Change since the run of record |
|---|---|
| G-P1-16 | **Closed.** The work was committed and pushed. The CI baseline was fixed in `aaa6731`, `a7e0f75` and `02c6f3e`. GitHub Actions run `46143506716` passed both the backend and the frontend jobs on `02c6f3e`, and `main` was then fast-forwarded to `02c6f3e`. |
| G-P2-08 | **Closed** in `aaa6731`. The `LiquidGlassModal.tsx` props are typed, and CI now runs a blocking `tsc --noEmit -p tsconfig.json --strict` with 0 errors (`02` §8). |
| G-P2-10 | **README part closed** by the Portfolio v1.0 documentation update. `docs/reference/original-fyp` is untracked and not part of the repository. |
| New (CI scope) | The 3 Active Knowledge Base tests are **skipped, not passed**, in clean CI, because the database is git-ignored (`02` §8). What they guard is verified only where the file exists. |

**Readiness decisions:** unchanged. Portfolio: READY WITH DOCUMENTED LIMITATIONS. Controlled pilot: NOT READY. Production: NOT READY. Condition 3 of Stage 1 (commit the work) is now met.

## 6. Addendum (2026-11-30, product and project positioning refinement; uncommitted; the register above is unchanged)

| ID | Change |
|---|---|
| G-P1-04 | **Fixed in the working tree, pending owner review.** The homepage hero (`frontend/pages/index.tsx`) now reads "Plan a healthcare trip in or to Malaysia that you can explain to your doctor." Its lead line says "Tell us the healthcare service you've chosen. We'll suggest hospitals, …" instead of "We'll suggest treatments, …". No other UI string was changed. |
| New G-P2-11 | **Accessibility is not enforced by code, and not evaluated.** Accessibility needs are passed to the travel and logistics planners and to the verifier. `policies/accessibility.py` (`AccessibilityPolicy`) is unit-tested, but `PolicyRunner` has no runtime consumer (the same finding as AG-01 in `architecture/architecture-overview.md`). No scenario asserts on accessibility handling. Future work: wire the policy into the travel and logistics stages, and add a DRY scenario for it. Severity: Should, for a pilot. |
| New P1-N1 (2026-12-01) | **PostgreSQL persistence can't be enabled.** `create_session_registry` (`graph/server.py`) rejects non-memory checkpointers, so a reachable `POSTGRES_URI` makes start-up fail. Production requires PostgreSQL, so a production start fails. This extends G-P1-12. See `FINAL_PROJECT_CLOSURE_EVALUATION.md` §6.5. |
| Documentation | The product, charter and evaluation documents were added under `docs/product/`, `docs/project/` and `docs/evaluation/evaluation-plan-v1.md`, and the README was reorganised. The four-state decision lifecycle (USER_SELECTED, AGENT_SUGGESTED, SYSTEM_VERIFIED, USER_CONFIRMED) is documented as **designed, not implemented** (`progress/w2-destination-trust-contract.md`). |

**Readiness decisions:** unchanged.
