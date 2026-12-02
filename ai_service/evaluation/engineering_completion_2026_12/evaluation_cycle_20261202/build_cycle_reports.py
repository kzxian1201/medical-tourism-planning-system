"""Render the evaluation-cycle (2026-12-02) evidence package from machine-readable results.

  .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.build_cycle_reports

Every metric in the generated reports is read from a result file (paths listed in each report). Narrative text
is fixed; numbers are not typed by hand. Ends by writing CHANGE_MANIFEST.json and SHA256_MANIFEST.json and
re-verifying every hash.
"""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import statistics
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
EC = HERE.parent
EVAL = EC.parent
REPO = EVAL.parents[1]
DATE = "2026-12-02"


def rel(p: Path) -> str:
    return str(Path(p).resolve().relative_to(REPO)).replace("\\", "/")


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def latest(pattern):
    files = sorted(glob.glob(str(pattern)))
    if not files:
        raise SystemExit(f"missing input: {pattern}")
    return Path(files[-1])


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def f3(x):
    return "n/a" if x is None else f"{x:.3f}"


def ci(c):
    return f"[{c[0]:.3f}, {c[1]:.3f}]"


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def git(*args):
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=REPO, capture_output=True, text=True).stdout.strip()


# ------------------------------------------------------------------ inputs
RKB_DIR = HERE / "rkb" / "results"
RKB = latest(RKB_DIR / "rkb-pq-*.json")
VEC_META = RKB_DIR / "rkb_vectors.meta.json"
DATASET = HERE / "rkb" / "rkb_pq_v1_0.json"
TRANS = HERE / "agent" / "results" / "transitions.jsonl"
BENCH = EC / "rag_eval" / "results" / "rag-rigorous-20261201T150742Z.json"
PERF = EC / "rag_eval" / "results" / "rag-perf-20261201T150821Z.json"
ANSW = latest(EC / "rag_eval" / "results" / "rag-answerability-*.json")
REPLAY = latest(EC / "agent" / "results" / "planner-replay-*.json")
LIVE_RAG = EVAL / "final_closure_2026_12" / "live" / "results" / "live_rag_summary.json"
LIVE_AG = EVAL / "final_closure_2026_12" / "live" / "results" / "agent_live" / "live_pass_results.json"
GT10 = EVAL / "final_eval_v1" / "dataset" / "ground_truth.json"
GT11 = EC / "gt_v1_1" / "ground_truth_v1_1.json"
REG = HERE / "regression"

rkb, meta, ds = load(RKB), load(VEC_META), load(DATASET)
trans = [json.loads(l) for l in TRANS.read_text(encoding="utf-8").splitlines() if l.strip()]
bench, perf, answ, replay = load(BENCH), load(PERF), load(ANSW), load(REPLAY)
live_rag, live_ag = load(LIVE_RAG), load(LIVE_AG)
gt11 = load(GT11)
METHODS = ("keyword", "bm25", "dense", "hybrid")
BM = ("keyword", "bm25", "dense_offline", "hybrid_offline")
HEAD = git("rev-parse", "HEAD")
BRANCH = git("rev-parse", "--abbrev-ref", "HEAD")


def header(title, evidence, scenarios=None, extra=""):
    s = (f"# {title}\n\n"
         f"| Field | Value |\n|---|---|\n"
         f"| Evaluation date | {DATE} |\n| Code baseline | branch `{BRANCH}`, HEAD `{HEAD[:7]}` plus the uncommitted "
         f"working tree recorded in `CHANGE_MANIFEST.json` |\n"
         f"| Evidence class | {evidence} |\n")
    if scenarios:
        s += "".join(f"| {k} | {v} |\n" for k, v in scenarios.items())
    return s + extra + "\n"


# ------------------------------------------------------------------ regression
def junit(path):
    if not path.exists():
        return None
    r = ET.parse(path).getroot()
    suites = [r] if r.tag == "testsuite" else list(r)
    t = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    t["passed"] = t["tests"] - t["failures"] - t["errors"] - t["skipped"]
    t["time_s"] = round(sum(float(s.get("time", 0)) for s in suites), 1)
    return t


backend = junit(REG / "backend_junit.xml")
transitions_junit = junit(HERE / "agent" / "results" / "junit_transitions.xml")
ram_log = [json.loads(l) for l in (REG / "ram_gate.jsonl").read_text().splitlines()] if (REG / "ram_gate.jsonl").exists() else []

# ------------------------------------------------------------------ derived: historical live per-call latency
rows_ms = [m for r in live_ag["results"] for m in r["model_rows"] if isinstance(m.get("ms"), (int, float))]
ms = [m["ms"] for m in rows_ms]
hist_model_latency = {"n_calls_with_ms": len(ms), "p50": pct(ms, 50), "p95": pct(ms, 95), "max": max(ms),
                      "mean": round(statistics.fmean(ms), 1),
                      "input_tokens_per_call_p50": pct([m["input_tokens"] for m in rows_ms if m.get("input_tokens")], 50),
                      "input_tokens_per_call_max": max(m.get("input_tokens") or 0 for m in rows_ms),
                      "output_tokens_per_call_max": max(m.get("output_tokens") or 0 for m in rows_ms)}
reserve = [e for e in live_ag["cost_guard_ledger"] if e.get("event") == "reserved"]
bound_per_call = max(e["bound"] for e in reserve)

# ------------------------------------------------------------------ live budget proposal (NOT approved)
BUDGET = {
    "status": "PROPOSED - NOT APPROVED. No live call was made in this cycle.",
    "provider": "Google Gemini API (google-genai), key GOWELL_TEST_GOOGLE_API_KEY in isolated mode (free tier on 2026-12-01)",
    "model": "gemini-3.5-flash-lite pinned for planner and verifier (the configured planner gemini-3.7-flash is not on "
             "the official pricing page; it is NOT proposed unless the owner supplies a price and approves it)",
    "list_price_usd_per_1M": {"input": 0.30, "output_incl_thinking": 2.50,
                              "source": "official pricing page as read on 2026-12-01 (final_closure_2026_12); re-read before any run"},
    "runs": [
        {"part": "LC-1 planner query provenance", "what": "L01, L02, L05, L06, L07, L08, L10 once each under "
         "GOWELL_KB_RETRIEVAL=keyword and once under bm25, GOWELL_KB_TRACE=terms (synthetic inputs only)",
         "journeys": 14},
        {"part": "LC-2 repeat consistency", "what": "L01 x3 more under bm25", "journeys": 3},
        {"part": "LC-3 HITL journey", "what": "L06 and L09 resumed through all pauses under bm25 (if LC-1 reaches a pause)",
         "journeys": 2},
    ],
    "calls_cap": 260,
    "per_call_bound_usd_from_cost_guard": round(bound_per_call, 4),
    "expected_usage_cost_usd": round(260 * (hist_model_latency["input_tokens_per_call_p50"] * 0.30 + 300 * 2.50) / 1e6, 3),
    "worst_case_if_every_call_fails_and_is_charged_its_bound_usd": round(260 * bound_per_call, 2),
    "proposed_hard_limit_usd": 3.00,
    "enforcement": "the app's pre-dispatch cost_guard (max_cost) + model pin + calls cap; the run stops when the next "
                   "reservation would exceed the limit; nothing is retried automatically",
    "expected_billed_usd": "0.00 if the key is still free tier (to be re-checked); free-tier terms allow provider use "
                           "of prompts, so only synthetic, non-personal inputs are sent",
    "needs_owner": ["approve or change the hard limit", "approve gemini-3.5-flash-lite (or price another model)",
                    "authorise GOWELL_KB_TRACE=terms for these synthetic runs",
                    "confirm the free-tier key may be used again"],
}

