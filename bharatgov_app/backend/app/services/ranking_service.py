"""Cold-start ranking data (Sec. V-D, Datasets D2/D3).

Scenarios are SYNTHETIC citizen profiles + queries. Scenario-scheme pairs are
graded 0-3 by experts through the admin grading interface (label_source="expert").
Optionally, a transparent heuristic produces labels marked
label_source="synthetic-heuristic" so the training/TreeSHAP pipeline can be
exercised before expert labels exist; any model trained on them carries
synthetic_labels=True and the UI says so. No citizen interaction history is used.
"""
from __future__ import annotations

import random
import uuid
from collections import defaultdict

from fastapi import HTTPException

from app.core import audit
from app.core.eligibility import evaluate_scheme
from app.core.ranking import FEATURE_SCHEMA_VERSION, features, train
from app.core.retrieval import retrieve
from app.config import get_settings
from app.db.store import get_db
from app.services import repo

QUERIES = {
    "en": ["Which government schemes can I get in {state}?", "I am a {occ}, what support is available?",
           "pension for old people in {state}", "scholarship for students with low income", "health insurance for poor families",
           "help for persons with disability", "training stipend for unemployed youth"],
    "hi": ["{state} में मुझे कौन सी सरकारी योजनाएं मिल सकती हैं?", "वृद्धावस्था पेंशन की जानकारी दें", "कम आय वाले विद्यार्थियों के लिए छात्रवृत्ति",
           "किसानों के लिए आय सहायता योजना", "गरीब परिवारों के लिए स्वास्थ्य बीमा"],
    "pa": ["{state} ਵਿੱਚ ਮੈਨੂੰ ਕਿਹੜੀਆਂ ਸਰਕਾਰੀ ਯੋਜਨਾਵਾਂ ਮਿਲ ਸਕਦੀਆਂ ਹਨ?", "ਬੁਢਾਪਾ ਪੈਨਸ਼ਨ ਬਾਰੇ ਦੱਸੋ", "ਕਿਸਾਨਾਂ ਲਈ ਆਮਦਨ ਸਹਾਇਤਾ",
           "ਵਿਦਿਆਰਥੀਆਂ ਲਈ ਵਜ਼ੀਫ਼ਾ", "ਬੇਰੁਜ਼ਗਾਰ ਨੌਜਵਾਨਾਂ ਲਈ ਸਿਖਲਾਈ"],
}
OCCS = ["farmer", "student", "labourer", "unemployed", "homemaker", "salaried"]


def _profile(rng: random.Random, kind: str) -> dict:
    full = {"age": rng.choice([16, 19, 24, 34, 45, 59, 60, 61, 68, 75]), "state": rng.choice(["Punjab", "Punjab", "Haryana", "Delhi"]),
            "occupation": rng.choice(OCCS), "annual_income": rng.choice([60000, 99999, 100000, 150000, 199999, 200000, 240000, 300000, 450000]),
            "gender": rng.choice(["female", "male"]), "receives_govt_pension": rng.random() < 0.2,
            "has_bank_account": rng.random() < 0.85, "land_holding_acres": rng.choice([1, 2.5, 5, 5.5, 8]),
            "is_student": rng.random() < 0.3, "education_level": rng.choice(["school", "post_matric", "undergraduate"]),
            "category": rng.choice(["general", "obc", "sc", "st"]), "disability": rng.random() < 0.15,
            "disability_percent": rng.choice([20, 40, 60]), "marital_status": rng.choice(["married", "widowed", "unmarried"])}
    if full["occupation"] == "student":
        full["is_student"] = True
    if kind == "incomplete":
        keep = rng.sample(sorted(full), k=rng.randint(2, 6))
        full = {k: full[k] for k in keep}
    elif kind == "boundary":  # values exactly at rule thresholds
        full.update(age=rng.choice([18, 35, 60, 70]), annual_income=rng.choice([100000, 200000, 250000, 300000]),
                    land_holding_acres=5, disability_percent=40)
    elif kind == "low_confidence":
        full = {k: {"value": v, "confidence": rng.choice([0.5, 0.84, 0.86, 0.95]), "source": "query_extraction"} for k, v in full.items()}
        return full
    return {k: {"value": v, "confidence": 1.0, "source": "stated"} for k, v in full.items()}


