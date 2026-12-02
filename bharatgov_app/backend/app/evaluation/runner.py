"""Evaluation runners for Sec. VII. Each returns a dict with `provenance`, `config`
and measured values only. Baselines that need an unavailable component return
{"status": "not_run", "reason": ...}. Nothing here is a reported research result
unless run on properly collected D1-D4 data."""
from __future__ import annotations

import math
import random
import re
import tempfile
import uuid
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from app.config import get_settings
from app.core import audit
from app.core.embeddings import get_encoder
from app.core.normalise import normalise, prepare_query
from app.db.store import get_db
from app.db.vector import DevExactVectorIndex, build_filter, get_vector_index
from app.evaluation import metrics as M
from app.evaluation.datasets import D1_SEED, PROVENANCE_D1_SEED, d2_profiles, oracle_outcome
from app.services import repo

FORMS = ["en", "hi", "pa", "romanised", "code_mixed"]


def _groups(hits: list[tuple[dict, float]]) -> list[str]:
    seen, out = set(), []
    for d, _ in hits:
        g = d.get("parallel_group") or d["clause_id"]
        if g not in seen:
            seen.add(g)
            out.append(g)
    return out


# ---------------------------------------------------------------- BM25 baseline
class BM25:
    def __init__(self, docs: list[dict], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.toks = [re.findall(r"[\wऀ-ॿ਀-੿]+", normalise(d["text"])) for d in docs]
        self.avg = sum(map(len, self.toks)) / max(len(self.toks), 1)
        self.df = Counter(t for ts in self.toks for t in set(ts))
        self.N, self.k1, self.b = len(docs), k1, b

    def search(self, q: str, k: int) -> list[tuple[dict, float]]:
        qt = re.findall(r"[\wऀ-ॿ਀-੿]+", normalise(q))
        scores = []
        for d, ts in zip(self.docs, self.toks):
            tf = Counter(ts)
            s = 0.0
            for t in qt:
                if t in tf:
                    idf = math.log(1 + (self.N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * len(ts) / self.avg))
            scores.append((d, s))
        return sorted(scores, key=lambda x: -x[1])[:k]


# ---------------------------------------------------------------- retrieval (D1)
def eval_retrieval(k: int = 5, depth: int = 20, dataset: list[dict] | None = None) -> dict:
    data = dataset or D1_SEED
    enc = get_encoder()
    clauses = list(get_db().clauses.find(build_filter({}), {"_id": 0}))
    bm25 = BM25(clauses)
    exact = DevExactVectorIndex()
    index = get_vector_index()
    configs: dict[str, Any] = {}

    def run(name: str, searcher):
        per_form: dict[str, list] = {f: [] for f in FORMS}
        lists: dict[tuple, list[str]] = {}
        for item in data:
            for form, q in item["queries"].items():
                ranked = _groups(searcher(q))
                lists[(item["topic"], form)] = ranked
                per_form[form].append((ranked, item["relevant"]))
        allruns = [r for v in per_form.values() for r in v]
        res = {"recall@k": np.mean([M.recall_at_k(r, rel, k) for r, rel in allruns]),
               "mrr": M.mrr(allruns),
               "ndcg@k": np.mean([M.ndcg_at_k([1.0 if g in set(rel) else 0.0 for g in r], k, [1.0] * len(rel)) for r, rel in allruns]),
               "per_language_recall@k": {f: (np.mean([M.recall_at_k(r, rel, k) for r, rel in v]) if v else None) for f, v in per_form.items()},
               "jaccard@k": {}}
        for a, b in (("en", "hi"), ("en", "pa"), ("hi", "pa"), ("hi", "romanised")):
            vals = [M.jaccard_at_k(lists[(it["topic"], a)], lists[(it["topic"], b)], k) for it in data
                    if (it["topic"], a) in lists and (it["topic"], b) in lists]
            res["jaccard@k"][f"{a}-{b}"] = float(np.mean(vals)) if vals else None
        res["recall@k_ci95"] = M.bootstrap_ci([M.recall_at_k(r, rel, k) for r, rel in allruns])
        configs[name] = {kk: (float(v) if isinstance(v, (np.floating, float)) else v) for kk, v in res.items()}

    run("proposed:normalised+" + enc.name, lambda q: index.search(enc.encode_queries([prepare_query(q)[0]])[0], depth, {}))
    run("baseline:no_normalisation", lambda q: index.search(enc.encode_queries([q])[0], depth, {}))
    run("baseline:bm25", lambda q: bm25.search(q, depth))
    configs["baseline:translate_to_english"] = {"status": "not_run",
                                               "reason": "No machine-translation component configured; the paper's design avoids MT in the pipeline."}
    configs["baseline:other_encoders"] = {"status": "not_run",
                                         "reason": "Set BG_ENCODER_MODEL (e.g. sentence-transformers/LaBSE) and re-index to compare encoders."}
    if get_settings().db_mode == "atlas":
        vals = []
        for item in data:
            for q in item["queries"].values():
                qv = enc.encode_queries([prepare_query(q)[0]])[0]
                vals.append(M.ann_recall([d["clause_id"] for d, _ in index.search(qv, k, {})],
                                         [d["clause_id"] for d, _ in exact.search(qv, k, {})], k))
        configs["ann_recall@k"] = float(np.mean(vals))
    else:
        configs["ann_recall@k"] = {"status": "not_applicable", "reason": "Dev adapter performs exact search; ANN recall needs Atlas."}
    return {"suite": "retrieval", "k": k, "depth": depth, "n_queries": sum(len(i["queries"]) for i in data),
            "provenance": PROVENANCE_D1_SEED if dataset is None else "imported", "encoder": enc.name,
            "encoder_semantic": enc.is_semantic, "index": index.label, "configs": configs}


# ---------------------------------------------------------------- eligibility (D2)
def eval_eligibility(n: int = 200, seed: int = 3) -> dict:
    from app.core.eligibility import K, evaluate_scheme, extends

    gamma = get_settings().gamma
    schemes = [s["scheme_id"] for s in get_db().schemes.find({"status": "active"}, {"scheme_id": 1})]
    rules = {s: repo.approved_rules(s) for s in schemes}
    pred, gold, pred_bin = [], [], []
    miss_tp = miss_fp = miss_fn = 0
    for item in d2_profiles(n, seed):
        p = item["profile"]
        for sid in schemes:
            res = evaluate_scheme(sid, rules[sid], p, gamma)
            gold_missing = set()
            for t, r in zip(res.trace, rules[sid]):
                g = oracle_outcome(r.model_dump(), p, gamma)
                pred.append(t.outcome)
                gold.append(g)
                pred_bin.append("T" if t.outcome == "T" else "F")  # binary baseline collapses U -> F
                if g == "U":
                    gold_missing.add(r.attribute)
            gold_status = min((max((("F", "U", "T").index(oracle_outcome(r.model_dump(), p, gamma)) for r in grp), default=0)
                               for grp in _groups_of(rules[sid])), default=1)
            gm = gold_missing if gold_status == 1 else set()
            pm = set(res.missing_attributes)
            miss_tp += len(pm & gm)
            miss_fp += len(pm - gm)
            miss_fn += len(gm - pm)
    stab = stability_check(trials=300, seed=seed)
    return {"suite": "eligibility", "provenance": "synthetic D2 profiles; gold from independent oracle (constructed)",
            "n_profiles": n, "n_criteria": len(gold),
            "per_criterion_agreement": {"deterministic_three_valued": M.agreement(pred, gold),
                                        "baseline:binary_classifier(U->F)": M.agreement(pred_bin, gold)},
            "insufficient_recall(gold U labelled U)": {"deterministic_three_valued": M.insufficient_recall(pred, gold),
                                                       "baseline:binary_classifier(U->F)": M.insufficient_recall(pred_bin, gold)},
            "missing_fact_detection": {"precision": miss_tp / (miss_tp + miss_fp) if miss_tp + miss_fp else None,
                                       "recall": miss_tp / (miss_tp + miss_fn) if miss_tp + miss_fn else None},
            "baseline:llm_only": {"status": "not_run", "reason": "LLM-only eligibility is an evaluation baseline only; "
                                  "configure BG_LLM_PROVIDER and run python -m app.evaluation.llm_baseline (evaluation only)."},
            "stability_proposition_1": stab}


def _groups_of(rules):
    g: dict[str, list] = {}
    for r in rules:
        g.setdefault(r.group_id, []).append(r)
    return list(g.values())


def stability_check(trials: int = 300, seed: int = 0) -> dict:
    """Randomly extend profiles (add missing attributes) and confirm decided statuses never change."""
    from app.core.eligibility import evaluate_scheme, extends
    from app.services.ranking_service import _profile

    gamma = get_settings().gamma
    rng = random.Random(seed)
    schemes = [s["scheme_id"] for s in get_db().schemes.find({"status": "active"}, {"scheme_id": 1})]
    rules = {s: repo.approved_rules(s) for s in schemes}
    violations, decided, checked = [], 0, 0
    for _ in range(trials):
        full = _profile(rng, "complete")
        keep = rng.sample(sorted(full), k=rng.randint(0, len(full)))
        a = {k: full[k] for k in keep}
        a2 = dict(a)
        for k in sorted(set(full) - set(keep)):
            if rng.random() < 0.6:
                a2[k] = full[k]
        assert extends(a, a2, gamma)
        for sid in schemes:
            e1 = evaluate_scheme(sid, rules[sid], a, gamma).status
            e2 = evaluate_scheme(sid, rules[sid], a2, gamma).status
            checked += 1
            if e1 in ("T", "F"):
                decided += 1
                if e2 != e1:
                    violations.append({"scheme": sid, "before": e1, "after": e2})
    return {"pairs_checked": checked, "decided_before": decided, "violations": len(violations), "examples": violations[:5]}


# ---------------------------------------------------------------- ranking (D3)
def eval_ranking(k: int = 5, allow_synthetic: bool = False) -> dict:
    import xgboost as xgb

    from app.core.ranking import FEATURES, active_model, vec
    from app.services.ranking_service import training_rows

    rows = training_rows(allow_synthetic)
    if not rows:
        return {"suite": "ranking", "status": "not_run", "reason": "No expert-graded scenario-scheme pairs (D3)."}
    m = active_model()
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["scenario_id"], []).append(r)
    res: dict[str, Any] = {"suite": "ranking", "label_sources": sorted({r["label_source"] for r in rows}),
                           "provenance": "expert labels" if not allow_synthetic else "includes SYNTHETIC heuristic labels",
                           "n_scenarios": len(by), "note": "Evaluated on all labelled scenarios incl. training ones unless "
                           "the model's test split is used; see model metadata ndcg@5.test for held-out scores."}

    def ndcg_by(scorer):
        vals = []
        for rs in by.values():
            sc = scorer(rs)
            order = [r["label"] for _, r in sorted(zip(sc, rs), key=lambda t: -t[0])]
            vals.append(M.ndcg_at_k(order, k))
        return float(np.mean(vals))

    res["baseline:similarity_only"] = ndcg_by(lambda rs: [r["features"]["x_sim"] for r in rs])
    if m:
        res["trained_model"] = ndcg_by(lambda rs: list(m.booster.predict(xgb.DMatrix(np.asarray([vec(r["features"]) for r in rs], np.float32),
                                                                                  feature_names=FEATURES), output_margin=True)))
        res["model_id"] = m.model_id
        res["model_heldout_ndcg@5"] = m.meta.get("ndcg@5")
        # SHAP stability: Spearman correlation of |phi| under small perturbations of x_sim
        rng = np.random.default_rng(0)
        X = np.asarray([vec(r["features"]) for r in rows[:300]], np.float32)
        X2 = X.copy()
        X2[:, FEATURES.index("x_sim")] += rng.normal(0, 0.01, len(X2))
        c1 = m.booster.predict(xgb.DMatrix(X, feature_names=FEATURES), pred_contribs=True)[:, :-1]
        c2 = m.booster.predict(xgb.DMatrix(X2, feature_names=FEATURES), pred_contribs=True)[:, :-1]
        rhos = [M.spearman(list(np.abs(a)), list(np.abs(b))) for a, b in zip(c1, c2)]
        res["shap_stability_spearman_mean"] = float(np.nanmean(rhos))
        additivity = m.booster.predict(xgb.DMatrix(X, feature_names=FEATURES), pred_contribs=True).sum(1) - \
            m.booster.predict(xgb.DMatrix(X, feature_names=FEATURES), output_margin=True)
        res["shap_additivity_max_abs_error"] = float(np.abs(additivity).max())
    else:
        res["trained_model"] = {"status": "not_run", "reason": "No trained ranking model."}
    res["baseline:no_eligibility_features"] = {"status": "not_run",
                                               "reason": "Requires training a separate model with x_T/x_F/x_U/x_miss removed; "
                                                         "use python -m scripts.run_eval --ablation."}
    return res


