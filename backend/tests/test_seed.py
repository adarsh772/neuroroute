"""Demo telemetry seed tests."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.db.models import InferenceTrace
from app.db.seed import seed_demo_traces


@pytest.mark.asyncio
async def test_seed_demo_traces_populates_and_is_idempotent(db_session) -> None:
    inserted = await seed_demo_traces(db_session, count=36)
    assert inserted == 36

    total = int(
        (
            await db_session.execute(
                select(func.count()).select_from(InferenceTrace)
            )
        ).scalar_one()
    )
    assert total == 36

    rows = list(
        (
            await db_session.execute(
                select(InferenceTrace).order_by(InferenceTrace.request_id)
            )
        )
        .scalars()
        .all()
    )
    assert all(row.plan_source == "seed" for row in rows)
    assert all(row.prompt for row in rows)
    assert all(row.total_latency_ms > 0 for row in rows)
    assert all(row.confidence_score >= 0 for row in rows)
    assert any(row.estimated_cost_usd > 0 for row in rows)
    assert any(row.baseline_cost_usd > row.estimated_cost_usd for row in rows)

    second = await seed_demo_traces(db_session, count=36)
    assert second == 0


@pytest.mark.asyncio
async def test_seed_demo_traces_clamps_to_documented_range(db_session) -> None:
    assert await seed_demo_traces(db_session, count=1) == 30
