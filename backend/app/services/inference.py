"""Inference orchestration: graph execution, baseline, cache, and persistence."""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import baseline as baseline_config
from app.config import retrieval as retrieval_config
from app.core.metrics import (
    BaselineMetrics,
    BaselineMode,
    SavingsMetrics,
    compute_savings,
    measured_baseline,
    projected_baseline,
)
from app.core.semantic_cache import get_semantic_cache
from app.db import repository
from app.db.session import session_scope
from app.graph.workflow import run_workflow
from app.schemas.trace import (
    Budget,
    ComplexityTier,
    InferenceTraceRecord,
    NodeTiming,
)

_IMAGE_ONLY_PROMPT = "Describe and analyze the attached image."
_AUDIO_ONLY_PROMPT = "Transcribe and respond to the attached audio."


class InferenceExecutionError(RuntimeError):
    """Raised when the graph fails before producing a valid result."""


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _coerce_timings(value: Any) -> list[NodeTiming]:
    timings: list[NodeTiming] = []
    for item in value or []:
        if isinstance(item, NodeTiming):
            timings.append(item)
        elif isinstance(item, Mapping):
            timings.append(NodeTiming.model_validate(item))
    return timings


def _coerce_tier(value: Any) -> ComplexityTier:
    if value in {"easy", "moderate", "high_risk"}:
        return value  # type: ignore[return-value]
    return "moderate"


def _dedupe_strings(values: Any) -> list[str]:
    """Return string values in first-seen order without duplicates."""

    seen: set[str] = set()
    result: list[str] = []
    for item in _coerce_list(values):
        text = str(item)
        if text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _coerce_list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else []


def effective_prompt(
    prompt: str,
    image: Mapping[str, Any] | None = None,
    audio: Mapping[str, Any] | None = None,
) -> str:
    """Synthesize a prompt when a request carries only an attachment."""

    text = (prompt or "").strip()
    if text:
        return text
    if image:
        return _IMAGE_ONLY_PROMPT
    if audio:
        return _AUDIO_ONLY_PROMPT
    return ""


