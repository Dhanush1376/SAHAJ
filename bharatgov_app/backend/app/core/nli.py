"""Entailment scorer NLI(c, a) in [0, 1] for citation checking (Eq. 6).

- TransformersNLI: multilingual NLI cross-encoder (default
  MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli); returns P(entailment).
- LexicalProxyNLI: share of the sentence's content tokens found in the clause.
  NOT an NLI model. Only used when explicitly configured (offline tests); its
  name is recorded in every citation log so results are never confused.
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Protocol

from app.config import get_settings
from app.core.normalise import normalise

log = logging.getLogger(__name__)


class NLIScorer(Protocol):
    name: str
    def entailment(self, premise: str, hypothesis: str) -> float: ...


class TransformersNLI:
    def __init__(self, model_name: str):
        from transformers import pipeline

        self.name = model_name
        self.pipe = pipeline("text-classification", model=model_name, top_k=None, truncation=True)
        labels = {v.lower(): k for k, v in self.pipe.model.config.id2label.items()}
        if "entailment" not in labels:
            raise RuntimeError(f"{model_name} has no entailment label")

    def entailment(self, premise: str, hypothesis: str) -> float:
        out = self.pipe({"text": premise, "text_pair": hypothesis})
        rows = out[0] if out and isinstance(out[0], list) else out
        for r in rows:
            if r["label"].lower() == "entailment":
                return float(r["score"])
        return 0.0


_TOKEN = re.compile(r"[\wऀ-ॿ਀-੿]+")
_STOP = {"the", "a", "an", "of", "to", "and", "or", "is", "are", "for", "in", "on", "be", "with", "by", "this",
         "that", "it", "as", "at", "from", "under", "scheme", "के", "की", "का", "है", "में", "और", "को", "से",
         "ਦੇ", "ਦੀ", "ਦਾ", "ਹੈ", "ਵਿੱਚ", "ਅਤੇ", "ਨੂੰ", "ਤੋਂ"}


class LexicalProxyNLI:
    name = "lexical-proxy (not NLI)"

    def entailment(self, premise: str, hypothesis: str) -> float:
        p = set(_TOKEN.findall(normalise(premise)))
        h = [t for t in _TOKEN.findall(normalise(hypothesis)) if t not in _STOP]
        return 0.0 if not h else sum(t in p for t in h) / len(h)


@lru_cache
def get_nli() -> NLIScorer:
    s = get_settings()
    if s.nli_backend == "lexical-proxy":
        log.warning("Citation checking uses LexicalProxyNLI (not an NLI model).")
        return LexicalProxyNLI()
    return TransformersNLI(s.nli_model)
