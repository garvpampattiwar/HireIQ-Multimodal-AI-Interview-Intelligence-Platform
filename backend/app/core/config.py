from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "HireIQ"
    env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "dev-insecure-secret-key-change-in-production-min-32-chars"
    access_token_expire_minutes: int = 480
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Seed manager account
    seed_manager_email: str = "manager@hireiq.local"
    seed_manager_password: str = "ChangeMeNow!123"
    seed_manager_name: str = "Hiring Manager"

    # Database
    database_url: str = "postgresql+psycopg://hireiq:hireiq_dev_password@localhost:5432/hireiq"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = False

    # Ephemeral audio & reports
    temp_audio_dir: str = str(PROJECT_ROOT / "tmp_audio")
    reports_dir: str = str(PROJECT_ROOT / "generated_reports")
    max_upload_mb: int = 25
    audio_chunk_duration_ms: int = 30000

    # Whisper
    whisper_model: Literal["tiny", "base", "small"] = "base"
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_language: str = "en"
    whisper_max_retries: int = 3

    # NLP
    spacy_model: str = "en_core_web_sm"

    # LLM Evaluation (server-side only)
    llm_provider: Literal["gemini", "openai"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-5.4-mini"
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 2
    llm_temperature: float = 0.0
    prompt_version: str = "v1.0"

    # Deterministic recommendation thresholds (0-100 content score)
    threshold_proceed: float = 75.0
    threshold_hold: float = 50.0

    # External config files
    rubrics_dir: str = str(PROJECT_ROOT / "rubrics")
    prompts_dir: str = str(PROJECT_ROOT / "prompts")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @field_validator("whisper_model", mode="before")
    @classmethod
    def normalize_whisper_model(cls, v: str) -> str:
        return str(v).strip().lower()

    @field_validator("llm_provider", mode="before")
    @classmethod
    def normalize_llm_provider(cls, v: str) -> str:
        return str(v).strip().lower()


@lru_cache
def get_settings() -> Settings:
    return Settings()
