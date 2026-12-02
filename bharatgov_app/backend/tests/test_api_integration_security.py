"""Integration flows and security tests through the REST API."""
import io

import pytest


# ---- integration: query -> retrieval -> eligibility -> ranking -> answer ---------------
def test_search_end_to_end(client):
    r = client.post("/api/search", json={"query": "old age pension in Punjab, I am 67 years old"})
    assert r.status_code == 200
    j = r.json()
    assert j["understanding"]["attributes"]["age"]["value"] == 67
    assert j["results"], "candidates expected"
    for res in j["results"]:
        assert res["eligibility"]["trace"] is not None and res["scheme"]["synthetic"] is True
        assert all(e["scheme_id"] == res["scheme"]["scheme_id"] for e in res["evidence"])
    facts = [s for s in j["answer"]["sentences"] if s["kind"] == "fact"]
    assert facts and all(s["ok"] and s["citations"] for s in facts)
    cited = {c["clause_id"] for c in j["answer"]["cited_sources"]}
    assert cited <= {e["clause_id"] for e in j["retrieval"]["evidence"]}


def test_follow_up_extension_and_correction(client):
    j = client.post("/api/search", json={"query": "old age pension in Punjab, I am 67 years old"}).json()
    sid = j["session_id"]
    oap = next(r for r in j["results"] if r["scheme"]["scheme_id"] == "DEMO-PB-OAP-01")
    assert oap["eligibility"]["status"] == "U"
    assert {"annual_income", "receives_govt_pension"} == set(oap["eligibility"]["missing_attributes"])
    assert {q["attribute"] for q in j["questions"]} >= {"annual_income"}
    r = client.post("/api/eligibility/follow-up", json={"session_id": sid, "answers": {"annual_income": 180000,
                                                                                        "receives_govt_pension": False}})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["profile_change"]["change_type"] == "extension"
    st = {e["scheme_id"]: e["status"] for e in f["eligibility"]}
    assert st["DEMO-PB-OAP-01"] == "T"
    decided_before = {x["scheme_id"]: x for x in f["stability"] if x["before"] in ("T", "F")}
    assert all(x["after"] == x["before"] for x in decided_before.values())
    # correction: changing a value previously given triggers full re-evaluation
    r2 = client.post("/api/eligibility/follow-up", json={"session_id": sid, "answers": {"annual_income": 240000}}).json()
    assert r2["profile_change"]["change_type"] == "correction"
    assert {e["scheme_id"]: e["status"] for e in r2["eligibility"]}["DEMO-PB-OAP-01"] == "F"


def test_query_extraction_does_not_override_stated_values(client):
    j = client.post("/api/search", json={"query": "pension in Punjab"}).json()
    sid = j["session_id"]
    client.post("/api/eligibility/follow-up", json={"session_id": sid, "answers": {"age": 70}})
    j2 = client.post("/api/search", json={"query": "I am 30 years old", "session_id": sid}).json()
    assert j2["profile"]["age"]["value"] == 70 and j2["profile"]["age"]["source"] == "stated"


def test_adhoc_eligibility_and_validation(client):
    r = client.post("/api/eligibility/evaluate", json={"scheme_id": "DEMO-PB-OAP-01",
                                                       "profile": {"state": "Punjab", "age": 59}})
    assert r.json()["status"] == "F"
    bad = client.post("/api/eligibility/evaluate", json={"scheme_id": "DEMO-PB-OAP-01", "profile": {"age": "old"}})
    assert bad.status_code == 422 and "old" not in bad.text.split("age")[0]


def test_scheme_detail_and_clauses(client):
    d = client.get("/api/schemes/DEMO-SCHOL-01?lang=hi").json()
    assert d["synthetic"] and d["criteria"] and d["name"].startswith("डेमो")
    assert {c["group_id"] for c in d["criteria"] if c["rule_id"].endswith(("R4a", "R4b"))} == {"DEMO-SCHOL-01-G4"}
    assert client.get("/api/schemes/NOPE").status_code == 404
    cl = client.get("/api/schemes/DEMO-SCHOL-01/clauses?lang=pa").json()
    assert cl and all(c["language"] == "pa" and "embedding" not in c for c in cl)


# ---- ingestion & rule review workflow --------------------------------------------------
HTML = b"""<html><body><h2>Eligibility</h2><p>1. The applicant must be a resident of Punjab and must be at least 21 years
of age.</p><p>2. The annual family income of the applicant must not exceed Rs. 1.5 lakh.</p><h2>Documents</h2>
<li>An income certificate issued by the Tehsildar is required for every application.</li></body></html>"""


