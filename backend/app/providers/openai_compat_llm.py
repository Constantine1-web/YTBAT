"""Zero-cost OpenAI-compatible LLM adapter (supports Groq free tier, OpenRouter free models, or local Ollama)."""

import json
import re
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.providers.interfaces import LLMResult


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


class OpenAICompatLLMProvider:
    """OpenAI-compatible chat completions adapter for zero-card endpoints (Groq, OpenRouter, Ollama)."""

    provider_name = "openai_compat_free"
    is_mock = False

    def __init__(self, model_name: str | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.base_url = self.settings.openai_compat_base_url.rstrip("/")
        self.api_key = self.settings.openai_compat_api_key.strip()
        self.model_name = model_name or self.settings.openai_compat_model
        if not self.base_url:
            raise RuntimeError("OPENAI_COMPAT_BASE_URL must be configured for openai_compat LLM provider.")
        if not self.api_key and "localhost" not in self.base_url and "host.docker.internal" not in self.base_url:
            raise RuntimeError("OPENAI_COMPAT_API_KEY is required for hosted OpenAI-compatible endpoints.")

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        response_schema: Any = None,
    ) -> LLMResult:
        is_pydantic = isinstance(response_schema, type) and issubclass(response_schema, BaseModel)
        sys_msg = system_instruction.strip()
        if response_schema is not None:
            schema_hint = ""
            if is_pydantic:
                try:
                    schema_hint = json.dumps(response_schema.model_json_schema())
                except Exception:
                    schema_hint = ""
            json_rules = "Respond ONLY with a single valid JSON object. No markdown, no prose."
            if schema_hint:
                json_rules += f"\nJSON Schema: {schema_hint}"
            sys_msg = f"{sys_msg}\n\n{json_rules}".strip()

        messages: list[dict[str, str]] = []
        if sys_msg:
            messages.append({"role": "system", "content": sys_msg})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": 0.4,
        }
        if response_schema is not None:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=45.0,
        )
        resp.raise_for_status()
        body = resp.json()

        choices = body.get("choices", [])
        text = str(choices[0]["message"]["content"]) if choices else ""
        parsed = None
        if response_schema is not None and text.strip():
            cleaned = _strip_json_fences(text)
            try:
                raw_obj = json.loads(cleaned)
                if is_pydantic:
                    try:
                        parsed = response_schema.model_validate(raw_obj).model_dump()
                    except Exception:
                        parsed = raw_obj
                else:
                    parsed = raw_obj
            except json.JSONDecodeError:
                parsed = None

        usage = body.get("usage") or {}
        return LLMResult(
            text=text,
            parsed_json=parsed,
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
            provider=self.provider_name,
            model=self.model_name,
            is_mock=False,
        )
