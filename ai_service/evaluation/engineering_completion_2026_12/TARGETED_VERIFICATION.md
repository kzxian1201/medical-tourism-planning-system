# Targeted verification before live validation (2026-12-01)

**Scope:** three audits, as requested.

**Constraints observed:**
- No model or API calls.
- No change to the default retrieval strategy or to production configuration.
- No commit, push or deployment.
- The full regression suite was not repeated: the only code that changed is evaluation code and its tests.

## 1. SVC-05 evidence-role audit: DEFECT FOUND, CORRECTED

### Verified facts

- All 17 v1.0 labels were inspected (`final_eval_v1/dataset/chunks.jsonl`).
- **`DGM-BEDS-META#c1`** contains the publisher's catalogue description, "Number of public sector hospital beds at national, state, and district level…". The source is `slices/datagovmy_metadata.json:4`.
  - It states the scope ("public sector").
  - It does **not** literally say "private hospitals are not included".
- **The 16 state and territory chunks** (`DGM-BEDS-{JOHOR…WPPUTRAJAY}#c1`) each end with the same sentence: "The dataset covers public sector hospitals only; private hospitals are not included."
  - It is byte-identical in all 16 and scoped to the whole dataset, not to the state.
  - It is **not publisher text**. The corpus builder writes it as a template in its state loop (`final_eval_v1/dataset/build_dataset.py:310`).
  - The publisher metadata contains no "private" wording at all.
- **Conclusion: a mixture.**
  - The 16 state chunks are interchangeable *with each other*.
  - They are builder-authored restatements of the publisher's scope, not independent evidence equivalent to it.
  - The earlier v1.1 role ALTERNATIVE_OR_EQUIVALENT overstated them, by inferring equivalence from shared wording that the builder itself wrote.

### Correction (v1.1 classification only)

| | Before | After |
|---|---|---|
| `DGM-BEDS-META#c1` | CORE_EVIDENCE | CORE_EVIDENCE |
| 16 state chunks | ALTERNATIVE_OR_EQUIVALENT_EVIDENCE | **SUPPORTING_EVIDENCE**: same group, never counted |
| v1.0 labels and standard Recall@K | 17 labels | **unchanged**: 17 labels, identical standard metrics |
| Role totals | 42 CORE / 16 ALT / 0 SUP | 42 CORE / 0 ALT / 16 SUP |
| v1.1 sha256 | `6a62e62d…6a2d` | **`e87b557223cbd67e4efe5b6f96906804877843cc2f44f6e4e5403da90672fd0b`** |
| v1.0 sha256 | `f51ccc35…c488` | `f51ccc35…c488` (unchanged) |

**Latent bug fixed while doing this.** The evaluator's grouped scoring counted every group member, including SUPPORTING ones, which contradicts the declared `grouped_metric_rule`. It had no effect before, because no group had SUPPORTING members. Now there is one reference implementation, `grouped_coverage` in `gt_v1_1/validate_ground_truth_v1_1.py`, which the evaluator calls.

**Effect on grouped metrics** (natural-language queries; `rag/results/rag-integrated-20261201T143732Z.json`):

| Method | GroupedR@3 (before → after) | GroupedR@5 | AllCore@3 |
|---|---|---|---|
| bm25 | 0.847 → **0.819** | 0.903 → **0.875** | 0.806 → **0.778** |
| dense | 0.921 → 0.921 | 0.949 → 0.949 | 0.889 → 0.889 |
| hybrid | 0.944 → **0.917** | 0.958 → 0.958 | 0.917 → **0.889** |

- Standard metrics are unchanged.
- P1 parity with the historical rankings, P2 tool path and P3 grounding all still PASS.
- The superseded result file `rag-integrated-20261201T140757Z.json` is kept, not overwritten.

**Tests.** `test_ground_truth_v1_1.py` now has 20 tests. Together with the 27 tests in `test_kb_retrieval_integration.py`, that is 47 passed. The new tests check:
- the SVC-05 roles;
- that the template sentence comes from the builder, not the publisher;
- that SUPPORTING members never count.

## 2. Planner category failure audit

### Verified facts

Source: the original log `log/12_01_2026_18_40_30.log`.

- **The live log contains 18 executed lookups in three planner runs, 6 each.** Each run ended when the model requested a 7th call (`ToolCallLimitExceededError … 7/6 calls`). Earlier wording of "7 KB calls per run" means 7 *requested*, 6 *executed*.

  | Run (live result) | Log lines | Categories, in order |
  |---|---|---|
  | L01 #1 | 17–32 | hospitals, hospitals, hospitals, treatments, hospitals, hospitals |
  | L01 #2 | 78–93 | orthopedics, hospitals, hospitals, orthopedics, hospitals, hospitals |
  | L07 #1 | 155–170 | treatments, hospitals, hospitals, hospitals, treatments, treatments |

