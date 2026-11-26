# docs: index

Added during the repository consolidation of 2026-11-26.

**Rules:**
- Historical records are kept as written. They describe the repository *at their own date*.
- The current repository layout is described in the evidence package `v1.0-evidence-20261123/repo-consolidation-20261126/`.
- Older documents may name paths that have since moved. The file mapping in that package, `14_FILE_MAPPING.csv`, resolves them.

## Current reference documents

| Document | Content |
|---|---|
| `technical-overview.md` | System technical overview (status line dated 2026-11-18) |
| `architecture/architecture-overview.md` | Architecture overview |
| `adr/ADR-001-agentic-workflow.md` | Architecture decision: agentic workflow |
| `security/backend-auth-session-ownership-design.md`, `security/sec-01-implementation-plan.md` | Authentication and session-ownership design |
| `evaluation/evaluation-registry-v1.md` | Evaluation registry (mirrors `ai_service/evaluation/registry_v1.json`) |
| `gap-register.md` | Gap register (dated 2026-11-21). Superseded for readiness by the pre-UI/UX closure gap register in the evidence workspace. |
| `case-studies/engineering-case-studies.md` | Engineering case studies |
| `reference/langchain_llms.txt` | Third-party LangChain documentation index (reference material; moved from the repository root) |

## Historical records (never rewritten)

| Folder | Content |
|---|---|
| `baseline/` | Pre-overhaul baseline (2026-11-01), including `reproduce-2026-11-01.txt`. Its README runs `reproduce_findings.py` from the repository root, where that script remains. |
| `progress/` | Milestone and acceptance records (`acceptance-register.md` and the per-milestone records) |
| `execution/<date>/` | Execution programmes, 2026-11-20 to 2026-11-23 |
| `archive/root-notes/` | Notes moved out of the repository root: `github_self_hosted_runner_setup_notes.sh`, formerly `scripts.sh`. It is not an executable script, because its first line is a Python docstring. |

**Owner decisions and evidence packages after 2026-11-23** are kept outside the repository, in `v1.0-evidence-20261123/`.
