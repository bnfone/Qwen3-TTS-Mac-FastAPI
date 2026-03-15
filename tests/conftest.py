"""
Shared pytest fixtures for the Qwen3-TTS Web App test suite.

Strategy:
- No real model downloads — ModelManager._load_model_sync is patched to return a mock.
- All file I/O uses pytest's tmp_path so tests are isolated and idempotent.
- JobManager and VoiceManager singletons are reset between tests.
- Uses httpx.AsyncClient with ASGITransport for full in-process HTTP testing.
"""
import asyncio
import io
import struct
import wave
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# ─── Helpers ────────────────────────────────────────────────────────────────

def make_wav_bytes(duration_s: float = 0.1, sample_rate: int = 24000) -> bytes:
    """Create a minimal valid PCM WAV file in memory."""
    n_samples = int(duration_s * sample_rate)
    samples = (np.zeros(n_samples, dtype=np.int16)).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples)
    return buf.getvalue()


class _FakeGenerationResult:
    """Minimal stand-in for mlx_audio GenerationResult."""
    def __init__(self, n: int = 100):
        self.audio = np.zeros(n, dtype=np.float32)


class _MockModel:
    """Minimal mock for an mlx-audio Qwen3-TTS model."""
    def generate(self, text, voice, **kwargs):
        yield _FakeGenerationResult(240)  # ~10ms of silence at 24kHz


# ─── Fixtures ───────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """
    Redirect all file-system paths to tmp_path and reset singletons.
    This runs automatically for every test.
    """
    outputs = tmp_path / "outputs"
    voices  = tmp_path / "voices"
    uploads = tmp_path / "uploads"
    history_db = tmp_path / "history.db"
    for d in [outputs, voices, uploads]:
        d.mkdir(parents=True)

    # Patch settings before any module reads them
    monkeypatch.setenv("OUTPUTS_DIR",    str(outputs))
    monkeypatch.setenv("VOICES_DIR",     str(voices))
    monkeypatch.setenv("UPLOADS_DIR",    str(uploads))
    monkeypatch.setenv("HISTORY_DB_PATH", str(history_db))
    monkeypatch.setenv("PRELOAD_ON_STARTUP", "false")

    # Also patch settings object directly (already imported modules)
    from app.core import config
    monkeypatch.setattr(config.settings, "outputs_dir",     str(outputs))
    monkeypatch.setattr(config.settings, "voices_dir",      str(voices))
    monkeypatch.setattr(config.settings, "uploads_dir",     str(uploads))
    monkeypatch.setattr(config.settings, "history_db_path", str(history_db))
    monkeypatch.setattr(config.settings, "preload_on_startup", False)

    # Reset singletons so each test starts clean
    from app.services import job_manager as jm_module
    from app.services import model_manager as mm_module
    from app.services import voice_manager as vm_module
    from app.services import tts_service as ts_module
    jm_module.JobManager._instance = None
    mm_module.ModelManager._instance = None
    vm_module.VoiceManager._instance = None
    ts_module.TTSService._instance = None

    yield

    # Cleanup singletons after test
    jm_module.JobManager._instance = None
    mm_module.ModelManager._instance = None
    vm_module.VoiceManager._instance = None
    ts_module.TTSService._instance = None


@pytest.fixture
def mock_model():
    return _MockModel()


@pytest.fixture
def patch_model_load(mock_model):
    """Patch the synchronous model loader so no HuggingFace download happens."""
    with patch(
        "app.services.model_manager.ModelManager._load_model_sync",
        return_value=mock_model,
    ):
        yield mock_model


@pytest_asyncio.fixture
async def client(patch_model_load) -> AsyncGenerator[AsyncClient, None]:
    """
    Async HTTP client wired to the FastAPI app.
    model loading is mocked via patch_model_load.
    """
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.fixture
def wav_bytes():
    """Return a minimal valid WAV file as bytes."""
    return make_wav_bytes()
