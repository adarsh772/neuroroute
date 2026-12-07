"""Embedding helpers shared by the kNN router and the semantic cache.

Sentence-transformers is used when it is installed.  When it is not (for
example in a slim CI image), a deterministic hashing embedder keeps every
feature working without downloading model weights.  Both paths produce
L2-normalized float vectors, so cosine similarity is a dot product.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
from typing import Any, Sequence

import numpy as np

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class HashingEmbedder:
    """Dependency-free deterministic text embedder.

    Words and character trigrams are hashed into a fixed-width vector.  It is
    not a semantic transformer, but it is stable, fast, and good enough for a
    small labelled kNN seed set and for near-duplicate prompt caching.
    """

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    def _bucket(self, token: str) -> int:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, "big") % self.dimensions

    def encode_one(self, text: str) -> list[float]:
        vector = np.zeros(self.dimensions, dtype=np.float32)
        words = _TOKEN_RE.findall((text or "").lower())
        tokens: list[str] = list(words)
        for word in words:
            padded = f"^{word}$"
            tokens.extend(
                padded[index : index + 3]
                for index in range(max(1, len(padded) - 2))
            )
        for token in tokens:
            index = self._bucket(token)
            # A stable sign avoids collisions always adding constructively.
            sign = 1.0 if self._bucket("sign:" + token) % 2 == 0 else -1.0
            vector[index] += sign
        norm = float(np.linalg.norm(vector))
        if norm > 0:
            vector /= norm
        return vector.tolist()

    def encode(
        self,
        texts: Sequence[str],
        *,
        normalize_embeddings: bool = True,
        **_: Any,
    ) -> list[list[float]]:
        return [self.encode_one(text) for text in texts]

    def get_sentence_embedding_dimension(self) -> int:
        return self.dimensions


class SentenceTransformerEmbedder:
    """Thin adapter that keeps the ``encode`` contract used elsewhere."""

    def __init__(self, model: Any) -> None:
        self._model = model

    def encode(
        self,
        texts: Sequence[str],
        *,
        normalize_embeddings: bool = True,
        **kwargs: Any,
    ) -> list[list[float]]:
        vectors = self._model.encode(
            list(texts),
            normalize_embeddings=normalize_embeddings,
            **kwargs,
        )
        result: list[list[float]] = []
        for vector in vectors:
            if hasattr(vector, "tolist"):
                result.append(vector.tolist())
            else:
                result.append(list(vector))
        return result

    def get_sentence_embedding_dimension(self) -> int:
        getter = getattr(self._model, "get_sentence_embedding_dimension", None)
        if callable(getter):
            try:
                return int(getter())
            except Exception:
                pass
        return 384


_EMBEDDER: Any | None = None
_EMBEDDER_LOCK = threading.Lock()
_EMBEDDER_SOURCE = "uninitialized"


def get_embedder(model_name: str = "all-MiniLM-L6-v2") -> Any:
    """Return the process-wide embedder, preferring sentence-transformers."""

    global _EMBEDDER, _EMBEDDER_SOURCE
    if _EMBEDDER is not None:
        return _EMBEDDER
    with _EMBEDDER_LOCK:
        if _EMBEDDER is not None:
            return _EMBEDDER
        try:  # optional heavy dependency
            from sentence_transformers import SentenceTransformer

            _EMBEDDER = SentenceTransformerEmbedder(
                SentenceTransformer(model_name)
            )
            _EMBEDDER_SOURCE = "sentence-transformers"
        except Exception as exc:  # pragma: no cover - depends on install
            logger.info(
                "sentence-transformers unavailable (%s); using hashing embedder",
                type(exc).__name__,
            )
            _EMBEDDER = HashingEmbedder()
            _EMBEDDER_SOURCE = "hashing"
        return _EMBEDDER


def set_embedder(embedder: Any | None) -> None:
    """Replace the process-wide embedder (tests / benchmarks)."""

    global _EMBEDDER, _EMBEDDER_SOURCE
    _EMBEDDER = embedder
    _EMBEDDER_SOURCE = "injected" if embedder is not None else "uninitialized"


def embedder_source() -> str:
    return _EMBEDDER_SOURCE


def embed_texts(texts: Sequence[str], model_name: str = "all-MiniLM-L6-v2"):
    embedder = get_embedder(model_name)
    vectors = embedder.encode(list(texts), normalize_embeddings=True)
    return np.asarray(vectors, dtype=np.float32)


def embed_text(text: str, model_name: str = "all-MiniLM-L6-v2") -> np.ndarray:
    return embed_texts([text], model_name)[0]


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    a = np.asarray(left, dtype=np.float32)
    b = np.asarray(right, dtype=np.float32)
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator <= 1e-12:
        return 0.0
    return float(np.dot(a, b) / denominator)


def round_vector(vector: Sequence[float], digits: int = 6) -> list[float]:
    return [round(float(value), digits) for value in vector]


def vector_norm(vector: Sequence[float]) -> float:
    return math.sqrt(sum(float(value) ** 2 for value in vector))


__all__ = [
    "HashingEmbedder",
    "SentenceTransformerEmbedder",
    "cosine_similarity",
    "embed_text",
    "embed_texts",
    "embedder_source",
    "get_embedder",
    "round_vector",
    "set_embedder",
]
