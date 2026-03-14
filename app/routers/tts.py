"""
TTS generation API: submit jobs, poll status, stream SSE progress, download audio.
"""
import asyncio
from pathlib import Path
from typing import AsyncGenerator

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse
from sse_starlette.sse import EventSourceResponse

from app.models.requests import GenerateRequest
from app.models.responses import JobResponse
from app.services.job_manager import get_job_manager
from app.services.tts_service import get_tts_service

router = APIRouter(prefix="/tts", tags=["TTS Generation"])


@router.post("/generate", response_model=JobResponse, summary="Submit TTS generation job")
async def generate(request: GenerateRequest, background_tasks: BackgroundTasks) -> JobResponse:
    """
    Submit a TTS generation request. Returns a job_id immediately.
    Poll GET /api/tts/jobs/{job_id} for status, or subscribe to SSE events.
    """
    job_manager = get_job_manager()
    tts_service = get_tts_service()

    # Validate mode requirements
    if request.mode == "voice_clone" and not request.cloned_voice_id:
        raise HTTPException(status_code=422, detail="voice_clone mode requires cloned_voice_id")
    if request.mode == "voice_design" and not request.voice_description:
        raise HTTPException(status_code=422, detail="voice_design mode requires voice_description")

    job = job_manager.create_job({
        "text_preview": request.text[:100],
        "mode": request.mode,
        "speaker": request.speaker,
        "model_variant": request.model_variant,
        "response_format": request.response_format,
    })

    # Run generation in background, respecting the semaphore
    async def run_with_semaphore():
        async with job_manager.generation_semaphore:
            job.status = "running"
            job.queue_position = None
            await tts_service.generate(request, job.id)

    background_tasks.add_task(run_with_semaphore)

    return JobResponse(
        id=job.id,
        status=job.status,
        progress=job.progress,
        queue_position=job.queue_position,
        created_at=job.created_at,
        request_summary=job.request_summary,
    )


@router.get("/jobs/{job_id}", response_model=JobResponse, summary="Get job status")
async def get_job(job_id: str) -> JobResponse:
    job_manager = get_job_manager()
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")

    output_url = None
    if job.output_filename:
        output_url = f"/outputs/{job.output_filename}"

    return JobResponse(
        id=job.id,
        status=job.status,
        progress=job.progress,
        queue_position=job.queue_position,
        output_url=output_url,
        output_filename=job.output_filename,
        duration_seconds=job.duration_seconds,
        error=job.error,
        created_at=job.created_at,
        completed_at=job.completed_at,
        request_summary=job.request_summary,
    )


@router.get("/jobs/{job_id}/events", summary="SSE progress stream for a job")
async def job_events(job_id: str, request: Request):
    """
    Server-Sent Events stream for real-time job progress.
    Events: progress (0.0–1.0), completed, error.
    """
    job_manager = get_job_manager()
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")

    async def event_generator() -> AsyncGenerator:
        # If already done, emit final event immediately
        if job.status == "completed":
            yield {"event": "completed", "data": job.output_filename or ""}
            return
        if job.status == "failed":
            yield {"event": "error", "data": job.error or "Unknown error"}
            return

        # Stream live events from the job's SSE queue
        while True:
            if await request.is_disconnected():
                break

            try:
                event_type, value = await asyncio.wait_for(job.sse_queue.get(), timeout=1.0)
                yield {"event": event_type, "data": value}
                if event_type in ("completed", "error"):
                    break
            except asyncio.TimeoutError:
                # Send keepalive ping
                yield {"event": "ping", "data": ""}
                # Check if job completed while we were waiting
                if job.status in ("completed", "failed"):
                    if job.status == "completed":
                        yield {"event": "completed", "data": job.output_filename or ""}
                    else:
                        yield {"event": "error", "data": job.error or "Unknown error"}
                    break

    return EventSourceResponse(event_generator())


@router.get("/jobs/{job_id}/audio", summary="Download generated audio")
async def download_audio(job_id: str):
    job_manager = get_job_manager()
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    if job.status != "completed" or not job.output_path:
        raise HTTPException(status_code=400, detail="Audio not ready yet")

    path = Path(job.output_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found on disk")

    media_type = "audio/mpeg" if path.suffix == ".mp3" else "audio/wav"
    return FileResponse(
        path=str(path),
        media_type=media_type,
        filename=path.name,
    )
