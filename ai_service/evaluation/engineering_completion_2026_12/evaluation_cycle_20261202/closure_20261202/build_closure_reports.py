"""Render the post-evaluation closure package (IC-1 / IC-2 / BM25 readiness, 2026-12-02) from result files.

  .venv/Scripts/python.exe -m ai_service.evaluation.engineering_completion_2026_12.evaluation_cycle_20261202.closure_20261202.build_closure_reports

Numbers are read from: results/post_ic1_comparison.json, results/rkb-pq-*.json, results/junit_*.xml,
regression/backend_junit.xml, regression/ram_gate.jsonl, the live harness constants and scenario file.
The 2 Dec evaluation package is NOT re-rendered (its reports and manifest stay as the pre-fix record).
"""
from __future__ import annotations

import glob
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
CYCLE = HERE.parent
REPO = HERE.parents[4]
RES = HERE / "results"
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
    t["cases"] = [(c.get("name"), "failed" if c.find("failure") is not None or c.find("error") is not None
                   else "skipped" if c.find("skipped") is not None else "passed") for s in suites for c in s.iter("testcase")]
    return t


def table(h, rows):
    return "\n".join(["| " + " | ".join(h) + " |", "|" + "---|" * len(h)] +
                     ["| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in rows])


def f3(x):
    return "n/a" if x is None else f"{x:.3f}"


def line(t):
    return (f"{t['passed']} passed / {t['failures'] + t['errors']} failed / {t['skipped']} skipped ({t['time_s']} s)"
            if t else "NOT RUN")


HEAD, BRANCH = git("rev-parse", "HEAD"), git("rev-parse", "--abbrev-ref", "HEAD")
cmp_ = load(RES / "post_ic1_comparison.json")
post = load(RES / cmp_["post_fix_run"])
pre = load(CYCLE / "rkb" / "results" / cmp_["pre_fix_run"])
ic1 = junit(RES / "junit_ic1.xml")
targeted = junit(RES / "junit_targeted.xml")
backend = junit(HERE / "regression" / "backend_junit.xml")
ram = [json.loads(l) for l in (HERE / "regression" / "ram_gate.jsonl").read_text().splitlines()] \
    if (HERE / "regression" / "ram_gate.jsonl").exists() else []
min_ram = next((e.get("min_free_gb_during_run") for e in ram[::-1] if e.get("decision") == "WATCH_END"), None)
prev_backend = junit(CYCLE / "regression" / "backend_junit.xml")
METHODS = ("keyword", "bm25", "dense", "hybrid")
abst_key = "abstention (UNANSWERABLE + OUT_OF_SCOPE_CLINICAL)"
lat_key = next(k for k in post if k.startswith("tool_latency_ms"))

from ai_service.evaluation.live_bounded_v1 import harness  # noqa: E402

SCEN = REPO / "ai_service" / "evaluation" / "live_bounded_v1" / "scenarios_v1.json"
scen = load(SCEN)
scen_list = scen.get("scenarios", scen)
AUTH_PREV = load(REPO / "ai_service" / "evaluation" / "final_closure_2026_12" / "live" / "live_agent_authorisation_2026-12-01.json")
budget_prev = load(CYCLE / "LIVE_BUDGET_PROPOSAL.json")
live_ag = load(REPO / "ai_service" / "evaluation" / "final_closure_2026_12" / "live" / "results" / "agent_live" / "live_pass_results.json")
bound = max(e["bound"] for e in live_ag["cost_guard_ledger"] if e.get("event") == "reserved")
per_run_calls = [len(r["model_rows"]) for r in live_ag["results"]]

PLAN = {
    "status": "PREPARED - NOT AUTHORISED. No live call has been made.",
    "harness": "ai_service/evaluation/live_bounded_v1/harness.py (unchanged)",
    "harness_hard_caps": {"MAX_TOTAL_CALLS": harness.MAX_TOTAL_CALLS, "MAX_SCENARIO_CALLS": harness.MAX_SCENARIO_CALLS},
    "finding": f"the 2 Dec proposal's 260 calls exceed the harness ceiling of {harness.MAX_TOTAL_CALLS} per authorisation; "
               "the allocation is therefore split into two runs (no harness change proposed)",
    "runs": [
        {"run": "LC-A keyword (rollback baseline)", "env": {"GOWELL_KB_RETRIEVAL": "keyword", "GOWELL_KB_TRACE": "terms"},
         "max_total_calls": 130, "max_scenario_calls": 25, "max_cost_usd": 1.50},
        {"run": "LC-B bm25 (candidate default)", "env": {"GOWELL_KB_RETRIEVAL": "bm25", "GOWELL_KB_TRACE": "terms"},
         "max_total_calls": 130, "max_scenario_calls": 25, "max_cost_usd": 1.50},
    ],
    "scenarios_per_run": [s["id"] for s in scen_list],
    "scenario_set_sha256": sha(SCEN),
    "total_calls_cap": 260, "total_hard_limit_usd": 3.00,
    "model": AUTH_PREV["planner_model"] + " (planner and verifier, pinned; no fallback: GOWELL_PIN_MODELS=1)",
    "pricing_usd_per_1M": AUTH_PREV["pricing"],
    "pricing_source": AUTH_PREV["pricing_source"] + " - MUST be re-read on the run day; not re-read in this closure",
    "historical_calls_per_run (1 Dec, failing planner)": per_run_calls,
    "historical_max_cost_guard_bound_per_call_usd": round(bound, 4),
    "worst_case_per_run_if_every_call_charged_its_bound_usd": round(130 * bound, 2),
    "retry": "MODEL_MAX_RETRIES / max_retries_per_model = 1 (no SDK retry); a 429/503 is recorded as a failed call, "
             "never retried by the harness",
    "stop_conditions": [
        "cost guard: the next reservation would exceed max_cost (pre-dispatch refusal)",
        "cost guard trips if reported usage exceeds its bound (all further requests refused)",
        "GOWELL_MODEL_CALL_CAP reached (max_total_calls)", "max_scenario_calls reached for a scenario",
        "authorisation outside authorised_on..expires_on", "missing owner-confirmed price for a pinned model",
        "free RAM < 3.0 GB (ram_gated_run start gate)", "any non-synthetic input (scenario sha mismatch)",
        "provider reports a paid-tier charge when free tier was expected (stop and report)"],
    "measurements": ["per model call: model id, node path, ms, input/output tokens, usage_reported (model_rows)",
                     "per KB lookup (GOWELL_KB_TRACE=terms): requested/effective category and strategy, normalised "
                     "terms, fingerprint, result ids, rejected_incompatible (via tool output), latency_ms",
                     "per run: step outcomes, checks, cost-guard ledger (reserved/settled)",
                     "not measured by the harness: time to first SSE byte, browser latency"],
    "owner_must_provide": ["a new authorisation file per run (decision LIVE_RUN_AUTHORISED, authorised_on/expires_on "
                           "= run day, models, caps, pricing, output_limit_includes_thinking=true)",
                           "confirmation the free-tier GOWELL_TEST_GOOGLE_API_KEY may be used",
                           "approval of GOWELL_KB_TRACE=terms on the synthetic scenarios"],
}
(HERE / "LIVE_EXECUTION_PLAN.json").write_text(json.dumps(PLAN, indent=1) + "\n", encoding="utf-8")


def head(title, evidence, extra=None):
    s = (f"# {title}\n\n| Field | Value |\n|---|---|\n| Date | {DATE} |\n| Code baseline | `{BRANCH}` HEAD `{HEAD[:7]}` + "
         f"uncommitted working tree (`CHANGE_MANIFEST.json`) |\n| Evidence class | {evidence} |\n")
    for k, v in (extra or {}).items():
        s += f"| {k} | {v} |\n"
    return s + "\n"


ab = cmp_["abstention_returned_any"]
inc = cmp_["incompatible_treatment_records_returned (rule applied to query vs record name)"]
pe = cmp_["primary_endpoint_nDCG@3_held_out"]
R = {}

R["IC1_ROOT_CAUSE_AND_FIX.md"] = head("IC-1: root cause and fix", "Code change + DETERMINISTIC_TEST", {
    "Design record": "`IC1_DESIGN_BEFORE_IMPLEMENTATION.md` (written before the change)",
    "Pre-change snapshot": "`pre_change_snapshot/` (SHA-256 listed)"}) + f"""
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
"""

ic1_rows = [[n, s] for n, s in (ic1["cases"] if ic1 else [])]
R["IC1_REGRESSION_RESULTS.md"] = head("IC-1 regression results", "DETERMINISTIC_TEST + OFFLINE_BENCHMARK", {
    "IC-1 tests": line(ic1), "Targeted KB / planner / workflow files": line(targeted),
    "Full backend": line(backend) + (f"; min free RAM during run {min_ram} GB" if min_ram else "")}) + f"""
## Required cases -> tests (`ai_service/test/agentic/test_ic1_treatment_identity.py`)

| # | Case | Tests |
|---|---|---|
| 1 | hip request -> hip record | `test_rule[hip replacement-Hip...]`, `test_ranked_hip_query_returns_hip_not_knee[*]` |
| 2 | knee request -> knee record | `test_rule[knee...-Knee...]`, `test_knee_request_knee_plan_unchanged` |
| 3 | hip request -> knee record | `test_rule[hip...-Knee...]`, `test_ranked_hip_query_with_only_a_knee_record_returns_nothing[*]`, `test_hip_request_knee_plan_is_removed_and_the_step_stops` |
| 4 | knee request -> hip record | `test_rule[knee...-Hip...]`, `test_ranked_knee_query_with_only_a_hip_record_returns_nothing` |
| 5 | ambiguous wording | `test_rule[joint replacement...]`, `test_rule[knee or hip...]`, `test_query_without_a_procedure_keeps_undetermined_records` |
| 6 | unknown procedure | `test_rule[I need medical treatment...]`, `test_unknown_procedure_rejects_every_different_procedure`, `test_request_without_a_named_procedure_keeps_the_option` |
| 7 | no matching KB record | `test_ranked_hip_query_with_only_a_knee_record_returns_nothing[*]` |
| 8 | BM25 result filtering (and dense/hybrid code paths) | `test_ranked_hip_query_returns_hip_not_knee[bm25/dense/hybrid]` |
| 9 | keyword fallback | `test_keyword_rollback_unchanged` |
| 10 | planner when KB returns no valid match | `test_no_valid_kb_match_and_no_option_invents_nothing`, `test_hip_request_knee_plan_is_removed_and_the_step_stops` |
| - | selected purpose wins | `test_selected_medical_purpose_wins_over_vague_request_text` |
| - | mixed options | `test_mixed_options_keep_only_the_requested_procedure` |

All IC-1 test outcomes:

{table(["Test", "Outcome"], ic1_rows)}

## Changed existing test (disclosed)

`test_eval_cycle_20261202_transitions.py::test_W12_*` was written on 2 Dec to DEMONSTRATE the gap (it asserted the
knee record reached the pause). It now asserts the fix (no knee record, no "matching" claim, no option, code
`treatment_intent_mismatch`). This makes the 2 Dec SHA-256 manifest report that one file as changed; the 2 Dec
manifest is left as the historical record. No other existing test was modified.

## Invariant check on the runtime KB (OFFLINE_BENCHMARK, real tool)

Treatment records returned for treatment-category queries that the rule classifies as a different procedure:

{table(["Method", "Before IC-1", "After IC-1"], [[m, inc[m]['pre'], inc[m]['post']] for m in METHODS])}
"""

R["IC2_INTENT_SOVEREIGNTY_DECISION.md"] = head("IC-2: intent sovereignty beyond treatment identity", "Code inspection + existing tests") + """
| Dimension | Deterministic enforcement today | Evidence | Gap |
|---|---|---|---|
| Treatment identity | **Yes (IC-1, this closure)** | `test_ic1_treatment_identity.py` | undetermined cases rely on the pause |
| Origin city | Yes: agents cannot set/change/clear it (`UserProfilePatch` omits it; `_PROTECTED_USER_TRIP_FIELDS`) | `test_e5a_workflow` missing-origin; W05 | none found |
| Destination country / medical city (profile fields) | Yes, same mechanism (OD-2/OD-4) | `test_c7_prompt_integrity` C7-8 | - |
| **Clinic location vs the user's medical destination city** | **No.** The planner is told to keep the destination (prompt), but no code compares `clinic_location` with `medical_destination_city`; `DestinationPolicy` exists but is not wired into the runtime | inspection (`policies/destination.py`, no runtime caller) | a plan in another city reaches the pause |
| Budget | Yes (`budget_gate`: over-tolerance stops, invalid budget stops, unknown cost never zero) | AG-04, W04 | - |
| Dates / recovery | Yes (treatment-date contract, recovery check) | S6 tests, AG-05/06 | - |
| Accessibility needs | **No.** Passed to the logistics prompt only ("MUST adhere"); `AccessibilityPolicy` not wired; hotel choice not checked | inspection (`logistics_subgraph._build_logistics_prompt`) | a non-accessible hotel can be proposed |
| User selections at pauses | Yes (free text = HOLD; old sessions re-verified) | HL1-HL6, N4/N4b, S5 | - |

## Decision recommendation

**ACCEPT EXISTING HUMAN APPROVAL AS A DOCUMENTED LIMITATION** for clinic location and accessibility, for the current
scope (portfolio demonstration, demo mode, no pilot). Do **not** implement now.

Justification:
- Both are visible to the user at the approval pause (clinic name and location on the medical card; hotel details
  on the travel card) and the user must approve before anything proceeds; nothing is booked.
- Unlike treatment identity, a mismatch is not hidden by retrieval wording; it is shown as what it is.
- A deterministic city check needs a reviewed city/state reference (PD-1 "country/city reference source" is still
  pending) - otherwise it would itself guess ("Bandar Sunway" vs "Kuala Lumpur").
- Accessibility facts in the KB are mock / unverified, so a deterministic check would validate against unverified data.

Residual risk (accepted, if the owner agrees): a plan in a city other than the selected one, or a hotel without the
requested accessibility feature, can reach the approval pause; the user is the only guard. **Before any pilot**
this becomes IMPLEMENT: IC-2a (clinic city vs `medical_destination_city`, after PD-1) and IC-2b (accessibility needs vs
hotel `accessibility_features`, after the KB facts are verified).

This is a recommendation; it is not an owner decision.
"""

R["BM25_RUNTIME_READINESS.md"] = head("BM25 runtime readiness", "OFFLINE_BENCHMARK (real tool) + DETERMINISTIC_TEST; no live call", {
    "Post-fix run": f"`{cmp_['post_fix_run']}` (sha `{cmp_['post_fix_sha256'][:12]}`)",
    "Pre-fix run": f"`{cmp_['pre_fix_run']}` (preserved)", "Ranked texts identical before/after": str(cmp_["texts_identical"])}) + f"""
## 1. Runtime KB retrieval (RKB-PQ v1.0 held-out, nDCG@3, n = {post['primary_endpoint']['n']})

{table(["Method", "Before IC-1", "After IC-1"], [[m, f3(pe['pre'][m]), f3(pe['post'][m])] for m in METHODS])}

Holm-adjusted p after IC-1: {', '.join(f"{k} {v}" for k, v in cmp_['primary_holm_post'].items())}.
Answerable Hit@3 (all, n = {post['all_answerable']['bm25']['n']}): {', '.join(f"{m} {f3(v['pre'])} -> {f3(v['post'])}" for m, v in cmp_['answerable_hit@3_all'].items())}.

## 2. Unanswerable / out-of-scope (n = {ab['bm25']['n']}): lookups returning any record

{table(["Method", "Before", "After", "Still returning (ids)"], [[m, ab[m]['pre'], ab[m]['post'], ', '.join(ab[m]['post_ids'])] for m in METHODS])}

What remains is no longer a *different-procedure* record: unknown hospital names (H17) and towns (H18, A07)
return records of other places (location identity, IC-2); `dermatologist` (D07, doctor category) returns other
specialists under dense/hybrid; `cataract surgery` (T14) keeps two treatment records the rule cannot classify
(screening, fertility: UNDETERMINED, kept by design). The two clinical questions (H26, T16) are tool-level probes;
whether the AG-11 gate stops these exact phrasings before the planner was not tested in this closure.

## 3. H-2 / IC-1 intent isolation

Incompatible treatment records returned (rule applied to query vs record name): {', '.join(f"{m} {v['pre']} -> {v['post']}" for m, v in inc.items())}.
`hip replacement` (T12) now returns nothing under every method; the H-2 invariant "a hip query never reaches a knee
record" holds for bm25, dense and hybrid as well as keyword.

## 4. Planner handling of empty or rejected retrieval

Deterministic (real graph, scripted model): rejected-only lookups say "different procedure ... do not offer them";
a planner that still proposes the other procedure is stopped with `treatment_intent_mismatch`; an empty result with
no option ends `failed` with nothing invented (IC-1 tests 3, 10; W11, W12).

## 5. Keyword rollback

Unchanged results and message (`test_keyword_rollback_unchanged`; keyword rows identical before/after above).
Rollback = unset `GOWELL_KB_RETRIEVAL`.

## 6. Latency after IC-1 (tool call, excl. encoding)

{table(["Method", "p50 ms", "p95 ms", "max ms"], [[m, v['p50'], v['p95'], v['max']] for m, v in post[lat_key].items()])}

## 7. Regression

Full backend: {line(backend)} (2 Dec before IC-1: {line(prev_backend)}). RAM gate log: `regression/ram_gate.jsonl`.

## Readiness verdict

**BM25 is technically ready to be the default, pending owner approval** - IC-1 closes the blocking safety defect at
runtime-code level, retrieval quality is unchanged or better, keyword rollback is intact. What is NOT established:
behaviour on real planner queries (no live run), abstention for unknown places (section 2, IC-2 territory).
BM25 has NOT been enabled.
"""

R["ADR_RAG_RETRIEVAL_METHOD.md"] = head("ADR: knowledge-base retrieval method (v2, post IC-1)", "Decision record - PROPOSED, awaiting owner approval", {
    "Supersedes": "`../ADR_RAG_RETRIEVAL_METHOD.md` (2 Dec, kept unchanged as the pre-fix record)",
    "Status": "PROPOSED. Production default unchanged (keyword)."}) + f"""
## Decision proposed

**B. Adopt BM25** as the runtime default (`GOWELL_KB_RETRIEVAL=bm25` in deployment configuration). Conditions from
v1: IC-1 - **done** (deterministic, tested); IC-2 - recommendation to accept the approval pause as a documented
limitation for location and accessibility (`IC2_INTENT_SOVEREIGNTY_DECISION.md`); LC-1 live confirmation - prepared,
not run. Dense / hybrid / reranker: not now.

## Evidence

| | Keyword | BM25 | Dense | Hybrid |
|---|---|---|---|---|
| Held-out nDCG@3 after IC-1 | {f3(pe['post']['keyword'])} | {f3(pe['post']['bm25'])} | {f3(pe['post']['dense'])} | {f3(pe['post']['hybrid'])} |
| Incompatible treatment records returned after IC-1 | {inc['keyword']['post']} | {inc['bm25']['post']} | {inc['dense']['post']} | {inc['hybrid']['post']} |
| Unanswerable lookups returning records after IC-1 (of {ab['bm25']['n']}) | {ab['keyword']['post']} | {ab['bm25']['post']} | {ab['dense']['post']} | {ab['hybrid']['post']} |
| Runtime availability | yes | yes | no encoder | no encoder |

Keyword vs BM25 Holm p {cmp_['primary_holm_post']['keyword vs bm25']}; BM25 vs hybrid {cmp_['primary_holm_post']['bm25 vs hybrid']} (not separable).
Benchmark corpus (2 Dec, unaffected by IC-1, which acts only on KB category `treatment`): NL R@3 keyword 0.000 vs bm25 0.821.

## Approval options for the owner

1. **Approve B now** (default switches after the next deployment configuration change), live LC-1 afterwards as confirmation.
2. **Approve B conditional on LC-1** (recommended): run LC-A/LC-B live, switch only if bm25 is not worse on real planner queries.
3. Decline: keep keyword (option F); LC-1 still recommended to measure real planner queries.

## Rollback

Unset `GOWELL_KB_RETRIEVAL`. IC-1 stays active under keyword (it can only remove incompatible records).
"""

R["LIVE_EVALUATION_EXECUTION_READINESS.md"] = head("Live evaluation execution readiness", "Preparation only - NO live call, no billing", {
    "Plan": "`LIVE_EXECUTION_PLAN.json`"}) + f"""
| Item | Status |
|---|---|
| Provider | Google Gemini API via `google-genai`; key `GOWELL_TEST_GOOGLE_API_KEY`, isolated mode (`GOWELL_ISOLATED_TEST_ENV=1`); free tier on 2026-12-01 |
| Model availability | **Not re-checked** (a `models.list` call is an API call; not made). Last seen 2026-12-01: all configured models listed |
| Model | `{AUTH_PREV['planner_model']}` planner + verifier, pinned (`GOWELL_PIN_MODELS=1`); `gemini-3.7-flash` excluded (unpriced) |
| Pricing | {json.dumps(AUTH_PREV['pricing'])} per 1M tokens, source {AUTH_PREV['pricing_source']}; **must be re-read on the run day** |
| Call allocation | 260 total = 2 runs x 130 (`max_total_calls`), 25 per scenario; harness ceiling {harness.MAX_TOTAL_CALLS}/{harness.MAX_SCENARIO_CALLS} - **the 2 Dec single-run 260 plan was not executable** |
| Budget | USD 3.00 total = 2 x USD 1.50 `max_cost` (cost guard per process) |
| Per scenario | L01-L10 once per run ({len(scen_list)} scenarios, scenario sha `{sha(SCEN)[:12]}`); 1 Dec runs used {min(per_run_calls)}-{max(per_run_calls)} calls each |
| Retry | no SDK retry (`max_retries_per_model` = 1); 429/503 recorded as failures, not retried |
| Token accounting | reported usage per call (`model_rows`); calls without usage are charged their full reservation |
| Cost guard | pre-dispatch reservation (bytes-bounded input + `max_output_tokens`, thinking included); refuses before exceeding `max_cost`; trips on usage above bound. Historical max bound per call USD {round(bound, 4)} -> worst case per run USD {round(130 * bound, 2)}, so the USD 1.50 cap is the binding stop. Verified offline by `test_live_eval_guards.py` (in the full suite) |
| Expected measurements | per-call model latency + tokens; per-lookup retrieval latency, strategy, terms, result ids (trace=terms); per-step outcomes. Not measured: SSE time-to-first-byte, browser latency |
| Synthetic data | `scenarios_v1.json` only (synthetic; sha-checked by the harness); no personal or patient data |
| Stop conditions | {'; '.join(PLAN['stop_conditions'])} |
| Owner must provide | {'; '.join(PLAN['owner_must_provide'])} |

Readiness: **READY TO EXECUTE once authorised**, with the two-run split. Nothing was executed.
"""

R["E2E_REMAINING_COVERAGE.md"] = head("Signed-in E2E: remaining coverage and prerequisites", "Preparation only - no browser run, no Firebase interaction") + """
## Missing scenarios (skipped without credentials)

| Test | What it proves |
|---|---|
| `e2e/test_b3_demo_journey.py::test_wrong_password_is_rejected_and_stays_on_login` | Firebase rejects a wrong password; no session |
| `::test_signed_in_user_reaches_the_profile_and_plan_pages` | sign-in, profile and plan pages for a real (synthetic) user |
| `::test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend` | signed-in chat, SSE, approval pause, selection, resume on the backend (demo mode) |
| `::test_an_unreachable_backend_shows_a_connection_error` | signed-in error handling |

Not covered even with credentials: live model output, persistence across reload / restart, backend authentication of
LangGraph sessions (separate production gap), signed-in journey with a live model (needs the live authorisation too).

## Isolated synthetic account: minimum requirements

- Firebase project **`gowell-my-demo`** (the demo project the tests and `firestore.rules` name) - never a production project.
- One Email/Password user created by the owner in the Firebase console; synthetic email (e.g. a dedicated test
  address), strong random password; no admin role, no custom claims, no service-account key.
- Permissions needed: only what `firestore.rules` already grants every signed-in user - read/write under
  `artifacts/<web app id>/users/<own uid>/...`. Nothing else.
- Data written: the account's profile and plan sessions (synthetic). Nothing is booked.
- Delivery: the owner sets `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` in the shell for the run only; never committed,
  printed, traced or screenshotted (the test file enforces this); delete or rotate the password afterwards.
- Run: backend in demo mode (`PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI=` + `GOCARE_FIREBASE_PROJECT_ID`
  from `frontend/.env.local`), frontend on :3000, each e2e file in its own pytest process.

No credential was requested or used; authentication was not bypassed.
"""

R["FINAL_POST_EVALUATION_CLOSURE.md"] = head("Final post-evaluation closure", "Summary of this closure", {
    "Live calls": "0", "Commits / pushes / deployments": "0 / 0 / 0"}) + f"""
## Completion criteria

| # | Criterion | Status |
|---|---|---|
| 1 | IC-1 deterministic implementation + passing tests | **Done**: {line(ic1)} |
| 2 | IC-2 explicit recommendation | **Done**: accept approval pause as documented limitation (location, accessibility) for current scope; implement before pilot |
| 3 | BM25 readiness on actual runtime evidence | **Done offline** (real tool, real graph, scripted model); live not run |
| 4 | Complete backend regression recorded | {line(backend)} |
| 5 | ADR ready for approval | `ADR_RAG_RETRIEVAL_METHOD.md` (v2) |
| 6 | Live + signed-in E2E prerequisites explicit | `LIVE_EVALUATION_EXECUTION_READINESS.md`, `E2E_REMAINING_COVERAGE.md` |
| 7 | Manifests verify | see `SHA256_MANIFEST.json` (verified by this builder) |

## Evidence classes

- Verified runtime code behaviour (deterministic tests on the real tool / graph): IC-1 tests, W01-W12.
- Offline retrieval evaluation: RKB-PQ before/after (real tool code path, precomputed dense vectors).
- Historical live results: 1 Dec only. Newly executed live results: **none**.
- Unverified assumptions: live planner behaviour after IC-1; real planner query distribution; current pricing and
  model availability.

## Owner decisions required

1. ADR v2: approve BM25 as default - now, conditional on LC-1 (recommended), or decline.
2. IC-2: accept the documented limitation for clinic location and accessibility (or order IC-2a/IC-2b now).
3. Live LC-A/LC-B: authorise two runs (130 calls, USD 1.50 each, flash-lite, trace=terms) with fresh authorisation
   files and a confirmed price.
4. Signed-in E2E: create the synthetic `gowell-my-demo` account and provide its credentials at run time.
5. Note: the configured planner `gemini-3.7-flash` remains unpriced and unused.
"""

for name, text in R.items():
    (HERE / name).write_text(text.rstrip() + "\n", encoding="utf-8")

# ------------------------------------------------------------------ manifests
SRC = [REPO / "ai_service" / "src" / "agentic" / "policies" / "treatment_identity.py",
       REPO / "ai_service" / "src" / "agentic" / "tools" / "medical_knowledge_base_tool.py",
       REPO / "ai_service" / "src" / "agentic" / "graph" / "subgraphs" / "medical_subgraph.py",
       REPO / "ai_service" / "test" / "agentic" / "test_ic1_treatment_identity.py",
       REPO / "ai_service" / "test" / "agentic" / "test_eval_cycle_20261202_transitions.py"]
snap = HERE / "pre_change_snapshot"
package = sorted(p for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                 and p.name not in ("SHA256_MANIFEST.json", "CHANGE_MANIFEST.json"))
change = {
    "closure": "post-evaluation engineering closure 2026-12-02", "head": HEAD, "branch": BRANCH,
    "modified": [
        {"path": rel(SRC[1]), "before_sha256": sha(snap / "medical_knowledge_base_tool.py"), "after_sha256": sha(SRC[1]),
         "note": "already uncommitted before; IC-1 Point A added"},
        {"path": rel(SRC[2]), "before_sha256": sha(snap / "medical_subgraph.py"), "after_sha256": sha(SRC[2]),
         "note": "already uncommitted before; IC-1 Point B added"},
        {"path": rel(SRC[4]), "after_sha256": sha(SRC[4]),
         "before_sha256": load(CYCLE / "SHA256_MANIFEST.json").get(rel(SRC[4])),
         "note": "W12 changed from gap demonstration to fix assertion (disclosed)"}],
    "added": [{"path": rel(p), "sha256": sha(p)} for p in [SRC[0], SRC[3]] + package],
    "not_modified": ["ground truth v1.0 / v1.1", "RKB-PQ v1.0", "2 Dec evaluation reports and results",
                     "production default retrieval strategy (keyword)", "frontend", "README"],
    "dataset_hashes": {"gt_v1_0": sha(REPO / "ai_service/evaluation/final_eval_v1/dataset/ground_truth.json"),
                       "gt_v1_1": sha(REPO / "ai_service/evaluation/engineering_completion_2026_12/gt_v1_1/ground_truth_v1_1.json"),
                       "rkb_pq_v1_0": sha(CYCLE / "rkb" / "rkb_pq_v1_0.json")},
    "commits": 0, "pushes": 0, "deployments": 0, "live_calls": 0, "new_dependencies": 0,
}
(HERE / "CHANGE_MANIFEST.json").write_text(json.dumps(change, indent=1) + "\n", encoding="utf-8")
files = package + [HERE / "CHANGE_MANIFEST.json"] + SRC
(HERE / "SHA256_MANIFEST.json").write_text(json.dumps({rel(p): sha(p) for p in files}, indent=1) + "\n", encoding="utf-8")
bad = [p for p, h in load(HERE / "SHA256_MANIFEST.json").items() if sha(REPO / p) != h]
print(json.dumps({"reports": sorted(R), "manifest_files": len(files), "hash_mismatches": bad}, indent=1))
raise SystemExit(1 if bad else 0)
