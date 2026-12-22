"""Google Gemini native image generation and Google Cloud TTS adapters."""

import base64

from google.genai import types

from app.config import Settings, get_settings
from app.providers.genai_client import build_genai_client
from app.providers.interfaces import ImageGenResult, VoiceGenResult


class GeminiImageProvider:
    """Configurable native Gemini image adapter (replaces retired Imagen 4 endpoints)."""

    provider_name = "google_gemini"
    is_mock = False

    def __init__(self, model_name: str | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.image_model or "gemini-3.1-flash-lite-image"
        if not self.settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for GeminiImageProvider.")
        self.client = build_genai_client(self.settings)

    def generate_image(self, prompt: str, aspect_ratio: str = "9:16") -> ImageGenResult:
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
            ),
        )
        for part in getattr(response, "parts", []) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                raw = inline.data if isinstance(inline.data, bytes) else base64.b64decode(inline.data)
                return ImageGenResult(
                    image_bytes=raw,
                    mime_type=getattr(inline, "mime_type", "image/png"),
                    width=1080,
                    height=1920,
                    provider=self.provider_name,
                    model=self.model_name,
                    is_mock=False,
                )
        raise RuntimeError(f"Model {self.model_name} returned no image bytes.")


class GoogleCloudTTSProvider:
    """Google Cloud Text-to-Speech adapter tracking monthly free-tier allowances."""

    provider_name = "google_cloud_tts"
    is_mock = False

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = "en-US-Neural2-J"
        try:
            from google.cloud import texttospeech
        except ImportError as exc:
            raise RuntimeError("google-cloud-texttospeech package is required for live Google Cloud TTS.") from exc
        self._tts = texttospeech
        self.client = texttospeech.TextToSpeechClient()

    def synthesize(
        self,
        text: str,
        voice_name: str = "en-US-Neural2-J",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        self.model_name = voice_name
        lang_parts = voice_name.split("-")
        language_code = "-".join(lang_parts[:2]) if len(lang_parts) >= 2 else "en-US"
        synthesis_input = self._tts.SynthesisInput(text=text)
        voice = self._tts.VoiceSelectionParams(language_code=language_code, name=voice_name)
        audio_config = self._tts.AudioConfig(
            audio_encoding=self._tts.AudioEncoding.LINEAR16,
            speaking_rate=speaking_rate,
            pitch=pitch,
        )
        response = self.client.synthesize_speech(
            input=synthesis_input, voice=voice, audio_config=audio_config
        )
        est_duration = max(1.0, len(text.split()) / 2.6)
        return VoiceGenResult(
            audio_bytes=response.audio_content,
            mime_type="audio/wav",
            character_count=len(text),
            duration_sec=est_duration,
            provider=self.provider_name,
            model=voice_name,
            is_mock=False,
        )
