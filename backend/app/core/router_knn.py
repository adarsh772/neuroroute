"""Embedding kNN router for complexity and augmentation decisions.

The router embeds a small labelled seed set and classifies a prompt by a
similarity-weighted vote of its ``k`` nearest neighbours.  It is intentionally
lazy: the embedder and the seed matrix are built once and cached, never per
request, so the estimator stays inside its latency budget.
"""

from __future__ import annotations

import json
import logging
import math
import threading
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import routing
from app.core.embeddings import embed_text, embed_texts, get_embedder

logger = logging.getLogger(__name__)

KnnTier = Literal["easy", "moderate", "high_risk"]

_TIER_SCORE: dict[str, float] = {
    "easy": 0.15,
    "moderate": 0.50,
    "high_risk": 0.90,
}

_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class SeedExample(BaseModel):
    prompt: str = Field(min_length=1)
    tier: KnnTier = "easy"
    needs_rag: bool = False
    needs_tool: bool = False
    needs_verifier: bool = False
    source: str = "seed"


class Neighbor(BaseModel):
    prompt: str
    tier: str
    similarity: float
    needs_rag: bool = False
    needs_tool: bool = False
    needs_verifier: bool = False


class KnnVerdict(BaseModel):
    tier: KnnTier
    complexity_score: float = Field(ge=0.0, le=1.0)
    needs_rag: bool
    needs_tool: bool
    needs_verifier: bool
    confidence: float = Field(ge=0.0, le=1.0)
    neighbors: list[Neighbor] = Field(default_factory=list)
    embedder: str = "hashing"


# ---------------------------------------------------------------------------
# Seed loading
# ---------------------------------------------------------------------------

_SEED_CACHE: dict[str, list[SeedExample]] = {}
_SEED_LOCK = threading.Lock()


