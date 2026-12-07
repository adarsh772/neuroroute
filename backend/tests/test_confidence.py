"""Phase 3 confidence scoring tests."""

from __future__ import annotations

import pytest

from app.graph.confidence import (
    compute_confidence,
    confidence_node,
    detect_hedging,
    run_structural_checks,
)
from app.schemas.trace import Budget


def _state(**overrides):
    state = {
        "final_response": "The answer is 4.",
        "needs_rag": False,
        "used_rag": False,
        "retrieval_sources": [],
        "needs_tool": False,
        "used_tools": False,
        "tool_result": None,
        "needs_verifier": False,
        "verification": None,
        "verifier_score": None,
        "unsupported_modality": False,
        "error": None,
        "budget": Budget(min_confidence=0.8),
    }
    state.update(overrides)
    return state


def test_structural_checks_clean_answer() -> None:
    checks, score = run_structural_checks(_state())
    assert all(checks.values())
    assert score == 1.0


def test_structural_checks_flag_refusal_and_tool_error() -> None:
    checks, score = run_structural_checks(
        _state(
            final_response="I cannot help with that.",
            used_tools=True,
            tool_result="Tool error: unsafe expression",
        )
    )
    assert checks["no_refusal"] is False
    assert checks["no_tool_error"] is False
    assert score == pytest.approx(0.75)


def test_detect_hedging_returns_distinct_phrases_and_penalty() -> None:
    flags, penalty = detect_hedging("This is maybe uncertain.")
    assert set(flags) == {"maybe", "uncertain"}
    assert penalty == pytest.approx(0.08)


def test_verified_formula_includes_pass_bonus() -> None:
    result = compute_confidence(
        _state(
            needs_verifier=True,
            verification={"parsed": True, "error": None, "verdict": "pass"},
            verifier_score=0.9,
        )
    )
    assert result.structural_score == 1.0
    assert result.score == pytest.approx(0.95)
    assert result.passed is True
    assert result.verifier_failed is False


def test_unverified_score_is_capped() -> None:
    result = compute_confidence(
        _state(
            final_response="The CAP theorem answer is 4.",
            needs_rag=True,
            used_rag=True,
            retrieval_sources=[{"title": "CAP theorem"}],
        )
    )
    assert result.score == pytest.approx(0.92)
    assert "unverified_cap" in result.caps_applied
    assert "rag_grounded" in result.reasons


def test_verifier_fail_caps_confidence() -> None:
    result = compute_confidence(
        _state(
            needs_verifier=True,
            verification={"parsed": True, "error": None, "verdict": "fail"},
            verifier_score=0.2,
        )
    )
    assert result.score == pytest.approx(0.35)
    assert result.passed is False
    assert "verifier_fail" in result.caps_applied


def test_verifier_failure_caps_and_degrades() -> None:
    result = compute_confidence(_state(needs_verifier=True))
    assert result.verifier_failed is True
    assert result.degraded is True
    assert result.score == pytest.approx(0.65)
    assert "verifier_failure_cap" in result.caps_applied
    assert "verifier_failed" in result.reasons


def test_unsupported_modality_caps_confidence() -> None:
    result = compute_confidence(_state(unsupported_modality=True))
    assert result.score == pytest.approx(0.30)
    assert result.degraded is True
    assert "unsupported_modality" in result.caps_applied


def test_tool_grounding_bonus() -> None:
    result = compute_confidence(
        _state(
            final_response="12 * 3 = 36.",
            needs_tool=True,
            used_tools=True,
            tool_result="12 * 3 = 36",
        )
    )
    assert result.score == pytest.approx(0.92)
    assert "tool_grounded" in result.reasons
    assert "tool_result_detected" in result.reasons


def test_rag_grounding_bonus() -> None:
    result = compute_confidence(
        _state(
            final_response="The CAP theorem describes consistency and availability.",
            needs_rag=True,
            used_rag=True,
            retrieval_sources=[{"title": "CAP theorem"}],
        )
    )
    assert result.score == pytest.approx(0.92)
    assert "rag_grounded" in result.reasons
    assert "rag_citation_detected" in result.reasons


def test_hedging_lowers_confidence() -> None:
    result = compute_confidence(_state(final_response="I think"))
    assert result.structural_score == pytest.approx(0.85)
    assert result.score == pytest.approx(0.685)
    assert result.passed is False
    assert "hedging_detected" in result.reasons


async def test_confidence_node_writes_state_and_timing() -> None:
    updates = await confidence_node(
        _state(
            needs_verifier=True,
            verification={"parsed": True, "error": None, "verdict": "pass"},
            verifier_score=0.9,
        )
    )
    assert updates["confidence_score"] == pytest.approx(0.95)
    assert updates["confidence_passed"] is True
    assert updates["confidence_breakdown"]["score"] == pytest.approx(0.95)
    assert updates["verifier_failed"] is False
    assert updates["degraded"] is False
    assert updates["degradation_reasons"] == []
    assert len(updates["node_timings"]) == 1
    timing = updates["node_timings"][0]
    assert timing.node == "confidence"
    assert timing.status == "ok"
    assert timing.metadata["passed"] is True
