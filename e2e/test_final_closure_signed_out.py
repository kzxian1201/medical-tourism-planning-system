"""Final closure (2026-12-01): additional signed-out Browser E2E scenarios.

Real Chromium (Playwright, global Python) against the LOCAL frontend (next dev, 127.0.0.1:3000) and the LOCAL
backend (uvicorn, demo mode, 127.0.0.1:8000). Reuses the B3 fixtures and the B3 network allow-list unchanged.
No credential is used: every scenario here is signed out. Signed-in journeys (planning, HITL, AG-11 in the
browser) need the synthetic demo account (GOWELL_E2E_EMAIL / GOWELL_E2E_PASSWORD) and are not in this file.

Each scenario writes a screenshot and its console errors under FINAL_E2E_ARTIFACTS when that is set.

  python -m pytest e2e/test_b3_demo_journey.py e2e/test_final_closure_signed_out.py -v -p no:cacheprovider
"""
import json
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_b3_demo_journey import BACKEND, FRONTEND, browser, demo_backend, page  # noqa: F401  (fixtures)

ART = Path(os.environ["FINAL_E2E_ARTIFACTS"]) if os.environ.get("FINAL_E2E_ARTIFACTS") else None


@pytest.fixture
def evidence(page, request):
    errors = []
    page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {str(e)[:300]}"))
    yield errors
    if ART:
        ART.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9_]+", "_", request.node.name)
        try:
            page.screenshot(path=str(ART / f"{name}.png"), full_page=True)
        except Exception:                                          # noqa: BLE001
            pass
        (ART / f"{name}.console.json").write_text(json.dumps(errors, indent=1), encoding="utf-8")


def _fetch(page, path, body):
    """A request made by the page itself (browser origin, CORS applies), without any token."""
    return page.evaluate(
        """async ([url, body]) => { const r = await fetch(url, {method: 'POST', headers: {'Content-Type':
           'application/json'}, body: JSON.stringify(body)}); return {status: r.status,
           type: r.headers.get('content-type'), text: (await r.text()).slice(0, 300)}; }""",
        [f"{BACKEND}{path}", body])


# First run (2026-12-01) expected a redirect to /login, as /profile does; the screenshots show the plan pages
# instead render an in-page sign-in gate (designed behaviour). The expectation was corrected, not the app.
def test_FC01_plan_page_shows_a_sign_in_gate_and_no_chat_to_a_signed_out_visitor(page, evidence):
    page.goto("/plan")
    expect(page.get_by_text("Log in to start planning")).to_be_visible()
    expect(page.locator("textarea")).to_have_count(0)
    assert page.locator('a[href="/login"], button:has-text("Log in")').count() >= 1


def test_FC02_plan_history_shows_a_sign_in_gate_to_a_signed_out_visitor(page, evidence):
    page.goto("/plan/history")
    expect(page.get_by_text("Log in to see your planning history")).to_be_visible()


def test_FC03_unauthenticated_chat_request_from_the_browser_is_refused(page, demo_backend, evidence):
    page.goto("/")
    r = _fetch(page, "/chat/stream", {"session_id": "x", "user_input": "Am I fit to fly 10 days after a knee replacement?"})
    assert r["status"] == 401 and r["type"].startswith("application/json") and "data:" not in r["text"]


def test_FC04_unauthenticated_session_creation_from_the_browser_is_refused(page, demo_backend, evidence):
    page.goto("/")
    r = _fetch(page, "/sessions", {})
    assert r["status"] == 401 and r["type"].startswith("application/json")


def test_FC05_register_and_forgot_password_pages_render(page, evidence):
    page.goto("/register")
    expect(page.locator('input[type="email"], input[name="email"]').first).to_be_visible()
    page.goto("/forgot-password")
    expect(page.locator('input[type="email"], input[name="email"]').first).to_be_visible()


def test_FC06_policy_pages_render(page, evidence):
    for path in ("/privacy-policy", "/terms-of-service"):
        response = page.goto(path)
        assert response is not None and response.ok
        expect(page.locator("body")).not_to_be_empty()


def test_FC07_home_page_has_no_uncaught_page_errors(page, demo_backend, evidence):
    page.goto("/")
    expect(page.locator('[data-service-mode="demo"]')).to_be_visible()
    page.wait_for_timeout(1500)
    assert not [e for e in evidence if e.startswith("pageerror")], evidence


def test_FC08_unknown_route_returns_not_found(page, evidence):
    response = page.goto("/this-route-does-not-exist")
    assert response is not None and response.status == 404
