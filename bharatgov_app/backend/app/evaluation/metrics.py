"""Evaluation metrics of Sec. VII (Eqs. 20-25) plus agreement and calibration.
Pure functions; no results are hard-coded anywhere in this project."""
from __future__ import annotations

import math
import random
from typing import Callable, Hashable, Iterable, Sequence


def recall_at_k(ranked: Sequence[Hashable], relevant: Iterable[Hashable], k: int) -> float:
    rel = set(relevant)
    return len(set(ranked[:k]) & rel) / len(rel) if rel else 0.0


def reciprocal_rank(ranked: Sequence[Hashable], relevant: Iterable[Hashable]) -> float:
    rel = set(relevant)
    for i, x in enumerate(ranked, 1):
        if x in rel:
            return 1.0 / i
    return 0.0


def mrr(runs: Sequence[tuple[Sequence[Hashable], Iterable[Hashable]]]) -> float:
    return sum(reciprocal_rank(r, rel) for r, rel in runs) / len(runs) if runs else 0.0


def dcg(grades: Sequence[float], k: int) -> float:
    return sum((2 ** g - 1) / math.log2(i + 1) for i, g in enumerate(grades[:k], 1))


def ndcg_at_k(grades_in_rank_order: Sequence[float], k: int, all_grades: Sequence[float] | None = None) -> float:
    """Eq. 22. Ideal Z_K from `all_grades` (all judged items) if given, else from the list."""
    ideal = sorted(all_grades if all_grades is not None else grades_in_rank_order, reverse=True)
    z = dcg(ideal, k)
    return dcg(grades_in_rank_order, k) / z if z > 0 else 0.0


def jaccard_at_k(a: Sequence[Hashable], b: Sequence[Hashable], k: int) -> float:
    """Eq. 23: cross-language agreement for parallel queries."""
    sa, sb = set(a[:k]), set(b[:k])
    return len(sa & sb) / len(sa | sb) if (sa | sb) else 1.0


def levenshtein_ops(ref: str, hyp: str) -> int:
    prev = list(range(len(hyp) + 1))
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, hc in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1]


def cer(ref: str, hyp: str) -> float:
    """Eq. 24: (S + D + I) / N."""
    return levenshtein_ops(ref, hyp) / len(ref) if ref else float(len(hyp) > 0)


def precision_at_budget(risk_scores: Sequence[float], truly_inconsistent: Sequence[int], b: int) -> float:
    """Eq. 25: share of the b riskiest documents that are truly inconsistent/altered."""
    order = sorted(range(len(risk_scores)), key=lambda i: -risk_scores[i])[:b]
    return sum(truly_inconsistent[i] for i in order) / b if b else 0.0


def ann_recall(ann_ids: Sequence[Hashable], exact_ids: Sequence[Hashable], k: int) -> float:
    """Overlap of ANN top-k with exact top-k (HNSW approximation quality)."""
    return len(set(ann_ids[:k]) & set(exact_ids[:k])) / k if k else 0.0


def cohen_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float:
    assert len(a) == len(b) and a
    n = len(a)
    cats = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def agreement(pred: Sequence[Hashable], gold: Sequence[Hashable]) -> float:
    return sum(p == g for p, g in zip(pred, gold)) / len(gold) if gold else 0.0


def insufficient_recall(pred: Sequence[str], gold: Sequence[str]) -> float:
    """Key eligibility figure (Sec. VII protocol): share of gold-U criteria labelled U."""
    idx = [i for i, g in enumerate(gold) if g == "U"]
    return sum(pred[i] == "U" for i in idx) / len(idx) if idx else float("nan")


def expected_calibration_error(conf: Sequence[float], correct: Sequence[int], bins: int = 10) -> float:
    n = len(conf)
    if not n:
        return float("nan")
    ece = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, c in enumerate(conf) if (lo < c <= hi) or (b == 0 and c == 0)]
        if idx:
            ece += len(idx) / n * abs(sum(correct[i] for i in idx) / len(idx) - sum(conf[i] for i in idx) / len(idx))
    return ece


def bootstrap_ci(values: Sequence[float], stat: Callable[[Sequence[float]], float] = lambda v: sum(v) / len(v),
                 n: int = 1000, alpha: float = 0.05, seed: int = 0) -> tuple[float, float, float]:
    if not values:
        return (float("nan"),) * 3
    rng = random.Random(seed)
    boots = sorted(stat([rng.choice(values) for _ in values]) for _ in range(n))
    return stat(values), boots[int(alpha / 2 * n)], boots[int((1 - alpha / 2) * n) - 1]


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for pos, i in enumerate(order):
            r[i] = pos
        return r
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    if n < 2:
        return float("nan")
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb) if va and vb else float("nan")
