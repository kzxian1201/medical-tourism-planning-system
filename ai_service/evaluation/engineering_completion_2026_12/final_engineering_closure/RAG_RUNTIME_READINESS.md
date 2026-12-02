# RAG runtime readiness

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Runtime probe in the application environment + OFFLINE_BENCHMARK |


Probe (project `.venv`, no encoder registered): dependencies importable {"onnxruntime": false, "tokenizers": false, "sentence_transformers": false, "torch": false, "numpy": true};
default strategy when unset: `keyword`.

| GOWELL_KB_RETRIEVAL | Tool actually executes | Note |
|---|---|---|
| keyword | keyword |  |
| bm25 | bm25 |  |
| dense | bm25 | dense requested but no dense encoder is available; bm25 used instead |
| hybrid | bm25 | hybrid requested but no dense encoder is available; bm25 used instead |

| Method | Runtime ready? | Why |
|---|---|---|
| keyword | YES | default, no dependency |
| bm25 | YES | stdlib SQLite FTS5; used by the real planner through the tool (no harness) |
| dense | **NOT RUNTIME READY** | no encoder dependency or model in the application; benchmark used precomputed vectors |
| hybrid | **NOT RUNTIME READY** | needs dense |

Nothing was installed. A precomputed-vector benchmark is not shipped as an application feature.
