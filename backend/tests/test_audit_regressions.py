"""Regression coverage for routing, budget, RAG, health, and degraded runs."""

from __future__ import annotations

import time
import uuid
from types import SimpleNamespace

import pytest

from app.api import health as health_module
from app.api.health import build_health_response
from app.config import routing
from app.graph.confidence import compute_confidence
from app.graph.nodes import planner_node
from app.graph.state import default_latency_budget_ms, initial_state
from app.nodes import models as models_module
from app.nodes.retriever import _snippet
from app.nodes.verifier import verifier_node
from app.schemas.trace import Budget
from app.services.inference import _dedupe_strings, record_from_state


def test_degradation_reasons_are_deduplicated() -> None:
    assert _dedupe_strings(
        ["empty_response", "model_failure", "model_failure", "empty_response"]
    ) == ["empty_response", "model_failure"]
    assert _dedupe_strings(None) == []


def test_trace_record_deduplicates_degradation_reasons() -> None:
    record = record_from_state(
        {
            "prompt": "hello",
            "final_response": "hi",
            "degraded": True,
            "degradation_reasons": [
                "empty_response",
                "model_failure",
                "model_failure",
            ],
        },
        trace_id=uuid.uuid4(),
    )
    assert record.degradation_reasons == ["empty_response", "model_failure"]


def test_default_latency_scales_by_complexity() -> None:
    assert default_latency_budget_ms("easy", "small") == (
        routing.default_latency_ms_easy
    )
    assert default_latency_budget_ms("moderate", "medium") == (
        routing.default_latency_ms_moderate
    )
    assert default_latency_budget_ms("high_risk", "large") == (
        routing.default_latency_ms_high_risk
    )
    assert default_latency_budget_ms("easy", "small", needs_verifier=True) >= (
        routing.default_latency_ms_moderate
    )


@pytest.mark.asyncio
async def test_planner_scales_only_implicit_budgets() -> None:
    implicit = initial_state("Explain HTTP caching.")
    implicit["complexity_tier"] = "moderate"
    updates = await planner_node(implicit)
    assert updates["budget"].max_latency_ms == routing.default_latency_ms_moderate

    explicit = initial_state(
        "Explain HTTP caching.",
        budget=Budget(
            max_latency_ms=7000,
            max_cost_usd=0.05,
            min_confidence=0.8,
        ),
    )
    explicit["complexity_tier"] = "moderate"
    explicit_updates = await planner_node(explicit)
    assert "budget" not in explicit_updates


def test_blank_answer_scores_zero_and_drops_citations() -> None:
    result = compute_confidence(
        {
            "final_response": "",
            "error": "model returned zero tokens",
            "verification": {
                "skipped": True,
                "parsed": False,
                "score": 0.0,
                "verdict": "uncertain",
            },
            "verifier_score": 0.0,
            "needs_verifier": True,
            "citations": [{"title": "unused", "snippet": "unused"}],
        }
    )
    assert result.score == 0.0
    assert result.structural_score == 0.0
    assert result.grounding_bonus == 0.0
    assert result.verifier_failed is False
    assert result.degraded is True


@pytest.mark.asyncio
async def test_failed_llm_clears_previous_answer(monkeypatch) -> None:
    async def failing_call(*args, **kwargs):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(models_module, "call_model", failing_call)
    state = initial_state("previous answer test")
    state["final_response"] = "stale answer from a prior tier"
    updates = await models_module._run_llm_node(
        state,
        tier="medium",
        node_name="medium_llm",
    )
    assert updates["final_response"] == ""
    assert updates["error"] == "provider unavailable"
    assert updates["node_timings"][0].status == "error"


@pytest.mark.asyncio
async def test_verifier_is_skipped_for_blank_answer() -> None:
    state = initial_state("")
    state["final_response"] = ""
    state["needs_verifier"] = True
    updates = await verifier_node(state)
    assert updates["verification"]["skipped"] is True
    assert updates["node_timings"][0].status == "skipped"
    assert updates["used_verifier"] is False


def test_retriever_snippet_truncates_on_word_boundary() -> None:
    text = " ".join(["word"] * 100)
    snippet = _snippet(text, limit=40)
    assert snippet.endswith("...")
    assert len(snippet) <= 43
    assert not snippet[:-3].endswith("wor")


def test_relative_ollama_url_falls_back_to_localhost(monkeypatch) -> None:
    monkeypatch.setattr(health_module.settings, "ollama_api_base", "/api")
    assert health_module._resolve_ollama_base_url() == "http://localhost:11434"
    monkeypatch.setattr(health_module.settings, "ollama_api_base", "")
    assert health_module._resolve_ollama_base_url() == "http://localhost:11434"
    monkeypatch.setattr(health_module.settings, "ollama_api_base", "localhost:11434")
    assert health_module._resolve_ollama_base_url() == "http://localhost:11434"


@pytest.mark.asyncio
async def test_configured_unreachable_ollama_degrades_health(monkeypatch) -> None:
    async def fake_ping() -> bool:
        return True

    async def fake_ollama() -> dict[str, object]:
        return {
            "reachable": False,
            "models": [],
            "latency_ms": 0.5,
            "error": "connection refused",
        }

    monkeypatch.setattr(health_module, "ping_database", fake_ping)
    monkeypatch.setattr(health_module, "get_ollama_status", fake_ollama)
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": True, "gemini": False, "openrouter": False},
    )
    monkeypatch.setattr(
        health_module.settings,
        "ollama_api_base",
        "http://localhost:11434",
    )
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(started_at=time.monotonic()))
    )
    response = await build_health_response(request)
    assert response.status == "degraded"
    assert response.ollama["status"] == "unreachable"
    assert response.providers["ollama"].configured is True
