"""
Tests for the history API endpoints.
Verifies that completed jobs appear in history and that SQLite persistence works.
"""
import asyncio
import pytest


GENERATE_BODY = {
    "text": "History test utterance.",
    "mode": "custom_voice",
    "speaker": "Ryan",
    "response_format": "wav",
}


async def _wait_for_completion(client, job_id: str, timeout: float = 10.0):
    """Poll until a job reaches completed or failed status."""
    for _ in range(int(timeout / 0.2)):
        await asyncio.sleep(0.2)
        r = await client.get(f"/api/tts/jobs/{job_id}")
        status = r.json()["status"]
        if status in ("completed", "failed"):
            return status
    return "timeout"


@pytest.mark.asyncio
async def test_history_initially_empty(client):
    resp = await client.get("/api/history")
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_completed_job_appears_in_history(client):
    # Generate audio
    gen_resp = await client.post("/api/tts/generate", json=GENERATE_BODY)
    job_id = gen_resp.json()["id"]
    status = await _wait_for_completion(client, job_id)
    assert status == "completed", f"Job did not complete in time (status={status})"

    # Check history
    hist_resp = await client.get("/api/history")
    assert hist_resp.status_code == 200
    items = hist_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == job_id
    assert items[0]["mode"] == "custom_voice"


@pytest.mark.asyncio
async def test_history_pagination(client):
    # Generate 3 jobs
    job_ids = []
    for i in range(3):
        r = await client.post("/api/tts/generate", json={**GENERATE_BODY, "text": f"Utterance {i}"})
        job_ids.append(r.json()["id"])

    # Wait for all to complete
    for jid in job_ids:
        await _wait_for_completion(client, jid)

    # Page 1 with limit=2
    resp = await client.get("/api/history?page=1&limit=2")
    data = resp.json()
    assert data["total"] == 3
    assert len(data["items"]) == 2

    # Page 2
    resp2 = await client.get("/api/history?page=2&limit=2")
    data2 = resp2.json()
    assert len(data2["items"]) == 1


@pytest.mark.asyncio
async def test_history_search(client):
    await client.post("/api/tts/generate", json={**GENERATE_BODY, "text": "Apple is a fruit"})
    r2 = await client.post("/api/tts/generate", json={**GENERATE_BODY, "text": "Orange is also a fruit"})
    job_id2 = r2.json()["id"]
    await _wait_for_completion(client, job_id2)
    # Allow both to complete
    await asyncio.sleep(0.5)

    resp = await client.get("/api/history?search=orange")
    items = resp.json()["items"]
    assert len(items) >= 1
    assert all("orange" in i["text_preview"].lower() for i in items)


@pytest.mark.asyncio
async def test_delete_history_item(client):
    r = await client.post("/api/tts/generate", json=GENERATE_BODY)
    job_id = r.json()["id"]
    await _wait_for_completion(client, job_id)

    del_resp = await client.delete(f"/api/history/{job_id}")
    assert del_resp.status_code == 200

    hist_resp = await client.get("/api/history")
    ids = [i["id"] for i in hist_resp.json()["items"]]
    assert job_id not in ids


@pytest.mark.asyncio
async def test_history_persists_across_manager_reset(client, tmp_path, monkeypatch):
    """
    Simulate server restart: complete a job, reset the JobManager singleton,
    and verify history reloads from SQLite.
    """
    r = await client.post("/api/tts/generate", json=GENERATE_BODY)
    job_id = r.json()["id"]
    await _wait_for_completion(client, job_id)

    # Simulate restart by resetting the singleton
    from app.services import job_manager as jm_module
    jm_module.JobManager._instance = None  # force re-init from SQLite

    # History should still be available
    hist_resp = await client.get("/api/history")
    ids = [i["id"] for i in hist_resp.json()["items"]]
    assert job_id in ids


@pytest.mark.asyncio
async def test_cleanup_old_entries(client):
    resp = await client.post("/api/history/cleanup", json={"older_than_days": 0})
    assert resp.status_code == 200
    assert "deleted_count" in resp.json()
