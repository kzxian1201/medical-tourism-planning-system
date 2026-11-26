# Owner review decisions requested

OD-A (adopt the RAG v1.1 definitions) is recorded as **APPROVED**. This review confirms the definitions and headline figures (M-1). It also found three reporting defects: M-2, M-3 and M-4.

None of the items below has been acted on.

| # | Decision | Evidence | Options | Recommendation |
|---|---|---|---|---|
| RD-1 | Evidence metrics: exclude duplicate cases and use the unit "case-record pairs" (M-2, M-3, ER-9) | RAG review §1 | approve runner/report fix / keep with a note | approve fix (v1.2 runner, new result files) |
| RD-2 | `unit_match` denominator = cases where a seed range was observed (M-4, ER-10) | RAG review §1 | approve / keep with a note | approve |
| RD-3 | Cost expectations per KB, or label active cost results as conformance (M-5; R-C02, R-C03) | active data has no unit / no USD field | per-KB expected values / conformance label | conformance label (no invented values for the active KB) |
| RD-4 | R-Q03: do cardiothoracic surgeons count as relevant for "cardiology"? | doc_kl_01, doc_pen_02 data | yes (add both) / no (keep) | owner domain call; keep until decided |
| RD-5 | V11-KB-20: should "Medical Centre" trigger clarification? | source-file label | confirm / change to answer-any | confirm |
| RD-6 | 10 difficulty-annotation corrections | RAG review §3 | approve / reject | approve (breakdown only) |
| RD-7 | Append-only errata ER-9 to ER-11 | RAG review §4 | approve / reject | approve |
| RD-8 | AE-05: split into 05a (0 model calls) and 05b (currency mismatch: stop after medical planning) | `test_currency_mismatch…` asserts `medical.calls == 1` | approve / reject | approve |
| RD-9 | AE-19: correct `expected_resume_behavior`; bind R3 TU1a/TU1b; rename N4 later | N4 body vs name | approve / reject | approve |
| RD-10 | AE-02: define the product behaviour for ambiguous intent | no intent stage | clarify / refuse / medical default | clarify (no default) |
| RD-11 | AE-17 / HG-CROSS-SESSION: report as KNOWN_FAIL; optionally add an expected-fail test demonstrating the gap | `main.py:718` | approve / keep UNTESTED | approve the status; the test is optional |
| RD-12 | AE-06 / AE-07: add verifier allow-list coverage and a graph-level "not in KB" test | review | approve / defer | approve after the demo |
| RD-13 | AE-14: re-run on a disposable PostgreSQL | 18 Nov record only | authorise / accept prior evidence | authorise when memory allows |
| RD-14 | AE-16: per-session lock (OD-E) + concurrency test | review | approve / defer | approve |
