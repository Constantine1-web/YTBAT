"""Centralised application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings with billing-safe defaults."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "YouTube Automation Studio"
    app_base_url: str = "http://localhost:3000"
    backend_base_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"

    # Security & single-owner access control
    token_encryption_key: str = ""
    owner_user_id: str = ""
    dev_auth_bypass: bool = False
    dev_owner_user_id: str = "00000000-0000-0000-0000-000000000001"
    trusted_proxy_cidrs: str = ""

    # Supabase & PostgreSQL
    next_public_supabase_url: str = ""
    next_public_supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    database_url: str = "sqlite+pysqlite:///./storage/ytbat_dev.db"

    # LLM provider ('google_gemini' for AI Studio/Vertex, or 'openai_compat' for Groq/OpenRouter/Ollama)
    llm_provider: Literal["google_gemini", "openai_compat"] = "google_gemini"
    google_api_key: str = ""
    google_billing_mode: Literal["ai_studio_free", "ai_studio_paid", "vertex_paid"] = "ai_studio_free"
    google_genai_use_vertexai: Literal["auto", "true", "false"] = "false"
    google_cloud_project: str = ""
    google_cloud_location: str = "us-central1"
    gemini_text_model: str = "gemini-3.5-flash-lite"
    gemini_reasoning_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = (
        "gemini-3.1-flash-lite,gemma-4-26b-a4b-it,gemini-3.7-flash,gemini-3.6-flash,gemini-3.8-flash,gemini-3.5-flash,gemma-4-31b-it"
    )
    llm_auto_failover: bool = True
    openai_compat_base_url: str = "https://api.groq.com/openai/v1"
    openai_compat_api_key: str = ""
    openai_compat_model: str = "openai/gpt-oss-120b"
    openai_compat_fallback_models: str = "llama-3.3-70b-versatile,llama-3.1-8b-instant"

    # Video generation
    video_provider: str = "google_omni"
    video_model: str = "gemini-omni-1.2-flash"
    video_generation_enabled: bool = False

    # Voice generation ($0 kokoro_tts unlimited expressive studio voice, cloudflare_aura, edge_tts, or optional elevenlabs)
    voice_provider: str = "kokoro_tts"
    kokoro_enabled: bool = True
    kokoro_voice: str = "am_michael"
    kokoro_cache_dir: str = "/app/whisper_cache/kokoro"
    edge_tts_enabled: bool = True
    edge_tts_voice: str = "en-US-AndrewMultilingualNeural"
    elevenlabs_api_key: str = ""
    elevenlabs_model: str = "eleven_flash_v2_5"
    google_cloud_tts_enabled: bool = False
    google_application_credentials: str = ""

    # Image generation & 100% original zero-stock AI visuals
    image_provider: str = "google_gemini"
    image_model: str = "gemini-3.1-flash-lite-image"
    image_generation_enabled: bool = False
    original_visuals_only: bool = True
    ai_svg_illustration_enabled: bool = True
    cloudflare_account_id: str = ""
    cloudflare_ai_api_token: str = ""
    cloudflare_image_model: str = "@cf/black-forest-labs/flux-1-schnell"
    huggingface_api_key: str = ""
    huggingface_image_model: str = "black-forest-labs/FLUX.1-schnell"
    pollinations_enabled: bool = False
    free_media_enabled: bool = True
    pexels_api_key: str = ""
    pixabay_api_key: str = ""

    # Storage
    storage_backend: Literal["local", "r2"] = "local"
    local_media_directory: str = "./storage/media"
    intermediate_retention_days: int = 14
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    r2_public_base_url: str = ""

    # YouTube OAuth
    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    youtube_redirect_uri: str = "http://localhost:3000/api/youtube/callback"

    # Cost controls (strictly safe defaults)
    monthly_budget_usd: float = Field(default=10.0, ge=0.0)
    max_cost_per_video_usd: float = Field(default=2.0, ge=0.0)
    max_generated_video_seconds: int = Field(default=60, ge=0)
    max_regens_per_scene: int = Field(default=2, ge=0)
    max_image_attempts_per_production: int = Field(default=12, ge=0)
    max_narration_cost_usd: float = Field(default=0.50, ge=0.0)
    max_worker_execution_seconds: int = Field(default=600, ge=30)
    allow_paid_api_calls: bool = False

    # Media tools
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    faster_whisper_model: str = "base"
    faster_whisper_device: str = "cpu"

    # Queue settings, host-level render concurrency, disk & retention policy
    queue_lease_seconds: int = 120
    queue_poll_interval_seconds: float = 2.0
    max_render_concurrency: int = Field(default=1, ge=1, le=8)
    render_host_key: str = "default-host"
    render_lease_seconds: int = Field(default=180, ge=30, le=3600)
    min_free_disk_bytes: int = Field(default=2_147_483_648, ge=0)
    clean_master_retention_days: int = Field(default=30, ge=1)
    clean_master_superseded_grace_days: int = Field(default=7, ge=1)
    alert_webhook_url: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def media_dir_path(self) -> Path:
        path = Path(self.local_media_directory)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
