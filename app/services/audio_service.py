"""
Audio service: WAV to MP3 conversion via ffmpeg, audio normalization.
"""
import asyncio
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from loguru import logger


async def convert_wav_to_mp3(wav_path: Path, mp3_path: Path) -> bool:
    """Convert WAV to MP3 using ffmpeg. Returns True on success."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-v", "error",
            "-i", str(wav_path),
            "-codec:a", "libmp3lame",
            "-qscale:a", "2",  # ~190 kbps VBR
            str(mp3_path),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            logger.warning(f"ffmpeg conversion failed: {stderr.decode()}")
            return False
        return True
    except FileNotFoundError:
        logger.warning("ffmpeg not found — MP3 conversion unavailable")
        return False


async def convert_any_to_wav(input_path: Path, output_path: Path, sample_rate: int = 24000) -> bool:
    """Convert any audio format to 16-bit mono WAV via ffmpeg. Returns True on success."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-v", "error",
            "-i", str(input_path),
            "-ar", str(sample_rate),
            "-ac", "1",           # mono
            "-sample_fmt", "s16", # 16-bit PCM
            str(output_path),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            logger.warning(f"ffmpeg to-wav conversion failed: {stderr.decode()}")
            return False
        return True
    except FileNotFoundError:
        logger.warning("ffmpeg not found — audio conversion unavailable")
        return False


async def convert_audio_file(input_path: Path, output_format: str) -> Optional[Path]:
    """Convert audio to the requested format. Returns output path."""
    if output_format == "wav":
        return input_path

    if output_format == "mp3":
        mp3_path = input_path.with_suffix(".mp3")
        success = await convert_wav_to_mp3(input_path, mp3_path)
        if success:
            # Remove the WAV after successful conversion
            input_path.unlink(missing_ok=True)
            return mp3_path
        # Fallback to WAV if conversion fails
        logger.warning("MP3 conversion failed, returning WAV")
        return input_path

    # Unsupported formats: return WAV as fallback
    logger.warning(f"Unsupported format {output_format}, returning WAV")
    return input_path


def get_audio_mime_type(path: Path) -> str:
    suffix_map = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".opus": "audio/opus",
        ".aac": "audio/aac",
        ".flac": "audio/flac",
    }
    return suffix_map.get(path.suffix.lower(), "audio/wav")
