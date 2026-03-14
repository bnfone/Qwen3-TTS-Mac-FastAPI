"""
Qwen3-TTS Web App — FastAPI application entry point.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.core.config import settings
from app.routers import frontend, history, models_router, openai, tts, voices
from app.services.job_manager import get_job_manager
from app.services.model_manager import get_model_manager
from app.services.voice_manager import get_voice_manager

# Suppress noisy library warnings
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def _ensure_directories() -> None:
    for d in [settings.outputs_dir, settings.voices_dir, settings.uploads_dir]:
        Path(d).mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    logger.info("Starting Qwen3-TTS Web App...")
    _ensure_directories()

    # Set HuggingFace token if configured (avoids rate limits on model downloads)
    if settings.hf_token:
        os.environ["HF_TOKEN"] = settings.hf_token
        logger.info("HuggingFace token configured")

    # Initialize singletons early
    _ = get_voice_manager()
    _ = get_job_manager()
    mm = get_model_manager()

    # Optionally preload the default model in background
    if settings.preload_on_startup:
        alias = settings.default_model
        logger.info(f"Preloading model: {alias} (background)")
        asyncio.create_task(mm._load_model_async(alias))

    # Background job cleanup task (runs every hour)
    async def cleanup_loop():
        while True:
            await asyncio.sleep(3600)
            get_job_manager().cleanup_old_jobs(max_age_hours=settings.output_ttl_hours)

    cleanup_task = asyncio.create_task(cleanup_loop())

    logger.info(f"Server ready — http://{settings.host}:{settings.port}")
    yield

    # Shutdown
    cleanup_task.cancel()
    logger.info("Shutting down Qwen3-TTS Web App")


app = FastAPI(
    title="Qwen3-TTS Studio",
    description=(
        "Enterprise-ready Text-to-Speech API powered by Qwen3-TTS on Apple Silicon. "
        "Supports custom voices, voice design, voice cloning, and OpenAI-compatible API."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS — allow all origins for local/enterprise use; restrict in production via API_KEY
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file mounts
outputs_path = Path(settings.outputs_dir)
outputs_path.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(outputs_path)), name="outputs")

# API routers
app.include_router(openai.router)                          # /v1/audio/speech
app.include_router(tts.router, prefix="/api")              # /api/tts/*
app.include_router(voices.router, prefix="/api")           # /api/voices/*
app.include_router(models_router.router, prefix="/api")    # /api/models/*
app.include_router(history.router, prefix="/api")          # /api/history/*
app.include_router(frontend.router)                         # /
