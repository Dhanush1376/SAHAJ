"""Ranking (Alg. 3, TreeSHAP), citation checking (Eq. 9), document confidence/risk (Alg. 4), audit."""
import math
from datetime import date

import numpy as np
import pytest

from app.config import get_settings
from app.core.generation import Sentence, verify_sentence


# ---- ranking -----------------------------------------------------------------------
def _elig(outcomes, missing=()):
    return {"trace": [{"outcome": o} for o in outcomes], "missing_attributes": list(missing)}


def test_features_match_table2():
    from app.core.ranking import FEATURES, features

    sch = {"level": "state", "benefit_type": "pension", "last_verified": "2026-01-01",
           "target_group": {"occupation": ["farmer"], "state": ["Punjab"]}}
    prof = {"occupation": {"value": "farmer", "confidence": 1.0}}
    f = features(sch, 0.8, _elig(["T", "T", "U", "F"], ["income"]), prof, today=date(2026, 12, 31))
    assert f["x_sim"] == 0.8 and f["x_T"] == 0.5 and f["x_U"] == 0.25 and f["x_F"] == 0.25 and f["x_miss"] == 1
    assert f["x_match"] == 0.5                      # occupation matches, state absent from profile
    assert f["x_level_state"] == 1 and f["x_type_pension"] == 1 and sum(f[k] for k in f if k.startswith("x_type")) == 1
    assert math.isclose(f["x_rec"], math.exp(-364 / get_settings().recency_tau_days))
    assert set(f) == set(FEATURES)


def test_explanations_follow_shap_sign():
    from app.core.ranking import FEATURES, explain

    phi = [0.0] * len(FEATURES)
    phi[FEATURES.index("x_U")] = -0.9
    phi[FEATURES.index("x_sim")] = 0.4
    out = explain(phi, {k: 0 for k in FEATURES}, 2)
    assert out[0]["feature"] == "x_U" and out[0]["direction"] == "down" and "need information" in out[0]["text"]
    assert out[1]["feature"] == "x_sim" and out[1]["direction"] == "up"


def test_untrained_mode_is_explicit_and_has_no_shap(client):
    from app.core.ranking import rank
    res = rank([{"scheme_id": "A", "features": {"x_sim": 0.2}}, {"scheme_id": "B", "features": {"x_sim": 0.9}}])
    if res["mode"] == "untrained":
        assert [r["scheme_id"] for r in res["ranked"]] == ["B", "A"] and res["ranked"][0]["shap"] is None


def test_training_lambdamart_and_treeshap_additivity(client, auth):
    r = client.post("/api/admin/ranking/scenarios", json={"n": 24, "seed": 5}, headers=auth["admin"])
    assert r.status_code == 200, r.text
    r = client.post("/api/admin/ranking/train", json={"use_synthetic_labels": False}, headers=auth["admin"])
    assert r.status_code == 409  # no expert labels yet: refuse rather than fabricate
    r = client.post("/api/admin/ranking/train", json={"use_synthetic_labels": True}, headers=auth["admin"])
    assert r.status_code == 200, r.text
    meta = r.json()
    assert meta["synthetic_labels"] is True and meta["objective"].startswith("rank:ndcg")
    from app.core.ranking import FEATURES, active_model, vec, rank
    import xgboost as xgb
    m = active_model()
    X = np.random.default_rng(0).random((10, len(FEATURES))).astype(np.float32)
    d = xgb.DMatrix(X, feature_names=FEATURES)
    contrib = m.booster.predict(d, pred_contribs=True)
    assert np.allclose(contrib.sum(1), m.booster.predict(d, output_margin=True), atol=1e-4)  # Eq. 19
    out = rank([{"scheme_id": "S", "features": dict(zip(FEATURES, map(float, X[0])))}])
    assert out["mode"] == "trained" and "SYNTHETIC" in out["notice"] and len(out["ranked"][0]["why"]) == 3


