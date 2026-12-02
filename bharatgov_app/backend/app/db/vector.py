"""Clause vector index: L_k(q) = top-k_{c in C_Phi} sim(q, c)  (Eq. 4).

AtlasVectorIndex  -> MongoDB Atlas `$vectorSearch` (HNSW ANN, cosine) with
                     metadata pre-filter Phi in the same query.
DevExactVectorIndex -> exact brute-force cosine over the dev adapter. Labelled as
                     such; it is the *exact* reference that ANN recall is measured
                     against in evaluation (ann_recall metric).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from app.config import get_settings
from app.db.store import get_db

INDEX_DEFINITION_PATH = Path(__file__).with_name("atlas_indexes.json")
PROJECTION = {"_id": 0, "embedding": 0}


def build_filter(phi: dict[str, Any] | None) -> dict[str, Any]:
    """Translate Phi (state, level, category, status, language, scheme_ids) to a Mongo filter
    using only operators supported by Atlas vectorSearch pre-filtering ($eq, $in, $and)."""
    phi = phi or {}
    clauses: list[dict[str, Any]] = [{"status": {"$eq": phi.get("status", "active")}}]
    if phi.get("state"):
        clauses.append({"state": {"$in": [phi["state"], "ALL"]}})
    if phi.get("level"):
        clauses.append({"level": {"$eq": phi["level"]}})
    if phi.get("category"):
        clauses.append({"category": {"$eq": phi["category"]}})
    if phi.get("language"):
        clauses.append({"language": {"$in": list(phi["language"]) if isinstance(phi["language"], list) else [phi["language"]]}})
    if phi.get("scheme_ids"):
        clauses.append({"scheme_id": {"$in": list(phi["scheme_ids"])}})
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


class VectorIndex(Protocol):
    label: str
    def search(self, q: np.ndarray, k: int, phi: dict | None) -> list[tuple[dict, float]]: ...


class AtlasVectorIndex:
    label = "atlas-vector-search (HNSW, cosine)"

    def search(self, q: np.ndarray, k: int, phi: dict | None) -> list[tuple[dict, float]]:
        s = get_settings()
        pipeline = [
            {"$vectorSearch": {
                "index": s.atlas_vector_index, "path": "embedding", "queryVector": q.astype(float).tolist(),
                "numCandidates": max(k * s.atlas_num_candidates_factor, 100), "limit": k,
                "filter": build_filter(phi)}},
            {"$project": {**PROJECTION, "score": {"$meta": "vectorSearchScore"}}},
        ]
        out = []
        for d in get_db().clauses.aggregate(pipeline):
            # Atlas cosine score = (1 + cos) / 2  ->  recover cos for Eq. 3.
            cos = 2.0 * float(d.pop("score")) - 1.0
            out.append((d, cos))
        return out


class DevExactVectorIndex:
    label = "dev-exact-cosine (development adapter, not Atlas)"

    def search(self, q: np.ndarray, k: int, phi: dict | None) -> list[tuple[dict, float]]:
        docs = list(get_db().clauses.find(build_filter(phi), {"_id": 0}))
        docs = [d for d in docs if d.get("embedding")]
        if not docs:
            return []
        m = np.asarray([d["embedding"] for d in docs], dtype=np.float32)
        sims = m @ q.astype(np.float32)
        order = np.argsort(-sims)[:k]
        res = []
        for i in order:
            d = dict(docs[int(i)])
            d.pop("embedding", None)
            res.append((d, float(sims[int(i)])))
        return res


def get_vector_index() -> VectorIndex:
    return AtlasVectorIndex() if get_settings().db_mode == "atlas" else DevExactVectorIndex()


def atlas_index_definition(dim: int) -> dict:
    d = json.loads(INDEX_DEFINITION_PATH.read_text(encoding="utf-8"))
    for f in d["fields"]:
        if f["type"] == "vector":
            f["numDimensions"] = dim
    return d


def create_atlas_vector_index(dim: int) -> str:
    """Create the vectorSearch index on Atlas (idempotent)."""
    from pymongo.operations import SearchIndexModel

    s = get_settings()
    coll = get_db().clauses
    existing = {ix["name"] for ix in coll.list_search_indexes()}
    if s.atlas_vector_index in existing:
        return "exists"
    coll.create_search_index(SearchIndexModel(definition=atlas_index_definition(dim),
                                              name=s.atlas_vector_index, type="vectorSearch"))
    return "created"
