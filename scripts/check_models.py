#!/usr/bin/env python
"""Report configured model tiers, provider availability, and optional live pings.

Nothing here prints an API key: hosted providers are reported only as
configured/unconfigured based on environment-variable presence.  Use ``--live``
to spend one tiny request per tier and confirm the credentials actually work.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import (  # noqa: E402
    AUDIO_MODEL,
    MODEL_TIERS,
    VISION_MODEL,
    get_model_candidates,
    model_family,
    provider_availability,
    provider_for_model,
)
from app.core.embeddings import embedder_source, get_embedder  # noqa: E402


def _provider_state() -> dict[str, bool]:
    availability = provider_availability()
    return {name: bool(value) for name, value in availability.items()}


def _print_static_report() -> None:
    availability = _provider_state()
    print("Provider availability (key presence only):")
    for provider, present in availability.items():
        print(f"  {provider:<12} {'configured' if present else 'unconfigured'}")

    print("\nModel tiers (single source of truth: backend/app/config.py):")
    for tier, config in MODEL_TIERS.items():
        provider = provider_for_model(config.model)
        present = availability.get(provider, False)
        print(
            f"  {tier:<9} {config.model:<58} "
            f"provider={provider:<10} key={'yes' if present else 'no'} "
            f"family={model_family(config.model)}"
        )
        if config.fallbacks:
            print(f"            fallbacks: {', '.join(config.fallbacks)}")

    print(f"\nVision model: {VISION_MODEL}")
    print(f"Audio model:  {AUDIO_MODEL}")

    try:
        get_embedder()
        print(f"Embedder:     {embedder_source()}")
    except Exception as exc:  # pragma: no cover - environment dependent
        print(f"Embedder:     unavailable ({type(exc).__name__})")

    try:
        import qdrant_client  # noqa: F401

        print("Qdrant:       installed")
    except Exception:
        print("Qdrant:       not installed (numpy fallback will be used)")


async def _live_check(timeout_s: float) -> int:
    from app.nodes.models import call_model

    failures = 0
    for tier in MODEL_TIERS:
        candidates = get_model_candidates(tier)
        try:
            result = await call_model(
                tier,
                [
                    {
                        "role": "user",
                        "content": "Reply with the single word: ok",
                    }
                ],
                temperature=0.0,
                max_tokens=8,
                timeout_s=timeout_s,
                max_retries=0,
                logprobs=False,
            )
            print(
                f"  {tier:<9} ok  model={result.model} "
                f"tokens={result.total_tokens} latency={result.latency_ms:.0f}ms"
            )
        except Exception as exc:
            failures += 1
            print(
                f"  {tier:<9} FAILED  tried={', '.join(candidates)} "
                f"error={type(exc).__name__}"
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="make one tiny real request per tier (uses provider credits/quota)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="per-request timeout for --live checks",
    )
    args = parser.parse_args(argv)

    _print_static_report()

    if not args.live:
        print("\nNo live calls made. Re-run with --live to verify credentials.")
        return 0

    print("\nLive provider check:")
    failures = asyncio.run(_live_check(args.timeout))
    if failures:
        print(f"\n{failures} tier(s) failed. Check keys and free-tier limits.")
        return 1
    print("\nAll tiers responded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
