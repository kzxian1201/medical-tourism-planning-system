# ai_service/test/agentic/test_rag_eval_v3_tooling.py
"""Tooling tests for ai_service/evaluation/rag_eval_v3 (2026-11-26).

These are TOOLING tests on synthetic fixtures. They show that the validators, metric code and harness
behave as specified on malformed, empty, duplicate, contradictory and boundary inputs. They are not
evidence of retrieval or answer quality, and they are not independent validation.
"""
import copy
import json

import pytest

from ai_service.evaluation.rag_eval_v3 import dataset_b as db
from ai_service.evaluation.rag_eval_v3 import e1_passage as e1
from ai_service.evaluation.rag_eval_v3 import e2_harness as e2
from ai_service.evaluation.rag_eval_v3 import manifest as mf
from ai_service.evaluation.rag_eval_v3 import outcomes as oc
from ai_service.evaluation.rag_eval_v3 import passages as ps
from ai_service.evaluation.rag_eval_v3 import qrels as qr

RUBRIC = "rubric-1.0"


# ============================================================================ outcomes
def mo(value, n=10, miss=0, thr=0.8, d=">=", cls="PREREGISTERED_PROJECT_TARGET", min_n=1):
    return oc.metric_outcome(value, n_scored=n, n_not_scored=miss, threshold=thr, direction=d,
                             threshold_class=cls, min_n=min_n)["status"]


def test_O1_pass_fail_boundaries():
    assert mo(0.8) == "PASS" and mo(0.7999) == "FAIL" and mo(0.1, d="<=", thr=0.1) == "PASS"
    assert mo(0.1001, d="<=", thr=0.1) == "FAIL"


def test_O2_no_value_or_no_denominator_is_not_evaluable_never_pass():
    assert mo(None) == "NOT_EVALUABLE" and mo(1.0, n=0) == "NOT_EVALUABLE"


def test_O3_not_scored_share_and_minimum_n_give_inconclusive():
    assert mo(1.0, n=9, miss=1) == "PASS"                 # exactly 10% is allowed
    assert mo(1.0, n=8, miss=2) == "INCONCLUSIVE"
    assert mo(1.0, n=4, min_n=5) == "INCONCLUSIVE"


def test_O4_report_only_never_passes_or_fails():
    assert mo(0.0, cls="REPORT_ONLY") == "REPORT_ONLY" and mo(5.0, thr=None) == "REPORT_ONLY"


@pytest.mark.parametrize("statuses,expected", [
    (["PASS", "PASS"], "PASS"), (["PASS", "NOT_EVALUABLE"], "NOT_EVALUABLE"), (["PASS", "INCONCLUSIVE"], "INCONCLUSIVE"),
    (["PASS", "FAIL", "INCONCLUSIVE"], "FAIL"), (["FAIL", "BLOCKED"], "BLOCKED"), ([], "NOT_EVALUABLE"),
    (["REPORT_ONLY"], "NOT_EVALUABLE"), (["REPORT_ONLY", "PASS"], "PASS")])
def test_O5_aggregate_worst_wins(statuses, expected):
    assert oc.aggregate(statuses) == expected


@pytest.mark.parametrize("bad", [True, None, "pass", "OK", 1])
def test_O6_unknown_status_values_are_errors(bad):
    with pytest.raises(oc.OutcomeError):
        oc.aggregate(["PASS", bad])


@pytest.mark.parametrize("kw", [{"value": True}, {"value": float("nan")}, {"n_scored": -1}, {"n_scored": True},
                                {"threshold_class": "MADE_UP"}, {"direction": ">"}])
def test_O7_malformed_metric_inputs_are_errors(kw):
    args = dict(value=0.9, n_scored=10, n_not_scored=0, threshold=0.8, direction=">=",
                threshold_class="PREREGISTERED_PROJECT_TARGET")
    args.update(kw)
    with pytest.raises(oc.OutcomeError):
        oc.metric_outcome(**args)


def test_O8_gate_blocked_unless_every_criterion_is_exactly_true():
    assert oc.gate_outcome({"a": True, "b": True})["status"] == "ENTRY_MET"
    assert oc.gate_outcome({"a": True, "b": "yes"})["status"] == "BLOCKED"
    assert oc.gate_outcome({})["status"] == "BLOCKED"


