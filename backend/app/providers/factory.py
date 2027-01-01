"""Provider factory resolving explicitly configured paid or $0 zero-card providers & free multi-provider failover."""

import logging
from typing import Any

from app.config import Settings, get_settings
from app.core.exceptions import PaidIntegrationDisabledError
from app.providers.interfaces import (
    ImageGenerationProvider,
    LLMProvider,
    LLMResult,
    VideoGenerationProvider,
    VoiceProvider,
)
from app.providers.mocks import (
    MockImageProvider,
    MockLLMProvider,
    MockVideoProvider,
    MockVoiceProvider,
)

logger = logging.getLogger("ytbat.provider_factory")


def _has_openai_compat_configured(cfg: Settings) -> bool:
    base = (cfg.openai_compat_base_url or "").strip().lower()
    if not base:
        return False
    if (cfg.openai_compat_api_key or "").strip():
        return True
    return any(local in base for local in ("localhost", "127.0.0.1", "host.docker.internal"))


class ResilientLLMProvider:
    """Wraps primary and optional secondary zero-cost LLM providers for automatic failover."""

    is_mock = False

    def __init__(self, providers: list[LLMProvider]):
        if not providers:
            raise ValueError("ResilientLLMProvider requires at least one underlying LLM provider.")
        self.providers = providers
        self.provider_name = providers[0].provider_name
        self.model_name = providers[0].model_name

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        response_schema: Any = None,
    ) -> LLMResult:
        last_exc: Exception | None = None
        for idx, prov in enumerate(self.providers):
            try:
                res = prov.generate(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    response_schema=response_schema,
                )
                self.provider_name = res.provider or prov.provider_name
                self.model_name = res.model or prov.model_name
                return res
            except Exception as exc:
                last_exc = exc
                if idx < len(self.providers) - 1:
                    logger.warning(
                        "Primary LLM provider '%s' exhausted/failed (%s); failing over to secondary free provider '%s'.",
                        prov.provider_name,
                        exc,
                        self.providers[idx + 1].provider_name,
                    )
        assert last_exc is not None
        raise last_exc


def get_llm_pool_status(settings: Settings | None = None, db: Any = None) -> dict[str, Any]:
    """Return non-secret telemetry describing active free-tier LLM rotation and cross-provider failover."""
    from app.providers.gemini_llm import get_cooldown_sync_metadata, get_model_cooldown_status

    cfg = settings or get_settings()
    gemini_candidates = [cfg.gemini_text_model] + [
        m.strip()
        for m in (cfg.gemini_fallback_models or "").split(",")
        if m.strip() and m.strip() != cfg.gemini_text_model
    ]
    compat_candidates = [cfg.openai_compat_model] + [
        m.strip()
        for m in (cfg.openai_compat_fallback_models or "").split(",")
        if m.strip() and m.strip() != cfg.openai_compat_model
    ]
    has_google = bool((cfg.google_api_key or "").strip())
    has_compat = _has_openai_compat_configured(cfg)

    gemini_statuses = get_model_cooldown_status(gemini_candidates, api_key=cfg.google_api_key, db=db)
    sync_meta = get_cooldown_sync_metadata()
    google_mode = (
        "vertex_paid"
        if str(cfg.google_genai_use_vertexai).lower() == "true"
        else str(getattr(cfg, "google_billing_mode", "ai_studio_free")).lower()
    )
    return {
        "primary_provider": cfg.llm_provider,
        "auto_failover_enabled": bool(getattr(cfg, "llm_auto_failover", True)),
        "google_ai_studio_configured": has_google,
        "google_billing_mode": google_mode,
        "google_free_tier_mode": google_mode == "ai_studio_free",
        "cooldown_sync_status": sync_meta["cooldown_sync_status"],
        "last_synced_at": sync_meta["last_synced_at"],
        "gemini_models": gemini_statuses,
        "available_gemini_count": sum(1 for item in gemini_statuses if item["status"] == "available"),
        "secondary_openai_compat_configured": has_compat,
        "openai_compat_base_url": cfg.openai_compat_base_url if has_compat else None,
        "openai_compat_models": compat_candidates if has_compat else [],
    }


