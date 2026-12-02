"""Algorithm 1 - Multilingual Scheme Retrieval.

Input : query x, metadata filter Phi, depth k, per-scheme cap m, token budget B
Output: evidence set E and candidate schemes C(q)

Evidence selection approximates the knapsack of Eq. 5 greedily by similarity.
Duplicate definition (paper leaves it open; documented choice): two clauses are
duplicates if their normalised text is identical OR they belong to the same
`parallel_group` (translations of one source clause). One copy per group is kept:
the copy in the answer language if it is among the k hits (so the citizen reads and
the citation points to text in their language), otherwise the highest-similarity copy.
Groups are ordered by their best similarity; each kept clause reports its own cosine.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.config import get_settings
from app.core.embeddings import get_encoder
from app.core.normalise import ScriptInfo, approx_tokens, prepare_query
from app.db.vector import VectorIndex, get_vector_index


@dataclass
class EvidenceItem:
    clause_id: str
    scheme_id: str
    text: str
    language: str
    kind: str
    source_title: str
    source_url: str
    source_section: str | None
    source_version: int
    verified_at: str | None
    similarity: float
    tokens: int

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RetrievalResult:
    query: str
    normalised_query: str
    script: str
    language: str
    romanised: bool
    evidence: list[EvidenceItem]
    candidates: list[str]
    max_sim: dict[str, float]
    raw_hits: int
    params: dict = field(default_factory=dict)
    index_label: str = ""
    encoder: str = ""


def _prefer_language(hits: list[tuple[dict, float]], lang: str) -> list[tuple[dict, float, float]]:
    """Return (doc, own_sim, order_key) with one representative per parallel group."""
    best: dict[str, float] = {}
    rep: dict[str, tuple[dict, float]] = {}
    for doc, sim in hits:
        g = doc.get("parallel_group")
        if not g:
            continue
        best[g] = max(best.get(g, -2.0), sim)
        cur = rep.get(g)
        if cur is None or (doc.get("language") == lang and cur[0].get("language") != lang) or                 (doc.get("language") == cur[0].get("language") and sim > cur[1]):
            rep[g] = (doc, sim)
    out = [(d, s_, s_) for d, s_ in hits if not d.get("parallel_group")]
    out += [(d, s_, best[g]) for g, (d, s_) in rep.items()]
    return sorted(out, key=lambda t: -t[2])


def select_evidence(hits: list[tuple[dict, float]], m: int, budget: int, min_sim: float = 0.0,
                    prefer_language: str | None = None) -> tuple[list[EvidenceItem], list[str]]:
    """Lines 5-12 of Algorithm 1 (pure function, unit-tested)."""
    ordered = _prefer_language(hits, prefer_language) if prefer_language else [(d, s_, s_) for d, s_ in sorted(hits, key=lambda h: -h[1])]
    evidence: list[EvidenceItem] = []
    used_tokens = 0
    per_scheme: dict[str, int] = {}
    seen_text: set[str] = set()
    seen_group: set[str] = set()
    for doc, sim, key in ordered:
        if key < min_sim:
            break
        sid = doc["scheme_id"]
        key_text = doc.get("normalized_text") or doc["text"]
        group = doc.get("parallel_group")
        if key_text in seen_text or (group and group in seen_group) or per_scheme.get(sid, 0) >= m:
            continue
        size = doc.get("token_count") or approx_tokens(doc["text"])
        if used_tokens + size > budget:
            break
        evidence.append(EvidenceItem(
            clause_id=doc["clause_id"], scheme_id=sid, text=doc["text"], language=doc.get("language", "en"),
            kind=doc.get("kind", "general"), source_title=doc.get("source_title", ""),
            source_url=doc.get("source_url", ""), source_section=doc.get("source_section"),
            source_version=int(doc.get("source_version", 1)),
            verified_at=str(doc["verified_at"]) if doc.get("verified_at") else None,
            similarity=round(float(sim), 6), tokens=size))
        used_tokens += size
        per_scheme[sid] = per_scheme.get(sid, 0) + 1
        seen_text.add(key_text)
        if group:
            seen_group.add(group)
    candidates = list(dict.fromkeys(e.scheme_id for e in evidence))
    return evidence, candidates


def retrieve(x: str, phi: dict | None = None, k: int | None = None, m: int | None = None,
             budget: int | None = None, index: VectorIndex | None = None, answer_language: str | None = None) -> RetrievalResult:
    s = get_settings()
    k = k or s.retrieval_k
    m = m or s.retrieval_per_scheme_cap_m
    budget = budget or s.retrieval_token_budget_B
    x_norm, info = prepare_query(x)                          # lines 1-2: sigma, N_sigma
    enc = get_encoder()
    q = enc.encode_queries([x_norm])[0]                       # line 3: q = g(x~)/||g(x~)||
    index = index or get_vector_index()
    hits = index.search(q, k, phi)                            # line 4: VectorSearch(q, Phi, k)
    evidence, candidates = select_evidence(hits, m, budget, s.retrieval_min_similarity,
                                           prefer_language=answer_language or info.language.value)
    max_sim: dict[str, float] = {}                             # x_sim: best clause of s in E
    for e in evidence:
        max_sim[e.scheme_id] = max(max_sim.get(e.scheme_id, -1.0), e.similarity)
    return RetrievalResult(
        query=x, normalised_query=x_norm, script=info.script.value, language=info.language.value,
        romanised=info.romanised, evidence=evidence, candidates=candidates, max_sim=max_sim,
        raw_hits=len(hits), params={"k": k, "m": m, "B": budget, "phi": phi or {}},
        index_label=index.label, encoder=enc.name)


def query_vector(x: str) -> tuple[np.ndarray, ScriptInfo, str]:
    x_norm, info = prepare_query(x)
    return get_encoder().encode_queries([x_norm])[0], info, x_norm
