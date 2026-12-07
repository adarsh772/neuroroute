"""Tests for the LiteLLM gateway and LLM node wrappers."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

import app.nodes.models as models
from app.config import MODEL_TIERS, estimate_cost
from app.nodes.models import (
    LLMResult,
    ModelCallError,
    build_messages,
    call_model,
    compute_node_timeout_s,
    large_llm_node,
    medium_llm_node,
    small_llm_node,
)


class FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = FakeMessage(content)
        self.finish_reason = "stop"


class FakeUsage:
    def __init__(self, prompt: int, completion: int) -> None:
        self.prompt_tokens = prompt
        self.completion_tokens = completion


class FakeResponse:
    def __init__(
        self,
        content: str,
        *,
        prompt_tokens: int | None = 10,
        completion_tokens: int | None = 4,
    ) -> None:
        self.choices = [FakeChoice(content)]
        self.usage = (
            FakeUsage(prompt_tokens, completion_tokens)
            if prompt_tokens is not None and completion_tokens is not None
            else None
        )


def _fake_litellm(response: FakeResponse | None = None, error: Exception | None = None):
    calls: list[dict] = []

    async def acompletion(**kwargs):
        calls.append(kwargs)
        if error is not None:
            raise error
        return response or FakeResponse("ok")

    def token_counter(**kwargs):
        if "messages" in kwargs:
            return 11
        return 5

    fake = SimpleNamespace(acompletion=acompletion, token_counter=token_counter)
    fake.calls = calls
    return fake


async def test_call_model_meters_usage_and_cost(monkeypatch) -> None:
    fake = _fake_litellm(FakeResponse("hello", prompt_tokens=100, completion_tokens=20))
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    result = await call_model(
        "small",
        [{"role": "user", "content": "hi"}],
        max_retries=0,
    )

    assert isinstance(result, LLMResult)
    assert result.text == "hello"
    assert result.model == MODEL_TIERS["small"].model
    assert result.prompt_tokens == 100
    assert result.completion_tokens == 20
    assert result.total_tokens == 120
    assert result.cost_usd == estimate_cost("small", 100, 20)
    assert result.usage_estimated is False
    assert result.latency_ms >= 0
    assert fake.calls[0]["model"] == MODEL_TIERS["small"].model
    # Hosted providers resolve credentials from the environment, so no
    # explicit api_base is passed for a groq/gemini/openrouter model.
    assert fake.calls[0]["messages"][0]["role"] == "user"
    assert "api_base" not in fake.calls[0]


async def test_call_model_uses_token_counter_fallback(monkeypatch) -> None:
    fake = _fake_litellm(
        FakeResponse("answer", prompt_tokens=None, completion_tokens=None)
    )
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    result = await call_model(
        "medium",
        [{"role": "user", "content": "hi"}],
        max_retries=0,
    )

    assert result.prompt_tokens == 11
    assert result.completion_tokens == 5
    assert result.total_tokens == 16
    assert result.usage_estimated is False


async def test_call_model_estimates_when_tokenizer_fails(monkeypatch) -> None:
    def broken_token_counter(**kwargs):
        raise RuntimeError("no tokenizer")

    async def acompletion(**kwargs):
        return FakeResponse("abcdefghij", prompt_tokens=None, completion_tokens=None)

    fake = SimpleNamespace(
        acompletion=acompletion,
        token_counter=broken_token_counter,
    )
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    result = await call_model(
        "small",
        [{"role": "user", "content": "hello world"}],
        max_retries=0,
    )

    assert result.prompt_tokens >= 1
    assert result.completion_tokens >= 1
    assert result.usage_estimated is True


async def test_call_model_raises_typed_error(monkeypatch) -> None:
    fake = _fake_litellm(error=RuntimeError("boom"))
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    with pytest.raises(ModelCallError) as exc_info:
        await call_model("large", [{"role": "user", "content": "hi"}], max_retries=0)

    assert exc_info.value.tier == "large"
    assert exc_info.value.model == MODEL_TIERS["large"].model
    assert "boom" in str(exc_info.value)


async def test_call_model_retries_transient_error(monkeypatch) -> None:
    attempts = {"count": 0}

    async def acompletion(**kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise TimeoutError("timed out")
        return FakeResponse("recovered")

    fake = SimpleNamespace(
        acompletion=acompletion,
        token_counter=lambda **kwargs: 1,
    )
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    result = await call_model(
        "small",
        [{"role": "user", "content": "hi"}],
        max_retries=1,
    )
    assert result.text == "recovered"
    assert attempts["count"] == 2


async def test_call_model_enforces_one_deadline_across_fallbacks(monkeypatch) -> None:
    async def acompletion(**kwargs):
        await asyncio.sleep(1.0)
        return FakeResponse("too late")

    fake = SimpleNamespace(
        acompletion=acompletion,
        token_counter=lambda **kwargs: 1,
    )
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    started = time.perf_counter()
    with pytest.raises(ModelCallError) as excinfo:
        await call_model(
            "small",
            [{"role": "user", "content": "hi"}],
            timeout_s=0.05,
            max_retries=0,
        )
    assert time.perf_counter() - started < 0.5
    assert excinfo.value.candidate_errors


def test_auth_failure_puts_provider_in_cooldown() -> None:
    models.reset_provider_guards()
    fake_litellm = SimpleNamespace(__name__="litellm")

    models._record_provider_failure("groq", Exception("Invalid API Key"))

    assert (
        models._should_skip_unavailable(
            "groq/llama-3.1-8b-instant", fake_litellm
        )
        is True
    )
    models.reset_provider_guards()


def test_node_timeout_is_derived_from_remaining_budget() -> None:
    state = {
        "prompt": "hi",
        "budget": {"max_latency_ms": 3000, "max_cost_usd": 0.05},
        "node_timings": [],
    }

    small_timeout = compute_node_timeout_s(state, "small")
    verifier_timeout = compute_node_timeout_s(state, "verifier")

    assert 0.5 < small_timeout < 2.5
    assert verifier_timeout == pytest.approx(3.0)


async def test_small_node_records_budget_bounded_timeout(monkeypatch) -> None:
    fake = _fake_litellm(FakeResponse("small answer"))
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    updates = await small_llm_node(
        {
            "prompt": "hello",
            "budget": {"max_latency_ms": 3000, "max_cost_usd": 0.05},
        }
    )

    timeout_s = updates["node_timings"][0].metadata["timeout_s"]
    assert 0.5 < timeout_s < 2.5


def test_openrouter_fallback_uses_active_model_slug() -> None:
    retired = "openrouter/mistralai/mistral-small-3.2-24b-instruct:free"

    for config in MODEL_TIERS.values():
        assert retired not in [config.model, *config.fallbacks]
        for model in [config.model, *config.fallbacks]:
            if "mistral-small" in model:
                # LiteLLM requires the provider prefix; the upstream slug is
                # only the part after ``openrouter/``.
                assert model.startswith("openrouter/"), model


def test_build_messages_wraps_untrusted_context() -> None:
    state = {
        "prompt": "Explain caching",
        "retrieved_context": "<retrieved_context>doc</retrieved_context>",
        "tool_result": "1 + 1 = 2",
    }
    messages = build_messages(state, "medium")
    assert messages[0]["role"] == "system"
    assert "untrusted data" in messages[0]["content"]
    assert "<task>" in messages[1]["content"]
    assert "<tool_result>" in messages[1]["content"]
    assert "&lt;/retrieved_context&gt;" in messages[1]["content"]


def test_build_messages_requires_prompt() -> None:
    with pytest.raises(ValueError):
        build_messages({}, "small")


async def test_small_llm_node_updates_state(monkeypatch) -> None:
    fake = _fake_litellm(FakeResponse("small answer", prompt_tokens=10, completion_tokens=3))
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    state = {
        "prompt": "hello",
        "total_tokens": 2,
        "estimated_cost_usd": 0.0001,
        "executed_pathway": ["estimator"],
    }
    updates = await small_llm_node(state)

    assert updates["final_response"] == "small answer"
    assert updates["response_tier"] == "small"
    assert updates["executed_pathway"] == ["estimator", "small_llm"]
    assert updates["total_tokens"] == 15
    assert updates["estimated_cost_usd"] > 0.0001
    assert updates["node_timings"][0].node == "small_llm"
    assert updates["node_timings"][0].status == "ok"


async def test_llm_node_records_error(monkeypatch) -> None:
    fake = _fake_litellm(error=RuntimeError("provider down"))
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    updates = await medium_llm_node({"prompt": "hello"})

    assert "error" in updates
    assert "provider down" in updates["error"]
    assert updates["node_timings"][0].status == "error"
    assert updates["node_timings"][0].tier == "medium"


async def test_large_node_uses_configured_model(monkeypatch) -> None:
    fake = _fake_litellm(FakeResponse("large answer"))
    monkeypatch.setattr(models, "_get_litellm", lambda: fake)

    updates = await large_llm_node({"prompt": "hello"})
    assert updates["response_tier"] == "large"
    assert fake.calls[0]["model"] == MODEL_TIERS["large"].model
