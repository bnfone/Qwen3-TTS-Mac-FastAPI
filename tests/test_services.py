"""
Unit tests for service-layer logic (no HTTP, no model downloads).
Tests: ModelManager.resolve_variant, JobManager lifecycle, HistoryStore round-trip.
"""
import pytest
from datetime import datetime


# ─── ModelManager.resolve_variant ───────────────────────────────────────────

def test_resolve_variant_custom_voice():
    from app.services.model_manager import ModelManager
    mm = ModelManager()
    assert mm.resolve_variant("custom_voice", None) == "1.7b-custom"


def test_resolve_variant_voice_design_ignores_custom_variant():
    """voice_design mode must load a VoiceDesign model, not a CustomVoice model."""
    from app.services.model_manager import ModelManager
    mm = ModelManager()
    # Even if the user explicitly asked for 1.7b-custom, mode overrides type
    result = mm.resolve_variant("voice_design", "1.7b-custom")
    assert result == "1.7b-design"


def test_resolve_variant_voice_clone_ignores_custom_variant():
    from app.services.model_manager import ModelManager
    mm = ModelManager()
    result = mm.resolve_variant("voice_clone", "0.6b-custom")
    assert result == "0.6b-base"


def test_resolve_variant_respects_size():
    """When user picks Lite (0.6b) size, the correct lite variant is selected."""
    from app.services.model_manager import ModelManager
    mm = ModelManager()
    assert mm.resolve_variant("custom_voice", "0.6b-custom") == "0.6b-custom"
    assert mm.resolve_variant("voice_design", "0.6b-design") == "0.6b-design"
    assert mm.resolve_variant("voice_clone",  "0.6b-base")   == "0.6b-base"


def test_resolve_variant_voice_design_lite():
    from app.services.model_manager import ModelManager
    mm = ModelManager()
    # Pass a 0.6b variant → should stay 0.6b but pick design type
    result = mm.resolve_variant("voice_design", "0.6b-custom")
    assert result == "0.6b-design"


# ─── JobManager lifecycle ────────────────────────────────────────────────────

def test_job_create_and_get():
    from app.services.job_manager import JobManager
    jm = JobManager()
    job = jm.create_job({"text_preview": "hello", "mode": "custom_voice"})
    assert job.status == "pending"
    assert jm.get_job(job.id) is job


def test_job_complete(tmp_path):
    from app.services.job_manager import JobManager
    jm = JobManager()
    job = jm.create_job({"text_preview": "test", "mode": "custom_voice"})
    out_path = str(tmp_path / "out.wav")
    open(out_path, "w").close()

    jm.complete_job(job.id, out_path, "out.wav", 1.23)
    assert job.status == "completed"
    assert job.progress == 1.0
    assert job.output_filename == "out.wav"
    assert job.duration_seconds == pytest.approx(1.23)


def test_job_fail():
    from app.services.job_manager import JobManager
    jm = JobManager()
    job = jm.create_job({"text_preview": "test"})
    jm.fail_job(job.id, "Something went wrong")
    assert job.status == "failed"
    assert job.error == "Something went wrong"


def test_job_delete():
    from app.services.job_manager import JobManager
    jm = JobManager()
    job = jm.create_job({"text_preview": "bye"})
    assert jm.delete_job(job.id) is True
    assert jm.get_job(job.id) is None


def test_job_list_sorted_newest_first():
    from app.services.job_manager import JobManager
    jm = JobManager()
    j1 = jm.create_job({"text_preview": "first"})
    j2 = jm.create_job({"text_preview": "second"})
    jobs = jm.list_jobs()
    # Newest (j2) should come first
    assert jobs[0].id == j2.id
    assert jobs[1].id == j1.id


def test_push_status_does_not_raise():
    from app.services.job_manager import JobManager
    jm = JobManager()
    job = jm.create_job({"text_preview": "status"})
    # Should not raise even if SSE queue not consumed
    jm.push_status(job.id, "Loading model…")


# ─── HistoryStore round-trip ─────────────────────────────────────────────────

def test_history_store_save_and_load(tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "history_db_path", str(tmp_path / "h.db"))

    from app.services import history_store
    history_store.init_db()

    # Create a fake completed job
    from app.services.job_manager import Job
    job = Job(
        id="test-id-123",
        status="completed",
        request_summary={"text_preview": "Hello world", "mode": "custom_voice",
                         "speaker": "Ryan", "model_variant": "1.7b-custom",
                         "response_format": "wav"},
        progress=1.0,
        output_filename="out.wav",
        output_path="/tmp/out.wav",
        duration_seconds=2.5,
        created_at=datetime(2026, 1, 1, 12, 0, 0),
        completed_at=datetime(2026, 1, 1, 12, 0, 2),
    )

    history_store.save_completed_job(job)
    rows = history_store.load_all()

    assert len(rows) == 1
    assert rows[0]["id"] == "test-id-123"
    assert rows[0]["text_preview"] == "Hello world"
    assert rows[0]["speaker"] == "Ryan"
    assert rows[0]["duration_seconds"] == pytest.approx(2.5)


def test_history_store_delete(tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "history_db_path", str(tmp_path / "h2.db"))

    from app.services import history_store
    from app.services.job_manager import Job
    history_store.init_db()

    job = Job(id="del-me", status="completed", request_summary={},
              created_at=datetime.now(), completed_at=datetime.now())
    history_store.save_completed_job(job)
    assert len(history_store.load_all()) == 1

    history_store.delete_entry("del-me")
    assert len(history_store.load_all()) == 0
