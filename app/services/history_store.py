"""
SQLite persistence for completed TTS jobs.
Survives server restarts — loaded back into JobManager on startup.
"""
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger

from app.core.config import settings

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS history (
    id                TEXT PRIMARY KEY,
    output_filename   TEXT,
    output_path       TEXT,
    duration_seconds  REAL,
    created_at        TEXT NOT NULL,
    completed_at      TEXT,
    text_preview      TEXT,
    mode              TEXT,
    speaker           TEXT,
    model_variant     TEXT,
    response_format   TEXT
)
"""


def _db_path() -> Path:
    p = Path(settings.history_db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create table if it doesn't exist."""
    with _conn() as conn:
        conn.execute(_CREATE_TABLE)
    logger.debug("History DB initialized")


def save_completed_job(job: Any) -> None:
    """Persist a completed job to SQLite."""
    rs = job.request_summary or {}
    try:
        with _conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO history
                  (id, output_filename, output_path, duration_seconds,
                   created_at, completed_at, text_preview, mode, speaker,
                   model_variant, response_format)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    job.id,
                    job.output_filename,
                    job.output_path,
                    job.duration_seconds,
                    job.created_at.isoformat(),
                    job.completed_at.isoformat() if job.completed_at else None,
                    rs.get("text_preview", ""),
                    rs.get("mode", "custom_voice"),
                    rs.get("speaker"),
                    rs.get("model_variant"),
                    rs.get("response_format", "wav"),
                ),
            )
    except Exception as exc:
        logger.error(f"history_store.save failed for job {job.id}: {exc}")


def load_all() -> List[Dict]:
    """Return all persisted history rows as dicts."""
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT * FROM history ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
        logger.error(f"history_store.load_all failed: {exc}")
        return []


def delete_entry(job_id: str) -> None:
    """Remove a history entry from SQLite."""
    try:
        with _conn() as conn:
            conn.execute("DELETE FROM history WHERE id = ?", (job_id,))
    except Exception as exc:
        logger.error(f"history_store.delete failed for {job_id}: {exc}")
