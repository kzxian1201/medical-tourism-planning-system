# Reproducing the RAG evaluation

Run everything from the repository root with the project `.venv`. Check that free RAM is at least 3 GB first; `run_performance.py` refuses to start below that. No command calls a model or the network.

**1. Ground-truth integrity and audit** (read-only)

    .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/validate_ground_truth_v1_1.py
    .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/rag_eval/audit_ground_truth.py

**2. Rigorous benchmark** (about 1 minute). It writes:
- `rag_eval/results/rag-rigorous-<ts>.json`
- `rag_eval/results/benchmark_config.json`
- `rag_eval/results/per_query_results.csv`

```
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.rag_eval.run_benchmark
```

**3. Answerability** (the clinical gate, the empty-retrieval signal and the re-scoring of the recorded live outputs)

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.rag_eval.run_answerability

**4. Retrieval latency and memory**

    PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.rag_eval.run_performance

**5. Runtime-path integration tests and the related suites**

    .venv/Scripts/python.exe -m pytest -q ai_service/test/agentic/test_planner_retrieval_runtime_path.py ai_service/test/agentic/test_kb_retrieval_integration.py ai_service/test/agentic/test_ground_truth_v1_1.py

**6. Full backend regression** (RAM-gated)

    .venv/Scripts/python.exe scripts/ram_gated_run.py --log <log.jsonl> -- "<absolute path>/.venv/Scripts/python.exe" -m pytest -q -p no:cacheprovider

**7. Evidence manifests**

    .venv/Scripts/python.exe -I ai_service/evaluation/engineering_completion_2026_12/build_evidence.py

**Determinism**
- Rankings are deterministic (ties are broken by id).
- The bootstrap and permutation tests use seed 20261201.
- Re-running steps 2–4 gives identical metrics. Latency values vary with the machine.
- Dense vectors come from the stored file `final_eval_v1/rag/embeddings/minilm_l6_v2.npz` (sha `9b94d1f3…`). Recomputing them needs the isolated environment described in `final_eval_v1/rag/requirements-dense.txt`, using `dense_embed.py`.

**Optional runtime settings** (no production change was made)
- `GOWELL_KB_RETRIEVAL`: `keyword` (default), `bm25`, `dense` or `hybrid`. `dense` and `hybrid` run as `bm25` until an encoder exists.
- `GOWELL_KB_TRACE`: `off` (default), `fingerprint` or `terms`.