def generate_scenarios(n: int, seed: int, user_id: str) -> dict:
    rng = random.Random(seed)
    db = get_db()
    kinds = ["complete", "incomplete", "boundary", "low_confidence"]
    made = 0
    gamma = get_settings().gamma
    for i in range(n):
        kind = kinds[i % len(kinds)]
        prof = _profile(rng, kind)
        lang = rng.choice(["en", "en", "hi", "pa"])
        st = (prof.get("state") or {}).get("value", "Punjab")
        occ = (prof.get("occupation") or {}).get("value", "farmer")
        q = rng.choice(QUERIES[lang]).format(state={"en": st, "hi": {"Punjab": "पंजाब", "Haryana": "हरियाणा", "Delhi": "दिल्ली"}.get(st, st),
                                                     "pa": {"Punjab": "ਪੰਜਾਬ", "Haryana": "ਹਰਿਆਣਾ", "Delhi": "ਦਿੱਲੀ"}.get(st, st)}[lang], occ=occ)
        sid = f"SC-{seed}-{i:04d}-{uuid.uuid4().hex[:4]}"
        phi = {"state": st} if (prof.get("state") or {}).get("confidence", 0) >= gamma else {}
        rr = retrieve(q, phi)
        pairs = []
        for c in rr.candidates:
            sch = repo.get_scheme(c)
            if not sch:
                continue
            el = evaluate_scheme(c, repo.approved_rules(c), prof, gamma).model_dump()
            pairs.append({"scheme_id": c, "features": features(sch, rr.max_sim.get(c, 0.0), el, prof), "status": el["status"],
                          "missing": el["missing_attributes"]})
        db.ranking_scenarios.insert_one({"scenario_id": sid, "kind": kind, "language": lang, "query": q, "profile": prof,
                                         "pairs": pairs, "feature_schema": FEATURE_SCHEMA_VERSION, "synthetic": True,
                                         "label": "Synthetic scenario — not a real citizen", "created_at": repo.now(),
                                         "created_by": user_id, "seed": seed})
        made += 1
    return {"scenarios_created": made}


def heuristic_grade(pair: dict) -> int:
    """Transparent SYNTHETIC labelling rule (not expert judgement)."""
    f = pair["features"]
    if pair["status"] == "F":
        return 0
    if pair["status"] == "T":
        return 3 if f["x_sim"] >= 0.80 else 2
    return 2 if (f["x_miss"] <= 1 and f["x_sim"] >= 0.80) else 1


def add_expert_label(scenario_id: str, scheme_id: str, grade: int, grader_id: str, note: str | None) -> dict:
    if grade not in (0, 1, 2, 3):
        raise HTTPException(422, "grade must be 0-3")
    db = get_db()
    sc = db.ranking_scenarios.find_one({"scenario_id": scenario_id}, {"_id": 0, "pairs.scheme_id": 1})
    if not sc or scheme_id not in {p["scheme_id"] for p in sc["pairs"]}:
        raise HTTPException(404, "Scenario-scheme pair not found")
    rec = {"scenario_id": scenario_id, "scheme_id": scheme_id, "grade": grade, "grader": grader_id, "note": note,
           "label_source": "expert", "ts": repo.now()}
    db.expert_labels.replace_one({"scenario_id": scenario_id, "scheme_id": scheme_id, "grader": grader_id}, rec, upsert=True)
    audit.record("expert_label", action=f"grade={grade}", user_id=grader_id, scheme_id=scheme_id, metadata={"scenario_id": scenario_id})
    return rec


def training_rows(use_synthetic: bool) -> list[dict]:
    db = get_db()
    labels: dict[tuple, list[int]] = defaultdict(list)
    for l in db.expert_labels.find({"label_source": "expert"}, {"_id": 0}):
        labels[(l["scenario_id"], l["scheme_id"])].append(l["grade"])
    rows = []
    for sc in db.ranking_scenarios.find({"feature_schema": FEATURE_SCHEMA_VERSION}, {"_id": 0}):
        for p in sc["pairs"]:
            key = (sc["scenario_id"], p["scheme_id"])
            if key in labels:
                g = round(sum(labels[key]) / len(labels[key]))
                rows.append({"scenario_id": key[0], "scheme_id": key[1], "features": p["features"], "label": g, "label_source": "expert"})
            elif use_synthetic:
                rows.append({"scenario_id": key[0], "scheme_id": key[1], "features": p["features"], "label": heuristic_grade(p),
                             "label_source": "synthetic-heuristic"})
    return rows


def train_model(use_synthetic: bool, user_id: str) -> dict:
    rows = training_rows(use_synthetic)
    if not rows:
        raise HTTPException(409, "No labelled scenario-scheme pairs. Generate scenarios and add expert grades first.")
    try:
        meta = train(rows)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    audit.record("ranking_training", action=meta["model_id"], user_id=user_id,
                 model_versions={"ranking_model": meta["model_id"], "feature_schema": meta["feature_schema"]},
                 metadata={"label_sources": meta["label_sources"], "synthetic_labels": meta["synthetic_labels"],
                           "rows": meta["n_rows"], "ndcg@5": meta["ndcg@5"]})
    return meta