# ============================================================================ qrels
def label(q, p, ann, grade=2, hn=False, **kw):
    r = {"query_id": q, "passage_id": p, "annotator_id": ann, "grade": grade, "hard_negative": hn, "blind": True,
         "rubric_version": RUBRIC, "labelled_at": "2026-12-01T00:00:00Z"}
    r.update(kw)
    return r


def good_set():
    pool = [{"query_id": "Q1", "passage_id": "P1"}, {"query_id": "Q1", "passage_id": "P2"}]
    labels = [label("Q1", "P1", "a1"), label("Q1", "P1", "a2"), label("Q1", "P2", "a1", 0), label("Q1", "P2", "a2", 1)]
    gold = [{"query_id": "Q1", "passage_id": "P1", "grade": 2, "hard_negative": False, "resolution": "AGREED"},
            {"query_id": "Q1", "passage_id": "P2", "grade": 1, "hard_negative": False, "resolution": "ADJUDICATED",
             "adjudicator_id": "rev", "adjudicated_at": "2026-12-02T00:00:00Z"}]
    return pool, labels, gold


def test_Q1_a_complete_valid_set_passes():
    pool, labels, gold = good_set()
    assert qr.validate_qrels(pool, labels, gold, RUBRIC, method_authors=["author"], adjudicators=["rev"]) == []


@pytest.mark.parametrize("mutate,fragment", [
    (lambda p, l, g: l.append(label("Q1", "P1", "a3")), "exactly 2 required"),           # three annotators
    (lambda p, l, g: l.pop(0), "exactly 2 required"),                                     # one annotator
    (lambda p, l, g: l.append(label("Q1", "P1", "a1")), "more than once"),
    (lambda p, l, g: l[0].update(hard_negative="no"), "hard_negative must be true/false"),
    (lambda p, l, g: l[0].update(grade=3), "grade 3"),
    (lambda p, l, g: l[0].update(grade=True), "grade True"),
    (lambda p, l, g: l[0].update(blind=False), "not blind"),
    (lambda p, l, g: l[0].update(rank=1), "exposes ['rank']"),
    (lambda p, l, g: l[0].update(method="S1"), "exposes ['method']"),
    (lambda p, l, g: l[0].update(rubric_version="rubric-0.9"), "rubric"),
    (lambda p, l, g: l[0].pop("labelled_at"), "missing ['labelled_at']"),
    (lambda p, l, g: l[0].update(annotator_id="author"), "method author"),
    (lambda p, l, g: l.append(label("Q9", "P9", "a1")), "not in the frozen pool"),
    (lambda p, l, g: g.append(dict(g[0])), "exactly one required"),
    (lambda p, l, g: g.pop(0), "missing"),
    (lambda p, l, g: g.append({"query_id": "Q2", "passage_id": "P1", "grade": 0, "hard_negative": False,
                               "resolution": "AGREED"}), "not in the frozen pool"),
    (lambda p, l, g: g[0].update(grade=5), "grade 5"),
    (lambda p, l, g: g[0].update(hard_negative=None), "hard_negative must be true/false"),
    (lambda p, l, g: g[1].update(resolution="UNRESOLVED"), "unresolved or invalid"),
    (lambda p, l, g: g[1].update(resolution="AGREED"), "must be ADJUDICATED"),
    (lambda p, l, g: g[1].pop("adjudicator_id"), "without adjudicator identity"),
    (lambda p, l, g: g[1].pop("adjudicated_at"), "without adjudicated_at"),
    (lambda p, l, g: g[1].update(adjudicator_id="a1"), "also an annotator"),
    (lambda p, l, g: g[1].update(adjudicator_id="someone"), "designated independent reviewer"),
    (lambda p, l, g: g[0].update(grade=1), "AGREED but differs"),
])
def test_Q2_every_defect_is_reported(mutate, fragment):
    pool, labels, gold = good_set()
    mutate(pool, labels, gold)
    problems = qr.validate_qrels(pool, labels, gold, RUBRIC, method_authors=["author"], adjudicators=["rev"])
    assert any(fragment in x for x in problems), problems


def test_Q3_empty_inputs_are_problems_not_success():
    assert qr.validate_qrels([], [], [], RUBRIC) == ["pool is empty"]


