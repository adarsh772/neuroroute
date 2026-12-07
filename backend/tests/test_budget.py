"""Phase 3 escalation budget tests."""

from __future__ import annotations

import pytest

from app.config import estimate_cost
from app.graph.budget import (
    current_cost_usd,
    current_latency_ms,
    evaluate_escalation,
)
from app.graph.telemetry import summarize_timings
from app.schemas.trace import Budget, NodeTiming


def _state(**overrides):
    state = {
        "target_tier": "small",
        "response_tier": None,
        "escalation_count": 0,
        "budget": Budget(max_latency_ms=10000, max_cost_usd=0.05),
        "prompt": "hi",
        "retrieved_context": "",
        "tool_result": None,
        "needs_verifier": False,
        "total_latency_ms": 0.0,
        "estimated_cost_usd": 0.0,
        "node_timings": [],
    }
    state.update(overrides)
    return state


def test_small_to_medium_escalation_is_allowed() -> None:
    decision = evaluate_escalation(_state())
    assert decision.allowed is True
    assert decision.reason == "allowed"
    assert decision.current_tier == "small"
    assert decision.next_tier == "medium"
    assert decision.projected_latency_ms == pytest.approx(600.0)
    assert decision.projected_cost_usd == pytest.approx(
        estimate_cost("medium", 1, 1024)
    )


def test_large_tier_cannot_escalate() -> None:
    decision = evaluate_escalation(_state(target_tier="large"))
    assert decision.allowed is False
    assert decision.reason == "max_tier_reached"
    assert decision.next_tier is None


def test_escalation_cap_is_enforced() -> None:
    decision = evaluate_escalation(_state(escalation_count=2))
    assert decision.allowed is False
    assert decision.reason == "max_escalations_reached"
    assert decision.remaining_escalations == 0


def test_latency_budget_blocks_escalation() -> None:
    decision = evaluate_escalation(
        _state(budget=Budget(max_latency_ms=500, max_cost_usd=0.05))
    )
    assert decision.allowed is False
    assert decision.reason == "latency_budget_exhausted"
    assert decision.projected_latency_ms == pytest.approx(600.0)


def test_model_failure_can_use_remaining_budget_for_recovery() -> None:
    decision = evaluate_escalation(
        _state(
            budget=Budget(max_latency_ms=3000, max_cost_usd=0.05),
            error="litellm.NotFoundError: model unavailable",
            final_response="",
            node_timings=[
                NodeTiming(
                    node="small_llm",
                    status="error",
                    duration_ms=2700,
                )
            ],
        )
    )

    assert decision.allowed is True
    assert decision.reason == "recovery_after_model_failure"
    assert decision.next_tier == "medium"
    assert decision.projected_latency_ms <= decision.remaining_latency_ms


def test_cost_budget_blocks_escalation() -> None:
    decision = evaluate_escalation(
        _state(budget=Budget(max_latency_ms=10000, max_cost_usd=0.0001))
    )
    assert decision.allowed is False
    assert decision.reason == "cost_budget_exhausted"


def test_escalating_to_large_projects_verifier_cost_and_latency() -> None:
    decision = evaluate_escalation(
        _state(
            target_tier="medium",
            budget=Budget(max_latency_ms=6000, max_cost_usd=0.05),
        )
    )
    assert decision.allowed is True
    assert decision.next_tier == "large"
    assert decision.projected_latency_ms == pytest.approx(5000.0)
    assert decision.projected_cost_usd == pytest.approx(
        estimate_cost("large", 1, 1536) + estimate_cost("verifier", 1, 512)
    )


def test_verifier_projection_can_exhaust_latency_budget() -> None:
    decision = evaluate_escalation(
        _state(
            target_tier="medium",
            budget=Budget(max_latency_ms=4999, max_cost_usd=0.05),
        )
    )
    assert decision.allowed is False
    assert decision.reason == "latency_budget_exhausted"
    assert decision.projected_latency_ms == pytest.approx(5000.0)


def test_current_totals_fall_back_to_timing_records() -> None:
    timings = [
        NodeTiming(node="estimator", status="ok", duration_ms=10, cost_usd=0.001),
        NodeTiming(node="small_llm", status="ok", duration_ms=20, cost_usd=0.002),
    ]
    state = _state(node_timings=timings)
    assert current_latency_ms(state) == pytest.approx(30.0)
    assert current_cost_usd(state) == pytest.approx(0.003)

    summary = summarize_timings(timings)
    assert summary.total_latency_ms == pytest.approx(30.0)
    assert summary.estimated_cost_usd == pytest.approx(0.003)
    assert summary.node_count == 2
