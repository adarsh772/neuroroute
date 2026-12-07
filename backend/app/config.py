"""NeuroRoute configuration.

This module is the single source of truth for model identifiers, pricing,
routing thresholds, retrieval settings, and runtime limits.  Nothing outside
this file should hardcode a model name or a price.

Values are read from environment variables with sensible hosted-provider
defaults.  Copy ``.env.example`` to ``.env`` and paste the API keys.

Pricing note
------------
All default providers have a free tier, so the money actually billed is $0.
``PRICING_TABLE`` therefore holds *equivalent list prices* so the project can
still report a meaningful, comparable cost metric.  This label is surfaced in
the API docs, the UI, and the README.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Literal

try:  # python-dotenv is optional at import time
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except Exception:  # pragma: no cover - dotenv is a convenience only
    pass

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: tuple[str, ...]) -> list[str]:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# Model identifiers that have been retired by a provider are remapped here so
# an old ``.env`` keeps working.  Keep this list small and only include IDs we
# have verified are no longer accepted by the upstream API.
_RETIRED_MODEL_ALIASES: dict[str, str] = {
    "gemini/gemini-2.5-flash": "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-2.5-pro": "gemini/gemini-3.5-flash",
    "gemini/gemini-2.0-flash": "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-2.0-flash-lite": "gemini/gemini-3.5-flash-lite",
}


def _normalize_model_id(model: str) -> str:
    cleaned = (model or "").strip()
    return _RETIRED_MODEL_ALIASES.get(cleaned, cleaned)


def _env_model(name: str, default: str) -> str:
    return _normalize_model_id(_env_str(name, default))


def _env_model_list(name: str, default: tuple[str, ...]) -> list[str]:
    return [_normalize_model_id(item) for item in _env_list(name, default)]


def _ollama_fallbacks() -> list[str]:
    """Return opt-in local Ollama fallbacks, only when a server is configured.

    Hosted providers are always the primary tiers.  Setting
    ``OLLAMA_FALLBACK_MODELS`` alone is not enough: the operator must also set
    ``OLLAMA_API_BASE`` (or ``OLLAMA_BASE_URL``), so a production deployment
    never accidentally tries to reach a developer laptop.
    """

    base = _env_str("OLLAMA_API_BASE", _env_str("OLLAMA_BASE_URL", "")).strip()
    if not base:
        return []
    models: list[str] = []
    for item in _env_list("OLLAMA_FALLBACK_MODELS", ()):
        model = _normalize_model_id(item)
        if not model:
            continue
        if not model.startswith("ollama/"):
            model = f"ollama/{model}"
        models.append(model)
    return models


_OLLAMA_FALLBACKS = _ollama_fallbacks()


def _tier_fallbacks(name: str, default: tuple[str, ...]) -> list[str]:
    """Hosted fallbacks followed by opt-in local Ollama fallbacks."""

    return [*_env_model_list(name, default), *_OLLAMA_FALLBACKS]


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------

ProviderName = Literal["groq", "gemini", "openrouter", "ollama", "unknown"]

# Environment variable that unlocks each hosted provider.  LiteLLM reads these
# names automatically; we only use the map for availability checks and health.
PROVIDER_ENV_KEYS: dict[str, str] = {
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def provider_for_model(model: str) -> str:
    """Return the provider prefix for a LiteLLM model identifier."""

    if not model:
        return "unknown"
    prefix = model.split("/", 1)[0].strip().lower()
    if prefix in {"google", "vertex_ai", "gemini"}:
        return "gemini"
    if prefix in {"groq", "openrouter", "ollama"}:
        return prefix
    return prefix or "unknown"


def provider_key(provider: str) -> str | None:
    """Return the configured key for a provider, never exposing it publicly."""

    env_name = PROVIDER_ENV_KEYS.get(provider)
    if not env_name:
        return None
    value = os.getenv(env_name)
    return value.strip() if value and value.strip() else None


# ---------------------------------------------------------------------------
# Model tiers and pricing
# ---------------------------------------------------------------------------

ModelTier = Literal["small", "medium", "large", "verifier"]


class ModelConfig(BaseModel):
    """Configuration for one model tier."""

    model: str = Field(description="LiteLLM model identifier")
    input_cost_per_1k: float = Field(ge=0.0, description="USD per 1k input tokens")
    output_cost_per_1k: float = Field(ge=0.0, description="USD per 1k output tokens")
    max_context_tokens: int = Field(default=32768, ge=1)
    max_output_tokens: int = Field(default=1024, ge=1)
    typical_latency_ms: int = Field(default=1000, ge=0)
    fallbacks: list[str] = Field(
        default_factory=list,
        description="Ordered fallback model ids, tried on 429/5xx/timeout.",
    )

    @property
    def provider(self) -> str:
        return provider_for_model(self.model)


MODEL_TIERS: Dict[ModelTier, ModelConfig] = {
    "small": ModelConfig(
        model=_env_model("SMALL_MODEL", "groq/llama-3.1-8b-instant"),
        input_cost_per_1k=_env_float("SMALL_INPUT_COST_PER_1K", 0.00005),
        output_cost_per_1k=_env_float("SMALL_OUTPUT_COST_PER_1K", 0.00008),
        max_output_tokens=_env_int("SMALL_MAX_OUTPUT_TOKENS", 512),
        typical_latency_ms=_env_int("SMALL_TYPICAL_LATENCY_MS", 120),
        fallbacks=_tier_fallbacks(
            "SMALL_FALLBACKS",
            (
                "gemini/gemini-3.5-flash-lite",
                "openrouter/mistralai/mistral-small-3.2-24b-instruct",
            ),
        ),
    ),
    "medium": ModelConfig(
        model=_env_model("MEDIUM_MODEL", "groq/llama-3.3-70b-versatile"),
        input_cost_per_1k=_env_float("MEDIUM_INPUT_COST_PER_1K", 0.00059),
        output_cost_per_1k=_env_float("MEDIUM_OUTPUT_COST_PER_1K", 0.00079),
        max_output_tokens=_env_int("MEDIUM_MAX_OUTPUT_TOKENS", 1024),
        typical_latency_ms=_env_int("MEDIUM_TYPICAL_LATENCY_MS", 600),
        fallbacks=_tier_fallbacks(
            "MEDIUM_FALLBACKS",
            (
                "gemini/gemini-3.5-flash",
                "openrouter/mistralai/mistral-small-3.2-24b-instruct",
            ),
        ),
    ),
    "large": ModelConfig(
        model=_env_model("LARGE_MODEL", "gemini/gemini-3.5-flash"),
        input_cost_per_1k=_env_float("LARGE_INPUT_COST_PER_1K", 0.0003),
        output_cost_per_1k=_env_float("LARGE_OUTPUT_COST_PER_1K", 0.0025),
        max_output_tokens=_env_int("LARGE_MAX_OUTPUT_TOKENS", 1536),
        typical_latency_ms=_env_int("LARGE_TYPICAL_LATENCY_MS", 2500),
        fallbacks=_tier_fallbacks(
            "LARGE_FALLBACKS",
            (
                "openrouter/mistralai/mistral-small-3.2-24b-instruct",
                "groq/llama-3.3-70b-versatile",
            ),
        ),
    ),
    "verifier": ModelConfig(
        model=_env_model(
            "VERIFIER_MODEL",
            "openrouter/mistralai/mistral-small-3.2-24b-instruct",
        ),
        input_cost_per_1k=_env_float("VERIFIER_INPUT_COST_PER_1K", 0.0001),
        output_cost_per_1k=_env_float("VERIFIER_OUTPUT_COST_PER_1K", 0.0003),
        max_output_tokens=_env_int("VERIFIER_MAX_OUTPUT_TOKENS", 512),
        typical_latency_ms=_env_int("VERIFIER_TYPICAL_LATENCY_MS", 2500),
        fallbacks=_tier_fallbacks(
            "VERIFIER_FALLBACKS",
            (
                "groq/llama-3.3-70b-versatile",
                "gemini/gemini-3.5-flash",
            ),
        ),
    ),
}

# Equivalent list pricing.  Actual billed cost on the default free tiers is $0.
PRICING_TABLE: Dict[ModelTier, Dict[str, float]] = {
    tier: {
        "input": cfg.input_cost_per_1k,
        "output": cfg.output_cost_per_1k,
    }
    for tier, cfg in MODEL_TIERS.items()
}

PRICING_NOTE = (
    "cost = equivalent list price; actual billed cost on free tiers = $0"
)

# Multimodal models are separate from the text tiers: vision answers with a
# multimodal chat model, audio is transcribed by a speech-to-text model.
VISION_MODEL = _env_model("VISION_MODEL", "gemini/gemini-3.5-flash")
AUDIO_MODEL = _env_str("AUDIO_MODEL", "groq/whisper-large-v3-turbo")
VISION_MAX_OUTPUT_TOKENS = _env_int("VISION_MAX_OUTPUT_TOKENS", 1024)
AUDIO_MAX_BYTES = _env_int("AUDIO_MAX_BYTES", 8_000_000)


class ProviderConfig(BaseModel):
    """Per-provider concurrency and rate-limit guard."""

    max_concurrency: int = Field(default=2, ge=1)
    requests_per_minute: int = Field(default=25, ge=1)
    burst: int = Field(default=4, ge=1)
    retry_backoff_base_s: float = Field(default=0.25, gt=0.0)
    retry_backoff_max_s: float = Field(default=4.0, gt=0.0)
    retry_jitter_s: float = Field(default=0.15, ge=0.0)
    timeout_s: float = Field(default=30.0, gt=0.0)


PROVIDER_CONFIGS: dict[str, ProviderConfig] = {
    "groq": ProviderConfig(
        max_concurrency=_env_int("GROQ_MAX_CONCURRENCY", 2),
        requests_per_minute=_env_int("GROQ_REQUESTS_PER_MINUTE", 25),
        burst=_env_int("GROQ_BURST", 4),
    ),
    "gemini": ProviderConfig(
        max_concurrency=_env_int("GEMINI_MAX_CONCURRENCY", 2),
        requests_per_minute=_env_int("GEMINI_REQUESTS_PER_MINUTE", 10),
        burst=_env_int("GEMINI_BURST", 3),
    ),
    "openrouter": ProviderConfig(
        max_concurrency=_env_int("OPENROUTER_MAX_CONCURRENCY", 2),
        requests_per_minute=_env_int("OPENROUTER_REQUESTS_PER_MINUTE", 15),
        burst=_env_int("OPENROUTER_BURST", 3),
    ),
    "ollama": ProviderConfig(
        max_concurrency=_env_int("OLLAMA_MAX_CONCURRENCY", 2),
        requests_per_minute=_env_int("OLLAMA_REQUESTS_PER_MINUTE", 120),
        burst=_env_int("OLLAMA_BURST", 8),
    ),
}

MODEL_RETRY_BACKOFF_BASE_S = _env_float("MODEL_RETRY_BACKOFF_BASE_S", 0.25)
MODEL_RETRY_BACKOFF_MAX_S = _env_float("MODEL_RETRY_BACKOFF_MAX_S", 4.0)
MODEL_RETRY_JITTER_S = _env_float("MODEL_RETRY_JITTER_S", 0.15)


# ---------------------------------------------------------------------------
# Routing / complexity configuration
# ---------------------------------------------------------------------------


class RoutingConfig(BaseModel):
    """Thresholds and budgets used by the estimator and graph."""

    easy_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    moderate_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    default_confidence_threshold: float = Field(default=0.8, ge=0.0, le=1.0)
    min_confidence_for_escalation: float = Field(default=0.45, ge=0.0, le=1.0)
    max_escalations: int = Field(default=2, ge=0)
    # Legacy cap retained for callers that construct a Budget directly.  When
    # a request does not send an explicit budget, the planner scales the
    # default below by complexity/pathway instead of using this flat value.
    max_latency_ms: int = Field(default=15000, ge=1)
    default_latency_ms_easy: int = Field(default=15000, ge=1)
    default_latency_ms_moderate: int = Field(default=20000, ge=1)
    default_latency_ms_high_risk: int = Field(default=30000, ge=1)
    max_cost_usd: float = Field(default=0.05, ge=0.0)

    # Estimation budgets
    estimator_budget_ms: int = Field(default=30, ge=1)
    small_classifier_timeout_ms: int = Field(default=25, ge=1)
    classifier_enabled: bool = True

    # kNN router
    knn_enabled: bool = True
    knn_k: int = Field(default=5, ge=1, le=25)
    knn_weight: float = Field(default=0.55, ge=0.0, le=1.0)
    knn_seed_path: str = Field(default="app/seeds/router_seed.jsonl")
    risk_context_cue_required: bool = True

    # LLM call defaults
    llm_timeout_s: float = Field(default=30.0, gt=0.0)
    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_model_retries: int = Field(default=1, ge=0)

    # Phase 3 orchestration and confidence settings
    graph_recursion_limit: int = Field(default=40, ge=5)
    confidence_unverified_cap: float = Field(default=0.92, ge=0.0, le=1.0)
    confidence_verifier_failure_cap: float = Field(default=0.65, ge=0.0, le=1.0)
    confidence_verifier_fail_cap: float = Field(default=0.35, ge=0.0, le=1.0)
    confidence_unsupported_modality_cap: float = Field(
        default=0.30, ge=0.0, le=1.0
    )
    hedging_penalty_per_phrase: float = Field(default=0.04, ge=0.0)
    max_hedging_penalty: float = Field(default=0.25, ge=0.0, le=1.0)
    min_answer_chars: int = Field(default=12, ge=1)
    confidence_rag_bonus: float = Field(default=0.04, ge=0.0, le=1.0)
    confidence_tool_bonus: float = Field(default=0.04, ge=0.0, le=1.0)
    confidence_verifier_pass_bonus: float = Field(default=0.02, ge=0.0, le=1.0)
    confidence_retrieval_failure_penalty: float = Field(default=0.05, ge=0.0, le=1.0)
    confidence_tool_failure_penalty: float = Field(default=0.10, ge=0.0, le=1.0)
    confidence_model_failure_penalty: float = Field(default=0.15, ge=0.0, le=1.0)

    # Self-consistency and logprobs
    self_consistency_enabled: bool = False
    self_consistency_samples: int = Field(default=2, ge=0, le=4)
    self_consistency_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    self_consistency_weight: float = Field(default=0.20, ge=0.0, le=1.0)
    self_consistency_min_headroom_ms: int = Field(default=600, ge=0)
    use_logprobs: bool = True

    # Speculative escalation: begin the next-tier call while the current answer
    # is still being verified, but only when the extra projected cost fits.
    speculative_enabled: bool = False
    speculative_extra_cost_usd: float = Field(default=0.002, ge=0.0)


class RetrievalConfig(BaseModel):
    """Local vector retrieval configuration."""

    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    qdrant_path: str = Field(default="./data/qdrant")
    collection: str = Field(default="neuroroute_kb")
    top_k: int = Field(default=4, ge=1, le=20)
    score_threshold: float = Field(default=0.55, ge=0.0, le=1.0)
    max_chunk_chars: int = Field(default=1200, ge=50)
    max_context_chars: int = Field(default=6000, ge=100)
    seed_on_startup: bool = True
    semantic_cache_enabled: bool = True
    semantic_cache_threshold: float = Field(default=0.95, ge=0.0, le=1.0)
    semantic_cache_max_entries: int = Field(default=256, ge=1)
    seed_path: str = Field(default="app/seeds/kb_seed.jsonl")


class AttachmentConfig(BaseModel):
    """Vision / audio attachment limits."""

    max_image_bytes: int = Field(default=6_000_000, ge=1024)
    max_audio_bytes: int = Field(default=8_000_000, ge=1024)
    image_mime_types: list[str] = Field(
        default_factory=lambda: ["image/png", "image/jpeg", "image/webp", "image/gif"]
    )
    audio_mime_types: list[str] = Field(
        default_factory=lambda: [
            "audio/mpeg",
            "audio/mp3",
            "audio/wav",
            "audio/x-wav",
            "audio/mp4",
            "audio/m4a",
            "audio/x-m4a",
        ]
    )


class APIConfig(BaseModel):
    """HTTP request limits and in-process rate limiting."""

    max_prompt_chars: int = Field(default=32000, ge=1)
    max_request_bytes: int = Field(default=12_000_000, ge=1024)
    default_page_size: int = Field(default=20, ge=1)
    max_page_size: int = Field(default=100, ge=1)
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(default=60, ge=1)
    rate_limit_window_s: int = Field(default=60, ge=1)
    # slowapi limit applied only to the expensive inference gateway routes.
    inference_rate_limit: str = Field(default="12/minute")
    inference_rate_limit_enabled: bool = True
    request_id_header: str = Field(default="X-Request-ID")


class BaselineConfig(BaseModel):
    """Fixed-pipeline comparison settings.

    ``measured`` is now the default: the fixed-large baseline is an actual
    large-tier call, so reported savings are not circular.  ``projected`` is an
    explicit opt-out and is always labelled "estimated".
    """

    tier: ModelTier = "large"
    small_tier: ModelTier = "small"
    mode: Literal["projected", "measured"] = "measured"
    measured_timeout_s: float = Field(default=30.0, gt=0.0)
    measured_cache_ttl_s: int = Field(default=3600, ge=0)
    max_measured_calls_per_request: int = Field(default=1, ge=0, le=1)


class BenchmarkConfig(BaseModel):
    """53-prompt benchmark suite settings."""

    default_baseline_mode: Literal["projected", "measured"] = "measured"
    concurrency: int = Field(default=1, ge=1)
    persist_traces: bool = True
    max_prompts: int = Field(default=64, ge=1)
    ablations_enabled: bool = True
    judge_enabled: bool = True
    judge_timeout_s: float = Field(default=20.0, gt=0.0)
    measured_cache_ttl_s: int = Field(default=3600, ge=0)
    correct_threshold: float = Field(default=0.6, ge=0.0, le=1.0)


class OptimizerConfig(BaseModel):
    """Self-optimization policy learning settings."""

    enabled: bool = True
    target_pass_rate: float = Field(default=0.85, ge=0.0, le=1.0)
    min_samples: int = Field(default=3, ge=1)
    exploration_rate: float = Field(default=0.10, ge=0.0, le=1.0)
    confidence_floor: float = Field(default=0.70, ge=0.0, le=1.0)
    confidence_ceiling: float = Field(default=0.92, ge=0.0, le=1.0)
    policy_version: int = Field(default=1, ge=1)

    # Contextual bandit (Thompson sampling over Beta posteriors).
    bandit_enabled: bool = True
    bandit_prior_strength: float = Field(default=2.0, ge=0.0)
    bandit_cost_weight: float = Field(default=0.15, ge=0.0)
    bandit_latency_weight: float = Field(default=0.10, ge=0.0)
    bandit_max_exploration_rate: float = Field(default=0.20, ge=0.0, le=1.0)


class AppSettings(BaseModel):
    """Application-level settings."""

    app_title: str = Field(default="NeuroRoute API")
    app_version: str = Field(default="0.2.0")
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    database_url: str = Field(
        default="sqlite+aiosqlite:///./neuroroute.db",
    )
    frontend_url: str = Field(default="")
    seed_demo_data: bool = True
    seed_demo_trace_count: int = Field(default=42, ge=30, le=50)
    ollama_api_base: str = Field(default="")
    health_timeout_s: float = Field(default=2.0, gt=0.0)
    check_provider_reachability: bool = True
    tavily_api_key: str = Field(default="")
    search_timeout_s: float = Field(default=8.0, gt=0.0)
    python_tool_timeout_s: float = Field(default=3.0, gt=0.0)
    python_tool_memory_mb: int = Field(default=128, ge=16)


def _cors_origins() -> list[str]:
    """Resolve CORS origins from ``FRONTEND_URL`` then ``CORS_ORIGINS``.

    ``FRONTEND_URL`` is the deployment-friendly variable (Vercel URL).  It may
    contain a comma-separated list for a custom domain plus a preview URL.
    Local development keeps the Vite origins when neither variable is set.
    """

    frontend_url = (os.getenv("FRONTEND_URL") or "").strip()
    cors_origins = (os.getenv("CORS_ORIGINS") or "").strip()
    raw = ",".join(part for part in (frontend_url, cors_origins) if part)
    if not raw:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return list(
        dict.fromkeys(
            item.strip().rstrip("/")
            for item in raw.split(",")
            if item.strip()
        )
    )


settings = AppSettings(
    app_title=_env_str("APP_TITLE", "NeuroRoute API"),
    app_version=_env_str("APP_VERSION", "0.2.0"),
    cors_origins=_cors_origins(),
    database_url=_env_str("DATABASE_URL", "sqlite+aiosqlite:///./neuroroute.db"),
    frontend_url=_env_str("FRONTEND_URL", ""),
    seed_demo_data=_env_bool("SEED_DEMO_DATA", True),
    seed_demo_trace_count=_env_int("SEED_DEMO_TRACE_COUNT", 42),
    ollama_api_base=_env_str(
        "OLLAMA_API_BASE", _env_str("OLLAMA_BASE_URL", "")
    ),
    health_timeout_s=_env_float("HEALTH_TIMEOUT_S", 2.0),
    check_provider_reachability=_env_bool("CHECK_PROVIDER_REACHABILITY", True),
    tavily_api_key=_env_str("TAVILY_API_KEY", ""),
    search_timeout_s=_env_float("SEARCH_TIMEOUT_S", 8.0),
    python_tool_timeout_s=_env_float("PYTHON_TOOL_TIMEOUT_S", 3.0),
    python_tool_memory_mb=_env_int("PYTHON_TOOL_MEMORY_MB", 128),
)

routing = RoutingConfig(
    easy_threshold=_env_float("EASY_THRESHOLD", 0.3),
    moderate_threshold=_env_float("MODERATE_THRESHOLD", 0.7),
    default_confidence_threshold=_env_float("CONFIDENCE_THRESHOLD", 0.8),
    min_confidence_for_escalation=_env_float("MIN_CONFIDENCE_FOR_ESCALATION", 0.45),
    max_escalations=_env_int("MAX_ESCALATIONS", 2),
    max_latency_ms=_env_int("MAX_LATENCY_MS", 15000),
    default_latency_ms_easy=_env_int("DEFAULT_LATENCY_MS_EASY", 15000),
    default_latency_ms_moderate=_env_int("DEFAULT_LATENCY_MS_MODERATE", 20000),
    default_latency_ms_high_risk=_env_int("DEFAULT_LATENCY_MS_HIGH_RISK", 30000),
    max_cost_usd=_env_float("MAX_COST_USD", 0.05),
    estimator_budget_ms=_env_int("ESTIMATOR_BUDGET_MS", 30),
    small_classifier_timeout_ms=_env_int("SMALL_CLASSIFIER_TIMEOUT_MS", 25),
    classifier_enabled=_env_bool("CLASSIFIER_ENABLED", True),
    knn_enabled=_env_bool("KNN_ROUTER_ENABLED", True),
    knn_k=_env_int("KNN_K", 5),
    knn_weight=_env_float("KNN_WEIGHT", 0.55),
    knn_seed_path=_env_str("KNN_SEED_PATH", "app/seeds/router_seed.jsonl"),
    risk_context_cue_required=_env_bool("RISK_CONTEXT_CUE_REQUIRED", True),
    llm_timeout_s=_env_float("LLM_TIMEOUT_S", 30.0),
    llm_temperature=_env_float("LLM_TEMPERATURE", 0.2),
    max_model_retries=_env_int("MAX_MODEL_RETRIES", 1),
    graph_recursion_limit=_env_int("GRAPH_RECURSION_LIMIT", 40),
    confidence_unverified_cap=_env_float("CONFIDENCE_UNVERIFIED_CAP", 0.92),
    confidence_verifier_failure_cap=_env_float("CONFIDENCE_VERIFIER_FAILURE_CAP", 0.65),
    confidence_verifier_fail_cap=_env_float("CONFIDENCE_VERIFIER_FAIL_CAP", 0.35),
    confidence_unsupported_modality_cap=_env_float(
        "CONFIDENCE_UNSUPPORTED_MODALITY_CAP", 0.30
    ),
    hedging_penalty_per_phrase=_env_float("HEDGING_PENALTY_PER_PHRASE", 0.04),
    max_hedging_penalty=_env_float("MAX_HEDGING_PENALTY", 0.25),
    min_answer_chars=_env_int("MIN_ANSWER_CHARS", 12),
    confidence_rag_bonus=_env_float("CONFIDENCE_RAG_BONUS", 0.04),
    confidence_tool_bonus=_env_float("CONFIDENCE_TOOL_BONUS", 0.04),
    confidence_verifier_pass_bonus=_env_float("CONFIDENCE_VERIFIER_PASS_BONUS", 0.02),
    confidence_retrieval_failure_penalty=_env_float(
        "CONFIDENCE_RETRIEVAL_FAILURE_PENALTY", 0.05
    ),
    confidence_tool_failure_penalty=_env_float(
        "CONFIDENCE_TOOL_FAILURE_PENALTY", 0.10
    ),
    confidence_model_failure_penalty=_env_float(
        "CONFIDENCE_MODEL_FAILURE_PENALTY", 0.15
    ),
    self_consistency_enabled=_env_bool("SELF_CONSISTENCY_ENABLED", False),
    self_consistency_samples=_env_int("SELF_CONSISTENCY_SAMPLES", 2),
    self_consistency_temperature=_env_float("SELF_CONSISTENCY_TEMPERATURE", 0.7),
    self_consistency_weight=_env_float("SELF_CONSISTENCY_WEIGHT", 0.20),
    self_consistency_min_headroom_ms=_env_int("SELF_CONSISTENCY_MIN_HEADROOM_MS", 600),
    use_logprobs=_env_bool("USE_LOGPROBS", True),
    speculative_enabled=_env_bool("SPECULATIVE", False),
    speculative_extra_cost_usd=_env_float("SPECULATIVE_EXTRA_COST_USD", 0.002),
)

retrieval = RetrievalConfig(
    embedding_model=_env_str("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
    qdrant_path=_env_str("QDRANT_PATH", "./data/qdrant"),
    collection=_env_str("QDRANT_COLLECTION", "neuroroute_kb"),
    top_k=_env_int("KB_TOP_K", 4),
    score_threshold=_env_float("KB_SCORE_THRESHOLD", 0.55),
    max_chunk_chars=_env_int("KB_MAX_CHUNK_CHARS", 1200),
    max_context_chars=_env_int("KB_MAX_CONTEXT_CHARS", 6000),
    seed_on_startup=_env_bool("KB_SEED_ON_STARTUP", True),
    semantic_cache_enabled=_env_bool("SEMANTIC_CACHE_ENABLED", True),
    semantic_cache_threshold=_env_float("SEMANTIC_CACHE_THRESHOLD", 0.95),
    semantic_cache_max_entries=_env_int("SEMANTIC_CACHE_MAX_ENTRIES", 256),
    seed_path=_env_str("KB_SEED_PATH", "app/seeds/kb_seed.jsonl"),
)

attachments = AttachmentConfig(
    max_image_bytes=_env_int("MAX_IMAGE_BYTES", 6_000_000),
    max_audio_bytes=_env_int("MAX_AUDIO_BYTES", 8_000_000),
)

_api_default_page = max(1, _env_int("API_DEFAULT_PAGE_SIZE", 20))
_api_max_page = max(_api_default_page, _env_int("API_MAX_PAGE_SIZE", 100))
api = APIConfig(
    max_prompt_chars=_env_int("MAX_PROMPT_CHARS", 32000),
    max_request_bytes=_env_int("MAX_REQUEST_BYTES", 12_000_000),
    default_page_size=_api_default_page,
    max_page_size=_api_max_page,
    rate_limit_enabled=_env_bool("RATE_LIMIT_ENABLED", True),
    rate_limit_requests=_env_int("RATE_LIMIT_REQUESTS", 60),
    rate_limit_window_s=_env_int("RATE_LIMIT_WINDOW_S", 60),
    inference_rate_limit=_env_str("INFERENCE_RATE_LIMIT", "12/minute"),
    inference_rate_limit_enabled=_env_bool(
        "INFERENCE_RATE_LIMIT_ENABLED", True
    ),
    request_id_header=_env_str("REQUEST_ID_HEADER", "X-Request-ID"),
)

_baseline_tier = _env_str("BASELINE_TIER", "large")
if _baseline_tier not in MODEL_TIERS:
    _baseline_tier = "large"
_baseline_small = _env_str("BASELINE_SMALL_TIER", "small")
if _baseline_small not in MODEL_TIERS:
    _baseline_small = "small"
_baseline_mode = _env_str("BASELINE_MODE", "measured").strip().lower()
if _baseline_mode not in {"projected", "measured"}:
    _baseline_mode = "measured"
baseline = BaselineConfig(
    tier=_baseline_tier,  # type: ignore[arg-type]
    small_tier=_baseline_small,  # type: ignore[arg-type]
    mode=_baseline_mode,  # type: ignore[arg-type]
    measured_timeout_s=_env_float("BASELINE_MEASURED_TIMEOUT_S", 30.0),
    measured_cache_ttl_s=_env_int("BASELINE_MEASURED_CACHE_TTL_S", 3600),
    max_measured_calls_per_request=_env_int(
        "BASELINE_MAX_MEASURED_CALLS_PER_REQUEST", 1
    ),
)

_benchmark_mode = _env_str("BENCHMARK_BASELINE_MODE", baseline.mode).strip().lower()
if _benchmark_mode not in {"projected", "measured"}:
    _benchmark_mode = "measured"
benchmark = BenchmarkConfig(
    default_baseline_mode=_benchmark_mode,  # type: ignore[arg-type]
    concurrency=_env_int("BENCHMARK_CONCURRENCY", 1),
    persist_traces=_env_bool("BENCHMARK_PERSIST_TRACES", True),
    max_prompts=_env_int("BENCHMARK_MAX_PROMPTS", 64),
    ablations_enabled=_env_bool("BENCHMARK_ABLATIONS_ENABLED", True),
    judge_enabled=_env_bool("BENCHMARK_JUDGE_ENABLED", True),
    judge_timeout_s=_env_float("BENCHMARK_JUDGE_TIMEOUT_S", 20.0),
    measured_cache_ttl_s=_env_int("BENCHMARK_MEASURED_CACHE_TTL_S", 3600),
    correct_threshold=_env_float("BENCHMARK_CORRECT_THRESHOLD", 0.6),
)

optimizer = OptimizerConfig(
    enabled=_env_bool("OPTIMIZER_ENABLED", True),
    target_pass_rate=_env_float("OPTIMIZER_TARGET_PASS_RATE", 0.85),
    min_samples=_env_int("OPTIMIZER_MIN_SAMPLES", 3),
    exploration_rate=_env_float("OPTIMIZER_EXPLORATION_RATE", 0.10),
    confidence_floor=_env_float("OPTIMIZER_CONFIDENCE_FLOOR", 0.70),
    confidence_ceiling=_env_float("OPTIMIZER_CONFIDENCE_CEILING", 0.92),
    policy_version=_env_int("OPTIMIZER_POLICY_VERSION", 1),
    bandit_enabled=_env_bool("OPTIMIZER_BANDIT_ENABLED", True),
    bandit_prior_strength=_env_float("OPTIMIZER_BANDIT_PRIOR_STRENGTH", 2.0),
    bandit_cost_weight=_env_float("OPTIMIZER_BANDIT_COST_WEIGHT", 0.15),
    bandit_latency_weight=_env_float("OPTIMIZER_BANDIT_LATENCY_WEIGHT", 0.10),
    bandit_max_exploration_rate=_env_float(
        "OPTIMIZER_BANDIT_MAX_EXPLORATION_RATE", 0.20
    ),
)


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def provider_availability() -> dict[str, bool]:
    """Return ``{provider: key_present}`` without revealing any key value."""

    availability: dict[str, bool] = {}
    for provider, env_name in PROVIDER_ENV_KEYS.items():
        availability[provider] = bool(os.getenv(env_name, "").strip())
    if settings.ollama_api_base.strip():
        availability["ollama"] = True
    return availability


def get_model_config(tier: str) -> ModelConfig:
    """Return the model configuration for ``tier``.

    Raises:
        ValueError: if the tier is unknown.
    """

    if tier not in MODEL_TIERS:
        raise ValueError(
            f"Unknown model tier: {tier!r}. Valid tiers: {sorted(MODEL_TIERS)}"
        )
    return MODEL_TIERS[tier]  # type: ignore[index]


def get_model_candidates(tier: str) -> list[str]:
    """Return the primary model followed by its ordered fallbacks."""

    config = get_model_config(tier)
    seen: set[str] = set()
    candidates: list[str] = []
    for model in [config.model, *config.fallbacks]:
        if model and model not in seen:
            seen.add(model)
            candidates.append(model)
    return candidates


def model_family(model: str) -> str:
    """Best-effort model family name used for verifier independence."""

    lowered = (model or "").lower()
    for family in (
        "llama",
        "gemini",
        "mistral",
        "qwen",
        "deepseek",
        "phi",
        "claude",
        "gpt",
        "gemma",
        "mixtral",
    ):
        if family in lowered:
            return family
    return lowered.split("/")[-1].split("-")[0] or "unknown"


def independent_verifier_model(answering_model: str) -> tuple[str, bool]:
    """Pick a verifier model family that differs from the answerer.

    Returns ``(model, substituted)``.  The configured verifier is preferred;
    if it shares a family with the answering model the first differing
    fallback is used instead.
    """

    verifier_config = get_model_config("verifier")
    answering_family = model_family(answering_model)
    candidates = get_model_candidates("verifier")
    if model_family(candidates[0]) != answering_family:
        return candidates[0], False
    for candidate in candidates[1:]:
        if model_family(candidate) != answering_family:
            return candidate, True
    return candidates[0], True


def estimate_cost(tier: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate equivalent list-price USD cost for one call."""

    config = get_model_config(tier)
    prompt_tokens = max(0, int(prompt_tokens))
    completion_tokens = max(0, int(completion_tokens))
    cost = (
        (prompt_tokens / 1000.0) * config.input_cost_per_1k
        + (completion_tokens / 1000.0) * config.output_cost_per_1k
    )
    return round(cost, 8)


