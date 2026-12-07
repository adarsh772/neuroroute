#!/usr/bin/env python
"""Copy the latest measured benchmark JSON into the README results block.

The block is delimited by ``<!-- RESULTS:START -->`` and
``<!-- RESULTS:END -->``.  Nothing is estimated: if no results JSON exists the
script leaves the README unchanged and exits non-zero.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = REPO_ROOT / "backend" / "eval_results"
README = REPO_ROOT / "README.md"
START = "<!-- RESULTS:START -->"
END = "<!-- RESULTS:END -->"


def _latest() -> Path | None:
    candidates = sorted(
        (p for p in RESULTS_DIR.glob("results-*.json") if "-partial" not in p.name),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


def _fmt(value, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _render(payload: dict) -> str:
    env = payload.get("environment", {})
    bench = payload.get("benchmark", {})
    models = env.get("models", {})
    lines = [
        START,
        f"**Measured benchmark** · {bench.get('dataset_size', '—')} prompts · "
        f"mode **{bench.get('baseline_mode', '—')}** · generated "
        f"{env.get('generated_at', '—')}",
        "",
        "| Metric | Adaptive | Fixed-large | Fixed-small |",
        "| --- | ---: | ---: | ---: |",
        f"| Accuracy (%) | {_fmt(bench.get('adaptive_accuracy_pct'))} | "
        f"{_fmt(bench.get('fixed_large_accuracy_pct'))} | "
        f"{_fmt(bench.get('fixed_small_accuracy_pct'))} |",
        f"| Avg latency (ms) | {_fmt(bench.get('adaptive_avg_latency_ms'))} | "
        f"{_fmt(bench.get('fixed_avg_latency_ms'))} | — |",
        f"| Total equivalent cost (USD) | "
        f"{_fmt(bench.get('adaptive_total_cost_usd'), 6)} | "
        f"{_fmt(bench.get('fixed_total_cost_usd'), 6)} | — |",
        "",
        f"- Cost savings: **{_fmt(bench.get('cost_savings_pct'))}%** · "
        f"latency savings: **{_fmt(bench.get('latency_savings_pct'))}%** · "
        f"accuracy retention: **{_fmt(bench.get('accuracy_retention_pct'))}%**",
        f"- Router accuracy: **{_fmt(bench.get('router_accuracy_pct'))}%** · "
        f"escalation rate: **{_fmt(float(bench.get('escalation_rate', 0.0)) * 100)}%** · "
        f"cache hit rate: **{_fmt(float(bench.get('cache_hit_rate', 0.0)) * 100)}%**",
        f"- Models: small `{models.get('small', '—')}` · medium "
        f"`{models.get('medium', '—')}` · large `{models.get('large', '—')}` · "
        f"verifier `{models.get('verifier', '—')}`",
        f"- Source: `{payload.get('_source', 'backend/eval_results')}`",
        END,
    ]
    return "\n".join(lines)


def main() -> int:
    latest = _latest()
    if latest is None:
        print("No results JSON found; run scripts/run_full_eval.py first.")
        return 1
    payload = json.loads(latest.read_text(encoding="utf-8"))
    payload["_source"] = str(latest.relative_to(REPO_ROOT))
    block = _render(payload)
    readme = README.read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        print("README is missing the RESULTS markers.")
        return 1
    before, rest = readme.split(START, 1)
    _, after = rest.split(END, 1)
    README.write_text(f"{before}{block}{after}", encoding="utf-8")
    print(f"Updated README results block from {latest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