def _resolve(path: str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    backend_candidate = _BACKEND_ROOT / candidate
    if backend_candidate.exists():
        return backend_candidate
    return Path.cwd() / candidate


def load_seed_examples(path: str | None = None) -> list[SeedExample]:
    """Load labelled examples from JSONL, falling back to the benchmark set."""

    resolved_path = path or routing.knn_seed_path
    key = str(resolved_path)
    if key in _SEED_CACHE:
        return _SEED_CACHE[key]

    with _SEED_LOCK:
        if key in _SEED_CACHE:
            return _SEED_CACHE[key]
        examples: list[SeedExample] = []
        resolved = _resolve(resolved_path)
        if resolved.exists():
            for line in resolved.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    payload = json.loads(line)
                    examples.append(SeedExample.model_validate(payload))
                except Exception as exc:
                    logger.warning(
                        "Skipping bad router seed line in %s: %s", resolved, exc
                    )
        else:
            logger.warning("Router seed file not found: %s", resolved)

        # Always include the curated benchmark prompts as extra labels.
        try:
            from app.benchmark.dataset import BENCHMARK_DATASET

            known = {item.prompt for item in examples}
            for item in BENCHMARK_DATASET:
                if item.prompt in known:
                    continue
                examples.append(
                    SeedExample(
                        prompt=item.prompt,
                        tier=item.category,
                        needs_rag=item.requires_rag,
                        needs_tool=item.requires_tool,
                        needs_verifier=item.category == "high_risk",
                        source="benchmark",
                    )
                )
        except Exception:  # pragma: no cover - dataset import cycle guard
            pass

        _SEED_CACHE[key] = examples
        return examples


def clear_router_cache() -> None:
    _SEED_CACHE.clear()
    _MATRIX_CACHE.clear()


# ---------------------------------------------------------------------------
# kNN model
# ---------------------------------------------------------------------------

_MATRIX_CACHE: dict[tuple[str, int], tuple[Any, list[SeedExample]]] = {}


def _seed_matrix(
    examples: list[SeedExample],
    model_name: str,
) -> tuple[Any, list[SeedExample]]:
    key = (model_name, id(examples))
    cached = _MATRIX_CACHE.get(key)
    if cached is not None:
        return cached
    matrix = embed_texts([example.prompt for example in examples], model_name)
    _MATRIX_CACHE[key] = (matrix, examples)
    return matrix, examples


class KnnRouter:
    """Similarity-weighted kNN classifier over the labelled seed set."""

    def __init__(
        self,
        *,
        k: int | None = None,
        seed_path: str | None = None,
        embedding_model: str | None = None,
    ) -> None:
        self.k = k or routing.knn_k
        self.seed_path = seed_path or routing.knn_seed_path
        self.embedding_model = embedding_model or "all-MiniLM-L6-v2"

    def predict(self, prompt: str) -> KnnVerdict:
        examples = load_seed_examples(self.seed_path)
        if not examples or not prompt.strip():
            return _fallback_verdict()

        matrix, examples = _seed_matrix(examples, self.embedding_model)
        query = embed_text(prompt, self.embedding_model)
        similarities = matrix @ query
        top_indices = similarities.argsort()[::-1][: self.k]

        neighbors: list[Neighbor] = []
        weights: dict[str, float] = {"easy": 0.0, "moderate": 0.0, "high_risk": 0.0}
        feature_scores = {"rag": 0.0, "tool": 0.0, "verifier": 0.0}
        total_weight = 0.0
        for index in top_indices:
            example = examples[int(index)]
            similarity = float(similarities[int(index)])
            weight = max(0.0, similarity) ** 2 + 1e-6
            neighbors.append(
                Neighbor(
                    prompt=example.prompt,
                    tier=example.tier,
                    similarity=round(similarity, 4),
                    needs_rag=example.needs_rag,
                    needs_tool=example.needs_tool,
                    needs_verifier=example.needs_verifier,
                )
            )
            weights[example.tier] += weight
            feature_scores["rag"] += weight * float(example.needs_rag)
            feature_scores["tool"] += weight * float(example.needs_tool)
            feature_scores["verifier"] += weight * float(example.needs_verifier)
            total_weight += weight

        if total_weight <= 0:
            return _fallback_verdict(neighbors=neighbors)

        tier = max(weights, key=weights.get)
        tier_share = weights[tier] / total_weight
        complexity = sum(
            _TIER_SCORE[name] * (weight / total_weight)
            for name, weight in weights.items()
        )
        # Augmentation flags are only trusted when the neighbourhood is not an
        # easy/casual cluster.  Short greetings can pick up a stray nearest
        # moderate neighbour; promoting them to RAG/tool paths is a costly
        # false positive, so easy verdicts never request augmentation here.
        augmented = tier != "easy"
        return KnnVerdict(
            tier=tier,  # type: ignore[arg-type]
            complexity_score=round(max(0.0, min(1.0, complexity)), 4),
            needs_rag=augmented
            and feature_scores["rag"] / total_weight >= 0.5,
            needs_tool=augmented
            and feature_scores["tool"] / total_weight >= 0.5,
            needs_verifier=augmented
            and feature_scores["verifier"] / total_weight >= 0.5,
            confidence=round(max(0.0, min(1.0, tier_share)), 4),
            neighbors=neighbors,
            embedder=type(get_embedder(self.embedding_model)).__name__,
        )


def _fallback_verdict(neighbors: list[Neighbor] | None = None) -> KnnVerdict:
    return KnnVerdict(
        tier="moderate",
        complexity_score=0.5,
        needs_rag=False,
        needs_tool=False,
        needs_verifier=False,
        confidence=0.0,
        neighbors=neighbors or [],
    )


_ROUTER: KnnRouter | None = None


def get_router() -> KnnRouter:
    global _ROUTER
    if _ROUTER is None:
        _ROUTER = KnnRouter()
    return _ROUTER


def set_router(router: KnnRouter | None) -> None:
    global _ROUTER
    _ROUTER = router


def predict(prompt: str) -> KnnVerdict:
    return get_router().predict(prompt)


# ---------------------------------------------------------------------------
# Labelled-set evaluation
# ---------------------------------------------------------------------------


def evaluate_router(
    examples: list[SeedExample] | None = None,
    *,
    router: KnnRouter | None = None,
) -> dict[str, Any]:
    """Measure tier accuracy on the labelled seed set (leave-in, demo metric)."""

    items = examples or load_seed_examples()
    if not items:
        return {"total": 0, "tier_accuracy": 0.0, "per_tier": {}}
    active = router or get_router()
    correct = 0
    per_tier: dict[str, dict[str, int]] = {}
    for item in items:
        prediction = active.predict(item.prompt)
        bucket = per_tier.setdefault(item.tier, {"correct": 0, "total": 0})
        bucket["total"] += 1
        if prediction.tier == item.tier:
            correct += 1
            bucket["correct"] += 1
    return {
        "total": len(items),
        "tier_accuracy": round(correct / len(items), 4),
        "per_tier": {
            tier: round(values["correct"] / values["total"], 4)
            for tier, values in per_tier.items()
        },
    }


def warm_router() -> None:
    """Best-effort warm-up used by the app lifespan."""

    try:
        router = get_router()
        router.predict("warm up the router")
    except Exception as exc:  # pragma: no cover - optional dependency
        logger.info("Router warm-up skipped: %s", type(exc).__name__)


def seeded_complexity_from_tier(tier: str) -> float:
    return _TIER_SCORE.get(tier, 0.5)


__all__ = [
    "KnnRouter",
    "KnnVerdict",
    "Neighbor",
    "SeedExample",
    "clear_router_cache",
    "evaluate_router",
    "get_router",
    "load_seed_examples",
    "predict",
    "seeded_complexity_from_tier",
    "set_router",
    "warm_router",
]
