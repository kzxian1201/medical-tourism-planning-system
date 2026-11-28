# GoWell MY — Final Executive Summary (2026-11-28)

**Product:** GoWell MY, a human-centred agentic medical travel planning workspace (Planning Workspace + AI Concierge) for Malaysian domestic travellers and for international travellers coming to Malaysia.

**Engineering positioning:** an evidence-aware, human-authorised agentic planning system.

**It is not:** a diagnosis, clinical decision, fitness-to-travel, hospital-ranking, booking or payment system, nor a verified provider directory.

**Final status:**
- **Portfolio / reproducible demo:** READY WITH DOCUMENTED LIMITATIONS.
- **Controlled pilot:** NOT READY.
- **Production:** NOT READY.

---

**1. What was the original FYP trying to solve?**
Three problems: misinformation in medical travel, fragmented information that makes decisions hard, and the lack of personalised recommendations. The objectives were (1) reliable, verifiable information, (2) one unified platform, and (3) personalised, context-aware recommendations using agentic AI. The FYP itself recorded three failures: frontend–agent integration (null and non-string responses), session and user-ID persistence, and limited data. (`ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md`)

**2. What has GoWell MY genuinely achieved?**
- A typed, schema-checked frontend–backend contract (the FYP's crash class).
- Server-verified identity and per-user session ownership (the FYP's ID problem).
- An enforced human-in-the-loop at every step.
- Deterministic safety rules: a 20% budget tolerance; currency never guessed; unknown cost never shown as 0; strict recovery evidence; finalization only for a verified flight and hotel.
- Honest uncertainty labelling.
- A redesigned human-centred UI.

**Not achieved:** verified real Malaysian provider data (O1 in data terms).

**3. What is the current actual architecture?**
- A Next.js frontend with Firebase Auth and Firestore.
- A FastAPI backend with one SSE endpoint, behind Firebase token verification.
- A **code-orchestrated LangGraph** workflow: input guard (deterministic intent check) → medical → *pause* → travel (with verifier) → *pause* → logistics → *pause* → finalize. LLM planners work inside the steps; deterministic gates sit between them.
- The KB is a SQLite keyword lookup. Sessions and checkpoints are in memory, in one process. (`01`)

**4. What agentic-engineering capabilities are proven?**
Offline only:
- interrupt / validate / resume HITL, where free text and unknown choices never resume;
- tool allow-lists and call limits;
- the retry budget;
- the deterministic intent refusal (0 model calls);
- verdict binding to the selected pair;
- a call cap and a pre-dispatch cost guard;
- safe failure with no model (no fabricated plan).

Evidence: 2,903 backend tests; Agent DRY L01–L10 with 18 PASS / 0 FAIL / 2 LIVE_ONLY; agent eval v2.0.1 with no hard-gate failure. (`02`, `04`)

**5. What RAG capabilities are proven?**
- The runtime KB lookup finds the expected record in the top 3 for 38/38 developer-written cases and abstains on 10/10 not-in-KB cases. Record-level provenance is complete, but the sources are not verified.
- A method comparison exists on a **synthetic** corpus: **NO WINNER**. Hybrid methods gain recall but never abstain on controls.
- Answer-level quality (faithfulness, answer relevance) is **not** measured. (`05A`, `05B`)

**6. What remains offline-only?**
All agent, workflow, HITL, budget, recovery, finalization and RAG evidence. Every model in these runs is scripted, or the real model class was used with a dummy key and a call cap of 0.

**7. What has not been tested in a real environment?**
- signed-in browser E2E (B3);
- the live model (quality, latency, tokens, cost);
- Firestore rules on the current tree;
- durable Postgres checkpoints (15 tests skipped);
- live external tools;
- real users.

Signed-out pages and the API auth boundary **were** checked over real local HTTP today. (`03`)

**8. What are the critical remaining gaps?**
- **No P0.**
- **P1 (block a pilot):**
  - finished plans aren't saved;
  - B3 not verified;
  - **domestic MYR budgets unsupported**;
  - refusals rendered as an "itinerary";
  - consent claim unsupported and legal pages are drafts;
  - **account deletion leaves the profile photo** in Firebase Storage;
  - accessibility not verified;
  - no live evaluation;
  - no permissioned real data;
  - formal RAG E1 / E2 blocked;
  - durability not verified;
  - no prompt-injection guidance;
  - no data retention or redaction;
  - the work is uncommitted and unpushed. (`09`)

**9. Is the project ready for a portfolio demonstration?**
**Yes, with documented limitations.** Conditions:
1. use the demo disclosures;
2. make no live, E2E, RAG-quality, verified-data or persistence claims;
3. commit the work first.

**10. Is it ready for a controlled pilot?**
**No.** The pilot needs:
- a real auth E2E run;
- live evaluation;
- permissioned data;
- durable persistence;
- consent and legal review;
- the deletion fix;
- monitoring and incident handling.

**11. Is it production-ready?**
**No.** On top of the pilot items it also lacks multi-instance support, operations (CI/CD to an environment, rollback, observability, SLA) and governance (medical and legal review).

**12. What does the final demo actually demonstrate?**
`artifacts/demo/recording-20261128/output/GoWell_MY_Portfolio_Walkthrough_20261128.webm` (5:09, 0 external requests) shows two parts:
1. The **real frontend**, production build, signed out, with the real demo-mode backend banner: homepage, journey steps, scope boundaries, registration consent, the signed-out workspace and the draft privacy page.
2. A **replay of real backend runs** captured today: a normal journey to the final plan, the strict recovery stop, the over-budget approval, the MYR refusal, the clarification, and free text at a pause.

It is **not** the signed-in live E2E demo. That needs the owner's Firebase sign-in, and the script, shot list and checklist are ready for it (`artifacts/demo/GoWell_MY_Demo_Script.md` §3).

**13. What files are ready for Git staging?**
- Commit 1: 59 owner Phase 3–5 files.
- Commit 2: 58 assessment and evidence files.

Both have explicit `git add` commands in `10` §4. Nothing has been staged.

**14. What must remain excluded?**
- `.env` and `frontend/.env.local` (ignored, never opened);
- the root artefacts `1`, `c`, `Claude outputs/`, `.claude/`, `GoWell MY UIUX.pdf`, `current uiux.odp`;
- the empty `docs/reference/original-fyp`;
- by recommendation: the FYP report PDF (personal data; D-G1) and the 32.6 MB video (use a release asset or LFS; D-G2).

**15. Recommended final commit messages (no AI trailer, per owner preference):**
- `feat(ui): Rain & Paper planning workspace and final product experience (Phases 3-5)`
- `docs(assessment): comprehensive validation, evidence and portfolio demo materials (2026-11-28)`

The full bodies are in `10` §4.

---

**What happened, and the safety boundaries kept:**
- **Product code:** none changed (the index and tracked diff are identical at start and end).
- **External calls:** none. No live model, Firebase or Firestore operation, external API, DB mutation, deployment, staging, commit or push.
- **RAM gate:** passed before every run (3.36–4.31 GB free).
- **Demo:** one rejected take, removed (its caption claimed demo mode while the banner said "unknown").

---

**Addendum (2026-11-28, after publication).** Items 13–15 have been carried out. Both commits were made and pushed, the CI baseline was then fixed, and GitHub Actions run `46143506716` passed the backend and frontend jobs on `02c6f3e`, which is now `main`.

In CI, the 3 Active Knowledge Base tests are skipped because the database is git-ignored. The backend count from a local, Linux-equivalent CI projection is 2,908 passed, 0 failed, 25 skipped. That is a projection, not the count GitHub Actions reported.

The readiness decisions above are unchanged. See `09` §5.
