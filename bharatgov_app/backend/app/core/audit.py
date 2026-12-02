"""Append-only audit trail (Sec. VIII: "an append-only log records each access and
decision with rule versions").

Application level: this module exposes ONLY `record()` (insert) and read helpers.
There is no update/delete function. Each entry carries the SHA-256 of the previous
entry (hash chain), so `verify_chain()` detects any in-place edit or deletion.
Database level (Atlas): grant the app user a custom role with only `find` and
`insert` on `audit_logs` (see docs/SECURITY.md).

Data minimisation: metadata is filtered through `_minimise` - raw document text,
passwords, tokens and free-text queries over 500 chars are never stored.
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from app.db.store import get_db

_chain_lock = threading.Lock()
FORBIDDEN_KEYS = {"password", "token", "access_token", "refresh_token", "raw_text", "file_bytes", "aadhaar", "embedding"}
GENESIS = "0" * 64

EVENT_TYPES = {
    "query", "retrieval", "profile_change", "eligibility_evaluation", "ranking_prediction", "generation",
    "citation_verification", "document_upload", "document_consent", "ocr_processing", "field_extraction",
    "citizen_confirmation", "document_validation", "review_routing", "reviewer_action", "document_deleted",
    "document_access", "source_verification", "rule_review", "rule_published", "ingestion", "ranking_training",
    "expert_label", "auth_login", "auth_logout", "access_denied", "profile_deleted", "evaluation_run",
}


def _minimise(obj: Any, depth: int = 0) -> Any:
    if depth > 6:
        return "…"
    if isinstance(obj, dict):
        return {k: ("[redacted]" if k.lower() in FORBIDDEN_KEYS else _minimise(v, depth + 1)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_minimise(v, depth + 1) for v in list(obj)[:200]]
    if isinstance(obj, str) and len(obj) > 500:
        return obj[:500] + "…"
    return obj


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k not in ("_id", "hash")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def record(event_type: str, *, action: str, session_id: str | None = None, user_id: str | None = None,
           scheme_id: str | None = None, document_id: str | None = None, source_versions: dict | None = None,
           rule_versions: dict | None = None, model_versions: dict | None = None,
           metadata: dict | None = None) -> dict:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown audit event type {event_type}")
    db = get_db()
    with _chain_lock:
        last = db.audit_logs.find_one({}, sort=[("seq", -1)], projection={"hash": 1, "seq": 1})
        entry = {
            "audit_id": str(uuid.uuid4()),
            "seq": (last["seq"] + 1) if last else 1,
            "ts": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "action": action,
            "session_id": session_id,
            "user_id": user_id,
            "scheme_id": scheme_id,
            "document_id": document_id,
            "source_versions": source_versions or {},
            "rule_versions": rule_versions or {},
            "model_versions": model_versions or {},
            "metadata": _minimise(metadata or {}),
            "prev_hash": last["hash"] if last else GENESIS,
        }
        entry["hash"] = _digest(entry)
        db.audit_logs.insert_one(dict(entry))
    return entry


def query(filters: dict | None = None, limit: int = 100, skip: int = 0) -> list[dict]:
    cur = get_db().audit_logs.find(filters or {}, {"_id": 0}).sort("seq", -1).skip(skip).limit(min(limit, 500))
    return list(cur)


def verify_chain() -> dict:
    prev, n = GENESIS, 0
    for e in get_db().audit_logs.find({}, {"_id": 0}).sort("seq", 1):
        n += 1
        if e.get("prev_hash") != prev or _digest(e) != e.get("hash"):
            return {"valid": False, "entries": n, "broken_at_seq": e.get("seq")}
        prev = e["hash"]
    return {"valid": True, "entries": n}
