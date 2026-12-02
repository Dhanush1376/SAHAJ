"""End-to-end advisory pipeline (Fig. 1, Lanes A and B).

AI retrieves and explains. Deterministic rules decide encoded eligibility.
Ranking orders but never changes status. Every step writes an audit record.
"""
from __future__ import annotations

import uuid
from collections import Counter
from typing import Any

from app.config import get_settings
from app.core import audit
from app.core.attributes import ATTRIBUTES
from app.core.eligibility import evaluate_scheme
from app.core.generation import generate_answer
from app.core.query_understanding import understand
from app.core.ranking import FEATURE_SCHEMA_VERSION, features, rank
from app.core.retrieval import retrieve
from app.db.store import get_db
from app.services import repo


def attr_label(name: str, lang: str) -> str:
    a = ATTRIBUTES.get(name)
    return (a.label.get(lang) or a.label["en"]) if a else name


def evaluate_for(scheme_id: str, profile: dict, lang: str = "en", *, session_id: str | None = None,
                 user_id: str | None = None, reason: str = "evaluation") -> dict:
    s = get_settings()
    rules = repo.approved_rules(scheme_id)
    res = evaluate_scheme(scheme_id, rules, profile, s.gamma).model_dump()
    res["missing_labels"] = [attr_label(m, lang) for m in res["missing_attributes"]]
    res["questions"] = [{"attribute": m, "question": ATTRIBUTES[m].question.get(lang, ATTRIBUTES[m].question["en"]),
                         "type": ATTRIBUTES[m].type.value, "options": ATTRIBUTES[m].enum_values,
                         "sensitive": ATTRIBUTES[m].sensitive} for m in res["missing_attributes"] if m in ATTRIBUTES]
    res["no_approved_rules"] = not rules
    ev_id = uuid.uuid4().hex
    res["evaluation_id"] = ev_id
    get_db().eligibility_evaluations.insert_one({
        "evaluation_id": ev_id, "scheme_id": scheme_id, "session_id": session_id, "user_id": user_id,
        "status": res["status"], "missing": res["missing_attributes"], "rule_versions": res["rule_versions"],
        "trace": [{k: t[k] for k in ("rule_id", "outcome", "rule_version")} for t in res["trace"]],
        "ts": repo.now(), "reason": reason})
    audit.record("eligibility_evaluation", action=f"{scheme_id}:{res['status']}", session_id=session_id, user_id=user_id,
                 scheme_id=scheme_id, rule_versions=res["rule_versions"],
                 metadata={"status": res["status"], "missing": res["missing_attributes"], "gamma": s.gamma,
                           "outcomes": {t["rule_id"]: t["outcome"] for t in res["trace"]}, "reason": reason})
    return res


def next_questions(eligibility: list[dict], lang: str, limit: int = 4) -> list[dict]:
    """Ask only for attributes that would resolve an undecided scheme, most useful first."""
    counts = Counter(m for e in eligibility if e["status"] == "U" for m in e["missing_attributes"])
    out = []
    for name, n in counts.most_common(limit):
        if name in ATTRIBUTES:
            a = ATTRIBUTES[name]
            out.append({"attribute": name, "label": attr_label(name, lang), "question": a.question.get(lang, a.question["en"]),
                        "type": a.type.value, "options": a.enum_values, "sensitive": a.sensitive, "resolves_schemes": n})
    return out


def _phi(filters: dict, profile: dict) -> dict:
    gamma = get_settings().gamma
    phi = {k: v for k, v in (filters or {}).items() if v and k in ("state", "level", "category")}
    st = profile.get("state")
    if "state" not in phi and st and st.get("confidence", 0) >= gamma:
        phi["state"] = st["value"]
    return phi


