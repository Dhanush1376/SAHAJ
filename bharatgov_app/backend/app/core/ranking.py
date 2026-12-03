"""Algorithm 3 - personalised cold-start ranking (Sec. V-D, Eqs. 11-15).

Ranking orders candidates; it NEVER changes eligibility status (that comes from
Algorithm 2 and is passed through untouched).

Features (Table II), schema FEATURE_SCHEMA_VERSION:
  x_sim   max cosine between q and a clause of s in E
  x_T/F/U share of approved rules that are Met / Not Met / Insufficient
  x_miss  |M(s, A)|
  x_match share of the scheme's target-group dimensions (occupation, category,
          gender, state) whose value the profile matches (absent = no match)
  x_level central/state one-hot;  x_type benefit-type one-hot
  x_rec   exp(-Δt_s / tau), Δt_s = days since last verification

Model: XGBoost `rank:ndcg` (LambdaMART, Eq. 13) with gamma_T / lambda regularisation
(Eq. 12). TreeSHAP: XGBoost `pred_contribs=True` - Lundberg et al.'s exact TreeSHAP
algorithm, phi_0 + sum phi_i = margin output (Eq. 15).

If no trained model exists the service runs in an explicit "untrained" mode that
orders by x_sim only (the similarity-only baseline) and returns NO SHAP values.
"""
from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.config import get_settings
from app.db.store import get_db

FEATURE_SCHEMA_VERSION = "rank-features-v1"
BENEFIT_TYPES = ["cash_transfer", "pension", "scholarship", "insurance", "subsidy", "loan", "in_kind", "training"]
FEATURES = (["x_sim", "x_T", "x_F", "x_U", "x_miss", "x_match", "x_level_central", "x_level_state"]
            + [f"x_type_{t}" for t in BENEFIT_TYPES] + ["x_rec"])
MATCH_DIMS = ("occupation", "category", "gender", "state")


def _val(profile: dict, k: str) -> Any:
    e = profile.get(k)
    return e.get("value") if isinstance(e, dict) else e


def features(scheme: dict, sim: float, elig: dict, profile: dict, today: date | None = None) -> dict[str, float]:
    s = get_settings()
    trace = elig["trace"]
    n = len(trace) or 1
    tg = {k: v for k, v in (scheme.get("target_group") or {}).items() if k in MATCH_DIMS and v}
    matches = 0
    for k, allowed in tg.items():
        v = _val(profile, k)
        if v is not None and (str(v).lower() in {str(a).lower() for a in allowed} or "ALL" in allowed):
            matches += 1
    lv = scheme.get("last_verified")
    lv = date.fromisoformat(str(lv)[:10]) if lv else None
    dt = ((today or date.today()) - lv).days if lv else 10 * 365
    f = {"x_sim": float(sim),
         "x_T": sum(t["outcome"] == "T" for t in trace) / n,
         "x_F": sum(t["outcome"] == "F" for t in trace) / n,
         "x_U": sum(t["outcome"] == "U" for t in trace) / n,
         "x_miss": float(len(elig.get("missing_attributes", []))),
         "x_match": (matches / len(tg)) if tg else 0.0,
         "x_level_central": 1.0 if scheme.get("level") == "central" else 0.0,
         "x_level_state": 1.0 if scheme.get("level") == "state" else 0.0,
         "x_rec": math.exp(-max(dt, 0) / s.recency_tau_days)}
    for t in BENEFIT_TYPES:
        f[f"x_type_{t}"] = 1.0 if scheme.get("benefit_type") == t else 0.0
    return f


def vec(f: dict[str, float]) -> list[float]:
    return [float(f[k]) for k in FEATURES]


