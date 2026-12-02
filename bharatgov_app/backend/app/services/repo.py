"""Repository helpers, clause indexing and seeding. Business logic lives in core/."""
from __future__ import annotations

import logging
import os
import uuid
from datetime import date, datetime, timezone
from typing import Any

from app.config import get_settings
from app.core import audit
from app.core.embeddings import get_encoder
from app.core.normalise import approx_tokens, normalise
from app.db.store import get_db
from app.models.schemas import Rule

log = logging.getLogger(__name__)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- schemes & rules
def get_scheme(scheme_id: str) -> dict | None:
    return get_db().schemes.find_one({"scheme_id": scheme_id}, {"_id": 0})


def scheme_names(lang: str = "en") -> dict[str, str]:
    return {s["scheme_id"]: s["name"].get(lang) or s["name"]["en"]
            for s in get_db().schemes.find({}, {"_id": 0, "scheme_id": 1, "name": 1})}


def approved_rules(scheme_id: str) -> list[Rule]:
    """Latest approved version of each rule of a scheme."""
    latest: dict[str, dict] = {}
    for r in get_db().rules.find({"scheme_id": scheme_id, "status": "approved"}, {"_id": 0}):
        if r["rule_id"] not in latest or r["version"] > latest[r["rule_id"]]["version"]:
            latest[r["rule_id"]] = r
    return [Rule(**r) for r in sorted(latest.values(), key=lambda r: (r["group_id"], r["rule_id"]))]


def all_rules(scheme_id: str) -> list[dict]:
    return list(get_db().rules.find({"scheme_id": scheme_id}, {"_id": 0}).sort([("rule_id", 1), ("version", -1)]))


# ---------------------------------------------------------------- indexing
def index_clauses(clauses: list[dict]) -> int:
    """Normalise with N_sigma, count tokens, embed with the shared encoder g, upsert."""
    if not clauses:
        return 0
    enc = get_encoder()
    texts = [normalise(c["text"]) for c in clauses]
    vecs = enc.encode_passages(texts)
    db = get_db()
    for c, t, v in zip(clauses, texts, vecs):
        c = dict(c)
        c.update(normalized_text=t, token_count=approx_tokens(c["text"]), embedding=[float(x) for x in v],
                 embedding_model=enc.name, verified_at=c.get("verified_at"))
        db.clauses.replace_one({"clause_id": c["clause_id"]}, c, upsert=True)
    return len(clauses)


def reindex_if_encoder_changed() -> int:
    enc = get_encoder()
    db = get_db()
    stale = list(db.clauses.find({"embedding_model": {"$ne": enc.name}}, {"_id": 0}))
    if stale:
        log.info("Re-embedding %d clauses for encoder %s", len(stale), enc.name)
        index_clauses(stale)
    return len(stale)


# ---------------------------------------------------------------- seeding
DEMO_USERS = [("citizen", "citizen", "Demo Citizen"), ("reviewer", "reviewer", "Demo Reviewer"),
              ("reviewer2", "reviewer", "Second Demo Reviewer"), ("admin", "admin", "Demo Administrator")]


def seed_synthetic_corpus() -> dict:
    from app.seed.synthetic_schemes import build

    db = get_db()
    schemes, clauses, rules = build()
    added = 0
    for s in schemes:
        if not db.schemes.find_one({"scheme_id": s["scheme_id"]}):
            db.schemes.insert_one(dict(s))
            added += 1
    for r in rules:
        if not db.rules.find_one({"rule_id": r["rule_id"], "version": r["version"]}):
            db.rules.insert_one({**r, "reviewed_at": now()})
    verified = {s["scheme_id"]: s["last_verified"] for s in schemes}
    new = [dict(c, verified_at=verified[c["scheme_id"]]) for c in clauses
           if not db.clauses.find_one({"clause_id": c["clause_id"]})]
    index_clauses(new)
    for s in schemes:
        if not db.sources.find_one({"url": s["official_source_url"]}):
            db.sources.insert_one({"source_id": uuid.uuid4().hex, "scheme_id": s["scheme_id"], "url": s["official_source_url"],
                                   "title": s["source_documents"][0]["title"], "version": 1, "synthetic": True,
                                   "published": s["source_published"], "last_verified": s["last_verified"],
                                   "official": False, "status": "synthetic"})
    return {"schemes_added": added, "clauses_indexed": len(new)}


