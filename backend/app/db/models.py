"""SQLAlchemy models for the NeuroRoute database schema."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for all NeuroRoute tables."""


class InferenceTrace(Base):
    """Stores every execution trace, routing decision, and performance metric."""

    __tablename__ = "inference_traces"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )
    request_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    complexity_tier: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True
    )
    complexity_score: Mapped[float] = mapped_column(Float, nullable=False)
    planned_pathway: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    executed_pathway: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    used_rag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    used_tools: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    used_verifier: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    used_vision: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    used_audio: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    escalated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    escalation_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    escalation_reason: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    escalation_history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_passed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    confidence_breakdown: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    verification: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    degraded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    degradation_reasons: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    response_tier: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    total_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="projected"
    )
    node_timings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    final_response: Mapped[str] = mapped_column(Text, nullable=False)
    stop_reason: Mapped[str] = mapped_column(
        String(40), nullable=False, default="confidence_met"
    )
    cache_hit: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    router_source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    observed_tier: Mapped[str | None] = mapped_column(String(20), nullable=True)
    response_provider: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )
    response_model: Mapped[str | None] = mapped_column(String(160), nullable=True)
    plan_source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="static"
    )
    self_consistency: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    speculative_extra_cost_usd: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0
    )


class BenchmarkRun(Base):
    """Stores a Fixed-vs-Adaptive benchmark comparison run."""

    __tablename__ = "benchmark_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    run_name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    dataset_size: Mapped[int] = mapped_column(Integer, nullable=False)
    fixed_avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    adaptive_avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    fixed_total_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    adaptive_total_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_retention_pct: Mapped[float] = mapped_column(Float, nullable=False)
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True, default=dict
    )
    adaptive_accuracy_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0
    )
    fixed_large_accuracy_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0
    )
    fixed_small_accuracy_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0
    )
    measured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

    __table_args__ = (Index("ix_benchmark_runs_created", "created_at"),)


class PolicyState(Base):
    """Versioned self-optimization policy learned from persisted traces."""

    __tablename__ = "policy_state"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, index=True
    )
    policy_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    metrics_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )

    __table_args__ = (
        Index("ix_policy_state_active_version", "active", "version"),
    )


__all__ = [
    "Base",
    "BenchmarkRun",
    "InferenceTrace",
    "PolicyState",
    "utcnow",
]
