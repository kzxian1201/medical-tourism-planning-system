# Interview evidence summary: GoWell MY final evaluation (2026-12-01)

Each claim below states the evidence behind it and the limit on what it supports.

## Claims supported by evidence

| Claim | Evidence | Limit |
|---|---|---|
| "I built a permission-checked evaluation corpus from official open data." | 43 documents in 101 chunks. Licences come from data.gov.my (CC BY 4.0, statement read verbatim), World Bank WDI (CC BY-4.0 in the series metadata) and Wikipedia (CC BY-SA 4.0). Raw sha256 values and a deterministic builder are included. 14 candidates were excluded with written reasons, IAED among them | The official data is aggregated; there is no facility-level official data |
| "I investigated IAED and did not use it as data." | `dataset/source_investigation.md`. Data Center access is restricted to IAED analysts and partners under Data Processing Agreements; the journal is "All rights reserved"; the dashboards have no reuse licence | Methodology reference only |
| "My ground truth is traceable to text." | 41 queries. Every label carries a verbatim quote, and the checker (G1–G6) passes. Unanswerable answers are proven absent. The query hash was frozen before any run | Labels are author-written; human review is pending |
| "I compared four retrieval methods fairly." | Same corpus, labels, k = 3 and single category; no tuning; 3 identical repeats; bootstrap CIs | n = 36; reranker NOT RUN |
| "The existing keyword tool fails on natural-language questions but is competitive on keyword queries." | nl Hit@3 0.000. kw Hit@3 0.889, the same as BM25. It returned nothing on 0/5 unanswerable queries… |  …and also falsely returned nothing on one answerable keyword query (TRN-03) |
| "Hybrid retrieval scored highest, with modest certainty." | nl Hit@3 0.972 vs BM25 0.889. nDCG@3 +0.133, CI [+0.032, +0.240]. kw Hit@3 0.917 vs 0.889 | Not adopted, and not proven better for production |
| "I found failure modes, not only scores." | TRN-04: a chunking defect that every method fails. TRN-02: a lexical hard negative that would yield a wrong fare (RM2 vs RM55) | — |
| "Critical rules are enforced in code, not in prompts." | AG-04: budget review stop and currency refusal. AG-05/AG-06/SYS-04: recovery INCOMPLETE/BLOCK without the LLM verifier, input-date validation, flight/hotel re-verification. 24/24 constraint checks held | Scripted agents |
| "Human-in-the-loop cannot be bypassed by free text." | AG-08 at all 3 pauses: state, next node and agent calls are unchanged | — |
| "User choices are not silently replaced." | AG-07: change one item and the others are kept and re-verified; no fallback on invalid ids. AG-12: agent values are labelled unverified, unknown or mock | The four lifecycle labels are not runtime fields |
| "Failures fail closed." | AG-10: retry within a 3-attempt budget, a terminal error not retried, FAILED plus "(after 3 attempts)". SYS-05/06: the KB and all 5 external tools fail typed with no socket. 6/6 | Injected failures |
| "Auth and session ownership are enforced." | SYS-12/13: 401 without a valid token; another user's session is refused like an unknown session; the owner's state is unchanged | Local, synthetic keys |

## Claims that remain unverified (say so if asked)

- **Live model behaviour.** How a live model plans, refuses or verifies: NOT MEASURED.
- **Live performance and cost.** Live latency, tokens and cost: NOT MEASURED.
- **Answer quality.** Faithfulness, citation accuracy and abstention: NOT RUN.
- **Clinical questions.** Clinical questions are **not** deterministically declined (AG-11, KNOWN_GAP).
- **Persistence and scale.** Persistence across restarts, durable deployment and multi-instance operation: limitation confirmed (SYS-14).
- **Real use.** Browser behaviour and real users: NOT RUN.
- **Domain review.** Medical-domain review: none.

## One-sentence summary

> On a small open-licence Malaysian corpus, I compared the production keyword tool, BM25, a local MiniLM dense retriever and RRF hybrid. Hybrid ranked best, and the keyword tool stayed competitive only for agent-style keyword queries. I also showed, through 30 offline API-level scenarios, that GoWell MY's budget, currency, date, recovery-evidence and human-approval rules are enforced in code. I am explicit that live-model behaviour, answer quality and cost were not measured.
