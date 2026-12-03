"""Documents (citizen), review queue (reviewer) and administration (admin)."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core import audit
from app.core.doc_risk import DISCLAIMER
from app.db.store import backend_label, get_db
from app.security.auth import CurrentUser, create_user, get_current_user, require_roles
from app.services import document_service as ds
from app.services import ingestion, ranking_service, repo

router = APIRouter(prefix="/api")
citizen = require_roles("citizen", "admin")
reviewer = require_roles("reviewer", "admin")
admin = require_roles("admin")


# ---------------------------------------------------------------- documents
@router.get("/documents/consent")
def consent_text():
    s = get_settings()
    return {"version": s.consent_version, "text": ds.CONSENT_TEXT["en"], "disclaimer": DISCLAIMER,
            "accepted_types": ["application/pdf", "image/jpeg", "image/png"], "max_mb": s.max_upload_mb,
            "retention_days": s.document_retention_days, "document_types": ds.doc_types()}


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...), scheme_id: str = Form(..., max_length=64),
                          consent: bool = Form(...), consent_version: str = Form(...),
                          language: Literal["en", "hi", "pa", "te"] = Form("en"), user: CurrentUser = Depends(citizen)):
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    doc = ds.upload(user, data, file.filename or "upload", file.content_type, scheme_id, consent, consent_version, language)
    doc.pop("path", None)
    return doc


@router.get("/documents")
def my_documents(user: CurrentUser = Depends(get_current_user)):
    return list(get_db().documents.find({"owner_id": user.user_id, "deleted": {"$ne": True}}, {"_id": 0, "path": 0}).sort("created_at", -1))


@router.get("/documents/{document_id}")
def get_document(document_id: str, user: CurrentUser = Depends(get_current_user)):
    doc = ds.load_for(document_id, user)
    doc.pop("path", None)
    assessment = get_db().document_risk_assessments.find_one({"assessment_id": doc.get("latest_assessment")}, {"_id": 0}) \
        if doc.get("latest_assessment") else None
    review = get_db().review_queue.find_one({"document_id": document_id}, {"_id": 0}, sort=[("created_at", -1)])
    if review and user.role == "citizen":
        review = {k: review[k] for k in ("status", "outcome", "created_at") if k in review}  # notes stay with reviewers
    return {"document": doc, "assessment": assessment, "review": review, "disclaimer": DISCLAIMER}


@router.get("/documents/{document_id}/file")
def get_document_file(document_id: str, user: CurrentUser = Depends(get_current_user)):
    doc = ds.load_for(document_id, user)
    return Response(ds.read_file(doc), media_type=doc["mime"], headers={"Content-Disposition": "inline", "Cache-Control": "no-store"})


@router.get("/documents/{document_id}/fields")
def get_fields(document_id: str, user: CurrentUser = Depends(get_current_user)):
    ds.load_for(document_id, user)
    ef = get_db().extracted_fields.find_one({"document_id": document_id}, {"_id": 0})
    if not ef:
        raise HTTPException(404, "No extracted fields")
    return {**ef, "gamma": get_settings().gamma}


class ConfirmIn(BaseModel):
    fields: dict[str, dict[str, Any]] = Field(default_factory=dict)  # {field: {"value": "..."}} edits only


@router.post("/documents/{document_id}/confirm")
def confirm_fields(document_id: str, body: ConfirmIn, user: CurrentUser = Depends(citizen)):
    doc = ds.load_for(document_id, user)
    if doc["owner_id"] != user.user_id:
        raise HTTPException(403, "Only the document owner can confirm fields")
    return ds.confirm(doc, user, body.fields)


@router.post("/documents/{document_id}/validate")
def validate_document(document_id: str, user: CurrentUser = Depends(citizen)):
    doc = ds.load_for(document_id, user)
    if doc["owner_id"] != user.user_id and user.role != "admin":
        raise HTTPException(403, "Not permitted")
    return ds.validate(doc, user)


@router.get("/documents/{document_id}/review")
def document_review_status(document_id: str, user: CurrentUser = Depends(get_current_user)):
    ds.load_for(document_id, user)
    r = get_db().review_queue.find_one({"document_id": document_id}, {"_id": 0}, sort=[("created_at", -1)])
    if r and user.role == "citizen":
        r = {k: r[k] for k in ("status", "outcome", "created_at") if k in r}
    return r or {"status": "not_routed"}


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, user: CurrentUser = Depends(get_current_user)):
    doc = ds.load_for(document_id, user)
    if doc["owner_id"] != user.user_id and user.role != "admin":
        raise HTTPException(403, "Not permitted")
    ds.delete_document(doc, user)
    return {"ok": True}


# ---------------------------------------------------------------- reviewer
@router.get("/review/queue")
def review_queue(status: str | None = None, user: CurrentUser = Depends(reviewer)):
    f: dict[str, Any] = {} if user.role == "admin" else {"assigned_to": user.user_id}
    if status:
        f["status"] = status
    return list(get_db().review_queue.find(f, {"_id": 0}).sort([("risk", -1), ("created_at", 1)]))


@router.get("/review/{review_id}")
def review_detail(review_id: str, user: CurrentUser = Depends(reviewer)):
    db = get_db()
    item = db.review_queue.find_one({"review_id": review_id}, {"_id": 0})
    if not item or (user.role != "admin" and item["assigned_to"] != user.user_id):
        raise HTTPException(404, "Review item not found")
    doc = ds.load_for(item["document_id"], user)
    doc.pop("path", None)
    return {"item": item, "document": doc,
            "fields": db.extracted_fields.find_one({"document_id": item["document_id"]}, {"_id": 0}),
            "assessment": db.document_risk_assessments.find_one({"assessment_id": item["assessment_id"]}, {"_id": 0}),
            "rules": [r.model_dump() for r in repo.approved_rules(item["scheme_id"])],
            "scheme": repo.get_scheme(item["scheme_id"]),
            "audit": audit.query({"document_id": item["document_id"]}, limit=100), "disclaimer": DISCLAIMER,
            "outcomes": sorted(ds.REVIEW_OUTCOMES)}


class ReviewActionIn(BaseModel):
    outcome: str | None = None
    note: str | None = Field(None, max_length=2000)


@router.post("/review/{review_id}/action")
def review_action(review_id: str, body: ReviewActionIn, user: CurrentUser = Depends(reviewer)):
    return ds.review_action(review_id, user, body.outcome, body.note)


@router.post("/documents/{document_id}/review")
def document_review(document_id: str, body: ReviewActionIn, user: CurrentUser = Depends(reviewer)):
    item = get_db().review_queue.find_one({"document_id": document_id, "status": {"$in": ["pending", "in_review"]}}, {"_id": 0})
    if not item:
        raise HTTPException(404, "No open review for this document")
    return ds.review_action(item["review_id"], user, body.outcome, body.note)


# ---------------------------------------------------------------- admin
@router.get("/admin/sources")
def admin_sources(_: CurrentUser = Depends(admin)):
    return list(get_db().sources.find({}, {"_id": 0}).sort("scheme_id", 1))


@router.post("/admin/ingestion")
async def admin_ingest(scheme_id: str = Form(..., pattern=r"^[A-Z0-9-]{3,40}$"), name_en: str = Form(""),
                       level: Literal["central", "state"] = Form("central"), department: str = Form(""),
                       states: str = Form("ALL"), category: str = Form("general"), benefit_type: str = Form("cash_transfer"),
                       source_url: str = Form(...), source_title: str = Form(...), published: str | None = Form(None),
                       fmt: Literal["pdf", "html", "json"] = Form(...), fetch: bool = Form(False),
                       file: UploadFile | None = File(None), user: CurrentUser = Depends(admin)):
    if fetch:
        data, _ = ingestion.fetch_official(source_url)
    elif file is not None:
        data = await file.read(20 * 1024 * 1024 + 1)
    else:
        raise HTTPException(400, "Provide a file or set fetch=true for an official URL")
    meta = {"scheme_id": scheme_id, "name": {"en": name_en or scheme_id}, "level": level, "department": department,
            "states": [s.strip() for s in states.split(",") if s.strip()], "category": category, "benefit_type": benefit_type}
    return ingestion.ingest(scheme_meta=meta, data=data, fmt=fmt, source_url=source_url, source_title=source_title,
                            published=published, user_id=user.user_id)


@router.get("/admin/ingestion")
def admin_ingestion_jobs(_: CurrentUser = Depends(admin)):
    return list(get_db().ingestion_jobs.find({}, {"_id": 0}).sort("ts", -1).limit(100))


@router.get("/admin/schemes")
def admin_schemes(_: CurrentUser = Depends(admin)):
    db = get_db()
    out = []
    for s in db.schemes.find({}, {"_id": 0}).sort("scheme_id", 1):
        out.append({"scheme_id": s["scheme_id"], "name": s["name"].get("en"), "status": s["status"], "level": s["level"],
                    "states": s["states"], "last_verified": s.get("last_verified"), "synthetic": s.get("synthetic", False),
                    "clauses": db.clauses.count_documents({"scheme_id": s["scheme_id"]}),
                    "approved_rules": db.rules.count_documents({"scheme_id": s["scheme_id"], "status": "approved"}),
                    "proposed_rules": db.rules.count_documents({"scheme_id": s["scheme_id"], "status": "proposed"})})
    return out


class VerifyIn(BaseModel):
    activate: bool = False


@router.post("/admin/schemes/{scheme_id}/verify")
def admin_verify(scheme_id: str, body: VerifyIn, user: CurrentUser = Depends(admin)):
    return ingestion.verify_scheme(scheme_id, user.user_id, body.activate)


@router.get("/admin/clauses")
def admin_clauses(scheme_id: str, _: CurrentUser = Depends(admin)):
    return list(get_db().clauses.find({"scheme_id": scheme_id}, {"_id": 0, "embedding": 0}).sort("clause_id", 1))


@router.get("/admin/rules")
def admin_rules(scheme_id: str | None = None, status: str | None = None, _: CurrentUser = Depends(admin)):
    f = {k: v for k, v in {"scheme_id": scheme_id, "status": status}.items() if v}
    return list(get_db().rules.find(f, {"_id": 0}).sort([("scheme_id", 1), ("rule_id", 1), ("version", -1)]).limit(500))


class RuleReviewIn(BaseModel):
    rule_id: str
    version: int
    decision: Literal["approve", "reject"]
    note: str | None = Field(None, max_length=1000)
    edits: dict[str, Any] | None = None


@router.post("/admin/rules/review")
def admin_rule_review(body: RuleReviewIn, user: CurrentUser = Depends(admin)):
    return ingestion.review_rule(body.rule_id, body.version, body.decision, user.user_id, body.note, body.edits)


class ScenarioIn(BaseModel):
    n: int = Field(40, ge=6, le=500)
    seed: int = 7


@router.post("/admin/ranking/scenarios")
def admin_scenarios(body: ScenarioIn, user: CurrentUser = Depends(admin)):
    return ranking_service.generate_scenarios(body.n, body.seed, user.user_id)


@router.get("/admin/ranking/scenarios")
def admin_list_scenarios(page: int = Query(1, ge=1), user: CurrentUser = Depends(admin)):
    db = get_db()
    items = list(db.ranking_scenarios.find({}, {"_id": 0}).sort("scenario_id", 1).skip((page - 1) * 20).limit(20))
    for sc in items:
        labels = {l["scheme_id"]: l["grade"] for l in db.expert_labels.find({"scenario_id": sc["scenario_id"], "grader": user.user_id}, {"_id": 0})}
        for p in sc["pairs"]:
            p["my_grade"] = labels.get(p["scheme_id"])
            p["suggested_synthetic_grade"] = ranking_service.heuristic_grade(p)
    return {"total": db.ranking_scenarios.count_documents({}), "page": page, "items": items,
            "expert_labels": db.expert_labels.count_documents({"label_source": "expert"})}


class LabelIn(BaseModel):
    scenario_id: str
    scheme_id: str
    grade: int = Field(ge=0, le=3)
    note: str | None = Field(None, max_length=500)


@router.post("/admin/ranking/labels")
def admin_label(body: LabelIn, user: CurrentUser = Depends(admin)):
    return ranking_service.add_expert_label(body.scenario_id, body.scheme_id, body.grade, user.user_id, body.note)


class TrainIn(BaseModel):
    use_synthetic_labels: bool = False


@router.post("/admin/ranking/train")
def admin_train(body: TrainIn, user: CurrentUser = Depends(admin)):
    return ranking_service.train_model(body.use_synthetic_labels, user.user_id)


@router.get("/admin/ranking/models")
def admin_models(_: CurrentUser = Depends(admin)):
    return list(get_db().ranking_models.find({}, {"_id": 0, "path": 0}).sort("trained_at", -1))


@router.get("/admin/audit")
def admin_audit(event_type: str | None = None, session_id: str | None = None, document_id: str | None = None,
                scheme_id: str | None = None, page: int = Query(1, ge=1), _: CurrentUser = Depends(admin)):
    f = {k: v for k, v in {"event_type": event_type, "session_id": session_id, "document_id": document_id,
                           "scheme_id": scheme_id}.items() if v}
    return {"items": audit.query(f, limit=50, skip=(page - 1) * 50), "total": get_db().audit_logs.count_documents(f),
            "chain": audit.verify_chain()}


@router.get("/admin/review-queue")
def admin_review_queue(_: CurrentUser = Depends(admin)):
    return list(get_db().review_queue.find({}, {"_id": 0}).sort("created_at", -1))


class AssignIn(BaseModel):
    reviewer_id: str


@router.post("/admin/review/{review_id}/assign")
def admin_assign(review_id: str, body: AssignIn, user: CurrentUser = Depends(admin)):
    db = get_db()
    if not db.users.find_one({"user_id": body.reviewer_id, "role": "reviewer"}):
        raise HTTPException(404, "Reviewer not found")
    r = db.review_queue.update_one({"review_id": review_id}, {"$set": {"assigned_to": body.reviewer_id}})
    if not r.matched_count:
        raise HTTPException(404, "Review item not found")
    audit.record("reviewer_action", action="assigned", user_id=user.user_id, metadata={"review_id": review_id})
    return {"ok": True}


@router.get("/admin/users")
def admin_users(_: CurrentUser = Depends(admin)):
    return list(get_db().users.find({}, {"_id": 0, "password_hash": 0}))


class NewUserIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    role: Literal["citizen", "reviewer", "admin"]
    display_name: str | None = None


@router.post("/admin/users")
def admin_create_user(body: NewUserIn, _: CurrentUser = Depends(admin)):
    if get_db().users.find_one({"username": body.username.lower()}):
        raise HTTPException(409, "Username taken")
    return create_user(body.username, body.password, body.role, body.display_name)


@router.get("/admin/health")
def admin_health(_: CurrentUser = Depends(admin)):
    from app.core.embeddings import get_encoder
    from app.core.generation import get_provider
    from app.core.nli import get_nli
    from app.core.ranking import active_model

    db = get_db()
    s = get_settings()
    m = active_model()
    return {"database": backend_label(), "encoder": get_encoder().name, "encoder_semantic": get_encoder().is_semantic,
            "nli": get_nli().name, "generator": get_provider().name, "ocr_engine_setting": s.ocr_engine,
            "ranking_model": m.meta["model_id"] if m else None, "audit_chain": audit.verify_chain(),
            "counts": {c: db[c].count_documents({}) for c in ("schemes", "clauses", "rules", "users", "documents",
                                                             "review_queue", "audit_logs", "ranking_scenarios", "expert_labels")},
            "thresholds": {"gamma": s.gamma, "eta": s.eta, "theta": s.theta, "epsilon": s.epsilon_default,
                           "risk_weights": s.risk_weights, "critical_signals": s.critical_signals},
            "file_encryption": bool(s.file_encryption_key), "malware_scan": bool(s.malware_scan_cmd)}