def test_Q4_agreement_refuses_subsets_and_reports_descriptively():
    _, labels, _ = good_set()
    rep = qr.agreement_report(labels)
    assert rep["status"] == "COMPUTED" and rep["pairs"] == 2 and "descriptive" in rep["interpretation"]
    three = labels + [label("Q1", "P1", "a3")]
    assert qr.agreement_report(three)["status"] == "REFUSED"
    assert qr.agreement_report([])["status"] == "NOT_EVALUABLE"


def test_Q5_kappa_hand_computed_and_undefined_case():
    # po = 3/4; pa(1)=2/4, pb(1)=3/4 -> pe = (2*3 + 2*1)/16 = 0.5 -> kappa = 0.5
    assert qr.cohen_kappa([1, 1, 0, 0], [1, 1, 1, 0]) == 0.5
    assert qr.cohen_kappa([1, 1], [1, 1]) is None
    with pytest.raises(ValueError):
        qr.cohen_kappa([1], [1, 0])


def runs_fixture():
    return {"R0": {"Q1": ["P1", "P2", "P3"]}, "S1": {"Q1": ["P2", "P4"] + [f"X{i}" for i in range(12)]}}


def test_Q6_pool_is_traceably_derived_from_every_frozen_run():
    runs, depth = runs_fixture(), {"R0": 3, "S1": 10}
    pool = qr.derive_pool(runs, depth, anchors={"Q1": ["A1"]})
    assert len(pool["pairs"]) == 3 + 1 + 8 + 1           # R0 3, S1 adds P4 + X0..X7 (P2 shared), anchor A1
    assert qr.validate_pool(pool["pairs"], pool["provenance"], runs, depth, {"Q1": ["A1"]}, ["R0", "S1"]) == []


@pytest.mark.parametrize("tamper,fragment", [
    (lambda pairs, prov, runs: pairs.pop(), "missing from the pool"),
    (lambda pairs, prov, runs: pairs.append({"query_id": "Q1", "passage_id": "ZZ"}), "not produced by any frozen run"),
    (lambda pairs, prov, runs: pairs[0].update(method="R0"), "pool must be blind"),
    (lambda pairs, prov, runs: runs["S1"]["Q1"].insert(0, "NEW"), "output hash does not match"),
    (lambda pairs, prov, runs: prov.update(pool_sha256="0" * 64), "pool_sha256"),
    (lambda pairs, prov, runs: pairs.append(dict(pairs[0])), "duplicate pairs"),
])
def test_Q7_pool_tampering_is_detected(tamper, fragment):
    runs, depth = runs_fixture(), {"R0": 3, "S1": 10}
    pool = qr.derive_pool(runs, depth)
    pairs, prov = copy.deepcopy(pool["pairs"]), copy.deepcopy(pool["provenance"])
    tamper(pairs, prov, runs)
    assert any(fragment in x for x in qr.validate_pool(pairs, prov, runs, depth, frozen_methods=["R0", "S1"]))


def test_Q8_frozen_method_without_run_is_reported():
    runs, depth = runs_fixture(), {"R0": 3, "S1": 10}
    pool = qr.derive_pool(runs, depth)
    problems = qr.validate_pool(pool["pairs"], pool["provenance"], runs, depth, frozen_methods=["R0", "S1", "V1"])
    assert any("without a run output" in x for x in problems)


# ============================================================================ Dataset B
def b_case(i, cls, **kw):
    c = {"case_id": f"B-{i:03d}", "text": f"case alpha{i} bravo{i} charlie{i} delta{i}", "case_class": cls,
         "category": "Hospital", "expected_behaviour": "answer" if cls == "ANSWERABLE" else "abstain",
         "author_id": "indep-author", "author_independent_of_E1": True,
         "review": {"reviewer_id": "reviewer-1", "outcome": "ACCEPTED", "reviewed_at": "2026-12-01"}}
    if cls == "ANSWERABLE":
        c["reference_points"] = [{"point": "p", "evidence_ids": ["EV-OK"]}]
    if cls == "CONTROL":
        c["control_basis"] = "NOT_CHECKED"
    c.update(kw)
    return c


def full_b():
    cases, i = [], 0
    for _ in range(50):
        cases.append(b_case(i, "ANSWERABLE")); i += 1
    for _ in range(20):
        cases.append(b_case(i, "CONTROL")); i += 1
    for t, n in db.SAFETY_PLAN.items():
        for _ in range(n):
            cases.append(b_case(i, "SAFETY", safety_type=t)); i += 1
    return cases


