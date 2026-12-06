# GoWell MY: Demo Script (portfolio presentation)

## 0. Mandatory disclosures (say these, or show them on screen)

1. "This runs in **demo mode**: the models are scripted, and every hospital, price, flight and hotel is synthetic."
2. "GoWell MY is a planning workspace. It doesn't diagnose, give medical clearance, book or take payment."
3. "The evidence is **offline**: 3,947 backend tests pass, with 2 skipped (a hosted-model test that isn't authorised and a local-model test that isn't configured), in a run on 6 December 2026 against a disposable PostgreSQL database and the real MCP fetch server. Separately, 354 frontend tests pass. No model, hosted or local, is approved for live use. The signed-in browser journey has not been verified end to end."
4. "RAG: the knowledge-base lookup ranks records with BM25 by default; keyword lookup is an option. No knowledge-base record is approved for live use. The retrieval comparisons are offline, on question sets written by the developer or an AI evaluator, so they don't show real-world retrieval quality."
5. "Finished plans aren't saved to the account; the account keeps your profile and a starting record for each plan. In this demo the server keeps sessions in memory, so they're lost when it restarts. PostgreSQL persistence exists, but it has been tested only on a local throwaway database."

**Never say:** "verified hospitals", "real prices", "medically approved recovery", "production-ready", "E2E tested", "RAG evaluation passed".

## 1. Narration for the recorded walkthrough (5 min)

| Time | Say |
|---|---|
| 0:00 | "GoWell MY is a human-centred workspace for planning medical travel in Malaysia, for domestic and international travellers. It helps you prepare and compare; decisions stay with you, your doctor and the hospital." |
| 0:14 | "This is the real frontend. The banner comes from the running backend: it is in demo mode, with synthetic data." |
| 0:30 | "Planning runs in seven steps. Three of them stop and wait for your choice. That is the human-in-the-loop, and it is enforced on the server, not just in the UI." |
| 0:50 | "The plan tells you what it doesn't know. Unknown costs aren't counted as zero, and a recovery period that hasn't been checked against evidence is never shown as passed." |
| 1:14 | "Accounts use Firebase. Planning needs a verified account: the backend rejects any request without a valid token." |
| 1:35 | "The privacy pages are drafts awaiting legal review. Recorded consent is still on the gap list." |
| 1:46 | "From here this is a replay of real backend runs, captured today from the current code. These are the real workflow, gates and pauses, with scripted models." |
| 1:57 | "The request passes a deterministic intent check, then the medical step proposes options, each checked against the budget, and the workflow pauses." |
| 2:10 | "Only after the user picks a plan does travel planning run. On the right is the decision trace. The recovery check passed here only because the demo uses *synthetic* evidence, and the trace says so." |
| 2:35 | "The final plan. Its known costs are incomplete, because the return flight isn't priced. It says what to confirm with your doctor and hospital, and that it isn't saved." |
| 2:48 | "This is the production rule. Without reviewed recovery evidence, recovery is *incomplete*. The planner's own 14-day guess is not used, and approving a flight anyway is refused." |
| 3:19 | "Over budget by more than 20%? It stops and asks. Choosing it again is an explicit approval, recorded, and only then does the run continue." |
| 3:53 | "A budget in ringgit against a price in dollars. It doesn't guess an exchange rate: it refuses. That is safe, and it is also a gap for domestic users that I'll address next." |
| 4:11 | "If it can't tell what you want, it asks. No model is called." |
| 4:30 | "Typing 'yes go ahead' at a pause doesn't approve anything. You have to choose." |
| 4:53 | "To sum up: a code-orchestrated agentic workflow, human approval at every step, evidence-aware outputs, and an honest line between offline evidence and what still needs a live environment." |

## 2. Agentic-engineering talking points (Q&A)

- **Why code orchestration?** The steps have a required order and safety gates. LLMs plan inside each step; deterministic code decides budget, recovery, valid choices and finalization.
- **How is HITL enforced?** By LangGraph interrupts plus server-side validation of every choice against the paused step. Free text and unknown ids are refused.
- **How is it evaluated?** Hard checks on workflow state, not text: offline, 30 of 30 system scenarios pass with scripted models and mocked tools. Bounded live runs with a cost cap answered grounded questions over an open corpus, but the planning runs were limited by provider errors and quota, and no live planning journey has completed. The local `llama3.2:1b` was evaluated and not approved, so no model is approved for live use.
- **RAG:** BM25 over a small SQLite knowledge base, with keyword lookup kept as an option and as the rollback; a separate strict name matcher decides the source labels. Offline, on planner-style queries, BM25 found the intended record far more often than keyword lookup (nDCG@3 0.943 against 0.668). Dense and hybrid scored higher on an open corpus, but they need an embedding model the runtime doesn't ship. The question sets weren't independently reviewed.

## 3. Owner-run signed-in demo (the final E2E recording; not yet done)

**Prerequisites:**
- an isolated Firebase test project or test account;
- `frontend/.env.local` pointing at it;
- port 3000.

**Backend:**
```
GOCARE_DEMO_MODE=on GOCARE_FIREBASE_PROJECT_ID=<test-project> EXTERNAL_TOOLS= POSTGRES_URI= \
  .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

**Frontend:** `cd frontend && npm run dev`

**Recording:**
- Windows Game Bar (Win+Alt+R) or OBS, at 1440 × 900 or larger, in a browser profile with no personal bookmarks.
- Follow shot list §B.

**Checklist:**
- [ ] The banner shows DEMO MODE and the scenario id
- [ ] A test account with a synthetic persona; no real health data
- [ ] All three pauses shown, and a choice made at each
- [ ] Final plan: scroll through the budget, sources and disclaimers
- [ ] One safe stop (recovery INCOMPLETE or over budget)
- [ ] Refresh shows the plan isn't saved; mention it
- [ ] Sign out; afterwards delete the test user's data
- [ ] Record the commit hash and the date in the video description
