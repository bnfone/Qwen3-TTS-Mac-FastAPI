"""
Generation history API: list, stream, and delete past generations.
"""
import os
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.core.config import settings
from app.models.requests import CleanupRequest
from app.models.responses import CleanupResponse, HistoryItem, HistoryResponse
from app.services.job_manager import get_job_manager

router = APIRouter(prefix="/history", tags=["History"])

_outputs_dir = Path(settings.outputs_dir)


def _job_to_history_item(job) -> HistoryItem:
    filename = job.output_filename or ""
    suffix = Path(filename).suffix.lstrip(".") if filename else "wav"
    return HistoryItem(
        id=job.id,
        text_preview=job.request_summary.get("text_preview", "")[:120],
        speaker=job.request_summary.get("speaker"),
        mode=job.request_summary.get("mode", "custom_voice"),
        model_variant=job.request_summary.get("model_variant") or "default",
        created_at=job.created_at,
        duration_seconds=job.duration_seconds,
        file_size_bytes=_get_file_size(filename),
        audio_url=f"/outputs/{filename}" if filename else "",
        format=suffix,
    )


def _get_file_size(filename: str) -> int:
    if not filename:
        return 0
    path = _outputs_dir / filename
    return path.stat().st_size if path.exists() else 0


@router.get("", response_model=HistoryResponse, summary="List generation history")
async def list_history(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    search: str = Query(default="", description="Filter by text preview"),
) -> HistoryResponse:
    job_manager = get_job_manager()
    all_jobs = [j for j in job_manager.list_jobs(limit=10000) if j.status == "completed"]

    if search:
        search_lower = search.lower()
        all_jobs = [
            j for j in all_jobs
            if search_lower in j.request_summary.get("text_preview", "").lower()
        ]

    total = len(all_jobs)
    start = (page - 1) * limit
    page_jobs = all_jobs[start: start + limit]

    items = [_job_to_history_item(j) for j in page_jobs]
    return HistoryResponse(items=items, total=total, page=page, limit=limit)


@router.get("/{job_id}", summary="Get history item details")
async def get_history_item(job_id: str):
    job_manager = get_job_manager()
    job = job_manager.get_job(job_id)
    if not job or job.status != "completed":
        raise HTTPException(status_code=404, detail="History item not found")
    return _job_to_history_item(job)


@router.get("/{job_id}/audio", summary="Download audio for a history item")
async def download_history_audio(job_id: str):
    job_manager = get_job_manager()
    job = job_manager.get_job(job_id)
    if not job or job.status != "completed" or not job.output_path:
        raise HTTPException(status_code=404, detail="Audio not found")

    path = Path(job.output_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file missing from disk")

    media_type = "audio/mpeg" if path.suffix == ".mp3" else "audio/wav"
    return FileResponse(str(path), media_type=media_type, filename=path.name)


@router.delete("/{job_id}", summary="Delete a history item")
async def delete_history_item(job_id: str):
    job_manager = get_job_manager()
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="History item not found")

    # Delete audio file if it exists
    if job.output_path:
        path = Path(job.output_path)
        path.unlink(missing_ok=True)

    job_manager.delete_job(job_id)
    return {"status": "deleted", "id": job_id}


@router.post("/cleanup", response_model=CleanupResponse, summary="Delete old history entries")
async def cleanup_history(body: CleanupRequest) -> CleanupResponse:
    job_manager = get_job_manager()
    cutoff = datetime.now() - timedelta(days=body.older_than_days)
    deleted_count = 0
    freed_bytes = 0

    jobs_to_delete = [
        j for j in job_manager.list_jobs(limit=100000)
        if j.status == "completed" and j.created_at < cutoff
    ]

    for job in jobs_to_delete:
        if job.output_path:
            path = Path(job.output_path)
            if path.exists():
                freed_bytes += path.stat().st_size
                path.unlink(missing_ok=True)
        job_manager.delete_job(job.id)
        deleted_count += 1

    return CleanupResponse(deleted_count=deleted_count, freed_bytes=freed_bytes)
