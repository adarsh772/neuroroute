"""Semantic cache behaviour: near-duplicates, eviction, and safety exclusions."""

from __future__ import annotations

import numpy as np
import pytest

import app.core.semantic_cache as semantic_cache_module
from app.core.embeddings import HashingEmbedder
from app.core.semantic_cache import SemanticCache


@pytest.fixture(autouse=True)
def _deterministic_embeddings(monkeypatch):
    embedder = HashingEmbedder()

    def fake_embed_text(text: str, model_name: str = "ignored"):
        return np.asarray(embedder.encode_one(text), dtype=np.float32)

    monkeypatch.setattr(semantic_cache_module, "embed_text", fake_embed_text)


def test_near_duplicate_prompt_hits_cache() -> None:
    cache = SemanticCache(threshold=0.95)
    cache.store("What is the capital of France?", {"answer": "Paris"})

    hit = cache.lookup("what is the capital of france")
    assert hit is not None
    assert hit["answer"] == "Paris"
    assert hit["cache_similarity"] > 0.95


def test_unrelated_prompt_misses_cache() -> None:
    cache = SemanticCache(threshold=0.95)
    cache.store("What is the capital of France?", {"answer": "Paris"})
    assert cache.lookup("Explain quantum entanglement in detail") is None


def test_high_risk_requests_are_never_cached() -> None:
    cache = SemanticCache(threshold=0.0)
    cache.store("chest pain", {"answer": "call emergency"}, complexity_tier="high_risk")
    assert len(cache) == 0
    cache.store("chest pain", {"answer": "call emergency"})
    assert cache.lookup("chest pain", complexity_tier="high_risk") is None


def test_empty_prompts_are_ignored() -> None:
    cache = SemanticCache(threshold=0.0)
    cache.store("   ", {"answer": "x"})
    assert len(cache) == 0
    assert cache.lookup("") is None


def test_cache_evicts_oldest_beyond_max_entries() -> None:
    cache = SemanticCache(threshold=0.99, max_entries=2)
    cache.store("first prompt", {"answer": "1"})
    cache.store("second prompt", {"answer": "2"})
    cache.store("third prompt", {"answer": "3"})
    assert len(cache) == 2
    assert cache.lookup("first prompt") is None
    assert cache.lookup("third prompt")["answer"] == "3"


def test_reset_clears_process_cache() -> None:
    cache = semantic_cache_module.get_semantic_cache()
    cache.store("hello world", {"answer": "hi"})
    assert semantic_cache_module.get_semantic_cache() is cache
    semantic_cache_module.reset_semantic_cache()
    assert len(semantic_cache_module.get_semantic_cache()) == 0
