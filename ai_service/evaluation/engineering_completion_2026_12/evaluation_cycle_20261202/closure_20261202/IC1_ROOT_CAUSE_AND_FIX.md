# IC-1: root cause and fix

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (`CHANGE_MANIFEST.json`) |
| Evidence class | Code change + DETERMINISTIC_TEST |
| Design record | `IC1_DESIGN_BEFORE_IMPLEMENTATION.md` (written before the change) |
| Pre-change snapshot | `pre_change_snapshot/` (SHA-256 listed) |


## Root cause

Ranked strategies (bm25; dense/hybrid when an encoder is registered) rank every record of a category by shared
words or similarity, so `hip replacement` returned `Knee Replacement Surgery` (shared word `replacement`), and the tool
said "Retrieved N matching knowledge entities". Nothing compared a procedure's identity with the requested one: the
tool sees only the planner's query; the catalogue stamp matches names only; intent sovereignty covered origin and
destination only. The keyword default hid this (strict AND).

## Fix (two deterministic boundaries, one rule)

| File | Change |
|---|---|
| `ai_service/src/agentic/policies/treatment_identity.py` (new) | reviewed site / procedure-kind vocabulary; `compare()` -> compatible / incompatible / undetermined |
| `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` | category `treatment`, every strategy: incompatible records removed before top-K, listed in new `rejected_incompatible`, never called a match; ranked strategies say "ranked candidate(s) ... none is a confirmed match" and give `_query_terms_found`; keyword message unchanged |
| `ai_service/src/agentic/graph/subgraphs/medical_subgraph.py` | after parsing: `requested_treatment()` = selected `medical_purpose` if it names a procedure, else the request text; `treatment_intent_filter()` removes options whose treatment or stamped catalogue treatment is incompatible; none left -> terminal stop, code `treatment_intent_mismatch`, "Nothing was substituted" |

Undetermined (unknown procedure, ambiguous wording such as "joint replacement", candidate silent on a named
dimension) is kept at both points: the rule never rejects or substitutes by guesswork; for those cases the
approval pause remains the guard (documented residual risk).

No new dependency, no state key, no planner output-schema change, production default unchanged (keyword).

## Residual risks

- Vocabulary coverage: a procedure outside the reviewed table is undetermined (kept). Extend only with review + test.
- A request naming two sites ("knee, not hip") accepts either site.
- Applies to category `treatment` and to plan options; hospital / accommodation location identity is IC-2.
- Model behaviour after the change (live) is not verified.
