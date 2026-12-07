"""Confidence estimation and escalation gating inputs.

The verifier returns a raw score; this module combines it with structural
answer checks, hedging detection, and RAG/tool grounding signals to produce the
final ``confidence_score`` used by the graph.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.config import routing
from app.schemas.trace import NodeTiming

_HEDGE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (phrase, re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.IGNORECASE))
    for phrase in (
        "i think",
        "i believe",
        "maybe",
        "perhaps",
        "possibly",
        "probably",
        "not sure",
        "i'm not sure",
        "uncertain",
        "it depends",
        "as an ai",
        "may or may not",
        "unclear",
        "cannot be certain",
        "hard to say",
    )
]

_STRUCTURAL_WEIGHTS: dict[str, float] = {
    "non_empty": 0.20,
    "useful_length": 0.15,
    "not_truncated": 0.15,
    "no_delimiter_leak": 0.15,
    "no_repetition": 0.10,
    "no_refusal": 0.10,
    "no_tool_error": 0.15,
}

_DELIMITER_LEAKS = (
    "</retrieved_context>",
    "<retrieved_context>",
    "</tool_result>",
    "<tool_result>",
    "</candidate_answer>",
    "<candidate_answer>",
)

_REFUSAL_PREFIXES = (
    "i cannot",
    "i can't",
    "i am unable",
    "i'm unable",
    "i don't know",
    "i do not know",
    "unable to",
)


class ConfidenceResult(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    threshold: float = Field(ge=0.0, le=1.0)
    passed: bool
    verifier_score: float | None = None
    structural_score: float = Field(ge=0.0, le=1.0)
    hedging_penalty: float = Field(ge=0.0)
    grounding_bonus: float = Field(ge=0.0)
    signal_penalty: float = Field(ge=0.0)
    verifier_failed: bool = False
    degraded: bool = False
    checks: dict[str, bool] = Field(default_factory=dict)
    hedging_flags: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    caps_applied: list[str] = Field(default_factory=list)
    # Optional calibration signals.  Both are ``None`` (and therefore inert)
    # unless the provider returned logprobs or self-consistency sampling ran.
    logprob_score: float | None = None
    self_consistency_score: float | None = None
    signals_used: list[str] = Field(default_factory=list)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _budget_value(state: Mapping[str, Any], name: str, default: Any) -> Any:
    budget = state.get("budget")
    if budget is None:
        return default
    if isinstance(budget, Mapping):
        return budget.get(name, default)
    return getattr(budget, name, default)


def detect_hedging(answer: str) -> tuple[list[str], float]:
    """Return distinct hedging phrases and their confidence penalty."""

    text = answer or ""
    flags: list[str] = []
    for phrase, pattern in _HEDGE_PATTERNS:
        if pattern.search(text):
            flags.append(phrase)

    penalty = min(
        routing.max_hedging_penalty,
        routing.hedging_penalty_per_phrase * len(flags),
    )
    lowered = text.strip().lower()
    if flags and any(lowered.startswith(flag) for flag in flags):
        penalty = min(
            routing.max_hedging_penalty,
            penalty + routing.hedging_penalty_per_phrase,
        )
    return flags, round(penalty, 4)


def _has_repetition(answer: str) -> bool:
    lines = [line.strip().lower() for line in answer.splitlines() if line.strip()]
    if any(lines.count(line) > 2 for line in set(lines)):
        return True

    words = re.findall(r"\w+", answer.lower())
    if len(words) < 12:
        return False
    grams = [" ".join(words[index : index + 4]) for index in range(len(words) - 3)]
    return any(grams.count(gram) > 3 for gram in set(grams))


def _extract_tool_number(tool_result: str) -> str | None:
    matches = re.findall(r"[-+]?\d+(?:\.\d+)?", tool_result or "")
    return matches[-1] if matches else None


def run_structural_checks(state: Mapping[str, Any]) -> tuple[dict[str, bool], float]:
    """Run deterministic answer-structure checks."""

    answer = str(state.get("final_response") or "")
    stripped = answer.strip()
    used_tools = bool(state.get("used_tools", False))
    tool_result = str(state.get("tool_result") or "")

    checks: dict[str, bool] = {
        "non_empty": bool(stripped),
        "useful_length": bool(stripped)
        and (
            len(stripped) >= routing.min_answer_chars
            or (used_tools and any(char.isdigit() for char in stripped))
        ),
        "not_truncated": bool(stripped)
        and (
            len(stripped) < 40
            or stripped[-1] in ".!?)]}\"'"
        ),
        "no_delimiter_leak": not any(
            delimiter in answer for delimiter in _DELIMITER_LEAKS
        ),
        "no_repetition": bool(stripped) and not _has_repetition(stripped),
        "no_refusal": bool(stripped)
        and not any(
            stripped.lower().startswith(prefix) for prefix in _REFUSAL_PREFIXES
        ),
        "no_tool_error": not (
            used_tools and tool_result.lower().startswith("tool error")
        ),
    }
    score = sum(
        weight for name, weight in _STRUCTURAL_WEIGHTS.items() if checks.get(name)
    )
    return checks, round(_clamp(score), 4)


def _verifier_state(
    state: Mapping[str, Any],
) -> tuple[float | None, str | None, bool, bool]:
    """Return verifier score, verdict, available flag, failed flag."""

    verification = state.get("verification")
    score = state.get("verifier_score")
    if score is not None:
        try:
            score = _clamp(float(score))
        except (TypeError, ValueError):
            score = None

    if not isinstance(verification, Mapping):
        return score, None, False, bool(state.get("needs_verifier", False))

    if verification.get("skipped"):
        # The verifier deliberately did not call a model (for example because
        # the LLM produced no answer).  That is not a verifier failure.
        return None, None, False, False

    parsed = bool(verification.get("parsed", True))
    error = verification.get("error")
    verdict = verification.get("verdict")
    available = parsed and not error and score is not None
    failed = bool(state.get("needs_verifier", False)) and not available
    return score, str(verdict) if verdict else None, available, failed


def _rag_bonus(state: Mapping[str, Any], answer: str) -> tuple[float, bool]:
    if not state.get("used_rag"):
        return 0.0, False
    sources = state.get("retrieval_sources") or []
    lowered = answer.lower()
    cited = False
    for source in sources:
        if not isinstance(source, Mapping):
            continue
        title = str(source.get("title") or "").strip().lower()
        if len(title) >= 4 and title in lowered:
            cited = True
            break
    if cited:
        return routing.confidence_rag_bonus, True
    return 0.0, False


def _logprob_confidence(state: Mapping[str, Any]) -> float | None:
    """Translate a mean token logprob into a probability-like score."""

    if not routing.use_logprobs:
        return None
    raw = state.get("answer_logprob")
    if raw is None:
        breakdown = state.get("self_consistency")
        if isinstance(breakdown, Mapping):
            raw = breakdown.get("mean_logprob")
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    # Mean token logprobs are <= 0.  A positive value is not a logprob.
    if value > 0 or not math.isfinite(value):
        return None
    return _clamp(math.exp(max(-20.0, value)))


def _self_consistency_confidence(state: Mapping[str, Any]) -> float | None:
    """Read the agreement fraction produced by self-consistency sampling."""

    breakdown = state.get("self_consistency")
    if not isinstance(breakdown, Mapping):
        return None
    for key in ("agreement", "agreement_score", "consistency"):
        raw = breakdown.get(key)
        if raw is None:
            continue
        try:
            return _clamp(float(raw))
        except (TypeError, ValueError):
            continue
    return None


def _tool_bonus(state: Mapping[str, Any], answer: str) -> tuple[float, bool]:
    if not state.get("used_tools"):
        return 0.0, False
    tool_result = str(state.get("tool_result") or "")
    if tool_result.lower().startswith("tool error"):
        return 0.0, False
    value = _extract_tool_number(tool_result)
    if value and value in answer:
        return routing.confidence_tool_bonus, True
    return 0.0, False


def compute_confidence(
    state: Mapping[str, Any],
    threshold: float | None = None,
) -> ConfidenceResult:
    """Compute the final confidence score for the current answer."""

    answer = str(state.get("final_response") or "")
    checks, structural_score = run_structural_checks(state)
    hedging_flags, hedging_penalty = detect_hedging(answer)

    if threshold is None:
        threshold = float(
            _budget_value(
                state,
                "min_confidence",
                routing.default_confidence_threshold,
            )
        )
    threshold = _clamp(threshold)

    if not answer.strip():
        reasons = ["empty_response"]
        if state.get("error"):
            reasons.append("model_failure")
        return ConfidenceResult(
            score=0.0,
            threshold=round(threshold, 4),
            passed=False,
            verifier_score=None,
            structural_score=0.0,
            hedging_penalty=0.0,
            grounding_bonus=0.0,
            signal_penalty=0.0,
            verifier_failed=False,
            degraded=True,
            checks={name: False for name in _STRUCTURAL_WEIGHTS},
            hedging_flags=[],
            reasons=sorted(reasons),
            caps_applied=["empty_response"],
        )

    verifier_score, verdict, verifier_available, verifier_failed = (
        _verifier_state(state)
    )

    reasons: list[str] = []
    caps: list[str] = []
    signal_penalty = 0.0
    grounding_bonus = 0.0

    if verifier_failed:
        reasons.append("verifier_failed")
        signal_penalty += 0.10

    if verifier_available and verdict == "fail":
        reasons.append("verifier_verdict_fail")
        caps.append("verifier_fail")
    elif verifier_available and verdict == "uncertain":
        reasons.append("verifier_verdict_uncertain")
        signal_penalty += 0.08

    if state.get("needs_rag") and not state.get("used_rag"):
        reasons.append("retrieval_unavailable")
        signal_penalty += routing.confidence_retrieval_failure_penalty

    rag_bonus, rag_cited = _rag_bonus(state, answer)
    if rag_bonus:
        grounding_bonus += rag_bonus
        reasons.append("rag_grounded")

    if state.get("needs_tool") and not state.get("used_tools"):
        reasons.append("tool_unavailable")
        signal_penalty += routing.confidence_tool_failure_penalty

    tool_bonus, tool_grounded = _tool_bonus(state, answer)
    if tool_bonus:
        grounding_bonus += tool_bonus
        reasons.append("tool_grounded")
    elif state.get("used_tools") and str(state.get("tool_result") or "").lower().startswith(
        "tool error"
    ):
        reasons.append("tool_error")
        signal_penalty += routing.confidence_tool_failure_penalty

    if verifier_available and verdict == "pass":
        grounding_bonus += routing.confidence_verifier_pass_bonus
        reasons.append("verifier_passed")

    grounding_bonus = min(0.10, grounding_bonus)

    if state.get("unsupported_modality"):
        reasons.append("unsupported_modality")
        caps.append("unsupported_modality")

    if state.get("error") and not answer.strip():
        reasons.append("model_failure")
        signal_penalty += routing.confidence_model_failure_penalty

    if verifier_available and verifier_score is not None:
        base = 0.70 * verifier_score + 0.30 * structural_score
    else:
        base = 0.90 * structural_score

    signals_used: list[str] = []
    logprob_score = _logprob_confidence(state)
    if logprob_score is not None:
        # A provider-reported probability is a useful tie-breaker, not a
        # replacement for the structural score.
        base = 0.85 * base + 0.15 * logprob_score
        reasons.append("logprob_signal")
        signals_used.append("logprob")

    self_consistency_score = _self_consistency_confidence(state)
    if self_consistency_score is not None:
        weight = _clamp(routing.self_consistency_weight)
        base = (1.0 - weight) * base + weight * self_consistency_score
        reasons.append("self_consistency_signal")
        signals_used.append("self_consistency")

    score = _clamp(
        base + grounding_bonus - hedging_penalty - signal_penalty
    )

    if not answer.strip():
        score = 0.0
        caps.append("empty_response")

    if verifier_failed:
        score = min(score, routing.confidence_verifier_failure_cap)
        caps.append("verifier_failure_cap")
    if verifier_available and verdict == "fail":
        score = min(score, routing.confidence_verifier_fail_cap)
    if not verifier_available and not state.get("needs_verifier"):
        score = min(score, routing.confidence_unverified_cap)
        caps.append("unverified_cap")
    if state.get("unsupported_modality"):
        score = min(score, routing.confidence_unsupported_modality_cap)
    if hedging_flags:
        reasons.append("hedging_detected")
    if rag_cited:
        reasons.append("rag_citation_detected")
    if tool_grounded:
        reasons.append("tool_result_detected")

    score = round(_clamp(score), 4)
    passed = score >= threshold and not (
        bool(state.get("needs_verifier", False)) and verifier_failed
    )
    degraded = bool(
        verifier_failed
        or state.get("unsupported_modality")
        or (state.get("error") and not answer.strip())
    )

    return ConfidenceResult(
        score=score,
        threshold=round(threshold, 4),
        passed=passed,
        verifier_score=verifier_score,
        structural_score=structural_score,
        hedging_penalty=hedging_penalty,
        grounding_bonus=round(grounding_bonus, 4),
        signal_penalty=round(signal_penalty, 4),
        verifier_failed=verifier_failed,
        degraded=degraded,
        checks=checks,
        hedging_flags=hedging_flags,
        reasons=sorted(set(reasons)),
        caps_applied=sorted(set(caps)),
        logprob_score=(
            round(logprob_score, 4) if logprob_score is not None else None
        ),
        self_consistency_score=(
            round(self_consistency_score, 4)
            if self_consistency_score is not None
            else None
        ),
        signals_used=signals_used,
    )


async def confidence_node(state: Mapping[str, Any]) -> dict[str, Any]:
    """LangGraph node wrapper that writes confidence fields and telemetry."""

    started = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    result = compute_confidence(state)
    duration_ms = (time.perf_counter() - started) * 1000.0

    timing = NodeTiming(
        node="confidence",
        status="ok",
        started_at=started_at,
        duration_ms=duration_ms,
        metadata={
            "score": result.score,
            "threshold": result.threshold,
            "passed": result.passed,
            "verifier_failed": result.verifier_failed,
            "checks": result.checks,
            "hedging_flags": result.hedging_flags,
            "reasons": result.reasons,
            "signals_used": result.signals_used,
            "logprob_score": result.logprob_score,
            "self_consistency_score": result.self_consistency_score,
        },
    )

    breakdown = result.model_dump()
    updates: dict[str, Any] = {
        "confidence_score": result.score,
        "confidence_passed": result.passed,
        "confidence_breakdown": breakdown,
        "verifier_failed": result.verifier_failed,
        "degraded": result.degraded,
        "degradation_reasons": result.reasons if result.degraded else [],
        "node_timings": [timing],
    }
    if not str(state.get("final_response") or "").strip():
        # No candidate answer means there is nothing to ground citations in.
        updates["citations"] = []
    return updates


# ``confidence_check_node`` mirrors the conceptual node name used in the
# roadmap and frontend visualizer.
confidence_check_node = confidence_node


__all__ = [
    "ConfidenceResult",
    "compute_confidence",
    "confidence_check_node",
    "confidence_node",
    "detect_hedging",
    "run_structural_checks",
]
