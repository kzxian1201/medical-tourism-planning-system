# UI/UX implementation backlog (PROPOSED; frontend changes need owner approval)

| # | Item | Fixes | Effort | Priority | Acceptance criteria |
|---|---|---|---|---|---|
| U-1 | Live region for agent status + card arrival; focus to options | A-1, A-2 | S | P1 | screen reader announces; focus lands on options |
| U-2 | Re-entry guard in `sendMessage`; restore pause on error | IR-1, IR-5 | S | P1 | one request per pause under double-click; cards return after error |
| U-3 | Option button labels with option names | A-4 | S | P1 | distinct accessible names |
| U-4 | Step indicator (medical → travel → logistics → final) and "Approve and continue" wording | IR-6 | S | P1 | users can name the current step |
| U-5 | Medical disclaimer at the medical pause; evidence text ≥ 12 px, AA contrast | A-6 | S | P1 | AA contrast; note visible before choosing |
| U-6 | Dialog semantics for `LiquidGlassModal` | A-3 | S | P2 | axe clean |
| U-7 | Abort on unmount / new request; timeout message | IR-2, IR-3 | S-M | P2 | navigation closes the stream; timeout message shown |
| U-8 | Persist final proposal and last pause; history shows status | IR-4 (FE-01) | M | P1 (demo credibility) | reload at each pause restores cards; finalized plan in history |
| U-9 | Browser E2E with the official `webapp-testing` skill (read first; install needs approval) through finalize and reload | B3 gap | M | P2 | scripted run reaches plan_finalized and survives reload |
| U-10 | 5-participant task test on the demo scenario | UX evidence | M | P2 | completion rate, errors, time recorded |
