"""Health checks for the API, database, and each configured model provider.

Provider reachability is intentionally cheap: hosted providers are reported as
``configured``/``unconfigured`` from key presence only (never by spending a
request), while Ollama is probed over HTTP because it is a local service.
"""

from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from typing import Any

from fastapi import APIRouter, Request

from app.config import (
    MODEL_TIERS,
    PROVIDER_ENV_KEYS,
    provider_for_model,
    settings,
)
from app.db.session import ping_database
from app.schemas.api import HealthResponse, ProviderStatus

router = APIRouter()


def _ollama_configured() -> bool:
    return bool((settings.ollama_api_base or "").strip())


def _resolve_ollama_base_url() -> str:
    """Return a valid HTTP base URL for the Ollama probe.

    ``OLLAMA_BASE_URL``/``OLLAMA_API_BASE`` may be empty (optional local
    provider), a host without a scheme, or a relative path.  The health probe
    must never build a URL like ``/api/tags`` with no scheme.
    """

    raw = (settings.ollama_api_base or "").strip()
    if not raw:
        return "http://localhost:11434"
    if raw.startswith(("/", ".")):
        return "http://localhost:11434"
    if not raw.startswith(("http://", "https://")):
        raw = f"http://{raw.lstrip('/')}"
    return raw.rstrip("/")


def _ollama_snapshot(base_url: str, timeout_s: float) -> dict[str, Any]:
    """Best-effort Ollama reachability check, run in a worker thread."""

    url = f"{base_url.rstrip('/')}/api/tags"
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = []
        if isinstance(payload, dict):
            for item in payload.get("models", []):
                if isinstance(item, dict):
                    name = item.get("name") or item.get("model")
                    if name:
                        models.append(str(name))
        return {
            "reachable": isinstance(payload, dict) and "models" in payload,
            "models": models,
            "latency_ms": round(
                (time.perf_counter() - started) * 1000.0, 3
            ),
            "error": None,
        }
    except Exception as exc:  # network/provider boundary
        return {
            "reachable": False,
            "models": [],
            "latency_ms": round(
                (time.perf_counter() - started) * 1000.0, 3
            ),
            "error": str(exc),
        }


async def get_ollama_status() -> dict[str, Any]:
    return await asyncio.to_thread(
        _ollama_snapshot,
        _resolve_ollama_base_url(),
        settings.health_timeout_s,
    )


async def check_ollama() -> bool:
    """Return True when the configured Ollama server responds."""

    status = await get_ollama_status()
    return bool(status.get("reachable"))


def _required_models() -> list[str]:
    return [config.model for config in MODEL_TIERS.values()]


def _tier_models_by_provider() -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {provider: [] for provider in PROVIDER_ENV_KEYS}
    for config in MODEL_TIERS.values():
        mapping.setdefault(provider_for_model(config.model), []).append(config.model)
    return mapping


def _provider_statuses(
    ollama: dict[str, Any],
) -> dict[str, ProviderStatus]:
    """Build per-provider status without making hosted API calls."""

    by_provider = _tier_models_by_provider()
    statuses: dict[str, ProviderStatus] = {}

    for provider in PROVIDER_ENV_KEYS:
        configured = provider in {
            name for name, present in _configured_providers().items() if present
        }
        statuses[provider] = ProviderStatus(
            name=provider,
            configured=configured,
            status="configured" if configured else "unconfigured",
            models=by_provider.get(provider, []),
            missing_models=[],
        )

    ollama_models = list(ollama.get("models") or [])
    available = set(ollama_models)
    ollama_required = [
        model for model in _required_models() if provider_for_model(model) == "ollama"
    ]
    reachable = bool(ollama.get("reachable"))
    configured = _ollama_configured()
    statuses["ollama"] = ProviderStatus(
        name="ollama",
        configured=configured,
        status=(
            "ok" if reachable else ("unreachable" if configured else "unconfigured")
        ),
        models=ollama_models,
        missing_models=[
            model for model in ollama_required if model not in available
        ],
        latency_ms=float(ollama.get("latency_ms", 0.0) or 0.0),
        error=ollama.get("error"),
    )
    return statuses


def _configured_providers() -> dict[str, bool]:
    from app.config import provider_availability

    return provider_availability()


async def build_health_response(request: Request) -> HealthResponse:
    database_ok = await ping_database()
    ollama = await get_ollama_status()
    required = _required_models()
    # Only local Ollama models can be verified without spending a hosted call.
    # Do not label every hosted tier model "missing" just because Ollama is down.
    ollama_required = [
        model for model in required if provider_for_model(model) == "ollama"
    ]
    available = set(ollama.get("models") or [])
    missing = [model for model in ollama_required if model not in available]

    providers = _provider_statuses(ollama)
    hosted_configured = any(
        status.configured
        for name, status in providers.items()
        if name != "ollama"
    )
    ollama_ok = bool(ollama.get("reachable")) and not missing
    ollama_configured = _ollama_configured()
    if ollama_configured:
        # An explicitly configured local provider is part of the dependency
        # contract: if it is down, the API is degraded even when hosted keys
        # exist.  When Ollama is disabled, hosted configuration is sufficient.
        provider_ok = ollama_ok
    else:
        provider_ok = hosted_configured
    healthy = database_ok and provider_ok

    started_at = getattr(request.app.state, "started_at", None)
    uptime = (
        round(time.monotonic() - started_at, 3)
        if started_at is not None
        else 0.0
    )

    return HealthResponse(
        status="ok" if healthy else "degraded",
        database={
            "status": "ok" if database_ok else "error",
            "reachable": database_ok,
        },
        ollama={
            "status": (
                "ok"
                if ollama.get("reachable")
                else ("unreachable" if ollama_configured else "unconfigured")
            ),
            "reachable": bool(ollama.get("reachable")),
            "latency_ms": ollama.get("latency_ms", 0.0),
            "models": ollama.get("models", []),
            "error": ollama.get("error"),
        },
        provider={
            "status": "ok" if provider_ok else "degraded",
            "required_models": required,
            "missing_models": missing,
        },
        providers=providers,
        version=settings.app_version,
        uptime_s=uptime,
    )


async def health_check(request: Request) -> HealthResponse:
    """Verify API, database, and provider reachability."""

    return await build_health_response(request)


@router.get(
    "/api/v1/health",
    tags=["monitoring"],
    summary="Versioned health check",
)
async def api_health_check(request: Request) -> HealthResponse:
    return await build_health_response(request)


__all__ = [
    "api_health_check",
    "build_health_response",
    "check_ollama",
    "get_ollama_status",
    "health_check",
    "router",
]
