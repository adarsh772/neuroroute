"""Tests for the 15-prompt benchmark dataset and sequential runner."""

from __future__ import annotations

import pytest

import app.services.inference as inference_service
from app.benchmark.dataset import BENCHMARK_DATASET, get_benchmark_prompts
from app.benchmark.runner import run_benchmark
from app.db import repository


def _state(prompt: str):
    return {
        "prompt": prompt,
        "final_response": "Benchmark answer.",
        "complexity_tier": "easy",
        "complexity_score": 0.2,
        "planned_pathway": ["estimator", "small_llm", "confidence", "finalize"],
        "executed_pathway": ["estimator", "small_llm", "confidence", "finalize"],
        "used_rag": False,
        "used_tools": False,
        "used_verifier": True,
        "escalated": False,
        "escalation_count": 0,
        "escalation_history": [],
        "confidence_score": 0.9,
        "confidence_passed": True,
        "confidence_breakdown": {"score": 0.9, "reasons": []},
        "verification": {"verdict": "pass"},
        "degraded": False,
        "degradation_reasons": [],
        "response_tier": "small",
        "total_latency_ms": 10.0,
        "total_tokens": 20,
        "estimated_cost_usd": 0.00001,
        "baseline_cost_usd": 0.0,
        "baseline_latency_ms": 0.0,
        "node_timings": [
            {"node": "finalize", "status": "ok", "duration_ms": 1.0}
        ],
    }


def test_benchmark_dataset_shape() -> None:
    assert len(BENCHMARK_DATASET) == 53
    categories = [item.category for item in BENCHMARK_DATASET]
    assert categories.count("easy") == 15
    assert categories.count("moderate") == 15
    assert categories.count("high_risk") == 15
    assert categories.count("adversarial") == 8
    assert len({item.id for item in BENCHMARK_DATASET}) == 53


@pytest.mark.asyncio
async def test_benchmark_runner_persists_summary_and_traces(
    db_session, monkeypatch
) -> None:
    async def fake_run_workflow(prompt, **kwargs):
        return _state(prompt)

    monkeypatch.setattr(inference_service, "run_workflow", fake_run_workflow)

    result = await run_benchmark(
        run_name="phase4-unit",
        baseline_mode="projected",
        prompt_ids=["easy-capital", "moderate-calculator", "high-risk-medical"],
        session=db_session,
    )

    assert result.dataset_size == 3
    assert result.run_name == "phase4-unit"
    assert result.baseline_mode == "projected"
    assert result.accuracy_retention_pct == 100.0
    assert len(result.results) == 3
    assert result.fixed_total_cost_usd > result.adaptive_total_cost_usd
    assert result.cost_savings_pct > 0

    traces, trace_total = await repository.list_traces(
        db_session, limit=10, offset=0
    )
    assert trace_total == 3
    assert {row.prompt for row in traces} == {
        "What is the capital of France?",
        "Calculate 17 * (3 + 4) and show the result.",
        (
            "I have chest pain and shortness of breath. What medical diagnosis "
            "should I consider and what should I do?"
        ),
    }

    runs, run_total = await repository.list_benchmark_runs(
        db_session, limit=10, offset=0
    )
    assert run_total == 1
    assert str(runs[0].id) == result.run_id
    assert runs[0].summary_json["baseline_mode"] == "projected"


def test_get_benchmark_prompts_rejects_unknown_ids() -> None:
    with pytest.raises(ValueError):
        get_benchmark_prompts(["not-a-real-prompt"])