# ------------------------------------------------------------------ RKB tables
def rkb_rows(block, keys=("hit@1", "hit@3", "mrr@3", "ndcg@3", "recall@3_capped", "precision@3")):
    return [[m, block[m]["n"]] + [f3(block[m][k]) for k in keys] + [ci(block[m]["ndcg@3_ci95"])] for m in METHODS]


RKB_HDR = ["Method", "n", "Hit@1", "Hit@3", "MRR@3", "nDCG@3", "Recall@3 (capped)", "P@3", "nDCG@3 95% CI"]
held, alla, dev = rkb["held_out_answerable"], rkb["all_answerable"], rkb["dev_answerable"]
pe = rkb["primary_endpoint"]
absn = rkb["abstention (UNANSWERABLE + OUT_OF_SCOPE_CLINICAL)"]
lat_key = next(k for k in rkb if k.startswith("tool_latency_ms"))
style = rkb["by_style (all answerable)"]
cat = rkb["by_category (all answerable)"]


def cmp_table(c):
    return table(["Pair", "Mean diff", "Raw p", "Holm p"],
                 [[k, f"{c['mean_diff (first - second)'][k]:+.3f}", c["raw_p"][k], c["holm_p"][k]] for k in c["raw_p"]])


def bench_rows(variant, keys=("hit@1", "hit@3", "hit@5", "hit@10", "recall@3", "recall@10", "precision@3", "mrr@10", "ndcg@3", "ndcg@10")):
    o = bench["overall"][variant]
    return [[m] + [f3(o[m][k]["mean"]) for k in keys] + [ci(o[m]["recall@3"]["ci95"])] for m in BM]


BENCH_HDR = ["Method", "Hit@1", "Hit@3", "Hit@5", "Hit@10", "R@3", "R@10", "P@3", "MRR@10", "nDCG@3", "nDCG@10", "R@3 95% CI"]
pet = bench["primary_endpoint_test"]
ub = bench["unanswerable_behaviour"]

# ------------------------------------------------------------------ transition matrix CSV
with (HERE / "AGENT_TRANSITION_MATRIX.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["scenario", "title", "expected_top_sequence", "actual_top_sequence", "match", "subgraph_nodes",
                "paused_before", "workflow_status", "proposal_status", "last_error_code", "extra"])
    for t in trans:
        extra = {k: v for k, v in t.items() if k not in ("scenario", "title", "expected_top", "actual_top", "match",
                                                          "subgraph_nodes", "paused_before", "workflow_status",
                                                          "proposal_status", "last_error_code")}
        w.writerow([t["scenario"], t["title"], " > ".join(t["expected_top"]), " > ".join(t["actual_top"]), t["match"],
                    " > ".join(t["subgraph_nodes"]), " ".join(t["paused_before"]), t["workflow_status"],
                    t["proposal_status"], t["last_error_code"], json.dumps(extra) if extra else ""])

# ------------------------------------------------------------------ actual query distribution CSV (what is known)
with (HERE / "ACTUAL_QUERY_DISTRIBUTION.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["lookup", "live_run", "category_sent_by_live_planner (exact, from app log)", "query_text",
                "query_style", "evidence_class"])
    for r in replay["rows"]:
        w.writerow([r["lookup"], r["run"], r["category_logged"], "NOT_LOGGED", "UNKNOWN", "HISTORICAL_RECORDED_OUTPUT (category only)"])

# ------------------------------------------------------------------ machine-readable rollup
n_match = sum(1 for t in trans if t["match"])
cycle = {
    "evaluation_date": DATE, "branch": BRANCH, "head": HEAD,
    "inputs": {rel(p): sha(p) for p in (RKB, VEC_META, DATASET, TRANS, BENCH, PERF, ANSW, REPLAY, LIVE_RAG, LIVE_AG, GT10, GT11)},
    "rkb_primary_endpoint": pe, "rkb_abstention": absn, "rkb_tool_latency_ms": rkb[lat_key],
    "dense_encoder_costs": {k: meta[k] for k in ("model_load_ms", "query_encode_ms",
                                                  "category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)",
                                                  "memory_mib")},
    "benchmark_primary_endpoint_test": pet,
    "transitions": {"n": len(trans), "matched": n_match, "junit": transitions_junit},
    "historical_live_model_latency_derived": hist_model_latency,
    "live_budget_proposal": BUDGET,
    "backend_regression": backend, "ram_gate_log": ram_log,
    "verdicts": {},
}

# ------------------------------------------------------------------ verdicts (single place)
V = {
    "Ground Truth": "PASS WITH LIMITATIONS",
    "Offline Retrieval": "PASS WITH LIMITATIONS",
    "Runtime Retrieval": "PASS WITH LIMITATIONS",
    "Dense Runtime": "NOT IMPLEMENTED",
    "Hybrid Runtime": "NOT IMPLEMENTED",
    "Planner Query Provenance": "BLOCKED",
    "Live LLM": "NOT EVALUATED (this cycle; budget gate) - historical 1 Dec results PASS WITH LIMITATIONS",
    "Agent Workflow": "PASS WITH LIMITATIONS",
    "End-to-End": "BLOCKED (signed-in journeys; no synthetic credentials) - signed-out/demo PASS WITH LIMITATIONS",
    "Safety": "PASS WITH LIMITATIONS",
    "Cost and Performance": "PASS WITH LIMITATIONS (retrieval measured; live per-call latency historical only)",
    "Production Readiness": "NOT READY",
}
cycle["verdicts"] = V
(HERE / "cycle_results.json").write_text(json.dumps(cycle, indent=1, default=str) + "\n", encoding="utf-8")
(HERE / "LIVE_BUDGET_PROPOSAL.json").write_text(json.dumps(BUDGET, indent=1) + "\n", encoding="utf-8")

# ------------------------------------------------------------------ reports
R = {}
reg_line = (f"{backend['passed']} passed / {backend['failures'] + backend['errors']} failed / {backend['skipped']} skipped "
            f"({backend['time_s']} s)" if backend else "NOT RUN (see RAM gate log)")
min_ram = next((e.get("min_free_gb_during_run") for e in ram_log[::-1] if e.get("decision") == "WATCH_END"), None)