def test_ingestion_rules_not_authoritative_until_approved(client, auth):
    r = client.post("/api/admin/ingestion", headers=auth["admin"],
                    data={"scheme_id": "TEST-ING-01", "name_en": "Test Ingested Scheme", "level": "state", "states": "Punjab",
                          "source_url": "https://example.org/notification.html", "source_title": "Test notification", "fmt": "html"},
                    files={"file": ("n.html", HTML, "text/html")})
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["clauses"] >= 3 and job["proposed_rules"] >= 2 and job["warnings"]  # non-official domain flagged
    rules = client.get("/api/admin/rules?scheme_id=TEST-ING-01", headers=auth["admin"]).json()
    attrs = {(x["attribute"], x["operator"], x["value"]) for x in rules}
    assert ("age", "gte", 21) in attrs and ("annual_income", "lte", 150000.0) in attrs and ("state", "eq", "Punjab") in attrs
    assert all(x["status"] == "proposed" for x in rules)
    # draft scheme: not retrievable, cannot be activated without approved rules
    assert "TEST-ING-01" not in client.post("/api/retrieval", json={"query": "resident of Punjab 21 years"}).json()["candidates"]
    assert client.post("/api/admin/schemes/TEST-ING-01/verify", json={"activate": True}, headers=auth["admin"]).status_code == 409
    ev = client.post("/api/eligibility/evaluate", json={"scheme_id": "TEST-ING-01", "profile": {"age": 30}}).json()
    assert ev["status"] == "U" and ev["no_approved_rules"]
    age_rule = next(x for x in rules if x["attribute"] == "age")
    ok = client.post("/api/admin/rules/review", headers=auth["admin"],
                     json={"rule_id": age_rule["rule_id"], "version": 1, "decision": "approve", "note": "matches clause 1"})
    assert ok.json()["status"] == "approved"
    ev2 = client.post("/api/eligibility/evaluate", json={"scheme_id": "TEST-ING-01", "profile": {"age": 30}}).json()
    assert ev2["status"] == "T"
    # editing creates a new version and supersedes the old
    ed = client.post("/api/admin/rules/review", headers=auth["admin"], json={"rule_id": age_rule["rule_id"], "version": 1,
                     "decision": "approve", "edits": {"value": 35}}).json()
    assert ed["version"] == 2
    assert client.post("/api/eligibility/evaluate", json={"scheme_id": "TEST-ING-01", "profile": {"age": 30}}).json()["status"] == "F"
    act = client.post("/api/admin/schemes/TEST-ING-01/verify", json={"activate": True}, headers=auth["admin"])
    assert act.status_code == 200 and act.json()["status"] == "active"


def test_ingestion_fetch_restricted_to_official_https(client, auth):
    r = client.post("/api/admin/ingestion", headers=auth["admin"], data={"scheme_id": "TEST-ING-02", "source_url": "http://169.254.169.254/",
                    "source_title": "x", "fmt": "html", "fetch": "true"})
    assert r.status_code == 400


# ---- document workflow -----------------------------------------------------------------
def _consent(client):
    return client.get("/api/documents/consent").json()["version"]


def _upload(client, headers, d4_dir, variant, scheme="DEMO-PB-OAP-01", consent=True):
    d, certs = d4_dir
    c = certs[variant]
    return client.post("/api/documents/upload", headers=headers,
                       data={"scheme_id": scheme, "consent": str(consent).lower(), "consent_version": _consent(client)},
                       files={"file": (c.file, (d / c.file).read_bytes(), c.mime)})


