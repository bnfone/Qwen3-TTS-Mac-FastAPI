from typing import Literal, Optional, List
from datetime import datetime
from pydantic import BaseModel


class JobResponse(BaseModel):
    id: str
    status: Literal["pending", "running", "completed", "failed"]
    progress: float = 0.0
    queue_position: Optional[int] = None
    output_url: Optional[str] = None
    output_filename: Optional[str] = None
    duration_seconds: Optional[float] = None
    error: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    request_summary: Optional[dict] = None


class BuiltinVoice(BaseModel):
    name: str
    language: str
    description: str


class ClonedVoice(BaseModel):
    id: str
    name: str
    description: str
    language: str
    ref_text: str
    created_at: datetime
    audio_url: Optional[str] = None


class VoicesResponse(BaseModel):
    builtin: List[BuiltinVoice]
    cloned: List[ClonedVoice]


class ModelVariantInfo(BaseModel):
    alias: str
    display_name: str
    hf_repo: str
    size_description: str
    type: Literal["custom_voice", "voice_design", "voice_clone_base"]
    model_size: Literal["1.7b", "0.6b"]
    status: Literal["unloaded", "loading", "ready", "error"]
    loaded_at: Optional[datetime] = None
    error: Optional[str] = None


class ModelsResponse(BaseModel):
    models: List[ModelVariantInfo]
    active_variant: Optional[str] = None


class HistoryItem(BaseModel):
    id: str
    text_preview: str
    speaker: Optional[str] = None
    mode: str
    model_variant: str
    created_at: datetime
    duration_seconds: Optional[float] = None
    file_size_bytes: Optional[int] = None
    audio_url: str
    format: str


class HistoryResponse(BaseModel):
    items: List[HistoryItem]
    total: int
    page: int
    limit: int


class CleanupResponse(BaseModel):
    deleted_count: int
    freed_bytes: int
