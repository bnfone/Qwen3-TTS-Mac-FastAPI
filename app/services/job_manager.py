"""
In-memory job manager for async TTS generation.
Jobs hold status, progress, SSE queues, and output metadata.
"""
import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Literal, Optional

from loguru import logger


JobStatus = Literal["pending", "running", "completed", "failed"]


@dataclass
class Job:
    id: str
    status: JobStatus
    request_summary: dict
    progress: float = 0.0
    queue_position: Optional[int] = None
    output_path: Optional[str] = None
    output_filename: Optional[str] = None
    duration_seconds: Optional[float] = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    # SSE event queue — consumers subscribe to this
    sse_queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=100))


class JobManager:
    """Manages TTS generation jobs and their lifecycle."""

    _instance: Optional["JobManager"] = None

    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}
        # Serialization semaphore — only 1 generation at a time (MLX not thread-safe)
        self.generation_semaphore = asyncio.Semaphore(1)

    @classmethod
    def get_instance(cls) -> "JobManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def create_job(self, request_summary: dict) -> Job:
        job_id = str(uuid.uuid4())
        pending_count = sum(1 for j in self._jobs.values() if j.status == "pending")
        job = Job(
            id=job_id,
            status="pending",
            request_summary=request_summary,
            queue_position=pending_count + 1,
        )
        self._jobs[job_id] = job
        logger.info(f"Job created: {job_id}")
        return job

    def get_job(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 100) -> List[Job]:
        jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
        return jobs[:limit]

    def update_progress(self, job_id: str, progress: float) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.progress = min(progress, 1.0)
            # Push SSE event (non-blocking)
            try:
                job.sse_queue.put_nowait(("progress", str(job.progress)))
            except asyncio.QueueFull:
                pass

    def complete_job(self, job_id: str, output_path: str, output_filename: str, duration: float) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.status = "completed"
            job.progress = 1.0
            job.output_path = output_path
            job.output_filename = output_filename
            job.duration_seconds = duration
            job.completed_at = datetime.now()
            job.queue_position = None
            payload = {"output_filename": output_filename, "duration_seconds": duration}
            try:
                job.sse_queue.put_nowait(("completed", str(payload)))
            except asyncio.QueueFull:
                pass
            logger.info(f"Job completed: {job_id} ({duration:.1f}s)")

    def fail_job(self, job_id: str, error: str) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.status = "failed"
            job.error = error
            job.completed_at = datetime.now()
            job.queue_position = None
            try:
                job.sse_queue.put_nowait(("error", error))
            except asyncio.QueueFull:
                pass
            logger.error(f"Job failed: {job_id} — {error}")

    def delete_job(self, job_id: str) -> bool:
        if job_id in self._jobs:
            del self._jobs[job_id]
            return True
        return False

    def cleanup_old_jobs(self, max_age_hours: int = 24) -> int:
        """Remove completed/failed jobs older than max_age_hours."""
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        to_delete = [
            jid for jid, j in self._jobs.items()
            if j.status in ("completed", "failed")
            and j.created_at < cutoff
        ]
        for jid in to_delete:
            del self._jobs[jid]
        if to_delete:
            logger.info(f"Cleaned up {len(to_delete)} old jobs")
        return len(to_delete)

    def _update_queue_positions(self) -> None:
        pos = 1
        for job in sorted(self._jobs.values(), key=lambda j: j.created_at):
            if job.status == "pending":
                job.queue_position = pos
                pos += 1


def get_job_manager() -> JobManager:
    return JobManager.get_instance()
