"""Command-line evaluation runner.

    python -m scripts.run_eval --suite checks
    python -m scripts.run_eval --suite eligibility --n 200
    python -m scripts.run_eval --suite retrieval --k 5
    python -m scripts.run_eval --ablation [--allow-synthetic]

--ablation trains two LambdaMART models on the same labelled scenarios and splits:
the full Table II feature set, and one with the eligibility features (x_T, x_F, x_U,
x_miss) held constant (i.e. removed). Neither model is activated. With synthetic
heuristic labels the comparison is circular (the heuristic uses eligibility status)
and is reported as a pipeline check only — not a research result.
"""
import argparse
import json
import sys

ELIG_FEATURES = ("x_T", "x_F", "x_U", "x_miss")


def ablation(allow_synthetic: bool) -> dict:
    from app.core.ranking import train
    from app.services.ranking_service import training_rows

    rows = training_rows(allow_synthetic)
    if not rows:
        return {"status": "not_run", "reason": "no labelled scenarios (generate scenarios and add expert grades, or pass --allow-synthetic)"}
    stripped = [{**r, "features": {**r["features"], **{f: 0.0 for f in ELIG_FEATURES}}} for r in rows]
    full = train(rows, activate=False, tag="ablation:full")
    abl = train(stripped, activate=False, tag="ablation:no_eligibility_features")
    synthetic = full["synthetic_labels"]
    return {"label_sources": full["label_sources"], "synthetic_labels": synthetic,
            "note": ("SYNTHETIC heuristic labels depend on eligibility status, so this comparison is circular; "
                     "pipeline check only.") if synthetic else "expert labels",
            "ndcg@5_full": full["ndcg@5"], "ndcg@5_without_eligibility_features": abl["ndcg@5"],
            "models": [full["model_id"], abl["model_id"]]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", choices=["retrieval", "eligibility", "ranking", "documents", "checks"])
    ap.add_argument("--ablation", action="store_true")
    ap.add_argument("--allow-synthetic", action="store_true")
    ap.add_argument("--k", type=int)
    ap.add_argument("--n", type=int)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--n-per-variant", type=int)
    a = ap.parse_args()
    if not a.suite and not a.ablation:
        ap.error("give --suite or --ablation")

    from app.main import startup
    startup()  # same initialisation as the server (DB/adapters, seed in non-production, indexes)
    if a.ablation:
        out = ablation(a.allow_synthetic)
    else:
        from app.evaluation.runner import run_suite
        kw = {"retrieval": {"k": a.k}, "eligibility": {"n": a.n, "seed": a.seed}, "ranking": {"k": a.k, "allow_synthetic": a.allow_synthetic},
              "documents": {"n_per_variant": a.n_per_variant, "seed": a.seed}, "checks": {}}[a.suite]
        out = run_suite(a.suite, None, **{k: v for k, v in kw.items() if v is not None})
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False, default=str)
    print()


if __name__ == "__main__":
    main()
