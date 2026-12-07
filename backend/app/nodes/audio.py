"""Audio node: transcribe a supplied audio attachment.

Transcription uses the configured speech-to-text model through the shared
gateway helper, which already applies availability gating, timeouts, and
graceful degradation.  The node never raises.
"""

from __future__ import annotations

import base64
import binascii
import logging
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from app.config import attachments
from app.nodes.models import transcribe_audio
from app.schemas.trace import NodeTiming

logger = logging.getLogger(__name__)


def _decode_attachment(audio: Mapping[str, Any]) -> tuple[bytes, str, str]:
    mime = str(audio.get("mime_type") or "audio/mpeg")
    filename = str(audio.get("filename") or "audio")
    raw = audio.get("data_base64")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("audio attachment is missing data_base64")
    if "," in raw and raw.strip().lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("audio attachment is not valid base64") from exc
    if not data:
        raise ValueError("audio attachment is empty")
    if len(data) > attachments.max_audio_bytes:
        raise ValueError("audio attachment exceeds the configured size limit")
    if mime not in attachments.audio_mime_types:
        raise ValueError(f"unsupported audio mime type: {mime}")
    return data, mime, filename


async def audio_node(state: Mapping[str, Any]) -> dict[str, Any]:
    """Transcribe the request audio and expose the transcript as context."""

    started = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    audio = state.get("audio")
    if not isinstance(audio, Mapping) or not audio.get("data_base64"):
        timing = NodeTiming(
            node="audio",
            status="skipped",
            started_at=started_at,
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
        return {
            "used_audio": False,
            "audio_transcript": "",
            "node_timings": [timing],
        }

    try:
        data, mime, filename = _decode_attachment(audio)
        result = await transcribe_audio(data, mime, filename=filename)
        error = result.error
        text = result.text
        model = result.model
    except Exception as exc:  # validation boundary
        logger.warning("Audio decode failed: %s", exc)
        error = str(exc)
        text = ""
        model = "unknown"
        result = None

    duration_ms = (time.perf_counter() - started) * 1000.0
    status = "error" if error else "ok"
    timing = NodeTiming(
        node="audio",
        status=status,
        started_at=started_at,
        duration_ms=duration_ms,
        model=model,
        tier="verifier",
        error=error,
        metadata={"provider": getattr(result, "provider", "unknown")},
    )

    updates: dict[str, Any] = {
        "used_audio": bool(text) and not error,
        "audio_transcript": text,
        "node_timings": [timing],
    }
    if error:
        updates["error"] = error
    return updates


__all__ = ["audio_node"]
