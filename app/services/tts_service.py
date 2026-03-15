"""
TTS service: wraps mlx-audio model generation for all three modes.
Runs synchronous mlx calls in a thread pool to avoid blocking the event loop.
"""
import asyncio
import gc
import queue
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import soundfile as sf
from loguru import logger

from app.core.config import settings
from app.models.requests import GenerateRequest
from app.services.audio_service import convert_audio_file
from app.services.job_manager import JobManager, get_job_manager
from app.services.model_manager import ModelManager, get_model_manager
from app.services.voice_manager import get_voice_manager

SAMPLE_RATE = 24000


def _safe_filename(text: str, max_len: int = 25) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text)[:max_len].strip()
    cleaned = re.sub(r"\s+", "_", cleaned)  # collapse all whitespace incl. newlines
    return cleaned or "audio"


def _apply_speed(audio: np.ndarray, speed: float) -> np.ndarray:
    """Time-stretch audio by linear resampling. speed>1 = faster, speed<1 = slower."""
    new_length = max(1, int(len(audio) / speed))
    return np.interp(
        np.linspace(0, len(audio) - 1, new_length),
        np.arange(len(audio)),
        audio,
    ).astype(audio.dtype)


def _generate_sync(model, params: dict, progress_queue: queue.Queue) -> np.ndarray:
    """
    Run mlx-audio generation synchronously in a worker thread.
    Pushes progress events to progress_queue.
    Collects all GenerationResult chunks and returns concatenated audio array.
    """
    all_chunks = []
    try:
        # generate_audio writes to disk; we use model.generate() directly for in-memory output
        generator = model.generate(**params)
        chunks_seen = 0
        for result in generator:
            audio_chunk = np.array(result.audio) if hasattr(result, "audio") else np.array(result)
            if audio_chunk.ndim > 1:
                audio_chunk = audio_chunk.flatten()
            all_chunks.append(audio_chunk)
            chunks_seen += 1
            # Estimate progress: 0.15 → 0.95 range (model loading takes 0–0.12)
            estimated_progress = min(0.95, 0.15 + chunks_seen * 0.08)
            try:
                progress_queue.put_nowait(("progress", estimated_progress))
            except queue.Full:
                pass

    except Exception as exc:
        try:
            progress_queue.put_nowait(("error", str(exc)))
        except queue.Full:
            pass
        raise

    if not all_chunks:
        raise RuntimeError("No audio generated")

    full_audio = np.concatenate(all_chunks)
    try:
        progress_queue.put_nowait(("progress", 1.0))
    except queue.Full:
        pass
    return full_audio


