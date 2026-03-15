"""
Tests for TTS generation endpoints.
Model loading is mocked — no real inference happens.
"""
import asyncio
import pytest


GENERATE_BODY = {
    "text": "Hello, this is a test.",
    "mode": "custom_voice",
    "speaker": "Ryan",
    "response_format": "wav",
}


@pytest.mark.asyncio
async def test_generate_returns_job_id(client):
    resp = await client.post("/api/tts/generate", json=GENERATE_BODY)
    assert resp.status_code == 200
    data = resp.json()
    assert "id" in data
    assert data["status"] in ("pending", "running")


@pytest.mark.asyncio
async def test_generate_empty_text_returns_422(client):
    resp = await client.post("/api/tts/generate", json={**GENERATE_BODY, "text": ""})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_generate_invalid_mode_returns_422(client):
    resp = await client.post("/api/tts/generate", json={**GENERATE_BODY, "mode": "invalid_mode"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_voice_clone_without_voice_id_returns_422(client):
    resp = await client.post("/api/tts/generate", json={
        "text": "Clone test",
        "mode": "voice_clone",
        # cloned_voice_id intentionally omitted
    })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_voice_design_without_description_returns_422(client):
    resp = await client.post("/api/tts/generate", json={
        "text": "Design test",
        "mode": "voice_design",
        # voice_description intentionally omitted
    })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_nonexistent_job_returns_404(client):
    resp = await client.get("/api/tts/jobs/does-not-exist")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_generate_and_poll_to_completion(client):
    """
    Submit a generation job and poll until completed.
    The mock model returns immediately, so this should be fast.
    """
    resp = await client.post("/api/tts/generate", json=GENERATE_BODY)
    job_id = resp.json()["id"]

    # Poll until completed or failed (max 10s)
    for _ in range(50):
        await asyncio.sleep(0.2)
        status_resp = await client.get(f"/api/tts/jobs/{job_id}")
        assert status_resp.status_code == 200
        job = status_resp.json()
        if job["status"] == "completed":
            assert job["output_url"] is not None
            assert job["output_filename"] is not None
            return
        if job["status"] == "failed":
            pytest.fail(f"Job failed: {job.get('error')}")

    pytest.fail("Job did not complete within timeout")


@pytest.mark.asyncio
async def test_generate_voice_design(client):
    resp = await client.post("/api/tts/generate", json={
        "text": "Voice design test",
        "mode": "voice_design",
        "voice_description": "A deep warm male narrator",
        "response_format": "wav",
    })
    assert resp.status_code == 200
    assert "id" in resp.json()


@pytest.mark.asyncio
async def test_generate_with_language(client):
    resp = await client.post("/api/tts/generate", json={
        **GENERATE_BODY,
        "language": "en",
    })
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_generate_with_advanced_params(client):
    resp = await client.post("/api/tts/generate", json={
        **GENERATE_BODY,
        "temperature": 0.8,
        "top_p": 0.9,
        "max_tokens": 800,
    })
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_speed_out_of_range_returns_422(client):
    resp = await client.post("/api/tts/generate", json={**GENERATE_BODY, "speed": 5.0})
    assert resp.status_code == 422
