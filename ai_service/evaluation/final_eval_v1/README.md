# final_eval_v1: GoWell MY final evaluation evidence package (2026-12-01)

This folder is evaluation-only. Nothing in it is imported by the runtime. Start with [final/final_evaluation_report.md](final/final_evaluation_report.md).

| Folder | Contents |
|---|---|
| `dataset/` | Corpus builder, slices, documents, chunks, sources, exclusions, IAED investigation, ground truth and its checker |
| `rag/` | Dense encoder (isolated venv), four-method benchmark runner, embeddings, `results/`, comparison report |
| `agent_system/` | Agent and system reports, `results/` (scenario JSON + JUnit). The scenario code lives in `ai_service/test/agentic/test_final_eval_v1_*.py` |
| `manifest/` | Execution manifest, evaluation protocol |
| `final/` | Final report, limitations, interview evidence summary |
| `summarize.py` → `summary.json`, `tables.md` | Every reported number, regenerated from the result files |

## Reproduce (from the repository root, Windows Git Bash)

```sh
P=.venv/Scripts/python.exe
# Dataset (render needs only repository files)
$P -I ai_service/evaluation/final_eval_v1/dataset/build_dataset.py render
$P -I ai_service/evaluation/final_eval_v1/dataset/verify_ground_truth.py
# Dense vectors (isolated venv; model from the local all-MiniLM-L6-v2 ONNX cache)
py -3.11 -m venv "$EV/dense-venv" && "$EV/dense-venv/Scripts/python.exe" -m pip install -r ai_service/evaluation/final_eval_v1/rag/requirements-dense.txt
"$EV/dense-venv/Scripts/python.exe" -I ai_service/evaluation/final_eval_v1/rag/dense_embed.py --model-dir "$USERPROFILE/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx"
# RAG benchmark
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= $P -m ai_service.evaluation.final_eval_v1.rag.run_rag_benchmark --repeats 3
# Agent + system scenarios (writes JSON only because FINAL_EVAL_RESULTS_DIR is set)
PYTHON_DOTENV_DISABLED=1 FINAL_EVAL_RESULTS_DIR=ai_service/evaluation/final_eval_v1/agent_system/results \
  $P -m pytest ai_service/test/agentic/test_final_eval_v1_scenarios.py ai_service/test/agentic/test_final_eval_v1_security.py -q \
  --junitxml=ai_service/evaluation/final_eval_v1/agent_system/results/junit_final_eval_v1.xml
# Tables
$P -I ai_service/evaluation/final_eval_v1/summarize.py
```

`$EV` is the external evidence folder: `E:/Utar/Degree/Y3/FYP/FYP 2/final-eval-evidence-20261201`. It holds the raw downloads, the IAED policy PDF, the dense venv and the full-suite logs. The `slice` step (`build_dataset.py slice --raw "$EV/raw"`) needs those raw files. `render` and everything after it does not.
