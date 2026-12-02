# Reproduction

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Instructions |


All commands run from the repository root. No network; no model call.

```sh
# 1. dataset (deterministic)
.venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.build_rkb_set
# 2. capture the exact texts the tool ranks
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m   ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.run_rkb_benchmark export
# 3. embed them in the ISOLATED dense venv (never the project .venv)
"<evidence>/dense-venv/Scripts/python.exe" -I   ai_service/evaluation/engineering_completion_2026_12/evaluation_cycle_20261202/rkb/embed_texts.py   --model-dir "%USERPROFILE%/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx"   --texts .../rkb/results/rkb_texts.json --out .../rkb/results/rkb_vectors.npz
# 4. benchmark through the real tool
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m   ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.run_rkb_benchmark run
# 5. transition matrix
EVAL_CYCLE_RESULTS_DIR=.../agent/results .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider   ai_service/test/agentic/test_eval_cycle_20261202_transitions.py
# 6. full backend regression behind the RAM gate (start gate + in-run watch)
.venv/Scripts/python.exe .../regression/ram_watch_run.py --log .../regression/ram_gate.jsonl --   "<abs>/.venv/Scripts/python.exe" -m pytest -q -p no:cacheprovider --junitxml=.../regression/backend_junit.xml
# 7. reports + manifests
.venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.build_cycle_reports
```

`<evidence>` = `E:/Utar/Degree/Y3/FYP/FYP 2/final-eval-evidence-20261201` (outside the repository). Bootstrap and
permutation seeds are fixed (20261202). Latency figures vary with machine load; metric values do not.
Remove `rkb/results/transitions.jsonl` before step 5 (rows are appended).
