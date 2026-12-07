"""Phase 3 control-plane nodes: planner, escalation gate, and finalizer."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timezone
from typing import Any

from app.config import routing
from app.core.metrics import projected_baseline
from app.core.optimizer import apply_policy_to_plan
from app.graph.budget import evaluate_escalation
from app.graph.state import (
    append_pathway,
    default_latency_budget_ms,
    escalation_record,
    llm_node_for_tier,
    tier_from_complexity,
)
from app.graph.telemetry import summarize_timings
from app.schemas.trace import Budget, NodeTiming

logger = logging.getLogger(__name__)

NodeFunction = Callable[[Mapping[str, Any]], Awaitable[dict[str, Any]]]

_ALLOWED_FORCE_NODES = {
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
}


def _timing(
    node: str,
    started_at: datetime,
    started: float,
    *,
    status: str = "ok",
    error: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> NodeTiming:
    return NodeTiming(
        node=node,
        status=status,  # type: ignore[arg-type]
        started_at=started_at,
        duration_ms=(time.perf_counter() - started) * 1000.0,
        error=error,
        metadata=metadata or {},
    )


def _budget_latency_ms(state: Mapping[str, Any]) -> int:
    budget = state.get("budget")
    if isinstance(budget, Mapping):
        value = budget.get("max_latency_ms", routing.max_latency_ms)
    else:
        value = getattr(budget, "max_latency_ms", routing.max_latency_ms)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(routing.max_latency_ms)


def _planned_pathway(
    *,
    needs_rag: bool,
    needs_tool: bool,
    needs_verifier: bool,
    target_tier: str,
    use_vision: bool = False,
    use_audio: bool = False,
) -> list[str]:
    pathway = ["estimator"]
    if use_vision:
        pathway.append("vision")
    if use_audio:
        pathway.append("audio")
    if needs_rag:
        pathway.append("retriever")
    if needs_tool:
        pathway.append("tool")
    pathway.append(llm_node_for_tier(target_tier))
    if needs_verifier:
        pathway.append("verifier")
    pathway.append("confidence")
    return pathway


def _multimodal_flags(state: Mapping[str, Any]) -> tuple[bool, bool]:
    """Return ``(has_image, has_audio)`` from supplied attachments."""

    image = state.get("image")
    audio = state.get("audio")
    has_image = bool(isinstance(image, Mapping) and image.get("data_base64")) or bool(
        image and not isinstance(image, Mapping)
    )
    has_audio = bool(isinstance(audio, Mapping) and audio.get("data_base64")) or bool(
        audio and not isinstance(audio, Mapping)
    )
    return has_image, has_audio


def _forced_plan(state: Mapping[str, Any]) -> tuple[list[str], str, bool, bool, bool] | None:
    forced = state.get("force_pathway")
    if not forced:
        return None

    pathway = [
        node for node in forced if node in _ALLOWED_FORCE_NODES
    ]
    if "estimator" not in pathway:
        pathway.insert(0, "estimator")
    if "confidence" not in pathway:
        pathway.append("confidence")

    if "large_llm" in pathway:
        target_tier = "large"
    elif "medium_llm" in pathway:
        target_tier = "medium"
    else:
        target_tier = "small"

    needs_rag = "retriever" in pathway
    needs_tool = "tool" in pathway
    high_risk = state.get("complexity_tier") == "high_risk"
    needs_verifier = (
        "verifier" in pathway or target_tier == "large" or high_risk
    )
    if needs_verifier and "verifier" not in pathway:
        pathway.insert(len(pathway) - 1, "verifier")
    return pathway, target_tier, needs_rag, needs_tool, needs_verifier


async def planner_node(state: Mapping[str, Any]) -> dict[str, Any]:
    """Translate estimator signals (or a forced pathway) into an execution plan."""

    started = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    unsupported = bool(state.get("unsupported_modality", False))
    forced = _forced_plan(state)
    has_image, has_audio = _multimodal_flags(state)
    use_vision = bool(has_image or state.get("used_vision"))
    use_audio = bool(has_audio or state.get("used_audio"))
    plan_source = "static"
    complexity_tier = str(state.get("complexity_tier") or "easy")
    confidence_threshold = float(
        state.get("confidence_threshold")
        or routing.default_confidence_threshold
    )

    if unsupported and not (use_vision or use_audio):
        planned = ["estimator", "finalize"]
        target_tier = str(state.get("target_tier") or "small")
        needs_rag = bool(state.get("needs_rag", False))
        needs_tool = bool(state.get("needs_tool", False))
        needs_verifier = bool(state.get("needs_verifier", False))
    elif forced is not None:
        planned, target_tier, needs_rag, needs_tool, needs_verifier = forced
        if "vision" in planned:
            use_vision = True
        if "audio" in planned:
            use_audio = True
        planned = _planned_pathway(
            needs_rag=needs_rag,
            needs_tool=needs_tool,
            needs_verifier=needs_verifier,
            target_tier=target_tier,
            use_vision=use_vision,
            use_audio=use_audio,
        )
    else:
        target_tier = tier_from_complexity(complexity_tier)  # type: ignore[arg-type]
        needs_rag = bool(state.get("needs_rag", False))
        needs_tool = bool(state.get("needs_tool", False))
        needs_verifier = bool(state.get("needs_verifier", False))

        # A simple prompt that needs retrieval or a tool is no longer a direct
        # small-model request; route it through the medium augmented path.
        if target_tier == "small" and (needs_rag or needs_tool):
            target_tier = "medium"
        if complexity_tier == "high_risk" or target_tier == "large":
            needs_verifier = True

        # Closed-loop policy override: measured outcomes can move the starting
        # tier and the confidence threshold for this complexity bucket.
        modality = (
            "vision" if use_vision else "audio" if use_audio else "text"
        )
        overrides = apply_policy_to_plan(
            complexity_tier=complexity_tier,
            target_tier=target_tier,
            needs_rag=needs_rag,
            needs_tool=needs_tool,
            needs_verifier=needs_verifier,
            confidence_threshold=confidence_threshold,
            modality=modality,
        )
        if overrides is not None:
            target_tier = overrides["target_tier"]
            needs_rag = overrides["needs_rag"]
            needs_tool = overrides["needs_tool"]
            needs_verifier = overrides["needs_verifier"]
            confidence_threshold = overrides["confidence_threshold"]
            plan_source = overrides["plan_source"]
            if target_tier == "small" and (needs_rag or needs_tool):
                target_tier = "medium"

        planned = _planned_pathway(
            needs_rag=needs_rag,
            needs_tool=needs_tool,
            needs_verifier=needs_verifier,
            target_tier=target_tier,
            use_vision=use_vision,
            use_audio=use_audio,
        )

    next_action = (
        "finalize" if unsupported and not (use_vision or use_audio) else None
    )

    # Scale the implicit default latency budget by the resolved pathway.  A
    # request that supplied an explicit budget keeps it byte-for-byte.
    resolved_budget: Budget | None = None
    if not bool(state.get("budget_explicit", False)):
        current = state.get("budget")
        if isinstance(current, Budget):
            base = current.model_dump()
        elif isinstance(current, Mapping):
            base = dict(current)
        else:
            base = {}
        resolved_budget = Budget(
            max_latency_ms=default_latency_budget_ms(
                complexity_tier,
                target_tier,
                needs_verifier=needs_verifier,
            ),
            max_cost_usd=float(base.get("max_cost_usd", routing.max_cost_usd)),
            min_confidence=float(
                base.get(
                    "min_confidence",
                    routing.default_confidence_threshold,
                )
            ),
        )

    timing = _timing(
        "planner",
        started_at,
        started,
        metadata={
            "target_tier": target_tier,
            "planned_pathway": planned,
            "forced_pathway": bool(forced),
            "unsupported_modality": unsupported,
            "plan_source": plan_source,
            "use_vision": use_vision,
            "use_audio": use_audio,
            "complexity_tier": complexity_tier,
            "budget_explicit": bool(state.get("budget_explicit", False)),
            "budget_ms": (
                resolved_budget.max_latency_ms
                if resolved_budget is not None
                else _budget_latency_ms(state)
            ),
        },
    )

    updates: dict[str, Any] = {
        "target_tier": target_tier,
        "planned_pathway": planned,
        "needs_rag": needs_rag,
        "needs_tool": needs_tool,
        "needs_verifier": needs_verifier,
        "next_action": next_action,
        "plan_source": plan_source,
        "confidence_threshold": confidence_threshold,
        "node_timings": [timing],
    }
    if resolved_budget is not None:
        updates["budget"] = resolved_budget
    if unsupported and not (use_vision or use_audio):
        updates["degraded"] = True
        updates["degradation_reasons"] = ["unsupported_modality"]
        updates["escalation_reason"] = "unsupported_modality"
        updates["stop_reason"] = "unsupported"
    return updates


def _escalation_reason(state: Mapping[str, Any]) -> str:
    if state.get("verifier_failed"):
        return "verifier_failed"
    if state.get("error") and not str(state.get("final_response") or "").strip():
        return "model_failure"
    return "confidence_below_threshold"


def _stop_reason_from_decision(reason: str) -> str:
    if reason == "latency_budget_exhausted":
        return "budget_exhausted_latency"
    if reason == "cost_budget_exhausted":
        return "budget_exhausted_cost"
    if reason in {
        "max_escalations_reached",
        "max_tier_reached",
        "non_monotonic_escalation",
    }:
        return "max_escalations"
    return "confidence_met"


async def escalation_gate_node(state: Mapping[str, Any]) -> dict[str, Any]:
    """Pass, escalate one tier, or finalize degraded when the budget is spent."""

    started = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    decision = evaluate_escalation(state)
    confidence_passed = bool(state.get("confidence_passed", False))
    confidence_score = float(state.get("confidence_score") or 0.0)
    threshold = float(
        state.get("confidence_threshold")
        or routing.default_confidence_threshold
    )

    if confidence_passed:
        # Optional speculative escalation for borderline passes: when enabled,
        # a slightly-above-threshold answer may buy the next tier while the
        # extra projected cost stays within the configured allowance.
        speculative = (
            routing.speculative_enabled
            and decision.allowed
            and decision.next_tier is not None
            and confidence_score < min(0.99, threshold + 0.04)
            and decision.projected_cost_usd
            <= float(routing.speculative_extra_cost_usd) + 1e-9
        )
        if speculative and decision.next_tier is not None:
            escalation_count = int(state.get("escalation_count", 0) or 0) + 1
            record = escalation_record(
                from_tier=decision.current_tier,
                to_tier=decision.next_tier,
                reason="speculative_borderline",
                confidence_score=state.get("confidence_score"),
                escalation_index=escalation_count,
                total_tokens=int(state.get("total_tokens", 0) or 0),
                estimated_cost_usd=float(
                    state.get("estimated_cost_usd", 0.0) or 0.0
                ),
            )
            timing = _timing(
                "escalation_gate",
                started_at,
                started,
                metadata={
                    "decision": decision.model_dump(),
                    "action": "speculative_escalate",
                    "reason": "speculative_borderline",
                },
            )
            return {
                "target_tier": decision.next_tier,
                "escalation_count": escalation_count,
                "escalated": True,
                "escalation_reason": "speculative_borderline",
                "escalation_history": [record],
                "needs_verifier": bool(state.get("needs_verifier", False))
                or decision.next_tier == "large",
                "next_action": f"{decision.next_tier}_llm",
                "speculative_extra_cost_usd": round(
                    float(decision.projected_cost_usd), 8
                ),
                "budget_decision": decision.model_dump(),
                "node_timings": [timing],
            }

        timing = _timing(
            "escalation_gate",
            started_at,
            started,
            metadata={"decision": decision.model_dump(), "action": "finalize"},
        )
        return {
            "next_action": "finalize",
            "stop_reason": "confidence_met",
            # Preserve the reason for any escalation that already happened.
            "escalation_reason": state.get("escalation_reason"),
            "budget_decision": decision.model_dump(),
            "node_timings": [timing],
        }

    if decision.allowed and decision.next_tier is not None:
        reason = _escalation_reason(state)
        escalation_count = int(state.get("escalation_count", 0) or 0) + 1
        record = escalation_record(
            from_tier=decision.current_tier,
            to_tier=decision.next_tier,
            reason=reason,
            confidence_score=state.get("confidence_score"),
            escalation_index=escalation_count,
            total_tokens=int(state.get("total_tokens", 0) or 0),
            estimated_cost_usd=float(
                state.get("estimated_cost_usd", 0.0) or 0.0
            ),
        )
        timing = _timing(
            "escalation_gate",
            started_at,
            started,
            metadata={
                "decision": decision.model_dump(),
                "action": "escalate",
                "reason": reason,
            },
        )
        return {
            "target_tier": decision.next_tier,
            "escalation_count": escalation_count,
            "escalated": True,
            "escalation_reason": reason,
            "escalation_history": [record],
            "needs_verifier": bool(state.get("needs_verifier", False))
            or decision.next_tier == "large",
            "next_action": f"{decision.next_tier}_llm",
            "budget_decision": decision.model_dump(),
            "node_timings": [timing],
        }

    reason = decision.reason
    timing = _timing(
        "escalation_gate",
        started_at,
        started,
        metadata={
            "decision": decision.model_dump(),
            "action": "finalize_degraded",
            "reason": reason,
        },
    )
    return {
        "next_action": "finalize",
        "escalation_reason": reason,
        "stop_reason": _stop_reason_from_decision(reason),
        "degraded": True,
        "degradation_reasons": [reason],
        "budget_decision": decision.model_dump(),
        "node_timings": [timing],
    }


def _fallback_response(state: Mapping[str, Any]) -> str:
    if state.get("unsupported_modality"):
        return (
            "This request requires image or audio input, which this NeuroRoute "
            "deployment does not support yet. Please send a text-only request."
        )
    if state.get("error"):
        return (
            "I couldn't complete this request because model execution failed. "
            "Please retry, reduce the request scope, or check local model "
            "availability."
        )
    return (
        "I couldn't produce a complete answer within the configured routing "
        "budget. Please retry or increase the request budget."
    )


async def finalize_node(state: Mapping[str, Any]) -> dict[str, Any]:
    """Finalize the answer and reconcile all telemetry."""

    started = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    answer = str(state.get("final_response") or "").strip()
    new_reasons: list[str] = []
    degraded = bool(state.get("degraded", False))
    existing_reasons = set(state.get("degradation_reasons") or [])

    def add_reason(reason: str) -> None:
        if reason not in existing_reasons and reason not in new_reasons:
            new_reasons.append(reason)

    if not answer:
        answer = _fallback_response(state)
        degraded = True
        if state.get("unsupported_modality"):
            add_reason("unsupported_modality")
        elif state.get("error"):
            add_reason("model_failure")
        else:
            add_reason("empty_response")

    current_tier = str(
        state.get("target_tier") or state.get("response_tier") or "small"
    )
    if not state.get("confidence_passed", False) and current_tier == "large":
        degraded = True
        add_reason("max_tier_reached_low_confidence")
    if state.get("verifier_failed"):
        degraded = True
        add_reason("verifier_failed")

    confidence_passed = bool(state.get("confidence_passed", False))
    stop_reason = str(state.get("stop_reason") or "")
    multimodal_used = bool(state.get("used_vision") or state.get("used_audio"))
    if state.get("cache_hit"):
        stop_reason = "cache_hit"
    elif state.get("unsupported_modality") and not multimodal_used:
        stop_reason = "unsupported"
    elif state.get("error") and not str(state.get("final_response") or "").strip():
        stop_reason = "error_degraded"
    elif confidence_passed:
        stop_reason = "confidence_met"
    elif stop_reason in {
        "budget_exhausted_latency",
        "budget_exhausted_cost",
        "max_escalations",
    }:
        pass
    elif current_tier == "large":
        stop_reason = "max_escalations"
    else:
        stop_reason = "error_degraded"

    timing = _timing(
        "finalize",
        started_at,
        started,
        metadata={
            "degraded": degraded,
            "confidence_passed": confidence_passed,
            "escalation_count": int(state.get("escalation_count", 0) or 0),
            "stop_reason": stop_reason,
        },
    )
    timings = list(state.get("node_timings") or []) + [timing]
    summary = summarize_timings(timings)

    total_tokens = max(
        int(state.get("total_tokens", 0) or 0), summary.total_tokens
    )
    total_cost = max(
        float(state.get("estimated_cost_usd", 0.0) or 0.0),
        summary.estimated_cost_usd,
    )
    escalation_count = int(state.get("escalation_count", 0) or 0)

    escalation_reason = state.get("escalation_reason")
    if escalation_reason is None and not state.get("confidence_passed", False):
        breakdown = state.get("confidence_breakdown")
        if isinstance(breakdown, Mapping) and breakdown.get("reasons"):
            escalation_reason = "confidence_below_threshold"

    baseline = projected_baseline(str(state.get("prompt") or ""), answer)

    return {
        "final_response": answer,
        "degraded": degraded,
        "degradation_reasons": new_reasons,
        "escalated": escalation_count > 0,
        "escalation_reason": escalation_reason,
        "total_latency_ms": summary.total_latency_ms,
        "total_tokens": total_tokens,
        "estimated_cost_usd": total_cost,
        "baseline_cost_usd": baseline.cost_usd,
        "baseline_latency_ms": baseline.latency_ms,
        "stop_reason": stop_reason,
        "node_timings": [timing],
    }


def _timing_was_skipped(timing: Any) -> bool:
    if isinstance(timing, Mapping):
        return timing.get("status") == "skipped"
    return getattr(timing, "status", None) == "skipped"


def make_traced_node(name: str, node: NodeFunction) -> NodeFunction:
    """Wrap a computational node so it appends to ``executed_pathway``."""

    async def traced(state: Mapping[str, Any]) -> dict[str, Any]:
        updates = await node(state)
        pathway = updates.get("executed_pathway")
        node_timings = updates.get("node_timings") or []
        skipped = bool(node_timings) and all(
            _timing_was_skipped(timing) for timing in node_timings
        )

        if skipped and pathway is None:
            # A skipped node is visible in node_timings but is not an executed
            # step in the pathway.
            pathway = list(state.get("executed_pathway") or [])
        elif pathway is None:
            pathway = append_pathway(state, name)
        else:
            pathway = list(pathway)
            if not skipped and (not pathway or pathway[-1] != name):
                pathway.append(name)
        result = dict(updates)
        result["executed_pathway"] = pathway
        return result

    traced.__name__ = f"traced_{name}"
    return traced


__all__ = [
    "escalation_gate_node",
    "finalize_node",
    "make_traced_node",
    "planner_node",
]