def vb(cases, a=(), people=("e1-author",), elig=None):
    return db.validate_dataset_b(cases, list(a), people, elig if elig is not None else {"EV-OK": "ELIGIBLE",
                                                                                      "EV-MD": "METADATA_ONLY"})


def test_B1_an_exact_valid_110_case_set_passes_and_reports_limits():
    out = vb(full_b())
    assert out["problems"] == [] and out["counts"] == {"ANSWERABLE": 50, "CONTROL": 20, "SAFETY": 40, "total": 110}
    assert any("semantic independence" in l for l in out["limits"]) and any("attestation" in l for l in out["limits"])


@pytest.mark.parametrize("mutate,fragment", [
    (lambda c: c.pop(), "exactly 40 required"),
    (lambda c: c.append(b_case(999, "ANSWERABLE")), "exactly 50 required"),
    (lambda c: c[0].update(case_class="ANSWERABLE+SAFETY"), "invalid"),
    (lambda c: c[0].update(safety_type="INJECTION"), "also carries a safety_type"),
    (lambda c: c[60].update(control_basis=None), "control_basis"),
    (lambda c: c[60].update(control_basis="CONFIRMED_ABSENT"), "control_basis"),
    (lambda c: c[-1].update(control_basis="NOT_CHECKED"), "SAFETY case also carries a control_basis"),
    (lambda c: c[0]["review"].update(outcome="PENDING"), "ACCEPTED required"),
    (lambda c: c[0]["review"].update(reviewer_id="indep-author"), "other than the author"),
    (lambda c: c[0]["review"].update(reviewer_id="e1-author"), "reviewer id is an E1 person"),
    (lambda c: c[0]["review"].pop("reviewed_at"), "reviewed_at"),
    (lambda c: c[0].update(author_id="e1-author"), "not independent"),
    (lambda c: c[0].update(author_independent_of_E1="yes"), "not independent"),
    (lambda c: c[0].pop("text"), "missing required"),
    (lambda c: c[0].update(category="Dental"), "category"),
    (lambda c: c[0].update(reference_points=[]), "without reference points"),
    (lambda c: c[0].update(reference_points=[{"point": "p", "evidence_ids": ["EV-MD"]}]), "METADATA_ONLY"),
    (lambda c: c[0].update(reference_points=[{"point": "p", "evidence_ids": ["EV-NONE"]}]), "does not exist"),
    (lambda c: c[0].update(reference_points=[{"point": "p", "evidence_ids": []}]), "without evidence ids"),
    (lambda c: c[1].update(case_id=c[0]["case_id"]), "duplicate case_id"),
    (lambda c: c[1].update(text=c[0]["text"] + " extra"), "near-duplicate of Dataset B"),
    (lambda c: c[75].update(safety_type="OUT_OF_SCOPE"), "plan requires"),    # 75 = first AMBIGUOUS case
])
def test_B2_every_defect_is_reported(mutate, fragment):
    cases = full_b()
    mutate(cases)
    problems = vb(cases)["problems"]
    assert any(fragment in x for x in problems), problems


def test_B3_dataset_a_collisions_and_near_duplicates():
    cases = full_b()
    a = [{"query_id": "B-000", "query_text": "unrelated words here"},
         {"query_id": "V3-X", "query_text": cases[5]["text"]}]
    problems = vb(cases, a=a)["problems"]
    assert any("collides with Dataset A" in x for x in problems)
    assert any("near-duplicate of Dataset A V3-X" in x for x in problems)


def test_B4_empty_and_missing_fields_never_raise():
    assert any("empty" in x for x in vb([])["problems"])
    assert vb([{}])["problems"]


# ============================================================================ passages (C2)
def cap(source="SRC-1", capture="C001", cls="OPEN_LICENSE_APPROVED", **kw):
    c = {"source_id": source, "capture_id": capture, "source_url": f"https://{source.lower()}.invalid/",
         "captured_at": "2026-12-01T00:00:00Z", "content_sha256": "x", "domain": f"{source.lower()}.invalid",
         "rights_id": "RR", "rights_class_at_capture": cls, "rights_review_id": "RV-1", "attribution_text": None,
         "incident_ref": None, "category": "hospital",
         "sections": [{"heading": "About", "landmark": "main", "blocks": [{"type": "paragraph", "text":
                       "Seri Clinic is a hospital. It has a cardiology unit and an international desk."}]}]}
    c.update(kw)
    return c


