import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: PostgresDsn | None = None
    auth_mode: Literal["local", "disabled"] = "local"
    account_mail_port: int | None = Field(default=None, ge=1, le=65535)
    assistant_provider: Literal["mock", "ollama", "openai", "disabled"] = "mock"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"
    llm_ollama_model: str = "qwen3:4b"
    llm_ollama_url: str = "http://127.0.0.1:11434"
    llm_timeout: int = Field(default=30, ge=2, le=90)
    llm_max_output_tokens: int = Field(default=512, ge=128, le=1024)
    llm_daily_calls: int = Field(default=30, ge=1, le=10000)
    llm_calls_per_minute: int = Field(default=6, ge=1, le=100)
    llm_daily_tokens: int = Field(default=150000, ge=1, le=10000000)
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    microsoft_client_id: str | None = None
    microsoft_client_secret: SecretStr | None = None
    microsoft_tenant: str = "common"
    workflow_provider: Literal["mock", "google", "microsoft"] = "mock"
    integration_token_key: SecretStr | None = None
    whisper_model_dir: Path = PROJECT_ROOT / ".local" / "whisper" / "base"
    whisper_language: str | None = None
    meeting_storage_dir: Path = PROJECT_ROOT / ".local" / "meetings"
    meeting_broker_url: str = "redis://127.0.0.1:6379/0"
    meeting_queue: str = "executive-meetings"
    embedding_model_dir: Path = PROJECT_ROOT / ".local" / "embeddings" / "minilm"
    knowledge_collection: str = "executive_knowledge_minilm_v1"
    knowledge_ollama_model: str | None = None
    knowledge_ollama_url: str = "http://127.0.0.1:11434"
    frontend_origin: str = "http://127.0.0.1:3000"
    qdrant_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:6333")
    n8n_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:5678")

    @field_validator("whisper_model_dir", "meeting_storage_dir", "embedding_model_dir")
    @classmethod
    def resolve_local_path(cls, value: Path) -> Path:
        return value if value.is_absolute() else PROJECT_ROOT / value

    @field_validator("microsoft_tenant")
    @classmethod
    def tenant_name(cls, value: str) -> str:
        if value not in {"common", "organizations", "consumers"} and not re.fullmatch(
            r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value
        ):
            raise ValueError("Use a Microsoft tenant UUID or a supported multitenant selector.")
        return value

    @field_validator("knowledge_collection")
    @classmethod
    def collection_name(cls, value: str) -> str:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value):
            raise ValueError("Use a simple Qdrant collection name.")
        return value

    @field_validator("database_url")
    @classmethod
    def require_psycopg_driver(cls, value: PostgresDsn | None) -> PostgresDsn | None:
        if value is not None and value.scheme != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use postgresql+psycopg")
        return value

    @field_validator("frontend_origin", "knowledge_ollama_url", "llm_ollama_url")
    @classmethod
    def require_loopback_origin(cls, value: str) -> str:
        url = urlsplit(value)
        if (
            url.scheme != "http"
            or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username is not None
            or url.password is not None
            or url.path
            or url.query
            or url.fragment
        ):
            raise ValueError("Use an HTTP loopback origin without a path.")
        return value