# ---- explanation text -----------------------------------------------------------
REASONS = {
    "x_sim": ({"en": "Closely matches what you asked about", "hi": "आपके प्रश्न से काफ़ी मेल खाती है",
               "pa": "ਤੁਹਾਡੇ ਸਵਾਲ ਨਾਲ ਕਾਫ਼ੀ ਮੇਲ ਖਾਂਦੀ ਹੈ"},
              {"en": "Only loosely related to your question", "hi": "आपके प्रश्न से कम संबंधित",
               "pa": "ਤੁਹਾਡੇ ਸਵਾਲ ਨਾਲ ਘੱਟ ਸੰਬੰਧਿਤ"}),
    "x_T": ({"en": "Many of its conditions are already met", "hi": "इसकी कई शर्तें पहले से पूरी हैं",
             "pa": "ਇਸ ਦੀਆਂ ਕਈ ਸ਼ਰਤਾਂ ਪਹਿਲਾਂ ਹੀ ਪੂਰੀਆਂ ਹਨ"},
            {"en": "Few of its conditions are confirmed as met", "hi": "इसकी कम शर्तें पूरी होने की पुष्टि है",
             "pa": "ਇਸ ਦੀਆਂ ਘੱਟ ਸ਼ਰਤਾਂ ਪੂਰੀਆਂ ਹੋਣ ਦੀ ਪੁਸ਼ਟੀ ਹੈ"}),
    "x_F": ({"en": "No conditions are failing", "hi": "कोई शर्त विफल नहीं है", "pa": "ਕੋਈ ਸ਼ਰਤ ਫੇਲ੍ਹ ਨਹੀਂ ਹੈ"},
            {"en": "Some conditions are not met", "hi": "कुछ शर्तें पूरी नहीं होतीं", "pa": "ਕੁਝ ਸ਼ਰਤਾਂ ਪੂਰੀਆਂ ਨਹੀਂ ਹੁੰਦੀਆਂ"}),
    "x_U": ({"en": "Little information is still missing", "hi": "बहुत कम जानकारी बाकी है", "pa": "ਬਹੁਤ ਘੱਟ ਜਾਣਕਾਰੀ ਬਾਕੀ ਹੈ"},
            {"en": "Several criteria still need information", "hi": "कई शर्तों के लिए अभी जानकारी चाहिए",
             "pa": "ਕਈ ਸ਼ਰਤਾਂ ਲਈ ਅਜੇ ਜਾਣਕਾਰੀ ਚਾਹੀਦੀ ਹੈ"}),
    "x_miss": ({"en": "Few questions left to answer", "hi": "बहुत कम प्रश्न बाकी हैं", "pa": "ਬਹੁਤ ਘੱਟ ਸਵਾਲ ਬਾਕੀ ਹਨ"},
               {"en": "Several details still to provide", "hi": "कई विवरण अभी देने हैं", "pa": "ਕਈ ਵੇਰਵੇ ਅਜੇ ਦੇਣੇ ਹਨ"}),
    "x_match": ({"en": "Aimed at people like you (occupation, region or group)",
                 "hi": "आप जैसे लोगों के लिए (व्यवसाय, क्षेत्र या वर्ग)", "pa": "ਤੁਹਾਡੇ ਵਰਗੇ ਲੋਕਾਂ ਲਈ (ਕਿੱਤਾ, ਖੇਤਰ ਜਾਂ ਵਰਗ)"},
                {"en": "Aimed at a different target group", "hi": "किसी अलग लक्षित वर्ग के लिए",
                 "pa": "ਕਿਸੇ ਵੱਖਰੇ ਨਿਸ਼ਾਨਾ ਸਮੂਹ ਲਈ"}),
    "x_level": ({"en": "Government level of the scheme", "hi": "योजना का सरकारी स्तर", "pa": "ਯੋਜਨਾ ਦਾ ਸਰਕਾਰੀ ਪੱਧਰ"},) * 2,
    "x_type": ({"en": "Type of benefit offered", "hi": "दिए जाने वाले लाभ का प्रकार", "pa": "ਦਿੱਤੇ ਜਾਂਦੇ ਲਾਭ ਦੀ ਕਿਸਮ"},) * 2,
    "x_rec": ({"en": "Recently verified against official sources", "hi": "हाल ही में आधिकारिक स्रोतों से सत्यापित",
               "pa": "ਹਾਲ ਹੀ ਵਿੱਚ ਅਧਿਕਾਰਤ ਸਰੋਤਾਂ ਨਾਲ ਤਸਦੀਕ"},
              {"en": "Not verified recently", "hi": "हाल में सत्यापित नहीं", "pa": "ਹਾਲ ਹੀ ਵਿੱਚ ਤਸਦੀਕ ਨਹੀਂ"}),
}

