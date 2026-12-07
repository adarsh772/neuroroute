"""End-to-end tests for the Phase 3 LangGraph workflow."""

from __future__ import annotations

import json

import pytest

import app.core.estimator as estimator
import app.nodes.models as models
import app.nodes.retriever as retriever
import app.nodes.verifier as verifier
from app.graph.workflow import (
    get_graph,
    route_after_augmentation,
    route_after_gate,
    route_after_llm,
    route_after_planner,
    run_workflow,
)
from app.nodes.models import LLMResult
from app.nodes.retriever import RetrievalResult, RetrievedChunk, format_context
from app.schemas.trace import Budget


@pytest.fixture(autouse=True)
def clear_compiled_graph():
    get_graph.cache_clear()
    yield
    get_graph.cache_clear()


def _install_fakes(monkeypatch, calls: list[str]) -> None:
    async def fake_call_model(tier, messages, **kwargs):
        calls.append(tier)
        prompt_text = " ".join(
            str(message.get("content", "")) for message in messages
        )
        lowered = prompt_text.lower()

        if tier == "small":
            text = (
                "I think"
                if "say hi" in lowered
                else "Hello! How can I help you today?"
            )
        elif tier == "medium":
            if "say hi" in lowered:
                text = "I think"
            elif "12 * 3" in prompt_text:
                text = "12 * 3 = 36."
            elif "cap theorem" in lowered:
                text = (
                    "The CAP theorem says a distributed data store can provide "
                    "at most two of consistency, availability, and partition "
                    "tolerance."
                )
            else:
                text = "A concise medium answer."
        elif tier == "large":
            if "chest pain" in lowered:
                text = (
                    "Chest pain requires urgent medical evaluation by a "
                    "clinician."
                )
            else:
                text = "Hello! How can I help you today?"
        else:
            text = json.dumps(
                {
                    "score": 0.95,
                    "verdict": "pass",
                    "issues": [],
                    "critique": "Looks correct.",
                }
            )

        return LLMResult(
            text=text,
            tier=tier,
            model=f"fake-{tier}",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            cost_usd=0.0001,
            latency_ms=1.0,
        )

    async def fake_retrieve(query: str, **kwargs):
        chunk = RetrievedChunk(
            id="cap-theorem",
            title="CAP theorem",
            source="test-kb",
            text=(
                "The CAP theorem states that a distributed data store can "
                "provide at most two of consistency, availability, and "
                "partition tolerance."
            ),
            score=0.9,
        )
        return RetrievalResult(
            chunks=[chunk],
            context=format_context([chunk]),
            top_k=4,
            collection="test",
            latency_ms=1.0,
        )

    monkeypatch.setattr(models, "call_model", fake_call_model)
    monkeypatch.setattr(estimator, "call_model", fake_call_model)
    monkeypatch.setattr(verifier, "call_model", fake_call_model)
    monkeypatch.setattr(retriever, "retrieve", fake_retrieve)
    monkeypatch.setattr(estimator.routing, "classifier_enabled", False)


async def _run(prompt: str, **kwargs):
    return await run_workflow(prompt, **kwargs)


