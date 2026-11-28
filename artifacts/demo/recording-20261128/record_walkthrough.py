"""Record the GoWell MY portfolio walkthrough (2026-11-28) as a WebM video with Playwright.

    <python with playwright> record_walkthrough.py <repo_root> <out_dir>

Prerequisites (all local; nothing here signs in, sends a token or calls an external service):
  * frontend production build served at http://127.0.0.1:3100  (cd frontend && npx next start -H 127.0.0.1 -p 3100)
  * backend in demo mode at http://127.0.0.1:8000, started with
      PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= GOCARE_DEMO_MODE=on GOCARE_ENV=dev
      GOCARE_FIREBASE_PROJECT_ID=gowell-demo-local EXTERNAL_TOOLS= GOCARE_RUN_REPORTS=0
    (only /health is used by the signed-out pages; no request reaches /chat/stream without a token)
  * replay site built from today's capture: artifacts/demo/replay-20261128/site/index.html

Every request that is not 127.0.0.1:3100, 127.0.0.1:8000/health or file:// is aborted and logged.
Captions are drawn in an overlay plate at the bottom of the viewport; they are not part of the product.
"""
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

FRONT = "http://127.0.0.1:3100"
HEALTH = "http://127.0.0.1:8000/health"
W, H = 1440, 900

repo, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
cards = repo / "artifacts/demo/recording-20261128/cards"
replay = repo / "artifacts/demo/replay-20261128/site/index.html"

CAPTION_JS = """(t) => {
  let el = document.getElementById('__gw_caption');
  if (!t) { if (el) el.remove(); return; }
  if (!el) {
    el = document.createElement('div'); el.id = '__gw_caption';
    el.setAttribute('aria-hidden', 'true');
    el.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:2147483647;' +
      'max-width:1080px;width:calc(100% - 96px);background:rgba(20,30,36,.92);color:#fff;border-radius:14px;' +
      'padding:14px 22px;font:500 19px/1.45 "Segoe UI",system-ui,sans-serif;box-shadow:0 8px 30px rgba(0,0,0,.25)';
    document.body.appendChild(el);
  }
  el.innerHTML = t;
}"""

GLIDE_JS = """async ([to, ms]) => {
  const from = window.scrollY, d = to - from, t0 = performance.now();
  await new Promise(res => { const f = (now) => { const k = Math.min(1, (now - t0) / ms);
    const e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2; window.scrollTo(0, from + d * e);
    k < 1 ? requestAnimationFrame(f) : res(); }; requestAnimationFrame(f); });
}"""

log = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "blocked_requests": [], "allowed_hosts": [FRONT, HEALTH, "file://"], "scenes": []}


