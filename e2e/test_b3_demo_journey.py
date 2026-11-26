"""GoWell MY B3: browser end-to-end tests of the demo journey (Playwright, Python).

Runs a real Chromium (clean, temporary profile, no extensions) against the
locally running app:
  frontend  http://127.0.0.1:3000   (next dev / next start)
  backend   http://127.0.0.1:8000   (uvicorn, GOCARE_DEMO_MODE on)

Real, not mocked: the frontend, the backend in demo mode (scripted synthetic
agents; no AI provider is called), and Firebase Authentication and Firestore of
the gowell-my-demo project with the synthetic test account. One test simulates
a backend outage inside the browser only (it aborts that one request).

Safety:
- Before any chat request, /health must report demo_mode=true and the expected
  synthetic scenario; otherwise the journey tests are skipped (no request that
  could reach a live model is ever sent).
- Every browser request is checked against an allow-list (the local app and the
  Firebase Auth / Firestore / Google Fonts endpoints). Anything else is blocked
  and fails the test.
- Credentials come only from GOWELL_E2E_EMAIL and GOWELL_E2E_PASSWORD. They are
  never printed, traced or screenshotted; without them the signed-in tests skip.
- The synthetic account's profile and new plan sessions are written to the demo
  project's Firestore (synthetic data only). Nothing is booked.

Run from the repository root (uses the Playwright already installed for the
global Python and its cached Chromium):
  $env:GOWELL_E2E_EMAIL = "<synthetic account email>"
  $env:GOWELL_E2E_PASSWORD = "<its password>"
  python -m pytest e2e/test_b3_demo_journey.py -v -p no:cacheprovider

Not covered: backend authentication / LangGraph session ownership (a separate
production readiness gap), persistence across a page reload or a backend
restart, real model output, and anything outside demo mode.
"""
import json
import base64
import os
import re
import urllib.request
import warnings
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

FRONTEND = os.environ.get("GOWELL_E2E_FRONTEND", "http://127.0.0.1:3000").rstrip("/")
BACKEND = os.environ.get("GOWELL_E2E_BACKEND", "http://127.0.0.1:8000").rstrip("/")
SCENARIO_ID = "gocare-demo-jakarta-kl-knee-v1"
EXPECTED_ORIGIN = FRONTEND

EMAIL = os.environ.get("GOWELL_E2E_EMAIL", "")
PASSWORD = os.environ.get("GOWELL_E2E_PASSWORD", "")
needs_account = pytest.mark.skipif(not (EMAIL and PASSWORD),
                                   reason="set GOWELL_E2E_EMAIL and GOWELL_E2E_PASSWORD (synthetic demo account)")

# The demo traveller (ai_service/src/agentic/demo/scenario.py), entered through the UI.
PROFILE = {"nationality": "Indonesian", "originCity": "Jakarta", "departureDate": "2026-12-01",
           "returnDate": "2026-12-22", "treatmentDate": "2026-12-03", "estimatedBudget": "15000"}
ACCESSIBILITY_PILL = "Wheelchair accessible"
REQUEST_TEXT = "I need a knee replacement in Kuala Lumpur. I use a wheelchair."
MEDICAL_CARD = "Demo Orthopaedic Centre (synthetic)"
HOTEL_CARD = "Demo Accessible Residence (synthetic)"
LOGISTICS_CARD = "Demo food court near the clinic (synthetic)"
DEMO_BANNER = "DEMO MODE · synthetic data"
STEP_TIMEOUT_MS = 30_000

ALLOWED_HOSTS = {urlsplit(FRONTEND).netloc, urlsplit(BACKEND).netloc}
ALLOWED_DOMAINS = ("identitytoolkit.googleapis.com", "securetoken.googleapis.com",
                   "firestore.googleapis.com", "fonts.googleapis.com", "fonts.gstatic.com")
# frontend/pages/profile/index.tsx:245 default avatar: answered locally, never fetched.
AVATAR_FALLBACK = "https://placehold.co/128x128/052e16/10b981?text=AI"
ONE_PIXEL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")
# @firebase/webchannel-wrapper: connectivity probe after a WebChannel error. Always blocked.
# The SDK appends a random ?zx=… to it, so it is matched by host and path, never by full URL.
FIRESTORE_PROBE_HOST = "www.google.com"
FIRESTORE_PROBE_PATH = "/images/cleardot.gif"