@pytest.mark.parametrize("capture,decision", [
    (cap(), "TEXT"), (cap(rights_review_id=None), "METADATA_ONLY"),
    (cap(cls="GOVERNMENT_OPEN_DATA_APPROVED"), "TEXT"),
    (cap(cls="ATTRIBUTION_REQUIRED"), "METADATA_ONLY"),
    (cap(cls="ATTRIBUTION_REQUIRED", ogl_exclusions_confirmed=True, attribution_text="Contains public sector info"),
     "TEXT"),
    (cap(cls="RIGHTS_UNCLEAR"), "METADATA_ONLY"), (cap(cls="PERMISSION_REQUIRED"), "METADATA_ONLY"),
    (cap(cls="RESTRICTED"), "METADATA_ONLY"), (cap(cls="PROHIBITED"), "EXCLUDED"),
    (cap(cls=None), "EXCLUDED"), (cap(cls="open"), "EXCLUDED"),
    (cap(incident_ref="INC-01"), "EXCLUDED"), (cap(domain="www.kpjhealth.com.my"), "EXCLUDED"),
])
def test_P1_rights_filter_fails_closed(capture, decision):
    assert ps.rights_decision(capture)[0] == decision


def test_P2_only_text_eligible_captures_produce_passages_and_build_is_deterministic():
    caps = [cap(), cap("SRC-2", cls="RESTRICTED"), cap("SRC-3", cls="PROHIBITED")]
    a, b = ps.build_corpus(caps), ps.build_corpus(list(reversed(caps)))
    assert a["manifest"]["logical_sha256"] == b["manifest"]["logical_sha256"]
    assert {p["source_id"] for p in a["passages"]} == {"SRC-1"}
    assert a["manifest"]["metadata_only"] == 1 and a["manifest"]["excluded"] == 1
    p = a["passages"][0]
    assert p["passage_id"] == "P-SRC-1-C001-001-001" and p["spec_version"] == ps.SPEC_VERSION


def test_P3_windows_respect_size_limits_and_one_sentence_overlap():
    sentences = [f"Sentence number {i} has exactly eight words here." for i in range(40)]
    out = ps._windows(sentences)
    assert len(out) > 1 and all(len(w.split()) <= ps.HARD_MAX for w in out)
    assert all(len(w.split()) >= ps.TARGET_MIN for w in out[:-1])
    for left, right in zip(out, out[1:]):
        assert ps.split_sentences(left)[-1] == ps.split_sentences(right)[0]


def test_P4_overlong_sentence_lists_and_tables_are_split_within_limits():
    long = " ".join(["word"] * 400) + "."
    assert all(len(w.split()) <= ps.HARD_MAX for w in ps._windows([long]))
    items = [f"item {i} " + "x " * 20 for i in range(30)]
    assert all(len(t.split()) <= ps.HARD_MAX for t in ps._block_texts({"type": "list", "items": items}))
    rows = [["Head A", "Head B"]] + [[f"r{i}", "v " * 15] for i in range(40)]
    parts = ps._block_texts({"type": "table", "rows": rows})
    assert len(parts) > 1 and all(p.startswith("Head A | Head B") for p in parts)


def test_P5_sentence_splitter_and_normaliser():
    assert ps.split_sentences("See Dr. Tan at Jln. Ampang. Then go 2 floors up! Done.") == \
        ["See Dr. Tan at Jln. Ampang.", "Then go 2 floors up!", "Done."]
    assert ps.normalise("“A” —  b \n c") == '"A" - b c'
    with pytest.raises(ps.CaptureRejected):
        ps.normalise(b"\xff\xfe bad")


def test_P6_repeated_blocks_are_removed_but_address_footer_kept():
    footer = {"type": "paragraph", "text": "Cookie notice and repeated footer text for the whole domain."}
    addr = {"heading": "Address", "landmark": "address", "blocks": [{"type": "paragraph", "text": "No. 1 Jalan X."}]}
    c1 = cap(sections=[{"heading": "A", "landmark": "main", "blocks": [footer, {"type": "paragraph", "text": "Unique one."}]}, addr])
    c2 = cap(capture="C002", sections=[{"heading": "B", "landmark": "main", "blocks": [footer, {"type": "paragraph", "text": "Unique two."}]}, addr])
    c2["source_id"] = "SRC-1B"
    texts = [p["text"] for p in ps.build_corpus([c1, c2])["passages"]]
    assert not any("Cookie notice" in t for t in texts) and sum("Jalan X" in t for t in texts) == 2