def test_expert_label_validation(client, auth):
    sc = client.get("/api/admin/ranking/scenarios", headers=auth["admin"]).json()["items"][0]
    pair = sc["pairs"][0]
    ok = client.post("/api/admin/ranking/labels", json={"scenario_id": sc["scenario_id"], "scheme_id": pair["scheme_id"], "grade": 3},
                     headers=auth["admin"])
    assert ok.status_code == 200 and ok.json()["label_source"] == "expert"
    bad = client.post("/api/admin/ranking/labels", json={"scenario_id": sc["scenario_id"], "scheme_id": pair["scheme_id"], "grade": 7},
                      headers=auth["admin"])
    assert bad.status_code == 422


# ---- citation verification (Eq. 9) ----------------------------------------------------
E = {"c1": {"text": "The applicant must be at least 60 years old and reside in Punjab.", "scheme_id": "S"}}


def test_citation_requires_nonempty_citations_in_E_and_nli():
    eta = 0.5
    assert verify_sentence(Sentence("Applicants must be 60 years old.", "fact", []), E, eta).ok is False
    s = verify_sentence(Sentence("Applicants must be 60 years old.", "fact", ["c9"]), E, eta)
    assert s.ok is False and "outside" in s.reason
    assert verify_sentence(Sentence("applicant must be at least 60 years old", "fact", ["c1"]), E, eta).ok is True
    s = verify_sentence(Sentence("The benefit is ₹9,000 per month for farmers in Kerala.", "fact", ["c1"]), E, eta)
    assert s.ok is False and s.nli_max < eta


def test_generated_answer_never_keeps_unverified_facts(client):
    from app.core import generation

    class Liar(generation.ExtractiveProvider):
        name = "test-liar"

        def draft(self, q, lang, ev, ctx):
            return [Sentence("Everyone receives ₹1 crore immediately.", "fact", [ev[0]["clause_id"]]),
                    Sentence(ev[0]["text"], "fact", [ev[0]["clause_id"]])]

    orig = generation.get_provider
    generation.get_provider = lambda: Liar()
    try:
        ev = [{"clause_id": "c1", "scheme_id": "S", "text": E["c1"]["text"], "source_title": "t", "source_url": "u",
               "similarity": 0.9, "kind": "eligibility"}]
        ans = generation.generate_answer("q", "en", ev, {}, [], {})
    finally:
        generation.get_provider = orig
    facts = [s for s in ans.sentences if s.kind == "fact"]
    assert len(facts) == 1 and facts[0].ok and len(ans.dropped) == 1 and ans.citation_faithfulness == 0.5
    assert any(s.kind == "notice" and "removed" in s.text for s in ans.sentences)


# ---- documents ---------------------------------------------------------------------
def test_field_confidence_geometric_mean_and_pattern_gate():
    from app.core.documents import Token, field_confidence

    toks = [Token("1,80,000", 0.9, (0, 0, 1, 1)), Token("/-", 0.4, (0, 0, 1, 1))]
    cf, pat, gm = field_confidence("annual_income", "1,80,000 /-", toks)
    assert pat and math.isclose(gm, math.sqrt(0.9 * 0.4)) and math.isclose(cf, gm)
    cf2, pat2, _ = field_confidence("certificate_number", "12", [Token("12", 0.99, (0, 0, 1, 1))])
    assert not pat2 and cf2 == 0.0  # 1_pat = 0


def test_relative_deviation_paper_example():
    from app.core.doc_risk import relative_deviation
    d = relative_deviation(150000, 180000, 1.0)
    assert round(d, 3) == 0.167 and d > 0.10


def test_text_layer_extraction_avoids_ocr(d4_dir):
    from app.core.documents import extract_fields, process_file
    d, certs = d4_dir
    c = certs["correct"]
    ocr = process_file((d / c.file).read_bytes(), c.mime)
    assert ocr.path == "text_layer" and ocr.engine == "pymupdf-text-layer"
    f = extract_fields(ocr)
    assert f["doc_type"] == "income_certificate"
    assert f["fields"]["annual_income"]["value"] == c.fields["annual_income"]
    assert f["fields"]["certificate_number"]["value"] == c.fields["certificate_number"]
    assert f["fields"]["name"]["value"] == c.fields["name"]
    assert all(v["confidence"] >= 0.85 for k, v in f["fields"].items() if k in ("annual_income", "certificate_number"))