def _is_firestore_probe(url: str) -> bool:
    parts = urlsplit(url)
    return (parts.scheme in ("http", "https") and parts.hostname == FIRESTORE_PROBE_HOST
            and parts.path == FIRESTORE_PROBE_PATH)


def _local(url: str) -> bool:
    return urlsplit(url).hostname in ("127.0.0.1", "localhost")


assert _local(FRONTEND) and _local(BACKEND), "B3 only runs against a local frontend and backend"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _health():
    try:
        with urllib.request.urlopen(f"{BACKEND}/health", timeout=5) as r:
            return json.loads(r.read().decode())
    except Exception as exc:                                    # noqa: BLE001
        return {"error": type(exc).__name__}


@pytest.fixture(scope="session")
def demo_backend():
    """The backend must be up and in demo mode with the expected scenario, or journeys skip."""
    health = _health()
    if health.get("status") != "ok" or health.get("demo_mode") is not True or health.get("scenario_id") != SCENARIO_ID:
        pytest.skip(f"backend is not in demo mode with {SCENARIO_ID} (health: {health}); no chat request sent")
    return health


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)       # bundled Chromium: no profile, no extensions
        yield b
        b.close()


def _allowed(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ""
    return (parts.scheme in ("data", "blob") or parts.netloc in ALLOWED_HOSTS
            or any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS))


@pytest.fixture
def page(browser):
    """A fresh context per test, with the network allow-list.

    - Allowed: the local app and the Firebase Auth / Firestore / Google Fonts hosts.
    - AVATAR_FALLBACK (the profile page's default avatar, exact URL): answered here
      with a 1x1 PNG, so it never leaves the browser.
    - Firestore probe (host www.google.com, path /images/cleardot.gif, any query):
      Firestore's WebChannel connectivity probe after a
      channel error. Always blocked. During the test it is reported as a warning
      (evidence of a Firestore channel error); during context shutdown it is
      expected (closing the context cuts Firestore's listener) and only counted.
    - Anything else: blocked. Requests blocked while the test runs fail the test;
      the check is made before the context is closed, so shutdown cannot add to it.
      Anything else blocked during shutdown is reported as a warning, never ignored.
    """
    context = browser.new_context(base_url=FRONTEND)
    phase = {"now": "test"}
    blocked = {"test": [], "teardown": []}
    probes = {"test": 0, "teardown": 0}

    def guard(route):
        url = route.request.url
        if _allowed(url):
            route.continue_()
        elif url == AVATAR_FALLBACK:
            route.fulfill(status=200, content_type="image/png", body=ONE_PIXEL_PNG)
        elif _is_firestore_probe(url):
            probes[phase["now"]] += 1
            route.abort()
        else:
            parts = urlsplit(url)
            blocked[phase["now"]].append(f"{route.request.method} {parts.scheme}://{parts.netloc}{parts.path}")
            route.abort()

    context.route("**/*", guard)
    pg = context.new_page()
    pg.set_default_timeout(STEP_TIMEOUT_MS)
    yield pg

    during_test = list(blocked["test"])                   # checked before shutdown
    phase["now"] = "teardown"
    context.close()
    if probes["test"]:
        warnings.warn(f"Firestore connectivity probe blocked {probes['test']}x while the test ran "
                      f"(a Firestore WebChannel error occurred during the test)")
    if blocked["teardown"]:
        warnings.warn(f"requests outside the allow-list were blocked during context shutdown: {blocked['teardown']}")
    assert during_test == [], f"requests outside the allow-list were blocked during the test: {during_test}"


def sign_in(page):
    page.goto("/login")
    page.locator('input[name="email"]').fill(EMAIL)
    try:
        page.locator('input[name="password"]').fill(PASSWORD)
    except PlaywrightError:
        raise RuntimeError("could not fill the password field") from None   # never echo the value
    page.locator('form button[type="submit"]').click()
    page.wait_for_url(re.compile(r"/$"))
    wait_for_session_ack(page)


# After sign-in the app starts a plan session automatically and stores
# lastActiveSessionId_<uid> only once that Firestore write is acknowledged
# (frontend/contexts/SessionContext.tsx:453,456). A full page load before then aborts
# the in-flight write (B3 D1.2: Write stream transport error and probe in run 5) and
# makes the next page start another session. So no navigation until the key exists.
SESSION_ACK_TIMEOUT_MS = 15_000
SESSION_ACK_JS = "() => Object.keys(window.localStorage).some(k => k.startsWith('lastActiveSessionId_'))"


