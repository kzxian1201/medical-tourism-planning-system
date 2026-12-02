# Known limitations (engineering completion, 2026-12-01)

| Area | Limitation | Status |
|---|---|---|
| Domain review | No clinical, accessibility, eligibility or health-data domain review of the ground truth (10 records flagged) | NOT PERFORMED |
| Human review | `owner_review` records dataset-level governance closure only; no independent human review of individual records | NOT PERFORMED |
| Data rights | Corpus licences are CC BY 4.0 / CC BY-SA 4.0 (screening, not a legal opinion). The runtime KB is synthetic demo data containing provider names whose rights were assessed earlier (KPJ prohibited, INC-01); unchanged here | UNCHANGED |
| Source verification | 11 community-edited (PARTIAL) sources; 17 GT records need primary-source verification | NOT VERIFIED |
| Retrieval default | The production default stays keyword, which on the replay still finds 0/18 records for sentence-like planner queries. Enabling bm25 is a configuration decision for the owner | OPEN DECISION |
| Hybrid at runtime | No embedding runtime and no registered encoder; `hybrid` and `dense` run as bm25, so there is no fusion (reported in the output). The hybrid figures are offline only. Real hybrid needs an encoder dependency and document-vector caching | NOT COMPLETE |
| Category list | Schema, tool description and unknown-category feedback now share one six-category list (`SUPPORTED_CATEGORIES`); `metadata` is stored but not advertised. Planner prompts name no categories (unchanged). Unknown categories, including `orthopedics`, are rejected, not mapped | RESOLVED (evidence closure) |
| BM25 noise | No stop-word list, so ranks 2–3 can be weak matches | KNOWN |
| Abstention | Ranked retrieval always returns something for unanswerable queries; abstention depends on the answer step | KNOWN |
| Conflict handling | Live answer-level conflict detection 1/3 (earlier cycle) | NOT FIXED |
| Live API evidence | The fixes have not been validated with a live model; the configured planner `gemini-3.7-flash` was never called (no official price) | NOT VERIFIED |
| Authentication | Signed-in browser journeys need a synthetic account that was not provided | BLOCKED |
| Persistence | Memory-only checkpoints and sessions; lost on restart (SYS-14) | NOT FIXED |
| Multi-worker | Single worker only (in-process session registry) | NOT FIXED |
| Statistical power | n = 36 scorable queries: BM25, dense and hybrid are not separable (Holm p 0.18–0.74); category results are anecdotal; there is no held-out set, so ablations are exploratory | KNOWN |
| Query authoring | Queries and labels were written by the AI evaluator from reading the chunks (possible lexical bias); 2 query pairs share a label set | KNOWN |
| BM25 index cost | The runtime BM25 rebuilds an FTS5 index on every lookup: 161 ms p50 and 32 MB of Python heap on the 6,632-record airport category | NOT FIXED (proposed: persistent index) |
| Retrieval trace | Opt-in only; the fingerprint is pseudonymous, not anonymous; `terms` mode is for authorised evaluation runs only | BY DESIGN |
| Conflict handling (answers) | Recorded live sample: conflict flagged in 3/9 rows; FRS-02 answered silently 3/3 | NOT FIXED |
| Production operations | No deployment, monitoring, load test, paid-tier rate-limit evidence or incident process | NOT PRODUCTION-READY |
| Query logging | Live tool queries are not logged (privacy), so the replay reconstructs them from user input. The 16/18 bm25 replay result is not evidence of live planner retrieval success | BY DESIGN / OPEN (R-D) |