def route(r):
    u = r.request.url
    if u.startswith(FRONT) or u.startswith(HEALTH) or u.startswith("file:") or u.startswith("data:"):
        r.continue_()
    else:
        log["blocked_requests"].append(u.split("?")[0])
        r.abort()


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(out / "raw"),
                                  record_video_size={"width": W, "height": H}, reduced_motion="no-preference")
        ctx.route("**/*", route)
        pg = ctx.new_page()
        t0 = time.monotonic()

        def scene(name):
            log["scenes"].append({"scene": name, "t_seconds": round(time.monotonic() - t0, 1)})

        def cap(text, hold=0):
            pg.evaluate(CAPTION_JS, text)
            if hold:
                pg.wait_for_timeout(hold)

        def glide(y, ms):
            pg.evaluate(GLIDE_JS, [y, ms])

        def goto(url, settle=1200):
            pg.goto(url)
            pg.wait_for_load_state("networkidle")
            pg.wait_for_timeout(settle)

        # Scene 1: title card
        scene("1 title card")
        goto((cards / "01_title.html").as_uri(), 400)
        pg.wait_for_timeout(13000)

        # Scene 1b/2: the real frontend, signed out
        scene("2 homepage (real frontend, production build)")
        goto(FRONT + "/", 1500)
        # Guard (take 1 was rejected for this): never caption "demo mode" unless the page itself says so.
        banner = pg.evaluate("document.body.innerText.slice(0, 160)")
        log["service_banner"] = banner
        if not banner.lower().startswith("demo mode") or "unknown" in banner.lower():
            raise SystemExit(f"service banner does not show demo mode: {banner!r}")
        cap("<b>Part 1 · The real GoWell MY frontend</b>, a local production build. The banner reads the running backend's "
            "<code>/health</code>: it is in <b>demo mode</b> (scripted models, synthetic data).", 7000)
        cap("The first impression is a human-centred concierge: plan a medical trip to Malaysia that you can talk through with your doctor. "
            "It does not book, take payment, diagnose or give medical clearance.", 6500)
        total = pg.evaluate("document.body.scrollHeight")
        heads = pg.evaluate("""() => [...document.querySelectorAll('main h2')].map(h => ({t: h.textContent.trim(), y: h.getBoundingClientRect().top + window.scrollY}))""")
        log["homepage_sections"] = heads
        for h in heads:
            y = max(0, int(h["y"]) - 110)
            glide(y, 1600)
            text = h["t"]
            if "How planning works" in text:
                cap("<b>How planning works.</b> Seven steps. Steps 3, 5 and 6 <b>wait for your choice</b>: these are the human-in-the-loop pauses. "
                    "Step 4 may pause for a budget or recovery review.", 3500)
                glide(min(y + 1300, total - H), 9000)
                pg.wait_for_timeout(1500)
            elif "does" in text.lower():
                cap("<b>What it does, and where it stops.</b> These scope boundaries are stated on the first page, not hidden in terms.", 3000)
                glide(min(y + 650, total - H), 4500)
                pg.wait_for_timeout(2500)
            else:
                cap(f"<b>{text}</b>", 2500)
                glide(min(y + 500, total - H), 3000)
        glide(total - H, 1500)
        cap("The footer repeats the boundary on every page: for planning only.", 3500)

        scene("3 sign-in, register (consent checkbox), plan page signed out")
        goto(FRONT + "/register", 1200)
        cap("<b>Create account.</b> Firebase Authentication. Registration needs the Privacy Policy and Terms checkbox. "
            "<i>Nothing is submitted in this recording.</i>", 6000)
        pg.click("#agreedToTerms")
        pg.wait_for_timeout(1500)
        goto(FRONT + "/plan", 1200)
        cap("<b>Planning workspace, signed out.</b> Planning needs a verified account: the backend rejects every planning request "
            "without a valid Firebase ID token (checked today over HTTP: 401).", 6500)
        cap("The signed-in run needs the owner's real Firebase sign-in (test B3), so it is <b>not</b> recorded here. "
            "Part 2 shows real backend runs as a replay instead.", 6000)
        goto(FRONT + "/privacy-policy", 1200)
        cap("<b>Privacy Policy</b>, marked <b>Draft, pending legal review</b>. Its consent wording is not yet backed by a recorded consent mechanism "
            "(gap register G-P1-06).", 6500)

        # Part 2: replay
        scene("4 replay header (what it is)")
        goto(replay.as_uri(), 800)
        # Presentation only: give the "what the user sees" column the product's own light canvas
        # (the 25 Nov replay template is dark; the Rain & Paper components are drawn for a light page).
        pg.add_style_tag(content=".xl\\:col-span-2{background:#EEF1EA;border-radius:18px;padding:14px 16px}"
                                 ".xl\\:col-span-2 > p:first-child{color:#2C3E46!important}")
        pg.wait_for_timeout(300)
        cap("<b>Part 2 · Replay of real backend runs</b> (FastAPI, LangGraph, gates, pauses and resume), captured today from the current source in "
            "offline demo mode. The models are <b>scripted</b> and the data is <b>fictional</b>. The app's real components draw each step.", 9000)

        captions = {
            1: [("Scenario 1 · Normal journey. The request passes the deterministic intent check. The medical department proposes options, each checked against the budget. "
                 "The workflow then <b>pauses</b>: nothing continues until the user picks a card.",),
                ("The user picks plan 1. Only then does travel planning run. The recovery check passes <b>only</b> because the demo registry holds "
                 "<b>synthetic</b> evidence, which the trace labels SYNTHETIC. A price that is unknown is shown as N/A, never as 0.",),
                ("The user picks a hotel. Logistics runs next, and the workflow pauses again for the user's choice.",),
                ("<b>Final plan.</b> It finalizes only after a verified flight and hotel. The budget stays <i>incomplete</i> because the return flight is never priced, "
                 "and the plan says that it is not saved to the account.",)],
            2: [("Scenario 2 · The production evidence registry, which approves nothing. Same request.",),
                ("Recovery is <b>INCOMPLETE</b>. The planner's own 14-day estimate is not used, and the travel verifier is not called.",),
                ("Approving a flight anyway is <b>refused</b>. A different choice can't change a recovery result that has no evidence.",)],
            3: [("Scenario 3 · Over budget. The budget is 5,000 USD and plan 1 costs about 10,000 USD, which is more than 20% over.",),
                ("Choosing it <b>stops for review</b>. No travel planning runs, so no API calls are spent on a plan the user may not take.",),
                ("Choosing it again is the <b>explicit approval</b>. It is recorded on the review, and only then does the run resume to travel.",)],
            4: [("Scenario 4 · A budget in MYR, as a Malaysian domestic traveller would enter it, against a plan priced in USD.",),
                ("<b>Nothing is converted or guessed.</b> The choice is refused with a clear note. This also shows a real limitation: "
                 "MYR budgets aren't supported yet (gap G-P1-03).",)],
            5: [("Scenario 5 · An unrecognised request. The intent check asks what to plan, and <b>no model is called</b>.",)],
            6: [("Scenario 6 · Free text at a pause.",),
                ("Typing “yes go ahead” does <b>not</b> resume or approve anything. The same choice is still waiting.",)],
        }
        sections = pg.evaluate("""() => [...document.querySelectorAll('main > section')].map(s => ({
            y: s.getBoundingClientRect().top + window.scrollY,
            steps: [...s.querySelectorAll(':scope > div.mb-10')].map(d => ({y: d.getBoundingClientRect().top + window.scrollY, h: d.offsetHeight}))}))""")
        for i, sec in enumerate(sections, start=1):
            scene(f"5.{i} replay scenario {i}")
            glide(max(0, int(sec["y"]) - 20), 1500)
            for j, st in enumerate(sec["steps"]):
                text = captions.get(i, [])[j][0] if j < len(captions.get(i, [])) else ""
                glide(max(0, int(st["y"]) - 20), 1200)
                cap(text, 5200)
                extra = max(0, int(st["h"]) - (H - 200))
                if extra:
                    glide(int(st["y"]) - 20 + extra, min(14000, max(2500, extra * 6)))
                    pg.wait_for_timeout(1800)
        cap("", 0)

        scene("6 closing card")
        goto((cards / "02_closing.html").as_uri(), 400)
        pg.wait_for_timeout(16000)

        log["duration_seconds"] = round(time.monotonic() - t0, 1)
        video = pg.video
        ctx.close()
        browser.close()
        raw = Path(video.path())
        final = out / "GoWell_MY_Portfolio_Walkthrough_20261128.webm"
        if final.exists():
            raise SystemExit(f"{final} exists; recordings are never overwritten")
        raw.rename(final)
        log["video"] = final.name
        log["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        (out / "recording_log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
        print(json.dumps({k: log[k] for k in ("duration_seconds", "video")}), "blocked:", sorted(set(log["blocked_requests"])))


if __name__ == "__main__":
    main()
