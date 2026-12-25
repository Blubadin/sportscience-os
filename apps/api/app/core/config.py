from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,  # validation errors must never print secrets
    )

    app_name: str = "SPORTSCIENCE OS API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_debug: bool = True

    database_url: str = (
        "postgresql+asyncpg://postgres:postgres_dev_password@localhost:5432/sportscience_os"
    )
    database_url_app: str = (
        "postgresql+asyncpg://sportscience_app:sportscience_app_dev@localhost:5432/sportscience_os"
    )
    redis_url: str = "redis://localhost:6379/0"

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin_dev_password"
    minio_bucket: str = "sportscience-media"
    minio_use_ssl: bool = False

    jwt_secret_key: str = "dev-only-change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    cors_origins: str = "http://localhost:3000"

    ai_photo_enabled: bool = False
    ai_provider: Literal["mock", "gemini"] = "mock"
    ai_model: str = "gemini-3.5-flash-lite"
    ai_timeout_seconds: float = Field(default=25.0, gt=0, le=60)
    ai_daily_limit_per_athlete: int = Field(default=10, ge=0)
    ai_daily_limit_per_org: int = Field(default=300, ge=0)
    gemini_api_key: str = Field(default="", repr=False)

    @field_validator("ai_provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _check_ai_provider(self) -> "Settings":
        # Fail at startup: silently falling back to mock would show athletes fake results.
        if self.ai_provider == "gemini" and not self.gemini_api_key.strip():
            raise ValueError("AI_PROVIDER=gemini requires GEMINI_API_KEY")
        if (
            self.app_env.lower() == "production"
            and self.ai_photo_enabled
            and self.ai_provider == "mock"
        ):
            raise ValueError("AI_PHOTO_ENABLED in production requires a real AI_PROVIDER")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
