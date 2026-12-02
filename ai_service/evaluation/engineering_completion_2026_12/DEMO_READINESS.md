# Demo readiness assessment (2026-12-01)

| Demo | Ready? | Basis |
|---|---|---|
| Scripted demo journey (`GOCARE_DEMO_MODE=1`) | **READY** | SYS-01: 30/30 finalised. The B3 and FC browser tests pass on the local stack |
| Signed-out UI and auth gates | **READY** | 12/12 browser tests pass |
| Signed-in UI journey | **NOT VERIFIED** in this cycle | Needs the synthetic account |
| Retrieval comparison (offline benchmark) | **READY** | Reproducible; parity with history proven |
| Ground-truth governance story | **READY** | v1.0 preserved; v1.1 validated; review limits stated |
| Live-model journey | **NOT READY** | The last live run failed (zero-match lookups). The fixes are untested live, and the keyword default still finds nothing on the replay |
| Production | **NO-GO** | See KNOWN_LIMITATIONS.md |

**Disclose in any demo:**
- The demo agents are scripted.
- The provider data is synthetic.
- Live planning has not been re-validated since the retrieval fixes.
