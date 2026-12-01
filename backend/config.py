from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Environment
    env: str = "development"
    debug: bool = False

    # API
    api_title: str = "Financial Advisor API"
    api_version: str = "0.1.0"

    # Database
    database_url: str = "postgresql://user:password@localhost:5432/financial_advisor"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # MinIO / S3 Storage
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "financial-advisor"
    minio_secure: bool = False

    # File Upload
    max_upload_size_mb: int = 100
    allowed_extensions: list = ["csv", "xlsx", "xls"]

    # AI adviser; credentials come from ANTHROPIC_API_KEY or an `ant auth login` profile
    advisor_model: str = "claude-opus-5-5"
    advisor_effort: str = "high"

    # Security
    secret_key: str = "your-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
