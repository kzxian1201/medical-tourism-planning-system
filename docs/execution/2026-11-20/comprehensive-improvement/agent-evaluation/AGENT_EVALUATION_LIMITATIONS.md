# Agent evaluation limitations

1. **No live model.** All executed scenarios use scripted or mocked agents. A PASS shows the workflow,
   guards and state handling behave as specified given the agent's output; it does not show a real model
   produces good plans.
2. **Evidence is existing tests.** The runner aggregates and gates; trajectory assertions live inside the
   bound tests. If a bound test is weak, the scenario inherits that weakness.
3. **Score is coarse.** (PASS + PASS_PARTIAL) / executed; it is never used in place of hard gates.
4. **Coverage gaps that matter most:** cross-user access (AE-17, blocked: no backend identity), concurrent
   duplicates (AE-16 partial), restart on PostgreSQL (AE-14 skipped here), ambiguous intent (AE-02 undefined).
5. **Dimension 6 (efficiency/cost) has no data.**
6. **Synthetic scenarios**, developer-authored; owner review pending.
7. One correction during this execution: the first runner version reported HG-INVALID-RESUME as PASS although
   AE-16 was only partial; fixed (partial ⇒ PASS_WITH_UNTESTED_SCENARIOS), covered by a test, result regenerated.
