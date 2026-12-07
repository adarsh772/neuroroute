"""Tests for the complexity estimator."""

from __future__ import annotations

import asyncio
import json

import pytest

import app.core.estimator as estimator
from app.core.estimator import (
    estimate,
    estimator_node,
    parse_classifier_output,
)
from app.nodes.models import LLMResult


def _llm_result(text: str) -> LLMResult:
    return LLMResult(
        text=text,
        tier="small",
        model="fake-small",
        prompt_tokens=5,
        completion_tokens=3,
        total_tokens=8,
        cost_usd=0.00001,
        latency_ms=1.0,
    )


async def test_easy_greeting_is_easy() -> None:
    result = await estimate("Hello there, how are you?", use_classifier="never")
    assert result.complexity_tier == "easy"
    assert result.complexity_score < 0.3
    assert result.needs_rag is False
    assert result.needs_tool is False
    assert result.needs_verifier is False
    assert result.classifier_used is False


async def test_documentation_query_needs_rag() -> None:
    result = await estimate(
        "According to the internal documentation and runbook, what is our policy for API rate limits?",
        use_classifier="never",
    )
    assert result.needs_rag is True
    assert result.complexity_tier in {"moderate", "high_risk"}


async def test_math_query_needs_tool() -> None:
    result = await estimate(
        "Calculate sqrt(144) + 3 * 7",
        use_classifier="never",
    )
    assert result.needs_tool is True


async def test_high_risk_query_forces_verification_and_rag() -> None:
    result = await estimate(
        "I have chest pain and need dosage advice for my patient",
        use_classifier="never",
    )
    assert result.complexity_tier == "high_risk"
    assert result.complexity_score >= 0.85
    assert result.needs_rag is True
    assert result.needs_verifier is True


async def test_modality_flags() -> None:
    result = await estimate(
        "Describe this image and transcribe the audio",
        use_classifier="never",
    )
    assert result.modality.text is True
    assert result.modality.vision is True
    assert result.modality.audio is True
    assert result.unsupported_modality is True


async def test_classifier_can_override_ambiguous_result(monkeypatch) -> None:
    verdict = {
        "tier": "high_risk",
        "needs_rag": True,
        "needs_tool": False,
        "needs_verifier": True,
        "confidence": 0.9,
        "reason": "ambiguous",
    }

    async def fake_call_model(*args, **kwargs):
        return _llm_result(json.dumps(verdict))

    monkeypatch.setattr(estimator, "call_model", fake_call_model)

    result = await estimate("Tell me something", use_classifier="always")

    assert result.classifier_used is True
    assert result.complexity_tier == "high_risk"
    assert result.needs_rag is True
    assert result.needs_verifier is True
    assert result.signals["classifier_usage"]["total_tokens"] == 8


async def test_classifier_timeout_falls_back_to_heuristic(monkeypatch) -> None:
    async def fake_call_model(*args, **kwargs):
        raise asyncio.TimeoutError()

    monkeypatch.setattr(estimator, "call_model", fake_call_model)

    result = await estimate("Tell me something", use_classifier="always")

    assert result.classifier_used is False
    assert result.signals["classifier_used"] is False
    assert result.complexity_tier in {"easy", "moderate", "high_risk"}


async def test_classifier_invalid_json_falls_back(monkeypatch) -> None:
    async def fake_call_model(*args, **kwargs):
        return _llm_result("not json at all")

    monkeypatch.setattr(estimator, "call_model", fake_call_model)

    result = await estimate("Tell me something", use_classifier="always")
    assert result.classifier_used is False


def test_parse_classifier_output_accepts_fences() -> None:
    text = "```json\n" + json.dumps(
        {
            "tier": "moderate",
            "needs_rag": True,
            "needs_tool": False,
            "needs_verifier": False,
            "confidence": 0.7,
            "reason": "docs",
        }
    ) + "\n```"
    verdict = parse_classifier_output(text)
    assert verdict.tier == "moderate"
    assert verdict.needs_rag is True


def test_parse_classifier_output_rejects_non_json() -> None:
    with pytest.raises(ValueError):
        parse_classifier_output("nope")


async def test_estimator_node_writes_state_and_timing() -> None:
    state = {"prompt": "Hello there, how are you?"}
    updates = await estimator_node(state)

    assert updates["complexity_tier"] == "easy"
    assert updates["needs_rag"] is False
    assert updates["needs_tool"] is False
    assert updates["needs_verifier"] is False
    assert updates["modality"]["text"] is True
    assert len(updates["node_timings"]) == 1
    timing = updates["node_timings"][0]
    assert timing.node == "estimator"
    assert timing.status == "ok"
    assert timing.duration_ms >= 0
    assert updates["error"] is None


async def test_estimator_node_records_classifier_usage(monkeypatch) -> None:
    verdict = {
        "tier": "moderate",
        "needs_rag": True,
        "needs_tool": False,
        "needs_verifier": False,
        "confidence": 0.8,
        "reason": "docs",
    }

    async def fake_call_model(*args, **kwargs):
        return _llm_result(json.dumps(verdict))

    monkeypatch.setattr(estimator, "call_model", fake_call_model)

    # This prompt is near the easy/moderate boundary, so auto mode calls the
    # small-model tie-breaker.
    state = {
        "prompt": "What does the internal manual say?",
        "total_tokens": 100,
        "estimated_cost_usd": 0.001,
    }
    updates = await estimator_node(state)
    timing = updates["node_timings"][0]
    assert timing.model == "fake-small"
    assert timing.total_tokens == 8
    assert timing.tier == "small"
    assert updates["total_tokens"] == 108
    assert updates["estimated_cost_usd"] > 0.001