def test_document_flow_routes_to_review_and_updates_eligibility(client, auth, d4_dir):
    client.put("/api/profile", headers=auth["citizen"], json={"attributes": {"state": "Punjab", "age": 67, "annual_income": 150000,
                                                                             "receives_govt_pension": False}})
    up = _upload(client, auth["citizen"], d4_dir, "rule_violation")
    assert up.status_code == 200, up.text
    doc = up.json()
    assert doc["status"] == "awaiting_confirmation" and "path" not in doc and doc["consent"]["given"]
    did = doc["document_id"]
    fields = client.get(f"/api/documents/{did}/fields", headers=auth["citizen"]).json()
    assert fields["fields"]["annual_income"]["value"] >= 240000 and not fields["confirmed"]
    assert client.post(f"/api/documents/{did}/validate", headers=auth["citizen"]).status_code == 409  # confirm first
    res = client.post(f"/api/documents/{did}/confirm", headers=auth["citizen"], json={"fields": {}}).json()
    a = res["assessment"]
    assert a["route_to_review"] and res["review"]["status"] == "pending" and res["review"]["assigned_to"]
    assert "fraud" not in a["risk_band"] and "do not establish forgery" in res["disclaimer"]
    assert res["profile_change"]["change_type"] == "correction"          # certified income replaced the stated one
    assert res["eligibility"]["status"] == "F"                          # rule judged on the certified value
    # reviewer isolation: only the assigned reviewer (or admin) can see it
    assigned = res["review"]["assigned_to"]
    from app.db.store import get_db
    names = {u["user_id"]: u["username"] for u in get_db().users.find({}, {"user_id": 1, "username": 1})}
    other = "reviewer2" if names[assigned] == "reviewer" else "reviewer"
    mine = names[assigned]
    assert client.get(f"/api/documents/{did}", headers=auth[other]).status_code == 404
    assert client.get(f"/api/documents/{did}", headers=auth[mine]).status_code == 200
    q = client.get("/api/review/queue", headers=auth[mine]).json()
    item = next(x for x in q if x["document_id"] == did)
    assert client.get(f"/api/review/{item['review_id']}", headers=auth[other]).status_code == 404
    det = client.get(f"/api/review/{item['review_id']}", headers=auth[mine]).json()
    assert det["assessment"]["signals"]["rule_violation"]["value"] == 1 and det["audit"]
    assert client.post(f"/api/review/{item['review_id']}/action", headers=auth[mine], json={"outcome": "fraudulent"}).status_code == 422
    done = client.post(f"/api/review/{item['review_id']}/action", headers=auth[mine],
                       json={"outcome": "refer_to_issuing_authority", "note": "income exceeds ceiling"}).json()
    assert done["status"] == "closed"
    citizen_view = client.get(f"/api/documents/{did}", headers=auth["citizen"]).json()
    assert citizen_view["review"]["outcome"] == "refer_to_issuing_authority" and "notes" not in citizen_view["review"]
    # deletion
    assert client.delete(f"/api/documents/{did}", headers=auth["citizen"]).status_code == 200
    assert client.get(f"/api/documents/{did}", headers=auth["citizen"]).status_code == 404


def test_citizen_correction_is_logged(client, auth, d4_dir):
    did = _upload(client, auth["citizen"], d4_dir, "correct").json()["document_id"]
    res = client.post(f"/api/documents/{did}/confirm", headers=auth["citizen"],
                      json={"fields": {"name": {"value": "Corrected Name"}}}).json()
    assert res["assessment"]["corrections"][0]["field"] == "name"
    bad = client.post(f"/api/documents/{did}/confirm", headers=auth["citizen"], json={"fields": {"certificate_number": {"value": "12"}}})
    assert bad.status_code == 422
    ev = client.get(f"/api/admin/audit?document_id={did}", headers=auth["admin"]).json()["items"]
    assert {"document_upload", "document_consent", "ocr_processing", "field_extraction", "citizen_confirmation",
            "document_validation"} <= {e["event_type"] for e in ev}


# ---- security ---------------------------------------------------------------------------
def test_upload_requires_auth_consent_and_valid_files(client, auth, d4_dir):
    assert _upload(client, {}, d4_dir, "correct").status_code == 401
    assert _upload(client, auth["citizen"], d4_dir, "correct", consent=False).status_code == 400
    v = _consent(client)
    exe = client.post("/api/documents/upload", headers=auth["citizen"], data={"scheme_id": "DEMO-PB-OAP-01", "consent": "true", "consent_version": v},
                      files={"file": ("x.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")})
    assert exe.status_code == 415
    d, certs = d4_dir
    mism = client.post("/api/documents/upload", headers=auth["citizen"], data={"scheme_id": "DEMO-PB-OAP-01", "consent": "true", "consent_version": v},
                       files={"file": ("x.png", (d / certs["correct"].file).read_bytes(), "image/png")})
    assert mism.status_code == 415
    big = client.post("/api/documents/upload", headers=auth["citizen"], data={"scheme_id": "DEMO-PB-OAP-01", "consent": "true", "consent_version": v},
                      files={"file": ("x.pdf", b"%PDF" + b"0" * (11 * 1024 * 1024), "application/pdf")})
    assert big.status_code == 413
    stale = client.post("/api/documents/upload", headers=auth["citizen"], data={"scheme_id": "DEMO-PB-OAP-01", "consent": "true", "consent_version": "old"},
                        files={"file": ("x.pdf", (d / certs["correct"].file).read_bytes(), "application/pdf")})
    assert stale.status_code == 400


