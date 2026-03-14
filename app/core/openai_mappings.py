"""
OpenAI TTS API compatibility mappings.
Maps OpenAI voice/model names to Qwen3-TTS equivalents.
"""

# OpenAI voice name → Qwen3 speaker + default instruction
OPENAI_VOICE_MAP: dict[str, dict] = {
    # Standard OpenAI voices
    "alloy":   {"speaker": "Ryan",     "instruct": ""},
    "echo":    {"speaker": "Aiden",    "instruct": ""},
    "fable":   {"speaker": "Ethan",    "instruct": ""},
    "onyx":    {"speaker": "Uncle_Fu", "instruct": "Speak in a deep, authoritative tone"},
    "nova":    {"speaker": "Serena",   "instruct": ""},
    "shimmer": {"speaker": "Vivian",   "instruct": ""},
    # Extended non-standard names for direct Qwen3 access
    "ryan":     {"speaker": "Ryan",     "instruct": ""},
    "aiden":    {"speaker": "Aiden",    "instruct": ""},
    "ethan":    {"speaker": "Ethan",    "instruct": ""},
    "chelsie":  {"speaker": "Chelsie",  "instruct": ""},
    "serena":   {"speaker": "Serena",   "instruct": ""},
    "vivian":   {"speaker": "Vivian",   "instruct": ""},
    "uncle_fu": {"speaker": "Uncle_Fu", "instruct": ""},
    "dylan":    {"speaker": "Dylan",    "instruct": ""},
    "eric":     {"speaker": "Eric",     "instruct": ""},
    "ono_anna": {"speaker": "Ono_Anna", "instruct": ""},
    "sohee":    {"speaker": "Sohee",    "instruct": ""},
}

# OpenAI model name → Qwen3 model variant alias
OPENAI_MODEL_MAP: dict[str, str] = {
    "tts-1":    "0.6b-custom",  # Fast/Lite — matches OpenAI's cost-effective option
    "tts-1-hd": "1.7b-custom",  # Quality/Pro — matches OpenAI's HD option
    # Also accept qwen3 variant names directly
    "qwen3-tts-lite": "0.6b-custom",
    "qwen3-tts-pro":  "1.7b-custom",
}

# All supported OpenAI response_format values and their MIME types
AUDIO_FORMAT_MIME: dict[str, str] = {
    "wav":  "audio/wav",
    "mp3":  "audio/mpeg",
    "opus": "audio/opus",
    "aac":  "audio/aac",
    "flac": "audio/flac",
    "pcm":  "audio/pcm",
}

# Formats we can actually produce (others would need ffmpeg)
SUPPORTED_FORMATS = {"wav", "mp3"}


def resolve_openai_voice(voice: str) -> dict:
    """Return speaker + instruct dict for an OpenAI or extended voice name."""
    key = voice.lower()
    if key in OPENAI_VOICE_MAP:
        return OPENAI_VOICE_MAP[key]
    # Fallback: treat as a direct Qwen3 speaker name
    return {"speaker": voice, "instruct": ""}


def resolve_openai_model(model: str) -> str:
    """Return the Qwen3 model variant alias for an OpenAI or native model name."""
    key = model.lower()
    if key in OPENAI_MODEL_MAP:
        return OPENAI_MODEL_MAP[key]
    # Accept native aliases directly
    return key