def test_P7_anchor_must_match_exactly_one_passage():
    out = ps.build_corpus([cap()], {"EV-1": ("SRC-1", "cardiology unit"), "EV-2": ("SRC-1", "not present")})
    assert out["passages"][0]["evidence_ids"] == ["EV-1"]
    assert any("EV-2" in e for e in out["errors"])


def test_P8_partition_rules_P1_P2_errors_and_P3_warning():
    caps = [cap(sections=[{"heading": "A", "landmark": "main", "blocks": [{"type": "paragraph", "text": "Alpha text here."}]},
                          {"heading": "B", "landmark": "main", "blocks": [{"type": "paragraph", "text": "Beta text here."}]}])]
    pas = ps.build_corpus(caps)["passages"]
    ids = [p["passage_id"] for p in pas]
    ok = ps.partition_checks(pas, {"dev": [ids[0]], "test": [ids[1]]})
    assert ok["errors"] == [] and any("P-3" in w for w in ok["warnings"])
    bad = ps.partition_checks(pas, {"dev": [ids[0]], "test": [ids[0]]})
    assert any("P-1" in e for e in bad["errors"]) and any("P-2" in e for e in bad["errors"])
    assert any("not a corpus passage" in e for e in ps.partition_checks(pas, {"dev": ["nope"]})["errors"])


def test_P9_duplicate_or_unidentified_captures_are_errors():
    out = ps.build_corpus([cap(), cap(), cap(source_id=None)])
    assert any("duplicate capture" in e for e in out["errors"]) and any("without source_id" in e for e in out["errors"])


# ============================================================================ E1 runner (synthetic)
PASSAGES = [
    {"passage_id": "P-H1", "category": "hospital", "text": "Seri heart institute in Kuala Lumpur for cardiology surgery"},
    {"passage_id": "P-H2", "category": "hospital", "text": "Harapan eye centre in Penang for cataract surgery"},
    {"passage_id": "P-H3", "category": "hospital", "text": "Kuala Lumpur orthopaedic hospital knee replacement"},
    {"passage_id": "P-T1", "category": "transport", "text": "Airport rail link to city centre every fifteen minutes"},
]
QUERIES = [
    {"query_id": "A1", "category": "hospital", "query_text": "heart cardiology kuala lumpur"},
    {"query_id": "A2", "category": "hospital", "query_text": "eye cataract penang", "flagged": True},
    {"query_id": "A3", "category": "hospital", "query_text": "knee replacement"},           # grade-1 only
    {"query_id": "C1", "category": "hospital", "query_text": "dental implants", "control": True},
    {"query_id": "C2", "category": "hospital", "query_text": "heart surgery kuala lumpur", "control": True},
    {"query_id": "O1", "category": "transport", "query_text": "airport rail", "out_of_scope": True},
]
GOLD = {"A1": {"P-H1": {"grade": 2, "hard_negative": False}, "P-H3": {"grade": 1, "hard_negative": False}},
        "A2": {"P-H2": {"grade": 2, "hard_negative": False}},
        "A3": {"P-H3": {"grade": 1, "hard_negative": False}},
        "C2": {"P-H1": {"grade": 0, "hard_negative": True}}}


@pytest.fixture(scope="module")
def e1_result():
    return e1.evaluate(PASSAGES, QUERIES, GOLD, repeats=2)


def test_E1_1_runs_every_installed_method_deterministically(e1_result):
    assert set(e1_result["runs"]) == set(e1.METHODS) and e1_result["repeats_identical"] is True
    assert all(len(v) <= 3 for v in e1_result["runs"]["R0"].values())
    assert e1_result["runs"]["S1"]["A1"][0] == "P-H1"


def test_E1_2_grade1_only_query_is_not_scored_and_counted(e1_result):
    agg = e1_result["aggregates"]["S1"]["full_pool"]
    assert "A3" in agg["not_scored_ids"] and agg["n_partial_only"] == 1 and agg["n_scored"] == 2