def wait_for_session_ack(page):
    """Wait (bounded) until the automatic post-login session is acknowledged. Key presence only."""
    try:
        page.wait_for_function(SESSION_ACK_JS, timeout=SESSION_ACK_TIMEOUT_MS)
    except PlaywrightError:
        raise AssertionError(
            f"the automatic post-login plan session was not acknowledged within {SESSION_ACK_TIMEOUT_MS} ms "
            "(no lastActiveSessionId_* key in localStorage); not navigating, to avoid aborting its Firestore write"
        ) from None


def xpath_literal(text: str) -> str:
    """An XPath string literal for text (XPath has no escape sequences; json.dumps would emit \\uXXXX)."""
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    return "concat(" + ", '\"', ".join(f'"{part}"' for part in text.split('"')) + ")"


def card_button(page, title):
    """The 'Select This Option' button of the option card with this exact title."""
    xpath = (f"//h3[normalize-space()={xpath_literal(title)}]"
             "/ancestor::*[.//button[normalize-space()='Select This Option']][1]"
             "//button[normalize-space()='Select This Option']")
    return page.locator(f"xpath={xpath}")


def start_plan_with_scenario_profile(page):
    """Sign in, save the demo scenario profile through the UI, start a new plan."""
    sign_in(page)
    page.goto("/profile")
    # The form renders only after the stored profile has loaded (a spinner shows before).
    expect(page.locator('input[name="originCity"]')).to_be_visible()
    for name, value in PROFILE.items():
        page.locator(f'input[name="{name}"]').fill(value)
    # Logistics runs only with a dietary or accessibility need. The pill is a toggle whose
    # selected state is shown only by its class, so click it only when not selected.
    wheelchair = page.get_by_role("button", name=ACCESSIBILITY_PILL, exact=True)
    if "bg-white/15" not in (wheelchair.get_attribute("class") or ""):
        wheelchair.click()
    sync = page.get_by_role("button", name="Sync Profile Data")
    if sync.is_enabled():                       # disabled when the stored profile already matches
        sync.click()
        page.get_by_role("button", name="Sync Data", exact=True).click()      # the confirmation dialog
        expect(page.get_by_text("Profile updated successfully").first).to_be_visible()
    # A new plan picks up the saved profile (a plan started earlier keeps its own copy).
    page.goto("/plan/history")
    page.get_by_role("button", name=re.compile(r"^(Create New Plan|Start Your First Plan)$")).click()
    page.wait_for_url(re.compile(r"/plan$"))


HOTEL_SELECTION = {"type": "select", "selected_id": "demo-htl-1", "display_name": HOTEL_CARD}


def is_hotel_selection(post_data) -> bool:
    """True for the chat request that selects the synthetic hotel.

    The frontend encodes the choice twice: the decision object is a JSON string
    in `user_input`, inside the JSON request body (plan/index.tsx:21,
    useMedicalAgent.ts:173,183). Decode both levels; never match on raw text.
    """
    try:
        choice = json.loads(json.loads(post_data or "")["user_input"])
    except (TypeError, ValueError, KeyError):
        return False
    return isinstance(choice, dict) and all(choice.get(k) == v for k, v in HOTEL_SELECTION.items())


def send_request(page):
    page.get_by_placeholder("Type your medical request...").fill(REQUEST_TEXT)
    page.get_by_role("button", name="TRANSMIT").click()


# ---------------------------------------------------------------------------
# Start-up and pages (no account needed)
# ---------------------------------------------------------------------------

def test_backend_reports_demo_mode_with_the_synthetic_scenario(demo_backend):
    assert demo_backend["demo_mode"] is True and demo_backend["scenario_id"] == SCENARIO_ID


def test_home_page_loads_with_the_demo_banner(page, demo_backend):
    response = page.goto("/")
    assert response is not None and response.ok
    banner = page.locator('[data-service-mode="demo"]')
    expect(banner).to_be_visible()
    expect(banner).to_contain_text(DEMO_BANNER)
    expect(banner).to_contain_text(SCENARIO_ID)


def test_login_page_renders_its_form(page):
    page.goto("/login")
    expect(page.locator('input[name="email"]')).to_be_visible()
    expect(page.locator('input[name="password"]')).to_be_visible()
    expect(page.locator('form button[type="submit"]')).to_be_enabled()