# ---------------------------------------------------------------- OCR + risk (D4)
def _norm_field(name: str, v: Any) -> str:
    from app.core.documents import parse_amount, parse_date

    if v is None:
        return ""
    s = str(v)
    if name == "annual_income":
        a = parse_amount(s) if not isinstance(v, (int, float)) else float(v)
        return str(int(a)) if a is not None else s
    if name in ("issue_date", "valid_until"):
        d = parse_date(s) if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else date.fromisoformat(s)
        return d.isoformat() if d else s
    return normalise(s)


def eval_documents(n_per_variant: int = 2, seed: int = 11) -> dict:
    from app.core.doc_risk import assess
    from app.core.documents import OCRUnavailable, extract_fields, process_file
    from app.evaluation.synth_docs import generate

    s = get_settings()
    rules = repo.approved_rules("DEMO-PB-OAP-01")
    tmp = Path(tempfile.mkdtemp(prefix="d4_"))
    certs = generate(tmp, n_per_variant, seed)
    rows, conf_correct, risks, truth_incons = [], [], [], []
    signal_hits: dict[str, list[int]] = {}
    fam_scores = {"consistency": [], "visual": []}
    for c in certs:
        data = (tmp / c.file).read_bytes()
        try:
            ocr = process_file(data, c.mime, "en")
        except OCRUnavailable as e:
            rows.append({"doc": c.doc_id, "variant": c.variant, "status": "ocr_unavailable", "reason": str(e)[:200]})
            continue
        ext = extract_fields(ocr)
        f = ext["fields"]
        match, cer_vals = {}, []
        for name, tv in c.fields.items():
            if name not in ("certificate_number", "name", "annual_income", "issue_date", "valid_until", "issuing_authority"):
                continue
            got = f.get(name, {})
            ok = _norm_field(name, got.get("value") if got.get("value") is not None else got.get("raw")) == _norm_field(name, tv)
            match[name] = ok
            cer_vals.append(M.cer(_norm_field(name, tv), _norm_field(name, got.get("raw"))))
            if got:
                conf_correct.append((got.get("confidence", 0.0), int(ok)))
        stated = {"annual_income": {"value": c.stated_income, "confidence": 1.0, "source": "stated"}} if c.stated_income else {}
        a = assess(fields=f, doc_type=ext["doc_type"], rules=rules, stated=stated, ocr=ocr, mime=c.mime)
        risks.append(a["risk"])
        truth_incons.append(int(c.seeded_inconsistency))
        for sig in c.expected_signals:
            signal_hits.setdefault(sig, []).append(int(a["signals"][sig]["value"] > 0))
        for fam in fam_scores:
            ws = {k: v for k, v in s.risk_weights.items() if a["signals"][k]["family"] == fam}
            tot = sum(ws.values())
            fam_scores[fam].append(sum(w * a["signals"][k]["value"] for k, w in ws.items()) / tot if tot else 0.0)
        rows.append({"doc": c.doc_id, "variant": c.variant, "path": ocr.path, "engine": ocr.engine,
                     "field_match": match, "cer_mean": float(np.mean(cer_vals)) if cer_vals else None,
                     "risk": a["risk"], "review": a["route_to_review"], "expected_signals": c.expected_signals,
                     "fired": [k for k, v in a["signals"].items() if v["value"] > 0]})
    ok_rows = [r for r in rows if "field_match" in r]
    b = max(1, sum(truth_incons))
    out = {"suite": "documents", "provenance": "synthetic D4 certificates (generated, seeded inconsistencies)",
           "n_documents": len(certs), "processed": len(ok_rows),
           "field_match_rate": float(np.mean([v for r in ok_rows for v in r["field_match"].values()])) if ok_rows else None,
           "cer_mean": float(np.mean([r["cer_mean"] for r in ok_rows if r["cer_mean"] is not None])) if ok_rows else None,
           "cer_by_path": {p: float(np.mean([r["cer_mean"] for r in ok_rows if r["path"] == p and r["cer_mean"] is not None]))
                           for p in {r["path"] for r in ok_rows}},
           "confidence_calibration_ece": M.expected_calibration_error([c for c, _ in conf_correct], [k for _, k in conf_correct]) if conf_correct else None,
           "risk_precision_at_b": {"b": b, "proposed": M.precision_at_budget(risks, truth_incons, b),
                                   "baseline:consistency_only": M.precision_at_budget(fam_scores["consistency"], truth_incons, b),
                                   "baseline:visual_only": M.precision_at_budget(fam_scores["visual"], truth_incons, b)},
           "signal_detection_rate": {k: float(np.mean(v)) for k, v in signal_hits.items()},
           "ocr_engine_comparison": {"status": "partial", "reason": "Tesseract not installed in this environment; only the "
                                     "configured engine was run."},
           "unseen_document_types": {"status": "not_run", "reason": "Requires real or new synthetic document types held out from weight setting."},
           "rows": rows}
    return out


