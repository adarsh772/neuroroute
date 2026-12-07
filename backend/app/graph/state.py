"""LangGraph state helpers and initial-state construction."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from app.config import routing
from app.schemas.trace import (
    Budget,
    ComplexityTier,
    EscalationRecord,
    NeuroRouteState,
    TargetTier,
)

GraphState = NeuroRouteState

_TIER_RANK: dict[str, int] = {"small": 1, "medium": 2, "large": 3}
_TIER_TO_LLM: dict[str, str] = {
    "small": "small_llm",
    "medium": "medium_llm",
    "large": "large_llm",
}
_COMPLEXITY_TO_TIER: dict[str, TargetTier] = {
    "easy": "small",
    "moderate": "medium",
    "high_risk": "large",
}


def tier_rank(tier: str | None) -> int:
    """Return the monotonic rank of a model tier (unknown -> 0)."""

    return _TIER_RANK.get(str(tier or ""), 0)


def next_tier(tier: str | None) -> TargetTier | None:
    """Return the next stronger tier, or None at the top."""

    if tier == "small":
        return "medium"
    if tier == "medium":
        return "large"
    return None


def llm_node_for_tier(tier: str | None) -> str:
    """Map a model tier to its LangGraph node name."""

    return _TIER_TO_LLM.get(str(tier or "small"), "small_llm")


def tier_from_complexity(complexity_tier: ComplexityTier) -> TargetTier:
    return _COMPLEXITY_TO_TIER.get(complexity_tier, "medium")


def default_budget() -> Budget:
    return Budget(
        max_latency_ms=routing.max_latency_ms,
        max_cost_usd=routing.max_cost_usd,
        min_confidence=routing.default_confidence_threshold,
    )


def default_latency_budget_ms(
    complexity_tier: str,
    target_tier: str | None = None,
    *,
    needs_verifier: bool = False,
) -> int:
    """Return a complexity-aware latency budget for an implicit default.

    Explicit request budgets are never scaled.  This only applies when the
    caller omitted ``budget`` so a simple answer is not held to the same 3 s
    cap as a high-risk, verified, multi-node pathway.
    """

    complexity = str(complexity_tier or "easy")
    tier = str(target_tier or "")

    if complexity == "high_risk" or tier == "large":
        budget = routing.default_latency_ms_high_risk
    elif complexity == "moderate" or tier == "medium":
        budget = routing.default_latency_ms_moderate
    else:
        budget = routing.default_latency_ms_easy

    if needs_verifier:
        budget = max(budget, routing.default_latency_ms_moderate)
    return int(budget)


def append_pathway(state: Mapping[str, Any], node_name: str) -> list[str]:
    """Append a node to the ordered executed pathway without duplicates."""

    pathway = list(state.get("executed_pathway") or [])
    if not pathway or pathway[-1] != node_name:
        pathway.append(node_name)
    return pathway


def initial_state(
    prompt: str,
    *,
    budget: Budget | Mapping[str, Any] | None = None,
    request_id: str | None = None,
    force_pathway: list[str] | None = None,
    image: dict[str, Any] | None = None,
    audio: dict[str, Any] | None = None,
) -> GraphState:
    """Build a fully initialized graph state for one request."""

    explicit_budget = isinstance(budget, (Budget, Mapping))
    if isinstance(budget, Budget):
        resolved_budget = budget
    elif isinstance(budget, Mapping):
        resolved_budget = Budget.model_validate(dict(budget))
    else:
        resolved_budget = default_budget()

    return {
        "request_id": request_id or str(uuid.uuid4()),
        "prompt": prompt,
        "budget": resolved_budget,
        "budget_explicit": explicit_budget,
        "force_pathway": list(force_pathway) if force_pathway else None,
        "image": image,
        "audio": audio,
        # Estimator
        "complexity_tier": "easy",
        "complexity_score": 0.0,
        "estimator_signals": {},
        "needs_rag": False,
        "needs_tool": False,
        "needs_verifier": False,
        "tool_choice": None,
        "modality": {"text": True, "vision": False, "audio": False},
        "unsupported_modality": False,
        "missing_attachment": None,
        "router_source": None,
        # Planning / execution
        "target_tier": "small",
        "planned_pathway": [],
        "executed_pathway": [],
        "plan_source": "static",
        "confidence_threshold": routing.default_confidence_threshold,
        # Multimodal context
        "vision_context": "",
        "audio_transcript": "",
        "used_vision": False,
        "used_audio": False,
        # Retrieval
        "retrieved_context": "",
        "retrieval_sources": [],
        "citations": [],
        "used_rag": False,
        # Tools
        "tool_name": None,
        "tool_input": None,
        "tool_result": None,
        "tool_results": [],
        "used_tools": False,
        # LLM response
        "final_response": "",
        "response_tier": None,
        "response_model": None,
        "response_provider": None,
        "answer_logprob": None,
        # Verification / confidence
        "verifier_score": None,
        "verification": None,
        "used_verifier": False,
        "verifier_failed": False,
        "confidence_score": None,
        "confidence_passed": False,
        "confidence_breakdown": {},
        "self_consistency": {},
        "stop_reason": "confidence_met",
        "escalated": False,
        "escalation_count": 0,
        "escalation_reason": None,
        "escalation_history": [],
        "degraded": False,
        "degradation_reasons": [],
        "budget_decision": None,
        "next_action": None,
        # Telemetry
        "node_timings": [],
        "total_latency_ms": 0.0,
        "total_tokens": 0,
        "estimated_cost_usd": 0.0,
        "baseline_cost_usd": 0.0,
        "baseline_latency_ms": 0.0,
        # Error surface
        "error": None,
    }


def escalation_record(
    *,
    from_tier: str,
    to_tier: str,
    reason: str,
    confidence_score: float | None,
    escalation_index: int,
    total_tokens: int,
    estimated_cost_usd: float,
) -> dict[str, Any]:
    """Create a JSON-friendly escalation history entry."""

    record = EscalationRecord(
        from_tier=from_tier,
        to_tier=to_tier,
        reason=reason,
        confidence_score=confidence_score,
        escalation_index=escalation_index,
        tokens_at_hop=total_tokens,
        cost_usd_at_hop=estimated_cost_usd,
    )
    return record.model_dump(mode="json")


__all__ = [
    "GraphState",
    "append_pathway",
    "default_budget",
    "default_latency_budget_ms",
    "escalation_record",
    "initial_state",
    "llm_node_for_tier",
    "next_tier",
    "tier_from_complexity",
    "tier_rank",
]