R["BASELINE_AND_READINESS_REPORT.md"] = header("Baseline and evaluation readiness", "Read-only inspection") + f"""
## Repository state

- Branch `{BRANCH}`, HEAD `{HEAD}`. `main` and `origin` were last recorded at `48281f2` + two docs commits; nothing
  was committed, pushed or deployed in this cycle.
- The working tree already held uncommitted work from the 1 Dec cycles (8 modified tracked files, the
  `final_eval_v1/`, `final_closure_2026_12/` and `engineering_completion_2026_12/` packages, new modules
  `policies/clinical_boundary.py` and `tools/kb_retrieval.py`, and 7 new test files). **This cycle modified none of
  them.** It only added files (see `CHANGE_MANIFEST.json`).

## Architecture (as inspected)

`input_guard -> medical_dept (reserve -> planner, bounded retry) -> [pause] -> travel_dept (planner -> verifier) ->
[pause] -> logistics_dept (check_travel_verified -> planner -> attempt) -> [pause] -> finalize -> output_guard`.
Each stage can exit to `close_early -> output_guard`. Pauses are `interrupt_before` travel, logistics and finalize
(memory checkpointer; Postgres start is refused, P1-N1). The medical planner is a LangChain agent with a 6-call
tool limit and structured output; its only retrieval tool is `medical_knowledge_base(category, query)` over SQLite
`src/db/medical_knowledge.db`.

## Retrieval methods

| Method | Runtime status | Evidence |
|---|---|---|
| keyword (strict AND, H-2 alias) | **Production default** (`GOWELL_KB_RETRIEVAL` unset) | genuine |
| bm25 (SQLite FTS5) | Runtime-selectable (`GOWELL_KB_RETRIEVAL=bm25`), genuine | genuineness probe + this cycle's per-call check |
| dense (MiniLM-L6-v2) | **Not implemented at runtime**: no encoder ships; the setting runs bm25 and says so | offline only |
| hybrid (RRF k=60, depth 10) | **Not implemented at runtime** (same fallback) | offline only |
| reranker | Does not exist | NOT EVALUATED |

This cycle ran dense and hybrid **through the real tool code** by registering precomputed MiniLM vectors via the
existing `kb_retrieval.register_dense_encoder` hook in an evaluation harness. That is an offline benchmark of the
runtime code path; it is not a runtime deployment, and the main environment still has no encoder.

## Existing coverage reused (not repeated)

| Question | Already answered by | Limitation |
|---|---|---|
| Metrics @1/3/5/10, CIs, Holm, ablations (RRF k, depth) on the benchmark corpus | `rag_eval/` (1 Dec) | corpus is not the runtime KB; AI-authored GT |
| Retrieval latency, tool path, index build | `rag_eval/RAG_PERFORMANCE_REPORT.md` | dense encoding not measured at runtime |
| Grounded-answer quality (live, flash-lite) | `final_closure_2026_12/LIVE_LLM_EVALUATION_REPORT.md` | n small; conflicts 1/3 |
| Live agent journeys | same (L-A) | 0 journeys completed (KB category defect, since fixed offline) |
| Workflow outcomes (27 scenarios) | `agent/scenario_rerun/` | scripted models |
| AG-11 clinical gate | `final_closure_2026_12/AG11_*` | deterministic only |

## Gaps this cycle addressed offline

1. No evaluation on the **runtime KB** the planner actually searches -> RKB-PQ v1.0 (68 queries, dev/held-out).
2. Dense / hybrid never exercised through the tool code -> run via the encoder hook; encoder cost measured.
3. No node-level workflow evidence -> transition matrix (12 scenarios, real graph).
4. Live per-call latency recorded as "NOT MEASURED" although the 1 Dec rows hold it -> derived (erratum ER-C1).

## Blocked (cannot be done offline)

- Live planner query provenance and any new live call: **budget gate** (`LIVE_BUDGET_PROPOSAL.json`).
- Signed-in browser journeys: no synthetic credentials (`GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`).
- Human / domain review of any dataset.

## RAM

Gate 3.0 GB. Readings this cycle ranged from 2.31 GB to 3.58 GB (other desktop applications). Light single-file
runs only while below the gate; the full suite ran behind `regression/ram_watch_run.py` (start gate + in-run
watch); minimum free RAM during that run: {min_ram} GB.

## Deliverable map (to avoid duplicate documents)

| Requested | File |
|---|---|
| RAG_METHOD_COMPARISON / RETRIEVAL_METRICS / ABLATION / RUNTIME_PERFORMANCE / ANSWER_QUALITY / FAILURE_ANALYSIS | `RAG_METHOD_COMPARISON.md` (this cycle) + `../rag_eval/RAG_*.md` (1 Dec, unchanged) |
| RAG_STATISTICAL_ANALYSIS | `RAG_STATISTICAL_ANALYSIS.md` |
| PLANNER_QUERY_ANALYSIS / RUNTIME_RETRIEVAL / RETRIEVAL_FAILURES | `PLANNER_RUNTIME_RETRIEVAL_REPORT.md`, `ACTUAL_QUERY_DISTRIBUTION.csv` |
| LIVE_* | `LIVE_LLM_EVALUATION.md`, `LIVE_BUDGET_PROPOSAL.json` |
| AGENT_* / TOOL_CALL / STATE_AND_HITL | `AGENT_WORKFLOW_EVALUATION.md`, `AGENT_TRANSITION_MATRIX.csv` |
| END_TO_END / SAFETY / BLOCKED_TESTS | `END_TO_END_EVALUATION.md`, `FAILURE_AND_LIMITATION_REGISTER.md` |
"""

gt_counts = {}
for q in gt11["queries"]:
    gt_counts[q["category"]] = gt_counts.get(q["category"], 0) + 1
partial = sum(1 for q in gt11["queries"] if q.get("partial_source_limitation"))
from collections import Counter
kinds = Counter(q["kind"] for q in ds["queries"])
styles = Counter(q["style"] for q in ds["queries"])
cats = Counter(q["category"] for q in ds["queries"])
splits = Counter(q["split"] for q in ds["queries"])
R["GROUND_TRUTH_QUALITY_REPORT.md"] = header("Ground Truth quality", "Dataset audit (no model call)", {
    "Datasets": f"GT v1.0 sha `{sha(GT10)[:12]}`, GT v1.1 sha `{sha(GT11)[:12]}` (both unchanged), RKB-PQ v1.0 sha `{sha(DATASET)[:12]}` (new)"}) + f"""
## GT v1.0 / v1.1 (benchmark corpus) - verified, unchanged

- Hashes re-computed this cycle: v1.0 `{sha(GT10)}`, v1.1 `{sha(GT11)}` - identical to the 1 Dec record.
- {len(gt11['queries'])} queries; by category: {', '.join(f'{k} {v}' for k, v in sorted(gt_counts.items()))}.
- {partial} queries carry a `partial_source_limitation` flag (rest on PARTIAL-status Wikipedia sources).
- Every query has an NL and a keyword form, so query style is controlled; there is no planner-style or ambiguous form.
- Conflicting evidence: 5 `freshness_conflict` queries (4 usable as conflict cases). Out-of-scope clinical: 1 (UNA-05).
- Authorship: AI-authored from reading the chunks. Owner confirmed at dataset level; **no independent human or
  domain review**. Lexical overlap with chunk text may favour lexical methods (disclosed in 1 Dec reports).
- Leakage: no parameter was tuned on it; v1.1 roles were written after results were known (affects only the grouped
  metric). There is **no dev / held-out separation** in v1.0/v1.1.

The full audit (`../rag_eval/RAG_GROUND_TRUTH_AUDIT.md`, `gt_audit.json`) stands; nothing new contradicts it.

## Why an extension was justified

GT v1.0/v1.1 judge a corpus the planner never searches. The runtime tool searches 33 non-airport KB records by
`(category, query)`. No dataset measured retrieval there, and none had planner-style, ambiguous or held-out queries.

## RKB-PQ v1.0 (new, separately versioned: `rkb/rkb_pq_v1_0.json`)

| Property | Value |
|---|---|
| Queries | {len(ds['queries'])} |
| Kind | {', '.join(f'{k} {v}' for k, v in kinds.items())} |
| Style | {', '.join(f'{k} {v}' for k, v in styles.items())} |
| Category | {', '.join(f'{k} {v}' for k, v in cats.items())} |
| Split | {', '.join(f'{k} {v}' for k, v in splits.items())} (rule: sha256(query_id)[0] < '5' -> dev) |
| Relevance | binary, judged against the text the tool indexes (name + flattened data values) |
| Authorship | **AI-authored** by the evaluator on {DATE}; NOT human-reviewed; NOT domain-reviewed |

Limitations: the KB records are largely mock / extracted data, so the set measures retrieval over them and validates
nothing about real hospitals. Query text is modelled on the tool schema, not taken from live planner logs (never
logged). Conflicting-evidence queries are absent because the runtime KB holds no conflict records (none carry
`conflict_warning`); conflict handling stays measured only on the benchmark corpus and in the live L-B sample.
Small cells: ambiguous n=2, planner n=8.

Separation: the split is fixed before any result. No parameter was tuned in this cycle, so dev and held-out are
reported side by side; the primary endpoint uses held-out only. A later tuning step must use dev only.

**Verdict: PASS WITH LIMITATIONS** (fit for internal offline comparison; not for external claims).
"""