# Telugu reasons (machine-assisted, awaiting native-speaker review). (positive, negative) per feature group.
_REASONS_TE = {
    "x_sim": ("మీ ప్రశ్నకు బాగా సరిపోతుంది", "మీ ప్రశ్నకు కొంచెమే సంబంధం ఉంది"),
    "x_T": ("దీని చాలా షరతులు ఇప్పటికే నెరవేరాయి", "దీని కొన్ని షరతులే నెరవేరినట్లు నిర్ధారణ అయింది"),
    "x_F": ("ఏ షరతూ విఫలం కాలేదు", "కొన్ని షరతులు నెరవేరలేదు"),
    "x_U": ("చాలా తక్కువ సమాచారం మాత్రమే మిగిలి ఉంది", "చాలా షరతులకు ఇంకా సమాచారం కావాలి"),
    "x_miss": ("సమాధానం ఇవ్వాల్సిన ప్రశ్నలు కొన్నే ఉన్నాయి", "ఇంకా చాలా వివరాలు ఇవ్వాలి"),
    "x_match": ("మీలాంటి వారి కోసం (వృత్తి, ప్రాంతం లేదా వర్గం)", "వేరే లక్ష్య వర్గం కోసం"),
    "x_level": ("పథకం ప్రభుత్వ స్థాయి", "పథకం ప్రభుత్వ స్థాయి"),
    "x_type": ("అందించే ప్రయోజనం రకం", "అందించే ప్రయోజనం రకం"),
    "x_rec": ("ఇటీవల అధికారిక మూలాలతో ధృవీకరించబడింది", "ఇటీవల ధృవీకరించబడలేదు"),
}
for _k, (_pos, _neg) in _REASONS_TE.items():
    REASONS[_k][0]["te"], REASONS[_k][1]["te"] = _pos, _neg


def _group(feature: str) -> str:
    return "x_level" if feature.startswith("x_level") else "x_type" if feature.startswith("x_type") else feature


def explain(phi: list[float], fvals: dict[str, float], h: int, lang: str = "en") -> list[dict]:
    """Top-h features by |phi|, one-hot groups summed. Text is chosen from the SIGN of
    the actual contribution, so the explanation always matches the model."""
    grouped: dict[str, float] = {}
    for name, p in zip(FEATURES, phi):
        grouped[_group(name)] = grouped.get(_group(name), 0.0) + float(p)
    top = sorted(grouped.items(), key=lambda kv: -abs(kv[1]))[:h]
    out = []
    for g, p in top:
        pos, neg = REASONS[g]
        raw = {k: v for k, v in fvals.items() if _group(k) == g}
        out.append({"feature": g, "phi": round(p, 4), "direction": "up" if p >= 0 else "down",
                    "text": (pos if p >= 0 else neg).get(lang, (pos if p >= 0 else neg)["en"]), "value": raw})
    return out


# ---- model ----------------------------------------------------------------------
@dataclass
class LoadedModel:
    model_id: str
    booster: Any
    meta: dict


_cache: dict[str, LoadedModel] = {}


def active_model() -> LoadedModel | None:
    meta = get_db().ranking_models.find_one({"active": True}, {"_id": 0})
    if not meta:
        return None
    if meta["model_id"] in _cache:
        return _cache[meta["model_id"]]
    import xgboost as xgb

    path = Path(meta["path"])
    if not path.exists():
        return None
    b = xgb.Booster()
    b.load_model(str(path))
    _cache[meta["model_id"]] = LoadedModel(meta["model_id"], b, meta)
    return _cache[meta["model_id"]]


def rank(items: list[dict], lang: str = "en") -> dict:
    """items: [{scheme_id, features}] -> ordered list with score and SHAP explanation."""
    s = get_settings()
    m = active_model()
    if not items:
        return {"mode": "trained" if m else "untrained", "ranked": [], "model": m.meta if m else None}
    if m is None:
        ranked = sorted(items, key=lambda it: -it["features"]["x_sim"])
        for it in ranked:
            it.update(score=it["features"]["x_sim"], shap=None, base_value=None, why=[])
        return {"mode": "untrained", "ranked": ranked, "model": None,
                "notice": "Ranking model not trained: ordered by evidence relevance (x_sim) only. No explanations."}
    import xgboost as xgb

    X = np.asarray([vec(it["features"]) for it in items], dtype=np.float32)
    d = xgb.DMatrix(X, feature_names=FEATURES)
    scores = m.booster.predict(d, output_margin=True)
    contribs = m.booster.predict(d, pred_contribs=True)  # TreeSHAP: [phi_1..phi_p, phi_0]
    for it, sc, ph in zip(items, scores, contribs):
        it.update(score=float(sc), shap=dict(zip(FEATURES, map(float, ph[:-1]))), base_value=float(ph[-1]),
                  why=explain(list(ph[:-1]), it["features"], s.explanation_size_h, lang))
    ranked = sorted(items, key=lambda it: -it["score"])
    meta = {k: m.meta[k] for k in ("model_id", "feature_schema", "label_sources", "synthetic_labels", "trained_at",
                                   "objective") if k in m.meta}
    notice = None
    if m.meta.get("synthetic_labels"):
        notice = "Ranking model trained on SYNTHETIC heuristic labels (not expert-graded). Ordering is illustrative."
    return {"mode": "trained", "ranked": ranked, "model": meta, "notice": notice}


