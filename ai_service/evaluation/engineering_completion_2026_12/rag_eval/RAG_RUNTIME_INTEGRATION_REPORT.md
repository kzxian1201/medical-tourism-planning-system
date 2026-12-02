# Runtime RAG integration and the dense/hybrid decision (2026-12-01)

## E1. The real runtime path (code trace)

```
user request
 → node_input_guard (AG-11 clinical gate; a clinical determination stops here with no model call)
 → medical_dept → node_medical_planner → create_medical_agent(config)
     model: get_model("planner")
     middleware: ToolCallLimitMiddleware(run_limit=6, exit_behavior="error")
     structured output: ProviderStrategy(MedicalPlanningOutput)
 → model tool call: medical_knowledge_base(category: str, query: str)   ← the MODEL writes both arguments
     schema: category ∈ SUPPORTED_CATEGORIES (stated in the text; not enforced as an enum)
 → _lookup:
     DB missing → FAILED
     read DISTINCT categories; normalize_category(requested): exact, or plural 's', or hotel/hotels
     unknown → PARTIAL, "Unknown category …", lists the supported categories present
     SELECT rows WHERE category = resolved
     strategy (config.kb_retrieval, default keyword):
       keyword        strict AND of case-folded whitespace terms (after the H-2 alias) → rank → top 3
       bm25           kb_retrieval.rank → FTS5 index built per call from the category's rows → top 3
       dense / hybrid no encoder → BM25, with retrieval_note
     0 results → PARTIAL "No matching … Do not invent …"
 → opt-in trace (GOWELL_KB_TRACE)
 → ToolMessage: JSON with results, provenance, verification status, conflict warnings
 → planner structured output → stamp_catalogue_match (KB ids for clinic/treatment names) → workflow state
```

**Query text and categories at runtime.**
- Both are chosen by the planner model; no deterministic code rewrites them, apart from normalisation (case folding, whitespace split, H-2 alias, category normalisation).
- The user's text reaches the tool only through what the model chooses to write.

## E2. Query provenance

**Historical runtime queries cannot be established.**
- The live log `log/12_01_2026_18_40_30.log` records only `[Medical KB] category='…'` per lookup. The query strings were never logged.
- The 18 live lookups are therefore known by **category only**: hospitals 12, treatments 4, orthopedics 2, in L01 #1, L01 #2 and L07.
- The earlier BM25 replay (16/18 with results) used queries **reconstructed** from user input. It is **not evidence that live planner retrieval succeeds**, and no report presents it as observed.

**Added: privacy-safe, opt-in tracing** (`GOWELL_KB_TRACE`, off by default):

| Mode | Records |
|---|---|
| `off` (default) | nothing |
| `fingerprint` | requested and normalised category, unknown-category flag, configured and effective strategy, fallback note, number of normalised query terms, a 16-hex-character SHA-256 fingerprint of the terms, status, number of results, total matches, result ids, latency |
| `terms` | as `fingerprint`, plus the **normalised** query terms; for authorised evaluation runs only |

- Raw user input is never recorded.
- The fingerprint is pseudonymous, not anonymous: a short query can be guessed by hashing candidate queries.
- Records go to the `gowell.kb_trace` logger and to in-process sinks (`kb_retrieval.add_trace_sink`).

**Implementation:**
- `kb_retrieval.py` (`emit_trace`, `trace_mode_from*`, sinks).
- `medical_knowledge_base_tool.py`: the retrieval body is now `_lookup`, wrapped by the tool for timing and tracing. Its behaviour is unchanged.
- `config.py`: `AppConfig.kb_trace`.

## E3. Deterministic integration tests on the actual path

`ai_service/test/agentic/test_planner_retrieval_runtime_path.py` (16 tests, all pass):
- **Real:** the main graph, the medical subgraph, `create_medical_agent` (with its real tool-call limit and structured-output parsing), the real tool, a fixture SQLite KB, the catalogue match, the AG-11 gate and the trace.
- **Scripted:** only the planner model (`GenericFakeChatModel`), which also records the messages it receives.

