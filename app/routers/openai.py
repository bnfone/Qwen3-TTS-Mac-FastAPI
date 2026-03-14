"""
OpenAI-compatible TTS API endpoint.
Drop-in replacement for OpenAI's /v1/audio/speech endpoint.
"""
import asyncio
import queue
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from app.core.config import settings
from app.core.openai_mappings import (
    AUDIO_FORMAT_MIME,
    SUPPORTED_FORMATS,
    resolve_openai_model,
    resolve_openai_voice,
)
from app.models.requests import OpenAISpeechRequest
from app.services.audio_service import convert_audio_file
from app.services.job_manager import get_job_manager
from app.services.model_manager import get_model_manager
from app.services.tts_service import _generate_sync

router = APIRouter(tags=["OpenAI Compatible"])

_outputs_dir = Path(settings.outputs_dir)


@router.post(
    "/v1/audio/speech",
    summary="OpenAI-compatible TTS endpoint",
    description=(
        "Drop-in replacement for OpenAI's TTS API. "
        "Point your OpenAI client at this server by setting `base_url='http://localhost:8765'`. "
        "Supports models: tts-1 (Lite 0.6B), tts-1-hd (Pro 1.7B). "
        "Voices: alloy→Ryan, echo→Aiden, fable→Ethan, onyx→Uncle_Fu, nova→Serena, shimmer→Vivian."
    ),
)
async def openai_speech(body: OpenAISpeechRequest) -> Response:
    """
    Synchronous (blocking) TTS generation matching OpenAI SDK behavior.
    Returns binary audio in the requested format.
    """
    model_manager = get_model_manager()
    job_manager = get_job_manager()

    # Resolve model variant
    variant_alias = resolve_openai_model(body.model)

    # Resolve voice
    voice_info = resolve_openai_voice(body.voice)
    speaker = voice_info["speaker"]
    instruct = body.instruct or voice_info["instruct"]

    # Clamp speed to Qwen3-TTS supported range (0.5–2.0)
    speed = max(0.5, min(2.0, body.speed or 1.0))

    # Normalize response format
    resp_format = (body.response_format or "mp3").lower()
    if resp_format not in SUPPORTED_FORMATS:
        resp_format = "mp3"

    # Acquire generation semaphore (serialize inference)
    async with job_manager.generation_semaphore:
        try:
            model = await model_manager.get_model(variant_alias)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Model unavailable: {exc}")

        params = {
            "text": body.input,
            "voice": speaker,
            "speed": speed,
        }
        if instruct:
            params["instruct"] = instruct
        lang = body.language
        if lang and lang != "auto":
            params["lang_code"] = lang

        # Run generation synchronously in thread pool
        progress_q: queue.Queue = queue.Queue(maxsize=20)
        loop = asyncio.get_event_loop()
        try:
            audio_array = await loop.run_in_executor(
                None, _generate_sync, model, params, progress_q
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Generation failed: {exc}")

    # Write WAV
    _outputs_dir.mkdir(parents=True, exist_ok=True)
    timestamp = int(time.time() * 1000)
    wav_path = _outputs_dir / f"openai_{timestamp}.wav"
    sf.write(str(wav_path), audio_array, 24000)

    # Convert if needed
    final_path = await convert_audio_file(wav_path, resp_format)

    # Read and return as binary response
    audio_bytes = final_path.read_bytes()
    mime = AUDIO_FORMAT_MIME.get(final_path.suffix.lstrip("."), "audio/mpeg")

    return Response(
        content=audio_bytes,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{final_path.name}"'},
    )
