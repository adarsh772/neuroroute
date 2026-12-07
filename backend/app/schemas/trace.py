"""Pydantic schemas and shared LangGraph state for NeuroRoute traces."""

from __future__ import annotations

import operator
from datetime import datetime, timezone
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, Field

ComplexityTier = Literal["easy", "moderate", "high_risk"]
NodeStatus = Literal["ok", "error", "skipped"]
VerifierVerdictLabel = Literal["pass", "fail", "uncertain"]
TargetTier = Literal["small", "medium", "large"]
NextAction = Literal["medium_llm", "large_llm", "finalize"]
StopReason = Literal[
    "confidence_met",
    "budget_exhausted_latency",
    "budget_exhausted_cost",
    "max_escalations",
    "unsupported",
    "error_degraded",
    "cache_hit",
]


class Budget(BaseModel):
    """Per-request execution budget."""

    max_latency_ms: int = Field(default=15000, ge=1)
    max_cost_usd: float = Field(default=0.05, ge=0.0)
    min_confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class NodeTiming(BaseModel):
    """Structured timing and metering record appended by every graph node.

    The record is deliberately flat so it can be persisted as JSON later.
    ``metadata`` carries node-specific details (retrieval hits, classifier
    decisions, tool expressions, verifier verdicts, etc.).
    """

    node: str
    status: NodeStatus
    started_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    duration_ms: float = Field(ge=0.0)
    model: str | None = None
    tier: str | None = None
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EscalationRecord(BaseModel):
    """One successful or attempted tier escalation."""

    from_tier: str
    to_tier: str
    reason: str
    confidence_score: float | None = None
    escalation_index: int = Field(ge=1)
    tokens_at_hop: int = Field(default=0, ge=0)
    cost_usd_at_hop: float = Field(default=0.0, ge=0.0)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class InferenceTraceRecord(BaseModel):
    """Serializable form of one inference trace.

    Mirrors the ``inference_traces`` table in ``docs/DATABASE.md``.  Phase 4
    will persist this model; Phase 2 only needs the schema available.
    """

    id: str
    created_at: datetime
    request_id: str | None = None
    prompt: str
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
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    total_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    baseline_cost_usd: float = Field(default=0.0, ge=0.0)
    baseline_latency_ms: float = Field(default=0.0, ge=0.0)
    baseline_source: str = "projected"
    node_timings: list[NodeTiming] = Field(default_factory=list)
    final_response: str = ""
    stop_reason: str = "confidence_met"
    cache_hit: bool = False
    citations: list[dict[str, Any]] = Field(default_factory=list)
    router_source: str | None = None
    observed_tier: str | None = None
    response_provider: str | None = None
    response_model: str | None = None
    plan_source: str = "static"
    self_consistency: dict[str, Any] = Field(default_factory=dict)
    speculative_extra_cost_usd: float = Field(default=0.0, ge=0.0)


class NeuroRouteState(TypedDict, total=False):
    """Shared state passed between LangGraph nodes.

    Phase 2 nodes read and write the keys below.  ``node_timings`` uses an
    additive reducer so every node can simply return its own timing record.
    """

    # Request
    request_id: str
    prompt: str
    budget: Budget
    budget_explicit: bool
    force_pathway: list[str] | None
    image: dict[str, Any] | None
    audio: dict[str, Any] | None

    # Estimator
    complexity_tier: ComplexityTier
    complexity_score: float
    estimator_signals: dict[str, Any]
    needs_rag: bool
    needs_tool: bool
    needs_verifier: bool
    tool_choice: str | None
    modality: dict[str, bool]
    unsupported_modality: bool
    missing_attachment: str | None
    router_source: str | None

    # Planning / execution
    target_tier: TargetTier
    planned_pathway: list[str]
    executed_pathway: list[str]
    plan_source: str
    confidence_threshold: float

    # Multimodal context
    vision_context: str
    audio_transcript: str
    used_vision: bool
    used_audio: bool

    # Retrieval
    retrieved_context: str
    retrieval_sources: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    used_rag: bool

    # Tools
    tool_name: str | None
    tool_input: str | None
    tool_result: str | None
    tool_results: list[dict[str, Any]]
    used_tools: bool

    # LLM response
    final_response: str
    response_tier: str | None
    response_model: str | None
    response_provider: str | None
    answer_logprob: float | None

    # Verification / confidence
    verifier_score: float | None
    verification: dict[str, Any] | None
    used_verifier: bool
    verifier_failed: bool
    confidence_score: float | None
    confidence_passed: bool
    confidence_breakdown: dict[str, Any]
    self_consistency: dict[str, Any]
    escalated: bool
    escalation_count: int
    escalation_reason: str | None
    escalation_history: Annotated[list[dict[str, Any]], operator.add]
    degraded: bool
    degradation_reasons: Annotated[list[str], operator.add]
    budget_decision: dict[str, Any] | None
    next_action: NextAction | None
    stop_reason: str

    # Telemetry
    node_timings: Annotated[list[NodeTiming], operator.add]
    total_latency_ms: float
    total_tokens: int
    estimated_cost_usd: float
    baseline_cost_usd: float
    baseline_latency_ms: float

    # Error surface
    error: str | None


__all__ = [
    "Budget",
    "ComplexityTier",
    "EscalationRecord",
    "InferenceTraceRecord",
    "NeuroRouteState",
    "NextAction",
    "NodeStatus",
    "NodeTiming",
    "StopReason",
    "TargetTier",
    "VerifierVerdictLabel",
]
