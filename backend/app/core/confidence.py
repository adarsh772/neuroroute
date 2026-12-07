"""Compatibility re-export for Phase 3 confidence logic."""

from app.graph.confidence import (
    ConfidenceResult,
    compute_confidence,
    confidence_check_node,
    confidence_node,
    detect_hedging,
    run_structural_checks,
)

__all__ = [
    "ConfidenceResult",
    "compute_confidence",
    "confidence_check_node",
    "confidence_node",
    "detect_hedging",
    "run_structural_checks",
]
