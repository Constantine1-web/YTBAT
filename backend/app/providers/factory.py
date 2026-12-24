"""Provider factory resolving explicitly configured paid or $0 zero-card providers."""

from app.config import Settings, get_settings
from app.core.exceptions import PaidIntegrationDisabledError
from app.providers.interfaces import (
    ImageGenerationProvider,
    LLMProvider,
    VideoGenerationProvider,
    VoiceProvider,
)
from app.providers.mocks import (
    MockImageProvider,
    MockLLMProvider,
    MockVideoProvider,
    MockVoiceProvider,
)


def get_llm_provider(model_name: str | None = None, settings: Settings | None = None, use_mock: bool = False) -> LLMProvider:
    if use_mock:
        return MockLLMProvider()
    cfg = settings or get_settings()
    if cfg.llm_provider == "openai_compat":
        from app.providers.openai_compat_llm import OpenAICompatLLMProvider

        return OpenAICompatLLMProvider(model_name=model_name, settings=cfg)
    if not cfg.google_api_key:
        raise PaidIntegrationDisabledError("google_gemini (GOOGLE_API_KEY is not configured)")
    from app.providers.gemini_llm import GeminiLLMProvider

    return GeminiLLMProvider(model_name=model_name, settings=cfg)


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


def get_voice_provider(
    settings: Settings | None = None,
    use_mock: bool = False,
    tts_enabled_override: bool | None = None,
) -> VoiceProvider:
    if use_mock:
        return MockVoiceProvider()
    cfg = settings or get_settings()
    if cfg.voice_provider == "edge_tts" and cfg.edge_tts_enabled:
        from app.providers.voice_edge import EdgeTTSProvider

        return EdgeTTSProvider(settings=cfg)
    tts_enabled = cfg.google_cloud_tts_enabled if tts_enabled_override is None else tts_enabled_override
    if not tts_enabled:
        raise PaidIntegrationDisabledError("google_cloud_tts (GOOGLE_CLOUD_TTS_ENABLED=false)")
    from app.providers.image_gemini import GoogleCloudTTSProvider

    return GoogleCloudTTSProvider(settings=cfg)
