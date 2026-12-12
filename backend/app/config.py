"""Application configuration using Pydantic Settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Autonomous AI Media Studio"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Security
    jwt_secret_key: str = "dev-insecure-secret-key-change-in-production-32b"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    # Base64-encoded 32-byte key for AES-256-GCM encryption of credentials
    credentials_encryption_key: str = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="

    # Database (PostgreSQL in Docker/Prod, SQLite fallback for local smoke dev)
    database_url: str = "sqlite+aiosqlite:///./media_studio_dev.db"
    database_echo: bool = False

    # Redis & Object Storage
    redis_url: str = "redis://localhost:6379/0"
    storage_mode: str = "auto"  # "auto" | "local" | "minio"
    storage_endpoint_url: str = "http://localhost:9000"
    storage_access_key: str = "minioadmin"
    storage_secret_key: str = "minioadmin"
    storage_bucket: str = "media-studio"
    storage_region: str = "us-east-1"

    # Optional external provider API keys (paid or free-tier)
    gemini_api_key: str = ""
    openai_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    elevenlabs_api_key: str = ""
    pexels_api_key: str = ""
    pixabay_api_key: str = ""

    # Open-source / local provider endpoints
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    comfyui_base_url: str = "http://127.0.0.1:8188"
    comfyui_wan_unet: str = "wan2.1_t2v_1.3B_bf16.safetensors"
    comfyui_wan_clip: str = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
    comfyui_wan_vae: str = "wan_2.1_vae.safetensors"
    comfyui_wan_workflow_path: str = ""
    enable_ollama: bool = False
    enable_comfyui: bool = False
    enable_piper_tts: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