- **Totals:** hospitals 12, treatments 4, orthopedics 2. The conflicting "13 / 3" figure was a transcription error in a draft of `FINAL_ENGINEERING_REPORT.md`. It was corrected there before this audit, and 12 / 4 / 2 is confirmed against the raw log.
- **The two lookups that still fail in the replay are #7 and #10.** Both are `orthopedics` in L01 #2.
  - Under the fix they are rejected as an *unknown category*: no records are searched, and the call returns PARTIAL.
- **Replay defect found and fixed.** The replay had used L01's request text for all 18 lookups, but lookups 13–18 belong to **L07** ("I need a knee replacement in Kuala Lumpur.", without the wheelchair sentence).
  - `agent/replay_planner_retrieval.py` now assigns each lookup to its run, using the tool-limit boundaries in the log and the runs with 7 model calls.
  - It fails if the two counts disagree.
  - Re-run result (`agent/results/planner-replay-20261201T143606Z.json`): before 0/18, keyword default 0/18, bm25 16/18. The totals are unchanged and the attribution is now correct.
  - The superseded result `planner-replay-20261201T141006Z.json` is kept.

### Feedback the planner receives

**Before the fix**, `orthopedics` returned the generic "No matching knowledge entities found for: …". That reads the same as an ordinary miss, and the model repeated `orthopedics` a second time (lookup #10).

**After the fix**, the exact ToolMessage content, captured from a real `create_agent` loop on a copy of the knowledge base:

> `{"status":"partial","results":[],"message":"Unknown category 'orthopedics': no records were searched. Use one of: accommodation, airport, doctor, hospital, metadata, treatment, visa. Put specialties, places and needs in the query instead.", … "available_categories":[…]}`

### What the planner sees about categories

| Where | Before | Now |
|---|---|---|
| Tool argument schema `category` (`medical_knowledge_base_tool.py:19-21`) | "Medical knowledge category to search." | lists hospital, treatment, doctor, accommodation, visa, airport, and says specialties, places and needs go in the query |
| Tool description (docstring, `:206-232`) | no category list | unchanged: no list |
| Planner prompts (`prompt/medical_planning_prompt.txt`, the three agents' operational text) | no category guidance | unchanged: none |
| Runtime unknown-category message (`:270-272`) | n/a | lists the categories actually in the database, **including `metadata`** |

**Inconsistency found.** The schema lists six categories, while the runtime message lists seven (it adds `metadata`, an internal record type holding medical hubs and currency). This was **not changed**; it is recommendation R-A below.

### Unresolved questions

- **What did the live queries actually say?** They were not logged, so the replay reconstructs them from the request text. It is not known whether the real queries were sentence-like (keyword then matches nothing) or short (keyword could match).
- **Would the live model correct `orthopedics` → `treatment` after the new message?** Not verified; that needs a live call.

## 3. Runtime retrieval capability audit

### Verified facts (code trace)

| Setting | Runtime path | Dense embeddings? | Effective at runtime |
|---|---|---|---|
| `keyword` (default) | `medical_knowledge_base_tool.py:350-356`: unchanged strict-AND match and the H-2 ranking | none | keyword |
| `bm25` | `:344-361` → `kb_retrieval.rank` → `bm25_rank` (in-memory FTS5 per call) | none | bm25 |
| `dense` | `kb_retrieval.rank:121-126`: no encoder registered, so it returns BM25 with `retrieval_note` | **not generated and not loaded** | **bm25** |
| `hybrid` | same lines: no encoder, so BM25 | **not generated and not loaded** | **bm25** (no fusion happens) |

- `kb_retrieval._ENCODER` starts as `None` (`kb_retrieval.py:100`).
- Nothing in `ai_service/src` or `ai_service/main.py` calls `register_dense_encoder`. The only callers are the evaluation script and the tests.
- No embedding runtime is installed in the project environment: `onnxruntime`, `sentence_transformers`, `chromadb`, `tokenizers` and `torch` are all absent.
- The tool reports the downgrade in its output (`retrieval_strategy: "bm25"`, `retrieval_note`), and a unit test checks this.
- **The earlier "P2 tool path = hybrid" result** was obtained by *injecting* a lookup encoder that serves the stored offline MiniLM vectors. It shows the fusion code path is correct when an encoder exists. It does **not** show that the runtime performs dense retrieval.

### Corrected statement

**Hybrid runtime integration is NOT COMPLETE.**
- At runtime, only `keyword` and `bm25` execute.
- The `dense` and `hybrid` numbers in this package (for example hybrid R@3 0.922) are **offline benchmark results**, produced with precomputed vectors.
- `FINAL_ENGINEERING_REPORT.md`, `EXECUTIVE_SUMMARY.md`, `KNOWN_LIMITATIONS.md` and `summary.json` were updated to say this.

## Files changed by this verification

- `gt_v1_1/build_ground_truth_v1_1.py`: SVC-05 roles and rationale (the `GROUPS["SVC-05"]` and `DEFERRED_NOTES["SVC-05"]` entries).
- `gt_v1_1/ground_truth_v1_1.json`: regenerated.
- `gt_v1_1/validation_report_v1_1.json`: regenerated.
- `gt_v1_1/change_log_v1_1.json`: entry C8 added.
- `gt_v1_1/validate_ground_truth_v1_1.py`: new `grouped_coverage`; the checks are unchanged.
- `gt_v1_1/__init__.py`: new, so the evaluator can import the reference scorer.
- `rag/run_rag_integrated_eval.py`: uses `grouped_coverage`.
- `agent/replay_planner_retrieval.py`: per-run query attribution.
- `ai_service/test/agentic/test_ground_truth_v1_1.py`: SVC-05 tests (+2).
- New results: `rag/results/rag-integrated-20261201T143732Z.json`, `agent/results/planner-replay-20261201T143606Z.json`.
- Reports and manifests: this file, `FINAL_ENGINEERING_REPORT.md`, `EXECUTIVE_SUMMARY.md`, `KNOWN_LIMITATIONS.md`, `gt_v1_1/GROUND_TRUTH_V1_1_REPORT.md`, `summary.json`, `SHA256_MANIFEST.json`.
- **No runtime source file changed in this verification.**

## Recommendations requiring owner approval (not implemented)

| # | Recommendation | Why |
|---|---|---|
| R-A | Leave `metadata` out of the categories advertised in the unknown-category message (a one-line filter at `medical_knowledge_base_tool.py:261`), so it matches the schema. Alternatively, derive both from one constant | Demonstrated inconsistency; it could invite lookups of an internal record type |
| R-B | Do **not** add `orthopedics` → `treatment` or other specialty aliases. Keep the explicit rejection with the valid list | Specialty-to-category mapping is speculative; the corrective message is deterministic |
| R-C | Before any live validation, decide whether live uses `GOWELL_KB_RETRIEVAL=bm25` | The keyword default finds 0/18 on the replay; whether that matches live depends on the unlogged real queries |
| R-D | Log a privacy-safe query fingerprint (term count and normalised terms, no free text) in the next authorised live run | Settles the open question about the real live queries |
| R-E | Treat "real hybrid at runtime" as a separate decision: it needs an embedding dependency, a vetted model and caching of document vectors (the current `rank` would encode every candidate record on each call, which matters for the 6,632 airport records) | Not available today; must not be presented as done |


## Addendum: evidence consistency closure (2026-12-01, later the same day)

The owner asked for category consistency, so R-A was implemented as follows.

- **One constant.** `SUPPORTED_CATEGORIES = ("hospital", "treatment", "doctor", "accommodation", "visa", "airport")` in `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` builds the argument-schema description.
- **Feedback uses the same list.** The unknown-category message and `available_categories` list the supported categories this knowledge base holds, in schema order. `metadata` is stored but is no longer advertised; it is still accepted if requested, so behaviour does not change for existing callers.
- **The tool description (docstring) states the same six.** A test checks the schema and the description against the constant.
- **Unknown categories are still rejected.** No `orthopedics` → `treatment` mapping was added.
- **Planner prompts are unchanged.** They name no categories, so nothing contradicts the list. Adding instructions to the prompts would be an untested model-behaviour change before live validation.
- **New feedback text** (captured from a real `create_agent` loop on a copy of the knowledge base): `"Unknown category 'orthopedics': no records were searched. Use one of: hospital, treatment, doctor, accommodation, visa, airport. Put specialties, places and needs in the query instead."` The text quoted in §2 above is the pre-closure version.
- **Tests and runs.** `test_kb_retrieval_integration.py` is now 30 tests (+3). The targeted selection gave 815 passed and 1 skipped. Because a runtime file changed, the full backend suite was re-run (RAM-gated): **3,048 passed, 0 failed, 16 skipped**.
- **Replay caveat (unchanged).** The 16/18 bm25 replay uses queries reconstructed from user input. It is not evidence that live planner retrieval succeeds.
