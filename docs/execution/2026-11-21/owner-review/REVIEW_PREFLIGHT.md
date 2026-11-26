# Review preflight (OD-A approved, OD-B review)

Executed 2026-11-20 22:14 local; folder dated 2026-11-21 as instructed. Read-only.

| Check | Result |
|---|---|
| Branch / HEAD | `overhaul/2026-11` / `045948d` |
| Git | 0 staged, 61 modified, 209 untracked |
| Files changed since the previous execution | none |
| Free memory / disk | **1.62 GB** RAM (below 2 GB: static review only, no test suites run) / 180 GB free on E: |
| Processes | backend `127.0.0.1:8000` (PID 24100) left running; nothing stopped or started |
| Output folder | did not exist; created empty |

## Inputs (sha256 prefix, unchanged since they were produced)
| Artifact | Path | sha256 |
|---|---|---|
| RAG dataset v1.1 (49 cases) | `ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json` | `16f47027d048aaa8…` |
| RAG runner v1.1 | `ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py` | `559dc043864af5a1…` |
| RAG result, active KB | `…/rag_v1_1/results/rag_v1_1_2026-11-20_active-db-repo-code.json` | `64340a0d3b9e41f7…` |
| RAG result, staged KB | `…/rag_v1_1/results/rag_v1_1_2026-11-20_staged-db-repo-code.json` | `1a8abe17064d7aec…` |
| Metric definitions | `docs/execution/2026-11-20/comprehensive-improvement/rag/RAG_METRIC_DEFINITIONS.md` | — |
| Agent scenarios (19) | `ai_service/evaluation/agent_eval/agent_scenarios_v1.json` | `5239bc6b8a05b107…` |
| Agent runner | `ai_service/evaluation/agent_eval/run_agent_eval.py` | `655a666fb94be8f2…` |
| Agent result | `ai_service/evaluation/agent_eval/results/agent_eval_2026-11-20_offline.json` | `b2fe143d977e66f0…` |
| Active KB | `ai_service/src/db/medical_knowledge.db` | `0784932f63534f09…` |
| Staged KB | `kb-staging/deterministic-20261118/medical_knowledge.deterministic.db` | `0acc8ef5f80833c7…` |

## Method
- Corpus facts were read from a temporary copy of the staged KB, opened read-only (`mode=ro`) and deleted afterwards.
- For each RAG case I compared the label with: the record's existence; an independent all-query-words match over name + data + id; the stored provenance (source URL, `last_updated`); and the stored result rows of both runs.
- For each agent scenario I read the bound tests' source (docstring, assertions, helpers) and the stored outcomes.
- Independently reproduced in this review: P@3, R@3 and the evidence-pair counts, recomputed from the stored rows.
- Everything else is **inspected**, not re-executed.
