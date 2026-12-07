"""Vision and audio nodes with mocked providers (no network calls)."""

from __future__ import annotations

import base64

import pytest

import app.nodes.audio as audio_module
import app.nodes.vision as vision_module
from app.config import AUDIO_MODEL, VISION_MODEL, attachments
from app.nodes.audio import audio_node
from app.nodes.models import LLMResult, TranscriptionResult
from app.nodes.vision import (
    analyze_image,
    build_vision_messages,
    vision_node,
)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _image(data: bytes = b"fake png bytes", mime: str = "image/png"):
    return {"data_base64": _b64(data), "mime_type": mime}


def test_build_vision_messages_embeds_data_url() -> None:
    messages = build_vision_messages("What is this?", b"abc", "image/png")
    assert messages[0]["role"] == "system"
    assert messages[1]["content"][0] == {"type": "text", "text": "What is this?"}
    url = messages[1]["content"][1]["image_url"]["url"]
    assert url == f"data:image/png;base64,{_b64(b'abc')}"


@pytest.mark.asyncio
async def test_analyze_image_success(monkeypatch) -> None:
    async def fake_call_model(*args, **kwargs):
        assert kwargs["model"] == VISION_MODEL
        return LLMResult(
            text="  A cat sitting on a mat.  ",
            tier="large",
            model=VISION_MODEL,
            provider="gemini",
            prompt_tokens=11,
            completion_tokens=6,
            total_tokens=17,
            cost_usd=0.0,
        )

    monkeypatch.setattr(vision_module, "call_model", fake_call_model)
    result = await analyze_image(_image(), "Describe")
    assert result.error is None
    assert result.text == "A cat sitting on a mat."
    assert result.provider == "gemini"
    assert result.total_tokens == 17
    assert result.cost_usd >= 0.0


@pytest.mark.asyncio
async def test_analyze_image_rejects_bad_base64() -> None:
    result = await analyze_image(
        {"data_base64": "not valid base64!!", "mime_type": "image/png"}, "hi"
    )
    assert result.error is not None
    assert "base64" in result.error


@pytest.mark.asyncio
async def test_analyze_image_rejects_oversized(monkeypatch) -> None:
    monkeypatch.setattr(attachments, "max_image_bytes", 4)
    result = await analyze_image(_image(b"way too many bytes"), "hi")
    assert result.error is not None
    assert "size limit" in result.error


@pytest.mark.asyncio
async def test_analyze_image_rejects_mime_type() -> None:
    result = await analyze_image(
        _image(mime="application/pdf"), "hi"
    )
    assert result.error is not None
    assert "mime" in result.error


@pytest.mark.asyncio
async def test_vision_node_skips_without_attachment() -> None:
    updates = await vision_node({"prompt": "hi"})
    assert updates["used_vision"] is False
    assert updates["vision_context"] == ""
    assert updates["node_timings"][0].status == "skipped"


@pytest.mark.asyncio
async def test_vision_node_accumulates_tokens_and_cost(monkeypatch) -> None:
    async def fake_call_model(*args, **kwargs):
        return LLMResult(
            text="A chart with three bars.",
            tier="large",
            model=VISION_MODEL,
            provider="gemini",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            cost_usd=0.002,
        )

    monkeypatch.setattr(vision_module, "call_model", fake_call_model)
    updates = await vision_node(
        {"prompt": "describe", "image": _image(), "total_tokens": 100}
    )
    assert updates["used_vision"] is True
    assert updates["vision_context"] == "A chart with three bars."
    assert updates["total_tokens"] == 115
    assert updates["estimated_cost_usd"] == pytest.approx(0.002)
    assert updates["node_timings"][0].status == "ok"


@pytest.mark.asyncio
async def test_audio_node_skips_without_attachment() -> None:
    updates = await audio_node({"prompt": "hi"})
    assert updates["used_audio"] is False
    assert updates["audio_transcript"] == ""
    assert updates["node_timings"][0].status == "skipped"


@pytest.mark.asyncio
async def test_audio_node_transcribes(monkeypatch) -> None:
    async def fake_transcribe(data, mime, *, filename=None):
        assert data == b"audio-bytes"
        assert mime == "audio/mpeg"
        assert filename == "clip.mp3"
        return TranscriptionResult(
            text="  Hello world  ",
            model=AUDIO_MODEL,
            provider="groq",
        )

    monkeypatch.setattr(audio_module, "transcribe_audio", fake_transcribe)
    updates = await audio_node(
        {
            "prompt": "transcribe",
            "audio": {
                "data_base64": _b64(b"audio-bytes"),
                "mime_type": "audio/mpeg",
                "filename": "clip.mp3",
            },
        }
    )
    assert updates["used_audio"] is True
    assert updates["audio_transcript"] == "  Hello world  "
    timing = updates["node_timings"][0]
    assert timing.status == "ok"
    assert timing.metadata["provider"] == "groq"


@pytest.mark.asyncio
async def test_audio_node_degrades_on_invalid_payload() -> None:
    updates = await audio_node(
        {
            "prompt": "transcribe",
            "audio": {"data_base64": "%%%not-base64%%%", "mime_type": "audio/mpeg"},
        }
    )
    assert updates["used_audio"] is False
    assert updates["node_timings"][0].status == "error"
    assert "error" in updates


@pytest.mark.asyncio
async def test_transcribe_audio_empty_data_is_graceful(monkeypatch) -> None:
    from app.nodes.models import transcribe_audio

    result = await transcribe_audio(b"", "audio/mpeg")
    assert result.error is not None
    assert result.text == ""
