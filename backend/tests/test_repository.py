"""Repository persistence, filtering, and aggregate tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db import repository
from app.db.repository import TraceFilters
from app.schemas.trace import InferenceTraceRecord, NodeTiming


def _record(
    *,
    prompt: str = "hello",
    tier: str = "easy",
    escalated: bool = False,
    degraded: bool = False,
    cost: float = 0.001,
    baseline_cost: float = 0.004,
    latency: float = 100.0,
    baseline_latency: float = 400.0,
    confidence: float = 0.9,
    created_at: datetime | None = None,
) -> InferenceTraceRecord:
    identifier = uuid.uuid4()
    return InferenceTraceRecord(
        id=str(identifier),
        request_id=str(identifier),
        created_at=created_at or datetime.now(timezone.utc),
        prompt=prompt,
        complexity_tier=tier,  # type: ignore[arg-type]
        complexity_score=0.2,
        planned_pathway=["estimator", "small_llm", "confidence", "finalize"],
        executed_pathway=["estimator", "small_llm", "confidence", "finalize"],
        used_rag=False,
        used_tools=False,
        used_verifier=True,
        escalated=escalated,
        escalation_count=1 if escalated else 0,
        escalation_history=[],
        confidence_score=confidence,
        confidence_passed=confidence >= 0.8,
        confidence_breakdown={"score": confidence, "reasons": []},
        verification={"verdict": "pass"},
        degraded=degraded,
        degradation_reasons=["provider_error"] if degraded else [],
        response_tier="large" if escalated else "small",
        total_latency_ms=latency,
        total_tokens=20,
        estimated_cost_usd=cost,
        baseline_cost_usd=baseline_cost,
        baseline_latency_ms=baseline_latency,
        baseline_source="projected",
        node_timings=[
            NodeTiming(
                node="finalize",
                status="ok",
                duration_ms=1.0,
                metadata={"phase": 4},
            )
        ],
        final_response="answer",
    )


@pytest.mark.asyncio
async def test_trace_roundtrip_and_baseline_update(db_session) -> None:
    record = _record()
    row = await repository.create_trace(db_session, record)
    assert str(row.id) == record.id

    loaded = await repository.get_trace(db_session, record.id)
    assert loaded is not None
    loaded_record = repository.trace_to_record(loaded)
    assert loaded_record.request_id == record.id
    assert loaded_record.node_timings[0].metadata == {"phase": 4}
    assert loaded_record.baseline_source == "projected"

    updated = await repository.update_trace_baseline(
        db_session,
        record.id,
        baseline_cost_usd=0.02,
        baseline_latency_ms=999.0,
        baseline_source="measured",
    )
    assert updated is not None
    assert updated.baseline_cost_usd == pytest.approx(0.02)
    assert updated.baseline_source == "measured"


@pytest.mark.asyncio
async def test_trace_list_filters_and_metrics(db_session) -> None:
    now = datetime.now(timezone.utc)
    await repository.create_trace(db_session, _record(prompt="easy", tier="easy"))
    await repository.create_trace(
        db_session,
        _record(
            prompt="escalated",
            tier="moderate",
            escalated=True,
            degraded=True,
            cost=0.002,
            latency=200.0,
            confidence=0.4,
        ),
    )
    await repository.create_trace(
        db_session,
        _record(
            prompt="high",
            tier="high_risk",
            cost=0.003,
            created_at=now - timedelta(hours=2),
        ),
    )

    rows, total = await repository.list_traces(
        db_session,
        limit=10,
        offset=0,
    )
    assert total == 3
    assert len(rows) == 3

    escalated_rows, escalated_total = await repository.list_traces(
        db_session,
        limit=10,
        offset=0,
        filters=TraceFilters(escalated=True),
    )
    assert escalated_total == 1
    assert escalated_rows[0].prompt == "escalated"

    aggregate = await repository.aggregate_metrics(db_session)
    assert aggregate.total_requests == 3
    assert aggregate.total_adaptive_cost_usd == pytest.approx(0.006)
    assert aggregate.total_baseline_cost_usd == pytest.approx(0.012)
    assert aggregate.escalation_rate == pytest.approx(1 / 3, rel=1e-5)
    assert aggregate.degraded_rate == pytest.approx(1 / 3, rel=1e-5)
    assert aggregate.tier_counts == {
        "easy": 1,
        "moderate": 1,
        "high_risk": 1,
    }


@pytest.mark.asyncio
async def test_benchmark_run_repository_roundtrip(db_session) -> None:
    row = await repository.create_benchmark_run(
        db_session,
        run_name="unit",
        dataset_size=15,
        fixed_avg_latency_ms=400.0,
        adaptive_avg_latency_ms=100.0,
        fixed_total_cost_usd=0.03,
        adaptive_total_cost_usd=0.006,
        accuracy_retention_pct=93.33,
        summary_json={"baseline_mode": "projected"},
    )
    assert row.id is not None

    loaded = await repository.get_benchmark_run(db_session, str(row.id))
    assert loaded is not None
    assert loaded.run_name == "unit"
    assert loaded.summary_json == {"baseline_mode": "projected"}

    rows, total = await repository.list_benchmark_runs(
        db_session, limit=10, offset=0
    )
    assert total == 1
    assert rows[0].id == row.id
