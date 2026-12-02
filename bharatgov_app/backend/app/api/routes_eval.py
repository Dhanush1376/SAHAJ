"""Evaluation framework endpoints (admin only)."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.db.store import get_db
from app.evaluation.datasets import D1_SEED, PROVENANCE_D1_SEED
from app.evaluation.runner import run_suite
from app.security.auth import CurrentUser, require_roles

router = APIRouter(prefix="/api/admin/evaluation")
admin = require_roles("admin")


class RunIn(BaseModel):
    suite: Literal["retrieval", "eligibility", "ranking", "documents", "checks"]
    params: dict[str, Any] = Field(default_factory=dict)


@router.post("/run")
def run(body: RunIn, user: CurrentUser = Depends(admin)):
    allowed = {"retrieval": {"k", "depth"}, "eligibility": {"n", "seed"}, "ranking": {"k", "allow_synthetic"},
               "documents": {"n_per_variant", "seed"}, "checks": set()}[body.suite]
    bad = set(body.params) - allowed
    if bad:
        raise HTTPException(422, f"Unknown params {sorted(bad)}")
    return run_suite(body.suite, user.user_id, **body.params)


@router.get("/runs")
def runs(_: CurrentUser = Depends(admin)):
    return list(get_db().eval_runs.find({}, {"_id": 0}).sort("ts", -1).limit(50))


@router.get("/datasets")
def datasets(_: CurrentUser = Depends(admin)):
    db = get_db()
    return {"D1": {"provenance": PROVENANCE_D1_SEED, "topics": len(D1_SEED), "queries": sum(len(x["queries"]) for x in D1_SEED),
                   "forms": ["en", "hi", "pa", "romanised", "code_mixed"], "items": D1_SEED},
            "D2": {"provenance": "synthetic profiles generated on demand; gold from independent oracle", "generator": "evaluation/datasets.d2_profiles"},
            "D3": {"scenarios": db.ranking_scenarios.count_documents({}), "expert_labels": db.expert_labels.count_documents({"label_source": "expert"})},
            "D4": {"provenance": "synthetic certificates generated on demand (evaluation/synth_docs.py)",
                   "variants": ["correct", "rule_violation", "expired", "bad_identifier", "missing_field", "tampered_font", "poor_scan", "tampered_image"]},
            "usability": {"status": "framework only", "note": "A user study requires ethics approval and has not been conducted."}}
