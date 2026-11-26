"""RAG evaluation tooling v3 (final internal execution closure, 2026-11-26).

Offline only: standard library + the existing rag_method_v2 method classes. No network, model,
database, Active KB or DATA-02 access.

- outcomes.py      PASS / FAIL / NOT_EVALUABLE / INCONCLUSIVE / BLOCKED (+ REPORT_ONLY); never upgraded
- qrels.py         pooled, blind, exactly-double-annotated qrels + adjudication + pool derivation
- dataset_b.py     independent Dataset B acceptance rules (exact 50/20/40, no overlap)
- passages.py      C2: passage-spec-1.0.0-draft chunker with a fail-closed rights filter
- manifest.py      run manifest (hashes, environment, hardware, timestamps, run id) + recompute check
- e1_passage.py    C4: passage-level E1 runner (pooled qrels scoring; R0 report-only)
- e2_harness.py    C4: E2 execution path (injected generator; fixtures only until E1 + Dataset B exist)

Origin: the R2.6 evidence-package tools (r26_validators.py), repaired per the owner's §4 list.
"""
