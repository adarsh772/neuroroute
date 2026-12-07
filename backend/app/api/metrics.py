"""Metrics and trace-history endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.errors import APIError
from app.api.serializers import metrics_to_response, record_to_summary
from app.benchmark.scoring import calibration_report
from app.config import api as api_config
from app.db import repository
from app.db.repository import TraceFilters
from app.schemas.api import (
    CalibrationResponse,
    MetricsResponse,
    TraceDetail,
    TraceListResponse,
)
from app.schemas.trace import ComplexityTier

router = APIRouter()


def _validate_window(
    start: datetime | None,
    end: datetime | None,
) -> None:
    if start is not None and end is not None and start > end:
        raise APIError(
            400,
            "invalid_time_window",
            "start must be earlier than or equal to end",
        )


@router.get(
    "/metrics",
    response_model=MetricsResponse,
    summary="Aggregate adaptive-vs-fixed KPI metrics",
)
async def get_metrics(
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> MetricsResponse:
    _validate_window(start, end)
    aggregate = await repository.aggregate_metrics(
        session,
        filters=TraceFilters(start=start, end=end),
    )
    return metrics_to_response(
        aggregate,
        window_start=start,
        window_end=end,
    )


@router.get(
    "/calibration",
    response_model=CalibrationResponse,
    summary="Confidence calibration (ECE) for persisted traces",
)
async def get_calibration(
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    bins: int = Query(default=10, ge=2, le=20),
    session: AsyncSession = Depends(get_session),
) -> CalibrationResponse:
    _validate_window(start, end)
    rows, _ = await repository.list_traces(
        session,
        limit=1000,
        offset=0,
        filters=TraceFilters(start=start, end=end),
    )
    # Correctness proxy: a trace is "correct" when the answer cleared its
    # confidence gate and was not degraded.  This keeps the endpoint usable
    # without storing ground-truth labels for every request.
    samples = [
        (
            float(row.confidence_score or 0.0),
            1.0 if (row.confidence_passed and not row.degraded) else 0.0,
        )
        for row in rows
    ]
    report = calibration_report(samples, bins=bins)
    return CalibrationResponse(
        total_requests=len(rows),
        bins=bins,
        ece=float(report.get("ece", 0.0)),
        curve=list(report.get("bins", [])),
        generated_at=datetime.now(timezone.utc),
    )


@router.get(
    "/traces",
    response_model=TraceListResponse,
    summary="List persisted inference traces",
)
async def list_traces(
    limit: int = Query(default=api_config.default_page_size, ge=1),
    offset: int = Query(default=0, ge=0),
    complexity_tier: ComplexityTier | None = Query(default=None),
    escalated: bool | None = Query(default=None),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> TraceListResponse:
    _validate_window(start, end)
    if limit > api_config.max_page_size:
        raise APIError(
            422,
            "validation_error",
            f"limit must be <= {api_config.max_page_size}",
        )
    rows, total = await repository.list_traces(
        session,
        limit=limit,
        offset=offset,
        filters=TraceFilters(
            complexity_tier=complexity_tier,
            escalated=escalated,
            start=start,
            end=end,
        ),
    )
    return TraceListResponse(
        items=[
            record_to_summary(repository.trace_to_record(row))
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/traces/{trace_id}",
    response_model=TraceDetail,
    summary="Get one complete inference trace",
)
async def get_trace(
    trace_id: str,
    session: AsyncSession = Depends(get_session),
) -> TraceDetail:
    row = await repository.get_trace(session, trace_id)
    if row is None:
        raise APIError(
            404,
            "trace_not_found",
            "Trace not found",
            details={"trace_id": trace_id},
        )
    return repository.trace_to_detail(row)


__all__ = ["router"]
