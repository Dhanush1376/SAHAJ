"""MongoDB access. One code path for business logic; two interchangeable backends.

- atlas: pymongo against MongoDB Atlas (BG_MONGODB_URI). Vector search uses the
  Atlas `$vectorSearch` stage over an HNSW index (see vector.py, atlas_indexes.json).
- dev:   mongomock in-process database with JSON snapshot persistence. This is a
  clearly-identified DEVELOPMENT ADAPTER. It is not Atlas, and /api/health says so.
"""
from __future__ import annotations

import json
import logging
import threading
from functools import lru_cache
from typing import Any

from bson import json_util
from pymongo import ASCENDING, DESCENDING

from app.config import get_settings

log = logging.getLogger(__name__)

COLLECTIONS = [
    "schemes", "clauses", "rules", "sources", "profiles", "users", "sessions", "eligibility_evaluations",
    "ranking_models", "ranking_scenarios", "expert_labels", "documents", "extracted_fields",
    "document_risk_assessments", "review_queue", "audit_logs", "saved_schemes", "refresh_tokens",
    "ingestion_jobs", "eval_datasets", "eval_runs", "citation_logs",
]

_lock = threading.Lock()


@lru_cache
def get_client():
    s = get_settings()
    if s.db_mode == "atlas":
        from pymongo import MongoClient

        if not s.mongodb_uri:
            raise RuntimeError("BG_DB_MODE=atlas requires BG_MONGODB_URI")
        return MongoClient(s.mongodb_uri, tz_aware=True, appname="bharatgov-intelligence")
    import mongomock

    log.warning("DB: mongomock development adapter (NOT MongoDB Atlas).")
    return mongomock.MongoClient(tz_aware=True)


def get_db():
    return get_client()[get_settings().mongodb_db]


def backend_label() -> str:
    return "mongodb-atlas" if get_settings().db_mode == "atlas" else "dev-adapter:mongomock (not Atlas)"


def ensure_indexes(db=None) -> None:
    db = db if db is not None else get_db()
    db.schemes.create_index([("scheme_id", ASCENDING)], unique=True)
    db.clauses.create_index([("clause_id", ASCENDING)], unique=True)
    db.clauses.create_index([("scheme_id", ASCENDING)])
    db.rules.create_index([("rule_id", ASCENDING), ("version", DESCENDING)], unique=True)
    db.rules.create_index([("scheme_id", ASCENDING), ("status", ASCENDING)])
    db.users.create_index([("username", ASCENDING)], unique=True)
    db.profiles.create_index([("user_id", ASCENDING)], unique=True)
    db.audit_logs.create_index([("audit_id", ASCENDING)], unique=True)
    db.audit_logs.create_index([("ts", DESCENDING)])
    db.audit_logs.create_index([("session_id", ASCENDING)])
    db.documents.create_index([("document_id", ASCENDING)], unique=True)
    db.documents.create_index([("owner_id", ASCENDING)])
    db.review_queue.create_index([("document_id", ASCENDING)])
    db.review_queue.create_index([("assigned_to", ASCENDING), ("status", ASCENDING)])
    db.expert_labels.create_index([("scenario_id", ASCENDING), ("scheme_id", ASCENDING), ("grader", ASCENDING)])


# ---- dev snapshot persistence --------------------------------------------------
def save_dev_snapshot() -> None:
    s = get_settings()
    if s.db_mode != "dev":
        return
    db = get_db()
    with _lock:
        data: dict[str, Any] = {c: list(db[c].find({}, {"_id": 0})) for c in COLLECTIONS}
        s.dev_snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = s.dev_snapshot_path.with_suffix(".tmp")
        tmp.write_text(json_util.dumps(data), encoding="utf-8")
        tmp.replace(s.dev_snapshot_path)


def load_dev_snapshot() -> bool:
    s = get_settings()
    if s.db_mode != "dev" or not s.dev_snapshot_path.exists():
        return False
    db = get_db()
    data = json_util.loads(s.dev_snapshot_path.read_text(encoding="utf-8"))
    for c, docs in data.items():
        if docs:
            db[c].delete_many({})
            db[c].insert_many(docs)
    log.info("Loaded dev snapshot (%s collections)", len(data))
    return True


def strip_id(doc: dict | None) -> dict | None:
    if doc is not None:
        doc.pop("_id", None)
    return doc


def to_jsonable(obj: Any) -> Any:
    return json.loads(json_util.dumps(obj))