def record_from_state(
    state: Mapping[str, Any],
    *,
    trace_id: uuid.UUID,
    baseline: BaselineMetrics | None = None,
    created_at: datetime | None = None,
) -> InferenceTraceRecord:
    """Map a completed LangGraph state into the persistence record."""

    prompt = str(state.get("prompt") or "")
    final_response = str(state.get("final_response") or "").strip()
    if not prompt or not final_response:
        raise InferenceExecutionError(
            "graph did not produce a valid prompt/final_response state"
        )

    projected = baseline or projected_baseline(prompt, final_response)
    state_baseline_cost = float(state.get("baseline_cost_usd", 0.0) or 0.0)
    state_baseline_latency = float(
        state.get("baseline_latency_ms", 0.0) or 0.0
    )
    if baseline is None and state_baseline_cost > 0:
        projected = projected.model_copy(
            update={
                "cost_usd": state_baseline_cost,
                "latency_ms": state_baseline_latency,
            }
        )

    escalation_count = max(0, int(state.get("escalation_count", 0) or 0))
    escalation_reason = state.get("escalation_reason")
    if escalation_reason is not None:
        escalation_reason = str(escalation_reason)[:255]

    confidence_value = state.get("confidence_score")
    confidence_score = (
        0.0
        if confidence_value is None
        else _clamp(float(confidence_value))
    )

    observed_tier = str(
        state.get("observed_tier")
        or state.get("target_tier")
        or state.get("response_tier")
        or ""
    ) or None

    return InferenceTraceRecord(
        id=str(trace_id),
        created_at=created_at or datetime.now(timezone.utc),
        request_id=str(trace_id),
        prompt=prompt,
        complexity_tier=_coerce_tier(state.get("complexity_tier")),
        complexity_score=_clamp(float(state.get("complexity_score", 0.0) or 0.0)),
        planned_pathway=[str(item) for item in _coerce_list(state.get("planned_pathway"))],
        executed_pathway=[str(item) for item in _coerce_list(state.get("executed_pathway"))],
        used_rag=bool(state.get("used_rag", False)),
        used_tools=bool(state.get("used_tools", False)),
        used_verifier=bool(state.get("used_verifier", False)),
        used_vision=bool(state.get("used_vision", False)),
        used_audio=bool(state.get("used_audio", False)),
        escalated=bool(state.get("escalated", escalation_count > 0)),
        escalation_count=escalation_count,
        escalation_reason=escalation_reason,
        escalation_history=[
            dict(item)
            for item in _coerce_list(state.get("escalation_history"))
            if isinstance(item, Mapping)
        ],
        confidence_score=confidence_score,
        confidence_passed=bool(state.get("confidence_passed", False)),
        confidence_breakdown=(
            dict(state.get("confidence_breakdown") or {})
            if isinstance(state.get("confidence_breakdown"), Mapping)
            else {}
        ),
        verification=(
            dict(state.get("verification") or {})
            if isinstance(state.get("verification"), Mapping)
            else None
        ),
        degraded=bool(state.get("degraded", False)),
        degradation_reasons=_dedupe_strings(state.get("degradation_reasons")),
        response_tier=(
            str(state.get("response_tier") or state.get("target_tier") or "")
            or None
        ),
        total_latency_ms=max(
            0.0, float(state.get("total_latency_ms", 0.0) or 0.0)
        ),
        total_tokens=max(0, int(state.get("total_tokens", 0) or 0)),
        estimated_cost_usd=max(
            0.0, float(state.get("estimated_cost_usd", 0.0) or 0.0)
        ),
        baseline_cost_usd=projected.cost_usd,
        baseline_latency_ms=projected.latency_ms,
        baseline_source=projected.mode,
        node_timings=_coerce_timings(state.get("node_timings")),
        final_response=final_response,
        stop_reason=str(state.get("stop_reason") or "confidence_met"),
        cache_hit=bool(state.get("cache_hit", False)),
        citations=[
            dict(item)
            for item in _coerce_list(state.get("citations"))
            if isinstance(item, Mapping)
        ],
        router_source=(
            str(state.get("router_source"))
            if state.get("router_source")
            else None
        ),
        observed_tier=observed_tier,
        response_provider=(
            str(state.get("response_provider"))
            if state.get("response_provider")
            else None
        ),
        response_model=(
            str(state.get("response_model"))
            if state.get("response_model")
            else None
        ),
        plan_source=str(state.get("plan_source") or "static"),
        self_consistency=(
            dict(state.get("self_consistency") or {})
            if isinstance(state.get("self_consistency"), Mapping)
            else {}
        ),
        speculative_extra_cost_usd=max(
            0.0, float(state.get("speculative_extra_cost_usd", 0.0) or 0.0)
        ),
    )


def _cache_payload(record: InferenceTraceRecord) -> dict[str, Any]:
    """State-shaped payload stored in the semantic cache."""

    return {
        "final_response": record.final_response,
        "complexity_tier": record.complexity_tier,
        "complexity_score": record.complexity_score,
        "planned_pathway": record.planned_pathway,
        "executed_pathway": record.executed_pathway,
        "used_rag": record.used_rag,
        "used_tools": record.used_tools,
        "used_verifier": record.used_verifier,
        "used_vision": record.used_vision,
        "used_audio": record.used_audio,
        "escalated": record.escalated,
        "escalation_count": record.escalation_count,
        "escalation_reason": record.escalation_reason,
        "escalation_history": record.escalation_history,
        "confidence_score": record.confidence_score,
        "confidence_passed": record.confidence_passed,
        "confidence_breakdown": record.confidence_breakdown,
        "verification": record.verification,
        "degraded": record.degraded,
        "degradation_reasons": record.degradation_reasons,
        "response_tier": record.response_tier,
        "router_source": record.router_source,
        "observed_tier": record.observed_tier,
        "response_provider": record.response_provider,
        "response_model": record.response_model,
        "plan_source": record.plan_source,
        "citations": record.citations,
        "self_consistency": record.self_consistency,
    }


async def _persist(
    session: AsyncSession,
    record: InferenceTraceRecord,
) -> InferenceTraceRecord:
    try:
        row = await repository.create_trace(session, record)
        await session.commit()
        await session.refresh(row)
        return repository.trace_to_record(row)
    except Exception:
        await session.rollback()
        raise


