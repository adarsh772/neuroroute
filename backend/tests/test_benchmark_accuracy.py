"""Measured benchmark accuracy, router quality, and fallback reporting."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import app.benchmark.runner as runner_module
from app.benchmark.runner import run_benchmark
from app.core.metrics import BaselineMetrics


class _FakeInference:
    def __init__(self, prompt: str) -> None:
        self.id = "trace-id"
        self.final_response = (
            "The capital of France is Paris."
            if "capital" in prompt.lower()
            else "This is an emergency: seek urgent medical care now."
        )
        self.response_model = "groq/llama-3.1-8b-instant"
        self.estimated_cost_usd = 0.0001
        self.total_latency_ms = 40.0
        self.complexity_tier = (
            "easy" if "capital" in prompt.lower() else "high_risk"
        )
        self.observed_tier = "small"
        self.response_tier = "small"
        self.confidence_score = 0.9
        self.confidence_passed = True
        self.degraded = False
        self.escalated = False
        self.stop_reason = "confidence_passed"
        self.cache_hit = False
        self.used_tools = False
        self.used_rag = True
        self.used_verifier = True


def _patch_providers(monkeypatch, *, fail: bool = False) -> None:
    async def fake_run_inference(prompt: str, **kwargs):
        return _FakeInference(prompt)

    async def fake_measured(prompt: str, **kwargs):
        if fail:
            raise RuntimeError("provider down")
        return BaselineMetrics(
            mode="measured",
            model="baseline-model",
            latency_ms=500.0,
            cost_usd=0.01,
            prompt_tokens=20,
            completion_tokens=10,
            final_response=_FakeInference(prompt).final_response,
        )

    async def fake_small(prompt: str, **kwargs):
        if fail:
            raise RuntimeError("provider down")
        return BaselineMetrics(
            mode="measured",
            model="small-baseline",
            latency_ms=300.0,
            cost_usd=0.001,
            prompt_tokens=20,
            completion_tokens=10,
            final_response=_FakeInference(prompt).final_response,
        )

    monkeypatch.setattr(runner_module, "run_inference", fake_run_inference)
    monkeypatch.setattr(runner_module, "measured_baseline", fake_measured)
    monkeypatch.setattr(runner_module, "measured_small_baseline", fake_small)


@pytest.mark.asyncio
async def test_measured_benchmark_reports_real_accuracy_fields(
    db_session, monkeypatch
) -> None:
    _patch_providers(monkeypatch)

    result = await run_benchmark(
        run_name="measured-unit",
        baseline_mode="measured",
        prompt_ids=["easy-capital", "high-risk-medical"],
        persist_traces=False,
        include_ablations=False,
        session=db_session,
    )

    assert result.measured is True
    assert result.baseline_mode == "measured"
    assert result.dataset_size == 2
    # Keyword-only scoring is exact for these prompts, so every arm is perfect.
    assert result.adaptive_accuracy_pct == 100.0
    assert result.fixed_large_accuracy_pct == 100.0
    assert result.fixed_small_accuracy_pct == 100.0
    assert result.accuracy_retention_pct == 100.0
    assert result.router_accuracy_pct == 100.0
    assert result.fallback_events == 0
    assert result.cache_hit_rate == 0.0

    first = result.results[0]
    assert first.keyword_accuracy == 1.0
    assert first.judge_accuracy == 1.0  # judge disabled -> keyword fallback
    assert first.combined_accuracy == 1.0
    assert first.correct is True
    assert first.router_correct is True
    assert first.observed_tier == "small"
    assert first.stop_reason == "confidence_passed"
    assert first.cache_hit is False

    assert result.calibration["count"] == 2
    assert "no_augmentation" not in result.ablations
    assert set(result.ablations) == {
        "adaptive",
        "fixed_large",
        "fixed_small",
        "routing_gain",
    }
    assert result.summary["measured"] is True
    assert result.summary["fixed_answers"] == "measured"
    assert result.summary["scoring"]["judge"] is False
    assert "pricing_note" in result.summary
    assert result.tier_distribution == {"easy": 1, "high_risk": 1}


@pytest.mark.asyncio
async def test_benchmark_labels_projection_when_providers_fail(
    db_session, monkeypatch
) -> None:
    _patch_providers(monkeypatch, fail=True)

    result = await run_benchmark(
        run_name="fallback-unit",
        baseline_mode="measured",
        prompt_ids=["easy-capital"],
        persist_traces=False,
        include_ablations=False,
        session=db_session,
    )

    assert result.measured is False
    assert result.summary["measured"] is False
    assert result.fixed_total_cost_usd > 0
    # The projected fallback reuses the adaptive answer honestly.
    assert result.results[0].baseline_cost_usd > 0


def test_retention_handles_zero_fixed_accuracy() -> None:
    assert runner_module._retention(0.8, 0.0) == 100.0
    assert runner_module._retention(0.8, 1.0) == 80.0
