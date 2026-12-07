"""HTTP request and response schemas for the NeuroRoute API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import api as api_config
from app.schemas.trace import (
    Budget,
    ComplexityTier,
    InferenceTraceRecord,
    NodeTiming,
)

AllowedNode = Literal[
    "estimator",
    "vision",
    "audio",
    "retriever",
    "tool",
    "small_llm",
    "medium_llm",
    "large_llm",
    "verifier",
    "confidence",
]
BaselineMode = Literal["projected", "measured"]
AttachmentKind = Literal["image", "audio"]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Attachment(_StrictModel):
    """A base64-encoded image or audio attachment."""

    mime_type: str = Field(min_length=3, max_length=128)
    data_base64: str = Field(min_length=1)
    filename: str | None = Field(default=None, max_length=256)


class InferenceRequest(_StrictModel):
    """Request body for ``POST /api/v1/infer`` and ``/api/v1/route``."""

    prompt: str = Field(
        default="",
        max_length=api_config.max_prompt_chars,
        description="Text prompt. May be empty only when an attachment is supplied.",
    )
    budget: Budget | None = None
    force_pathway: list[AllowedNode] | None = Field(
        default=None,
        max_length=16,
        description="Optional execution-node override for debugging/demos.",
    )
    image: Attachment | None = None
    audio: Attachment | None = None

    @model_validator(mode="after")
    def _require_content(self) -> "InferenceRequest":
        if not (self.prompt or "").strip() and self.image is None and self.audio is None:
            raise ValueError("prompt must not be empty unless an attachment is supplied")
        return self


class CompareRequest(InferenceRequest):
    """Request body for ``POST /api/v1/compare``."""

    baseline_mode: BaselineMode = "projected"


class BenchmarkRunRequest(_StrictModel):
    """Request body for ``POST /api/v1/benchmark/run``."""

    run_name: str = Field(min_length=1, max_length=128)
    baseline_mode: BaselineMode | None = None
    prompt_ids: list[str] | None = Field(default=None, max_length=64)
    persist_traces: bool = True
    include_ablations: bool | None = None
    include_adversarial: bool = True


class InferenceResponse(BaseModel):
    """Flat response returned by the inference and route endpoints."""

    trace_id: str
    request_id: str
    created_at: datetime
    final_response: str
    complexity_tier: ComplexityTier
    complexity_score: float = Field(ge=0.0, le=1.0)
    planned_pathway: list[str] = Field(default_factory=list)
    executed_pathway: list[str] = Field(default_factory=list)
    used_rag: bool = False
    used_tools: bool = False
    used_verifier: bool = False
    used_vision: bool = False
    used_audio: bool = False
    escalated: bool = False
    escalation_count: int = Field(default=0, ge=0)
    escalation_reason: str | None = None
    escalation_history: list[dict[str, Any]] = Field(default_factory=list)
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence_passed: bool = False
    confidence_breakdown: dict[str, Any] = Field(default_factory=dict)
    verification: dict[str, Any] | None = None
    degraded: bool = False
    degradation_reasons: list[str] = Field(default_factory=list)
    response_tier: str | None = None
    response_provider: str | None = None
    response_model: str | None = None
    observed_tier: str | None = None
    router_source: str | None = None
    plan_source: str = "static"
    stop_reason: str = "confidence_met"
    cache_hit: bool = False
    citations: list[dict[str, Any]] = Field(default_factory=list)
    self_consistency: dict[str, Any] = Field(default_factory=dict)
    speculative_extra_cost_usd: float = Field(default=0.0, ge=0.0)
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    total_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    baseline_cost_usd: float = Field(default=0.0, ge=0.0)
    baseline_latency_ms: float = Field(default=0.0, ge=0.0)
    baseline_source: str = "projected"
    cost_savings_usd: float = 0.0
    cost_savings_pct: float = 0.0
    latency_savings_ms: float = 0.0
    latency_savings_pct: float = 0.0
    node_timings: list[NodeTiming] = Field(default_factory=list)


class TraceSummary(BaseModel):
    """Compact trace row used by trace-history tables."""

    trace_id: str
    created_at: datetime
    prompt: str
    complexity_tier: ComplexityTier
    complexity_score: float = Field(ge=0.0, le=1.0)
    planned_pathway: list[str] = Field(default_factory=list)
    executed_pathway: list[str] = Field(default_factory=list)
    used_rag: bool = False
    used_tools: bool = False
    used_verifier: bool = False
    escalated: bool = False
    escalation_count: int = Field(default=0, ge=0)
    escalation_reason: str | None = None
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence_passed: bool = False
    degraded: bool = False
    degradation_reasons: list[str] = Field(default_factory=list)
    response_tier: str | None = None
    router_source: str | None = None
    observed_tier: str | None = None
    stop_reason: str = "confidence_met"
    cache_hit: bool = False
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    total_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    baseline_cost_usd: float = Field(default=0.0, ge=0.0)
    baseline_latency_ms: float = Field(default=0.0, ge=0.0)


class TraceDetail(InferenceTraceRecord):
    """Full persisted trace, including node timings and escalation history."""

    trace_id: str


class TraceListResponse(BaseModel):
    items: list[TraceSummary] = Field(default_factory=list)
    total: int = Field(default=0, ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class MetricsResponse(BaseModel):
    total_requests: int = Field(default=0, ge=0)
    total_adaptive_cost_usd: float = 0.0
    total_baseline_cost_usd: float = 0.0
    cost_savings_usd: float = 0.0
    cost_savings_pct: float = 0.0
    avg_adaptive_latency_ms: float = 0.0
    avg_baseline_latency_ms: float = 0.0
    latency_savings_ms: float = 0.0
    latency_savings_pct: float = 0.0
    avg_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    escalation_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    degraded_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    total_tokens: int = Field(default=0, ge=0)
    tier_counts: dict[str, int] = Field(default_factory=dict)
    cache_hits: int = Field(default=0, ge=0)
    cache_hit_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    fallback_events: int = Field(default=0, ge=0)
    stop_reason_counts: dict[str, int] = Field(default_factory=dict)
    window_start: datetime | None = None
    window_end: datetime | None = None
    generated_at: datetime


class BaselineResponse(BaseModel):
    mode: BaselineMode
    model: str
    tier: str = "large"
    label: str = "fixed-large"
    latency_ms: float = Field(ge=0.0)
    cost_usd: float = Field(ge=0.0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    final_response: str | None = None
    cached: bool = False


class SavingsResponse(BaseModel):
    cost_savings_usd: float = 0.0
    cost_savings_pct: float = 0.0
    latency_savings_ms: float = 0.0
    latency_savings_pct: float = 0.0


class CompareResponse(BaseModel):
    adaptive: InferenceResponse
    fixed: BaselineResponse
    savings: SavingsResponse


class BenchmarkPromptResult(BaseModel):
    prompt_id: str
    category: str
    split: str = "core"
    prompt: str
    expected_tier: str | None = None
    observed_tier: str | None = None
    router_correct: bool = False
    requires_tool: bool = False
    requires_rag: bool = False
    used_tool: bool = False
    used_rag: bool = False
    adaptive_cost_usd: float = 0.0
    baseline_cost_usd: float = 0.0
    adaptive_latency_ms: float = 0.0
    baseline_latency_ms: float = 0.0
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence_passed: bool = False
    degraded: bool = False
    escalated: bool = False
    stop_reason: str = "confidence_met"
    cache_hit: bool = False
    keyword_accuracy: float = Field(default=0.0, ge=0.0, le=1.0)
    judge_accuracy: float = Field(default=0.0, ge=0.0, le=1.0)
    combined_accuracy: float = Field(default=0.0, ge=0.0, le=1.0)
    judge_available: bool = False
    correct: bool = False
    trace_id: str | None = None
    response_model: str | None = None
    response_tier: str | None = None


class BenchmarkRunResponse(BaseModel):
    run_id: str
    run_name: str
    created_at: datetime
    dataset_size: int = Field(ge=0)
    baseline_mode: BaselineMode
    measured: bool = True
    fixed_avg_latency_ms: float = 0.0
    adaptive_avg_latency_ms: float = 0.0
    fixed_p50_latency_ms: float = 0.0
    fixed_p95_latency_ms: float = 0.0
    adaptive_p50_latency_ms: float = 0.0
    adaptive_p95_latency_ms: float = 0.0
    fixed_total_cost_usd: float = 0.0
    adaptive_total_cost_usd: float = 0.0
    cost_savings_usd: float = 0.0
    cost_savings_pct: float = 0.0
    latency_savings_ms: float = 0.0
    latency_savings_pct: float = 0.0
    accuracy_retention_pct: float = 0.0
    adaptive_accuracy_pct: float = 0.0
    fixed_large_accuracy_pct: float = 0.0
    fixed_small_accuracy_pct: float = 0.0
    router_accuracy_pct: float = 0.0
    escalation_rate: float = 0.0
    cache_hit_rate: float = 0.0
    fallback_events: int = 0
    tier_distribution: dict[str, int] = Field(default_factory=dict)
    calibration: dict[str, Any] = Field(default_factory=dict)
    ablations: dict[str, Any] = Field(default_factory=dict)
    results: list[BenchmarkPromptResult] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)


class ProviderStatus(BaseModel):
    name: str
    configured: bool = False
    status: str = "unconfigured"
    models: list[str] = Field(default_factory=list)
    missing_models: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    error: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: dict[str, Any]
    ollama: dict[str, Any]
    provider: dict[str, Any]
    providers: dict[str, ProviderStatus] = Field(default_factory=dict)
    version: str
    uptime_s: float = 0.0


class PolicyResponse(BaseModel):
    version: int = 1
    active: bool = False
    created_at: datetime | None = None
    policy: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)


class RetrainRequest(_StrictModel):
    min_samples: int | None = Field(default=None, ge=1, le=10000)
    activate: bool = True


class RetrainResponse(BaseModel):
    trained: bool
    version: int = 0
    samples_used: int = 0
    message: str = ""
    policy: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)


class RollbackRequest(_StrictModel):
    version: int = Field(ge=1)


class OptimizerCurveResponse(BaseModel):
    available: bool = False
    path: str | None = None
    command: str = "python scripts/run_optimizer_curve.py --rounds 4"
    rounds: list[dict[str, Any]] = Field(default_factory=list)
    before: dict[str, Any] = Field(default_factory=dict)
    after: dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime | None = None


class CalibrationResponse(BaseModel):
    total_requests: int = Field(default=0, ge=0)
    bins: int = Field(default=10, ge=1)
    ece: float = Field(default=0.0, ge=0.0)
    curve: list[dict[str, Any]] = Field(default_factory=list)
    generated_at: datetime


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


__all__ = [
    "AllowedNode",
    "Attachment",
    "AttachmentKind",
    "BaselineMode",
    "BaselineResponse",
    "BenchmarkPromptResult",
    "BenchmarkRunRequest",
    "BenchmarkRunResponse",
    "CalibrationResponse",
    "CompareRequest",
    "CompareResponse",
    "ErrorDetail",
    "ErrorResponse",
    "HealthResponse",
    "InferenceRequest",
    "InferenceResponse",
    "MetricsResponse",
    "PolicyResponse",
    "ProviderStatus",
    "RetrainRequest",
    "RetrainResponse",
    "SavingsResponse",
    "TraceDetail",
    "TraceListResponse",
    "TraceSummary",
]