# ---------------------------------------------------------------- C1-C7
def prototype_checks() -> dict:
    from app.core.doc_risk import DISCLAIMER, assess
    from app.core.documents import extract_fields, process_file
    from app.evaluation.synth_docs import generate
    from app.services.advisory import advise

    checks: dict[str, dict] = {}
    sess = repo.new_session(None)
    out = advise("old age pension in Punjab, I am 67 years old", sess, {}, "en")
    facts = [x for x in (out["answer"] or {}).get("sentences", []) if x["kind"] == "fact"]
    checks["C1_cited_end_to_end_answer"] = {"pass": bool(facts) and all(x["ok"] and x["citations"] for x in facts)
                                            and bool(out["answer"]["cited_sources"]),
                                            "detail": {"fact_sentences": len(facts), "cf": out["answer"]["citation_faithfulness"],
                                                       "provider": out["answer"]["provider"], "nli": out["answer"]["nli_model"]}}
    oap = next((r for r in out["results"] if r["scheme"]["scheme_id"] == "DEMO-PB-OAP-01"), None)
    checks["C2_per_criterion_display"] = {"pass": bool(oap and oap["eligibility"]["trace"] and
                                                       all(t["outcome"] in "TFU" and t["clause_id"] for t in oap["eligibility"]["trace"])),
                                          "detail": {t["rule_id"]: t["outcome"] for t in (oap or {}).get("eligibility", {}).get("trace", [])}}
    tmp = Path(tempfile.mkdtemp(prefix="c3_"))
    certs = {c.variant: c for c in generate(tmp, 1, 5)}
    good = certs["correct"]
    ocr = process_file((tmp / good.file).read_bytes(), good.mime)
    f = extract_fields(ocr)["fields"]
    checks["C3_certificate_field_extraction"] = {"pass": f.get("annual_income", {}).get("value") == good.fields["annual_income"]
                                                 and f.get("certificate_number", {}).get("value") == good.fields["certificate_number"],
                                                 "detail": {k: v.get("value") for k, v in f.items()}}
    rules = repo.approved_rules("DEMO-PB-OAP-01")
    bad = certs["rule_violation"]
    ocr_b = process_file((tmp / bad.file).read_bytes(), bad.mime)
    fb = extract_fields(ocr_b)
    stated = {"annual_income": {"value": 150000, "confidence": 1.0, "source": "stated"}}
    a = assess(fields=fb["fields"], doc_type=fb["doc_type"], rules=rules, stated=stated, ocr=ocr_b, mime=bad.mime)
    checks["C4_seeded_mismatch_detected"] = {"pass": a["signals"]["stated_vs_certified_mismatch"]["value"] == 1.0 and
                                             a["signals"]["rule_violation"]["value"] == 1.0 and a["route_to_review"],
                                             "detail": {"risk": a["risk"], "critical": a["critical_triggered"]}}
    from app.core.retrieval import retrieve

    hi = retrieve("पंजाब में वरिष्ठ नागरिकों के लिए वृद्धावस्था पेंशन")
    pa = retrieve("ਪੰਜਾਬ ਵਿੱਚ ਬਜ਼ੁਰਗਾਂ ਲਈ ਬੁਢਾਪਾ ਪੈਨਸ਼ਨ")
    checks["C5_comparable_hindi_punjabi_evidence"] = {
        "pass": bool(hi.candidates and pa.candidates and hi.candidates[0] == pa.candidates[0]),
        "detail": {"hi_top": hi.candidates[:3], "pa_top": pa.candidates[:3], "jaccard@5": M.jaccard_at_k(hi.candidates, pa.candidates, 5)}}
    checks["C6_risk_score_with_disclaimer"] = {"pass": 0.0 <= a["risk"] <= 1.0 and a["disclaimer"] == DISCLAIMER and
                                               all("contribution" in v for v in a["signals"].values()),
                                               "detail": {"risk": a["risk"], "disclaimer": a["disclaimer"][:60] + "…"}}
    entries = audit.query({"session_id": sess["session_id"]})
    chain = audit.verify_chain()
    checks["C7_retrievable_audit_entry"] = {"pass": len(entries) >= 4 and chain["valid"],
                                            "detail": {"entries_for_session": len(entries), "event_types": sorted({e["event_type"] for e in entries}),
                                                       "chain": chain}}
    return {"suite": "prototype_checks_C1_C7", "all_pass": all(c["pass"] for c in checks.values()), "checks": checks,
            "note": "Qualitative prototype checks (Sec. VII); they demonstrate function, not accuracy."}


SUITES = {"retrieval": eval_retrieval, "eligibility": eval_eligibility, "ranking": eval_ranking,
          "documents": eval_documents, "checks": prototype_checks}


def run_suite(name: str, user_id: str | None = None, **kw) -> dict:
    if name not in SUITES:
        raise ValueError(f"unknown suite {name}")
    res = SUITES[name](**kw)
    run = {"run_id": uuid.uuid4().hex, "suite": name, "ts": repo.now(), "by": user_id, "result": repo.jsonable(res),
           "config": {"encoder": get_encoder().name, "db": get_settings().db_mode}}
    get_db().eval_runs.insert_one(dict(run))
    audit.record("evaluation_run", action=name, user_id=user_id, metadata={"run_id": run["run_id"]})
    return run
