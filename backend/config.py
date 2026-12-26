"""Settings from environment variables with the prefix WALLVISION_, or from backend/.env."""

from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WALLVISION_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    max_upload_mb: int = Field(default=64, ge=1, le=512)

    max_concurrent_jobs: int = Field(default=2, ge=1, le=64)
    queue_timeout_s: float = Field(default=10.0, gt=0, le=120)

    ws_max_connections: int = Field(default=50, ge=1)
    ws_idle_timeout_s: float = Field(default=600.0, gt=0)
    ws_stage_delay_ms: int = Field(default=150, ge=0, le=2000)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["text", "json"] = "text"
    enable_docs: bool = True

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _check_origins(cls, value: list[str]) -> list[str]:
        for origin in value:
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"'{origin}' must be a full origin such as https://example.com")
        return value
