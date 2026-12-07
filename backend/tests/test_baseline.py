"""Tests for projected and measured fixed-large baselines."""

from __future__ import annotations

import pytest

import app.core.metrics as metrics
from app.config import baseline, estimate_cost, get_model_config
from app.nodes.models import LLMResult


def test_projected_baseline_uses_configured_large_pricing() -> None:
    result = metrics.projected_baseline("abcd", "abcdefgh")

    assert result.mode == "projected"
    assert result.model == get_model_config(baseline.tier).model
    assert result.prompt_tokens == 1
    assert result.completion_tokens == 2
    assert result.cost_usd == pytest.approx(
        estimate_cost(baseline.tier, 1, 2)
    )
    assert result.latency_ms == pytest.approx(
        get_model_config(baseline.tier).typical_latency_ms
    )


def test_compute_savings_handles_positive_and_zero_baselines() -> None:
    savings = metrics.compute_savings(
        adaptive_cost_usd=0.001,
        baseline_cost_usd=0.004,
        adaptive_latency_ms=100.0,
        baseline_latency_ms=400.0,
    )
    assert savings.cost_savings_usd == pytest.approx(0.003)
    assert savings.cost_savings_pct == pytest.approx(75.0)
    assert savings.latency_savings_ms == pytest.approx(300.0)
    assert savings.latency_savings_pct == pytest.approx(75.0)

    zero = metrics.compute_savings(
        adaptive_cost_usd=0.001,
        baseline_cost_usd=0.0,
        adaptive_latency_ms=100.0,
        baseline_latency_ms=0.0,
    )
    assert zero.cost_savings_pct == 0.0
    assert zero.latency_savings_pct == 0.0


@pytest.mark.asyncio
async def test_measured_baseline_is_cached(monkeypatch) -> None:
    calls: list[str] = []

    async def fake_call_model(tier, messages, **kwargs):
        calls.append(tier)
        return LLMResult(
            text="fixed answer",
            tier=tier,
            model="fake-large",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            cost_usd=0.002,
            latency_ms=123.0,
        )

    monkeypatch.setattr(metrics, "call_model", fake_call_model)
    metrics.clear_baseline_cache()

    first = await metrics.measured_baseline("hello")
    second = await metrics.measured_baseline("hello")

    assert calls == [baseline.tier]
    assert first.mode == "measured"
    assert first.cached is False
    assert second.cached is True
    assert second.cost_usd == pytest.approx(0.002)

    metrics.clear_baseline_cache()
