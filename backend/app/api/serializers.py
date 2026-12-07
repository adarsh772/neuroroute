"""Convert internal records and aggregates into API response models."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.metrics import (
    BaselineMetrics,
    SavingsMetrics,
    compute_savings,
)
from app.db.repository import MetricsAggregate
from app.schemas.api import (
    BaselineResponse,
    CompareResponse,
    InferenceResponse,
    MetricsResponse,
    SavingsResponse,
    TraceDetail,
    TraceSummary,
)
from app.schemas.trace import InferenceTraceRecord


def savings_response(metrics: SavingsMetrics) -> SavingsResponse:
    return SavingsResponse(**metrics.model_dump())


def record_to_inference_response(
    record: InferenceTraceRecord,
) -> InferenceResponse:
    savings = compute_savings(
        adaptive_cost_usd=record.estimated_cost_usd,
        baseline_cost_usd=record.baseline_cost_usd,
        adaptive_latency_ms=record.total_latency_ms,
        baseline_latency_ms=record.baseline_latency_ms,
    )
    return InferenceResponse(
        trace_id=record.id,
        request_id=record.request_id or record.id,
        created_at=record.created_at,
        final_response=record.final_response,
        complexity_tier=record.complexity_tier,
        complexity_score=record.complexity_score,
        planned_pathway=record.planned_pathway,
        executed_pathway=record.executed_pathway,
        used_rag=record.used_rag,
        used_tools=record.used_tools,
        used_verifier=record.used_verifier,
        used_vision=record.used_vision,
        used_audio=record.used_audio,
        escalated=record.escalated,
        escalation_count=record.escalation_count,
        escalation_reason=record.escalation_reason,
        escalation_history=record.escalation_history,
        confidence_score=record.confidence_score,
        confidence_passed=record.confidence_passed,
        confidence_breakdown=record.confidence_breakdown,
        verification=record.verification,
        degraded=record.degraded,
        degradation_reasons=record.degradation_reasons,
        response_tier=record.response_tier,
        response_provider=record.response_provider,
        response_model=record.response_model,
        observed_tier=record.observed_tier,
        router_source=record.router_source,
        plan_source=record.plan_source,
        stop_reason=record.stop_reason,
        cache_hit=record.cache_hit,
        citations=record.citations,
        self_consistency=record.self_consistency,
        speculative_extra_cost_usd=record.speculative_extra_cost_usd,
        total_latency_ms=record.total_latency_ms,
        total_tokens=record.total_tokens,
        estimated_cost_usd=record.estimated_cost_usd,
        baseline_cost_usd=record.baseline_cost_usd,
        baseline_latency_ms=record.baseline_latency_ms,
        baseline_source=record.baseline_source,
        cost_savings_usd=savings.cost_savings_usd,
        cost_savings_pct=savings.cost_savings_pct,
        latency_savings_ms=savings.latency_savings_ms,
        latency_savings_pct=savings.latency_savings_pct,
        node_timings=record.node_timings,
    )


def record_to_summary(record: InferenceTraceRecord) -> TraceSummary:
    return TraceSummary(
        trace_id=record.id,
        created_at=record.created_at,
        prompt=record.prompt,
        complexity_tier=record.complexity_tier,
        complexity_score=record.complexity_score,
        planned_pathway=record.planned_pathway,
        executed_pathway=record.executed_pathway,
        used_rag=record.used_rag,
        used_tools=record.used_tools,
        used_verifier=record.used_verifier,
        escalated=record.escalated,
        escalation_count=record.escalation_count,
        escalation_reason=record.escalation_reason,
        confidence_score=record.confidence_score,
        confidence_passed=record.confidence_passed,
        degraded=record.degraded,
        degradation_reasons=record.degradation_reasons,
        response_tier=record.response_tier,
        router_source=record.router_source,
        observed_tier=record.observed_tier,
        stop_reason=record.stop_reason,
        cache_hit=record.cache_hit,
        total_latency_ms=record.total_latency_ms,
        total_tokens=record.total_tokens,
        estimated_cost_usd=record.estimated_cost_usd,
        baseline_cost_usd=record.baseline_cost_usd,
        baseline_latency_ms=record.baseline_latency_ms,
    )


def record_to_detail(record: InferenceTraceRecord) -> TraceDetail:
    return TraceDetail(**record.model_dump(), trace_id=record.id)


def baseline_to_response(baseline: BaselineMetrics) -> BaselineResponse:
    return BaselineResponse(**baseline.model_dump())


def compare_to_response(
    adaptive: InferenceTraceRecord,
    fixed: BaselineMetrics,
    savings: SavingsMetrics,
) -> CompareResponse:
    return CompareResponse(
        adaptive=record_to_inference_response(adaptive),
        fixed=baseline_to_response(fixed),
        savings=savings_response(savings),
    )


def metrics_to_response(
    aggregate: MetricsAggregate,
    *,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
) -> MetricsResponse:
    savings = compute_savings(
        adaptive_cost_usd=aggregate.total_adaptive_cost_usd,
        baseline_cost_usd=aggregate.total_baseline_cost_usd,
        adaptive_latency_ms=aggregate.avg_adaptive_latency_ms,
        baseline_latency_ms=aggregate.avg_baseline_latency_ms,
    )
    return MetricsResponse(
        total_requests=aggregate.total_requests,
        total_adaptive_cost_usd=aggregate.total_adaptive_cost_usd,
        total_baseline_cost_usd=aggregate.total_baseline_cost_usd,
        cost_savings_usd=savings.cost_savings_usd,
        cost_savings_pct=savings.cost_savings_pct,
        avg_adaptive_latency_ms=aggregate.avg_adaptive_latency_ms,
        avg_baseline_latency_ms=aggregate.avg_baseline_latency_ms,
        latency_savings_ms=savings.latency_savings_ms,
        latency_savings_pct=savings.latency_savings_pct,
        avg_confidence=aggregate.avg_confidence,
        escalation_rate=aggregate.escalation_rate,
        degraded_rate=aggregate.degraded_rate,
        total_tokens=aggregate.total_tokens,
        tier_counts=aggregate.tier_counts,
        cache_hits=aggregate.cache_hits,
        cache_hit_rate=aggregate.cache_hit_rate,
        fallback_events=aggregate.fallback_events,
        stop_reason_counts=aggregate.stop_reason_counts,
        window_start=window_start,
        window_end=window_end,
        generated_at=datetime.now(timezone.utc),
    )


__all__ = [
    "baseline_to_response",
    "compare_to_response",
    "metrics_to_response",
    "record_to_detail",
    "record_to_inference_response",
    "record_to_summary",
    "savings_response",
]