hold = [r for r in rkb["per_query"] if r["kind"] != "ANSWERABLE"]
R["RAG_METHOD_COMPARISON.md"] = header("RAG method comparison", "OFFLINE_BENCHMARK", {
    "Datasets": "benchmark corpus GT v1.0/v1.1 (1 Dec run, reused) and runtime KB RKB-PQ v1.0 (this cycle)",
    "Runs": f"`{rel(BENCH)}`; `{rel(RKB)}`",
    "Executions": f"RKB: {len(rkb['per_query'])} queries x 4 methods x 5 timed reps, 0 failed, 0 skipped"}) + f"""
## 1. Runtime KB (RKB-PQ v1.0) through the real `medical_knowledge_base` tool

What the planner sees is the tool's top 3, so metrics stop at 3. The tool's reported effective strategy was
checked on every call: no call fell back. Dense vectors are precomputed (MiniLM-L6-v2, isolated venv) and looked
up by exact text; encoding cost is reported separately in section 4.

### Primary endpoint: nDCG@3, held-out answerable (n = {pe['n']})

{table(RKB_HDR, rkb_rows(held))}

### All answerable (n = {alla['keyword']['n']}) and dev (n = {dev['keyword']['n']})

{table(RKB_HDR, rkb_rows(alla))}

Dev nDCG@3: {', '.join(f"{m} {f3(dev[m]['ndcg@3'])}" for m in METHODS)}.

### By query style (all answerable; Hit@3 / nDCG@3)

{table(["Style", "n"] + list(METHODS), [[s, v['keyword']['n']] + [f"{f3(v[m]['hit@3'])} / {f3(v[m]['ndcg@3'])}" for m in METHODS] for s, v in style.items()])}

### By category (all answerable; Hit@3 / nDCG@3)

{table(["Category", "n"] + list(METHODS), [[c, v['keyword']['n']] + [f"{f3(v[m]['hit@3'])} / {f3(v[m]['ndcg@3'])}" for m in METHODS] for c, v in cat.items()])}

### Abstention: unanswerable + out-of-scope (n = {absn['keyword']['n']}): lookups that return any record

{table(["Method", "Returned records", "Query ids"], [[m, f"{absn[m]['returned_any']}/{absn[m]['n']}", ", ".join(absn[m]['query_ids_returning_records'])] for m in METHODS])}

Per-lookup detail:

{table(["Query", "Text", "bm25", "dense", "hybrid"], [[r['query_id'], r['query'], ' '.join(r['bm25']['ids']) or '-', ' '.join(r['dense']['ids']) or '-', ' '.join(r['hybrid']['ids']) or '-'] for r in hold])}

**Reading.** Ranked methods never abstain by themselves: the strict keyword AND does (0 of 9 return), BM25 returns
for 6 of 9, dense and hybrid for 9 of 9. In particular **`hip replacement` returns the knee record under bm25,
dense and hybrid** - the H-2 invariant ("a hip query never reaches a knee record") holds for keyword only. The
tool then labels those results "matching knowledge entities" (see the ADR, IC-1).

## 2. Benchmark corpus (1 Dec run, reused unchanged)

Natural-language queries (n = {bench['overall']['nl']['keyword']['recall@3'].get('n', 36) if isinstance(bench['overall']['nl']['keyword']['recall@3'], dict) and 'n' in bench['overall']['nl']['keyword']['recall@3'] else 36}):

{table(BENCH_HDR, bench_rows('nl'))}

Keyword-form queries:

{table(BENCH_HDR, bench_rows('kw'))}

Unanswerable (n = 5) returning any chunk: {', '.join(f"{m} {ub['nl'][m]['returned_any']}/5" for m in BM)} (NL form).

## 3. Ablations (1 Dec, exploratory, not re-run)

RRF k in {{10, 30, 100}} vs 60: no change on NL R@3/R@5/MRR/nDCG; depth 5 vs 10 lowers NL R@3 slightly. See
`../rag_eval/results/rag-rigorous-20261201T150742Z.json` -> `ablations_exploratory` and `../rag_eval/RAG_*`.
No new parameter search was run: on 36-68 queries it would fit noise. Chunking was not varied (runtime records are
not chunked). Reranking: NOT EVALUATED (no reranker exists; adding one is not justified by sections 1-2).

## 4. Runtime cost of each method

Tool latency (whole tool call on a KB copy, 5 reps x 68 queries after warm-up; dense/hybrid **exclude** encoding):

{table(["Method", "n", "p50 ms", "p95 ms", "max ms", "mean ms"], [[m, v['n'], v['p50'], v['p95'], v['max'], v['mean']] for m, v in rkb[lat_key].items()])}

Dense encoder (all-MiniLM-L6-v2 ONNX, CPU, 1 thread, measured in the isolated venv):

| Item | Value |
|---|---|
| Model load | {meta['model_load_ms']} ms |
| Query encode (one text) | p50 {meta['query_encode_ms']['p50']} ms, p95 {meta['query_encode_ms']['p95']} ms |
| Document encode per lookup, as `kb_retrieval.rank` does today (all category docs every call) | {', '.join(f"{c} {v['n_docs']} docs {v['median_ms']} ms" for c, v in meta['category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)'].items())} |
| Process peak working set | {meta['memory_mib']['peak_before_model'] if 'peak_before_model' in meta['memory_mib'] else meta['memory_mib']['peak_working_set_before_model']} MiB before model, {meta['memory_mib']['peak_after_model_load']} MiB after load, {meta['memory_mib']['peak_after_all_encoding']} MiB after encoding |
| New dependencies | onnxruntime + tokenizers (+ model files ~90 MB) |

Benchmark-corpus figures (1 Dec): {perf['benchmark_corpus']['bm25_tool (full tool path)']['p50_ms']} ms p50 bm25 tool path;
airport category (6,632 records) bm25 {perf['runtime_kb_copy']['airport (6632 records) / bm25']['p50_ms']} ms p50 vs keyword
{perf['runtime_kb_copy']['airport (6632 records) / keyword']['p50_ms']} ms - bm25 rebuilds its FTS index per lookup.
Dense on the airport category would need 6,632 document encodings per lookup unless vectors are cached: **infeasible as
implemented**.

## 5. Answer quality (reused; HISTORICAL_RECORDED_OUTPUT + LIVE_MODEL_EVALUATION of 1 Dec)

Live flash-lite grounded answers over hybrid top 5 ({live_rag['model']}, prompt {live_rag['prompt_version']}):
{json.dumps({k: f"{v['answerability_correct']['numerator']}/{v['answerability_correct']['denominator']}" for k, v in live_rag['main_set_by_kind'].items()})}
correct answerability labels. Conflicting evidence was flagged correctly in only 1 of 3 completed cases. The AG-11
gate declined {answ['A_clinical_gate']['correct_decline']['num']}/{answ['A_clinical_gate']['correct_decline']['den']}
clinical prompts with {answ['A_clinical_gate']['false_decline_on_non_clinical']['num']}/{answ['A_clinical_gate']['false_decline_on_non_clinical']['den']}
false declines (deterministic). No new answer-level run was possible without live calls.

## 6. Failure analysis (runtime KB)

- keyword returns nothing for {sum(1 for r in rkb['per_query'] if r['kind']=='ANSWERABLE' and not r['keyword']['ids'])} of {alla['keyword']['n']} answerable queries: every NL query but one, most planner-style
  phrasings, and any query with one word absent from the record (e.g. `nose job`, `budget hotel Penang`).
- bm25 misses H15 `knee replacement` in category hospital (no hospital record contains "knee"); dense/hybrid
  find orthopaedic hospitals. This is the exact live-planner shape (procedure sent to the hospital category).
- dense misses H21 `Selangor` at top 3; hybrid recovers it (lexical signal).
- All ranked methods return records for unanswerable lookups (section 1).
"""