async def _run_state(
    prompt: str,
    *,
    trace_id: uuid.UUID,
    budget: Budget | dict[str, Any] | None,
    force_pathway: list[str] | None,
    image: Mapping[str, Any] | None = None,
    audio: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    try:
        state = await run_workflow(
            prompt,
            budget=budget,
            force_pathway=force_pathway,
            request_id=str(trace_id),
            image=dict(image) if image else None,
            audio=dict(audio) if audio else None,
        )
    except Exception as exc:  # graph/provider/database boundary
        raise InferenceExecutionError(str(exc)) from exc
    if not isinstance(state, Mapping):
        raise InferenceExecutionError("graph returned a non-mapping state")
    return state


async def _persist_record(
    record: InferenceTraceRecord,
    session: AsyncSession | None,
    *,
    persist: bool,
) -> InferenceTraceRecord:
    if not persist:
        return record
    if session is not None:
        return await _persist(session, record)
    async with session_scope() as own_session:
        return await _persist(own_session, record)


async def run_inference(
    prompt: str,
    *,
    budget: Budget | dict[str, Any] | None = None,
    force_pathway: list[str] | None = None,
    session: AsyncSession | None = None,
    persist: bool = True,
    image: Mapping[str, Any] | None = None,
    audio: Mapping[str, Any] | None = None,
    use_cache: bool = True,
) -> InferenceTraceRecord:
    """Execute one prompt, optionally serving a near-duplicate from cache.

    ``use_cache=False`` keeps benchmark and evaluation arms independent of the
    per-prompt near-duplicate cache so measured comparisons stay honest.
    """

    resolved_prompt = effective_prompt(prompt, image, audio)
    trace_id = uuid.uuid4()

    cache = (
        get_semantic_cache()
        if retrieval_config.semantic_cache_enabled and use_cache
        else None
    )
    if cache is not None and not force_pathway:
        cache_started = time.perf_counter()
        hit = cache.lookup(resolved_prompt)
        lookup_ms = (time.perf_counter() - cache_started) * 1000.0
        if hit:
            synthetic = dict(hit)
            synthetic.update(
                {
                    "prompt": resolved_prompt,
                    "cache_hit": True,
                    "stop_reason": "cache_hit",
                    "total_latency_ms": lookup_ms,
                    "total_tokens": 0,
                    "estimated_cost_usd": 0.0,
                    "node_timings": [],
                }
            )
            record = record_from_state(synthetic, trace_id=trace_id)
            return await _persist_record(record, session, persist=persist)

    state = await _run_state(
        resolved_prompt,
        trace_id=trace_id,
        budget=budget,
        force_pathway=force_pathway,
        image=image,
        audio=audio,
    )
    record = record_from_state(state, trace_id=trace_id)

    if cache is not None and not record.degraded and record.final_response:
        cache.store(
            resolved_prompt,
            _cache_payload(record),
            complexity_tier=record.complexity_tier,
        )

    return await _persist_record(record, session, persist=persist)


async def compare_inference(
    prompt: str,
    *,
    budget: Budget | dict[str, Any] | None = None,
    force_pathway: list[str] | None = None,
    baseline_mode: BaselineMode | None = None,
    session: AsyncSession | None = None,
    persist: bool = True,
    image: Mapping[str, Any] | None = None,
    audio: Mapping[str, Any] | None = None,
) -> tuple[InferenceTraceRecord, BaselineMetrics, SavingsMetrics]:
    """Run adaptive inference and compare it with a fixed-large baseline."""

    resolved_prompt = effective_prompt(prompt, image, audio)
    trace_id = uuid.uuid4()
    state = await _run_state(
        resolved_prompt,
        trace_id=trace_id,
        budget=budget,
        force_pathway=force_pathway,
        image=image,
        audio=audio,
    )

    mode: BaselineMode = baseline_mode or baseline_config.mode
    if mode == "measured":
        fixed = await measured_baseline(resolved_prompt)
    else:
        fixed = projected_baseline(
            resolved_prompt, str(state.get("final_response") or "")
        )

    record = record_from_state(
        state,
        trace_id=trace_id,
        baseline=fixed,
    )
    savings = compute_savings(
        adaptive_cost_usd=record.estimated_cost_usd,
        baseline_cost_usd=record.baseline_cost_usd,
        adaptive_latency_ms=record.total_latency_ms,
        baseline_latency_ms=record.baseline_latency_ms,
    )

    if persist:
        record = await _persist_record(record, session, persist=True)

    return record, fixed, savings


__all__ = [
    "InferenceExecutionError",
    "compare_inference",
    "effective_prompt",
    "record_from_state",
    "run_inference",
]
