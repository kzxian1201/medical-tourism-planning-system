# Limitations: final_eval_v1

## Data and ground truth

1. **Ground truth.** The 41 questions, expected answers and relevance labels were written by the AI evaluator. They pass mechanical checks G1–G6 (every label is backed by a verbatim quote; every unanswerable answer is absent from the corpus). **No human has verified them yet.** The review sheet is `dataset/ground_truth_review_sheet.csv`.
2. **Independence.** The questions are new and independent of the earlier development sets. They are **not independent of the corpus author**, because the same session built the corpus and wrote the questions.
3. **Official coverage.** Official open data is **aggregated** (state and district), and covers the **public sector only**. There is no official facility-level, private-hospital, price, availability, accessibility or patient-guidance data with a verified open licence.
4. **Community sources.** The healthcare-travel and transport text comes from **Wikipedia (CC BY-SA, PARTIAL)**. Its claims were not checked against primary sources. Some of them conflict with each other, and the evaluation keeps those conflicts on purpose.
5. **Size.** The corpus is small: 101 chunks and 36 scored queries. One chunking configuration was used, and the queries are English only.
6. **IAED.** IAED offers no reusable dataset and was used only as a governance and methodology reference.

## RAG

7. **Retrieval only.** Retrieval metrics were measured. **Answer-level metrics were NOT RUN**: faithfulness, answer correctness, citation accuracy, unsupported claims and abstention. There was no authorised LLM and no generated answers to review.
8. **Small differences.** The differences between BM25, dense and hybrid are small for n = 36. Only hybrid vs BM25 on nDCG@3 (nl queries) has a bootstrap CI that excludes 0.
9. **No reranker.** Reranking was NOT RUN, because no local cross-encoder was available.
10. **Truncation.** Dense embeddings truncate 7 chunks at 256 word pieces.
11. **Chunking failure.** One failure (TRN-04) is caused by chunking and affects all methods.

## Agent and system

12. **Scripted agents.** All agent and system scenarios use **scripted agents** (demo mode). Planner reasoning, option quality, refusals and verifier judgement by a real model are **NOT MEASURED**.
13. **Clinical questions.** There is no deterministic guard for unsupported clinical questions (AG-11, KNOWN_GAP). The `policies/` modules, including MedicalSafetyPolicy, are not wired into the runtime graph.
14. **Intent labels.** The intent-sovereignty labels (USER_SELECTED and the rest) are not runtime fields. Behavioural proxies were evaluated instead.
15. **Persistence.** Checkpoints are in memory, and the application runs as a single process. Sessions are lost on restart, and a durable checkpointer is refused at start-up (P1-N1). Multi-instance behaviour is not testable.
16. **No browser.** **No browser E2E** was run (B3 frozen). Usability was checked only as signals in the API stream; there was no user study.
17. **Latency, tokens and cost.** Latency is in-process wall clock on one laptop, without model or network time. **Live latency, token usage and cost: NOT MEASURED.**
18. **Security.** Security checks are local and offline only. There was no penetration test and no real Firebase project.
19. **Domain review.** There has been no independent medical-domain review. Recovery days in the demo scenario are invented.

## What this package does not change

No runtime product code, UI, documentation outside this folder, dependency of the project `.venv`, or Git history was changed. The only addition outside this folder is two new test modules plus one support module in `ai_service/test/agentic/`, together with a one-line index entry.
