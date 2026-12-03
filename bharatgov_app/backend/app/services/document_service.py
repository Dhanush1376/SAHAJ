"""Lane C orchestration: upload -> consent -> preprocess/OCR -> fields -> citizen
confirmation -> rule validation (same Rule objects) -> signals -> risk -> review
routing -> audit. Never labels a document fraudulent; never rejects automatically."""
from __future__ import annotations

import base64
import os
import shlex
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException

from app.config import get_settings
from app.core import audit
from app.core.doc_risk import DISCLAIMER, assess
from app.core.documents import DOC_SPECS, OCRUnavailable, extract_fields, process_file
from app.db.store import get_db
from app.services import repo
from app.services.advisory import evaluate_for

MAGIC = {b"%PDF": "application/pdf", b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png"}
EXT = {"application/pdf": {".pdf"}, "image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}}
CONSENT_TEXT = {
    "en": ("We will read the fields on this certificate (such as name, income, dates, certificate number and issuing "
           "authority) to compare them with the scheme rules and with what you told us. You will see and can correct "
           "every value before it is used. Consistency signals and a risk value are calculated only to decide whether a "
           "human reviewer should look at the document; they do not mean forgery or fraud and nothing is rejected "
           "automatically. Results are advisory: the issuing authority decides. An authorised reviewer may view a flagged "
           "document. You can delete the document at any time; otherwise it is deleted after the retention period."),
}


def detect_mime(data: bytes, filename: str, declared: str | None) -> str:
    mime = next((m for sig, m in MAGIC.items() if data.startswith(sig)), None)
    if not mime:
        raise HTTPException(415, "Only PDF, JPG and PNG files are accepted")
    if Path(filename).suffix.lower() not in EXT[mime]:
        raise HTTPException(415, "File extension does not match file content")
    if declared and declared not in (mime, "application/octet-stream") and not (mime == "image/jpeg" and declared == "image/jpg"):
        raise HTTPException(415, "Declared content type does not match file content")
    return mime


def malware_scan(path: Path) -> str:
    cmd = get_settings().malware_scan_cmd
    if not cmd:
        return "not_configured"
    r = subprocess.run(shlex.split(cmd.format(path=str(path))), capture_output=True, timeout=120)
    return "clean" if r.returncode == 0 else "flagged"


def _cipher():
    key = get_settings().file_encryption_key
    if not key:
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(base64.b64decode(key))


def _store(doc_id: str, data: bytes) -> tuple[Path, bool]:
    d = get_settings().upload_dir
    d.mkdir(parents=True, exist_ok=True)
    c = _cipher()
    path = d / f"{doc_id}.bin"
    if c:
        nonce = os.urandom(12)
        path.write_bytes(nonce + c.encrypt(nonce, data, doc_id.encode()))
    else:
        path.write_bytes(data)
    return path, bool(c)


def read_file(doc: dict) -> bytes:
    raw = Path(doc["path"]).read_bytes()
    if doc.get("encrypted"):
        c = _cipher()
        if not c:
            raise HTTPException(500, "Encryption key not configured")
        return c.decrypt(raw[:12], raw[12:], doc["document_id"].encode())
    return raw


def user_session(user_id: str) -> dict:
    sess = get_db().sessions.find_one({"user_id": user_id}, {"_id": 0}, sort=[("created_at", -1)])
    return sess or repo.new_session(user_id)


# ---------------------------------------------------------------- access control
def load_for(document_id: str, user) -> dict:
    doc = get_db().documents.find_one({"document_id": document_id}, {"_id": 0})
    if not doc or doc.get("deleted"):
        raise HTTPException(404, "Document not found")
    allowed = (user.role == "admin" or doc["owner_id"] == user.user_id or
               (user.role == "reviewer" and get_db().review_queue.find_one(
                   {"document_id": document_id, "assigned_to": user.user_id})))
    if not allowed:
        audit.record("access_denied", action="document", user_id=user.user_id, document_id=document_id)
        raise HTTPException(404, "Document not found")  # do not reveal existence
    if doc["owner_id"] != user.user_id:
        audit.record("document_access", action=f"{user.role} viewed", user_id=user.user_id, document_id=document_id)
    return doc


# ---------------------------------------------------------------- workflow
def upload(user, data: bytes, filename: str, declared: str | None, scheme_id: str, consent: bool,
           consent_version: str, language: str = "en") -> dict:
    s = get_settings()
    if not consent or consent_version != s.consent_version:
        raise HTTPException(400, "Explicit consent to the current consent text is required before processing")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File larger than {s.max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "Empty file")
    if not repo.get_scheme(scheme_id):
        raise HTTPException(404, "Unknown scheme")
    mime = detect_mime(data, filename, declared)
    doc_id = uuid.uuid4().hex
    path, encrypted = _store(doc_id, data)
    scan = malware_scan(path)
    doc = {"document_id": doc_id, "owner_id": user.user_id, "scheme_id": scheme_id, "mime": mime, "size": len(data),
           "filename": Path(filename).name[:120], "path": str(path), "encrypted": encrypted, "status": "uploaded",
           "language": language if language in ("en", "hi", "pa", "te") else "en", "malware_scan": scan,
           "consent": {"given": True, "version": consent_version, "ts": repo.now()}, "created_at": repo.now(),
           "expires_at": (datetime.now(timezone.utc) + timedelta(days=s.document_retention_days)).isoformat(),
           "history": [{"ts": repo.now(), "event": "uploaded"}]}
    get_db().documents.insert_one(dict(doc))
    audit.record("document_upload", action=mime, user_id=user.user_id, scheme_id=scheme_id, document_id=doc_id,
                 metadata={"size": len(data), "encrypted": encrypted, "malware_scan": scan})
    audit.record("document_consent", action="given", user_id=user.user_id, document_id=doc_id,
                 metadata={"consent_version": consent_version})
    if scan == "flagged":
        _update(doc_id, status="blocked_malware", event="malware scan flagged the file")
        raise HTTPException(422, "File failed the malware scan")
    return process(doc_id, data, mime)


def _update(doc_id: str, event: str, **fields):
    get_db().documents.update_one({"document_id": doc_id}, {"$set": fields, "$push": {"history": {"ts": repo.now(), "event": event}}})


def process(doc_id: str, data: bytes, mime: str) -> dict:
    doc = get_db().documents.find_one({"document_id": doc_id}, {"_id": 0})
    try:
        ocr = process_file(data, mime, doc["language"])
    except OCRUnavailable as e:
        _update(doc_id, status="ocr_unavailable", error=str(e), event="OCR engine unavailable")
        audit.record("ocr_processing", action="unavailable", document_id=doc_id, metadata={"error": str(e)[:300]})
        return get_db().documents.find_one({"document_id": doc_id}, {"_id": 0})
    ext = extract_fields(ocr)
    audit.record("ocr_processing", action=ocr.path, document_id=doc_id, model_versions={"ocr": ocr.engine},
                 metadata={"tokens": len(ocr.tokens), "quality": ocr.quality})
    get_db().extracted_fields.replace_one({"document_id": doc_id}, {
        "document_id": doc_id, "doc_type": ext["doc_type"], "fields": ext["fields"], "engine": ocr.engine, "path": ocr.path,
        "quality": ocr.quality, "confirmed": False, "ts": repo.now()}, upsert=True)
    audit.record("field_extraction", action=ext["doc_type"] or "unknown_type", document_id=doc_id,
                 metadata={"fields": {k: {"confidence": v["confidence"], "pattern_ok": v["pattern_ok"]} for k, v in ext["fields"].items()}})
    _update(doc_id, status="awaiting_confirmation", doc_type=ext["doc_type"], ocr_engine=ocr.engine, ocr_path=ocr.path,
            event="fields extracted; awaiting citizen confirmation")
    _ocr_cache[doc_id] = ocr
    return get_db().documents.find_one({"document_id": doc_id}, {"_id": 0})


_ocr_cache: dict = {}  # in-process cache of OCR results for visual signals (re-derived if absent)


def confirm(doc: dict, user, edits: dict[str, dict]) -> dict:
    ef = get_db().extracted_fields.find_one({"document_id": doc["document_id"]}, {"_id": 0})
    if not ef:
        raise HTTPException(409, "No extracted fields to confirm")
    from app.core.documents import FIELD_TO_ATTRIBUTE, PATTERNS, typed_value

    fields = ef["fields"]
    corrections = []
    for name, e in edits.items():
        if name not in PATTERNS:
            raise HTTPException(422, f"Unknown field {name}")
        raw = str(e.get("value", "")).strip()
        if not PATTERNS[name](raw):
            raise HTTPException(422, f"'{raw}' is not a valid value for {name}")
        old = fields.get(name, {})
        if old.get("raw") != raw:
            corrections.append({"field": name, "from": old.get("raw"), "to": raw})
            fields[name] = {**old, "field": name, "raw": raw, "value": typed_value(name, raw), "pattern_ok": True,
                            "attribute": FIELD_TO_ATTRIBUTE.get(name), "edited": True,
                            # citizen's own statement about the document (conf_A = 1 for stated+confirmed values)
                            "confidence": 1.0, "extracted_confidence": old.get("confidence")}
    get_db().extracted_fields.update_one({"document_id": doc["document_id"]}, {"$set": {
        "fields": fields, "confirmed": True, "confirmed_at": repo.now(), "corrections": corrections}})
    audit.record("citizen_confirmation", action=f"{len(corrections)} corrections", user_id=user.user_id,
                 document_id=doc["document_id"], metadata={"corrections": [{"field": c["field"]} for c in corrections]})
    _update(doc["document_id"], status="confirmed", event=f"citizen confirmed fields ({len(corrections)} corrected)")
    return validate(doc, user)


def _least_loaded_reviewer() -> str | None:
    db = get_db()
    reviewers = [u["user_id"] for u in db.users.find({"role": "reviewer", "disabled": False}, {"user_id": 1})]
    if not reviewers:
        return None
    return min(reviewers, key=lambda r: db.review_queue.count_documents({"assigned_to": r, "status": {"$in": ["pending", "in_review"]}}))


def validate(doc: dict, user) -> dict:
    db = get_db()
    ef = db.extracted_fields.find_one({"document_id": doc["document_id"]}, {"_id": 0})
    if not ef or not ef.get("confirmed"):
        raise HTTPException(409, "Fields must be confirmed by the citizen before validation")
    owner_sess = user_session(doc["owner_id"])
    stated = {k: v for k, v in owner_sess["profile"].items() if v.get("source") != "document_confirmed"}
    rules = repo.approved_rules(doc["scheme_id"])
    ocr = _ocr_cache.get(doc["document_id"])
    if ocr is None:
        try:
            ocr = process_file(read_file(doc), doc["mime"], doc["language"])
        except OCRUnavailable:
            ocr = None
    result = assess(fields=ef["fields"], doc_type=ef.get("doc_type"), rules=rules, stated=stated, ocr=ocr, mime=doc["mime"])
    result["corrections"] = ef.get("corrections", [])
    result["rule_versions"] = {r.rule_id: r.version for r in rules}
    assess_id = uuid.uuid4().hex
    db.document_risk_assessments.insert_one({"assessment_id": assess_id, "document_id": doc["document_id"],
                                             "scheme_id": doc["scheme_id"], "ts": repo.now(), **repo.jsonable(result)})
    audit.record("document_validation", action=f"risk={result['risk']}", user_id=user.user_id, scheme_id=doc["scheme_id"],
                 document_id=doc["document_id"], rule_versions=result["rule_versions"],
                 metadata={"signals": {k: v["value"] for k, v in result["signals"].items()},
                           "contributions": {k: v["contribution"] for k, v in result["signals"].items()},
                           "critical": result["critical_triggered"], "theta": result["theta"]})

    # Certified values enter the profile (the rule is judged on the certified value - Eq. 17 discussion).
    certified = {k: {"value": v["value"], "confidence": v["confidence"], "source": "document_confirmed"}
                 for k, v in result["certified_attributes"].items()}
    change = repo.apply_profile_changes(owner_sess, certified, origin="document")
    repo.save_session(owner_sess)
    elig = evaluate_for(doc["scheme_id"], owner_sess["profile"], doc["language"], session_id=owner_sess["session_id"],
                        user_id=doc["owner_id"], reason=f"document {doc['document_id']} confirmed")

    status = "validated"
    review = None
    if result["route_to_review"]:
        existing = db.review_queue.find_one({"document_id": doc["document_id"], "status": {"$in": ["pending", "in_review"]}})
        if not existing:
            review = {"review_id": uuid.uuid4().hex, "document_id": doc["document_id"], "scheme_id": doc["scheme_id"],
                      "owner_id": doc["owner_id"], "assessment_id": assess_id, "risk": result["risk"],
                      "critical": result["critical_triggered"], "status": "pending", "assigned_to": _least_loaded_reviewer(),
                      "created_at": repo.now(), "notes": [], "outcome": None}
            db.review_queue.insert_one(dict(review))
            audit.record("review_routing", action="routed", document_id=doc["document_id"], scheme_id=doc["scheme_id"],
                         metadata={"risk": result["risk"], "critical": result["critical_triggered"],
                                   "assigned": bool(review["assigned_to"])})
        status = "under_review"
    _update(doc["document_id"], status=status, latest_assessment=assess_id,
            event="validated; routed to human review" if result["route_to_review"] else "validated; no review triggered")
    return {"document": db.documents.find_one({"document_id": doc["document_id"]}, {"_id": 0, "path": 0}),
            "assessment": repo.jsonable(result), "profile_change": change, "eligibility": elig,
            "review": repo.jsonable(review) if review else None, "disclaimer": DISCLAIMER}


REVIEW_OUTCOMES = {"consistent", "request_resubmission", "refer_to_issuing_authority", "unable_to_assess"}


def review_action(item_id: str, reviewer, outcome: str | None, note: str | None) -> dict:
    db = get_db()
    item = db.review_queue.find_one({"review_id": item_id}, {"_id": 0})
    if not item or (reviewer.role != "admin" and item["assigned_to"] != reviewer.user_id):
        raise HTTPException(404, "Review item not found")
    upd: dict = {}
    if note:
        db.review_queue.update_one({"review_id": item_id}, {"$push": {"notes": {"by": reviewer.user_id, "ts": repo.now(), "text": note[:2000]}}})
    if outcome:
        if outcome not in REVIEW_OUTCOMES:
            raise HTTPException(422, f"outcome must be one of {sorted(REVIEW_OUTCOMES)}")
        upd = {"status": "closed", "outcome": outcome, "closed_at": repo.now(), "closed_by": reviewer.user_id}
        _update(item["document_id"], status="reviewed", review_outcome=outcome, event=f"reviewer outcome: {outcome}")
    elif item["status"] == "pending":
        upd = {"status": "in_review"}
    if upd:
        db.review_queue.update_one({"review_id": item_id}, {"$set": upd})
    audit.record("reviewer_action", action=outcome or ("note" if note else "opened"), user_id=reviewer.user_id,
                 document_id=item["document_id"], scheme_id=item["scheme_id"], metadata={"review_id": item_id})
    return db.review_queue.find_one({"review_id": item_id}, {"_id": 0})


def delete_document(doc: dict, user, reason: str = "citizen request") -> None:
    db = get_db()
    try:
        Path(doc["path"]).unlink(missing_ok=True)
    except OSError:
        pass
    db.extracted_fields.delete_one({"document_id": doc["document_id"]})
    db.documents.update_one({"document_id": doc["document_id"]}, {"$set": {"deleted": True, "deleted_at": repo.now(), "status": "deleted"},
                                                                    "$unset": {"path": ""}})
    db.review_queue.update_many({"document_id": doc["document_id"], "status": {"$ne": "closed"}},
                                {"$set": {"status": "withdrawn"}})
    _ocr_cache.pop(doc["document_id"], None)
    audit.record("document_deleted", action=reason, user_id=user.user_id if user else None, document_id=doc["document_id"])


def purge_expired() -> int:
    n = 0
    for d in get_db().documents.find({"deleted": {"$ne": True}, "expires_at": {"$lt": repo.now()}}, {"_id": 0}):
        delete_document(d, None, "retention period expired")
        n += 1
    return n


def doc_types() -> dict:
    return {k: {"mandatory": v["mandatory"], "validity_days": v["validity_days"]} for k, v in DOC_SPECS.items()}