def get_llm_provider(
    model_name: str | None = None,
    settings: Settings | None = None,
    use_mock: bool = False,
    cost_hooks: Any = None,
) -> LLMProvider:
    if use_mock:
        return MockLLMProvider()
    cfg = settings or get_settings()
    auto_failover = bool(getattr(cfg, "llm_auto_failover", True))

    if cfg.llm_provider == "openai_compat":
        from app.providers.openai_compat_llm import OpenAICompatLLMProvider

        primary = OpenAICompatLLMProvider(model_name=model_name, settings=cfg, cost_hooks=cost_hooks)
        if auto_failover and cfg.google_api_key:
            from app.providers.gemini_llm import GeminiLLMProvider

            return ResilientLLMProvider([primary, GeminiLLMProvider(settings=cfg, cost_hooks=cost_hooks)])
        return primary

    if not cfg.google_api_key:
        if auto_failover and _has_openai_compat_configured(cfg):
            from app.providers.openai_compat_llm import OpenAICompatLLMProvider

            return OpenAICompatLLMProvider(model_name=model_name, settings=cfg, cost_hooks=cost_hooks)
        raise PaidIntegrationDisabledError("google_gemini (GOOGLE_API_KEY is not configured)")

    from app.providers.gemini_llm import GeminiLLMProvider

    primary_gemini = GeminiLLMProvider(model_name=model_name, settings=cfg, cost_hooks=cost_hooks)
    if auto_failover and _has_openai_compat_configured(cfg):
        from app.providers.openai_compat_llm import OpenAICompatLLMProvider

        return ResilientLLMProvider([primary_gemini, OpenAICompatLLMProvider(settings=cfg, cost_hooks=cost_hooks)])
    return primary_gemini


def get_video_provider(
    provider_name: str | None = None,
    model_name: str | None = None,
    settings: Settings | None = None,
    use_mock: bool = False,
    enabled_override: bool | None = None,
) -> VideoGenerationProvider:
    if use_mock:
        return MockVideoProvider()
    cfg = settings or get_settings()
    video_enabled = cfg.video_generation_enabled if enabled_override is None else enabled_override
    if not video_enabled:
        raise PaidIntegrationDisabledError("video_generation (VIDEO_GENERATION_ENABLED=false)")
    target = provider_name or cfg.video_provider
    if target == "google_veo":
        from app.providers.video_veo import VertexVeoVideoProvider

        return VertexVeoVideoProvider(model_name=model_name, settings=cfg)
    from app.providers.video_omni import GeminiOmniVideoProvider

    return GeminiOmniVideoProvider(model_name=model_name, settings=cfg)


def get_image_provider(
    model_name: str | None = None,
    settings: Settings | None = None,
    use_mock: bool = False,
    enabled_override: bool | None = None,
) -> ImageGenerationProvider:
    if use_mock:
        return MockImageProvider()
    cfg = settings or get_settings()
    image_enabled = cfg.image_generation_enabled if enabled_override is None else enabled_override
    if not image_enabled:
        raise PaidIntegrationDisabledError("image_generation (IMAGE_GENERATION_ENABLED=false)")
    from app.providers.image_gemini import GeminiImageProvider

    return GeminiImageProvider(model_name=model_name, settings=cfg)


class ResilientVoiceProvider:
    """Tries configured primary free expressive voice engine and fails over safely if unavailable or quota-limited."""

    is_mock = False

    def __init__(self, providers: list[VoiceProvider], cost_hooks: Any = None):
        if not providers:
            raise ValueError("ResilientVoiceProvider requires at least one VoiceProvider.")
        self.providers = providers
        self.cost_hooks = cost_hooks
        self.provider_name = providers[0].provider_name
        self.model_name = providers[0].model_name

    def synthesize(
        self,
        text: str,
        voice_name: str = "am_michael",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ):
        last_exc: Exception | None = None
        for idx, prov in enumerate(self.providers):
            res_id = None
            if self.cost_hooks is not None:
                res_id = self.cost_hooks.preflight(prov.provider_name, prov.model_name)
            try:
                res = prov.synthesize(
                    text=text,
                    voice_name=voice_name,
                    speaking_rate=speaking_rate,
                    pitch=pitch,
                )
                self.provider_name = res.provider or prov.provider_name
                self.model_name = res.model or prov.model_name
                if self.cost_hooks is not None and res_id is not None:
                    self.cost_hooks.settle(
                        res_id,
                        provider=self.provider_name,
                        model=self.model_name,
                        actual_units=len(text),
                        metadata={"voice_name": voice_name},
                    )
                return res
            except Exception as exc:
                last_exc = exc
                if self.cost_hooks is not None and res_id is not None:
                    self.cost_hooks.release(res_id, reason=f"{type(exc).__name__}:{str(exc)[:120]}")
                if idx < len(self.providers) - 1:
                    logger.warning(
                        "Voice provider '%s' failed (%s); falling back to '%s'.",
                        prov.provider_name,
                        exc,
                        self.providers[idx + 1].provider_name,
                    )
        assert last_exc is not None
        raise last_exc


