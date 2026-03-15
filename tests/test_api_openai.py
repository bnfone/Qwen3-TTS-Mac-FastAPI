"""
Tests for the OpenAI-compatible /v1/audio/speech endpoint.
"""
import pytest


OPENAI_BODY = {
    "model": "tts-1-hd",
    "input": "Hello from the OpenAI-compatible API.",
    "voice": "alloy",
    "response_format": "wav",
}


@pytest.mark.asyncio
async def test_openai_speech_returns_audio(client):
    resp = await client.post("/v1/audio/speech", json=OPENAI_BODY)
    assert resp.status_code == 200
    # Must return binary audio, not JSON
    assert "audio" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_openai_speech_all_voices(client):
    """All 6 OpenAI voice aliases must be accepted."""
    voices = ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]
    for voice in voices:
        resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "voice": voice})
        assert resp.status_code == 200, f"Voice '{voice}' failed: {resp.text}"


@pytest.mark.asyncio
async def test_openai_speech_model_tts1(client):
    resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "model": "tts-1"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_openai_speech_model_tts1_hd(client):
    resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "model": "tts-1-hd"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_openai_speech_mp3_format(client):
    """MP3 format should be accepted (may fall back to WAV if ffmpeg missing)."""
    resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "response_format": "mp3"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_openai_speech_speed_clamped(client):
    """Speed outside the 0.5–2.0 Qwen3-TTS range should be clamped, not rejected."""
    resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "speed": 4.0})
    assert resp.status_code == 200  # clamped to 2.0 internally


@pytest.mark.asyncio
async def test_openai_speech_with_language(client):
    resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "language": "en"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_openai_speech_empty_input_returns_422(client):
    resp = await client.post("/v1/audio/speech", json={**OPENAI_BODY, "input": ""})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_openai_speech_returns_content_disposition(client):
    """Response should include Content-Disposition for file download."""
    resp = await client.post("/v1/audio/speech", json=OPENAI_BODY)
    assert "content-disposition" in resp.headers