def test_citizen_data_isolation(client, auth, second_citizen, d4_dir):
    did = _upload(client, auth["citizen"], d4_dir, "correct").json()["document_id"]
    for path in (f"/api/documents/{did}", f"/api/documents/{did}/fields", f"/api/documents/{did}/file"):
        assert client.get(path, headers=second_citizen).status_code == 404
    assert client.delete(f"/api/documents/{did}", headers=second_citizen).status_code == 404
    assert all(d["document_id"] != did for d in client.get("/api/documents", headers=second_citizen).json())
    sess = client.post("/api/search", headers=auth["citizen"], json={"query": "pension"}).json()["session_id"]
    assert client.get(f"/api/eligibility/session/{sess}", headers=second_citizen).status_code == 404
    assert client.post("/api/search", headers=second_citizen, json={"query": "pension", "session_id": sess}).status_code == 404


def test_role_based_access(client, auth):
    for path in ("/api/admin/audit", "/api/admin/rules", "/api/admin/health", "/api/admin/evaluation/runs"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=auth["citizen"]).status_code == 403
        assert client.get(path, headers=auth["reviewer"]).status_code == 403
        assert client.get(path, headers=auth["admin"]).status_code == 200
    assert client.get("/api/review/queue", headers=auth["citizen"]).status_code == 403
    r = client.post("/api/auth/register", json={"username": "sneaky", "password": "longenough1", "role": "admin"})
    assert r.json()["user"]["role"] == "citizen"  # self-registration cannot escalate


def test_token_handling(client, tokens):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "citizen", "password": "wrong-pass"}).status_code == 401
    fresh = client.post("/api/auth/login", data={"username": "citizen", "password": "demo-pass-2026"}).json()
    r1 = client.post("/api/auth/refresh", json={"refresh_token": fresh["refresh_token"]})
    assert r1.status_code == 200
    reuse = client.post("/api/auth/refresh", json={"refresh_token": fresh["refresh_token"]})
    assert reuse.status_code == 401  # rotated token cannot be replayed
    assert client.post("/api/auth/refresh", json={"refresh_token": r1.json()["refresh_token"]}).status_code == 401  # family revoked
    from jose import jwt
    from app.config import get_settings
    forged = jwt.encode({"sub": "x", "role": "admin", "typ": "access"}, "wrong-secret-xxxxxxxx", algorithm="HS256")
    assert client.get("/api/admin/health", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    refresh_as_access = jwt.encode({"sub": fresh["user"]["user_id"], "typ": "refresh"}, get_settings().jwt_secret, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {refresh_as_access}"}).status_code == 401


def test_rate_limiting():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.security.middleware import RateLimitMiddleware

    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, per_minute=3)
    app.get("/api/x")(lambda: {"ok": True})
    c = TestClient(app)
    codes = [c.get("/api/x").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_input_validation_and_headers(client):
    r = client.post("/api/search", json={"query": "x" * 5000})
    assert r.status_code == 422 and "xxxxx" not in r.text
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY" and "x-request-id" in h


def test_no_sensitive_data_in_audit(client, auth):
    client.post("/api/auth/login", data={"username": "citizen", "password": "demo-pass-2026"})
    items = client.get("/api/admin/audit?page=1", headers=auth["admin"]).json()["items"]
    blob = str(items)
    assert "demo-pass-2026" not in blob and "password_hash" not in blob and "embedding" not in blob


def test_profile_deletion(client, second_citizen):
    client.put("/api/profile", headers=second_citizen, json={"attributes": {"age": 40}})
    assert client.get("/api/profile", headers=second_citizen).json()["attributes"]["age"]["value"] == 40
    assert client.delete("/api/profile", headers=second_citizen).status_code == 200
    assert client.get("/api/profile", headers=second_citizen).json()["attributes"] == {}


# ---- evaluation framework + C1-C7 -----------------------------------------------------
def test_evaluation_suites_run(client, auth):
    r = client.post("/api/admin/evaluation/run", headers=auth["admin"], json={"suite": "eligibility", "params": {"n": 40}}).json()
    res = r["result"]
    assert res["stability_proposition_1"]["violations"] == 0
    assert res["per_criterion_agreement"]["deterministic_three_valued"] == 1.0
    assert res["insufficient_recall(gold U labelled U)"]["deterministic_three_valued"] == 1.0
    assert res["insufficient_recall(gold U labelled U)"]["baseline:binary_classifier(U->F)"] == 0.0
    rr = client.post("/api/admin/evaluation/run", headers=auth["admin"], json={"suite": "retrieval", "params": {"k": 5}}).json()["result"]
    assert "baseline:bm25" in rr["configs"] and rr["configs"]["baseline:translate_to_english"]["status"] == "not_run"
    assert rr["provenance"].startswith("developer_seed")


@pytest.mark.models
def test_prototype_checks_C1_to_C7(client):
    from app.evaluation.runner import prototype_checks
    res = prototype_checks()
    assert res["all_pass"], {k: v for k, v in res["checks"].items() if not v["pass"]}
