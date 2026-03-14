"""
Model manager: lazy singleton registry for mlx-audio Qwen3-TTS models.
Each model variant is loaded once and cached in memory.
Loading runs in a ThreadPoolExecutor to avoid blocking the async event loop.
"""
import asyncio
import gc
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Literal, Optional

from loguru import logger

# Model variant definitions
MODEL_VARIANTS: Dict[str, Dict] = {
    # Pro (1.7B)
    "1.7b-custom": {
        "display_name": "Pro 1.7B · Custom Voice",
        "hf_repo": "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit",
        "type": "custom_voice",
        "model_size": "1.7b",
        "size_description": "~2.1 GB · Best quality",
    },
    "1.7b-design": {
        "display_name": "Pro 1.7B · Voice Design",
        "hf_repo": "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit",
        "type": "voice_design",
        "model_size": "1.7b",
        "size_description": "~2.1 GB · Best quality",
    },
    "1.7b-base": {
        "display_name": "Pro 1.7B · Voice Cloning",
        "hf_repo": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit",
        "type": "voice_clone_base",
        "model_size": "1.7b",
        "size_description": "~2.1 GB · Best quality",
    },
    # Lite (0.6B)
    "0.6b-custom": {
        "display_name": "Lite 0.6B · Custom Voice",
        "hf_repo": "mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit",
        "type": "custom_voice",
        "model_size": "0.6b",
        "size_description": "~0.7 GB · Fastest",
    },
    "0.6b-design": {
        "display_name": "Lite 0.6B · Voice Design",
        "hf_repo": "mlx-community/Qwen3-TTS-12Hz-0.6B-VoiceDesign-8bit",
        "type": "voice_design",
        "model_size": "0.6b",
        "size_description": "~0.7 GB · Fastest",
    },
    "0.6b-base": {
        "display_name": "Lite 0.6B · Voice Cloning",
        "hf_repo": "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit",
        "type": "voice_clone_base",
        "model_size": "0.6b",
        "size_description": "~0.7 GB · Fastest",
    },
}

# Auto-select variant based on mode + model_size
MODE_TO_VARIANT = {
    ("custom_voice", "1.7b"): "1.7b-custom",
    ("custom_voice", "0.6b"): "0.6b-custom",
    ("voice_design", "1.7b"): "1.7b-design",
    ("voice_design", "0.6b"): "0.6b-design",
    ("voice_clone", "1.7b"):  "1.7b-base",
    ("voice_clone", "0.6b"):  "0.6b-base",
}


@dataclass
class ModelEntry:
    alias: str
    status: Literal["unloaded", "loading", "ready", "error"] = "unloaded"
    model: Optional[Any] = None
    loaded_at: Optional[datetime] = None
    error: Optional[str] = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ModelManager:
    """Singleton model registry. Access via get_instance()."""

    _instance: Optional["ModelManager"] = None

    def __init__(self) -> None:
        self._registry: Dict[str, ModelEntry] = {
            alias: ModelEntry(alias=alias) for alias in MODEL_VARIANTS
        }
        self._thread_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="model-loader")
        self._active_alias: Optional[str] = None

    @classmethod
    def get_instance(cls) -> "ModelManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def get_entry(self, alias: str) -> ModelEntry:
        if alias not in self._registry:
            raise ValueError(f"Unknown model variant: {alias}. Valid: {list(MODEL_VARIANTS)}")
        return self._registry[alias]

    async def get_model(self, alias: str) -> Any:
        """Return a ready mlx model, loading it first if needed."""
        entry = self.get_entry(alias)

        async with entry.lock:
            if entry.status == "ready" and entry.model is not None:
                return entry.model

            if entry.status == "loading":
                # Wait for the ongoing load (re-check after a moment)
                pass

        # Load the model
        await self._load_model_async(alias)
        entry = self.get_entry(alias)

        if entry.status == "error":
            raise RuntimeError(f"Model {alias} failed to load: {entry.error}")

        return entry.model

    async def _load_model_async(self, alias: str) -> None:
        """Load model in thread pool without blocking the event loop."""
        entry = self.get_entry(alias)

        async with entry.lock:
            if entry.status in ("ready", "loading"):
                return

            entry.status = "loading"
            entry.error = None
            logger.info(f"Loading model: {alias} ({MODEL_VARIANTS[alias]['hf_repo']})")

        hf_repo = MODEL_VARIANTS[alias]["hf_repo"]
        loop = asyncio.get_event_loop()

        try:
            model = await loop.run_in_executor(
                self._thread_pool,
                self._load_model_sync,
                hf_repo,
            )
            async with entry.lock:
                entry.model = model
                entry.status = "ready"
                entry.loaded_at = datetime.now()
                self._active_alias = alias
            logger.info(f"Model ready: {alias}")
        except Exception as exc:
            async with entry.lock:
                entry.status = "error"
                entry.error = str(exc)
            logger.error(f"Model load failed ({alias}): {exc}")
            raise

    @staticmethod
    def _load_model_sync(hf_repo: str) -> Any:
        """Synchronous model load — runs in thread pool."""
        from mlx_audio.tts.utils import load_model
        return load_model(hf_repo)

    async def unload_model(self, alias: str) -> None:
        """Unload model to free GPU/unified memory."""
        entry = self.get_entry(alias)
        async with entry.lock:
            if entry.model is not None:
                del entry.model
                entry.model = None
                gc.collect()
            entry.status = "unloaded"
            entry.loaded_at = None
            if self._active_alias == alias:
                self._active_alias = None
        logger.info(f"Model unloaded: {alias}")

    def list_models(self) -> list:
        """Return status info for all model variants."""
        result = []
        for alias, meta in MODEL_VARIANTS.items():
            entry = self._registry[alias]
            result.append({
                "alias": alias,
                "display_name": meta["display_name"],
                "hf_repo": meta["hf_repo"],
                "size_description": meta["size_description"],
                "type": meta["type"],
                "model_size": meta["model_size"],
                "status": entry.status,
                "loaded_at": entry.loaded_at,
                "error": entry.error,
            })
        return result

    @property
    def active_alias(self) -> Optional[str]:
        return self._active_alias

    def resolve_variant(self, mode: str, model_variant: Optional[str]) -> str:
        """Determine the correct variant alias for a generation request.

        If an explicit model_variant is given, preserve its size (1.7b/0.6b)
        but always pick the variant type that matches the requested mode.
        This prevents e.g. using a CustomVoice model for voice_design mode.
        """
        # Derive preferred size from explicit variant (if any)
        size = "1.7b"
        if model_variant and model_variant in MODEL_VARIANTS:
            size = MODEL_VARIANTS[model_variant]["model_size"]

        # Always resolve by (mode, size) to guarantee correct model type
        key = (mode, size)
        if key in MODE_TO_VARIANT:
            return MODE_TO_VARIANT[key]

        # Fallback
        return "1.7b-custom"


# Module-level singleton accessor
def get_model_manager() -> ModelManager:
    return ModelManager.get_instance()
