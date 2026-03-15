"""Tests for model management endpoints: GET /api/models, load, unload."""
import pytest


@pytest.mark.asyncio
async def test_list_models_returns_all_variants(client):
    resp = await client.get("/api/models")
    assert resp.status_code == 200
    data = resp.json()
    assert "models" in data
    aliases = [m["alias"] for m in data["models"]]
    # All 6 variants must be listed
    for expected in ["1.7b-custom", "1.7b-design", "1.7b-base",
                     "0.6b-custom", "0.6b-design", "0.6b-base"]:
        assert expected in aliases


@pytest.mark.asyncio
async def test_list_models_has_required_fields(client):
    resp = await client.get("/api/models")
    model = resp.json()["models"][0]
    for field in ["alias", "display_name", "hf_repo", "status", "type", "model_size"]:
        assert field in model


@pytest.mark.asyncio
async def test_load_unknown_model_returns_404(client):
    resp = await client.post("/api/models/nonexistent-model/load")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_load_model(client):
    """Loading a model should trigger async load and return 200."""
    resp = await client.post("/api/models/1.7b-custom/load")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_unload_unloaded_model_returns_200(client):
    """Unloading a model that was never loaded should still return gracefully."""
    resp = await client.post("/api/models/0.6b-custom/unload")
    assert resp.status_code == 200
