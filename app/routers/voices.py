"""
Voice management API: list builtin voices, enroll/delete cloned voices.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.core.config import settings
from app.models.responses import BuiltinVoice, ClonedVoice, VoicesResponse
from app.services.voice_manager import get_voice_manager

router = APIRouter(prefix="/voices", tags=["Voice Management"])

MAX_UPLOAD_BYTES = settings.max_ref_audio_size_mb * 1024 * 1024


@router.get("", response_model=VoicesResponse, summary="List all voices (builtin + cloned)")
async def list_voices() -> VoicesResponse:
    vm = get_voice_manager()
    builtin = [BuiltinVoice(**v) for v in vm.get_builtin_voices()]
    cloned_raw = vm.list_cloned()
    cloned = [
        ClonedVoice(
            id=v["id"],
            name=v["name"],
            description=v.get("description", ""),
            language=v.get("language", "auto"),
            ref_text=v.get("ref_text", ""),
            created_at=datetime.fromisoformat(v["created_at"]),
            audio_url=f"/voices-audio/{v['id']}",
        )
        for v in cloned_raw
    ]
    return VoicesResponse(builtin=builtin, cloned=cloned)


@router.post("/clone", summary="Enroll a new cloned voice")
async def enroll_voice(
    audio: UploadFile = File(..., description="Reference audio file (WAV preferred, ~5-30s)"),
    name: str = Form(..., description="Display name for this voice"),
    description: str = Form(default="", description="Optional description"),
    ref_text: str = Form(..., description="Exact transcript of what the audio says"),
    language: str = Form(default="auto", description="Language code (auto, en, zh, ja, ko)"),
):
    """
    Enroll a new voice for cloning. Upload a 5-30 second reference audio clip
    and provide an exact transcript of what it says.
    """
    if not audio.filename:
        raise HTTPException(status_code=422, detail="No audio file provided")

    audio_bytes = await audio.read()
    if len(audio_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Audio file too large. Max {settings.max_ref_audio_size_mb} MB"
        )
    if len(audio_bytes) < 1000:
        raise HTTPException(status_code=422, detail="Audio file too small")

    vm = get_voice_manager()
    metadata = await vm.enroll(
        name=name,
        audio_bytes=audio_bytes,
        ref_text=ref_text,
        description=description,
        language=language,
    )

    return {
        "id": metadata["id"],
        "name": metadata["name"],
        "status": "enrolled",
        "created_at": metadata["created_at"],
    }


@router.get("/cloned/{voice_id}", summary="Get cloned voice details")
async def get_cloned_voice(voice_id: str):
    vm = get_voice_manager()
    voice = vm.get_cloned(voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail=f"Voice not found: {voice_id}")
    return voice


@router.delete("/cloned/{voice_id}", summary="Delete a cloned voice")
async def delete_cloned_voice(voice_id: str):
    vm = get_voice_manager()
    deleted = vm.delete(voice_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Voice not found: {voice_id}")
    return {"status": "deleted", "id": voice_id}


@router.get("/cloned/{voice_id}/audio", summary="Download reference audio for a cloned voice")
async def download_voice_audio(voice_id: str):
    vm = get_voice_manager()
    ref_path = vm.get_ref_audio_path(voice_id)
    if ref_path is None:
        raise HTTPException(status_code=404, detail="Voice or audio not found")
    return FileResponse(str(ref_path), media_type="audio/wav", filename=f"{voice_id}_ref.wav")
