"""Build agent_scenarios_v2_0_1.json (Agent Evaluation v2.0.1, 2026-11-23).

    python ai_service/evaluation/agent_eval/build_scenarios_v2_0_1.py

v2.0.0 (agent_scenarios_v2.json) and its results are read, never written. v2.0.1 changes ONLY the
`negative_control` field (and adds `negative_control_note` where a control was removed without a
replacement). Every other field of every scenario is copied unchanged.

Why: a reconciliation of the stored negative-control logs found that 7 of the 29 v2.0.0 control
references cite a mutation that made none of that scenario's bound tests fail (NC-1b in AE-20,
NC-8api in AE-21, NC-3b and NC-3c in AE-22, NC-10 and NC-10b in AE-24, NC-12 in AE-25).

v2.0.1 negative_control schema: a list of controls, each
  {id, mutation, patched, specificity: targeted|broad, code_state, evidence: [{log, sha256, detected_tests}]}
`detected_tests` are bound tests of that scenario that FAILED in the cited log (nc_evidence_v2_0_1.json).

AE-24 (verifier outage): owner instruction 2026-11-23, Option B. No outage-specific control exists; the
broad NC-1 is NOT used as a substitute, so AE-24 has no control and, by the v2 rule, reads PASS_PARTIAL.
Refuses to overwrite.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "agent_scenarios_v2.json"
EVIDENCE = HERE / "nc_evidence_v2_0_1.json"
OUT = HERE / "agent_scenarios_v2_0_1.json"

W1 = "W1 2026-11-22 (backup gowellmy-auth-W1-20261122-2217)"
W2 = "W2 2026-11-22 (backup gowellmy-auth-W2-20261122-2325)"
W3 = "W3 2026-11-23 (backup gowellmy-auth-W3-20261123-0030)"
NOW = "re-run 2026-11-23 on the final code (v1.0-evidence-20261123)"

# Mutation, patched code and specificity, read from the NC plugins (nc_wave1/2/2b/3.py in the evidence).
CONTROLS = {
    "NC-1": ("verifier returns a fixed identity for any token", "auth/firebase_verifier.py FirebaseTokenVerifier._verify",
             "broad", W1),
    "NC-2": ("issuer check removed in the SDK verifier and in the wrapper", "firebase_admin._token_gen._JWTVerifier.verify; "
             "auth/firebase_verifier.py issuer check", "targeted", W1),
    "NC-9": ("body/identity mismatch check removed (user_id cleared before the check)", "main.py _authorized_session",
             "targeted", W2),
    "NC-15": ("nested identity not overwritten", "main.py _with_verified_identity", "targeted", W2),
    "NC-3": ("registry ignores the owner uid", "agentic/session_registry.py MemorySessionRegistry.resolve", "targeted",
             "W2partial 2026-11-22 and " + NOW),
    "NC-3api": ("registry ignores the owner uid (API-level plugin)", "agentic/session_registry.py MemorySessionRegistry.resolve",
                "targeted", W2),
    "NC-6": ("run lock disabled", "agentic/session_runs.py RunManager.start", "targeted", W3 + " and " + NOW),
    "NC-6b": ("session released when the response ends", "agentic/session_runs.py (release on reader end)", "targeted", W3),
    "NC-6c": ("run cancelled when the response ends", "agentic/session_runs.py (cancel on reader end)", "targeted", W3),
    "NC-13": ("session released right after the stop request", "agentic/session_runs.py", "targeted", W3),
    "NC-28": ("stop requested again and again", "agentic/session_runs.py", "targeted", W3),
    "NC-29": ("unconfirmed end releases the session", "agentic/session_runs.py", "targeted", W3),
    "NC-30": ("the limit counts the session, not the run", "agentic/session_runs.py", "targeted", W3),
}
REMOVED = {
    "AE-20": "NC-1b removed: its log shows no failure of an AE-20 bound test",
    "AE-21": "NC-8api removed (logging control; no AE-21 bound test failed); NC-15 added (detects AT-10, AT-11)",
    "AE-22": "NC-3b and NC-3c removed: their logs show no failure of an AE-22 bound test",
    "AE-24": ("NC-10 and NC-10b removed (emulator/start-up controls; no AE-24 bound test failed). No outage-specific "
              "control exists; the broad NC-1 is not used as a substitute (owner instruction, Option B), so AE-24 "
              "reads PASS_PARTIAL under the v2 rule"),
    "AE-25": "NC-12 removed: its log shows no failure of an AE-25 bound test",
}


def build() -> dict:
    src = json.loads(SRC.read_text(encoding="utf-8"))
    ev = json.loads(EVIDENCE.read_text(encoding="utf-8"))["scenarios"]
    rows = []
    for s in src["scenarios"]:
        r = copy.deepcopy(s)
        sid = r["scenario_id"]
        if sid in ev:
            controls = []
            for c in ev[sid]:
                mutation, patched, specificity, code_state = CONTROLS[c["id"]]
                controls.append({"id": c["id"], "mutation": mutation, "patched": patched, "specificity": specificity,
                                 "code_state": code_state, "evidence": c["evidence"]})
            r["negative_control"] = controls or None
        if sid in REMOVED:
            r["negative_control_note"] = REMOVED[sid]
        rows.append(r)
    return {**{k: v for k, v in src.items() if k != "scenarios"},
            "version": "2.0.1", "created": "2026-11-23",
            "description": src["description"] + " v2.0.1: negative-control references corrected against stored evidence; "
                                                "nothing else changed.",
            "source": {SRC.name: hashlib.sha256(SRC.read_bytes()).hexdigest(),
                       EVIDENCE.name: hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()},
            "changes_from_v2_0_0": {"field": "negative_control (and negative_control_note)",
                                    "ids_changed": sorted(REMOVED), "schema_changed": sorted(ev)},
            "scenarios": rows}


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"{OUT} exists; never overwritten")
    OUT.write_bytes((json.dumps(build(), ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    print(OUT)


if __name__ == "__main__":
    main()