| # | Case | Verified |
|---|---|---|
| RT-01 | supported category (`hospitals` → `hospital`) | evidence id reaches the planner's ToolMessage; plan catalogue-matched to the KB id; graph pauses before travel |
| RT-02 | unknown category, then correction | `orthopedics` is rejected with the 6-category list; the follow-up `treatment` lookup returns the record |
| RT-03 | empty KB | PARTIAL, 0 results, not "unknown"; no plan invented |
| RT-04 | category mismatch | bm25 returns only records of the requested category |
| RT-05 | query without a category | the schema rejects it; the tool body never runs; error ToolMessage |
| RT-06 ×4 | strategy selection | keyword → keyword; bm25 → bm25; dense / hybrid → **bm25 with a note** |
| RT-07 | retrieval failure (corrupt DB) | FAILED, no plan invented |
| RT-08 | tool-call limit | exactly 6 lookups executed; `tool_limit` code; 1 attempt, not retried; no plan |
| RT-09 | conflicting evidence | `_ATTENTION_CONFLICT` reaches the planner |
| RT-10 | unanswerable clinical question | no model call and no lookup (AG-11) |
| RT-11 | privacy | the trace holds no raw input; term count and fingerprint are present |
| RT-12, 13 | trace modes | off by default; unknown values mean off; fingerprint mode omits terms |

These tests prove the integration and the deterministic behaviour. **They do not prove live LLM behaviour**: whether a real model chooses good categories and queries is unmeasured.

## F. Genuine dense and hybrid at runtime: NOT IMPLEMENTED (infeasible within the constraints)

**Findings:**
- The project environment has no embedding runtime: `onnxruntime`, `tokenizers`, `sentence_transformers`, `chromadb` and `torch` are all absent.
- The MiniLM ONNX model exists only in a local cache, and it was run only in a separate, isolated environment.
- A genuine runtime implementation therefore requires **adding dependencies** to the application environment (at least onnxruntime and tokenizers), which is outside this task's constraints.
- The runtime is **unchanged**:
  - `dense` and `hybrid` execute as BM25 and say so (`retrieval_strategy`, `retrieval_note`, the trace).
  - The default stays `keyword`, and the production configuration is unchanged.
- The offline dense and hybrid figures are labelled offline everywhere.

**Implementation specification** (for an owner decision):
1. **Dependencies:** pin `onnxruntime` and `tokenizers` versions; ship or download the model with a recorded SHA-256 (the ONNX model is `4f148ba8…`); licence Apache-2.0.
2. **Encoder:** the same preprocessing as `final_eval_v1/rag/dense_embed.py` (tokeniser, max length 256, attention-masked mean pooling, L2 normalisation). The same model and normalisation must be used for documents and queries, and `reencode_max_abs_diff` should be ≈ 0 against the stored vectors as a parity test.
3. **Document vectors:**
   - Precompute them per KB build and store them keyed by `entity_id` plus a content hash, together with model id, dimension and preprocessing version.
   - The current `kb_retrieval.rank` encodes every candidate on each call. That must be replaced by a lookup, because the airport category alone has 6,632 records.
4. **Validation:**
   - An empty index, missing vectors for some records, or a dimension or model-id mismatch → fall back to BM25 with a note, never a partial dense ranking.
   - Unit tests for each fallback and a parity test against the offline vectors.
5. **Fusion:** RRF k = 60, input depth 10. The exploratory ablation shows k is insensitive; depth 20 adds one query and was not adopted.
6. **Evaluation before enabling:** a held-out query set (see `RAG_STATISTICAL_ANALYSIS.md`) and a live, authorised run with `GOWELL_KB_TRACE=fingerprint`.

## Runtime verdicts

| Item | Status |
|---|---|
| Keyword runtime | **PASS WITH LIMITATIONS.** Verified on the benchmark corpus and the integration path; fails on sentence-like queries |
| BM25 runtime | **PASS WITH LIMITATIONS.** Verified and genuine; rebuilds its index per call (161 ms p50 on the 6,632-record airport category) |
| Dense runtime | **NOT EVALUATED / not implemented.** Falls back to BM25 |
| Hybrid runtime | **NOT EVALUATED / not implemented.** Falls back to BM25 |
| Actual planner query provenance | **BLOCKED.** No live run is authorised; tracing now exists to capture it |