def _assess(d4_dir, variant, stated_income=None):
    from app.core.doc_risk import assess
    from app.core.documents import extract_fields, process_file
    from app.services.repo import approved_rules
    d, certs = d4_dir
    c = certs[variant]
    ocr = process_file((d / c.file).read_bytes(), c.mime)
    f = extract_fields(ocr)
    stated = {"annual_income": {"value": stated_income, "confidence": 1.0, "source": "stated"}} if stated_income else {}
    return assess(fields=f["fields"], doc_type=f["doc_type"], rules=approved_rules("DEMO-PB-OAP-01"), stated=stated, ocr=ocr, mime=c.mime)


def test_risk_bounded_contributions_and_disclaimer(client, d4_dir):
    a = _assess(d4_dir, "correct", stated_income=None)
    assert 0 <= a["risk"] <= 1 and not a["route_to_review"] and "do not establish forgery" in a["disclaimer"]
    w = get_settings().risk_weights
    assert math.isclose(a["risk"], sum(w[k] * a["signals"][k]["value"] for k in w), abs_tol=1e-4)


def test_seeded_inconsistencies_raise_expected_signals(client, d4_dir):
    a = _assess(d4_dir, "rule_violation", stated_income=150000)
    assert a["signals"]["rule_violation"]["value"] == 1 and a["signals"]["stated_vs_certified_mismatch"]["value"] == 1
    assert a["route_to_review"] and "rule_violation" in a["critical_triggered"]
    assert math.isclose(sum(s["contribution"] for s in a["signals"].values()), 1.0, abs_tol=1e-3)
    assert _assess(d4_dir, "expired")["signals"]["out_of_validity_window"]["value"] == 1
    assert _assess(d4_dir, "bad_identifier")["signals"]["identifier_check_failed"]["value"] == 1
    assert _assess(d4_dir, "missing_field")["signals"]["missing_mandatory_fields"]["value"] > 0
    t = _assess(d4_dir, "tampered_font")
    assert t["signals"]["visual_layout_irregularity"]["value"] > 0
    assert any(x["field"] == "annual_income" for x in t["signals"]["visual_layout_irregularity"]["detail"])


def test_mismatch_within_tolerance_is_not_flagged(client, d4_dir):
    _, certs = d4_dir
    inc = certs["correct"].fields["annual_income"]
    a = _assess(d4_dir, "correct", stated_income=inc * 1.05)
    assert a["signals"]["stated_vs_certified_mismatch"]["value"] == 0  # delta 0.05 <= epsilon 0.10


@pytest.mark.ocr
def test_scanned_image_ocr(d4_dir):
    from app.core.documents import extract_fields, process_file
    d, certs = d4_dir
    c = certs["poor_scan"]
    ocr = process_file((d / c.file).read_bytes(), c.mime)
    assert ocr.path == "ocr" and ocr.tokens
    f = extract_fields(ocr)["fields"]
    assert "annual_income" in f and 0 <= f["annual_income"]["confidence"] <= 1


# ---- audit ---------------------------------------------------------------------------
def test_audit_chain_append_only_and_tamper_evident(client):
    from app.core import audit
    from app.db.store import get_db

    e = audit.record("query", action="test", metadata={"password": "x", "raw_text": "secret", "long": "a" * 900})
    assert e["metadata"]["password"] == "[redacted]" and e["metadata"]["raw_text"] == "[redacted]"
    assert len(e["metadata"]["long"]) < 510
    assert audit.verify_chain()["valid"]
    assert not hasattr(audit, "update") and not hasattr(audit, "delete")
    get_db().audit_logs.update_one({"audit_id": e["audit_id"]}, {"$set": {"action": "edited"}})
    broken = audit.verify_chain()
    assert not broken["valid"] and broken["broken_at_seq"] == e["seq"]
    get_db().audit_logs.update_one({"audit_id": e["audit_id"]}, {"$set": {"action": "test"}})
    assert audit.verify_chain()["valid"]
    with pytest.raises(ValueError):
        audit.record("made_up_event", action="x")
