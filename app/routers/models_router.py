"""
Model management API: list models, load/unload variants.
"""
from fastapi import APIRouter, HTTPException

from app.models.responses import ModelVariantInfo, ModelsResponse
from app.services.model_manager import MODEL_VARIANTS, get_model_manager

router = APIRouter(prefix="/models", tags=["Model Management"])


@router.get("", response_model=ModelsResponse, summary="List all model variants and their status")
async def list_models() -> ModelsResponse:
    mm = get_model_manager()
    raw = mm.list_models()
    models = [
        ModelVariantInfo(
            alias=m["alias"],
            display_name=m["display_name"],
            hf_repo=m["hf_repo"],
            size_description=m["size_description"],
            type=m["type"],
            model_size=m["model_size"],
            status=m["status"],
            loaded_at=m["loaded_at"],
            error=m["error"],
        )
        for m in raw
    ]
    return ModelsResponse(models=models, active_variant=mm.active_alias)


@router.post("/{alias}/load", summary="Load a model variant into memory")
async def load_model(alias: str):
    if alias not in MODEL_VARIANTS:
        raise HTTPException(status_code=404, detail=f"Unknown model alias: {alias}")

    mm = get_model_manager()
    entry = mm.get_entry(alias)
    if entry.status == "ready":
        return {"status": "already_loaded", "alias": alias}
    if entry.status == "loading":
        return {"status": "loading", "alias": alias}

    # Start loading in background (non-blocking response)
    import asyncio
    asyncio.create_task(mm._load_model_async(alias))
    return {"status": "loading", "alias": alias}


@router.post("/{alias}/unload", summary="Unload a model variant to free memory")
async def unload_model(alias: str):
    if alias not in MODEL_VARIANTS:
        raise HTTPException(status_code=404, detail=f"Unknown model alias: {alias}")

    mm = get_model_manager()
    await mm.unload_model(alias)
    return {"status": "unloaded", "alias": alias}


@router.get("/active", summary="Get the currently active (loaded) model")
async def get_active_model():
    mm = get_model_manager()
    alias = mm.active_alias
    if not alias:
        return {"active_variant": None}
    entry = mm.get_entry(alias)
    return {
        "active_variant": alias,
        "display_name": MODEL_VARIANTS[alias]["display_name"],
        "status": entry.status,
        "loaded_at": entry.loaded_at,
    }