def seed_demo_users() -> list[str]:
    """Development only. Passwords come from BG_DEMO_PASSWORD (default documented in README)."""
    from app.security.auth import create_user

    s = get_settings()
    if s.env == "production" or not s.seed_demo_users:
        return []
    pw = os.environ.get("BG_DEMO_PASSWORD", "demo-pass-2026")
    made = []
    for username, role, name in DEMO_USERS:
        if not get_db().users.find_one({"username": username}):
            create_user(username, pw, role, name)
            made.append(username)
    return made


# ---------------------------------------------------------------- sessions & profiles
def new_session(user_id: str | None) -> dict:
    sess = {"session_id": uuid.uuid4().hex, "user_id": user_id, "created_at": now(), "profile": {},
            "history": [], "last_candidates": [], "language": "en"}
    if user_id:
        prof = get_db().profiles.find_one({"user_id": user_id}, {"_id": 0})
        if prof:
            sess["profile"] = prof.get("attributes", {})
    get_db().sessions.insert_one(dict(sess))
    return sess


def get_session(session_id: str, user_id: str | None) -> dict | None:
    sess = get_db().sessions.find_one({"session_id": session_id}, {"_id": 0})
    if sess and sess.get("user_id") and sess["user_id"] != user_id:
        return None  # citizens never see another citizen's session
    return sess


def save_session(sess: dict) -> None:
    get_db().sessions.replace_one({"session_id": sess["session_id"]}, sess, upsert=True)
    if sess.get("user_id"):
        get_db().profiles.update_one({"user_id": sess["user_id"]},
                                     {"$set": {"attributes": sess["profile"], "updated_at": now()}}, upsert=True)


def apply_profile_changes(sess: dict, changes: dict[str, dict], *, origin: str) -> dict:
    """Merge attribute changes. Returns {'change_type', 'changed', 'previous'}.
    Rules: a value already given is never silently overwritten by query extraction;
    an explicit citizen edit or confirmed document value is a correction (audited)."""
    from app.core.eligibility import classify_profile_change

    gamma = get_settings().gamma
    old = {k: dict(v) for k, v in sess["profile"].items()}
    new = {k: dict(v) for k, v in old.items()}
    changed = []
    for k, v in changes.items():
        if v is None:  # explicit removal by the citizen
            if k in new:
                new.pop(k)
                changed.append(k)
            continue
        cur = new.get(k)
        if origin == "query_extraction" and cur and cur.get("source") != "query_extraction":
            continue  # do not let a re-parse override something the citizen or a document said
        if cur and cur.get("value") == v.get("value") and cur.get("confidence", 1) >= v.get("confidence", 1):
            continue
        new[k] = {**v, "updated_at": now()}
        changed.append(k)
    change_type = classify_profile_change(old, new, gamma) if changed else "none"
    sess["profile"] = new
    if changed:
        audit.record("profile_change", action=change_type, session_id=sess["session_id"], user_id=sess.get("user_id"),
                     metadata={"attributes": changed, "origin": origin,
                               "previous_sources": {k: old.get(k, {}).get("source") for k in changed},
                               "new_sources": {k: new.get(k, {}).get("source") for k in changed}})
    return {"change_type": change_type, "changed": changed, "previous": {k: old.get(k) for k in changed}}


def today() -> date:
    return date.today()


def jsonable(x: Any) -> Any:
    from app.db.store import to_jsonable

    return to_jsonable(x)
