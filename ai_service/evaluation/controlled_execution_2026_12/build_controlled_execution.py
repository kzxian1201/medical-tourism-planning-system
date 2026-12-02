"""Render the controlled-execution packages (2026-12-02) from machine-readable results.

  .venv/Scripts/python.exe -m ai_service.evaluation.controlled_execution_2026_12.build_controlled_execution

Writes:
  ai_service/evaluation/live_llm_preparation_2026_12/            (Workstream A - preparation only)
  ai_service/evaluation/firebase_signed_in_e2e_preparation_2026_12/  (Workstream B - preparation only)
  ai_service/evaluation/rag_bm25_runtime_switch_2026_12/         (Workstream C - implemented)
  ai_service/evaluation/controlled_execution_2026_12/CONTROLLED_EXECUTION_FINAL_REPORT.md + SHA256SUMS.txt
Numbers are read from result files; nothing is executed against any external service.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent
REPO = EVAL.parents[1]
A = EVAL / "live_llm_preparation_2026_12"
B = EVAL / "firebase_signed_in_e2e_preparation_2026_12"
C = EVAL / "rag_bm25_runtime_switch_2026_12"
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


def head(title, evidence, extra=None):
    s = (f"# {title}\n\n| Field | Value |\n|---|---|\n| Date | {DATE} |\n| Code baseline | `{BRANCH}` HEAD `{HEAD[:7]}` "
         f"+ uncommitted working tree |\n| Evidence class | {evidence} |\n")
    for k, v in (extra or {}).items():
        s += f"| {k} | {v} |\n"
    return s + "\n"


HEAD, BRANCH = git("rev-parse", "HEAD"), git("rev-parse", "--abbrev-ref", "HEAD")
from ai_service.evaluation.live_bounded_v1 import harness  # noqa: E402
from ai_service.src.agentic.config import AppConfig  # noqa: E402
from ai_service.src.agentic.tools import kb_retrieval as kr  # noqa: E402

caps = load(A / "sources" / "official_model_capabilities_2026-12-02.json")
scen_path = REPO / "ai_service/evaluation/live_bounded_v1/scenarios_v1.json"
scen = load(scen_path)
planned = harness.planned_runs(scen)
la = load(REPO / "ai_service/evaluation/final_closure_2026_12/live/results/agent_live/live_pass_results.json")
reserved = [e for e in la["cost_guard_ledger"] if e.get("event") == "reserved"]
in_bound = max(e["in_token_bound"] for e in reserved)
out_bound = max(e["out_token_bound"] for e in reserved)
rows_m = [m for r in la["results"] for m in r["model_rows"]]
ins = sorted(m["input_tokens"] for m in rows_m if m.get("input_tokens"))
outs = sorted(m["output_tokens"] for m in rows_m if m.get("output_tokens") is not None)
calls_per_run = [(r["scenario"], r["repeat"], len(r["model_rows"])) for r in la["results"]]
cfg = AppConfig.from_env()
SEL = C / "results"
lookup = load(SEL / "lookup_dataset_keyword_vs_bm25.json")
rag_final = load(EVAL / "engineering_completion_2026_12/final_engineering_closure/rag/results/final_rag_summary.json")
j = {k: junit(SEL / f"junit_{k}.xml") for k in ("selection", "ic1_ic2", "rag_kb", "auth", "e5a")}
be_first = junit(C / "regression" / "backend_junit.xml")
be_second = junit(C / "regression" / "backend_second_junit.xml")
be_final = junit(C / "regression" / "backend_final_junit.xml")
ram = [json.loads(l) for l in (C / "regression" / "ram_gate.jsonl").read_text().splitlines() if l.strip()]
ram_min = min(v for e in ram for k, v in e.items() if k in ("first_gb", "final_gb", "min_free_gb_during_run")
              and isinstance(v, (int, float)))
final_ok = bool(be_final) and be_final["failures"] + be_final["errors"] == 0


def price(model):
    return caps["models"][model]["price_usd_per_1M"]


def budget(model, calls):
    p = price(model)
    bound = (in_bound * p["input"] + out_bound * p["output_incl_thinking"]) / 1e6
    expected = (ins[len(ins) // 2] * p["input"] + outs[-1] * p["output_incl_thinking"]) / 1e6
    return {"per_call_bound": round(bound, 4), "worst_case_uncapped": round(calls * bound, 2),
            "expected_per_call": round(expected, 5), "expected_run": round(calls * expected, 3)}


B_LITE, B_38 = budget("gemini-3.5-flash-lite", 130), budget("gemini-3.8-flash", 130)
live_cmd = harness.live_command("<authorisation file>", "<output dir>", "<ram gate log>")
CANDIDATE = "gemini-3.5-flash-lite"
ALT = "gemini-3.8-flash"

# =============================================================== Workstream A
RA = {}
RA["MODEL_COMPATIBILITY_MATRIX.md"] = head("Model compatibility matrix", "Official documentation (read 2026-12-02) + code inspection + historical live record; NO live call") + f"""
{table(["Dimension", "gemini-3.5-flash-lite (historical candidate)", "gemini-3.8-flash (recommended alternative)", "gemini-3.7-flash (configured default)"], [
    ["Model ID / availability", "listed, Stable - **Verified (docs)**; availability to the test key: Unverified (needs an API call)", "listed, Stable - **Verified (docs)**; key availability Unverified", "**Unavailable** - not on the official models page"],
    ["API compatibility", "Gemini API via `langchain-google-genai==4.2.0` / `google-genai==1.59.0` (`utils/models_factory._load_gemini`); 1 Dec live calls succeeded - **Pass (historical)**", "same SDK path - **Unverified** (never called)", "n/a"],
    ["Structured output", "supported (docs) - Pass alone", "supported (docs)", "n/a"],
    ["Tool calling", "supported (docs); 18 tool calls observed live on 1 Dec - **Pass (historical)**", "supported (docs) - Unverified in project", "n/a"],
    ["Structured output **combined with** tool calling (how the planners call the model: `create_agent(tools=..., response_format=ProviderStrategy(...))`)", "**Unverified** - docs name the combination (Preview) for Gemini 3 series 'such as gemini-3.8-flash'; this model is not named; no valid structured plan was produced live on 1 Dec", "**Documented (Preview)** - named explicitly; Unverified in project", "n/a"],
    ["Context window", f"{caps['models'][CANDIDATE]['input_token_limit']:,} in / {caps['models'][CANDIDATE]['output_token_limit']:,} out (docs)", "not transcribed", "n/a"],
    ["Planner suitability", "docs: 'optimized for ... subagent tasks and document parsing'; multi-step planner use unproven; combined capability unverified", "newest Stable Flash; combined capability documented", "n/a"],
    ["Pricing (USD / 1M, paid tier)", f"{price(CANDIDATE)['input']} in / {price(CANDIDATE)['output_incl_thinking']} out incl. thinking; free tier listed (docs, 2026-12-02)", f"{price(ALT)['input']} in / {price(ALT)['output_incl_thinking']} out until 2026-12-31 (docs)", "not listed"],
    ["Rate limits / quotas", "free-tier RPM/TPM/RPD **not stated** on the public page (AI Studio project page not read); 1 Dec saw 429s on free tier", "not stated", "n/a"],
    ["Token measurement", "provider `usage_metadata` per call -> harness `model_rows` (input/output tokens, `usage_reported`); cost guard reconciles reported usage", "same", "n/a"],
    ["Timeout / retry", f"request timeout {cfg.models.request_timeout_seconds:.0f} s (`MODEL_REQUEST_TIMEOUT`); verifier {cfg.models.verifier_timeout_seconds:.0f} s; SDK `max_retries` = 1 attempt (`GEMINI_SDK_ATTEMPTS`); `max_retries_per_model` = {cfg.models.max_retries_per_model}; graph bounded retry for transient failures only", "same", "n/a"],
    ["Budget enforcement", "`cost_guard.py` pre-dispatch reservation (`GOWELL_MAX_COST`), `GOWELL_MODEL_CALL_CAP`, `GOWELL_PIN_MODELS=1`; harness authorisation validation", "same", "n/a"],
])}