def test_profile_page_sends_a_signed_out_visitor_to_login(page):
    page.goto("/profile")
    page.wait_for_url(re.compile(r"/login$"))


# ---------------------------------------------------------------------------
# Signed in with the synthetic account
# ---------------------------------------------------------------------------

@needs_account
def test_wrong_password_is_rejected_and_stays_on_login(page):
    page.goto("/login")
    page.locator('input[name="email"]').fill(EMAIL)
    page.locator('input[name="password"]').fill("definitely-not-the-password-e2e")
    page.locator('form button[type="submit"]').click()
    page.wait_for_timeout(3_000)                       # Firebase answers; no navigation must follow
    assert urlsplit(page.url).path == "/login"


@needs_account
def test_signed_in_user_reaches_the_profile_and_plan_pages(page, demo_backend):
    sign_in(page)
    page.goto("/profile")
    expect(page.locator('input[name="originCity"]')).to_be_visible()
    assert urlsplit(page.url).path == "/profile"
    page.goto("/plan")
    expect(page.get_by_placeholder("Type your medical request...")).to_be_visible()
    expect(page.locator('[data-service-mode="demo"]')).to_be_visible()


@needs_account
def test_synthetic_hotel_selection_resumes_the_session_on_the_real_backend(page, demo_backend):
    start_plan_with_scenario_profile(page)

    # 1. The request: synthetic medical options come back from the backend.
    send_request(page)
    expect(card_button(page, f"{MEDICAL_CARD} · Knee Replacement (synthetic demo)")).to_be_visible()
    expect(page.get_by_text("Synthetic demo data").first).to_be_visible()

    # 2. Choose the synthetic medical option: flight and hotel cards follow.
    card_button(page, f"{MEDICAL_CARD} · Knee Replacement (synthetic demo)").click()
    expect(card_button(page, HOTEL_CARD)).to_be_visible()

    # 3. Choose the synthetic hotel: the session-resume request reaches the backend.
    with page.expect_request(lambda r: r.url == f"{BACKEND}/chat/stream" and r.method == "POST"
                             and is_hotel_selection(r.post_data)) as req_info:
        with page.expect_response(lambda r: r.url == f"{BACKEND}/chat/stream" and r.request.method == "POST") as resp_info:
            card_button(page, HOTEL_CARD).click()
    request = req_info.value
    body = json.loads(request.post_data)
    assert body["status"] == "resume"
    assert json.loads(body["user_input"]) == {"type": "select", "selected_id": "demo-htl-1",
                                              "display_name": HOTEL_CARD}
    assert body["session_id"]
    assert "user_id" not in body                                       # the identity is in the token, not the body
    assert request.all_headers().get("authorization", "").startswith("Bearer ")
    assert request.headers.get("origin") == EXPECTED_ORIGIN           # no Origin rewriting in a clean browser

    response = resp_info.value
    assert response.status == 200
    assert response.headers.get("access-control-allow-origin") == EXPECTED_ORIGIN

    # 4. The UI shows the resumed state: the choice, then the logistics cards.
    expect(page.get_by_text(f"I have selected: {HOTEL_CARD}").first).to_be_visible()
    expect(card_button(page, LOGISTICS_CARD)).to_be_visible()

    # 5. The streamed answer itself, when the browser keeps the body of a
    #    text/event-stream response (Chromium does not always; the UI above is the
    #    evidence either way).
    try:
        raw = response.text()
    except PlaywrightError:
        raw = None
    if raw is not None:
        events = [json.loads(line[5:]) for line in raw.splitlines()
                  if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]")]
        closing = events[-1]
        assert closing["type"] == "interrupt" and closing["data"]["planning_type"] == "travel_logistics"
        assert "demo-diet-1" in {o.get("id") for o in closing["data"]["output"]}
    expect(page.locator('[data-service-mode="demo"]')).to_be_visible()


@needs_account
def test_an_unreachable_backend_shows_a_connection_error(page, demo_backend):
    """Simulated in the browser only: the chat request is aborted; the real backend is untouched."""
    start_plan_with_scenario_profile(page)
    page.route(f"{BACKEND}/chat/stream", lambda route: route.abort("connectionrefused"))
    send_request(page)
    expect(page.get_by_text("Connection error. Please check if backend is running").first).to_be_visible()