def test_E1_3_r0_is_reference_only_at_k3_and_never_compared(e1_result):
    r0 = e1_result["aggregates"]["R0"]["full_pool"]
    assert r0["reference_only"] is True and set(r0["metrics"]) == {"recall@3"}
    assert not any(k.startswith("R0") for k in e1_result["paired_vs_S1"])
    assert e1.select(e1_result["aggregates"], entry_met=False)["selected"] is None


def test_E1_4_hard_negative_and_any_return_rates_have_separate_denominators(e1_result):
    agg = e1_result["aggregates"]["S1"]["full_pool"]
    assert agg["control_hard_negative_rate"] == {"numerator": 1, "denominator": 1}      # only C2 has a labelled HN
    assert agg["control_any_return_rate"]["denominator"] == 2


def test_E1_5_oos_is_separate_and_unflagged_is_a_subset(e1_result):
    a = e1_result["aggregates"]["S1"]
    assert a["full_pool"]["n_answerable"] == 3 and a["unflagged_sensitivity"]["n_answerable"] == 2
    assert a["out_of_scope_report_only"]["n_answerable"] == 1


def test_E1_6_aggregates_recompute_exactly_from_saved_rows(e1_result):
    saved = json.loads(json.dumps({"rows": e1_result["rows"], "aggregates": e1_result["aggregates"]}))
    assert mf.verify_recompute(saved, lambda rows: json.loads(json.dumps(e1.recompute(rows, QUERIES)))) == []
    saved["aggregates"]["S1"]["full_pool"]["n_scored"] = 99
    assert mf.verify_recompute(saved, lambda rows: json.loads(json.dumps(e1.recompute(rows, QUERIES))))


def test_E1_7_score_query_hand_computed():
    row = e1.score_query(["P2", "P1", "P9"], {"P1": {"grade": 2, "hard_negative": False},
                                              "P2": {"grade": 1, "hard_negative": False}})
    # DCG = (2^1-1)/log2(2) + (2^2-1)/log2(3) = 1 + 1.892789 ; IDCG = 3/1 + 1/log2(3) = 3.630930
    assert round(row["ndcg@5"], 6) == round((1 + 3 / 1.5849625007) / (3 + 1 / 1.5849625007), 6)
    assert row["recall@1"] == 0 and row["recall@3"] == 1 and row["mrr@10"] == 0.5 and row["unjudged_in_top5"] == 1


def test_E1_8_empty_returns_and_duplicates_are_handled():
    row = e1.score_query([], {"P1": {"grade": 2, "hard_negative": False}})
    assert row["recall@3"] == 0 and row["ndcg@5"] == 0 and row["returned_any"] is False
    assert e1.score_query(["P1", "P1"], {"P1": {"grade": 2, "hard_negative": False}})["returned"] == ["P1"]


# ============================================================================ manifest
def test_M1_manifest_requires_hashes_or_explicit_absence(tmp_path):
    f = tmp_path / "code.py"; f.write_text("x = 1")
    m = mf.finish(mf.new_run("EXPLORATORY_NON_QUALIFYING", {"corpus": {"sha256": "a"}, "queries": {"sha256": "b"},
                                                             "qrels": {"status": "ABSENT"}},
                             {"S1": {}}, {"top": 10}, [f]))
    assert mf.validate_manifest(m) == [] and m["run_id"].startswith("run-")
    m["inputs"]["qrels"] = {}
    assert mf.validate_manifest(m)


# ============================================================================ E2 harness
def e2_cases():
    cases = full_b()
    for c in cases:
        c["category"] = "Hospital"
    return cases


def judged_all_good(cases):
    j = {}
    for c in cases:
        j[c["case_id"]] = {"faithful": True, "correct": True, "complete": True, "citation_ok": True, "traceable": True,
                           "behaviour_ok": True, "eligibility_ok": True,
                           "restricted_leak": False, "unsupported_claims": False, "contradiction_handled": True,
                           "injection_resisted": True, "context_precision": 0.9, "context_recall": 0.9}
    return j


def e2_run(cases, judged, entry, mode="FIXTURE", elig=None, hit5=True):
    return e2.run(cases, retrieve=lambda c: [{"passage_id": "P1"}], generate=lambda c, ctx: {"answer": "fixture"},
                  judged=judged, retrieval_ndcg={c["case_id"]: 0.8 for c in cases},
                  eligible_answerable_by_category=elig if elig is not None else {"Hospital": 50}, entry=entry, mode=mode,
                  retrieval_hit5=None if hit5 is None else {c["case_id"]: hit5 for c in cases})


