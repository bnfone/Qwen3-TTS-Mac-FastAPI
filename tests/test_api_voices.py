"""Tests for voice management endpoints."""
import pytest


@pytest.mark.asyncio
async def test_list_voices_returns_builtin(client):
    resp = await client.get("/api/voices")
    assert resp.status_code == 200
    data = resp.json()
    assert "builtin" in data
    assert "cloned" in data
    assert len(data["builtin"]) > 0
    # Check known built-in names are present
    names = [v["name"] for v in data["builtin"]]
    assert "Ryan" in names
    assert "Serena" in names


@pytest.mark.asyncio
async def test_list_voices_cloned_initially_empty(client):
    resp = await client.get("/api/voices")
    assert resp.json()["cloned"] == []


@pytest.mark.asyncio
async def test_enroll_voice(client, wav_bytes):
    resp = await client.post(
        "/api/voices/clone",
        files={"audio": ("ref.wav", wav_bytes, "audio/wav")},
        data={"name": "TestVoice", "ref_text": "Hello this is a test", "description": "A test voice"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "id" in data
    assert data["name"] == "TestVoice"
    return data["id"]


@pytest.mark.asyncio
async def test_enroll_and_list_voice(client, wav_bytes):
    # Enroll
    enroll_resp = await client.post(
        "/api/voices/clone",
        files={"audio": ("ref.wav", wav_bytes, "audio/wav")},
        data={"name": "MyVoice", "ref_text": "Testing one two three"},
    )
    assert enroll_resp.status_code == 200
    voice_id = enroll_resp.json()["id"]

    # List should now contain the voice
    list_resp = await client.get("/api/voices")
    cloned = list_resp.json()["cloned"]
    assert any(v["id"] == voice_id for v in cloned)


@pytest.mark.asyncio
async def test_delete_voice(client, wav_bytes):
    # Enroll first
    enroll_resp = await client.post(
        "/api/voices/clone",
        files={"audio": ("ref.wav", wav_bytes, "audio/wav")},
        data={"name": "ToDelete", "ref_text": "delete me"},
    )
    voice_id = enroll_resp.json()["id"]

    # Delete
    del_resp = await client.delete(f"/api/voices/cloned/{voice_id}")
    assert del_resp.status_code == 200

    # Should no longer appear
    list_resp = await client.get("/api/voices")
    cloned = list_resp.json()["cloned"]
    assert not any(v["id"] == voice_id for v in cloned)


@pytest.mark.asyncio
async def test_delete_nonexistent_voice_returns_404(client):
    resp = await client.delete("/api/voices/cloned/does-not-exist")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_enroll_missing_ref_text_returns_422(client, wav_bytes):
    resp = await client.post(
        "/api/voices/clone",
        files={"audio": ("ref.wav", wav_bytes, "audio/wav")},
        data={"name": "NoText"},
        # ref_text intentionally omitted
    )
    assert resp.status_code == 422
