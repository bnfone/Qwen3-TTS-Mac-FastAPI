"""
Voice manager: enrollment, storage, and retrieval of cloned voices.
Cloned voice data is stored in data/voices/{voice_id}/.
"""
import json
import re
import shutil
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from loguru import logger

from app.core.config import settings
from app.services.audio_service import convert_any_to_wav


BUILTIN_VOICES = [
    {"name": "Ryan",     "language": "English", "description": "Clear, neutral male voice"},
    {"name": "Aiden",    "language": "English", "description": "Warm, friendly male voice"},
    {"name": "Ethan",    "language": "English", "description": "Confident, professional male voice"},
    {"name": "Chelsie",  "language": "English", "description": "Bright, energetic female voice"},
    {"name": "Serena",   "language": "English", "description": "Calm, soothing female voice"},
    {"name": "Vivian",   "language": "English/Chinese", "description": "Versatile, expressive female voice"},
    {"name": "Uncle_Fu", "language": "Chinese",  "description": "Deep, authoritative male voice"},
    {"name": "Dylan",    "language": "Chinese",  "description": "Friendly, casual male voice"},
    {"name": "Eric",     "language": "Chinese",  "description": "Clear, professional male voice"},
    {"name": "Ono_Anna", "language": "Japanese", "description": "Natural Japanese female voice"},
    {"name": "Sohee",    "language": "Korean",   "description": "Natural Korean female voice"},
]


class VoiceManager:
    """Manages cloned voice enrollment and retrieval."""

    _instance: Optional["VoiceManager"] = None

    def __init__(self) -> None:
        self._voices_dir = Path(settings.voices_dir)
        self._registry_path = self._voices_dir / "registry.json"
        self._voices_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_registry()

    @classmethod
    def get_instance(cls) -> "VoiceManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _ensure_registry(self) -> None:
        if not self._registry_path.exists():
            self._registry_path.write_text(json.dumps([]), encoding="utf-8")

    def _read_registry(self) -> List[dict]:
        try:
            return json.loads(self._registry_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _write_registry(self, entries: List[dict]) -> None:
        self._registry_path.write_text(
            json.dumps(entries, indent=2, default=str), encoding="utf-8"
        )

    def list_cloned(self) -> List[dict]:
        return self._read_registry()

    def get_cloned(self, voice_id: str) -> Optional[dict]:
        for entry in self._read_registry():
            if entry["id"] == voice_id:
                return entry
        return None

    def get_ref_audio_path(self, voice_id: str) -> Optional[Path]:
        entry = self.get_cloned(voice_id)
        if not entry:
            return None
        path = self._voices_dir / voice_id / "ref_audio.wav"
        return path if path.exists() else None

    async def enroll(
        self,
        name: str,
        audio_bytes: bytes,
        ref_text: str,
        description: str = "",
        language: str = "auto",
    ) -> dict:
        """Enroll a new cloned voice from audio bytes."""
        voice_id = str(uuid.uuid4())
        safe_name = re.sub(r"[^\w\s-]", "", name).strip()[:50].replace(" ", "_")

        voice_dir = self._voices_dir / voice_id
        voice_dir.mkdir(parents=True, exist_ok=True)

        # Convert uploaded audio to proper 24kHz mono PCM WAV (any format accepted)
        ref_audio_path = voice_dir / "ref_audio.wav"
        with tempfile.NamedTemporaryFile(delete=False, suffix=".upload") as tmp:
            tmp_path = Path(tmp.name)
            tmp_path.write_bytes(audio_bytes)
        try:
            ok = await convert_any_to_wav(tmp_path, ref_audio_path)
            if not ok:
                # Fallback: save raw bytes and hope it's valid WAV
                ref_audio_path.write_bytes(audio_bytes)
                logger.warning(f"ffmpeg conversion failed for voice {voice_id}; saved raw bytes")
        finally:
            tmp_path.unlink(missing_ok=True)

        # Save metadata
        metadata = {
            "id": voice_id,
            "name": safe_name,
            "description": description,
            "ref_text": ref_text,
            "language": language,
            "created_at": datetime.now().isoformat(),
        }
        (voice_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )

        # Update registry
        registry = self._read_registry()
        registry.append(metadata)
        self._write_registry(registry)

        logger.info(f"Voice enrolled: {safe_name} ({voice_id})")
        return metadata

    def delete(self, voice_id: str) -> bool:
        """Delete a cloned voice and its files."""
        voice_dir = self._voices_dir / voice_id
        if voice_dir.exists():
            shutil.rmtree(voice_dir)

        registry = self._read_registry()
        new_registry = [e for e in registry if e["id"] != voice_id]
        if len(new_registry) < len(registry):
            self._write_registry(new_registry)
            logger.info(f"Voice deleted: {voice_id}")
            return True
        return False

    def get_builtin_voices(self) -> List[dict]:
        return list(BUILTIN_VOICES)


def get_voice_manager() -> VoiceManager:
    return VoiceManager.get_instance()