def advise(query: str, sess: dict, filters: dict | None = None, lang: str | None = None,
           generate: bool = True) -> dict[str, Any]:
    s = get_settings()
    sid, uid = sess["session_id"], sess.get("user_id")
    names_en = repo.scheme_names("en")
    qu = understand(query, names_en)
    lang = lang or qu.language
    audit.record("query", action=qu.intent, session_id=sid, user_id=uid,
                 metadata={"language": qu.language, "script": qu.script, "romanised": qu.romanised,
                           "intent": qu.intent, "extracted_attributes": list(qu.attributes), "query_chars": len(query)})
    change = repo.apply_profile_changes(sess, qu.attributes, origin="query_extraction")

    phi = _phi(filters or {}, sess["profile"])
    if qu.scheme_mentions:
        phi["scheme_ids"] = qu.scheme_mentions
    elif qu.intent in ("follow_up", "list_documents", "understand_benefit", "explain_criteria") and sess.get("last_candidates") \
            and not qu.attributes:
        phi["scheme_ids"] = sess["last_candidates"][:5]
    rr = retrieve(query, phi, answer_language=lang)
    if not rr.evidence and "scheme_ids" in phi:  # follow-up scope found nothing: widen once, transparently
        phi.pop("scheme_ids")
        rr = retrieve(query, phi, answer_language=lang)
    evidence = [e.as_dict() for e in rr.evidence]
    audit.record("retrieval", action=f"{len(evidence)} clauses", session_id=sid, user_id=uid,
                 model_versions={"encoder": rr.encoder, "index": rr.index_label},
                 source_versions={e["clause_id"]: e["source_version"] for e in evidence},
                 metadata={"clause_ids": [e["clause_id"] for e in evidence], "candidates": rr.candidates,
                           "params": rr.params, "normalised_query": rr.normalised_query[:200]})

    schemes = {sid_: repo.get_scheme(sid_) for sid_ in rr.candidates}
    eligibility = [evaluate_for(c, sess["profile"], lang, session_id=sid, user_id=uid, reason="query")
                   for c in rr.candidates if schemes.get(c)]
    elig_by = {e["scheme_id"]: e for e in eligibility}
    items = [{"scheme_id": c, "features": features(schemes[c], rr.max_sim.get(c, 0.0), elig_by[c], sess["profile"])}
             for c in rr.candidates if c in elig_by]
    ranking = rank(items, lang)
    audit.record("ranking_prediction", action=ranking["mode"], session_id=sid, user_id=uid,
                 model_versions={"ranking_model": (ranking.get("model") or {}).get("model_id", "untrained"),
                                 "feature_schema": FEATURE_SCHEMA_VERSION},
                 metadata={"order": [r["scheme_id"] for r in ranking["ranked"]],
                           "shap_top": {r["scheme_id"]: [w["feature"] for w in r.get("why", [])] for r in ranking["ranked"]}})

    ordered = [r["scheme_id"] for r in ranking["ranked"]]
    answer = None
    if generate:
        names_lang = repo.scheme_names(lang)
        ans = generate_answer(query, lang, evidence, {"intent": qu.intent,
                              "schemes": {k: names_lang.get(k) for k in ordered}},
                              [elig_by[k] for k in ordered], names_lang)
        answer = {"language": ans.language, "provider": ans.provider, "nli_model": ans.nli_model, "eta": ans.eta,
                  "citation_faithfulness": ans.citation_faithfulness, "dropped": ans.dropped,
                  "regenerated": ans.regenerated, "cited_sources": ans.cited_sources,
                  "sentences": [x.__dict__ for x in ans.sentences]}
        get_db().citation_logs.insert_one({"session_id": sid, "ts": repo.now(), "provider": ans.provider,
                                           "nli_model": ans.nli_model, "eta": ans.eta, "cf": ans.citation_faithfulness,
                                           "accepted": [x.__dict__ for x in ans.sentences if x.kind == "fact"],
                                           "dropped": ans.dropped})
        audit.record("citation_verification", action=f"cf={ans.citation_faithfulness}", session_id=sid, user_id=uid,
                     model_versions={"generator": ans.provider, "nli": ans.nli_model},
                     metadata={"eta": ans.eta, "dropped": len(ans.dropped), "regenerated": ans.regenerated,
                               "cited": [c["clause_id"] for c in ans.cited_sources]})

    results = []
    for r in ranking["ranked"]:
        sc = schemes[r["scheme_id"]]
        results.append({"scheme": _scheme_card(sc, lang), "eligibility": elig_by[r["scheme_id"]],
                        "ranking": {"score": r["score"], "why": r.get("why", []), "features": r["features"],
                                    "shap": r.get("shap"), "base_value": r.get("base_value")},
                        "evidence": [e for e in evidence if e["scheme_id"] == r["scheme_id"]]})
    sess["history"] = (sess.get("history", []) + [{"q": query[:300], "intent": qu.intent, "ts": repo.now(),
                                                   "candidates": ordered}])[-50:]
    sess["last_candidates"] = ordered
    sess["language"] = lang
    repo.save_session(sess)
    return {"session_id": sid, "understanding": qu.__dict__, "profile": sess["profile"], "profile_change": change,
            "retrieval": {"normalised_query": rr.normalised_query, "script": rr.script, "language": rr.language,
                          "romanised": rr.romanised, "params": rr.params, "index": rr.index_label, "encoder": rr.encoder,
                          "raw_hits": rr.raw_hits, "evidence": evidence},
            "ranking": {"mode": ranking["mode"], "model": ranking.get("model"), "notice": ranking.get("notice")},
            "results": results, "answer": answer, "questions": next_questions(eligibility, lang)}


def _scheme_card(sc: dict, lang: str) -> dict:
    pick = lambda d: (d or {}).get(lang) or (d or {}).get("en")
    return {"scheme_id": sc["scheme_id"], "name": pick(sc["name"]), "description": pick(sc["description"]),
            "level": sc["level"], "department": sc["department"], "states": sc["states"], "category": sc["category"],
            "benefit_type": sc["benefit_type"], "benefit": pick(sc["benefit_description"]),
            "last_verified": sc["last_verified"], "synthetic": sc.get("synthetic", False),
            "synthetic_label": sc.get("synthetic_label"), "official_source_url": sc["official_source_url"]}


def reevaluate_session(sess: dict, lang: str, reason: str) -> list[dict]:
    """Profile changed: re-run Algorithm 2 for the session's current candidates."""
    return [evaluate_for(c, sess["profile"], lang, session_id=sess["session_id"], user_id=sess.get("user_id"), reason=reason)
            for c in sess.get("last_candidates", [])]