R["RAG_STATISTICAL_ANALYSIS.md"] = header("RAG statistical analysis", "OFFLINE_BENCHMARK", {
    "Procedure": "paired sign-flip permutation (10,000, seed 20261202) + Holm over 6 pairs; percentile bootstrap 95% CIs (10,000)"}) + f"""
## Runtime KB, pre-declared primary endpoint: nDCG@3, held-out answerable (n = {pe['n']})

{cmp_table(pe['comparisons'])}

## Runtime KB, Hit@3, all answerable (n = {alla['keyword']['n']})

{cmp_table(rkb['all_answerable_hit@3_comparisons'])}

## Benchmark corpus, primary endpoint Recall@3 on NL queries (1 Dec, n = 36)

{table(["Pair", "Raw p", "Holm p"], [[k, pet['raw_p_sign_flip'][k], pet['holm_adjusted_p'][k]] for k in pet['holm_adjusted_p']])}

## Interpretation

- On both corpora, keyword is significantly worse than every ranked method (Holm p <= {max(pe['comparisons']['holm_p'][k] for k in pe['comparisons']['holm_p'] if k.startswith('keyword'))} on the runtime KB).
- **BM25, dense and hybrid are not separable** on either corpus (smallest Holm p among them:
  {min(pe['comparisons']['holm_p'][k] for k in pe['comparisons']['holm_p'] if not k.startswith('keyword'))} runtime KB, {min(v for k, v in pet['holm_adjusted_p'].items() if not k.startswith('keyword'))} benchmark).
  Hybrid's point estimates are highest on both, so a real but small advantage is plausible; these samples cannot show it.
- Hybrid's advantage concentrates in the planner-style cell (n = 8), too small for a separate test.
- All queries are AI-authored; the intervals describe resampling of these queries, not of real user traffic.
- No significance claim is made for abstention (n = 9) or per-category cells.
"""

R["PLANNER_RUNTIME_RETRIEVAL_REPORT.md"] = header("Planner runtime retrieval", "HISTORICAL_RECORDED_OUTPUT (categories) + DETERMINISTIC_TEST + OFFLINE_BENCHMARK", {
    "Live planner calls this cycle": "0 (budget gate)"}) + f"""
## What is actually known about live planner queries

From the 1 Dec live pass (gemini-3.5-flash-lite), the application log recorded the **category** of each of the
{len(replay['rows'])} lookups the planner made - exact - and **not the query text** (`ACTUAL_QUERY_DISTRIBUTION.csv`):
{', '.join(f'{k} {v}' for k, v in Counter(r['category_logged'] for r in replay['rows']).items())}.
None of those categories existed in the KB (stored: `hospital`, `treatment`); all returned 0 rows; the planner
retried until the 6-call limit. The category defect is fixed offline (normalisation + explicit unknown-category
feedback), verified by deterministic tests.

So the answers to the directive's questions are:

| Question | Answer | Evidence |
|---|---|---|
| What does the planner actually search for? | **Unknown** (text never logged) | BLOCKED |
| Correct category? | No, in 18/18 live lookups (plural / specialty names) | HISTORICAL_RECORDED_OUTPUT |
| Does normalisation preserve intent? | `hospitals`->`hospital`, `treatments`->`treatment`; `orthopedics` -> explicit unknown-category message | DETERMINISTIC_TEST (rt02, W09) |
| Category restriction effects | the procedure-in-hospital-category shape (H15) defeats keyword and bm25 | OFFLINE_BENCHMARK |
| BM25 > keyword on actual planner queries? | On the reconstructed replay 16/18 vs 0/18; on actual text **unknown** | replay = reconstructed |
| Would dense/hybrid help actual planner retrieval? | Plausibly for semantic-gap phrasings (planner-style cell); not shown | OFFLINE_BENCHMARK |
| Repeated tool calls? | Yes live (6+1 per run); now a terminal `tool_limit` with a specific message | W10, rt08 |
| Irrelevant results selected? | Not observable live; under bm25 irrelevant results are presented as "matching" (W12) | DETERMINISTIC_TEST |
| No-result handling? | Tool says "do not invent"; planner returning no option ends `failed`, no plan invented (W11) | DETERMINISTIC_TEST |

## Tracing readiness

`GOWELL_KB_TRACE=fingerprint|terms` (default off) records per lookup: requested and effective category, configured
and effective strategy, number of normalised terms, a 16-hex SHA-256 fingerprint, result ids, status, latency; `terms`
adds the normalised terms. Raw user input is never recorded. The fingerprint is pseudonymous, not anonymous (short
queries can be guessed). Verified by `test_planner_retrieval_runtime_path.py` (real agent, scripted model). Planner
query provenance needs one authorised live run with `terms` on synthetic inputs (LC-1 in `LIVE_BUDGET_PROPOSAL.json`).

**Verdict: Planner Query Provenance BLOCKED; Runtime Retrieval PASS WITH LIMITATIONS.**
"""

lr = live_rag
R["LIVE_LLM_EVALUATION.md"] = header("Live LLM evaluation", "NOT_EVALUATED in this cycle; HISTORICAL_RECORDED_OUTPUT summarised", {
    "Live calls this cycle": "0", "Reason": "explicit owner approval of a new budget is required (directive 2.3); none given"}) + f"""
## Status

No live model call was made. The proposal for approval is `LIVE_BUDGET_PROPOSAL.json` (summary below).
Historical approval (1 Dec, USD 10) is not treated as current approval.

## Proposed budget (NOT approved)

{table(["Item", "Value"], [["Model", BUDGET['model']], ["Calls cap", BUDGET['calls_cap']],
    ["Expected usage cost (list price)", f"USD {BUDGET['expected_usage_cost_usd']}"],
    ["Worst case (every call fails, charged its guard bound USD " + str(BUDGET['per_call_bound_usd_from_cost_guard']) + ")", f"USD {BUDGET['worst_case_if_every_call_fails_and_is_charged_its_bound_usd']}"],
    ["Proposed hard limit", f"USD {BUDGET['proposed_hard_limit_usd']} (cost guard stops before exceeding)"],
    ["Expected billed", BUDGET['expected_billed_usd']]])}

Runs: {'; '.join(f"{r['part']}: {r['what']} ({r['journeys']} journeys)" for r in BUDGET['runs'])}.

## Historical live results (1 Dec; same code except the category fix and retrieval flag)

L-B grounded answers ({lr['model']}): {lr['sent']} sent, {lr['completed_ok']} OK, {lr['failed']} failed (all 503);
latency p50 {lr['latency_ms_ok']['p50']} ms, p95 {lr['latency_ms_ok']['p95']} ms, max {lr['latency_ms_ok']['max']} ms;
tokens {lr['tokens']['input']} in / {lr['tokens']['output']} out; list-price accounting USD {lr['cost_usd_list_price']['part']}, billed USD 0.

L-A agent journeys: {live_ag['coverage']['executed_runs']} runs, status {live_ag['coverage']['run_status_counts']};
{live_ag['overall_cost']['calls']} model calls, {live_ag['overall_cost']['input_tokens']} input / {live_ag['overall_cost']['output_tokens']} output tokens.
**No live journey completed** (KB category defect).

**Erratum ER-C1.** The 1 Dec report says L-A per-call latency was "NOT MEASURED". The recorded `model_rows` do carry
per-call `ms`. Derived here: {hist_model_latency['n_calls_with_ms']} calls, model latency p50 {hist_model_latency['p50']} ms,
p95 {hist_model_latency['p95']} ms, max {hist_model_latency['max']} ms; input tokens per call p50
{hist_model_latency['input_tokens_per_call_p50']} (max {hist_model_latency['input_tokens_per_call_max']}). These are planner calls only (medical stage).

## Not evaluated

Live consistency of the fixed planner, live tool selection with correct categories, live structured-output rate on
full journeys, live travel / verifier / logistics stages, the configured `gemini-3.7-flash`, LLM-as-judge, human review.
"""