**Overall: NOT PASS for either model.** For `{CANDIDATE}` the mandatory planner capability (structured output combined with
function calling in one request) is UNVERIFIED. For `{ALT}` it is documented (Preview) but never exercised in this project.
Recommendation (not an owner decision): run the live experiment with `{ALT}`, or first a minimal smoke of the combined
capability with the chosen model, before the full experiment. `config.py` model ids were not changed.
"""

RA["LIVE_EVALUATION_EXECUTION_PLAN.md"] = head("Live evaluation execution plan", "Plan only - NOT EXECUTED") + f"""
## Code paths exercised (unchanged harness `ai_service/evaluation/live_bounded_v1/harness.py`)

`harness.LIVE_TEST` (pytest) -> real FastAPI app (`main.py`, demo mode OFF, isolated env) -> real graph -> real medical
planner (`create_medical_agent`: tools = medical KB tool, ToolCallLimit 6, `ProviderStrategy(MedicalPlanningOutput)`),
travel planner + verifier (LLM), logistics planner; external travel tools stubbed by `stub_tools.py`; the KB tool is
real and local; cost guard callback on every chat-model call.

## Scenario-to-run mapping (scenario sha `{sha(scen_path)[:12]}`; {len(planned)} runs per experiment)

{table(["Scenario", "Repeats", "Historical calls/run (1 Dec, failing planner)"], [[s, sum(1 for p in planned if p['scenario'] == s), ', '.join(str(n) for sc, _, n in calls_per_run if sc == s)] for s in dict.fromkeys(p['scenario'] for p in planned)])}

L03/L04 are deterministic guards (0 model calls expected). A complete journey (medical -> travel -> verifier ->
logistics) was never observed live, so its call count is UNKNOWN; the per-scenario cap is {harness.MAX_SCENARIO_CALLS}.

## Coverage check of the 130-call ceiling

Worst-case demand = {len(planned)} runs x {harness.MAX_SCENARIO_CALLS} calls = {len(planned) * harness.MAX_SCENARIO_CALLS} > 130. The ceiling therefore may
truncate an experiment if journeys complete; the harness records unexecuted runs (coverage report) rather than hiding
them. The harness maximum is {harness.MAX_TOTAL_CALLS} per authorisation. Correction to the earlier plan: 130 is not guaranteed to
cover all {len(planned)} runs; either accept recorded truncation, or raise to {harness.MAX_TOTAL_CALLS} (still < worst case).

## Experiments

| | Experiment A | Experiment B |
|---|---|---|
| Retrieval | `GOWELL_KB_RETRIEVAL=keyword` (explicit override) | `GOWELL_KB_RETRIEVAL=bm25` (now also the default) |
| Trace | `GOWELL_KB_TRACE=terms` (synthetic inputs only) | same |
| Calls | `max_total_calls` 130, `max_scenario_calls` 25 | same |
| Cost cap | `max_cost` per authorisation (see budget) | same |
| Output | `ai_service/evaluation/live_llm_runs_<date>/A/` | `.../B/` |

## Metrics the future report must capture

Successful / failed calls; model-call latency p50/p95/max (`model_rows.ms`) separately from end-to-end workflow
latency per run (harness step timings); time to first token: NOT AVAILABLE (non-streaming model calls); input /
output / total tokens; cost from reported usage x official price; cost per successful scenario; planner task success
(valid structured plan); tool-call success (lookups with results, unknown-category corrections); structured-output
validity; constraint violations (IC-1 / IC-2 codes, budget gate); retries (none by design) and failure categories
(429, 503, timeout, tool limit, schema error).
"""

RA["LIVE_EVALUATION_COMMANDS.md"] = head("Live evaluation commands", "Commands only - NOT EXECUTED") + f"""
Prerequisites: two authorisation files written and dated by the owner on the run day (format validated by
`harness.validate_authorisation`: `decision` = LIVE_RUN_AUTHORISED, `authorised_by`, `authorised_on` = `expires_on` =
run day, `planner_model`, `verifier_model`, `max_total_calls` <= {harness.MAX_TOTAL_CALLS}, `max_scenario_calls` <= {harness.MAX_SCENARIO_CALLS},
`max_cost` > 0, `pricing` per model, `output_limit_includes_thinking` = true, `scenario_set_sha256` = `{sha(scen_path)}`).