def train(rows: list[dict], params: dict | None = None, label_sources: list[str] | None = None,
          seed: int = 7, activate: bool = True, tag: str | None = None) -> dict:
    """rows: [{scenario_id, scheme_id, features, label (0-3), label_source}].
    Split by scenario (train/val/test 70/15/15). Returns metadata incl. nDCG@5 per split."""
    import xgboost as xgb

    from app.evaluation.metrics import ndcg_at_k

    s = get_settings()
    rng = np.random.default_rng(seed)
    scen = sorted({r["scenario_id"] for r in rows})
    rng.shuffle(scen)
    n = len(scen)
    if n < 6:
        raise ValueError("need at least 6 labelled scenarios")
    cut1, cut2 = int(0.7 * n), int(0.85 * n)
    split = {sid: ("train" if i < cut1 else "val" if i < cut2 else "test") for i, sid in enumerate(scen)}

    def mk(part):
        rs = sorted([r for r in rows if split[r["scenario_id"]] == part], key=lambda r: r["scenario_id"])
        X = np.asarray([vec(r["features"]) for r in rs], dtype=np.float32)
        y = np.asarray([r["label"] for r in rs], dtype=np.float32)
        groups, last = [], None
        for r in rs:
            if r["scenario_id"] != last:
                groups.append(0)
                last = r["scenario_id"]
            groups[-1] += 1
        dm = xgb.DMatrix(X, label=y, feature_names=FEATURES)
        dm.set_group(groups)
        return dm, rs

    dtr, rtr = mk("train")
    dva, rva = mk("val")
    dte, rte = mk("test")
    p = {"objective": "rank:ndcg", "eval_metric": "ndcg@5", "eta": 0.1, "max_depth": 4, "gamma": 0.5,
         "lambda": 1.0, "min_child_weight": 1, "subsample": 0.9, "seed": seed, "lambdarank_pair_method": "topk"}
    p.update(params or {})
    booster = xgb.train(p, dtr, num_boost_round=200, evals=[(dva, "val")], early_stopping_rounds=20, verbose_eval=False)

    def split_ndcg(dm, rs):
        if not rs:
            return None
        pred = booster.predict(dm, output_margin=True)
        by: dict[str, list] = {}
        for r, sc in zip(rs, pred):
            by.setdefault(r["scenario_id"], []).append((sc, r["label"]))
        vals = [ndcg_at_k([g for _, g in sorted(v, key=lambda t: -t[0])], 5) for v in by.values()]
        return float(np.mean(vals))

    model_id = f"rank-{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
    s.ranking_model_dir.mkdir(parents=True, exist_ok=True)
    path = s.ranking_model_dir / f"{model_id}.json"
    booster.save_model(str(path))
    sources = sorted({r.get("label_source", "unknown") for r in rows})
    meta = {"model_id": model_id, "path": str(path), "feature_schema": FEATURE_SCHEMA_VERSION, "features": FEATURES,
            "objective": "rank:ndcg (LambdaMART)", "params": p, "best_iteration": int(booster.best_iteration),
            "label_sources": label_sources or sources, "synthetic_labels": any(x.startswith("synthetic") for x in sources),
            "n_rows": len(rows), "n_scenarios": n, "split_counts": {"train": len(rtr), "val": len(rva), "test": len(rte)},
            "ndcg@5": {"train": split_ndcg(dtr, rtr), "val": split_ndcg(dva, rva), "test": split_ndcg(dte, rte)},
            "trained_at": datetime.now(timezone.utc).isoformat(), "active": activate, "tag": tag}
    db = get_db()
    if activate:
        db.ranking_models.update_many({}, {"$set": {"active": False}})
    db.ranking_models.insert_one(dict(meta))
    _cache.clear()
    return json.loads(json.dumps(meta, default=str))
