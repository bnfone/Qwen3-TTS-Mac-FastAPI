from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # Server
    host: str = "0.0.0.0"
    port: int = 8765

    # Model settings
    default_model: str = "1.7b-custom"
    preload_on_startup: bool = True
    multi_model: bool = False

    # Generation
    generation_timeout_seconds: int = 300
    max_queue_size: int = 50
    default_output_format: str = "wav"

    # Storage paths
    outputs_dir: str = "data/outputs"
    voices_dir: str = "data/voices"
    uploads_dir: str = "data/uploads"
    history_db_path: str = "data/history.db"
    max_output_dir_mb: int = 2000
    output_ttl_hours: int = 72

    # Upload limits
    max_ref_audio_size_mb: int = 50

    # HuggingFace token for model downloads (optional but avoids rate limits)
    hf_token: Optional[str] = Field(default=None)

    # Optional API key auth
    api_key: Optional[str] = Field(default=None)

    model_config = {"env_file": ".env", "case_sensitive": False}


settings = Settings()
