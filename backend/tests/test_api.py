"""Integration tests for the Phase 4 FastAPI surface."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

import app.api.health as health_module
import app.services.inference as inference_service
from app.config import MODEL_TIERS, api as api_config
from app.core.metrics import BaselineMetrics
from app.db import repository
from app.db.models import Base
from app.db.session import get_session
from app.main import app


def _state(prompt: str, **overrides):
    state = {
        "prompt": prompt,
        "final_response": "Adaptive answer.",
        "complexity_tier": "easy",
        "complexity_score": 0.2,
        "planned_pathway": ["estimator", "small_llm", "confidence", "finalize"],
        "executed_pathway": ["estimator", "small_llm", "confidence", "finalize"],
        "used_rag": False,
        "used_tools": False,
        "used_verifier": True,
        "escalated": False,
        "escalation_count": 0,
        "escalation_reason": None,
        "escalation_history": [],
        "confidence_score": 0.9,
        "confidence_passed": True,
        "confidence_breakdown": {"score": 0.9, "reasons": []},
        "verification": {"verdict": "pass"},
        "degraded": False,
        "degradation_reasons": [],
        "response_tier": "small",
        "total_latency_ms": 12.5,
        "total_tokens": 20,
        "estimated_cost_usd": 0.0002,
        "baseline_cost_usd": 0.0,
        "baseline_latency_ms": 0.0,
        "node_timings": [
            {
                "node": "finalize",
                "status": "ok",
                "duration_ms": 1.5,
                "metadata": {"phase": 4},
            }
        ],
    }
    state.update(overrides)
    return state


@pytest_asyncio.fixture
async def api_client(tmp_path: Path):
    db_path = tmp_path / "api-test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_path.as_posix()}",
        future=True,
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    limiter = app.state.rate_limiter
    original_enabled = limiter.enabled
    original_limit = limiter.limit
    limiter.enabled = False
    limiter.reset()

    slowapi_limiter = app.state.inference_limiter
    original_slowapi_enabled = slowapi_limiter.enabled
    slowapi_limiter.enabled = False
    slowapi_limiter.reset()

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client, factory

    app.dependency_overrides.clear()
    limiter.enabled = original_enabled
    limiter.limit = original_limit
    limiter.reset()
    slowapi_limiter.enabled = original_slowapi_enabled
    slowapi_limiter.reset()
    await engine.dispose()


@pytest.mark.asyncio
async def test_infer_persists_full_trace(api_client, monkeypatch) -> None:
    client, factory = api_client

    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)

    response = await client.post(
        "/api/v1/infer",
        json={"prompt": "hello"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["trace_id"] == payload["request_id"]
    assert payload["final_response"] == "Adaptive answer."
    assert payload["baseline_source"] == "projected"
    assert payload["baseline_cost_usd"] > 0
    assert payload["node_timings"][0]["metadata"] == {"phase": 4}
    assert "x-request-id" in response.headers

    async with factory() as session:
        rows, total = await repository.list_traces(
            session, limit=10, offset=0
        )
    assert total == 1
    assert str(rows[0].id) == payload["trace_id"]
    assert rows[0].node_timings[0]["node"] == "finalize"


@pytest.mark.asyncio
async def test_route_alias_and_compare_projected(api_client, monkeypatch) -> None:
    client, _ = api_client

    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)

    alias = await client.post(
        "/api/v1/route",
        json={"prompt": "hello"},
    )
    assert alias.status_code == 200
    assert alias.json()["final_response"] == "Adaptive answer."

    compare = await client.post(
        "/api/v1/compare",
        json={"prompt": "hello", "baseline_mode": "projected"},
    )
    assert compare.status_code == 200
    payload = compare.json()
    assert payload["fixed"]["mode"] == "projected"
    assert payload["fixed"]["cost_usd"] > 0
    assert payload["adaptive"]["baseline_source"] == "projected"
    assert "cost_savings_usd" in payload["savings"]


@pytest.mark.asyncio
async def test_compare_measured_is_opt_in(api_client, monkeypatch) -> None:
    client, _ = api_client
    calls: list[str] = []

    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    async def fake_measured(prompt, **kwargs):
        calls.append(prompt)
        return BaselineMetrics(
            mode="measured",
            model="fake-large",
            latency_ms=500.0,
            cost_usd=0.01,
            prompt_tokens=10,
            completion_tokens=5,
            final_response="fixed answer",
        )

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)
    monkeypatch.setattr(inference_service, "measured_baseline", fake_measured)

    response = await client.post(
        "/api/v1/compare",
        json={"prompt": "hello", "baseline_mode": "measured"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert calls == ["hello"]
    assert payload["fixed"]["mode"] == "measured"
    assert payload["adaptive"]["baseline_source"] == "measured"


@pytest.mark.asyncio
async def test_metrics_and_trace_endpoints(api_client, monkeypatch) -> None:
    client, _ = api_client

    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)

    first = await client.post("/api/v1/infer", json={"prompt": "one"})
    second = await client.post("/api/v1/infer", json={"prompt": "two"})
    assert first.status_code == second.status_code == 200

    metrics = await client.get("/api/v1/metrics")
    assert metrics.status_code == 200
    metrics_payload = metrics.json()
    assert metrics_payload["total_requests"] == 2
    assert metrics_payload["tier_counts"] == {"easy": 2}
    assert metrics_payload["avg_confidence"] == pytest.approx(0.9)

    listing = await client.get("/api/v1/traces?limit=10&offset=0")
    assert listing.status_code == 200
    list_payload = listing.json()
    assert list_payload["total"] == 2
    assert len(list_payload["items"]) == 2

    trace_id = list_payload["items"][0]["trace_id"]
    detail = await client.get(f"/api/v1/traces/{trace_id}")
    assert detail.status_code == 200
    detail_payload = detail.json()
    assert detail_payload["trace_id"] == trace_id
    assert detail_payload["node_timings"][0]["node"] == "finalize"

    missing = await client.get(f"/api/v1/traces/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "trace_not_found"


@pytest.mark.asyncio
async def test_validation_and_oversized_body(api_client) -> None:
    client, _ = api_client

    invalid = await client.post("/api/v1/infer", json={"prompt": ""})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"

    oversized = "x" * (api_config.max_request_bytes + 1)
    response = await client.post(
        "/api/v1/infer",
        content=b'{"prompt":"' + oversized.encode("utf-8") + b'"}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


@pytest.mark.asyncio
async def test_rate_limit_returns_structured_429(api_client) -> None:
    client, _ = api_client
    limiter = app.state.rate_limiter
    limiter.enabled = True
    limiter.limit = 1
    limiter.reset()

    first = await client.get("/api/v1/metrics")
    second = await client.get("/api/v1/metrics")

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "rate_limit_exceeded"
    assert "retry-after" in second.headers


@pytest.mark.asyncio
async def test_slowapi_limits_inference_gateway(
    api_client, monkeypatch
) -> None:
    client, _ = api_client
    limiter = app.state.inference_limiter
    limiter.enabled = True
    limiter.reset()

    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)

    responses = [
        await client.post("/api/v1/infer", json={"prompt": "hello"})
        for _ in range(13)
    ]
    assert [response.status_code for response in responses[:12]] == [200] * 12
    limited = responses[12]
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limit_exceeded"
    assert "retry-after" in limited.headers

    limiter.enabled = False
    limiter.reset()


@pytest.mark.asyncio
async def test_benchmark_endpoint_runs_subset(api_client, monkeypatch) -> None:
    client, factory = api_client

    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)

    response = await client.post(
        "/api/v1/benchmark/run",
        json={
            "run_name": "api-subset",
            "baseline_mode": "projected",
            "prompt_ids": ["easy-capital", "high-risk-medical"],
            "persist_traces": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["dataset_size"] == 2
    assert payload["run_name"] == "api-subset"
    assert len(payload["results"]) == 2
    assert payload["accuracy_retention_pct"] == 100.0

    async with factory() as session:
        _, trace_total = await repository.list_traces(
            session, limit=10, offset=0
        )
        _, run_total = await repository.list_benchmark_runs(
            session, limit=10, offset=0
        )
    assert trace_total == 2
    assert run_total == 1


@pytest.mark.asyncio
async def test_model_failure_is_502_without_trace(api_client, monkeypatch) -> None:
    client, factory = api_client

    async def failing_run_workflow(prompt, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(
        inference_service, "run_workflow", failing_run_workflow
    )

    response = await client.post(
        "/api/v1/infer",
        json={"prompt": "hello"},
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "model_unavailable"

    async with factory() as session:
        _, total = await repository.list_traces(
            session, limit=10, offset=0
        )
    assert total == 0


@pytest.mark.asyncio
async def test_health_returns_200_with_status(api_client, monkeypatch) -> None:
    client, _ = api_client
    models = [config.model for config in MODEL_TIERS.values()]

    async def fake_ping_database() -> bool:
        return True

    async def fake_ollama_status():
        return {
            "reachable": True,
            "models": models,
            "latency_ms": 1.0,
            "error": None,
        }

    monkeypatch.setattr(health_module, "ping_database", fake_ping_database)
    monkeypatch.setattr(
        health_module, "get_ollama_status", fake_ollama_status
    )
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": True, "gemini": False, "openrouter": False},
    )

    for path in ("/health", "/api/v1/health"):
        response = await client.get(path)
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["database"]["status"] == "ok"
        assert payload["provider"]["missing_models"] == []


@pytest.mark.asyncio
async def test_health_degrades_when_no_provider_keys_exist(
    api_client, monkeypatch
) -> None:
    client, _ = api_client

    async def fake_ping_database() -> bool:
        return True

    async def fake_ollama_status():
        return {"reachable": False, "models": [], "latency_ms": 0.0, "error": "down"}

    monkeypatch.setattr(health_module, "ping_database", fake_ping_database)
    monkeypatch.setattr(health_module, "get_ollama_status", fake_ollama_status)
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": False, "gemini": False, "openrouter": False},
    )

    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"


@pytest.mark.asyncio
async def test_request_id_header_is_echoed(api_client, monkeypatch) -> None:
    client, _ = api_client
    request_id = str(uuid.uuid4())

    async def fake_ping_database() -> bool:
        return False

    async def fake_ollama_status():
        return {
            "reachable": False,
            "models": [],
            "latency_ms": 0.0,
            "error": "down",
        }

    monkeypatch.setattr(health_module, "ping_database", fake_ping_database)
    monkeypatch.setattr(
        health_module, "get_ollama_status", fake_ollama_status
    )

    response = await client.get(
        "/health",
        headers={"X-Request-ID": request_id},
    )
    assert response.status_code == 200
    assert response.headers["x-request-id"] == request_id
    assert response.json()["status"] == "degraded"
