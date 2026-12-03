"""Auth, schemes, search/retrieval, eligibility, ranking, assistant and citizen endpoints."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core import audit
from app.core.attributes import ATTRIBUTES, coerce
from app.core.eligibility import describe_rule
from app.core.query_understanding import understand
from app.core.ranking import FEATURES, FEATURE_SCHEMA_VERSION, active_model
from app.core.retrieval import retrieve
from app.db.store import get_db
from app.security.auth import (CurrentUser, create_access_token, create_user, get_current_user, get_optional_user,
                               issue_refresh_token, require_roles, revoke_refresh_token, rotate_refresh_token,
                               verify_password)
from app.services import repo
from app.services.advisory import _scheme_card, advise, attr_label, evaluate_for, reevaluate_session

router = APIRouter(prefix="/api")
Lang = Literal["en", "hi", "pa", "te"]


# ---------------------------------------------------------------- auth
class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(None, max_length=80)


def _pair(user: dict) -> TokenPair:
    s = get_settings()
    return TokenPair(access_token=create_access_token(user), refresh_token=issue_refresh_token(user["user_id"]),
                     expires_in=s.access_token_minutes * 60,
                     user={k: user[k] for k in ("user_id", "username", "role", "display_name")})


@router.get("/auth")
def auth_info():
    s = get_settings()
    return {"flow": "OAuth2 password (RFC 6749 §4.3) with JWT bearer access tokens and rotating refresh tokens",
            "token_url": "/api/auth/login", "access_token_minutes": s.access_token_minutes, "roles": ["citizen", "reviewer", "admin"]}


@router.post("/auth/register", response_model=TokenPair)
def register(body: RegisterIn):
    if get_db().users.find_one({"username": body.username.lower()}):
        raise HTTPException(409, "Username already taken")
    user = create_user(body.username, body.password, "citizen", body.display_name)  # self-registration is citizen-only
    return _pair(user)


@router.post("/auth/login", response_model=TokenPair)
def login(form: OAuth2PasswordRequestForm = Depends()):
    user = get_db().users.find_one({"username": form.username.lower().strip()}, {"_id": 0})
    if not user or user.get("disabled") or not verify_password(form.password, user["password_hash"]):
        raise HTTPException(401, "Incorrect username or password")
    audit.record("auth_login", action="password", user_id=user["user_id"])
    return _pair(user)


@router.post("/auth/refresh", response_model=TokenPair)
def refresh(body: RefreshIn):
    return _pair(rotate_refresh_token(body.refresh_token))


@router.post("/auth/logout")
def logout(body: RefreshIn, user: CurrentUser = Depends(get_current_user)):
    revoke_refresh_token(body.refresh_token)
    audit.record("auth_logout", action="logout", user_id=user.user_id)
    return {"ok": True}


@router.get("/auth/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return user


# ---------------------------------------------------------------- schemes
@router.get("/schemes")
def list_schemes(lang: Lang = "en", state: str | None = None, level: str | None = None, category: str | None = None,
                 q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    f: dict[str, Any] = {"status": "active"}
    if state:
        f["states"] = {"$in": [state, "ALL"]}
    if level:
        f["level"] = level
    if category:
        f["category"] = category
    docs = list(get_db().schemes.find(f, {"_id": 0}).sort("scheme_id", 1))
    if q:
        ql = q.lower()
        docs = [d for d in docs if any(ql in v.lower() for v in list(d["name"].values()) + d.get("alt_names", []))]
    total = len(docs)
    docs = docs[(page - 1) * page_size: page * page_size]
    return {"total": total, "page": page, "page_size": page_size, "items": [_scheme_card(d, lang) for d in docs],
            "facets": {"categories": sorted(get_db().schemes.distinct("category", {"status": "active"})),
                       "levels": ["central", "state"]}}


def _scheme_or_404(scheme_id: str) -> dict:
    sch = repo.get_scheme(scheme_id)
    if not sch:
        raise HTTPException(404, "Scheme not found")
    return sch


@router.get("/schemes/{scheme_id}")
def scheme_detail(scheme_id: str, lang: Lang = "en"):
    sch = _scheme_or_404(scheme_id)
    rules = repo.approved_rules(scheme_id)
    pick = lambda d: (d or {}).get(lang) or (d or {}).get("en")
    return {**_scheme_card(sch, lang), "alt_names": sch.get("alt_names", []), "status": sch["status"], "version": sch["version"],
            "application_url": sch.get("application_url"), "source_documents": sch.get("source_documents", []),
            "source_published": sch.get("source_published"), "notes": pick(sch.get("notes")),
            "application_process": sch.get("application_process", {}).get(lang) or sch.get("application_process", {}).get("en", []),
            "required_documents": [{**d, "name": pick(d["name"])} for d in sch.get("required_documents", [])],
            "criteria": [{"rule_id": r.rule_id, "group_id": r.group_id, "attribute": r.attribute, "attribute_label": attr_label(r.attribute, lang),
                          "operator": r.operator, "value": r.value, "text": describe_rule(r, lang), "clause_id": r.clause_id,
                          "source_url": r.source_url, "version": r.version} for r in rules],
            "rule_count_pending_review": get_db().rules.count_documents({"scheme_id": scheme_id, "status": "proposed"})}


@router.get("/schemes/{scheme_id}/clauses")
def scheme_clauses(scheme_id: str, lang: Lang | None = None):
    _scheme_or_404(scheme_id)
    f = {"scheme_id": scheme_id, **({"language": lang} if lang else {})}
    return list(get_db().clauses.find(f, {"_id": 0, "embedding": 0}).sort("clause_id", 1))


@router.get("/schemes/{scheme_id}/rules")
def scheme_rules(scheme_id: str):
    _scheme_or_404(scheme_id)
    return [r.model_dump() for r in repo.approved_rules(scheme_id)]


@router.get("/schemes/{scheme_id}/documents")
def scheme_documents(scheme_id: str, lang: Lang = "en"):
    sch = _scheme_or_404(scheme_id)
    return [{**d, "name": d["name"].get(lang) or d["name"]["en"]} for d in sch.get("required_documents", [])]


@router.get("/attributes")
def attributes(lang: Lang = "en"):
    return [{"name": a.name, "type": a.type.value, "label": a.label.get(lang), "question": a.question.get(lang),
             "options": a.enum_values, "sensitive": a.sensitive, "unit": a.unit} for a in ATTRIBUTES.values()]


# ---------------------------------------------------------------- search / retrieval
class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=600)
    session_id: str | None = Field(None, max_length=64)
    lang: Lang | None = None
    filters: dict[str, str | None] = Field(default_factory=dict)
    generate: bool = True


def _session(session_id: str | None, user: CurrentUser | None) -> dict:
    if session_id:
        sess = repo.get_session(session_id, user.user_id if user else None)
        if sess is None:
            raise HTTPException(404, "Session not found")
        if user and not sess.get("user_id"):  # anonymous session claimed after login
            sess["user_id"] = user.user_id
        return sess
    return repo.new_session(user.user_id if user else None)


@router.post("/search")
def search(body: SearchIn, user: CurrentUser | None = Depends(get_optional_user)):
    """Full pipeline: query understanding -> retrieval -> eligibility -> ranking -> grounded answer."""
    return repo.jsonable(advise(body.query, _session(body.session_id, user), body.filters, body.lang, body.generate))


class RetrievalIn(BaseModel):
    query: str = Field(min_length=2, max_length=600)
    filters: dict[str, Any] = Field(default_factory=dict)
    k: int | None = Field(None, ge=1, le=100)
    m: int | None = Field(None, ge=1, le=20)
    budget: int | None = Field(None, ge=50, le=8000)


@router.post("/retrieval")
def retrieval(body: RetrievalIn):
    """Algorithm 1 only (for inspection and evaluation)."""
    rr = retrieve(body.query, body.filters, body.k, body.m, body.budget)
    return {"normalised_query": rr.normalised_query, "script": rr.script, "language": rr.language, "romanised": rr.romanised,
            "evidence": [e.as_dict() for e in rr.evidence], "candidates": rr.candidates, "raw_hits": rr.raw_hits,
            "params": rr.params, "index": rr.index_label, "encoder": rr.encoder}


@router.post("/understand")
def understand_query(body: SearchIn):
    return understand(body.query, repo.scheme_names()).__dict__


# ---------------------------------------------------------------- eligibility
class EvaluateIn(BaseModel):
    scheme_id: str = Field(max_length=64)
    session_id: str | None = None
    profile: dict[str, Any] | None = None  # optional ad-hoc profile {attr: value} (stateless check)
    lang: Lang = "en"


def _coerce_profile(raw: dict[str, Any]) -> dict[str, dict]:
    out = {}
    for k, v in raw.items():
        val = v.get("value") if isinstance(v, dict) else v
        if val is None or val == "":
            continue
        try:
            out[k] = {"value": coerce(k, val), "confidence": float(v.get("confidence", 1.0)) if isinstance(v, dict) else 1.0,
                      "source": "stated"}
        except ValueError as e:
            raise HTTPException(422, f"{k}: {e}") from e
    return out


@router.post("/eligibility/evaluate")
def eligibility_evaluate(body: EvaluateIn, user: CurrentUser | None = Depends(get_optional_user)):
    _scheme_or_404(body.scheme_id)
    if body.profile is not None:
        return evaluate_for(body.scheme_id, _coerce_profile(body.profile), body.lang, user_id=user.user_id if user else None,
                            reason="ad-hoc profile")
    sess = _session(body.session_id, user)
    return {"session_id": sess["session_id"],
            **evaluate_for(body.scheme_id, sess["profile"], body.lang, session_id=sess["session_id"],
                           user_id=sess.get("user_id"), reason="session profile")}


@router.post("/eligibility/session")
def eligibility_session(user: CurrentUser | None = Depends(get_optional_user)):
    sess = repo.new_session(user.user_id if user else None)
    return {"session_id": sess["session_id"], "profile": sess["profile"]}


@router.get("/eligibility/session/{session_id}")
def get_eligibility_session(session_id: str, user: CurrentUser | None = Depends(get_optional_user)):
    sess = repo.get_session(session_id, user.user_id if user else None)
    if not sess:
        raise HTTPException(404, "Session not found")
    return sess


class FollowUpIn(BaseModel):
    session_id: str
    answers: dict[str, Any]  # {attribute: value | null}; null removes the attribute
    lang: Lang = "en"
    scheme_ids: list[str] | None = None


@router.post("/eligibility/follow-up")
def eligibility_follow_up(body: FollowUpIn, user: CurrentUser | None = Depends(get_optional_user)):
    """Citizen answers missing-attribute questions or corrects values -> re-evaluation.
    Extension (new facts only): Proposition 1 guarantees decided outcomes stay.
    Correction (a previous value changed): full re-evaluation with a new audit entry."""
    sess = _session(body.session_id, user)
    removals = {k: None for k, v in body.answers.items() if v is None or v == ""}
    changes = {**_coerce_profile({k: v for k, v in body.answers.items() if k not in removals}), **removals}
    unknown = [k for k in changes if k not in ATTRIBUTES]
    if unknown:
        raise HTTPException(422, f"Unknown attributes {unknown}")
    before = {e["scheme_id"]: e["status"] for e in get_db().eligibility_evaluations.find(
        {"session_id": sess["session_id"]}, {"_id": 0, "scheme_id": 1, "status": 1}).sort("ts", 1)}
    change = repo.apply_profile_changes(sess, changes, origin="citizen")
    if body.scheme_ids:
        sess["last_candidates"] = list(dict.fromkeys(body.scheme_ids + sess.get("last_candidates", [])))
    results = reevaluate_session(sess, body.lang, reason=f"profile {change['change_type']}")
    repo.save_session(sess)
    stability = [{"scheme_id": r["scheme_id"], "before": before.get(r["scheme_id"]), "after": r["status"]} for r in results]
    if change["change_type"] == "extension":
        violated = [x for x in stability if x["before"] in ("T", "F") and x["after"] != x["before"]]
        if violated:  # would indicate a bug: Proposition 1 must hold
            raise HTTPException(500, f"Stability invariant violated: {violated}")
    return {"session_id": sess["session_id"], "profile": sess["profile"], "profile_change": change,
            "eligibility": results, "stability": stability}


# ---------------------------------------------------------------- ranking
class RankingIn(BaseModel):
    query: str = Field(min_length=2, max_length=600)
    session_id: str | None = None
    lang: Lang = "en"
    filters: dict[str, str | None] = Field(default_factory=dict)


@router.post("/ranking")
def ranking(body: RankingIn, user: CurrentUser | None = Depends(get_optional_user)):
    out = advise(body.query, _session(body.session_id, user), body.filters, body.lang, generate=False)
    return repo.jsonable({"session_id": out["session_id"], "ranking": out["ranking"],
                          "ranked": [{"scheme_id": r["scheme"]["scheme_id"], "status": r["eligibility"]["status"], **r["ranking"]}
                                     for r in out["results"]]})


@router.get("/ranking/explanations")
def ranking_explanations():
    m = active_model()
    return {"feature_schema": FEATURE_SCHEMA_VERSION, "features": FEATURES, "method": "TreeSHAP (xgboost pred_contribs)",
            "model": ({k: v for k, v in m.meta.items() if k != "path"} if m else None),
            "notice": None if m else "No trained ranking model; ranking falls back to evidence similarity with no SHAP values."}


# ---------------------------------------------------------------- citizen
@router.get("/profile")
def get_profile(user: CurrentUser = Depends(require_roles("citizen", "admin", "reviewer"))):
    p = get_db().profiles.find_one({"user_id": user.user_id}, {"_id": 0}) or {"user_id": user.user_id, "attributes": {}}
    return p


class ProfileIn(BaseModel):
    attributes: dict[str, Any]
    lang: Lang = "en"


@router.put("/profile")
def put_profile(body: ProfileIn, user: CurrentUser = Depends(get_current_user)):
    sess = get_db().sessions.find_one({"user_id": user.user_id}, {"_id": 0}, sort=[("created_at", -1)]) or repo.new_session(user.user_id)
    removals = {k: None for k, v in body.attributes.items() if v is None or v == ""}
    change = repo.apply_profile_changes(sess, {**_coerce_profile({k: v for k, v in body.attributes.items() if k not in removals}), **removals},
                                        origin="citizen")
    results = reevaluate_session(sess, body.lang, reason=f"profile {change['change_type']}")
    repo.save_session(sess)
    return {"profile": sess["profile"], "profile_change": change, "eligibility": results, "session_id": sess["session_id"]}


@router.delete("/profile")
def delete_profile(user: CurrentUser = Depends(get_current_user)):
    db = get_db()
    db.profiles.delete_one({"user_id": user.user_id})
    db.sessions.update_many({"user_id": user.user_id}, {"$set": {"profile": {}, "history": []}})
    audit.record("profile_deleted", action="citizen request", user_id=user.user_id)
    return {"ok": True}


@router.get("/saved-schemes")
def saved(user: CurrentUser = Depends(get_current_user), lang: Lang = "en"):
    ids = [s["scheme_id"] for s in get_db().saved_schemes.find({"user_id": user.user_id}, {"_id": 0})]
    return [_scheme_card(sc, lang) for sc in (repo.get_scheme(i) for i in ids) if sc]


@router.post("/saved-schemes/{scheme_id}")
def save_scheme(scheme_id: str, user: CurrentUser = Depends(get_current_user)):
    _scheme_or_404(scheme_id)
    get_db().saved_schemes.update_one({"user_id": user.user_id, "scheme_id": scheme_id},
                                      {"$set": {"user_id": user.user_id, "scheme_id": scheme_id, "ts": repo.now()}}, upsert=True)
    return {"ok": True}


@router.delete("/saved-schemes/{scheme_id}")
def unsave_scheme(scheme_id: str, user: CurrentUser = Depends(get_current_user)):
    get_db().saved_schemes.delete_one({"user_id": user.user_id, "scheme_id": scheme_id})
    return {"ok": True}


@router.get("/sessions")
def my_sessions(user: CurrentUser = Depends(get_current_user)):
    return list(get_db().sessions.find({"user_id": user.user_id}, {"_id": 0, "session_id": 1, "created_at": 1, "history": 1,
                                                                    "last_candidates": 1}).sort("created_at", -1).limit(20))


@router.get("/my/audit")
def my_audit(user: CurrentUser = Depends(get_current_user)):
    return audit.query({"user_id": user.user_id}, limit=100)


@router.get("/my/evaluations")
def my_evaluations(user: CurrentUser = Depends(get_current_user)):
    return list(get_db().eligibility_evaluations.find({"user_id": user.user_id}, {"_id": 0}).sort("ts", -1).limit(50))