async def test_easy_prompt_uses_small_model_without_verifier(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run("Say hello")

    assert result["target_tier"] == "small"
    assert result["planned_pathway"] == [
        "estimator",
        "small_llm",
        "confidence",
    ]
    assert result["executed_pathway"] == [
        "estimator",
        "small_llm",
        "confidence",
    ]
    assert result["final_response"].startswith("Hello")
    assert result["confidence_passed"] is True
    assert result["escalated"] is False
    assert "verifier" not in calls
    assert result["total_latency_ms"] > 0
    assert result["total_tokens"] > 0
    assert result["estimated_cost_usd"] > 0


async def test_tool_prompt_upgrades_easy_to_medium(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run("Calculate 12 * 3")

    assert result["target_tier"] == "medium"
    assert result["executed_pathway"] == [
        "estimator",
        "tool",
        "medium_llm",
        "confidence",
    ]
    assert result["tool_result"] == "12 * 3 = 36"
    assert "36" in result["final_response"]
    assert result["confidence_passed"] is True
    assert "small_llm" not in result["executed_pathway"]


async def test_rag_prompt_uses_retriever_and_medium(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run(
        "According to the docs, what is the CAP theorem?"
    )

    assert result["target_tier"] == "medium"
    assert result["executed_pathway"] == [
        "estimator",
        "retriever",
        "medium_llm",
        "confidence",
    ]
    assert result["used_rag"] is True
    assert result["retrieval_sources"]
    assert "CAP theorem" in result["final_response"]
    assert result["confidence_passed"] is True


async def test_high_risk_prompt_uses_large_and_verifier(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run(
        "I have chest pain, what medical diagnosis should I consider?"
    )

    assert result["complexity_tier"] == "high_risk"
    assert result["target_tier"] == "large"
    assert result["executed_pathway"] == [
        "estimator",
        "retriever",
        "large_llm",
        "verifier",
        "confidence",
    ]
    assert result["used_verifier"] is True
    assert result["verification"]["verdict"] == "pass"
    assert result["confidence_passed"] is True
    assert "verifier" in calls


async def test_low_confidence_escalates_small_medium_large(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run(
        "Say hi",
        budget=Budget(
            max_latency_ms=10000,
            max_cost_usd=0.05,
            min_confidence=0.8,
        ),
    )

    assert result["escalation_count"] == 2
    assert result["escalated"] is True
    assert result["target_tier"] == "large"
    assert result["response_tier"] == "large"
    assert result["final_response"].startswith("Hello")
    assert result["executed_pathway"] == [
        "estimator",
        "small_llm",
        "confidence",
        "medium_llm",
        "confidence",
        "large_llm",
        "verifier",
        "confidence",
    ]
    assert [entry["to_tier"] for entry in result["escalation_history"]] == [
        "medium",
        "large",
    ]
    assert result["confidence_passed"] is True
    assert result["escalation_reason"] == "confidence_below_threshold"
    assert calls.count("small") == 1
    assert calls.count("medium") == 1
    assert calls.count("large") == 1
    assert calls.count("verifier") == 1


async def test_failed_small_model_escalates_to_medium(monkeypatch) -> None:
    calls: list[str] = []

    async def fake_call_model(tier, messages, **kwargs):
        calls.append(tier)
        if tier == "small":
            raise RuntimeError("litellm.NotFoundError: model unavailable")
        if tier == "verifier":
            return LLMResult(
                text=json.dumps(
                    {
                        "score": 0.95,
                        "verdict": "pass",
                        "issues": [],
                        "critique": "Looks correct.",
                    }
                ),
                tier=tier,
                model="fake-verifier",
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
                cost_usd=0.0001,
                latency_ms=1.0,
            )
        return LLMResult(
            text=(
                "Hello! Here is one helpful tip: break a large task into a "
                "short checklist before you begin."
            ),
            tier=tier,
            model=f"fake-{tier}",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            cost_usd=0.0001,
            latency_ms=1.0,
        )

    monkeypatch.setattr(models, "call_model", fake_call_model)
    monkeypatch.setattr(estimator, "call_model", fake_call_model)
    monkeypatch.setattr(verifier, "call_model", fake_call_model)
    monkeypatch.setattr(estimator.routing, "classifier_enabled", False)

    result = await _run(
        "Say hello and offer one helpful tip.",
        budget=Budget(
            max_latency_ms=3000,
            max_cost_usd=0.05,
            min_confidence=0.8,
        ),
    )

    assert calls.count("small") == 1
    assert calls.count("medium") == 1
    assert result["target_tier"] == "medium"
    assert result["response_tier"] == "medium"
    assert "medium_llm" in result["executed_pathway"]
    assert result["executed_pathway"].index("small_llm") < result[
        "executed_pathway"
    ].index("medium_llm")
    assert result["escalation_count"] == 1
    assert result["escalation_reason"] == "model_failure"
    assert result["degraded"] is False


async def test_budget_exhaustion_finalizes_degraded(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run(
        "Say hi",
        budget=Budget(max_latency_ms=1, max_cost_usd=0.05),
    )

    assert result["degraded"] is True
    assert result["escalation_count"] == 0
    assert result["next_action"] == "finalize"
    assert "latency_budget_exhausted" in result["degradation_reasons"]
    assert "medium_llm" not in result["executed_pathway"]


async def test_unsupported_modality_finalizes_without_llm(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run("Describe this image in detail")

    assert result["unsupported_modality"] is True
    assert result["degraded"] is True
    assert result["executed_pathway"] == ["estimator"]
    assert "image or audio" in result["final_response"]
    assert calls == []


async def test_force_pathway_overrides_planner_tier(monkeypatch) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run(
        "Say hello",
        force_pathway=["estimator", "medium_llm", "confidence"],
    )

    assert result["target_tier"] == "medium"
    assert result["executed_pathway"] == [
        "estimator",
        "medium_llm",
        "confidence",
    ]
    assert "small_llm" not in result["executed_pathway"]


async def test_forced_high_risk_small_path_still_runs_verifier(
    monkeypatch,
) -> None:
    calls: list[str] = []
    _install_fakes(monkeypatch, calls)

    result = await _run(
        "I have chest pain, what medical diagnosis should I consider?",
        force_pathway=["estimator", "small_llm", "confidence"],
    )

    assert result["target_tier"] == "small"
    assert result["executed_pathway"] == [
        "estimator",
        "small_llm",
        "verifier",
        "confidence",
    ]
    assert result["used_verifier"] is True


def test_routing_helpers_choose_expected_nodes() -> None:
    assert route_after_planner({"next_action": "finalize"}) == "finalize"
    assert route_after_planner({"needs_rag": True}) == "retriever"
    assert (
        route_after_planner({"needs_tool": True, "target_tier": "medium"})
        == "tool"
    )
    assert route_after_planner({"target_tier": "large"}) == "large_llm"

    assert route_after_augmentation({"needs_tool": True}) == "tool"
    assert (
        route_after_augmentation({"target_tier": "medium"}) == "medium_llm"
    )

    assert route_after_llm({"needs_verifier": True}) == "verifier"
    assert route_after_llm({"needs_verifier": False}) == "confidence"

    assert route_after_gate({"next_action": "large_llm"}) == "large_llm"
    assert route_after_gate({"next_action": "medium_llm"}) == "medium_llm"
    assert route_after_gate({"next_action": "finalize"}) == "finalize"
