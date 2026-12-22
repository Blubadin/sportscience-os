from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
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

    ai_provider: str = "mock"
    gemini_api_key: str = ""
    openai_api_key: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