def get_voice_provider(
    settings: Settings | None = None,
    use_mock: bool = False,
    tts_enabled_override: bool | None = None,
    provider_override: str | None = None,
    db: Any = None,
    owner_user_id: Any = None,
    cost_hooks: Any = None,
) -> VoiceProvider:
    if use_mock:
        return MockVoiceProvider()
    cfg = settings or get_settings()
    chosen = (provider_override or cfg.voice_provider or "kokoro_tts").strip().lower()

    if chosen == "google_cloud_tts":
        tts_enabled = cfg.google_cloud_tts_enabled if tts_enabled_override is None else tts_enabled_override
        if not tts_enabled:
            raise PaidIntegrationDisabledError("google_cloud_tts (GOOGLE_CLOUD_TTS_ENABLED=false)")
        from app.providers.image_gemini import GoogleCloudTTSProvider

        return GoogleCloudTTSProvider(settings=cfg)

    chain: list[VoiceProvider] = []
    from app.providers.cloudflare_creds import get_cloudflare_credentials, get_elevenlabs_api_key

    cf = get_cloudflare_credentials(db, owner_user_id, cfg) if (db and owner_user_id) else {
        "account_id": cfg.cloudflare_account_id,
        "ai_api_token": cfg.cloudflare_ai_api_token,
    }
    el_key = get_elevenlabs_api_key(db, owner_user_id, cfg) if (db and owner_user_id) else cfg.elevenlabs_api_key

    def _add_kokoro():
        if cfg.kokoro_enabled:
            from app.providers.voice_kokoro import KokoroTTSProvider

            chain.append(KokoroTTSProvider(settings=cfg))

    def _add_aura():
        if cf.get("account_id") and cf.get("ai_api_token"):
            from app.providers.voice_cloudflare import CloudflareAuraTTSProvider

            aura = CloudflareAuraTTSProvider(
                settings=cfg,
                account_id_override=cf["account_id"],
                api_token_override=cf["ai_api_token"],
            )
            if aura.is_configured:
                chain.append(aura)

    def _add_elevenlabs():
        if el_key:
            from app.providers.voice_elevenlabs import ElevenLabsFreeTTSProvider

            chain.append(ElevenLabsFreeTTSProvider(settings=cfg, api_key_override=el_key))

    def _add_edge():
        if cfg.edge_tts_enabled:
            from app.providers.voice_edge import EdgeTTSProvider

            chain.append(EdgeTTSProvider(settings=cfg))

    if chosen == "elevenlabs_free":
        _add_elevenlabs()
        _add_kokoro()
        _add_aura()
        _add_edge()
    elif chosen == "cloudflare_aura":
        _add_aura()
        _add_kokoro()
        _add_edge()
    elif chosen == "edge_tts":
        _add_edge()
        _add_kokoro()
    else:  # default: kokoro_tts unlimited expressive open-weight voice -> Cloudflare Aura -> Edge TTS
        _add_kokoro()
        _add_aura()
        _add_edge()

    if len(chain) == 1:
        return chain[0] if cost_hooks is None else ResilientVoiceProvider(chain, cost_hooks=cost_hooks)
    if len(chain) > 1:
        return ResilientVoiceProvider(chain, cost_hooks=cost_hooks)

    tts_enabled = cfg.google_cloud_tts_enabled if tts_enabled_override is None else tts_enabled_override
    if not tts_enabled:
        raise PaidIntegrationDisabledError("google_cloud_tts (all free voice providers disabled)")
    from app.providers.image_gemini import GoogleCloudTTSProvider

    return GoogleCloudTTSProvider(settings=cfg)
