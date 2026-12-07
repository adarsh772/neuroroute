"""Accuracy scoring and calibration-report tests."""

from __future__ import annotations

import pytest

import app.benchmark.scoring as scoring
from app.benchmark.dataset import BenchmarkPrompt
from app.config import benchmark as benchmark_config
from app.nodes.models import LLMResult


def _prompt() -> BenchmarkPrompt:
    return BenchmarkPrompt(
        id="unit-prompt",
        category="easy",
        split="core",
        prompt="What is the capital of France?",
        expected_tier="easy",
        expected_keywords=["Paris", "France"],
        reference_answer="The capital of France is Paris.",
        rubric="Must mention Paris.",
    )


def test_keyword_score_matches_case_spacing_and_stems() -> None:
    score, matched, missing = scoring.keyword_score(
        "The capital of france is PARIS.", ["Paris", "France"]
    )
    assert score == 1.0
    assert matched == ["Paris", "France"]
    assert missing == []

    score, matched, missing = scoring.keyword_score("Rome is nice", ["Paris"])
    assert score == 0.0
    assert matched == []
    assert missing == ["Paris"]

    # Stemming lets "computed" satisfy "compute".
    assert scoring.keyword_score("computed value", ["compute"])[0] == 1.0

    # A phrase with spaces is matched with spaces removed ("O(n log n)").
    assert scoring.keyword_score("complexity is O(nlogn)", ["O(n log n)"])[0] == 1.0


def test_keyword_score_without_expectations_is_perfect() -> None:
    assert scoring.keyword_score("anything", []) == (1.0, [], [])


def test_parse_judge_output_handles_fences_and_clamps() -> None:
    assert scoring.parse_judge_output('```json\n{"score": 0.8, "rationale": "ok"}\n```') == (
        0.8,
        "ok",
    )
    assert scoring.parse_judge_output('{"score": 4}')[0] == 1.0
    assert scoring.parse_judge_output('{"score": -2}')[0] == 0.0
    with pytest.raises(ValueError):
        scoring.parse_judge_output("no json here")


@pytest.mark.asyncio
async def test_judge_disabled_falls_back_to_keyword(monkeypatch) -> None:
    monkeypatch.setattr(benchmark_config, "judge_enabled", False)
    result = await scoring.llm_judge_score(
        _prompt(), "The capital of France is Paris.", keyword_fallback=0.75
    )
    assert result.available is False
    assert result.fallback is True
    assert result.score == 0.75


@pytest.mark.asyncio
async def test_judge_uses_model_output(monkeypatch) -> None:
    monkeypatch.setattr(benchmark_config, "judge_enabled", True)

    async def fake_call_model(*args, **kwargs):
        return LLMResult(
            text='{"score": 0.9, "rationale": "correct"}',
            tier="verifier",
            model="judge-model",
        )

    monkeypatch.setattr(scoring, "call_model", fake_call_model)
    result = await scoring.llm_judge_score(
        _prompt(), "Paris", keyword_fallback=0.1
    )
    assert result.available is True
    assert result.fallback is False
    assert result.score == 0.9
    assert result.rationale == "correct"
    assert result.model == "judge-model"


@pytest.mark.asyncio
async def test_judge_failure_falls_back_and_never_raises(monkeypatch) -> None:
    monkeypatch.setattr(benchmark_config, "judge_enabled", True)

    async def broken_call_model(*args, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(scoring, "call_model", broken_call_model)
    result = await scoring.llm_judge_score(
        _prompt(), "Paris", keyword_fallback=0.5
    )
    assert result.available is False
    assert result.fallback is True
    assert result.score == 0.5
    assert "keyword fallback" in result.rationale


@pytest.mark.asyncio
async def test_score_answer_combines_keyword_and_judge(monkeypatch) -> None:
    monkeypatch.setattr(benchmark_config, "judge_enabled", True)

    async def fake_call_model(*args, **kwargs):
        return LLMResult(
            text='{"score": 1.0, "rationale": "correct"}',
            tier="verifier",
            model="judge-model",
        )

    monkeypatch.setattr(scoring, "call_model", fake_call_model)
    result = await scoring.score_answer(_prompt(), "Paris")
    assert result.keyword == 0.5
    assert result.judge == 1.0
    assert result.combined == 0.75
    assert result.judge_available is True
    assert result.matched_keywords == ["Paris"]
    assert result.missing_keywords == ["France"]


def test_calibration_report_bins_and_ece() -> None:
    report = scoring.calibration_report(
        [(0.9, 1.0), (0.9, 1.0), (0.2, 0.0)], bins=10
    )
    assert report["count"] == 3
    assert len(report["bins"]) == 10
    # |0.9-1.0| * 2/3 + |0.2-0.0| * 1/3 == 0.1333
    assert report["ece"] == pytest.approx(0.1333, abs=1e-4)
    top_bin = report["bins"][9]
    assert top_bin["count"] == 2
    assert top_bin["avg_confidence"] == pytest.approx(0.9)


def test_calibration_report_empty() -> None:
    assert scoring.calibration_report([]) == {
        "ece": 0.0,
        "bins": [],
        "count": 0,
    }
