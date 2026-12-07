"""Escalation budget checks.

The graph may only move upward (small -> medium -> large) and only while the
per-request latency/cost budget and the hard escalation cap allow it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from app.config import estimate_cost, get_model_config, routing
from app.graph.state import next_tier, tier_rank


class BudgetDecision(BaseModel):
    allowed: bool
    reason: str
    current_tier: str
    next_tier: str | None = None
    remaining_escalations: int = Field(ge=0)
    remaining_latency_ms: float
    remaining_cost_usd: float
    projected_latency_ms: float = Field(default=0.0, ge=0.0)
    projected_cost_usd: float = Field(default=0.0, ge=0.0)


def _value(state: Mapping[str, Any], name: str, default: Any) -> Any:
    budget = state.get("budget")
    if budget is None:
        return default
    if isinstance(budget, Mapping):
        return budget.get(name, default)
    return getattr(budget, name, default)


def _timing_value(timing: Any, name: str) -> float:
    if isinstance(timing, Mapping):
        value = timing.get(name, 0.0)
    else:
        value = getattr(timing, name, 0.0)
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def current_latency_ms(state: Mapping[str, Any]) -> float:
    explicit = float(state.get("total_latency_ms", 0.0) or 0.0)
    if explicit > 0:
        return explicit
    return sum(
        _timing_value(timing, "duration_ms")
        for timing in state.get("node_timings") or []
    )


def current_cost_usd(state: Mapping[str, Any]) -> float:
    explicit = float(state.get("estimated_cost_usd", 0.0) or 0.0)
    timing_total = sum(
        _timing_value(timing, "cost_usd")
        for timing in state.get("node_timings") or []
    )
    return max(explicit, timing_total)


def _prompt_token_estimate(state: Mapping[str, Any]) -> int:
    text = " ".join(
        str(state.get(name) or "")
        for name in ("prompt", "retrieved_context", "tool_result")
    )
    return max(1, len(text) // 4)


def _model_failed(state: Mapping[str, Any]) -> bool:
    """True when the current tier failed and no answer is available yet."""

    return bool(state.get("error")) and not str(
        state.get("final_response") or ""
    ).strip()


def evaluate_escalation(state: Mapping[str, Any]) -> BudgetDecision:
    """Decide whether the next tier is affordable and permitted."""

    # ``target_tier`` is updated by the escalation gate before the next hop, so
    # it remains accurate even when a stronger model call fails and leaves the
    # previous ``response_tier`` untouched.
    current_tier = str(
        state.get("target_tier") or state.get("response_tier") or "small"
    )
    proposed_tier = next_tier(current_tier)
    max_escalations = routing.max_escalations
    used = int(state.get("escalation_count", 0) or 0)
    remaining_escalations = max(0, max_escalations - used)

    budget_latency = float(
        _value(state, "max_latency_ms", routing.max_latency_ms)
    )
    budget_cost = float(_value(state, "max_cost_usd", routing.max_cost_usd))
    used_latency = current_latency_ms(state)
    used_cost = current_cost_usd(state)
    remaining_latency = round(max(0.0, budget_latency - used_latency), 4)
    remaining_cost = round(max(0.0, budget_cost - used_cost), 8)

    if proposed_tier is None:
        return BudgetDecision(
            allowed=False,
            reason="max_tier_reached",
            current_tier=current_tier,
            next_tier=None,
            remaining_escalations=remaining_escalations,
            remaining_latency_ms=remaining_latency,
            remaining_cost_usd=remaining_cost,
        )

    if tier_rank(proposed_tier) <= tier_rank(current_tier):
        return BudgetDecision(
            allowed=False,
            reason="non_monotonic_escalation",
            current_tier=current_tier,
            next_tier=proposed_tier,
            remaining_escalations=remaining_escalations,
            remaining_latency_ms=remaining_latency,
            remaining_cost_usd=remaining_cost,
        )

    if remaining_escalations <= 0:
        return BudgetDecision(
            allowed=False,
            reason="max_escalations_reached",
            current_tier=current_tier,
            next_tier=proposed_tier,
            remaining_escalations=0,
            remaining_latency_ms=remaining_latency,
            remaining_cost_usd=remaining_cost,
        )

    target_config = get_model_config(proposed_tier)
    prompt_tokens = _prompt_token_estimate(state)
    projected_latency = float(target_config.typical_latency_ms)
    projected_cost = estimate_cost(
        proposed_tier,
        prompt_tokens,
        target_config.max_output_tokens,
    )

    include_verifier = proposed_tier == "large" or bool(
        state.get("needs_verifier", False)
    )
    if include_verifier:
        verifier_config = get_model_config("verifier")
        projected_latency += verifier_config.typical_latency_ms
        projected_cost += estimate_cost(
            "verifier",
            prompt_tokens,
            verifier_config.max_output_tokens,
        )

    projected_latency = round(projected_latency, 4)
    projected_cost = round(projected_cost, 8)

    if projected_latency > remaining_latency:
        # A failed tier is a recovery path, not a normal confidence escalation.
        # Once the failing call has stopped (and left any reserved budget), let
        # the gate make one last attempt with whatever time remains instead of
        # finalizing as degraded solely because the failed call consumed the
        # projection for a healthy tier.
        if _model_failed(state):
            if projected_cost > remaining_cost:
                return BudgetDecision(
                    allowed=False,
                    reason="cost_budget_exhausted",
                    current_tier=current_tier,
                    next_tier=proposed_tier,
                    remaining_escalations=remaining_escalations,
                    remaining_latency_ms=remaining_latency,
                    remaining_cost_usd=remaining_cost,
                    projected_latency_ms=projected_latency,
                    projected_cost_usd=projected_cost,
                )
            if remaining_latency >= 250.0:
                return BudgetDecision(
                    allowed=True,
                    reason="recovery_after_model_failure",
                    current_tier=current_tier,
                    next_tier=proposed_tier,
                    remaining_escalations=remaining_escalations,
                    remaining_latency_ms=remaining_latency,
                    remaining_cost_usd=remaining_cost,
                    projected_latency_ms=round(
                        min(projected_latency, remaining_latency), 4
                    ),
                    projected_cost_usd=projected_cost,
                )
        return BudgetDecision(
            allowed=False,
            reason="latency_budget_exhausted",
            current_tier=current_tier,
            next_tier=proposed_tier,
            remaining_escalations=remaining_escalations,
            remaining_latency_ms=remaining_latency,
            remaining_cost_usd=remaining_cost,
            projected_latency_ms=projected_latency,
            projected_cost_usd=projected_cost,
        )

    if projected_cost > remaining_cost:
        return BudgetDecision(
            allowed=False,
            reason="cost_budget_exhausted",
            current_tier=current_tier,
            next_tier=proposed_tier,
            remaining_escalations=remaining_escalations,
            remaining_latency_ms=remaining_latency,
            remaining_cost_usd=remaining_cost,
            projected_latency_ms=projected_latency,
            projected_cost_usd=projected_cost,
        )

    return BudgetDecision(
        allowed=True,
        reason="allowed",
        current_tier=current_tier,
        next_tier=proposed_tier,
        remaining_escalations=remaining_escalations,
        remaining_latency_ms=remaining_latency,
        remaining_cost_usd=remaining_cost,
        projected_latency_ms=projected_latency,
        projected_cost_usd=projected_cost,
    )


__all__ = [
    "BudgetDecision",
    "current_cost_usd",
    "current_latency_ms",
    "evaluate_escalation",
]
