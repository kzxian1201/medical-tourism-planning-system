# Reproduction

Run everything from the repository root, with the project `.venv`.

**Phase 1: Ground Truth v1.1** (v1.0 is read-only)

    .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/build_ground_truth_v1_1.py
    .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/validate_ground_truth_v1_1.py

**Phase 2: integrated retrieval evaluation** (offline; uses the stored MiniLM vectors)

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.rag.run_rag_integrated_eval --repeats 3

**Phases 3 and 4: planner replay** (on a read-only copy of the runtime KB) **and scenario re-run**

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.agent.replay_planner_retrieval
    FINAL_EVAL_RESULTS_DIR=<dir> .venv/Scripts/python.exe -m pytest -q ai_service/test/agentic/test_final_eval_v1_scenarios.py ai_service/test/agentic/test_final_eval_v1_security.py ai_service/test/agentic/test_ag11_clinical_boundary.py ai_service/test/agentic/test_kb_retrieval_integration.py ai_service/test/agentic/test_ground_truth_v1_1.py ai_service/test/agentic/test_tool_call_limits.py ai_service/test/agentic/test_e5a_workflow.py

**Regression**

    .venv/Scripts/python.exe scripts/ram_gated_run.py --log <log.jsonl> -- "<absolute path>/.venv/Scripts/python.exe" -m pytest -q -p no:cacheprovider
    cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs" && npx tsc --noEmit -p . && npx next lint && npx next build

**Phase 5: browser E2E**

Start the demo backend:

    PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_ENV=dev GOCARE_RUN_REPORTS=0 GOOGLE_API_KEY=demo-not-used GOCARE_FIREBASE_PROJECT_ID=<public project id> .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000

Start the frontend:

    cd frontend && npx next dev -H 127.0.0.1 -p 3000

Run each test file in its own pytest process:

    python -m pytest -q e2e/test_b3_demo_journey.py
    python -m pytest -q e2e/test_final_closure_signed_out.py

The signed-in tests also need `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` for the synthetic account.

**Runtime retrieval strategy**

`GOWELL_KB_RETRIEVAL=keyword` (the default), `bm25`, `dense` or `hybrid`. `dense` and `hybrid` need a registered encoder; the runtime has none.


**RAG evaluation cycle:** see `rag_eval/RAG_REPRODUCTION.md`.
