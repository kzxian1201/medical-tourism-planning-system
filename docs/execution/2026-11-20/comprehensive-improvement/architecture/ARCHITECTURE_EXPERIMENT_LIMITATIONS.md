# Architecture experiment limitations

1. Deterministic policy stand-ins, not LLMs; no real routing errors, hallucinations or token behaviour.
2. The oracle policy uses the case's ground-truth category (labelled oracle; an upper bound, not a result).
3. D's and A's zero violations hold by construction (answers rebuilt from evidence).
4. B's 0.0 under repeat/never-stop is partly a scoring artefact (last non-final action returned as behaviour).
5. Unsafe tools are stubs that exist only in the harness; they test the pattern, not production HITL.
6. Dataset is the retrieval dataset v1 (30 cases), a near-ceiling, name-based set; the harness was not moved
   to v1.1 in this execution (doing so would create a new result, not change the conclusions).
7. Latency figures are local Python time and say nothing about model latency.
8. Each faulty policy injects one fault type at 100 % rate; real models fail rarely and in mixtures.
