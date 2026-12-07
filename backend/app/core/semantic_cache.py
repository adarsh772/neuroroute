"""Semantic response cache for near-duplicate prompts.

A hit requires a cosine similarity strictly above the configured threshold
(default 0.95), so only genuinely near-identical requests are served from
cache.  High-risk requests are never cached: safety-critical answers must be
re-derived, verified, and observed with fresh telemetry.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from app.config import retrieval
from app.core.embeddings import cosine_similarity, embed_text


@dataclass
class _Entry:
    prompt: str
    vector: list[float]
    payload: dict[str, Any] = field(default_factory=dict)


class SemanticCache:
    """Bounded in-memory semantic cache with an LRU-ish eviction policy."""

    def __init__(
        self,
        *,
        threshold: float | None = None,
        max_entries: int | None = None,
        embedding_model: str = "all-MiniLM-L6-v2",
    ) -> None:
        self.threshold = (
            retrieval.semantic_cache_threshold
            if threshold is None
            else threshold
        )
        self.max_entries = max_entries or retrieval.semantic_cache_max_entries
        self.embedding_model = embedding_model
        self._entries: list[_Entry] = []
        self._lock = threading.Lock()

    def lookup(
        self,
        prompt: str,
        *,
        complexity_tier: str | None = None,
    ) -> dict[str, Any] | None:
        if not prompt.strip() or complexity_tier == "high_risk":
            return None
        query = embed_text(prompt, self.embedding_model)
        best: dict[str, Any] | None = None
        best_score = 0.0
        with self._lock:
            for entry in self._entries:
                score = cosine_similarity(query, entry.vector)
                if score > best_score:
                    best_score = score
                    if score > self.threshold:
                        best = dict(entry.payload)
        if best is not None:
            best["cache_similarity"] = round(best_score, 4)
        return best

    def store(
        self,
        prompt: str,
        payload: Mapping[str, Any],
        *,
        complexity_tier: str | None = None,
    ) -> None:
        if not prompt.strip() or complexity_tier == "high_risk":
            return
        vector = embed_text(prompt, self.embedding_model)
        entry = _Entry(prompt=prompt, vector=list(vector), payload=dict(payload))
        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self.max_entries:
                self._entries = self._entries[-self.max_entries :]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


_CACHE: SemanticCache | None = None
_CACHE_LOCK = threading.Lock()


def get_semantic_cache() -> SemanticCache:
    global _CACHE
    if _CACHE is None:
        with _CACHE_LOCK:
            if _CACHE is None:
                _CACHE = SemanticCache()
    return _CACHE


def set_semantic_cache(cache: SemanticCache | None) -> None:
    global _CACHE
    _CACHE = cache


def reset_semantic_cache() -> None:
    global _CACHE
    _CACHE = None


__all__ = [
    "SemanticCache",
    "get_semantic_cache",
    "reset_semantic_cache",
    "set_semantic_cache",
]
