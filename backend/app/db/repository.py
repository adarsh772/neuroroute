"""Async persistence queries for traces, metrics, and benchmark runs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BenchmarkRun, InferenceTrace, PolicyState
from app.schemas.api import TraceDetail
from app.schemas.trace import InferenceTraceRecord, NodeTiming


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _uuid(value: str | uuid.UUID) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


@dataclass(slots=True)
class TraceFilters:
    """Optional filters for trace list and metric queries."""

    complexity_tier: str | None = None
    escalated: bool | None = None
    start: datetime | None = None
    end: datetime | None = None

    def conditions(self) -> list[Any]:
        conditions: list[Any] = []
        if self.complexity_tier:
            conditions.append(
                InferenceTrace.complexity_tier == self.complexity_tier
            )
        if self.escalated is not None:
            conditions.append(InferenceTrace.escalated.is_(self.escalated))
        if self.start is not None:
            conditions.append(InferenceTrace.created_at >= self.start)
        if self.end is not None:
            conditions.append(InferenceTrace.created_at <= self.end)
        return conditions


class MetricsAggregate(BaseModel):
    """Raw aggregate values returned by the trace metrics query."""

    total_requests: int = Field(default=0, ge=0)
    total_adaptive_cost_usd: float = 0.0
    total_baseline_cost_usd: float = 0.0
    avg_adaptive_latency_ms: float = 0.0
    avg_baseline_latency_ms: float = 0.0
    avg_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    escalation_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    degraded_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    total_tokens: int = Field(default=0, ge=0)
    tier_counts: dict[str, int] = Field(default_factory=dict)
    cache_hits: int = Field(default=0, ge=0)
    cache_hit_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    fallback_events: int = Field(default=0, ge=0)
    stop_reason_counts: dict[str, int] = Field(default_factory=dict)


def _coerce_timings(value: Any) -> list[NodeTiming]:
    timings: list[NodeTiming] = []
    for item in value or []:
        if isinstance(item, NodeTiming):
            timings.append(item)
        elif isinstance(item, dict):
            timings.append(NodeTiming.model_validate(item))
    return timings


def trace_to_record(row: InferenceTrace) -> InferenceTraceRecord:
    """Convert an ORM trace row into the serializable record schema."""

    return InferenceTraceRecord(
        id=str(row.id),
        created_at=_as_utc(row.created_at),
        request_id=row.request_id,
        prompt=row.prompt,
        complexity_tier=row.complexity_tier,  # type: ignore[arg-type]
        complexity_score=float(row.complexity_score or 0.0),
        planned_pathway=list(row.planned_pathway or []),
        executed_pathway=list(row.executed_pathway or []),
        used_rag=bool(row.used_rag),
        used_tools=bool(row.used_tools),
        used_verifier=bool(row.used_verifier),
        used_vision=bool(getattr(row, "used_vision", False)),
        used_audio=bool(getattr(row, "used_audio", False)),
        escalated=bool(row.escalated),
        escalation_count=int(row.escalation_count or 0),
        escalation_reason=row.escalation_reason,
        escalation_history=list(row.escalation_history or []),
        confidence_score=float(row.confidence_score or 0.0),
        confidence_passed=bool(row.confidence_passed),
        confidence_breakdown=dict(row.confidence_breakdown or {}),
        verification=row.verification,
        degraded=bool(row.degraded),
        degradation_reasons=list(row.degradation_reasons or []),
        response_tier=row.response_tier,
        total_latency_ms=float(row.total_latency_ms or 0.0),
        total_tokens=int(row.total_tokens or 0),
        estimated_cost_usd=float(row.estimated_cost_usd or 0.0),
        baseline_cost_usd=float(row.baseline_cost_usd or 0.0),
        baseline_latency_ms=float(row.baseline_latency_ms or 0.0),
        baseline_source=row.baseline_source or "projected",
        node_timings=_coerce_timings(row.node_timings),
        final_response=row.final_response,
        stop_reason=getattr(row, "stop_reason", None) or "confidence_met",
        cache_hit=bool(getattr(row, "cache_hit", False)),
        citations=list(getattr(row, "citations", None) or []),
        router_source=getattr(row, "router_source", None),
        observed_tier=getattr(row, "observed_tier", None),
        response_provider=getattr(row, "response_provider", None),
        response_model=getattr(row, "response_model", None),
        plan_source=getattr(row, "plan_source", None) or "static",
        self_consistency=dict(getattr(row, "self_consistency", None) or {}),
        speculative_extra_cost_usd=float(
            getattr(row, "speculative_extra_cost_usd", 0.0) or 0.0
        ),
    )


def trace_to_detail(row: InferenceTrace) -> TraceDetail:
    record = trace_to_record(row)
    return TraceDetail(**record.model_dump(), trace_id=record.id)


async def create_trace(
    session: AsyncSession,
    record: InferenceTraceRecord,
) -> InferenceTrace:
    """Insert one complete trace and return the refreshed row."""

    trace_uuid = _uuid(record.id) or uuid.uuid4()
    payload = record.model_dump(mode="json")
    payload["id"] = trace_uuid
    payload["created_at"] = _as_utc(record.created_at)
    payload["request_id"] = record.request_id or str(trace_uuid)
    row = InferenceTrace(**payload)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


async def get_trace(
    session: AsyncSession,
    trace_id: str | uuid.UUID,
) -> InferenceTrace | None:
    identifier = _uuid(trace_id)
    if identifier is None:
        return None
    return await session.get(InferenceTrace, identifier)


async def list_traces(
    session: AsyncSession,
    *,
    limit: int,
    offset: int,
    filters: TraceFilters | None = None,
) -> tuple[list[InferenceTrace], int]:
    """Return a page of traces and the total matching count."""

    conditions = (filters or TraceFilters()).conditions()
    count_stmt = select(func.count()).select_from(InferenceTrace)
    rows_stmt = (
        select(InferenceTrace)
        .order_by(InferenceTrace.created_at.desc(), InferenceTrace.id.desc())
        .offset(offset)
        .limit(limit)
    )
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        rows_stmt = rows_stmt.where(*conditions)

    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    rows = list((await session.execute(rows_stmt)).scalars().all())
    return rows, total


async def update_trace_baseline(
    session: AsyncSession,
    trace_id: str | uuid.UUID,
    *,
    baseline_cost_usd: float,
    baseline_latency_ms: float,
    baseline_source: str,
) -> InferenceTrace | None:
    row = await get_trace(session, trace_id)
    if row is None:
        return None
    row.baseline_cost_usd = float(baseline_cost_usd)
    row.baseline_latency_ms = float(baseline_latency_ms)
    row.baseline_source = baseline_source
    await session.flush()
    await session.refresh(row)
    return row


async def aggregate_metrics(
    session: AsyncSession,
    *,
    filters: TraceFilters | None = None,
) -> MetricsAggregate:
    """Aggregate cost, latency, confidence, and routing KPIs."""

    conditions = (filters or TraceFilters()).conditions()
    stmt = select(
        func.count(InferenceTrace.id),
        func.coalesce(func.sum(InferenceTrace.estimated_cost_usd), 0.0),
        func.coalesce(func.sum(InferenceTrace.baseline_cost_usd), 0.0),
        func.coalesce(func.avg(InferenceTrace.total_latency_ms), 0.0),
        func.coalesce(func.avg(InferenceTrace.baseline_latency_ms), 0.0),
        func.coalesce(func.avg(InferenceTrace.confidence_score), 0.0),
        func.coalesce(func.sum(InferenceTrace.total_tokens), 0),
        func.coalesce(
            func.sum(case((InferenceTrace.escalated.is_(True), 1), else_=0)),
            0,
        ),
        func.coalesce(
            func.sum(case((InferenceTrace.degraded.is_(True), 1), else_=0)),
            0,
        ),
        func.coalesce(
            func.sum(case((InferenceTrace.cache_hit.is_(True), 1), else_=0)),
            0,
        ),
    )
    if conditions:
        stmt = stmt.where(*conditions)
    row = (await session.execute(stmt)).one()
    total = int(row[0] or 0)

    tier_stmt = select(
        InferenceTrace.complexity_tier, func.count(InferenceTrace.id)
    ).group_by(InferenceTrace.complexity_tier)
    if conditions:
        tier_stmt = tier_stmt.where(*conditions)
    tier_counts = {
        str(tier): int(count)
        for tier, count in (await session.execute(tier_stmt)).all()
    }

    stop_stmt = select(
        InferenceTrace.stop_reason, func.count(InferenceTrace.id)
    ).group_by(InferenceTrace.stop_reason)
    if conditions:
        stop_stmt = stop_stmt.where(*conditions)
    stop_reason_counts = {
        str(reason): int(count)
        for reason, count in (await session.execute(stop_stmt)).all()
    }

    recent_stmt = (
        select(InferenceTrace.node_timings)
        .order_by(InferenceTrace.created_at.desc())
        .limit(500)
    )
    if conditions:
        recent_stmt = recent_stmt.where(*conditions)
    fallback_events = 0
    for (timings,) in (await session.execute(recent_stmt)).all():
        for timing in timings or []:
            metadata = timing.get("metadata") if isinstance(timing, dict) else None
            if isinstance(metadata, dict) and metadata.get("fallback_used"):
                fallback_events += 1

    cache_hits = int(row[9] or 0)

    return MetricsAggregate(
        total_requests=total,
        total_adaptive_cost_usd=round(float(row[1] or 0.0), 8),
        total_baseline_cost_usd=round(float(row[2] or 0.0), 8),
        avg_adaptive_latency_ms=round(float(row[3] or 0.0), 4),
        avg_baseline_latency_ms=round(float(row[4] or 0.0), 4),
        avg_confidence=round(max(0.0, min(1.0, float(row[5] or 0.0))), 4),
        total_tokens=int(row[6] or 0),
        escalation_rate=(
            round(float(row[7] or 0) / total, 6) if total else 0.0
        ),
        degraded_rate=(
            round(float(row[8] or 0) / total, 6) if total else 0.0
        ),
        cache_hits=cache_hits,
        cache_hit_rate=(
            round(cache_hits / total, 6) if total else 0.0
        ),
        fallback_events=fallback_events,
        stop_reason_counts=stop_reason_counts,
        tier_counts=tier_counts,
    )


async def create_benchmark_run(
    session: AsyncSession,
    *,
    run_name: str,
    dataset_size: int,
    fixed_avg_latency_ms: float,
    adaptive_avg_latency_ms: float,
    fixed_total_cost_usd: float,
    adaptive_total_cost_usd: float,
    accuracy_retention_pct: float,
    summary_json: dict[str, Any] | None = None,
    adaptive_accuracy_pct: float = 0.0,
    fixed_large_accuracy_pct: float = 0.0,
    fixed_small_accuracy_pct: float = 0.0,
    measured: bool = True,
) -> BenchmarkRun:
    row = BenchmarkRun(
        run_name=run_name,
        dataset_size=dataset_size,
        fixed_avg_latency_ms=fixed_avg_latency_ms,
        adaptive_avg_latency_ms=adaptive_avg_latency_ms,
        fixed_total_cost_usd=fixed_total_cost_usd,
        adaptive_total_cost_usd=adaptive_total_cost_usd,
        accuracy_retention_pct=accuracy_retention_pct,
        summary_json=summary_json or {},
        adaptive_accuracy_pct=adaptive_accuracy_pct,
        fixed_large_accuracy_pct=fixed_large_accuracy_pct,
        fixed_small_accuracy_pct=fixed_small_accuracy_pct,
        measured=measured,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


async def get_benchmark_run(
    session: AsyncSession,
    run_id: str | uuid.UUID,
) -> BenchmarkRun | None:
    identifier = _uuid(run_id)
    if identifier is None:
        return None
    return await session.get(BenchmarkRun, identifier)


async def list_benchmark_runs(
    session: AsyncSession,
    *,
    limit: int,
    offset: int,
) -> tuple[list[BenchmarkRun], int]:
    count_stmt = select(func.count()).select_from(BenchmarkRun)
    rows_stmt = (
        select(BenchmarkRun)
        .order_by(BenchmarkRun.created_at.desc(), BenchmarkRun.id.desc())
        .offset(offset)
        .limit(limit)
    )
    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    rows = list((await session.execute(rows_stmt)).scalars().all())
    return rows, total


# ---------------------------------------------------------------------------
# Policy state (self-optimization)
# ---------------------------------------------------------------------------


async def deactivate_active_policies(session: AsyncSession) -> None:
    """Mark every currently active policy inactive."""

    rows = list(
        (
            await session.execute(
                select(PolicyState).where(PolicyState.active.is_(True))
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        row.active = False
    if rows:
        await session.flush()


async def create_policy_state(
    session: AsyncSession,
    *,
    version: int,
    policy: dict[str, Any],
    metrics: dict[str, Any] | None = None,
    active: bool = True,
) -> PolicyState:
    """Persist one learned policy version, optionally activating it."""

    if active:
        await deactivate_active_policies(session)
    row = PolicyState(
        version=int(version),
        active=active,
        policy_json=policy,
        metrics_json=metrics or {},
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


async def get_active_policy(session: AsyncSession) -> PolicyState | None:
    """Return the newest active policy, or ``None`` when none was learned."""

    stmt = (
        select(PolicyState)
        .where(PolicyState.active.is_(True))
        .order_by(PolicyState.version.desc(), PolicyState.created_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalars().first()


async def get_policy_version(
    session: AsyncSession, version: int
) -> PolicyState | None:
    """Return a specific persisted policy version."""

    stmt = (
        select(PolicyState)
        .where(PolicyState.version == int(version))
        .order_by(PolicyState.created_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalars().first()


async def activate_policy_version(
    session: AsyncSession, version: int
) -> PolicyState | None:
    """Activate a previous policy version (rollback)."""

    row = await get_policy_version(session, version)
    if row is None:
        return None
    await deactivate_active_policies(session)
    row.active = True
    await session.flush()
    await session.refresh(row)
    return row


async def list_policy_states(
    session: AsyncSession,
    *,
    limit: int,
    offset: int,
) -> tuple[list[PolicyState], int]:
    count_stmt = select(func.count()).select_from(PolicyState)
    rows_stmt = (
        select(PolicyState)
        .order_by(PolicyState.version.desc(), PolicyState.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    rows = list((await session.execute(rows_stmt)).scalars().all())
    return rows, total


async def recent_trace_records(
    session: AsyncSession,
    *,
    limit: int = 500,
) -> list[InferenceTraceRecord]:
    """Return the newest traces as serializable records for learning."""

    stmt = (
        select(InferenceTrace)
        .order_by(InferenceTrace.created_at.desc())
        .limit(max(1, int(limit)))
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return [trace_to_record(row) for row in rows]


__all__ = [
    "MetricsAggregate",
    "TraceFilters",
    "activate_policy_version",
    "aggregate_metrics",
    "create_benchmark_run",
    "create_policy_state",
    "create_trace",
    "deactivate_active_policies",
    "get_active_policy",
    "get_benchmark_run",
    "get_policy_version",
    "get_trace",
    "list_benchmark_runs",
    "list_policy_states",
    "list_traces",
    "recent_trace_records",
    "trace_to_detail",
    "trace_to_record",
    "update_trace_baseline",
]
