# DATA-02 readiness assessment (status: **GATED**; nothing activated, nothing written)

Re-verified 20 Nov: active KB `0784932f…` unchanged; staged `0acc8ef5…` unchanged; the two proposals exist only
in `kb-staging/proposals-20261120/` and the scratch clone.

| Gate | State | Evidence |
|---|---|---|
| G1 Staged rebuild identity and fidelity | met | 33 records, 373 fields, 0 mismatches (`DATA02_ACTIVATION_READINESS_ASSESSMENT.md` §3) |
| G2 Retrieval unchanged | met | 58/58 id lists identical (18 Nov); RAG v1.1 today: identical recall on both KBs |
| G3 Evidence conformance | met on staged | RAG v1.1 evidence_coverage 27/27, date_status_match 27/27 (active: 16/27, 1/27) |
| G4 E-2 cost compatibility | **open**: repo code fails staged cost cases (3/7; unit_match 0/4) | needs E-2 v2 proposal (`e2-seed-minmax-v2-calculate_budget_tool.patch`) |
| G5 GAP-KB-1 test amendment | **open** | `gap-kb1-test-amendment.patch` (touches an accepted test) |
| G6 Full suite in the main repo after G4+G5 | **open** | scratch result 1,814 passed / 15 skipped (20 Nov) is not main-repo evidence |
| G7 Owner activation decision | **open** | D-04 GATED |
| G8 Rollback copy | met | `backup/gowellmy-preserve-20261118-1358/ignored-data/medical_knowledge.db` |

`cost_unit` compatibility (read from temp copies): staged treatments carry `per procedure` (cardiac, plastic),
`per knee`, `per cycle`, `per package`, all inside the E-2 v2 allow-list; no unit conversion is performed.
Active KB rhinoplasty has no `cost_unit`. Owner question (not inferred): a bilateral request against
`per knee` would need an explicit quantity; today no quantity logic exists and none should be inferred.