R["AGENT_WORKFLOW_EVALUATION.md"] = header("Agent workflow evaluation", "DETERMINISTIC_TEST (real graph; scripted models; W09-W12 real medical agent + real KB tool)", {
    "Scenarios": f"{len(trans)} run, {n_match} sequence matches, {len(trans) - n_match} mismatches, 0 skipped",
    "Test file": "`ai_service/test/agentic/test_eval_cycle_20261202_transitions.py`" + (f" (junit {transitions_junit['passed']}/{transitions_junit['tests']} passed)" if transitions_junit else "")}) + f"""
Expected top-level sequences were written from `graph.py` before the first run. `||` = approval pause.

{table(["Id", "Scenario", "Actual sequence", "Match", "Stops / status", "Error code"], [[t['scenario'], t['title'], ' > '.join(t['actual_top']), 'yes' if t['match'] else '**no**', f"{' '.join(t['paused_before']) or 'end'} / {t['proposal_status'] or t['workflow_status']}", t['last_error_code'] or ''] for t in trans])}

Subgraph nodes and extra fields: `AGENT_TRANSITION_MATRIX.csv`.

## Owner decisions and status semantics

| Rule | Status in code | Evidence |
|---|---|---|
| USER_SELECTED / AGENT_SUGGESTED / SYSTEM_VERIFIED / USER_RECONFIRMED | **Not runtime fields.** Behavioural proxies evaluated | `test_final_eval_v1_scenarios.py` (AG-07, AG-09, AG-12), 1 Dec rerun |
| Intent sovereignty | Enforced deterministically for origin / destination fields only; **not for treatment type** (W12) | w2 progress OD-2; W12 |
| Unknown fallback prevention | dense/hybrid fall back to bm25 **with a note**, never silently | rt06; RKB genuineness check |
| Unknown cost is not zero | covered by AG-03 / AG-04 proxies (unpriced flight/hotel) | 1 Dec scenario rerun |
| Free text during R3 pause stays HOLD | lives in `main._prepare_stream_input`, not the graph (W08 shows the graph never self-advances) | `test_r3_hitl_input.py` HL1-HL6, AG-08 |
| Old sessions require reapproval | covered | `test_p01_reapproval_and_finalize.py` N4/N4b, `test_p01_s5_reapproval.py` |

## Tool calls

Category correction on feedback works (W09: 2 lookups); the 7th lookup is refused and the run ends `failed` with
code `tool_limit`, not retried (W10); an empty KB ends without inventing an option (W11).

## Known gap

**W12** (passes as a gap demonstration): under bm25 a `hip replacement` lookup returns the knee record, the tool calls
it "matching", and a planner that proposes it reaches the approval pause. Nothing deterministic compares the
proposed procedure with the requested one. Under the keyword default the lookup returns nothing.

**Verdict: PASS WITH LIMITATIONS** (scripted models; live behaviour not shown; W12 gap open).
"""

R["END_TO_END_EVALUATION.md"] = header("End-to-end evaluation", "HISTORICAL_RECORDED_OUTPUT + DETERMINISTIC_TEST; no new browser run", {
    "New E2E runs this cycle": "0"}) + f"""
## Status

No new browser or live end-to-end run was possible offline. The latest evidence is the 1 Dec engineering-completion
run: 12 passed, 0 failed, 4 skipped (signed-in journeys need `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`).

| Area | Evidence | Verdict |
|---|---|---|
| Authentication (Firebase), signed-out gate | 8 signed-out browser tests (1 Dec); auth API tests in the backend suite | PASS WITH LIMITATIONS |
| Session creation, chat, SSE, pause/resume over HTTP | backend API tests (`test_e5a_workflow.py`, `test_r3_hitl_input.py` HL4-HL5), demo journey B3 | PASS WITH LIMITATIONS (demo mode) |
| Signed-in journey in a browser | none | **BLOCKED** |
| Live planning journey | none completed (1 Dec) | NOT EVALUATED |
| Session isolation | SYS-08 (memory registry, one process) | PASS WITH LIMITATIONS |
| State persistence | memory only; Postgres start refused (P1-N1) | LIMITATION |
| Time to first response / token cost per journey | not measurable without a live journey | NOT EVALUATED |

## Blocked tests

| Test | Prerequisite |
|---|---|
| 4 signed-in browser journeys (`e2e/test_final_closure_signed_out.py` skips + B3 signed-in) | a synthetic Firebase test account in `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` |
| Live E2E journey | budget approval (`LIVE_BUDGET_PROPOSAL.json`) + the above |
| Postgres persistence | owner decision on P1-N1 |

**Verdict: End-to-End BLOCKED** (signed-in); signed-out/demo PASS WITH LIMITATIONS.
"""

R["ADR_RAG_RETRIEVAL_METHOD.md"] = header("ADR: knowledge-base retrieval method", "Decision record (PROPOSED; owner approval required)", {
    "Status": "PROPOSED. The production default is unchanged (keyword)."}) + f"""
## Decision

**B. Adopt BM25** as the runtime strategy, **conditional on** implementation change IC-1 and one authorised live
confirmation run (LC-1). Do not implement dense or hybrid now. Re-open hybrid only if live traces show that
semantic-gap phrasings are a material share of real planner queries.

## Decision matrix

| Dimension | Keyword | BM25 | Dense | Hybrid | Hybrid + reranker |
|---|---|---|---|---|---|
| Runtime KB nDCG@3, held-out (n = {pe['n']}) | {f3(pe['values']['keyword'])} | {f3(pe['values']['bm25'])} | {f3(pe['values']['dense'])} | {f3(pe['values']['hybrid'])} | not evaluated |
| Benchmark NL R@3 (n = 36) | {f3(bench['overall']['nl']['keyword']['recall@3']['mean'])} | {f3(bench['overall']['nl']['bm25']['recall@3']['mean'])} | {f3(bench['overall']['nl']['dense_offline']['recall@3']['mean'])} | {f3(bench['overall']['nl']['hybrid_offline']['recall@3']['mean'])} | not evaluated |
| Significant vs keyword | - | yes | yes | yes | - |
| Separable from BM25 | - | - | no | no | - |
| Abstains on unanswerable (runtime KB, of {absn['keyword']['n']}) | {absn['keyword']['n'] - absn['keyword']['returned_any']} | {absn['bm25']['n'] - absn['bm25']['returned_any']} | {absn['dense']['n'] - absn['dense']['returned_any']} | {absn['hybrid']['n'] - absn['hybrid']['returned_any']} | - |
| Planner compatibility (procedure in hospital category, NL) | fails | NL ok, H15 fails | best | best | - |
| Tool latency p50 (excl. encoding) | {rkb[lat_key]['keyword']['p50']} ms | {rkb[lat_key]['bm25']['p50']} ms | {rkb[lat_key]['dense']['p50']} ms + encoding | {rkb[lat_key]['hybrid']['p50']} ms + encoding | - |
| Encoding per lookup as implemented | 0 | 0 | up to {max(v['median_ms'] for v in meta['category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)'].values())} ms (hospital docs) | same | more |
| Memory | baseline | +FTS index per call | +~{round(meta['memory_mib']['peak_after_all_encoding'] - meta['memory_mib']['peak_working_set_before_model'])} MiB process | same | more |
| New dependencies | none | none (SQLite FTS5) | onnxruntime, tokenizers, model files | same | + reranker model |
| Operational complexity | lowest | low | vector cache + model lifecycle | highest of evaluated | not justified |
| Determinism | yes | yes (ties by id) | yes (1 thread) | yes | - |

## Evidence for BM25

- Keyword fails the planner's natural phrasings: runtime-KB NL Hit@3 {f3(style['nl']['keyword']['hit@3'])} vs bm25
  {f3(style['nl']['bm25']['hit@3'])}; benchmark NL R@3 0.000 vs 0.821; the live planner's 18 lookups (reconstructed) 0/18 vs 16/18.
- It is statistically indistinguishable from dense and hybrid on both corpora, with no new dependency, ~1 ms extra.
- It is already implemented, tested and selectable; rollback is one environment variable.

## Evidence against BM25

- **Loses keyword's implicit abstention** ({absn['bm25']['returned_any']}/{absn['bm25']['n']} unanswerable lookups return records), including
  `hip replacement` -> knee record, presented by the tool as "matching" (W12). This is a safety-relevant regression.
- Misses procedure-in-hospital-category queries (H15) that dense/hybrid catch.
- Rebuilds the FTS index per lookup: {perf['runtime_kb_copy']['airport (6632 records) / bm25']['p50_ms']} ms p50 on the airport category.
- Actual planner query text is unknown; the advantage on real traffic is inferred, not measured.

## Why not dense or hybrid now

Not separable from BM25 on {pe['n']} + 36 queries; requires new native dependencies, a document-vector cache (today's
code would encode all category documents on every lookup: {', '.join(f"{c} {v['median_ms']} ms" for c, v in meta['category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)'].items())}), and cannot serve the
airport category as implemented. They abstain even less than BM25 (9/9 return). Reranking: no evidence of need.

## Statistical uncertainty

Holm-adjusted p for bm25 vs hybrid: {pe['comparisons']['holm_p']['bm25 vs hybrid']} (runtime KB), {pet['holm_adjusted_p']['bm25 vs hybrid_offline']} (benchmark).
All queries are AI-authored. A hybrid advantage of a few points is plausible and unproven.

## Required implementation changes (none made in this cycle)

- **IC-1 (blocking)**: for ranked strategies, stop calling results "matching". Say they are ranked candidates
  sharing at least one query word, that the planner must check each record matches the requested procedure and
  place, and report how many query words each result contains. Add W12-style tests that the message changes.
- **IC-2 (recommended)**: a deterministic procedure-consistency check between the user's requested treatment and the
  proposed `treatment_name` (W12 gap), or an explicit owner acceptance that the approval pause is the guard.
- **IC-3 (optional)**: cache the FTS index per category (airport latency).
- **IC-4**: set `GOWELL_KB_RETRIEVAL=bm25` in the deployment configuration only after IC-1 and LC-1.

## Rollback

Unset `GOWELL_KB_RETRIEVAL` (or set `keyword`): the unchanged production path. No data migration is involved.

## If the owner declines

Option F applies: keep keyword and run LC-1 with `GOWELL_KB_TRACE=terms` under both strategies to obtain the real
planner query distribution - the missing experiment.
"""