def confidence_to_tier(confidence: float) -> str:
    """Map a confidence score to a legacy complexity label."""

    if confidence >= 0.75:
        return "easy"
    if confidence >= 0.55:
        return "moderate"
    return "high_risk"


__all__ = [
    "APIConfig",
    "AppSettings",
    "AttachmentConfig",
    "AUDIO_MAX_BYTES",
    "AUDIO_MODEL",
    "BaselineConfig",
    "BenchmarkConfig",
    "MODEL_RETRY_BACKOFF_BASE_S",
    "MODEL_RETRY_BACKOFF_MAX_S",
    "MODEL_RETRY_JITTER_S",
    "MODEL_TIERS",
    "ModelConfig",
    "ModelTier",
    "OptimizerConfig",
    "PRICING_NOTE",
    "PRICING_TABLE",
    "PROVIDER_CONFIGS",
    "PROVIDER_ENV_KEYS",
    "ProviderConfig",
    "ProviderName",
    "RetrievalConfig",
    "RoutingConfig",
    "VISION_MAX_OUTPUT_TOKENS",
    "VISION_MODEL",
    "api",
    "attachments",
    "baseline",
    "benchmark",
    "confidence_to_tier",
    "estimate_cost",
    "get_model_candidates",
    "get_model_config",
    "independent_verifier_model",
    "model_family",
    "optimizer",
    "provider_availability",
    "provider_for_model",
    "provider_key",
    "retrieval",
    "routing",
    "settings",
]