Environment variables (names only): `GOWELL_TEST_GOOGLE_API_KEY` (in the isolated test credential file the harness
reads; never printed), `GOWELL_KB_RETRIEVAL`, `GOWELL_KB_TRACE`; the harness itself sets `GOWELL_ISOLATED_TEST_ENV`,
`GOWELL_LIVE_EVAL`, `GOWELL_LIVE_EVAL_AUTH`, `GOWELL_LIVE_EVAL_OUT`, `GOWELL_PIN_MODELS`, `GOWELL_MODEL_CALL_CAP`,
`GOWELL_MAX_COST`, `GOWELL_PRICING_JSON`, `GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING`, `PLANNER_MODEL`, `VERIFIER_MODEL`.

Experiment A (from `harness.live_command()`, with the retrieval override):

```
GOWELL_KB_RETRIEVAL=keyword GOWELL_KB_TRACE=terms {live_cmd}
```

Experiment B:

```
GOWELL_KB_RETRIEVAL=bm25 GOWELL_KB_TRACE=terms {live_cmd}
```

Run A, read its coverage and ledger, then B. Never run both at once (RAM gate, rate limits).
"""

RA["LIVE_EVALUATION_BUDGET.md"] = head("Live evaluation budget", "Calculation from official prices (2026-12-02) and the 1 Dec cost-guard ledger - NOT an authorisation") + f"""
Inputs: largest 1 Dec reservation bound {in_bound:,} input tokens / {out_bound:,} output tokens per call (`max_output_tokens`
{cfg.models.planner_max_output_tokens}, thinking included); observed input tokens per call p50 {ins[len(ins) // 2]:,}, observed output tokens max {outs[-1]}.

{table(["Model", "Per-call guard bound", "130 calls, uncapped worst case", "Expected per call", "Expected per 130 calls"], [
    [CANDIDATE, f"USD {B_LITE['per_call_bound']}", f"USD {B_LITE['worst_case_uncapped']}", f"USD {B_LITE['expected_per_call']}", f"USD {B_LITE['expected_run']}"],
    [ALT, f"USD {B_38['per_call_bound']}", f"USD {B_38['worst_case_uncapped']}", f"USD {B_38['expected_per_call']}", f"USD {B_38['expected_run']}"]])}

Because the uncapped worst case exceeds USD 1.50 for both models, the cost guard's `max_cost` (USD 1.50 per experiment,
USD 3.00 total) is the binding stop: the guard refuses any request whose reservation would exceed it, so spend can
never exceed USD 3.00. With `{ALT}` the cap may stop an experiment after roughly {int(1.5 // B_38['per_call_bound'])} worst-case calls (reservations
are released to actual usage after each response, so in practice far more). Expected billed amount: USD 0 if the key is
free tier (to be re-checked on the run day). The proposed USD 3.00 remains a planning ceiling, not an authorisation.
"""

RA["LIVE_EVALUATION_OWNER_APPROVAL_REQUIRED.md"] = head("Owner approval required: live evaluation", "Approval request - nothing executed") + f"""
**Live execution requires separate, explicit owner approval. This package authorises nothing.**

| Item | To approve |
|---|---|
| Model | `{CANDIDATE}` (historical candidate; combined structured output + tools UNVERIFIED) or `{ALT}` (recommended; combination documented as Preview) |
| Calls | Experiment A <= 130, Experiment B <= 130 (harness max {harness.MAX_TOTAL_CALLS} each) |
| Spend cap | USD 1.50 per experiment (`max_cost`), USD 3.00 total; cost guard enforced pre-dispatch |
| Data | synthetic scenarios L01-L10 only; `GOWELL_KB_TRACE=terms` on synthetic inputs |
| Credential | the isolated `GOWELL_TEST_GOOGLE_API_KEY`; confirm free or paid tier |
| Price | re-read the official pricing page on the run day and enter it in both authorisation files |
| Outputs | per-call tokens/latency, traces, scored checks, ledger; report per `LIVE_EVALUATION_EXECUTION_PLAN.md` |
| Containment | pinned model, call caps, cost guard, no retry, RAM gate; stop on any unexpected charge |
"""

RA["LIVE_LLM_PREPARATION_REPORT.md"] = head("Live LLM evaluation preparation", "Preparation only", {
    "Live API calls": "0", "API cost": "USD 0", "LIVE_EVALUATION_STATUS": "PREPARED - NOT EXECUTED"}) + f"""
- Harness, adapters, structured-output and tool paths, timeouts, retry, token accounting, cost guard and caps were
  inspected (see `MODEL_COMPATIBILITY_MATRIX.md`, `LIVE_EVALUATION_EXECUTION_PLAN.md`); nothing was changed in them.
- Official sources were read on {DATE} (`sources/official_model_capabilities_2026-12-02.json`). Findings: the configured
  default `gemini-3.7-flash` is not a listed model; `{CANDIDATE}` lacks documented support for structured output combined
  with tools; `{ALT}` has it (Preview).
- The 130-call ceiling does not guarantee full coverage (worst case {len(planned) * harness.MAX_SCENARIO_CALLS} calls); truncation would be recorded.
- Commands, budget and approval items are in the sibling files. No secret appears in this package.
"""

# =============================================================== Workstream B
SIGNED = [
    ("test_wrong_password_is_rejected_and_stays_on_login", "Firebase rejects a wrong password for the synthetic email; stays on /login", "account email (a real user in the project)"),
    ("test_signed_in_user_reaches_the_profile_and_plan_pages", "sign-in; /profile and /plan load for the signed-in user", "email + password"),
    ("test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend", "signed-in chat over SSE to the demo backend, medical pause, select, hotel select, resume to the logistics pause", "email + password + demo backend"),
    ("test_an_unreachable_backend_shows_a_connection_error", "signed-in user sees a connection error when the backend request is aborted in the browser", "email + password + demo backend"),
]
RB = {}
RB["SIGNED_IN_E2E_TEST_MATRIX.md"] = head("Signed-in E2E test matrix", "Static inspection of `e2e/test_b3_demo_journey.py` - NOT EXECUTED") + table(
    ["Test", "Proves", "Prerequisites"], [[f"`{t}`", p, q] for t, p, q in SIGNED]) + """

All four carry `@needs_account` (skip unless `GOWELL_E2E_EMAIL` and `GOWELL_E2E_PASSWORD` are set). Common prerequisites:
local frontend on :3000 and demo-mode backend on :8000 (journey tests skip unless `/health` reports demo mode with
`gocare-demo-jakarta-kl-knee-v1`), Playwright Chromium (playwright 1.55.0 present in the global Python).
Static compatibility with IC-2: the hotel/medical cards are selected by their `h3` title, which IC-2 did not change;
the new notes are in the card body. Not verified by execution.
"""

RB["FIREBASE_ENVIRONMENT_CHECKLIST.md"] = head("Firebase environment checklist", "Variable names only - no values") + """
No `.env.example` convention exists in the repository, so none was created; existing `.env` / `.env.local` were not
modified or printed.

| Where | Variable | Purpose | Secret? |
|---|---|---|---|
| frontend `frontend/.env.local` | `NEXT_PUBLIC_FIREBASE_API_KEY`, `_AUTH_DOMAIN`, `_PROJECT_ID`, `_STORAGE_BUCKET`, `_MESSAGING_SENDER_ID`, `_APP_ID`, `_MEASUREMENT_ID` | Firebase web SDK config (already present) | public web config, but do not paste into reports |
| frontend | `NEXT_PUBLIC_BACKEND_BASE_URL` | backend URL (http://127.0.0.1:8000 for local) | no |
| backend (shell) | `GOCARE_FIREBASE_PROJECT_ID` | audience/issuer for ID-token verification | no |
| backend (shell) | `GOCARE_DEMO_MODE=1`, `PYTHON_DOTENV_DISABLED=1`, `POSTGRES_URI=` | demo backend, no .env parsing, memory checkpoints | no |
| backend - must NOT be set | `FIREBASE_AUTH_EMULATOR_HOST`, `FIREBASE_CONFIG`, `GOOGLE_APPLICATION_CREDENTIALS` | startup refuses them (`src/auth/settings.REFUSED_VARS`) | - |
| E2E shell | `GOWELL_E2E_EMAIL`, `GOWELL_E2E_PASSWORD` | the synthetic account (owner sets, run only) | **yes - never written anywhere** |
| E2E shell (optional) | `GOWELL_E2E_FRONTEND`, `GOWELL_E2E_BACKEND` | override default URLs | no |

Same-project check (no value printed): the value of `NEXT_PUBLIC_FIREBASE_PROJECT_ID` in `frontend/.env.local` must equal
`GOCARE_FIREBASE_PROJECT_ID` in the backend shell. Verified on 2026-12-02 that the frontend value equals
`gowell-my-demo` (the project named in `firestore.rules`), comparison only.
"""

RB["SYNTHETIC_ACCOUNT_SETUP_GUIDE.md"] = head("Synthetic account setup guide (owner)", "Instructions - nothing performed") + """
1. **Project:** `gowell-my-demo` - the repository's demo project (`firestore.rules` header; frontend config). It is the
   project the demo and tests already target. If you intend a separate test-only project instead: OWNER INPUT REQUIRED
   (and its web config would have to replace the frontend values).
2. **Create the user manually:** Firebase console -> gowell-my-demo -> Authentication -> Users -> Add user. Use a
   dedicated synthetic address you control (e.g. a plus-address of a test mailbox); no real name, no personal data.
3. **Password:** long, random, stored only in your password manager. Never paste it into chat, a report, a commit or `.env`.
4. **Permissions:** none to add. No admin role, no custom claims, no service-account key, no IAM changes. Firestore
   rules already restrict any signed-in user to `artifacts/<web app id>/users/<own uid>/...`.
5. **Local configuration:** in the shell that runs pytest only: `$env:GOWELL_E2E_EMAIL = "<synthetic email>"` and
   `$env:GOWELL_E2E_PASSWORD = "<password>"`.
6. **Same project:** backend started with `GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo`; frontend `.env.local` already
   points at gowell-my-demo (checklist).
7. **No production / personal data:** use only the demo profile the tests type (synthetic Jakarta -> Kuala Lumpur
   persona); nothing is booked; no real patient information.
8. **Cleanup:** Firestore console -> delete `artifacts/<web app id>/users/<synthetic uid>` (profile and sessions the
   tests wrote); Authentication -> delete the user or reset its password; `Remove-Item Env:GOWELL_E2E_*`. The tests
   do not delete their own Firestore documents (verified by inspection); backend sessions are memory-only and vanish
   when the backend stops.
"""

RB["SIGNED_IN_E2E_EXECUTION_COMMANDS.md"] = head("Signed-in E2E execution commands", "Commands only - NOT EXECUTED") + """
```
# terminal 1 - backend (demo mode; scripted agents, no model call)
PYTHON_DOTENV_DISABLED=1 GOCARE_DEMO_MODE=1 POSTGRES_URI= GOCARE_FIREBASE_PROJECT_ID=gowell-my-demo \\
  .venv/Scripts/python.exe -m uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
curl http://127.0.0.1:8000/health        # expect demo_mode true, scenario gocare-demo-jakarta-kl-knee-v1

# terminal 2 - frontend
cd frontend && npx next dev -H 127.0.0.1 -p 3000

# terminal 3 - only the four signed-in tests (credentials set in this shell only)
python -m pytest e2e/test_b3_demo_journey.py -v -p no:cacheprovider -k "wrong_password or signed_in_user_reaches or synthetic_hotel_selection or unreachable_backend" --junitxml=<out>/junit_signed_in.xml
# authentication regression (no account needed; separate process)
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ai_service/test/agentic/test_auth_api.py ai_service/test/agentic/test_thread_isolation.py ai_service/test/agentic/test_final_eval_v1_security.py
```

Reports/screenshots: pytest junit at `<out>`; the B3 file's screenshot/trace artefacts follow its own artefact
folder logic (credentials are never screenshotted per the test's safety rules). Cleanup: stop both servers (backend
sessions are memory-only), then the Firestore/Auth cleanup in the setup guide.
Isolation: the browser network allow-list blocks anything except the local app, Firebase Auth/Firestore and Google
Fonts; Firestore rules confine writes to the synthetic uid, so no other user's data can be touched.
"""

RB["FIREBASE_OWNER_ACTION_REQUIRED.md"] = head("Firebase owner action required", "Owner actions - nothing performed") + """
1. Confirm `gowell-my-demo` is the intended test project (or name another - OWNER INPUT REQUIRED).
2. Create the synthetic user manually (setup guide steps 2-4).
3. Authorise one run of the four signed-in tests with the commands provided.
4. Clean up afterwards (setup guide step 8).
**Signed-in E2E is prepared but NOT EXECUTED.** No account was created, no Firebase project was modified, and no
authentication request with a real account was made.
"""

RB["FIREBASE_SIGNED_IN_E2E_PREPARATION_REPORT.md"] = head("Firebase signed-in E2E preparation", "Preparation only", {
    "Accounts created": "0", "Firebase operations": "0", "Signed-in tests executed": "0"}) + f"""
- Inspected: frontend Firebase initialisation (7 `NEXT_PUBLIC_FIREBASE_*` variables), backend verification
  (`src/auth`: RS256 ID tokens, project audience/issuer, refused emulator/credential variables), `/sessions` and
  `/chat/stream` (router-level `current_identity`), session ownership (`_authorized_session`), the B3 Playwright file
  (allow-list, credential hygiene, demo-mode guard), cleanup behaviour (none in the tests: manual).
- The four blocked tests and their prerequisites: `SIGNED_IN_E2E_TEST_MATRIX.md`.
- Existing authentication evidence is unchanged; re-run today: auth / isolation / security {line(j['auth'])}
  (deterministic, locally signed tokens - not browser E2E).
"""

# =============================================================== Workstream C
ec = rag_final["error_counts"]
summ = lookup["summary"]
st = lookup["not_in_kb_and_ambiguous_status"]
RC = {}
RC["RAG_RUNTIME_DEFAULT_VERIFICATION.md"] = head("RAG runtime default verification", "DETERMINISTIC_TEST on the real runtime path", {
    "Selection tests": line(j["selection"])}) + f"""
## Source of truth

`ai_service/src/agentic/tools/kb_retrieval.py: DEFAULT_STRATEGY = "{kr.DEFAULT_STRATEGY}"`, used by
`strategy_from_env` (unset or unknown -> default; unknown is logged), by the KB tool when the config has no or an
invalid `kb_retrieval`, and by `KnowledgeBaseOutput.retrieval_strategy`. `AppConfig.kb_retrieval` default `"bm25"`,
overridden by `GOWELL_KB_RETRIEVAL` in `AppConfig.from_env()`. Checked: neither the root `.env` nor
`frontend/.env.local` sets `GOWELL_KB_RETRIEVAL` (name count only); no CI workflow, demo or env template sets it.

Current runtime value in this environment: `AppConfig.from_env().kb_retrieval` = `{cfg.kb_retrieval}`.

## Verified (`ai_service/test/agentic/test_bm25_runtime_default.py`)

- unset env -> `AppConfig.kb_retrieval == "bm25"` and the real tool executes bm25 (`retrieval_strategy`, no fallback note);
- a tool built from a config without the attribute executes bm25;
- `GOWELL_KB_RETRIEVAL=keyword` -> keyword executes (rollback), keyword message unchanged;
- trace: configured and effective strategy bm25 (fingerprint mode, no query text);
- the real planner graph (real medical agent + KB tool, scripted model) with the default config runs bm25;
- a BM25 failure (FTS error) is reported FAILED under `bm25`; a missing KB is FAILED under `bm25` - never a silent keyword fallback.

Callers that pass an explicit strategy are unaffected. Three evaluation harnesses that recorded the keyword production
tool now pin `kb_retrieval="keyword"` (`run_kb_lookup_eval.py` via an explicit argument, `agent_arch`, `rag_method_v2`).
The frozen historical RAG v1 / v1.1 / v1.2 scripts (OD-09, hash-checked) were briefly pinned too, which broke their
hash check; they were restored byte-for-byte from the snapshot. Re-running them now requires
`GOWELL_KB_RETRIEVAL=keyword` to reproduce their recorded keyword results.
"""

RC["RAG_SAFETY_REGRESSION_RESULTS.md"] = head("RAG safety regression results", "DETERMINISTIC_TEST (local)") + f"""
{table(["Group", "Command (pytest -q -p no:cacheprovider ...)", "Result"], [
    ["Default selection / override / trace / failure", "`test_bm25_runtime_default.py test_kb_retrieval_integration.py`", line(j['selection'])],
    ["IC-1 + IC-2 (treatment, city, accessibility, evidence status)", "`test_ic1_treatment_identity.py test_ic2_intent_sovereignty.py`", line(j['ic1_ic2'])],
    ["KB tool, H-2, lookup dataset, catalogue, planner path, transitions", "`test_medical_knowledge_base_tool.py test_h2_kb_alias_and_order.py test_data02_deterministic_kb.py test_kb_schema_compat.py test_gap_kb1_record_dates.py test_e4_medical_catalogue.py test_planner_retrieval_runtime_path.py test_eval_cycle_20261202_transitions.py`", line(j['rag_kb'])],
    ["Unknown cost stays unknown; no booking claims; demo workflow", "`test_e5a_workflow.py`", line(j['e5a'])],
    ["Auth / session ownership", "`test_auth_api.py test_thread_isolation.py test_final_eval_v1_security.py`", line(j['auth'])],
    ["Backend full (first run after the switch)", "`pytest` (all)", line(be_first) + (f"; failed: {', '.join(be_first['failed_cases'])}" if be_first and be_first['failed_cases'] else "")],
    ["Backend full (second run)", "`pytest` (all)", line(be_second) + (f"; failed: {', '.join(be_second['failed_cases'])}" if be_second and be_second['failed_cases'] else "")],
    ["Backend full (final)", "`pytest` (all)", line(be_final)],
])}

A second full run failed 1 test: the OD-09 frozen-evidence hash check for `rag_v1_2/run_rag_eval_v1_2.py`, which this
workstream had edited; the v1 / v1.1 / v1.2 scripts were restored byte-for-byte (see the switch report). The first full run's two failures were historical evaluation harnesses that build the production tool without a
strategy and had recorded keyword results (`agent_arch`, `rag_method_v2`); they were pinned to keyword (no scoring
change). Frontend: not affected (no frontend file or frontend-visible payload changed in this workstream; the demo
uses scripted agents and never calls the KB tool) - not re-run; last result 340/340 with tsc/lint/build clean
(final engineering closure, same day). RAM: minimum free {ram_min} GB; gate 3.0 GB respected.

Constraint checks under the new default:
- wrong treatment: `hip replacement` -> no record, knee listed in `rejected_incompatible` (and RKB: 0 wrong-treatment records);
- wrong city: a Johor clinic for a Kuala Lumpur request never becomes a plan option (`clinic_city_mismatch`);
- missing city evidence: unresolved, visible note (IC-2 tests);
- unanswerable: `liver transplant` -> empty, PARTIAL, "Do not invent"; providers not in the KB -> PARTIAL (below);
- provider-claimed vs verified accessibility, unknown cost not zero: unchanged (IC-2, e5a).
"""

RC["RAG_BEFORE_AFTER_COMPARISON.md"] = head("RAG before / after comparison", "HISTORICAL OFFLINE_BENCHMARK + new DETERMINISTIC_TEST") + f"""
## 1. Historical benchmark (RKB-PQ v1.0 held-out, n = {rag_final['primary_endpoint']['n']}; final engineering closure run, not re-executed)

nDCG@3: {', '.join(f"{m} {v:.3f}" for m, v in rag_final['primary_endpoint']['values'].items())}.
Error counts (records): wrong-city keyword {ec['keyword']['wrong_city_records']}/{ec['keyword']['records_returned_place_queries']}, bm25 {ec['bm25']['wrong_city_records']}/{ec['bm25']['records_returned_place_queries']};
unanswerable queries returning records keyword {ec['keyword']['unanswerable_queries_returning_records']}/9, bm25 {ec['bm25']['unanswerable_queries_returning_records']}/9;
hybrid vs bm25 +{rag_final['effect_sizes_held_out']['hybrid - bm25']['mean_diff_ndcg@3']:.3f}, Holm p {rag_final['primary_endpoint']['comparisons']['holm_p']['bm25 vs hybrid']} (not significant).
Rankings are unaffected by this workstream (only the default and the status/message of unresolved ranked lookups changed).

## 2. Reviewed KB lookup dataset (`kb_lookup_cases.json`, 30 cases, sha `{lookup['cases_sha256'][:12]}`) - new run, same evaluator

{table(["Metric", "keyword (rollback)", "bm25 (new default)"], [
    ["Top-1 (answerable)", f"{summ['keyword']['top1']['hits']}/{summ['keyword']['top1']['total']}", f"{summ['bm25']['top1']['hits']}/{summ['bm25']['top1']['total']}"],
    ["Recall@3 / MRR", f"{summ['keyword']['recall_at_3']} / {summ['keyword']['mrr']}", f"{summ['bm25']['recall_at_3']} / {summ['bm25']['mrr']}"],
    ["Abstention (empty result) on not_in_kb", f"{summ['keyword']['abstention']['hits']}/{summ['keyword']['abstention']['total']}", f"{summ['bm25']['abstention']['hits']}/{summ['bm25']['abstention']['total']}"],
    ["Unresolved status on not_in_kb + ambiguous (empty or PARTIAL)", st['keyword']['unresolved'], st['bm25']['unresolved']],
    ["Ambiguity safe (evaluator)", f"{summ['keyword']['ambiguity_safe']['hits']}/{summ['keyword']['ambiguity_safe']['total']}", f"{summ['bm25']['ambiguity_safe']['hits']}/{summ['bm25']['ambiguity_safe']['total']}"],
    ["Provenance date faithful (records)", f"{summ['keyword']['provenance_date_faithful']['hits']}/{summ['keyword']['provenance_date_faithful']['total']}", f"{summ['bm25']['provenance_date_faithful']['hits']}/{summ['bm25']['provenance_date_faithful']['total']}"],
])}

Per-case status (not_in_kb / ambiguous): bm25 {', '.join(f"{r['case']} {r['status']} ({r['n_results']})" for r in st['bm25']['rows'])}.

## 3. New safety fix found by this comparison

Before the fix, bm25 returned three unrelated hospitals for KB-21..23 (Mount Elizabeth, Bumrungrad, Pantai Kuala
Lumpur - not in the KB) with status SUCCESS. Now a ranked lookup is SUCCESS only if some returned record contains every
query word; otherwise PARTIAL with "may not be in the knowledge base ... do not present any of them as the requested
one". Result: not_in_kb cases unresolved 6/6 under both strategies. The 3 ambiguous `Gleneagles`-type cases are
SUCCESS under both strategies (pre-existing; the catalogue's strict rule refuses ambiguous names).

## 4. How downstream constraints handle the known BM25 risks

| Risk | Handling |
|---|---|
| Wrong-city records | IC-2 removes clinics / rejects hotels outside the chosen city (deterministic); with no chosen city nothing filters by city |
| Records for unanswerable queries | PARTIAL status + explicit message; IC-1 removes different-procedure treatment records |
| Hybrid vs BM25 not significant | no runtime dense/hybrid introduced |
| **Residual**: provider substitution (e.g. Prince Court offered when Pantai was asked, same city) | not deterministically blocked; tool says unresolved; the user sees the proposed hospital name at the approval pause |
| **Residual**: consumers that treat "any record" as "answer" (the historical `agent_arch` harness does) | no runtime code does; harness pinned to keyword |

Offline nDCG@3 does not prove end-to-end agent quality; live behaviour with BM25 is NOT VERIFIED.
"""

RC["RAG_ROLLBACK_GUIDE.md"] = head("RAG rollback guide", "Procedure - not executed") + """
**Immediate (no code change):** set `GOWELL_KB_RETRIEVAL=keyword` in the backend environment and restart the backend.
Verify: `.venv/Scripts/python.exe -c "from ai_service.src.agentic.config import AppConfig; print(AppConfig.from_env().kb_retrieval)"` -> `keyword`;
a lookup's `retrieval_strategy` = `keyword` (trace with `GOWELL_KB_TRACE=fingerprint`).

**Permanent (code default):** in `ai_service/src/agentic/tools/kb_retrieval.py` set `DEFAULT_STRATEGY = KEYWORD`, and in
`ai_service/src/agentic/config.py` set `kb_retrieval: str = "keyword"`; then update the two default assertions in
`test_bm25_runtime_default.py` / `test_kb_retrieval_integration.py`. Pre-change copies of every edited file are in
`pre_change_snapshot/` (SHA-256 in `pre_change_snapshot/SHA256.txt`).

Unaffected by rollback: IC-1, IC-2, the PARTIAL-status rule (applies only to ranked strategies), the pinned historical
harnesses (already keyword). Rollback triggers: a mandatory safety test failing, or the owner's request.
"""

CHANGED = [
    ("ai_service/src/agentic/tools/kb_retrieval.py", "DEFAULT_STRATEGY = BM25; strategy_from_env uses it; unknown value logged"),
    ("ai_service/src/agentic/config.py", "AppConfig.kb_retrieval default 'bm25'"),
    ("ai_service/src/agentic/tools/medical_knowledge_base_tool.py", "default via DEFAULT_STRATEGY (unknown logged); failure outputs report the configured strategy; ranked lookup without a full-word match -> PARTIAL + explicit message"),
    ("ai_service/evaluation/run_kb_lookup_eval.py", "explicit strategy argument (default keyword: the recorded baseline)"),
    ("ai_service/evaluation/agent_arch/harness.py", "pinned kb_retrieval='keyword' (historical keyword evaluation)"),
    ("ai_service/evaluation/rag_method_v2/run_rag_method_eval_v2.py", "pinned keyword ('Production' baseline)"),
]
TESTS = [
    ("ai_service/test/agentic/test_bm25_runtime_default.py", "new: 16 tests (selection, override, trace, failure, constraints, unresolved providers)"),
    ("ai_service/test/agentic/test_kb_retrieval_integration.py", "default assertions now bm25 + explicit keyword override; natural mixed query now PARTIAL (stricter)"),
    ("ai_service/test/agentic/test_h2_kb_alias_and_order.py", "B1 ordering uses a keyword-pinned fixture; other H-2 tests run on the default"),
    ("ai_service/test/agentic/test_gap_kb1_record_dates.py", "keyword-baseline test pinned; date-provenance test parametrised over keyword and bm25"),
]
RC["RAG_BM25_RUNTIME_SWITCH_REPORT.md"] = head("RAG BM25 runtime switch", "Code change + DETERMINISTIC_TEST", {
    "Owner decision": "SWITCH (2026-12-02)", "Runtime default now": f"`{cfg.kb_retrieval}`", "Backend final": line(be_final)}) + f"""
## Changes

{table(["File", "Change"], CHANGED)}

## Tests

{table(["File", "Change"], TESTS)}

## Behaviour changes at runtime

- The medical/travel/logistics agents' KB tool ranks with BM25 unless `GOWELL_KB_RETRIEVAL` says otherwise.
- Ranked results are labelled "ranked candidate(s) ... none is a confirmed match"; a lookup where no returned record
  contains every query word is PARTIAL (unresolved) instead of SUCCESS.
- No dense/hybrid encoder, no new dependency; dense/hybrid settings still fall back to bm25 with a note.
- Hard constraints unchanged and re-verified (see `RAG_SAFETY_REGRESSION_RESULTS.md`).

Status: **{'COMPLETE' if final_ok else 'BLOCKED (regression failing)'}** - see verification, safety, comparison and rollback files.
"""

# =============================================================== final report
LOGS = sorted((REPO / "log").glob("12_02_2026_*"))
ENDPOINT_HITS = sum(1 for f in LOGS if any(h in f.read_text(encoding="utf-8", errors="replace")
                                           for h in ("generativelanguage.googleapis.com", "aiplatform.googleapis.com")))
LIVE_DIRS = [d.name for d in EVAL.iterdir() if d.is_dir() and d.name.startswith("live_llm_runs")]
NEW_FILES = sorted({rel(p) for d in (A, B, C) for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts})
RF = head("Controlled execution final report", "Consolidated", {
    "Live LLM API calls": "0", "API cost": "USD 0", "Firebase account / project operations": "0",
    "Commits / pushes / deployments": "0 / 0 / 0"}) + f"""
## A. Owner decision execution matrix

{table(["Decision", "Outcome", "Evidence"], [
    ["Live LLM Evaluation = Prepare", "COMPLETE (prepared; NOT EXECUTED)", "`ai_service/evaluation/live_llm_preparation_2026_12/`"],
    ["Firebase Signed-in E2E = Prepare", "COMPLETE (prepared; NOT EXECUTED)", "`ai_service/evaluation/firebase_signed_in_e2e_preparation_2026_12/`"],
    ["RAG default = BM25", "COMPLETE" if final_ok else "BLOCKED", "`ai_service/evaluation/rag_bm25_runtime_switch_2026_12/`"],
])}

## B. Actual changes

Source / configuration: {'; '.join(f'`{f}` ({c})' for f, c in CHANGED[:3])}.
Evaluation harnesses pinned to keyword: {', '.join(f'`{f}`' for f, _ in CHANGED[3:])}.
Tests: {'; '.join(f'`{f}` ({c})' for f, c in TESTS)}.
Runtime behaviour: default retrieval BM25; unresolved ranked lookups PARTIAL; failures reported under the configured strategy.
New evidence files: {len(NEW_FILES)} (listed in `SHA256SUMS.txt`).
Effect on earlier manifests: `final_engineering_closure/SHA256SUMS.txt` now reports `medical_knowledge_base_tool.py` as
changed (edited here; pre-edit copy in `rag_bm25_runtime_switch_2026_12/pre_change_snapshot/`). Earlier manifests are
left unchanged as historical records.

## C. Test results (this phase only; historical counts not combined)

{table(["Group", "Command", "Pass", "Fail", "Skip", "Duration", "Report"], [
    [g, c, t['passed'], t['failures'] + t['errors'], t['skipped'], f"{t['time_s']} s", r] for g, c, t, r in [
        ("BM25 selection", "pytest test_bm25_runtime_default.py test_kb_retrieval_integration.py", j['selection'], "rag_bm25_runtime_switch_2026_12/results/junit_selection.xml"),
        ("IC-1 + IC-2", "pytest test_ic1_treatment_identity.py test_ic2_intent_sovereignty.py", j['ic1_ic2'], ".../junit_ic1_ic2.xml"),
        ("RAG / KB", "pytest (8 KB / planner files)", j['rag_kb'], ".../junit_rag_kb.xml"),
        ("Auth / session ownership", "pytest test_auth_api.py test_thread_isolation.py test_final_eval_v1_security.py", j['auth'], ".../junit_auth.xml"),
        ("Demo workflow / unknown cost", "pytest test_e5a_workflow.py", j['e5a'], ".../junit_e5a.xml"),
        ("Backend full, first", "pytest (all) via ram_watch_run", be_first, ".../regression/backend_junit.xml"),
        ("Backend full, second", "pytest (all) via ram_watch_run", be_second, ".../regression/backend_second_junit.xml"),
        ("Backend full, final", "pytest (all) via ram_watch_run", be_final, ".../regression/backend_final_junit.xml"),
    ] if t])}

Frontend: not re-run (not affected). Minimum free RAM during the full runs: {ram_min} GB.

## D. Outstanding items

1. **Ready for owner action:** choose the live model (`{ALT}` recommended; `{CANDIDATE}` has an unverified mandatory
   capability; configured `gemini-3.7-flash` is not listed); confirm `gowell-my-demo` as the test project.
2. **Waiting for external account setup:** synthetic Firebase user (4 signed-in tests).
3. **Waiting for live API authorisation:** Experiments A and B (<= 130 calls, USD 1.50 cap each).
4. **Engineering blockers:** none for this phase.
5. **Known architectural limitations:** memory-only sessions (P1-N1); provider-name substitution within the same
   city not deterministically blocked; dense/hybrid not runtime ready; AI-authored datasets.

## E. Owner approval required

**Live LLM Evaluation is prepared but NOT EXECUTED.**

**Firebase Signed-in E2E is prepared but NOT EXECUTED.**

The owner must separately authorise actual live API usage and any Firebase account-dependent test execution. The
previously proposed USD 3.00 budget is a planning ceiling, not an authorisation.

## No-external-operation checks (computed)

- Application logs dated 2026-12-02: {len(LOGS)} files; files mentioning a Gemini API endpoint: {ENDPOINT_HITS}.
- Live-evaluation output directories (`live_llm_runs*`): {len(LIVE_DIRS)}. The live harness was never invoked.
- Firebase: no console, Admin SDK or Auth REST operation was performed by this phase (only static reads of
  `firestore.rules`, frontend config variable names, and test source); `git` HEAD unchanged `{HEAD[:7]}`, no commit or push.

## F. Final classification

| Area | Label |
|---|---|
| BM25 runtime default | {'COMPLETE' if final_ok else 'BLOCKED'} |
| Keyword rollback / override | COMPLETE (verified by test) |
| Live LLM evaluation | NOT EXECUTED (prepared) |
| Model compatibility | NOT VERIFIED (combined structured output + tools) |
| Signed-in E2E | NOT EXECUTED (prepared) |
| End-to-end agent quality with BM25 | NOT VERIFIED (no live run) |
"""

for d, docs in ((A, RA), (B, RB), (C, RC)):
    d.mkdir(parents=True, exist_ok=True)
    for name, text in docs.items():
        (d / name).write_text(text.rstrip() + "\n", encoding="utf-8")
HERE.mkdir(exist_ok=True)
(HERE / "CONTROLLED_EXECUTION_FINAL_REPORT.md").write_text(RF.rstrip() + "\n", encoding="utf-8")

files = sorted({p for d in (A, B, C, HERE) for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                and p.name != "SHA256SUMS.txt"})
src = [REPO / f for f, _ in CHANGED] + [REPO / f for f, _ in TESTS]
lines = [f"{sha(p)}  {rel(p)}" for p in files + src]
(HERE / "SHA256SUMS.txt").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
bad = [ln.split("  ", 1)[1] for ln in lines if sha(REPO / ln.split("  ", 1)[1]) != ln.split("  ", 1)[0]]
print(json.dumps({"A": len(RA), "B": len(RB), "C": len(RC), "hashed": len(lines), "mismatches": bad,
                  "backend_final": line(be_final), "runtime_default": cfg.kb_retrieval}, indent=1))
raise SystemExit(1 if bad else 0)
