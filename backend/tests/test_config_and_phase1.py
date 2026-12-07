"""Phase 1 contract tests: config, schemas, DB models, and health route."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.config import (
    MODEL_TIERS,
    PRICING_TABLE,
    _cors_origins,
    _ollama_fallbacks,
    confidence_to_tier,
    estimate_cost,
    get_model_config,
)
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.models import Base, BenchmarkRun, InferenceTrace
from app.db.session import normalize_database_url
from app.schemas.trace import Budget, InferenceTraceRecord, NodeTiming


def test_model_tiers_and_pricing_are_configured() -> None:
    assert set(MODEL_TIERS) == {"small", "medium", "large", "verifier"}
    for tier, config in MODEL_TIERS.items():
        assert config.model
        assert config.input_cost_per_1k >= 0
        assert config.output_cost_per_1k >= 0
        assert tier in PRICING_TABLE


def test_estimate_cost_uses_input_output_pricing() -> None:
    config = get_model_config("medium")
    expected = round(
        (1000 / 1000) * config.input_cost_per_1k
        + (500 / 1000) * config.output_cost_per_1k,
        8,
    )
    assert estimate_cost("medium", 1000, 500) == expected
    assert estimate_cost("medium", -10, -10) == 0.0


def test_unknown_tier_raises() -> None:
    with pytest.raises(ValueError):
        get_model_config("nonexistent")


def test_database_url_normalizes_postgres_aliases_and_neon_ssl() -> None:
    url, connect_args = normalize_database_url(
        "postgresql://user:pass@ep-demo.neon.tech/neuroroute"
        "?sslmode=require&channel_binding=require"
    )
    assert url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in url
    assert "channel_binding" not in url
    assert connect_args == {"ssl": True}

    plain, plain_args = normalize_database_url(
        "postgres://user:pass@db.example.com:5432/neuroroute"
    )
    assert plain == "postgresql+asyncpg://user:pass@db.example.com:5432/neuroroute"
    assert plain_args == {}

    sqlite, sqlite_args = normalize_database_url(
        "sqlite+aiosqlite:///./neuroroute.db"
    )
    assert sqlite == "sqlite+aiosqlite:///./neuroroute.db"
    assert sqlite_args == {}


def test_frontend_url_drives_cors_origins(monkeypatch) -> None:
    monkeypatch.setenv("FRONTEND_URL", "https://neuroroute.vercel.app/")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert _cors_origins() == ["https://neuroroute.vercel.app"]

    monkeypatch.setenv(
        "FRONTEND_URL",
        "https://neuroroute.vercel.app, https://preview.vercel.app",
    )
    assert _cors_origins() == [
        "https://neuroroute.vercel.app",
        "https://preview.vercel.app",
    ]


def test_ollama_fallbacks_require_an_explicit_base_url(monkeypatch) -> None:
    monkeypatch.delenv("OLLAMA_API_BASE", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setenv("OLLAMA_FALLBACK_MODELS", "llama3.1:8b")
    assert _ollama_fallbacks() == []

    monkeypatch.setenv("OLLAMA_API_BASE", "http://localhost:11434")
    assert _ollama_fallbacks() == ["ollama/llama3.1:8b"]


def test_confidence_to_tier() -> None:
    assert confidence_to_tier(0.9) == "easy"
    assert confidence_to_tier(0.6) == "moderate"
    assert confidence_to_tier(0.2) == "high_risk"


def test_budget_defaults_and_validation() -> None:
    budget = Budget()
    assert budget.max_latency_ms == 15000
    assert budget.max_cost_usd == 0.05
    assert budget.min_confidence == 0.8

    with pytest.raises(ValueError):
        Budget(max_latency_ms=0)


def test_openrouter_candidates_keep_provider_prefix() -> None:
    for tier in ("small", "medium", "large", "verifier"):
        config = get_model_config(tier)
        for model in [config.model, *config.fallbacks]:
            if "mistral-small" in model:
                assert model.startswith("openrouter/"), model


def test_node_timing_defaults() -> None:
    timing = NodeTiming(node="estimator", status="ok", duration_ms=1.25)
    assert timing.prompt_tokens == 0
    assert timing.cost_usd == 0.0
    assert timing.metadata == {}
    assert timing.started_at.tzinfo is not None


def test_inference_trace_record_schema() -> None:
    record = InferenceTraceRecord(
        id="00000000-0000-0000-0000-000000000000",
        created_at=datetime.now(timezone.utc),
        prompt="hello",
        complexity_tier="easy",
        complexity_score=0.1,
        final_response="hi",
    )
    assert record.planned_pathway == []
    assert record.escalated is False


def test_database_tables_match_documented_columns() -> None:
    trace_columns = set(InferenceTrace.__table__.columns.keys())
    assert {
        "id",
        "created_at",
        "prompt",
        "complexity_tier",
        "complexity_score",
        "planned_pathway",
        "executed_pathway",
        "used_rag",
        "used_tools",
        "used_verifier",
        "escalated",
        "escalation_reason",
        "confidence_score",
        "total_latency_ms",
        "total_tokens",
        "estimated_cost_usd",
        "baseline_cost_usd",
        "baseline_latency_ms",
        "final_response",
    } <= trace_columns

    benchmark_columns = set(BenchmarkRun.__table__.columns.keys())
    assert {
        "id",
        "run_name",
        "created_at",
        "dataset_size",
        "fixed_avg_latency_ms",
        "adaptive_avg_latency_ms",
        "fixed_total_cost_usd",
        "adaptive_total_cost_usd",
        "accuracy_retention_pct",
        "summary_json",
    } <= benchmark_columns


async def test_sqlalchemy_metadata_can_create_all_tables() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


def test_health_route_is_registered() -> None:
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/health" in paths
    assert "/" in paths
