"""Google Gemini API adapter using the official google-genai SDK."""

import json
from typing import Any

from google.genai import types

from app.config import Settings, get_settings
from app.providers.genai_client import build_genai_client
from app.providers.interfaces import LLMResult


class GeminiLLMProvider:
    """Configurable Gemini reasoning/text adapter (no hardcoded model IDs)."""

    provider_name = "google_gemini"
    is_mock = False

    def __init__(self, model_name: str | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.gemini_text_model
        if not self.settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for live GeminiLLMProvider.")
        self.client = build_genai_client(self.settings)

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResult:
        config_kwargs: dict[str, Any] = {}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if response_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"

        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(**config_kwargs) if config_kwargs else None,
        )
        text = response.text or ""
        parsed = None
        if response_schema is not None and text.strip():
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None

        usage = getattr(response, "usage_metadata", None)
        in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        return LLMResult(
            text=text,
            parsed_json=parsed,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            provider=self.provider_name,
            model=self.model_name,
            is_mock=False,
        )
