# docs: index

This index was added during the repository consolidation of 2026-11-26, updated for **Portfolio v1.0 (2026-11-28)**, and extended on 2026-11-30 with the product, charter and evaluation-plan documents.

**Rules:**
- Historical records are kept as written. They describe the repository *at their own date*. Some carry a short status note at the top that points to the current document.
- Older documents may name paths that have since moved. The file mapping `14_FILE_MAPPING.csv`, in the evidence package `v1.0-evidence-20261123/repo-consolidation-20261126/`, resolves them. That package is kept outside the repository.

## Latest status (5 December 2026)

The current engineering status and evidence are in the main [`README.md`](../README.md) and in [`ai_service/evaluation/unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md`](../ai_service/evaluation/unified_evaluation_2026_12_05/UNIFIED_EVALUATION_REPORT.md). The December evidence packages are indexed in [`ai_service/evaluation/README.md`](../ai_service/evaluation/README.md). The documents below date from 2026-11-28 to 2026-12-01; where they differ from the main README, the README is current.

## Start here (current, Portfolio v1.0)

| Document | Content |
|---|---|
| [`project/project-charter.md`](project/project-charter.md) | Project charter: purpose, users, objectives, boundaries, constraints, scope and priorities, methodology, evolution (2026-11-30) |
| [`product/product-positioning.md`](product/product-positioning.md) | Product definition, user journey, AI vs code responsibilities, general-AI comparison, operating profiles, data governance (2026-11-30) |
| [`evaluation/evaluation-plan-v1.md`](evaluation/evaluation-plan-v1.md) | Evidence layers, synthetic scenario categories, the proposed comparative evaluation (2026-11-30) |
| [`assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md`](assessment/FINAL_PROJECT_CLOSURE_EVALUATION.md) | **Final project closure evaluation (2026-12-01): Decision A, scope closed**; readiness per level |
| [`assessment/EXECUTIVE_SUMMARY.md`](assessment/EXECUTIVE_SUMMARY.md) | Final summary and readiness decisions (2026-11-28) |
| [`technical-overview.md`](technical-overview.md) | Technical overview |
| [`architecture/architecture-overview.md`](architecture/architecture-overview.md) | Architecture and component status |
| [`assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md`](assessment/01_ARCHITECTURE_AND_BUSINESS_RULE_TRACEABILITY.md) | Requirement → code → test traceability |
| [`assessment/TEST_RESULT_INDEX.md`](assessment/TEST_RESULT_INDEX.md) | Index of every test and evaluation result, by mode |
| [`assessment/09_GAP_REGISTER_AND_READINESS.md`](assessment/09_GAP_REGISTER_AND_READINESS.md) | Current gap register and readiness per stage |
| [`assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md`](assessment/ORIGINAL_FYP_ACHIEVEMENT_AND_EVOLUTION.md) | From the original final-year project to v1.0 |
| [`adr/ADR-001-agentic-workflow.md`](adr/ADR-001-agentic-workflow.md) | Architecture decision: a code-orchestrated agentic workflow |
| [`case-studies/engineering-case-studies.md`](case-studies/engineering-case-studies.md) | Engineering case studies (mid-November; see the note at its top) |

The assessment folder (`assessment/00` to `10`) is the validation of record of 2026-11-28. It covers offline regression, real-HTTP and E2E readiness, agent evaluation, retrieval evaluation, security and persistence, performance, product acceptance and Git closure.

**Updates after the run of record:** later CI baseline changes are recorded as dated addenda (`02` §8, `09` §5). The original results are not rewritten.

## Reference and design records

| Document | Content |
|---|---|
| `evaluation/evaluation-registry-v1.md` | Evaluation registry, 17–18 Nov. It mirrors `ai_service/evaluation/registry_v1.json` and has a status note at its top. |
| `gap-register.md` | Gap register, 21 Nov. Superseded by `assessment/09` for readiness. |
| `security/backend-auth-session-ownership-design.md`, `security/sec-01-implementation-plan.md` | Authentication design and plan, 17–18 Nov, since implemented |
| `reference/langchain_llms.txt` | Third-party LangChain documentation index (reference material, moved from the repository root) |

## Historical records (never rewritten)

| Folder | Content |
|---|---|
| `baseline/` | Pre-overhaul baseline (2026-11-01), including `reproduce-2026-11-01.txt`. Its README runs `reproduce_findings.py` from the repository root, where that script remains. |
| `progress/` | Milestone and acceptance records: `acceptance-register.md` and the per-milestone records |
| `execution/<date>/` | Execution programmes, 2026-11-20 to 2026-11-23; the 6 December UI/UX polish record (`2026-12-06/uiux-final-polish/`); the 7 December portfolio closure reports (`2026-12-07/portfolio-closure/`) |
| `archive/root-notes/` | Notes moved out of the repository root: `github_self_hosted_runner_setup_notes.sh`, formerly `scripts.sh`. It is not an executable script, because its first line is a Python docstring. |

Owner decisions and evidence packages from 2026-11-23 to 2026-11-30 are kept outside the repository, in `v1.0-evidence-20261123/`. December 2026 evidence packages are in the repository, under `ai_service/evaluation/`.
