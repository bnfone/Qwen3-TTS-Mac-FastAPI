from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

# Supported language codes (mlx-audio lang_code)
LANGUAGE_CODES = {
    "auto": "auto",
    "en": "English",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "de": "German",
    "fr": "French",
    "ru": "Russian",
    "pt": "Portuguese",
    "es": "Spanish",
    "it": "Italian",
}


class GenerateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10000, description="Text to synthesize")
    mode: Literal["custom_voice", "voice_design", "voice_clone"] = Field(
        default="custom_voice",
        description="TTS mode"
    )
    model_variant: Optional[str] = Field(
        default=None,
        description="Model variant alias: 1.7b-custom, 1.7b-design, 1.7b-base, 0.6b-custom, 0.6b-base"
    )

    # Language — applies to all modes
    language: Optional[str] = Field(
        default="auto",
        description="Language code: auto, en, zh, ja, ko, de, fr, ru, pt, es, it"
    )

    # custom_voice params
    speaker: Optional[str] = Field(
        default="Ryan",
        description="Speaker name for custom_voice mode: Ryan, Aiden, Ethan, Chelsie, Serena, Vivian, Uncle_Fu, Dylan, Eric, Ono_Anna, Sohee"
    )
    instruct: Optional[str] = Field(
        default="",
        max_length=1000,
        description="Emotion/style instruction e.g. 'Excited and happy, speaking fast'"
    )
    speed: Optional[float] = Field(default=1.0, ge=0.5, le=2.0, description="Speech speed multiplier")

    # voice_design params
    voice_description: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Natural language voice design description e.g. 'A deep, warm narrator voice with a slight rasp'"
    )

    # voice_clone params
    cloned_voice_id: Optional[str] = Field(
        default=None,
        description="ID of an enrolled cloned voice"
    )

    # Advanced generation params
    temperature: Optional[float] = Field(
        default=0.6,
        ge=0.0,
        le=2.0,
        description="Sampling temperature. Lower = more consistent, higher = more varied."
    )
    top_p: Optional[float] = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Nucleus sampling probability. Controls diversity of output."
    )
    max_tokens: Optional[int] = Field(
        default=1200,
        ge=100,
        le=4096,
        description="Maximum number of audio tokens to generate."
    )

    # output
    response_format: Literal["wav", "mp3"] = Field(default="wav")

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: Optional[str]) -> Optional[str]:
        if v and v not in LANGUAGE_CODES:
            return "auto"
        return v


class VoiceEnrollRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Voice name")
    description: Optional[str] = Field(default="", max_length=500, description="Voice description")
    ref_text: str = Field(..., min_length=1, max_length=2000, description="Exact transcript of the reference audio")
    language: Optional[str] = Field(default="auto", description="Language code or 'auto'")


class OpenAISpeechRequest(BaseModel):
    model: str = Field(default="tts-1-hd", description="Model: tts-1 (lite) or tts-1-hd (pro)")
    input: str = Field(..., min_length=1, max_length=4096, description="Text to synthesize")
    voice: str = Field(
        default="alloy",
        description="Voice: alloy, echo, fable, onyx, nova, shimmer (or extended Qwen3 names)"
    )
    speed: Optional[float] = Field(default=1.0, ge=0.25, le=4.0)
    response_format: Optional[str] = Field(default="mp3", description="Output format: mp3, wav, opus, aac, flac, pcm")
    # Extended Qwen3-specific fields (non-standard, ignored by OpenAI)
    instruct: Optional[str] = Field(default=None, description="(Non-standard) Emotion/style instruction")
    language: Optional[str] = Field(default="auto", description="(Non-standard) Language code: auto, en, zh, ja, ko...")


class CleanupRequest(BaseModel):
    older_than_days: int = Field(default=7, ge=0, description="Delete outputs older than N days")
