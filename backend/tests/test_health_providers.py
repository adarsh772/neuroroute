"""Per-provider health reporting and key-presence checks."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

import app.api.health as health_module
from app.config import (
    MODEL_TIERS,
    PROVIDER_ENV_KEYS,
    model_family,
    provider_availability,
    provider_for_model,
)
from app.api.health import build_health_response


def test_provider_availability_uses_key_presence_only(monkeypatch) -> None:
    for env_name in PROVIDER_ENV_KEYS.values():
        monkeypatch.delenv(env_name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "super-secret-value")
    monkeypatch.setenv("GEMINI_API_KEY", "   ")  # whitespace is not a key

    availability = provider_availability()
    assert availability["groq"] is True
    assert availability["gemini"] is False
    assert availability["openrouter"] is False
    assert "super-secret-value" not in repr(availability)


def test_provider_statuses_cover_every_provider(monkeypatch) -> None:
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": True, "gemini": False, "openrouter": False},
    )
    statuses = health_module._provider_statuses(
        {"reachable": True, "models": ["llama"], "latency_ms": 2.0, "error": None}
    )

    assert set(PROVIDER_ENV_KEYS).issubset(statuses)
    assert statuses["groq"].configured is True
    assert statuses["groq"].status == "configured"
    small_provider = provider_for_model(MODEL_TIERS["small"].model)
    large_provider = provider_for_model(MODEL_TIERS["large"].model)
    assert MODEL_TIERS["small"].model in statuses[small_provider].models
    assert statuses["gemini"].configured is False
    assert statuses["gemini"].status == "unconfigured"
    assert MODEL_TIERS["large"].model in statuses[large_provider].models
    assert statuses["ollama"].status == "ok"
    assert statuses["ollama"].missing_models == []


def test_ollama_unreachable_reports_error(monkeypatch) -> None:
    monkeypatch.setattr(health_module.settings, "ollama_api_base", "http://localhost:11434")
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": False, "gemini": False, "openrouter": False},
    )
    statuses = health_module._provider_statuses(
        {
            "reachable": False,
            "models": [],
            "latency_ms": 0.5,
            "error": "connection refused",
        }
    )
    ollama = statuses["ollama"]
    assert ollama.status == "unreachable"
    assert ollama.error == "connection refused"


@pytest.mark.asyncio
async def test_health_is_ok_when_a_hosted_provider_is_configured(
    monkeypatch,
) -> None:
    async def fake_ping() -> bool:
        return True

    async def fake_ollama():
        return {"reachable": False, "models": [], "latency_ms": 0.0, "error": "down"}

    monkeypatch.setattr(health_module, "ping_database", fake_ping)
    monkeypatch.setattr(health_module, "get_ollama_status", fake_ollama)
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": True, "gemini": False, "openrouter": False},
    )
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(started_at=time.monotonic()))
    )
    response = await build_health_response(request)
    assert response.status == "ok"
    assert response.provider["status"] == "ok"
    assert response.provider["missing_models"] == []
    assert response.providers["groq"].configured is True
    assert response.uptime_s >= 0.0


@pytest.mark.asyncio
async def test_health_degrades_without_any_provider(monkeypatch) -> None:
    async def fake_ping() -> bool:
        return True

    async def fake_ollama():
        return {"reachable": False, "models": [], "latency_ms": 0.0, "error": "down"}

    monkeypatch.setattr(health_module, "ping_database", fake_ping)
    monkeypatch.setattr(health_module, "get_ollama_status", fake_ollama)
    monkeypatch.setattr(
        health_module,
        "_configured_providers",
        lambda: {"groq": False, "gemini": False, "openrouter": False},
    )
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(started_at=None)))
    response = await build_health_response(request)
    assert response.status == "degraded"
    assert all(
        not status.configured
        for name, status in response.providers.items()
        if name != "ollama"
    )


def test_model_family_groups_providers() -> None:
    assert model_family("groq/llama-3.1-8b-instant") == "llama"
    assert model_family("gemini/gemini-2.5-flash") == "gemini"
    assert model_family("openrouter/mistralai/mistral-small") == "mistral"
