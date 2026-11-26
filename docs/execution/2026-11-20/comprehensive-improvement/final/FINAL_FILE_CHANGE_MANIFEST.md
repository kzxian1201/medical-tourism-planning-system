# Final file change manifest

Initial: 0 staged, 61 modified, 160 untracked (HEAD `045948d`). Final: 0 staged, 61 modified, 205 untracked.
The 61 modified tracked files are unchanged by this execution (`find -newermt` lists only the files below; package
files sha `e2e564ee…` / `f71ba0ac…` and KB sha `0784932f…` / `0acc8ef5…` identical before and after).
No file was deleted except two of this execution's own outputs, regenerated before any document used them
(the first v1.1 dataset, missing 6 difficulty labels; the first agent-evaluation result, with the
partial-gate bug). No commit, stage, push, reset or clean.

| File (new, untracked) | Class |
|---|---|
| `ai_service/evaluation/rag_v1_1/build_dataset_v1_1.py` | evaluation tooling |
| `ai_service/evaluation/rag_v1_1/run_rag_eval_v1_1.py` | evaluation tooling |
| `ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json` | evaluation dataset (`16f47027…`) |
| `ai_service/evaluation/rag_v1_1/results/rag_v1_1_2026-11-20_active-db-repo-code.json` | result |
| `ai_service/evaluation/rag_v1_1/results/rag_v1_1_2026-11-20_staged-db-repo-code.json` | result |
| `ai_service/evaluation/agent_eval/agent_scenarios_v1.json` | evaluation dataset (`5239bc6b…`) |
| `ai_service/evaluation/agent_eval/run_agent_eval.py` | evaluation tooling |
| `ai_service/evaluation/agent_eval/results/agent_eval_2026-11-20_offline.json` | result |
| `ai_service/test/agentic/test_rag_eval_v1_1_metrics.py` | test of evaluation tooling (6) |
| `ai_service/test/agentic/test_agent_eval_runner.py` | test of evaluation tooling (6) |
| `docs/execution/2026-11-20/comprehensive-improvement/**` (39 Markdown files incl. this one) | documentation |

Production source, frontend, configuration, Firebase, dependencies, databases, migrations, skills: **not modified**.
Outside the repository: none written (temporary KB copies in the session scratchpad were removed).