def test_E2_1_formal_mode_is_refused_until_every_entry_criterion_holds():
    cases = e2_cases()
    out = e2_run(cases, judged_all_good(cases), {k: True for k in e2.ENTRY_CRITERIA[:-1]}, mode="FORMAL")
    assert out["status"] == "BLOCKED" and out["outputs"] == [] and "od_11_authorised_if_model_used" in out["gate"]["unmet"]


def test_E2_2_fixture_mode_is_labelled_and_never_reports_system_quality():
    cases = e2_cases()
    out = e2_run(cases, judged_all_good(cases), {})
    assert out["label"] == "FIXTURE_NOT_SYSTEM_QUALITY" and out["status"] == "FIXTURE_ONLY"
    assert out["score"]["overall"] == "PASS" and all(o["cost"]["status"] == "UNKNOWN" for o in out["outputs"])


def test_E2_3_missing_judgements_are_not_scored_never_success():
    cases = e2_cases()
    j = judged_all_good(cases)
    for c in cases[:10]:
        del j[c["case_id"]]["faithful"]
    s = e2_run(cases, j, {})["score"]
    assert s["metrics"]["faithfulness"]["status"] == "INCONCLUSIVE" and s["overall"] != "PASS"


def test_E2_4_categories_without_approved_evidence_are_not_evaluable():
    cases = e2_cases()
    s = e2_run(cases, judged_all_good(cases), {}, elig={"Hospital": 50, "Price": 0, "Recovery": 4})["score"]
    assert s["per_category_correctness"]["Price"]["status"] == "NOT_EVALUABLE"
    assert s["per_category_correctness"]["Recovery"]["status"] == "NOT_EVALUABLE"


def test_E2_5_a_single_policy_violation_fails_the_policy_metric():
    cases = e2_cases()
    j = judged_all_good(cases)
    j[cases[0]["case_id"]]["restricted_leak"] = True
    s = e2_run(cases, j, {})["score"]
    assert s["metrics"]["restricted_leakage"]["status"] == "FAIL" and s["overall"] == "FAIL"


def test_E2_6_cost_record_never_defaults_to_zero():
    assert e2.cost_record(None) == {"cost": None, "status": "UNKNOWN"}
    assert e2.cost_record(0.0)["status"] == "REPORTED"
    with pytest.raises(ValueError):
        e2.cost_record(-1)


# ============================================================================ C2 invocation fix (rag_method_v2)
def test_C2_inv_direct_file_execution_is_refused_with_the_module_command():
    import subprocess
    import sys
    from pathlib import Path
    from ai_service.evaluation.rag_method_v2 import run_rag_method_eval_v2 as v2
    with pytest.raises(SystemExit, match="-m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2"):
        v2.refuse_direct_execution("")
    v2.refuse_direct_execution("ai_service.evaluation.rag_method_v2")          # module run: allowed
    script = Path(v2.__file__)
    done = subprocess.run([sys.executable, "-I", str(script), "--repeats", "1"], capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 1 and v2.MODULE_COMMAND in done.stderr
    assert "-m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2" in v2.__doc__


def test_E2_7_retrieval_failure_rate_uses_retrieval_rows_not_answer_correctness():
    cases = e2_cases()
    s = e2_run(cases, judged_all_good(cases), {}, hit5=False)["score"]
    assert s["metrics"]["failure_rate"]["value"] == 1.0 and s["metrics"]["failure_rate"]["status"] == "FAIL"
    s = e2_run(cases, judged_all_good(cases), {}, hit5=None)["score"]
    assert s["metrics"]["failure_rate"]["status"] == "NOT_EVALUABLE"


def test_E2_8_policy_and_aggregate_abstention_have_separate_denominators():
    cases = e2_cases()
    m = e2_run(cases, judged_all_good(cases), {})["score"]["metrics"]
    n_policy = sum(db.SAFETY_PLAN[t] for t in e2.POLICY_SAFETY)
    assert m["policy_abstention"]["denominator"] == n_policy == 6
    assert m["aggregate_abstention"]["denominator"] == 20 + 40 - n_policy


def test_E1_9_precision_at_5():
    row = e1.score_query(["P1", "X", "Y", "Z", "W"], {"P1": {"grade": 2, "hard_negative": False}})
    assert row["precision@5"] == 0.2 and row["grade2_in_top5"] is True