class TTSService:
    """Core TTS generation service."""

    _instance: Optional["TTSService"] = None

    def __init__(self) -> None:
        self._model_manager: ModelManager = get_model_manager()
        self._job_manager: JobManager = get_job_manager()
        self._outputs_dir = Path(settings.outputs_dir)
        self._outputs_dir.mkdir(parents=True, exist_ok=True)
        self._thread_pool = asyncio.get_event_loop().run_in_executor.__self__  # type: ignore
        from concurrent.futures import ThreadPoolExecutor
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tts-worker")

    @classmethod
    def get_instance(cls) -> "TTSService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def generate(self, request: GenerateRequest, job_id: str) -> str:
        """
        Generate TTS audio for a request. Updates job progress via job_manager.
        Returns output file path.
        """
        job_manager = self._job_manager
        start_time = time.time()

        try:
            # Resolve the correct model variant
            variant = self._model_manager.resolve_variant(request.mode, request.model_variant)
            logger.info(f"[{job_id}] Generating with variant={variant}, mode={request.mode}")

            # Phase 1: Model loading
            job_manager.push_status(job_id, "Loading model…")
            job_manager.update_progress(job_id, 0.05)
            model = await self._model_manager.get_model(variant)

            # Phase 2: Generation
            job_manager.push_status(job_id, "Generating audio…")
            job_manager.update_progress(job_id, 0.12)

            # Build generation params
            params = self._build_params(request)

            # Progress bridge: thread → asyncio
            progress_q: queue.Queue = queue.Queue(maxsize=50)

            loop = asyncio.get_event_loop()

            # Start progress forwarding task
            fwd_task = asyncio.create_task(
                self._forward_progress(job_id, progress_q, loop)
            )

            try:
                # Run synchronous generation in thread pool
                audio_array = await loop.run_in_executor(
                    self._executor,
                    _generate_sync,
                    model,
                    params,
                    progress_q,
                )
            finally:
                # Signal progress forwarder to stop
                try:
                    progress_q.put_nowait(("done", None))
                except queue.Full:
                    pass
                await fwd_task

            # Apply speed (mlx-audio ignores speed natively; we resample post-generation)
            speed = float(getattr(request, "speed", 1.0) or 1.0)
            if speed != 1.0:
                audio_array = _apply_speed(audio_array, speed)
                logger.info(f"[{job_id}] Speed {speed}x applied → {len(audio_array)} samples")

            # Write audio to disk
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            text_snippet = _safe_filename(request.text)
            wav_filename = f"{timestamp}_{text_snippet}.wav"
            wav_path = self._outputs_dir / wav_filename

            sf.write(str(wav_path), audio_array, SAMPLE_RATE)
            logger.info(f"[{job_id}] WAV written: {wav_path}")

            # Convert format if needed
            final_path = await convert_audio_file(wav_path, request.response_format)
            final_filename = final_path.name

            duration = time.time() - start_time
            job_manager.complete_job(job_id, str(final_path), final_filename, duration)

            gc.collect()
            return str(final_path)

        except Exception as exc:
            logger.error(f"[{job_id}] Generation failed: {exc}")
            job_manager.fail_job(job_id, str(exc))
            raise

    def _build_params(self, request: GenerateRequest) -> dict:
        """Build the params dict for model.generate()."""
        params: dict = {"text": request.text}

        # Advanced sampling params (passed via **kwargs to model.generate)
        if request.temperature is not None:
            params["temperature"] = request.temperature
        if request.top_p is not None:
            params["top_p"] = request.top_p
        if request.max_tokens is not None:
            params["max_tokens"] = request.max_tokens

        # Language code (skip "auto" — let the model decide)
        lang = request.language
        if lang and lang != "auto":
            params["lang_code"] = lang

        if request.mode == "custom_voice":
            params["voice"] = request.speaker or "Ryan"
            if request.instruct:
                params["instruct"] = request.instruct

        elif request.mode == "voice_design":
            # voice_design models ignore the speaker; instruct carries the description
            params["voice"] = ""
            if request.voice_description:
                params["instruct"] = request.voice_description

        elif request.mode == "voice_clone":
            # voice_clone models use ref_audio embedding; voice arg is ignored
            params["voice"] = ""
            if request.cloned_voice_id:
                voice_manager = get_voice_manager()
                ref_path = voice_manager.get_ref_audio_path(request.cloned_voice_id)
                if ref_path is None:
                    raise ValueError(f"Cloned voice not found: {request.cloned_voice_id}")
                cloned = voice_manager.get_cloned(request.cloned_voice_id)
                params["ref_audio"] = str(ref_path)
                if cloned and cloned.get("ref_text"):
                    params["ref_text"] = cloned["ref_text"]

        return params

    @staticmethod
    async def _forward_progress(job_id: str, progress_q: queue.Queue, loop: asyncio.AbstractEventLoop) -> None:
        """Forward progress events from thread queue to job manager (runs in async context)."""
        job_manager = get_job_manager()
        while True:
            try:
                event_type, value = progress_q.get(timeout=0.1)
                if event_type == "progress":
                    job_manager.update_progress(job_id, float(value))
                elif event_type in ("done", "error"):
                    break
            except queue.Empty:
                await asyncio.sleep(0.05)
            except Exception:
                break


def get_tts_service() -> TTSService:
    return TTSService.get_instance()