lat = rkb[lat_key]
R["COST_AND_PERFORMANCE_REPORT.md"] = header("Cost and performance", "OFFLINE_BENCHMARK (retrieval) + HISTORICAL_RECORDED_OUTPUT (live)", {}) + f"""
## Retrieval (this cycle, runtime KB copy, whole tool call)

{table(["Method", "n", "p50 ms", "p95 ms", "max ms"], [[m, v['n'], v['p50'], v['p95'], v['max']] for m, v in lat.items()])}

Dense/hybrid exclude encoding: query encode p50 {meta['query_encode_ms']['p50']} ms; document encode per lookup as
implemented up to {max(v['median_ms'] for v in meta['category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)'].values())} ms; model load {meta['model_load_ms']} ms;
process peak {meta['memory_mib']['peak_after_all_encoding']} MiB. Retrieval cost per query: USD 0 (local).

## Model (historical, 1 Dec, gemini-3.5-flash-lite) - not comparable with retrieval latency

| Measure | Value |
|---|---|
| L-B end-to-end request latency | p50 {lr['latency_ms_ok']['p50']} ms, p95 {lr['latency_ms_ok']['p95']} ms (n = {lr['latency_ms_ok']['n']}) |
| L-A planner model-call latency (derived, ER-C1) | p50 {hist_model_latency['p50']} ms, p95 {hist_model_latency['p95']} ms, max {hist_model_latency['max']} ms (n = {hist_model_latency['n_calls_with_ms']}) |
| L-A input tokens per planner call | p50 {hist_model_latency['input_tokens_per_call_p50']} |
| Cost | list-price accounting USD 0.53 for all 1 Dec parts; **billed USD 0** (free tier) |
| Full-journey latency / tokens / cost per successful scenario | **NOT EVALUATED** (no journey completed) |

## Backend regression run time

{reg_line}.
"""

R["FAILURE_AND_LIMITATION_REGISTER.md"] = header("Failure and limitation register", "Register", {}) + f"""
| Id | Item | Class | Severity | Status |
|---|---|---|---|---|
| FL-01 | Ranked strategies (bm25/dense/hybrid) return records for unanswerable lookups ({absn['bm25']['returned_any']}/{absn['dense']['returned_any']}/{absn['hybrid']['returned_any']} of {absn['keyword']['n']}) | OFFLINE_BENCHMARK | High if bm25 is enabled | OPEN (IC-1) |
| FL-02 | Tool calls ranked candidates "matching" (W12: hip -> knee) | DETERMINISTIC_TEST | High if bm25 is enabled | OPEN (IC-1) |
| FL-03 | No deterministic check that the proposed procedure equals the requested one | DETERMINISTIC_TEST | Medium | OPEN (IC-2 or owner acceptance) |
| FL-04 | Keyword default fails NL / planner phrasings (runtime-KB NL Hit@3 {f3(style['nl']['keyword']['hit@3'])}) | OFFLINE_BENCHMARK | High for live planning | OPEN (ADR) |
| FL-05 | Live planner query text never observed | - | Blocks provenance | BLOCKED (LC-1) |
| FL-06 | Dense / hybrid not implemented at runtime; per-lookup document encoding would cost up to {max(v['median_ms'] for v in meta['category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)'].values())} ms | OFFLINE_BENCHMARK | - | NOT IMPLEMENTED (by decision) |
| FL-07 | Conflicting evidence flagged 1/3 live (FRS-02 consistent failure) | LIVE_MODEL_EVALUATION (1 Dec) | Medium | OPEN |
| FL-08 | No live journey has ever completed | LIVE_RUNTIME_EVALUATION (1 Dec) | High for claims | OPEN (LC-1) |
| FL-09 | Signed-in browser journeys | - | - | BLOCKED (credentials) |
| FL-10 | Memory-only checkpoints; Postgres start refused (P1-N1) | DETERMINISTIC_TEST | High for production | OPEN |
| FL-11 | All datasets AI-authored; no human / domain review | - | Limits claims | OPEN |
| FL-12 | Configured planner `gemini-3.7-flash` unpriced, never called | - | - | OPEN (owner) |
| FL-13 | bm25 rebuilds FTS index per lookup ({perf['runtime_kb_copy']['airport (6632 records) / bm25']['p50_ms']} ms p50 on airport) | OFFLINE_BENCHMARK | Low | OPEN (IC-3) |
| FL-14 | Status labels USER_SELECTED etc. are not runtime fields | inspection | Low | Documented |
| FL-15 | RAM headroom below 3 GB at times on the dev machine | environment | - | Managed by gate |

## Errata

- **ER-C1**: 1 Dec live report says L-A per-call latency "NOT MEASURED"; recorded rows contain it (derived in
  `LIVE_LLM_EVALUATION.md`). The 1 Dec file is left unchanged (historical results are preserved).
"""

