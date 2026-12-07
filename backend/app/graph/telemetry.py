"""Telemetry aggregation for completed graph runs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.trace import NodeTiming


class TelemetrySummary(BaseModel):
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    total_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    node_count: int = Field(default=0, ge=0)


def _value(timing: Any, name: str) -> float:
    if isinstance(timing, Mapping):
        raw = timing.get(name, 0.0)
    else:
        raw = getattr(timing, name, 0.0)
    try:
        return float(raw or 0.0)
    except (TypeError, ValueError):
        return 0.0


def summarize_timings(timings: list[NodeTiming] | list[dict[str, Any]]) -> TelemetrySummary:
    """Aggregate ordered node timings without reordering them."""

    return TelemetrySummary(
        total_latency_ms=round(
            sum(_value(timing, "duration_ms") for timing in timings), 4
        ),
        total_tokens=sum(
            int(_value(timing, "total_tokens")) for timing in timings
        ),
        estimated_cost_usd=round(
            sum(_value(timing, "cost_usd") for timing in timings), 8
        ),
        node_count=len(timings),
    )


__all__ = ["TelemetrySummary", "summarize_timings"]
