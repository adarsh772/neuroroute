"""Validate the generated benchmark JSON and the README headline block."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_ROOT / "backend" / "eval_results"
README = REPO_ROOT / "README.md"


def _latest_results() -> Path | None:
    files = sorted(
        (p for p in RESULTS_DIR.glob("results-*.json") if "-partial" not in p.name),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return files[0] if files else None


def test_latest_results_json_schema() -> None:
    latest = _latest_results()
    if latest is None:
        pytest.skip("no measured results JSON yet; run scripts/run_full_eval.py")

    payload = json.loads(latest.read_text(encoding="utf-8"))
    assert set(payload) >= {"environment", "benchmark"}
    environment = payload["environment"]
    assert isinstance(environment.get("generated_at"), str)
    assert isinstance(environment.get("models"), dict)
    assert set(environment["models"]) >= {"small", "medium", "large", "verifier"}

    benchmark = payload["benchmark"]
    required = {
        "dataset_size",
        "baseline_mode",
        "measured",
        "adaptive_accuracy_pct",
        "fixed_large_accuracy_pct",
        "fixed_small_accuracy_pct",
        "adaptive_total_cost_usd",
        "fixed_total_cost_usd",
        "adaptive_p50_latency_ms",
        "adaptive_p95_latency_ms",
        "results",
        "calibration",
        "ablations",
    }
    assert required <= set(benchmark)
    assert benchmark["dataset_size"] == len(benchmark["results"])
    assert benchmark["dataset_size"] > 0
    for item in benchmark["results"]:
        assert "prompt_id" in item
        assert "combined_accuracy" in item
        assert 0.0 <= float(item["combined_accuracy"]) <= 1.0


def test_readme_headline_matches_latest_results() -> None:
    latest = _latest_results()
    if latest is None:
        pytest.skip("no measured results JSON yet; run scripts/run_full_eval.py")
    if not README.exists():
        pytest.skip("README missing")

    payload = json.loads(latest.read_text(encoding="utf-8"))
    benchmark = payload["benchmark"]
    readme = README.read_text(encoding="utf-8")
    start = "<!-- RESULTS:START -->"
    end = "<!-- RESULTS:END -->"
    assert start in readme and end in readme
    block = readme.split(start, 1)[1].split(end, 1)[0]

    assert f"{float(benchmark['adaptive_accuracy_pct']):.2f}" in block
    assert f"{float(benchmark['fixed_large_accuracy_pct']):.2f}" in block
    assert f"{float(benchmark['cost_savings_pct']):.2f}" in block
    assert f"{int(benchmark['dataset_size'])} prompts" in block