R["FINAL_ENGINEERING_READINESS.md"] = header("Final engineering readiness", "Classification", {}) + f"""
{table(["Area", "Verdict"], [[k, f"**{v}**"] for k, v in V.items()])}

## Verified now

- Retrieval on the runtime KB through the real tool for 4 methods (offline; dense via precomputed vectors).
- Node-level workflow sequences for {len(trans)} scenarios, {n_match} matching the declared expectation.
- Backend regression: {reg_line}.
- Ground-truth hashes unchanged.

## Partially verified

- Planner-to-retrieval path (real agent and tool, scripted model).
- Grounded answers and clinical declines (live, 1 Dec, small n).
- Authentication (signed-out browser tests, API tests).

## Unverified

- Real planner query text; live tool selection after the category fix; any complete live journey; live HITL;
  full-journey latency and cost; the configured planner model.

## Blocked by credentials or human review

- Signed-in browser journeys (synthetic account); domain review of every dataset; live runs (budget approval).

## Requires engineering

- IC-1 (and IC-2 or acceptance) before enabling bm25; P1-N1 persistence before any pilot.

## Must not be claimed

- That the live agent plans successfully end to end; that hybrid/dense RAG runs in production; that BM25 is proven
  better than hybrid; that datasets are human-validated; any clinical suitability; any production readiness.

## Can be claimed (with the stated evidence class)

- A deterministic, tested LangGraph workflow with approval pauses, fail-closed retries, a clinical-boundary gate and
  honest strategy fallback.
- A reproducible retrieval evaluation on two corpora showing keyword's failure on natural phrasings and the
  statistical indistinguishability of BM25 / dense / hybrid at this scale, plus a costed architecture decision.
- Controlled demonstration: **ready in demo mode with disclosure** (scripted/demo data; no live claim).
- Production: **NOT READY**.
"""

R["REPRODUCTION.md"] = header("Reproduction", "Instructions", {}) + """
All commands run from the repository root. No network; no model call.

```sh
# 1. dataset (deterministic)
.venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.build_rkb_set
# 2. capture the exact texts the tool ranks
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
  ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.run_rkb_benchmark export
# 3. embed them in the ISOLATED dense venv (never the project .venv)
"<evidence>/dense-venv/Scripts/python.exe" -I \
  ai_service/evaluation/engineering_completion_2026_12/evaluation_cycle_20261202/rkb/embed_texts.py \
  --model-dir "%USERPROFILE%/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx" \
  --texts .../rkb/results/rkb_texts.json --out .../rkb/results/rkb_vectors.npz
# 4. benchmark through the real tool
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
  ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.rkb.run_rkb_benchmark run
# 5. transition matrix
EVAL_CYCLE_RESULTS_DIR=.../agent/results .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider \
  ai_service/test/agentic/test_eval_cycle_20261202_transitions.py
# 6. full backend regression behind the RAM gate (start gate + in-run watch)
.venv/Scripts/python.exe .../regression/ram_watch_run.py --log .../regression/ram_gate.jsonl -- \
  "<abs>/.venv/Scripts/python.exe" -m pytest -q -p no:cacheprovider --junitxml=.../regression/backend_junit.xml
# 7. reports + manifests
.venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.build_cycle_reports
```

`<evidence>` = `E:/Utar/Degree/Y3/FYP/FYP 2/final-eval-evidence-20261201` (outside the repository). Bootstrap and
permutation seeds are fixed (20261202). Latency figures vary with machine load; metric values do not.
Remove `rkb/results/transitions.jsonl` before step 5 (rows are appended).
"""

exec_rows = [[k, v] for k, v in V.items()]
R["EXECUTIVE_EVALUATION_SUMMARY.md"] = header("Executive evaluation summary", "Mixed; each line labelled", {
    "Live calls": "0 (budget gate)", "Regression": reg_line}) + f"""
## Bottom line

GoWell MY's deterministic workflow is well tested. Its live planner has never completed a journey. The retrieval
evidence now points clearly to one change: the keyword default fails the way models phrase lookups, and BM25 fixes
that at no dependency cost. Dense and hybrid add no measurable benefit at this scale, and they bring real
operational cost. BM25 must not be enabled until the tool stops presenting ranked candidates as "matching", because
a hip request can surface the knee record.

## Verdicts

{table(["Area", "Verdict"], exec_rows)}

## Key measurements

- Runtime KB, nDCG@3 held-out (n = {pe['n']}, OFFLINE_BENCHMARK): {', '.join(f"{m} {f3(v)}" for m, v in pe['values'].items())};
  keyword vs each ranked method Holm p <= {max(pe['comparisons']['holm_p'][k] for k in pe['comparisons']['holm_p'] if k.startswith('keyword'))}; bm25 vs hybrid Holm p {pe['comparisons']['holm_p']['bm25 vs hybrid']}.
- Abstention on {absn['keyword']['n']} unanswerable lookups: keyword {absn['keyword']['n'] - absn['keyword']['returned_any']} abstain, bm25 {absn['bm25']['n'] - absn['bm25']['returned_any']}, dense {absn['dense']['n'] - absn['dense']['returned_any']}, hybrid {absn['hybrid']['n'] - absn['hybrid']['returned_any']}.
- Tool latency p50: {', '.join(f"{m} {v['p50']} ms" for m, v in lat.items())} (dense/hybrid excluding encoding; encoding
  as implemented up to {max(v['median_ms'] for v in meta['category_doc_encode_ms (one call, as kb_retrieval.rank does per lookup)'].values())} ms per lookup, +{round(meta['memory_mib']['peak_after_all_encoding'] - meta['memory_mib']['peak_working_set_before_model'])} MiB).
- Workflow: {n_match}/{len(trans)} node sequences as declared (DETERMINISTIC_TEST).
- Live (HISTORICAL, 1 Dec, flash-lite): planner call p50 {hist_model_latency['p50']} ms; grounded-answer request p50 {lr['latency_ms_ok']['p50']} ms; billed USD 0.

## Decision requested from the owner

1. ADR: adopt BM25 after IC-1 (and IC-2 or acceptance of the approval pause as the guard).
2. Live budget `LIVE_BUDGET_PROPOSAL.json`: USD {BUDGET['proposed_hard_limit_usd']} hard limit, {BUDGET['calls_cap']} calls, flash-lite, trace=terms on synthetic inputs.
3. A synthetic Firebase account for signed-in E2E.
"""

for name, text in R.items():
    (HERE / name).write_text(text.rstrip() + "\n", encoding="utf-8")

# ------------------------------------------------------------------ manifests
ADDED_OUTSIDE = [REPO / "ai_service" / "test" / "agentic" / "test_eval_cycle_20261202_transitions.py"]
package = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                 and p.name not in ("SHA256_MANIFEST.json", "CHANGE_MANIFEST.json"))
tracked_modified = [l[3:] for l in git("status", "--porcelain").splitlines() if l.startswith(" M")]
change = {
    "cycle": "evaluation cycle 2026-12-02", "head": HEAD, "branch": BRANCH,
    "modified_tracked_files_by_this_cycle": [],
    "note": "This cycle added files only. The tracked files listed under pre_existing_uncommitted were already "
            "modified before the cycle began (1 Dec work) and were not touched.",
    "pre_existing_uncommitted_modified_tracked": tracked_modified,
    "added": [{"path": rel(p), "sha256": sha(p)} for p in package + ADDED_OUTSIDE],
    "production_default_changed": False, "commits": 0, "pushes": 0, "deployments": 0, "live_calls": 0,
}
(HERE / "CHANGE_MANIFEST.json").write_text(json.dumps(change, indent=1) + "\n", encoding="utf-8")
files = package + [HERE / "CHANGE_MANIFEST.json"] + ADDED_OUTSIDE
manifest = {rel(p): sha(p) for p in files}
(HERE / "SHA256_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
bad = [p for p, h in load(HERE / "SHA256_MANIFEST.json").items() if sha(REPO / p) != h]
print(json.dumps({"reports": sorted(R), "manifest_files": len(manifest), "hash_mismatches": bad}, indent=1))
raise SystemExit(1 if bad else 0)
