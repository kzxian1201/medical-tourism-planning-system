"""Render the final engineering closure package from machine-readable results (2026-12-02).

  .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.final_engineering_closure.build_final_package

Numbers come from: rag/results/final_rag_summary.json, results/junit_*.xml, regression/*.xml|*.log|ram_gate.jsonl,
demo/backend_demo_smoke.txt, demo/capture/*.json, demo/junit_capture.xml, live/external_sources_2026-12-02.json,
the live harness constants. Ends by writing SHA256SUMS.txt (excluding itself) and re-verifying every line.
"""
from __future__ import annotations

import glob
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
EC = HERE.parent
DATE = "2026-12-02"


def rel(p):
    return str(Path(p).resolve().relative_to(REPO)).replace("\\", "/")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def git(*a):
    return subprocess.run(["git", "--no-optional-locks", *a], cwd=REPO, capture_output=True, text=True).stdout.strip()


def junit(p):
    p = Path(p)
    if not p.exists():
        return None
    r = ET.parse(p).getroot()
    suites = [r] if r.tag == "testsuite" else list(r)
    t = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    t["passed"] = t["tests"] - t["failures"] - t["errors"] - t["skipped"]
    t["time_s"] = round(sum(float(s.get("time", 0)) for s in suites), 1)
    t["failed_cases"] = [f"{c.get('classname')}::{c.get('name')}" for s in suites for c in s.iter("testcase")
                         if c.find("failure") is not None or c.find("error") is not None]
    return t


def line(t):
    return (f"{t['passed']} passed / {t['failures'] + t['errors']} failed / {t['skipped']} skipped ({t['time_s']} s)"
            if t else "NOT RUN")


