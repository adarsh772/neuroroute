"""Compatibility re-export for the estimator.

The architecture places the estimator in :mod:`app.core.estimator`.  This
module keeps ``from app.estimator import estimate`` working for callers that
follow the shorter Phase 2 path named in the implementation prompt.
"""

from app.core.estimator import (
    ClassifierMode,
    ClassifierVerdict,
    EstimatorResult,
    HeuristicSignals,
    ModalityFlags,
    estimate,
    estimator_node,
    parse_classifier_output,
)

__all__ = [
    "ClassifierMode",
    "ClassifierVerdict",
    "EstimatorResult",
    "HeuristicSignals",
    "ModalityFlags",
    "estimate",
    "estimator_node",
    "parse_classifier_output",
]
