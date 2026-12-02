"""Shared multilingual encoder g (Eq. 2): q = g(x~) / ||g(x~)||.

Clauses and queries MUST use the same encoder. The model name is stored on every
clause (`embedding_model`) so a mismatch is detected and re-indexing is forced.

Backends
- SentenceTransformerEncoder: any sentence-transformers model. Default
  intfloat/multilingual-e5-small (covers Hindi and Punjabi). Candidates from the
  paper (LaBSE, paraphrase-multilingual, MuRIL) are selected via BG_ENCODER_MODEL;
  the paper leaves the final choice to the D1 evaluation.
- HashingDevEncoder: character n-gram hashing. *Not* a semantic model. Used only
  when explicitly configured (tests / offline dev). Never a silent fallback.
"""
from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from typing import Protocol, Sequence

import numpy as np

from app.config import get_settings

log = logging.getLogger(__name__)


class Encoder(Protocol):
    name: str
    dim: int
    is_semantic: bool

    def encode_queries(self, texts: Sequence[str]) -> np.ndarray: ...
    def encode_passages(self, texts: Sequence[str]) -> np.ndarray: ...


def _unit(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (m / n).astype(np.float32)


class SentenceTransformerEncoder:
    is_semantic = True

    def __init__(self, model_name: str, query_prefix: str = "", passage_prefix: str = ""):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)
        self.name = model_name
        self.dim = int(self.model.get_sentence_embedding_dimension())
        self.qp, self.pp = query_prefix, passage_prefix

    def _enc(self, texts: Sequence[str]) -> np.ndarray:
        v = self.model.encode(list(texts), batch_size=32, convert_to_numpy=True, normalize_embeddings=True)
        return _unit(np.asarray(v))

    def encode_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._enc([self.qp + t for t in texts])

    def encode_passages(self, texts: Sequence[str]) -> np.ndarray:
        return self._enc([self.pp + t for t in texts])


class HashingDevEncoder:
    """Deterministic char 2-4-gram hashing into `dim` buckets. Development only."""
    is_semantic = False

    def __init__(self, dim: int = 384):
        self.dim = dim
        self.name = f"hashing-dev-{dim}"

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        for word in text.split():
            w = f" {word} "
            for n in (2, 3, 4):
                for i in range(len(w) - n + 1):
                    h = int.from_bytes(hashlib.blake2b(w[i:i + n].encode(), digest_size=8).digest(), "little")
                    v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return v

    def encode_queries(self, texts: Sequence[str]) -> np.ndarray:
        return _unit(np.stack([self._vec(t) for t in texts])) if texts else np.zeros((0, self.dim), np.float32)

    encode_passages = encode_queries


@lru_cache
def get_encoder() -> Encoder:
    s = get_settings()
    if s.encoder_backend == "hashing-dev":
        log.warning("Using HashingDevEncoder: NOT a semantic multilingual model (development only).")
        return HashingDevEncoder()
    # Fail loudly rather than silently degrade to a non-semantic encoder.
    return SentenceTransformerEncoder(s.encoder_model, s.encoder_query_prefix, s.encoder_passage_prefix)