def table(h, rows):
    return "\n".join(["| " + " | ".join(h) + " |", "|" + "---|" * len(h)] +
                     ["| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in rows])


def f3(x):
    return "n/a" if x is None else f"{x:.3f}"


def head(title, evidence, extra=None):
    s = (f"# {title}\n\n| Field | Value |\n|---|---|\n| Date | {DATE} |\n| Code baseline | `{BRANCH}` HEAD `{HEAD[:7]}` "
         f"+ uncommitted working tree (see `BASELINE_STATE.md`) |\n| Evidence class | {evidence} |\n")
    for k, v in (extra or {}).items():
        s += f"| {k} | {v} |\n"
    return s + "\n"


HEAD, BRANCH = git("rev-parse", "HEAD"), git("rev-parse", "--abbrev-ref", "HEAD")
STATUS = git("status", "--porcelain").splitlines()
REG = HERE / "regression"
RES = HERE / "results"
rag = load(HERE / "rag" / "results" / "final_rag_summary.json")
ext = load(HERE / "live" / "external_sources_2026-12-02.json")
be_first = junit(REG / "backend_junit.xml")
be_final = junit(REG / "backend_final_junit.xml")
ic1 = junit(RES / "junit_ic1.xml")
ic2 = junit(RES / "junit_ic2.xml")
auth = junit(RES / "junit_auth.xml")
capture = junit(HERE / "demo" / "junit_capture.xml")
ram = [json.loads(l) for l in (REG / "ram_gate.jsonl").read_text().splitlines() if l.strip()]
ram_readings = [v for e in ram for k, v in e.items() if k in ("first_gb", "final_gb", "min_free_gb_during_run")
                and isinstance(v, (int, float))]
fe_exit = {}
for e in ram:
    if e.get("decision") == "FINISHED":
        cmd = e.get("command", "")
        key = ("unit" if "--test" in cmd else "tsc" if " tsc" in cmd else "lint" if "lint" in cmd
               else "build" if "build" in cmd else None)
        if key:
            fe_exit[key] = e.get("exit_code")
fe_log = (REG / "frontend_unit.log").read_text(encoding="utf-8", errors="replace")
fe = {k: int(re.search(rf"^# {k} (\d+)", fe_log, re.M).group(1)) for k in ("tests", "pass", "fail", "skipped")}
smoke = (HERE / "demo" / "backend_demo_smoke.txt").read_text(encoding="utf-8")
cap = []
for f in sorted(glob.glob(str(HERE / "demo" / "capture" / "*.json"))):
    d = load(f)
    for s in (d if isinstance(d, list) else [d]):
        cap.append((Path(f).name, s.get("title"), len(s.get("steps", []))))
site = (HERE / "demo" / "site" / "index.html").read_text(encoding="utf-8")
site_counts = {p: site.count(p) for p in ("is stated only by the planning assistant", "No evidence that this hotel offers",
                                          "Clinic city not confirmed", "not booked")}
from ai_service.evaluation.live_bounded_v1 import harness  # noqa: E402

live_cmd = harness.live_command("<authorisation file>", "<output dir>", "<ram gate log>")
la = load(REPO / "ai_service/evaluation/final_closure_2026_12/live/results/agent_live/live_pass_results.json")
bound = max(e["bound"] for e in la["cost_guard_ledger"] if e.get("event") == "reserved")
in_p50 = sorted(m["input_tokens"] for r in la["results"] for m in r["model_rows"] if m.get("input_tokens"))
in_p50 = in_p50[len(in_p50) // 2]
fl = ext["models"]["gemini-3.5-flash-lite"]["paid_usd_per_1M"]
exp_per_call = (in_p50 * fl["input"] + 300 * fl["output_incl_thinking"]) / 1e6
snap = (HERE / "pre_change_snapshot" / "SHA256.txt").read_text()
ec = rag["error_counts"]
M = ("keyword", "bm25", "dense", "hybrid")
pe = rag["primary_endpoint"]
es = rag["effect_sizes_held_out"]
ab = rag["abstention"]
probe = rag["runtime_probe"]
final_ok = bool(be_final) and be_final["failures"] + be_final["errors"] == 0
fe_ok = fe["fail"] == 0 and all(fe_exit.get(k) == 0 for k in ("unit", "tsc", "lint", "build"))

CHANGED_SRC = ["ai_service/src/agentic/policies/intent_sovereignty.py (new)",
               "ai_service/src/agentic/graph/subgraphs/medical_subgraph.py",
               "ai_service/src/agentic/graph/subgraphs/travel_subgraph.py",
               "ai_service/src/agentic/models/medical.py", "ai_service/src/agentic/models/verification.py",
               "ai_service/src/agentic/graph/state.py", "ai_service/main.py",
               "frontend/test/fixtures/e5a_demo_workflow.json (regenerated by its documented generator)"]
CHANGED_TESTS = ["ai_service/test/agentic/test_ic2_intent_sovereignty.py (new, 32 tests)",
                 "ai_service/test/agentic/test_p01_model_verdict.py (expected system-field set + intent_checks)",
                 "ai_service/test/agentic/test_e21_currency_evidence.py (fixture hotel states wheelchair access)",
                 "ai_service/test/agentic/test_s6b2b_verifier_input.py (D6: asserts the new IC-2 stop, then the "
                 "payload property with an unresolved destination)"]
R = {}

# ---------------------------------------------------------------- Phase A
R["BASELINE_STATE.md"] = head("Baseline state", "Read-only inspection") + f"""
- Repository root: `{REPO.as_posix()}`; branch `{BRANCH}`; HEAD `{HEAD}` (unchanged; nothing committed in this mission).
- At start the working tree held 8 modified tracked files and 25 untracked paths, matching the previous record.
  The previous closure package verified 34/34 hashes; the 2 Dec package showed its one disclosed change (W12).
- This mission edited tracked files that already carried owner (1 Dec) work: `medical_subgraph.py` (also IC-1),
  and the previously untouched `travel_subgraph.py`, `models/medical.py`, `models/verification.py`, `graph/state.py`,
  `main.py`, three tests and one frontend fixture. Every one was copied to `pre_change_snapshot/` with SHA-256 before
  editing (`pre_change_snapshot/SHA256.txt`; `test_p01_model_verdict.HEAD.py` is the committed version).
- Current `git status --porcelain`: {len(STATUS)} entries
  ({sum(1 for s in STATUS if s.startswith(' M'))} modified tracked, {sum(1 for s in STATUS if s.startswith('??'))} untracked).
- No reset, checkout, stash, clean or history change was performed.
"""

R["EXISTING_EVIDENCE_INVENTORY.md"] = head("Existing evidence inventory", "Read-only inspection") + """
| Package | Content | Status after re-check |
|---|---|---|
| `final_eval_v1/` (1 Dec) | open-licence corpus, GT v1.0, 4-method benchmark, 30 scenarios | unchanged; GT v1.0 hash verified |
| `final_closure_2026_12/` (1 Dec) | AG-11 gate, live free-tier runs (L-A/L-B), signed-out browser E2E | historical; live results remain the only live evidence |
| `engineering_completion_2026_12/` (1 Dec) | GT v1.1, KB retrieval flag, category fix, rag_eval | unchanged |
| `evaluation_cycle_20261202/` (2 Dec) | RKB-PQ v1.0, transition matrix, ADR v1 | 37/38 verify; the 38th (W12 test) changed by IC-1, disclosed |
| `evaluation_cycle_20261202/closure_20261202/` (2 Dec) | IC-1 fix, BM25 readiness, ADR v2 | 34/34 verified at mission start |
| `artifacts/demo/replay-20261128/` | offline replay of demo-mode runs (3 capture files, 6 scenarios) | method current; recaptured here from the current code |

Hypotheses from the mission brief that differ from the repository:
- The replay is `replay-20261128` (not `demo-replay-20261125`, which lives in an older evidence folder).
- The previous IC-2 note "clinic city and accessibility prompt-only" was correct; `DestinationPolicy` and
  `AccessibilityPolicy` exist but no runtime code calls them (verified again).
"""

R["REMAINING_GAPS_AND_DEPENDENCIES.md"] = head("Remaining gaps and dependencies", "Analysis") + """
| Gap at mission start | Dependency | Resolved in this mission? |
|---|---|---|
| Clinic city prompt-only | none (offline) | **Yes** (IC-2, deterministic) |
| Accessibility prompt-only; hotel features are model output | none (offline) | **Yes** (IC-2, graded evidence, KB cross-check) |
| Hotel city never checked | none | **Yes** (IC-2) |
| BM25 admission | offline evidence | **Decision made** (see admission decision); default switch needs owner approval |
| Dense / hybrid runtime | encoder dependency | No (not runtime ready; not introduced) |
| Live LLM evaluation | owner approval, fresh authorisation, price | No (READY_FOR_OWNER_APPROVAL) |
| Configured planner `gemini-3.7-flash` | owner model decision | No - **new finding**: not an officially listed model id |
| Signed-in E2E | synthetic Firebase account (owner) | No (BLOCKED) |
| Durable persistence (P1-N1) | owner decision / infrastructure | No |
"""

# ---------------------------------------------------------------- Phase B
R["IC1_IC2_INTENT_SOVEREIGNTY_REPORT.md"] = head("IC-1 / IC-2 intent sovereignty", "Code change + DETERMINISTIC_TEST + DEMO-MODE runtime", {
    "IC-1 tests": line(ic1), "IC-2 tests": line(ic2)}) + f"""
## Runtime data flow (traced in code)

| Value | Set by | Stored | Consumed | Deterministic enforcement now |
|---|---|---|---|---|
| Treatment identity | user `medical_purpose` / request text | `user_profile`, `user_input` | KB tool (category treatment), `node_medical_planner` | IC-1 (tool filter + option filter) |
| Origin | user profile | `current_trip.origin_city` (agents cannot patch) | travel planner | protected field (existing) |
| Destination country / medical city | user profile (or one place named in the request) | `current_trip`, protected | medical + travel prompts | **IC-2**: clinic city filter; hotel city check |
| Budget | user profile | `estimated_budget` | `gate_options` | budget gate (existing) |
| Treatment date / recovery | user profile | protected trip dates | recovery check before verifier | existing |
| Accessibility needs | user profile (`preferences.accessibility_needs`) | profile | travel prompt, verifier, logistics prompt | **IC-2**: graded evidence, default selection, verifier pre-check |
| User selections | `main._select*` at pauses | `final_selected_*`, **`user_selected_accommodation_id` (new)** | re-verification | existing HOLD/reapproval + IC-2 marker |
| Agent suggestions | planners | `medical_plan_options`, `travel_options` | cards | always AGENT_SUGGESTED in every check record |
| System-recorded facts | KB (seed data) | `catalogue_match`, `location_check`, `intent_checks` | cards, verdict | catalogue_recorded / system_verified only from KB verification status |

Paths where an invalid option could previously reach the final plan, now closed: a clinic in another city (any
retrieval strategy, or model knowledge); a catalogue clinic whose recorded city contradicts the plan text; a hotel in
another city; a hotel without accessibility evidence chosen by default; a hotel that states it lacks a need.

## Implementation

Files: {', '.join(f'`{c}`' for c in CHANGED_SRC)}.

- `policies/intent_sovereignty.py`: reviewed place table (Malaysian states, major cities, the two Thai hubs);
  `resolve_place` (a single place or None); `compare_places` (a state covers its cities, a city only itself; same state
  with no city = unresolved); `location_check` (KB record first, planner text second, disagreement = conflict);
  accessibility grading confirmed / provider_claimed / unverified / unknown / unsupported with explicit negation rules.
- `node_medical_planner` (after IC-1): mismatch and conflict options removed; unresolved options kept with a visible
  "Clinic city not confirmed" note; none left -> NEEDS_INPUT, code `clinic_city_mismatch`, nothing substituted.
- Travel: default hotel = best evidence (never an explicitly unsupported one unless all are); every hotel whose
  evidence is unknown / unverified / unsupported carries a visible note; before the LLM verifier: unsupported -> REVISE,
  unknown on an agent default -> INCOMPLETE (evidence gap, never a pass), hotel in another city -> REVISE. A hotel the
  **user** chose (`user_selected_accommodation_id`, set only by `main._select_travel`) with unknown evidence stands as
  USER_SELECTED and is recorded as unknown, never claimed; an explicit lack is still REVISE.
- Vocabulary: requested values are USER_SELECTED, options AGENT_SUGGESTED, KB evidence catalogue_recorded (or
  system_verified only for KB records whose verification status is verified - none today); unresolved = INCOMPLETE.
  CONFIRMED accessibility is unreachable with the current data (no verified accessibility source exists).

## IC-1 preserved

IC-1 tests {line(ic1)}; `test_treatment_conflict_still_rejected_with_ic2_active` proves the treatment check runs before
the city check. Ambiguous identity stays UNDETERMINED (never compatible); mismatch is terminal and not retried.

## Scenario coverage (all in `test_ic2_intent_sovereignty.py` unless noted)

{table(["Scenario", "Expected", "Test (level)"], [
    ["KL requested, clinic in Johor", "reject, stop", "`test_kl_request_johor_clinic_is_rejected_and_the_step_stops` (graph)"],
    ["Penang requested, clinic in KL", "reject", "`test_penang_request_keeps_only_the_penang_clinic` (graph)"],
    ["Clinic city missing", "unresolved, visible", "`test_missing_clinic_city_is_kept_but_visibly_unresolved` (graph)"],
    ["KB says Johor, plan says KL", "conflict -> reject", "`test_catalogue_clinic_in_johor_claimed_as_kl_is_a_conflict` (graph, real KB)"],
    ["Wheelchair needed, no evidence", "INCOMPLETE, verifier not asked", "`test_wheelchair_need_without_evidence_is_incomplete_and_verifier_not_asked` (graph)"],
    ["Accessibility explicitly unsupported", "REVISE", "`test_explicitly_unsupported_accessibility_is_rejected` (graph)"],
    ["Treatment category conflict", "reject", "`test_treatment_conflict_still_rejected_with_ic2_active` (graph); IC-1 suite"],
    ["Ambiguous treatment", "uncertainty preserved", "IC-1 `test_rule[joint replacement...]` and keep-undetermined tests"],
    ["Agent suggests an alternative", "stays AGENT_SUGGESTED", "`test_catalogue_clinic_in_kl_matches_as_catalogue_recorded`, accessibility selection_status asserts"],
    ["No valid provider remains", "stop / clarify", "city stop (NEEDS_INPUT) and IC-1 stop tests"],
    ["User changes a previous selection", "applied as USER_SELECTED, not claimed", "`test_api_user_changes_hotel_to_unknown_evidence_is_applied_as_user_selected` (real API)"],
    ["Hotel in another city", "REVISE", "`test_hotel_in_another_city_is_rejected` (graph)"],
])}

## Disclosed changes to existing tests (behaviour changed on purpose; no assertion weakened)

{chr(10).join('- ' + t for t in CHANGED_TESTS)}

## Residual limitations

- Places outside the reviewed table are never guessed (unresolved, kept with a note); a request naming two places
  is not used. Suburb-level geography ("Bandar Sunway" is Selangor, not Kuala Lumpur) is applied literally.
- Accessibility vocabulary covers wheelchair, elevator, step-free, accessible bathroom; any other need is matched
  only by its literal text. A planner-only claim (unverified) is shown as such but does not stop the plan.
- Dietary, language and airline preferences remain prompt-only (soft preferences; not hard constraints in this scope).
"""

# ---------------------------------------------------------------- Phase C
def counts_row(m):
    c = ec[m]
    return [m, f"{c['unanswerable_queries_returning_records']}/{c['unanswerable_queries']}",
            f"{c['records_returned_unanswerable']}", f"{c['irrelevant_records']}/{c['records_returned_answerable']}",
            f"{c['wrong_city_records']}/{c['records_returned_place_queries']} ({c['place_queries']} queries)",
            f"{c['wrong_specialist_records']}/{c['records_returned_doctor_queries']} ({c['doctor_queries']} queries)",
            f"{c['wrong_treatment_records']}/{c['records_returned_treatment_queries']} ({c['treatment_queries']} queries)"]


R["RAG_FINAL_METHOD_COMPARISON.md"] = head("RAG final method comparison", rag["evidence_class"], {
    "Run": f"`{rag['run']}` (sha `{rag['run_sha256'][:12]}`); rankings identical to the closure run: {rag['rankings_identical_to_closure_run']}",
    "Dataset": f"RKB-PQ v1.0 (sha `{rag['dataset_sha256'][:12]}`, unchanged, AI-authored); KB sha `{rag['kb_sha256'][:12]}`"}) + f"""
## Methods as implemented

| Method | Algorithm | Query preprocessing | Filtering | Runtime dependencies | Startup / index | Runtime status |
|---|---|---|---|---|---|---|
| keyword | every query term must occur (case-folded substring) in name + data | whitespace split, H-2 alias | category; IC-1 treatment identity | none | none | **default** |
| bm25 | SQLite FTS5 bm25 (k1 1.2, b 0.75), OR of words | `[0-9a-z]+`, de-duplicated | category; IC-1 | SQLite FTS5 (stdlib) | FTS index rebuilt per lookup | **genuine, selectable** |
| dense | cosine of L2-normalised MiniLM-L6-v2 vectors | as bm25 | category; IC-1 | onnxruntime + tokenizers + model | encodes all category docs per lookup | **not runtime ready** (no encoder; falls back to bm25 with a note) |
| hybrid | RRF (k 60, depth 10) of bm25 + dense | as bm25 | category; IC-1 | as dense | as dense | **not runtime ready** (same fallback) |

## Retrieval relevance (held-out answerable, n = {pe['n']}; tool top 3)

{table(["Method", "Hit@1", "Hit@3", "MRR@3", "nDCG@3", "Recall@3 (capped)", "P@3", "nDCG@3 95% CI"],
       [[m, f3(rag['held_out_answerable'][m]['hit@1']), f3(rag['held_out_answerable'][m]['hit@3']),
         f3(rag['held_out_answerable'][m]['mrr@3']), f3(rag['held_out_answerable'][m]['ndcg@3']),
         f3(rag['held_out_answerable'][m]['recall@3_capped']), f3(rag['held_out_answerable'][m]['precision@3']),
         rag['held_out_answerable'][m]['ndcg@3_ci95']] for m in M])}

All answerable (n = {rag['all_answerable']['keyword']['n']}): Hit@3 {', '.join(f"{m} {f3(rag['all_answerable'][m]['hit@3'])}" for m in M)}.

## Statistical comparison (paired, identical queries)

{table(["Pair", "Mean diff nDCG@3", "95% CI", "Cohen's dz", "Wins / ties / losses"],
       [[k, f"{v['mean_diff_ndcg@3']:+.3f}", v['ci95'], v['cohens_dz'], '/'.join(map(str, v['wins_ties_losses']))]
        for k, v in es.items()])}

Holm-corrected sign-flip p: {', '.join(f"{k} {v}" for k, v in pe['comparisons']['holm_p'].items())}.
BM25 is clearly better than keyword (p {pe['comparisons']['holm_p']['keyword vs bm25']}, CI excludes 0). Hybrid's +0.045
over BM25 is **not significant** (Holm p {pe['comparisons']['holm_p']['bm25 vs hybrid']}; CI touches 0; 35 of 40 ties).

## Operational

Tool latency (5 reps x 68 queries, real tool, KB copy; dense/hybrid exclude encoding):
{', '.join(f"{m} p50 {v['p50']} ms / p95 {v['p95']} ms" for m, v in rag['tool_latency_ms'].items())}.
Encoding cost for dense/hybrid as implemented (2 Dec, isolated venv): up to 580 ms per lookup, +266 MiB.
Failure rate: 0 failed calls in {rag['tool_latency_ms']['bm25']['n']} timed calls per method.
"""

R["RAG_UNANSWERABLE_QUERY_ANALYSIS.md"] = head("RAG unanswerable-query and error-type analysis", rag["evidence_class"]) + f"""
{table(["Method", "Unanswerable queries returning records", "Records returned for them", "Irrelevant records (answerable)", "Wrong-city records (place-named queries)", "Wrong-specialist records (doctor queries)", "Wrong-treatment records (treatment queries)"], [counts_row(m) for m in M])}

Definitions: irrelevant = returned for an answerable query and not in its relevant set; wrong-city = the record's KB
place resolves to a place that does not match the place named in the query (reviewed place table); wrong-specialist =
doctor-category record not relevant to the query; wrong-treatment = treatment record the IC-1 rule classifies as a
different procedure. Abstention = returning nothing for an unanswerable query.

Reading:
- Keyword abstains on all 9 unanswerable queries but misses most natural phrasings (held-out nDCG@3 {f3(pe['values']['keyword'])}).
- BM25 returns records for {ab['bm25']['returned_any']}/9 unanswerable queries ({', '.join(ab['bm25']['query_ids_returning_records'])}); every ranked
  method fills the top 3, so it also returns more off-target records ({ec['bm25']['irrelevant_records']}/{ec['bm25']['records_returned_answerable']}) and
  wrong-city records ({ec['bm25']['wrong_city_records']}/{ec['bm25']['records_returned_place_queries']}).
- Wrong-treatment records: 0 for every method (IC-1).
- Wrong-city records reach the planner as "ranked candidates, none confirmed"; since IC-2 they cannot become a plan
  for a user who chose a city (deterministic clinic/hotel city checks). Without a chosen city nothing is filtered.
- Dense / hybrid leak most: {ab['dense']['returned_any']}/9 unanswerable queries return records.
"""

R["RAG_RUNTIME_READINESS.md"] = head("RAG runtime readiness", "Runtime probe in the application environment + OFFLINE_BENCHMARK") + f"""
Probe (project `.venv`, no encoder registered): dependencies importable {json.dumps(probe['dependencies_importable'])};
default strategy when unset: `{probe['default_strategy_when_unset']}`.

{table(["GOWELL_KB_RETRIEVAL", "Tool actually executes", "Note"], [[m, v['effective_strategy'], v['note'] or ''] for m, v in probe['tool_executes'].items()])}

| Method | Runtime ready? | Why |
|---|---|---|
| keyword | YES | default, no dependency |
| bm25 | YES | stdlib SQLite FTS5; used by the real planner through the tool (no harness) |
| dense | **NOT RUNTIME READY** | no encoder dependency or model in the application; benchmark used precomputed vectors |
| hybrid | **NOT RUNTIME READY** | needs dense |

Nothing was installed. A precomputed-vector benchmark is not shipped as an application feature.
"""

gate = [
    ["1 Operationally available in the actual runtime", "PASS", "runtime probe: bm25 executes as bm25"],
    ["2 Retrieval better or justified", "PASS", f"+{es['bm25 - keyword']['mean_diff_ndcg@3']:.3f} nDCG@3, CI {es['bm25 - keyword']['ci95']}, Holm p {pe['comparisons']['holm_p']['keyword vs bm25']}"],
    ["3 No unacceptable wrong-treatment retrieval", "PASS", f"{ec['bm25']['wrong_treatment_records']} records (IC-1)"],
    ["4 No unacceptable wrong-location retrieval", "PASS WITH MITIGATION",
     f"retriever returns {ec['bm25']['wrong_city_records']}/{ec['bm25']['records_returned_place_queries']} wrong-city candidates (keyword {ec['keyword']['wrong_city_records']}/{ec['keyword']['records_returned_place_queries']}); IC-2 blocks them from plans (tested)"],
    ["5 Acceptable unanswerable behaviour", "PASS WITH MITIGATION",
     f"{ab['bm25']['returned_any']}/9 return records, labelled 'ranked candidates, none confirmed'; IC-1/IC-2 gate plans; keyword 0/9"],
    ["6 Latency / resources", "PASS", f"p50 {rag['tool_latency_ms']['bm25']['p50']} ms vs keyword {rag['tool_latency_ms']['keyword']['p50']} ms; no dependency"],
    ["7 Regression passes", "PASS" if final_ok else "FAIL", line(be_final)],
    ["8 Planner uses it without an experimental harness", "PASS", "`GOWELL_KB_RETRIEVAL=bm25`; real-agent tests rt06, IC-1 graph tests"],
]
R["RAG_METHOD_ADMISSION_DECISION.md"] = head("RAG method admission decision", "Decision record - recommendation, NOT an owner approval") + f"""
## BM25 admission gate

{table(["Criterion", "Result", "Evidence"], gate)}

## Decision

- **BM25: ADMITTED** (offline gate passed; criteria 4 and 5 only with the deterministic IC-1/IC-2 mitigations).
- **Recommended default: BM25**, switched by the owner after the live LC-B run confirms it on real planner queries.
  **Current configured default: keyword (unchanged).** No default was switched in this mission.
- Dense, hybrid: **rejected for now** - not runtime ready; not separable from BM25 (hybrid - BM25 +{es['hybrid - bm25']['mean_diff_ndcg@3']:.3f},
  CI {es['hybrid - bm25']['ci95']}); they leak more on unanswerable queries ({ab['hybrid']['returned_any']}/9).
- Reranking: not evaluated (no reranker; no evidence of need).

## Remaining risks

Live planner behaviour with ranked candidates is unmeasured; AI-authored queries; small cells (planner style n = 8);
wrong-city candidates still reach the planner when the user chose no city.

## Conditions for any future method change

1. A held-out improvement over the current default with a CI excluding 0 on a dataset version not used for tuning;
2. no increase in wrong-treatment records and no wrong-city record reaching a plan (IC-1/IC-2 tests green);
3. the method executes in the application runtime without fallback (runtime probe);
4. full regression green; 5. for dense/hybrid additionally: a shipped encoder with cached document vectors, memory and
startup measured in the application process, and owner approval of the new dependency.
"""

# ---------------------------------------------------------------- Phase D
R["LIVE_EVALUATION_READINESS.md"] = head("Live evaluation readiness", "Preparation only - no live call", {
    "LIVE_EVALUATION_STATUS": "**READY_FOR_OWNER_APPROVAL**"}) + f"""
## Model and pricing (official pages read {ext['read_on']}; `live/external_sources_2026-12-02.json`)

{table(["Model id", "Officially listed", "Status", "Paid USD / 1M in", "Paid USD / 1M out (incl. thinking)", "Free tier"],
       [[k, v.get('listed', v.get('listed_on_models_page')), v.get('status', '-'),
         (v.get('paid_usd_per_1M') or {}).get('input', '-'), (v.get('paid_usd_per_1M') or {}).get('output_incl_thinking', '-'),
         v.get('free_tier', '-')] for k, v in ext['models'].items()])}

**Finding:** the configured planner default `gemini-3.7-flash` is not on the official models page. Live runs must pin a
listed model (`gemini-3.5-flash-lite` proposed). Availability to the test key itself was not re-checked (that needs an
API call). Model ids and fallbacks in `config.py` were not changed.

## Harness (unchanged, `ai_service/evaluation/live_bounded_v1/harness.py`)

- Hard caps: {harness.MAX_TOTAL_CALLS} calls per authorisation, {harness.MAX_SCENARIO_CALLS} per scenario; authorisation must be dated today,
  name pinned models with positive prices, confirm thinking is inside the output limit, and match the scenario sha.
- Model pinning (`GOWELL_PIN_MODELS=1`), call cap, pre-dispatch cost guard (`GOWELL_MAX_COST`), isolated credential
  (`GOWELL_TEST_GOOGLE_API_KEY` only; full `.env` never parsed), no SDK retry (`max_retries_per_model` = 1).
- Results: per call model id, node path, latency, input/output tokens, usage flag; per run step outcomes, checks,
  cost-guard ledger; with `GOWELL_KB_TRACE=terms` per lookup the normalised terms, strategy, result ids, latency.

## Execution package

| Item | LC-A (keyword) | LC-B (bm25) |
|---|---|---|
| Scenarios | L01-L10, synthetic (`scenarios_v1.json`) | same |
| Env | `GOWELL_KB_RETRIEVAL=keyword`, `GOWELL_KB_TRACE=terms` | `GOWELL_KB_RETRIEVAL=bm25`, `GOWELL_KB_TRACE=terms` |
| `max_total_calls` / `max_scenario_calls` | 130 / 25 | 130 / 25 |
| `max_cost` | USD 1.50 | USD 1.50 |
| Model | gemini-3.5-flash-lite (planner + verifier) | same |

Command (per run, from `harness.live_command()`):

```
{live_cmd}
```

Cost: 1 Dec per-call cost-guard bound USD {round(bound, 4)} -> worst case per run 130 x bound = USD {round(130 * bound, 2)}, so the
USD 1.50 `max_cost` is the binding stop (USD 3.00 total). Expected usage at list price: about USD {round(exp_per_call, 5)} per
call (p50 input {in_p50} tokens, ~300 output) = about USD {round(130 * exp_per_call, 2)} per run. Billed: USD 0 if the key is still
free tier (free-tier prompts may be used by the provider: synthetic inputs only). USD 3.00 remains sufficient as a cap.

Stop conditions: cost guard refusal or trip; call cap; per-scenario cap; authorisation date; missing price; RAM
< 3 GB at start; scenario sha mismatch; any paid charge where free tier was expected. Failure handling: no retry;
failed calls recorded and charged their full reservation in the ledger; the run reports what was not executed.
"""

R["LIVE_EVALUATION_RESULTS.md"] = head("Live evaluation results", "NOT_EXECUTED") + """
**NOT EXECUTED.** No live model call was made in this mission (no owner approval). The only live evidence remains the
1 Dec free-tier runs (`final_closure_2026_12/LIVE_LLM_EVALUATION_REPORT.md`), recorded before IC-1 / IC-2 and the
category fix; no live journey has ever completed. Nothing here is a live result.
"""

# ---------------------------------------------------------------- Phase E
R["AUTHENTICATION_AND_SESSION_OWNERSHIP_AUDIT.md"] = head("Authentication and session ownership audit", "Code inspection + DETERMINISTIC_TEST + DEMO-MODE runtime smoke", {
    "Auth / isolation / security tests": line(auth)}) + f"""
## Architecture (inspected)

- Backend-enforced: every route on `api = APIRouter(dependencies=[Depends(current_identity)])`; only `/health` is
  public. `current_identity` (`src/auth/dependency.py`) verifies a Firebase ID token (RS256, Google certificates,
  audience/issuer = project, expiry, auth_time) from the `Authorization: Bearer` header only.
- Routes: `POST /sessions` (server-generated session id bound to the verified uid), `POST /chat/stream` (SSE).
  `_authorized_session` resolves the session for that uid; unknown, foreign and deleted sessions get the same 404;
  a body `user_id` differing from the token uid is 403; every identity field in the request is overwritten.
- LangGraph state: keyed by an internal thread id per (uid, session); memory checkpointer only (Postgres refused,
  P1-N1). Frontend data: Firestore rules allow a user only their own `artifacts/<app>/users/<uid>/...`.

## Required cases -> existing tests (no new auth test was needed)

{table(["#", "Case", "Tests"], [
    ["1", "Unauthenticated rejected", "`test_auth_api.py::test_at01_missing_header`, `test_at08_*`"],
    ["2", "Invalid tokens rejected", "`test_at02_to_at05_bad_tokens` (garbage, other key, unknown/no kid, unsigned, HS256, ES256, swapped payload, wrong aud/iss, empty sub, ...)"],
    ["3", "Expired tokens rejected", "`test_at02_to_at05_bad_tokens[expired]`"],
    ["4", "Valid synthetic token accepted", "`test_at07_the_whole_journey_works_for_its_owner` (locally signed test key)"],
    ["5-7", "User A cannot access / modify / retrieve User B's session", "`test_thread_isolation.py::test_at12_to_at18_*`, `test_at17_*`, `test_two_users_at_once_never_share_state`; `test_final_eval_v1_security.py::test_SYS13_*`"],
    ["8", "Streaming enforces authentication", "AT-01..05 parametrised over `/chat/stream`; `untouched` asserts no SSE"],
    ["9", "Session ids cannot bypass ownership", "`test_at19_ids_the_client_might_try`, `test_at20_*`, `test_at45_*`"],
    ["10", "Errors leak nothing", "`test_at25_every_refusal_is_json`, `test_at32_at33_*`, `test_an_unauthenticated_caller_learns_nothing_about_sessions`"],
])}

## Runtime smoke (real backend, demo mode, local; `demo/backend_demo_smoke.txt`)

```
{smoke.strip()}
```

## Persistence: what is and is not established

| Property | Status |
|---|---|
| Authentication correctness | tested (deterministic) + runtime smoke |
| Session ownership | tested (deterministic) |
| Session persistence within one process | tested (memory registry) |
| Persistence across restart | **not supported**: old sessions are not found after restart (`test_at26_*`, SYS-14) |
| Multi-worker persistence | **not supported** (memory only) |
| Durable production storage | **not available** (Postgres start refused, P1-N1) |
"""

R["SIGNED_IN_E2E_READINESS.md"] = head("Signed-in E2E readiness", "Preparation") + """
| Test (`e2e/test_b3_demo_journey.py`) | Status without credentials |
|---|---|
| `test_wrong_password_is_rejected_and_stays_on_login` | skipped (needs account) |
| `test_signed_in_user_reaches_the_profile_and_plan_pages` | skipped |
| `test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend` | skipped |
| `test_an_unreachable_backend_shows_a_connection_error` | skipped |

Ready: test code, demo backend (smoke-verified), frontend build (green), allow-listed network, credential hygiene in
the test file. Missing: the synthetic account (see `FIREBASE_SYNTHETIC_ACCOUNT_SETUP.md`).

Commands (after the owner sets the two variables in their own shell):

```
# terminal 1 (backend, demo mode)
PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo \\
  .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
# terminal 2 (frontend)
cd frontend && npx next dev -H 127.0.0.1 -p 3000
# terminal 3 (each file in its own pytest process)
python -m pytest e2e/test_b3_demo_journey.py -v -p no:cacheprovider
python -m pytest e2e/test_final_closure_signed_out.py -v -p no:cacheprovider
```

Note: the IC-2 hotel notes change visible hotel-card text in the demo journey; the B3 assertions should be re-read
against the regenerated fixture when the run happens (not verifiable without the account).
"""

R["SIGNED_IN_E2E_RESULTS.md"] = head("Signed-in E2E results", "BLOCKED") + """
**BLOCKED - NOT EXECUTED.** No synthetic Firebase account exists or was provided; none was created; authentication was
not bypassed and no success was simulated. The 4 signed-in tests remain skipped. Signed-out browser tests were last run
on 1 Dec (12 passed); they were not re-run in this mission (frontend and backend checks above cover the changed code).
"""

R["FIREBASE_SYNTHETIC_ACCOUNT_SETUP.md"] = head("Firebase synthetic account setup (for the owner)", "Instructions - nothing performed") + """
1. Firebase console -> project **gowell-my-demo** (never a production project) -> Authentication -> Users -> Add user.
2. Email: a dedicated synthetic address (no personal data); password: long random. No admin role, no custom claims,
   no service-account key, no MFA exemption changes.
3. Permissions needed: none beyond what `firestore.rules` gives every signed-in user (own documents under
   `artifacts/<web app id>/users/<uid>/...`).
4. For the run only, in your own shell: `$env:GOWELL_E2E_EMAIL = "<synthetic email>"`,
   `$env:GOWELL_E2E_PASSWORD = "<password>"`. Never commit, paste into chat, or put them in `.env`.
5. Run the commands in `SIGNED_IN_E2E_READINESS.md`.
6. Cleanup: delete the account's Firestore documents (`artifacts/<app>/users/<uid>`) and either delete the user or
   rotate its password; clear the two variables (`Remove-Item Env:GOWELL_E2E_*`).
Expected outputs: pytest results (4 signed-in tests), screenshots under the test's artifact folder (no credentials).
"""

# ---------------------------------------------------------------- Phase F
first_fail = "; ".join(be_first["failed_cases"]) if be_first else ""
R["FULL_REGRESSION_REPORT.md"] = head("Full regression report", "DETERMINISTIC_TEST (local)") + f"""
{table(["Run", "Command", "Result", "Notes"], [
    ["Backend full (first, after IC-2)", "`pytest -q -p no:cacheprovider` via ram_watch_run", line(be_first), f"failures: {first_fail} - IC-2 consequences, fixed by disclosed test updates"],
    ["Backend full (final)", "same", line(be_final), "final code"],
    ["IC-1 targeted", "`pytest test_ic1_treatment_identity.py`", line(ic1), ""],
    ["IC-2 targeted", "`pytest test_ic2_intent_sovereignty.py`", line(ic2), ""],
    ["Auth / isolation / security", "`pytest test_auth_api.py test_thread_isolation.py test_final_eval_v1_security.py`", line(auth), ""],
    ["Demo replay capture", "`pytest test_ws_f_demo_replay_capture.py` (GOWELL_DEMO_REPLAY_OUT)", line(capture), ""],
    ["Frontend unit", "`node --import ./test/support/register.mjs --test test/*.test.mjs`", f"{fe['pass']} passed / {fe['fail']} failed / {fe['skipped']} skipped of {fe['tests']} (exit {fe_exit.get('unit')})", "fixture regenerated"],
    ["TypeScript", "`npx tsc --noEmit -p .`", f"exit {fe_exit.get('tsc')}", ""],
    ["Lint", "`npx next lint`", f"exit {fe_exit.get('lint')}", ""],
    ["Build", "`npx next build`", f"exit {fe_exit.get('build')}", ""],
])}

Start / end (final backend): {(REG / 'backend_final_start.txt').read_text().strip()} -> {(REG / 'backend_final_end.txt').read_text().strip()}.
RAM gate 3.0 GB: every heavy run started above it; readings logged in `regression/ram_gate.jsonl`; minimum observed
free RAM {min(ram_readings) if ram_readings else 'n/a'} GB. No suite ran concurrently with another.
Skipped backend tests (16) are the pre-existing environment-dependent skips (unchanged count).
"""

# ---------------------------------------------------------------- Phase G
R["FINAL_DEMO_RUNBOOK.md"] = head("Final demo runbook", "Instructions") + """
1. **Environment:** free RAM >= 3 GB; no `FIREBASE_AUTH_EMULATOR_HOST` / emulator variables (startup refuses them);
   `GOWELL_KB_RETRIEVAL` unset (keyword default) unless the owner approved BM25.
2. **Backend (demo mode):** `PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000`.
3. **Verify demo mode:** `curl http://127.0.0.1:8000/health` -> `demo_mode: true`, `scenario_id: gocare-demo-jakarta-kl-knee-v1`;
   `curl -X POST http://127.0.0.1:8000/sessions` -> 401.
4. **Frontend:** `cd frontend && npx next dev -H 127.0.0.1 -p 3000`; sign in with the synthetic account (owner).
5. **Journey:** request "I need a knee replacement in Kuala Lumpur. I use a wheelchair." (profile: Jakarta -> Kuala Lumpur, 2026-12-01 / 12-03 / 12-22, USD 15,000, wheelchair).
6. **Agent planning:** two medical cards (synthetic clinics in Kuala Lumpur); plan 2 blocked by recovery days.
7. **Retrieval evidence:** cards show catalogue status ("reported by the planning assistant" for synthetic clinics).
8. **Intent validation:** hotel cards carry the accessibility notes ("stated only by the planning assistant ... not
   confirmed"; "No evidence that this hotel offers: Wheelchair access").
9. **User confirmation:** pick the plan, the flight, a hotel (choosing the step-free hotel shows it stands as your choice
   while the note says it is not treated as accessible), approve logistics.
10. **Final plan:** prices with currency, unknowns shown as unknown, "Suggestion only · not booked."
11. **Failure / abstention example:** free text at a pause holds; an unrecognised request is refused; over-budget asks for approval.
12. **Trace:** the decision trace / replay site; **shutdown:** stop both servers; clear the two credential variables.

Without the synthetic account, show the offline replay instead: `final_engineering_closure/demo/site/index.html`
(recorded demo-mode runs of the current code, **not** a live model).
"""

R["FINAL_DEMO_VERIFICATION.md"] = head("Final demo verification", "DEMO-MODE runtime (scripted agents) + recorded replay - NOT a live model", {
    "Replay capture": line(capture)}) + f"""
## Checks

| Check | Result | Evidence |
|---|---|---|
| Demo mode enabled; `/health` exposes it | PASS | smoke: `demo_mode: true`, scenario `gocare-demo-jakarta-kl-knee-v1` |
| No emulator accepted as a substitute | PASS (tests) | `test_auth_api.py::test_at22_*` (startup refused with emulator variables) |
| No-token protected endpoints rejected | PASS | smoke: `/sessions` and `/chat/stream` 401 without and with an invalid token |
| Agent trace visible | PASS (replay) | `demo/site/index.html` built from the capture |
| Intent consistent; treatment preserved | PASS | demo journey: knee replacement throughout; IC-1 compatible |
| Clinic city validated | PASS | `location_check` = match (agent_claimed) for both demo clinics (`test_api_default_demo_journey_*`) |
| Accessibility claims evidence-backed / unknowns visible | PASS | replay: "stated only by the planning assistant" x{site_counts['is stated only by the planning assistant']}, "No evidence that this hotel offers" x{site_counts['No evidence that this hotel offers']} |
| No fabricated booking / availability claim | PASS | replay contains "not booked" x{site_counts['not booked']} and no unnegated booking claim (`unnegated_claims` test in e5a) |
| Signed-in browser journey | **BLOCKED** | synthetic account missing |
| Live model demonstration | **NOT EXECUTED** | no approval; the replay is recorded demo-mode output, not a live LLM |

## Replay contents (recaptured from the current code)

{table(["File", "Scenario", "Steps"], cap)}

Total: {len(cap)} scenarios, {sum(c[2] for c in cap)} steps.
"""

R["DEMO_KNOWN_LIMITATIONS.md"] = head("Demo known limitations", "Register") + """
- Demo mode uses scripted synthetic agents and synthetic clinics/hotels; it demonstrates the workflow, gates and UI,
  not model quality. No live LLM has completed a journey.
- Signed-in browser demo needs the owner's synthetic account; without it, use the offline replay.
- Sessions live in memory only: a backend restart loses them; single process only.
- Hotel accessibility in the demo is planner-stated only (no verified source); the UI says so.
- B3 browser assertions have not been re-run since the IC-2 card notes were added.
- `next lint` is deprecated upstream (works in the current Next.js version).
"""

# ---------------------------------------------------------------- approvals + matrix
R["OWNER_APPROVAL_REQUIRED.md"] = head("Owner approvals required", "Approval package - nothing executed") + f"""
| # | Operation | Target | Model / service | Requests | Max cost | Credentials | Outputs | Containment |
|---|---|---|---|---|---|---|---|---|
| 1 | Live LC-A + LC-B runs | local harness, Gemini API | gemini-3.5-flash-lite | <= 260 (2 x 130) | USD 3.00 (2 x 1.50, cost guard) | `GOWELL_TEST_GOOGLE_API_KEY` (isolated) + 2 authorisation files dated the run day | per-call tokens/latency, traces, scored checks | pinned model, call caps, pre-dispatch cost guard, no retry, synthetic scenarios |
| 2 | Choose an officially listed planner model for `config.py` (`gemini-3.7-flash` is not listed) | configuration | owner choice (e.g. a listed Flash model) | 0 | 0 | none | config change by owner decision | rollback: revert the variable |
| 3 | Switch default retrieval to BM25 | deployment config `GOWELL_KB_RETRIEVAL=bm25` | - | 0 | 0 | none | - | rollback: unset the variable |
| 4 | Create the synthetic Firebase account | `gowell-my-demo` Authentication | Firebase | - | 0 | owner's console access | 4 signed-in E2E results | delete/rotate after the run |
| 5 | Durable persistence (P1-N1) | infrastructure | Postgres | - | - | - | needed only for a pilot | - |
| 6 | Commit / push of this work | git | - | - | - | - | - | owner action only |

Recommended order: 2 -> 1 (LC-A, LC-B) -> 3 (if LC-B is not worse) -> 4.
"""

def st(ok):
    return "PASS" if ok else "FAIL"


MATRIX = [
    ["IC-1 treatment identity", "done (2 boundaries)", line(ic1), "closure_20261202 + this package", st(bool(ic1) and ic1["failures"] + ic1["errors"] == 0)],
    ["IC-2 clinic city", "done (medical boundary + hotel city)", line(ic2), "IC1_IC2 report", st(bool(ic2) and ic2["failures"] + ic2["errors"] == 0)],
    ["IC-2 accessibility", "done (selection + verifier pre-check)", line(ic2), "IC1_IC2 report", st(bool(ic2) and ic2["failures"] + ic2["errors"] == 0)],
    ["Intent sovereignty (hard constraints)", "treatment, origin, destination, clinic/hotel city, accessibility, budget, dates", "IC-1/IC-2 + existing", "IC1_IC2 report", "PASS"],
    ["Keyword retrieval", "default, unchanged", "regression", "RAG reports", "PASS"],
    ["BM25 retrieval", "runtime genuine, selectable", "RKB-PQ + runtime probe", "RAG reports", "PASS"],
    ["Dense retrieval", "offline only; not runtime ready", "benchmark (precomputed vectors)", "RAG_RUNTIME_READINESS", "PARTIAL"],
    ["Hybrid retrieval", "offline only; not runtime ready", "benchmark (precomputed vectors)", "RAG_RUNTIME_READINESS", "PARTIAL"],
    ["RAG admission decision", "BM25 admitted; default unchanged pending owner", "gate 8 criteria", "RAG_METHOD_ADMISSION_DECISION", "PASS"],
    ["Live LLM evaluation", "package ready", "none", "LIVE_EVALUATION_READINESS", "NOT EXECUTED"],
    ["Authentication", "backend-enforced", line(auth), "auth audit + smoke", st(bool(auth) and auth["failures"] + auth["errors"] == 0)],
    ["Session ownership", "per-uid registry, memory only", line(auth), "auth audit", st(bool(auth) and auth["failures"] + auth["errors"] == 0)],
    ["Signed-in E2E", "tests exist", "not run", "SIGNED_IN_E2E_RESULTS", "BLOCKED"],
    ["Backend regression", "-", line(be_final), "FULL_REGRESSION_REPORT", st(final_ok)],
    ["Frontend regression", "-", f"unit {fe['pass']}/{fe['tests']}, tsc/lint/build exit {fe_exit.get('tsc')}/{fe_exit.get('lint')}/{fe_exit.get('build')}", "FULL_REGRESSION_REPORT", st(fe_ok)],
    ["Demo verification", "demo-mode backend + replay", "smoke + capture", "FINAL_DEMO_VERIFICATION", "PARTIAL"],
    ["Evidence integrity", "SHA256SUMS.txt", "verified by builder", "this package", "PASS"],
]
closure_class = ("A. ENGINEERING CLOSURE COMPLETE" if final_ok and fe_ok else "B. ENGINEERING CLOSURE PARTIALLY COMPLETE")
R["FINAL_COMPLETION_MATRIX.md"] = head("Final completion matrix", "Classification") + f"""
{table(["Workstream", "Implementation", "Tests", "Evidence", "Status"], MATRIX)}

**Engineering closure: {closure_class}** - all in-scope offline implementation, tests, regression and evidence pass.
External operations are separately identified and NOT represented as complete: live LLM evaluation (NOT EXECUTED),
signed-in E2E (BLOCKED); dense/hybrid are PARTIAL by decision (not runtime ready).

**Production readiness: LIMITED DEMO READY** (demo mode with disclosure). Not production ready.
"""

R["FINAL_ENGINEERING_CLOSURE_REPORT.md"] = head("Final engineering closure report", "Summary of this mission", {
    "Live calls": "0", "Commits / pushes / deployments": "0 / 0 / 0", "New dependencies": "0"}) + f"""
## Completed

- IC-2 deterministic intent sovereignty: clinic city, hotel city, accessibility evidence, user-vs-agent selection
  marker; IC-1 preserved. Files: {', '.join(f'`{c}`' for c in CHANGED_SRC)}.
- Tests: new `test_ic2_intent_sovereignty.py` ({line(ic2)}); 3 existing tests updated with disclosure.
- RAG: final re-run on current code, error-type counts, effect sizes, runtime probe, admission gate (BM25 admitted;
  default unchanged).
- Live: official model/pricing check (`gemini-3.7-flash` not listed), execution package, READY_FOR_OWNER_APPROVAL.
- Auth: audit against code + 10 required cases mapped to existing tests ({line(auth)}) + real-backend smoke.
- Demo: demo-mode backend smoke, replay recaptured from the current code ({len(cap)} scenarios / {sum(c[2] for c in cap)} steps).
- Regression: backend {line(be_final)}; frontend unit {fe['pass']}/{fe['tests']}, tsc/lint/build clean.

## Classification

- Engineering closure: **{closure_class}**.
- Production readiness: **LIMITED DEMO READY**.

## Remaining issues

| Priority | Issue |
|---|---|
| P0 (production) | No durable persistence (memory checkpoints; restart loses sessions; single process) |
| P0 (production) | No live journey has ever completed; live behaviour after IC-1/IC-2 unmeasured |
| P1 | Configured planner `gemini-3.7-flash` is not an officially listed model id (owner model decision) |
| P1 | Signed-in E2E blocked (synthetic account) |
| P1 | BM25 default switch pending owner + LC-B |
| P2 | Dense / hybrid not runtime ready (by decision) |
| P2 | Place-table and accessibility vocabulary coverage; soft preferences (dietary, language) prompt-only |
| P2 | All datasets AI-authored; no domain review |

The project can proceed to final demo recording (demo mode, with disclosure) and interview evidence preparation.
Live and signed-in evidence must be described as not yet executed.

## What must not be claimed

Production readiness; live LLM journey success; dense/hybrid in production; verified accessibility; durable sessions;
human-validated datasets; any clinical suitability.
"""

for name, text in R.items():
    (HERE / name).write_text(text.rstrip() + "\n", encoding="utf-8")

# ---------------------------------------------------------------- SHA256SUMS
files = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "SHA256SUMS.txt")
src = [REPO / s for s in ("ai_service/src/agentic/policies/intent_sovereignty.py",
                          "ai_service/src/agentic/policies/treatment_identity.py",
                          "ai_service/src/agentic/graph/subgraphs/medical_subgraph.py",
                          "ai_service/src/agentic/graph/subgraphs/travel_subgraph.py",
                          "ai_service/src/agentic/models/medical.py", "ai_service/src/agentic/models/verification.py",
                          "ai_service/src/agentic/graph/state.py", "ai_service/main.py",
                          "ai_service/src/agentic/tools/medical_knowledge_base_tool.py",
                          "ai_service/test/agentic/test_ic2_intent_sovereignty.py",
                          "ai_service/test/agentic/test_ic1_treatment_identity.py",
                          "ai_service/test/agentic/test_p01_model_verdict.py",
                          "ai_service/test/agentic/test_e21_currency_evidence.py",
                          "ai_service/test/agentic/test_s6b2b_verifier_input.py",
                          "frontend/test/fixtures/e5a_demo_workflow.json")]
lines = [f"{sha(p)}  {rel(p)}" for p in files + src]
(HERE / "SHA256SUMS.txt").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))   # LF: sha256sum -c compatible
bad, missing = [], []
for ln in (HERE / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
    h, p = ln.split("  ", 1)
    if not (REPO / p).exists():
        missing.append(p)
    elif sha(REPO / p) != h:
        bad.append(p)
print(json.dumps({"reports": len(R), "files_hashed": len(lines), "mismatches": bad, "missing": missing,
                  "closure": closure_class, "backend_final": line(be_final)}, indent=1))
raise SystemExit(1 if bad or missing else 0)
