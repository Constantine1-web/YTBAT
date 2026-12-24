"""Google Gemini API adapter using the official google-genai SDK with strict Structured Outputs."""

import json
import logging
import random
import re
import time
from typing import Any

from google.genai import types
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.providers.genai_client import build_genai_client
from app.providers.interfaces import LLMResult

logger = logging.getLogger("ytbat.gemini_llm")

TRANSIENT_ERROR_MARKERS = (
    "503",
    "unavailable",
    "high demand",
    "429",
    "resource_exhausted",
    "rate limit",
    "deadline_exceeded",
    "500",
    "internal",
    "overloaded",
    "temporarily",
    "server disconnected",
    "remoteprotocolerror",
    "connection reset",
    "readtimeout",
    "connecterror",
)


def _is_transient_llm_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    msg = f"{type(exc).__name__} {exc}".lower()
    return any(marker in msg for marker in TRANSIENT_ERROR_MARKERS)


def _should_cascade_fallback_model(exc: Exception) -> bool:
    """Detect daily quota exhaustion or missing/retired model errors where trying an alternate model helps."""
    msg = f"{type(exc).__name__} {exc}".lower()
    return any(
        marker in msg
        for marker in (
            "per day",
            "free_tier_requests",
            "404",
            "not_found",
            "no longer available",
            "resource_exhausted",
            "429",
        )
    )


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


class GeminiLLMProvider:
    """Configurable Gemini reasoning/text adapter with free-tier fallback cascade & strict JSON enforcement."""

    provider_name = "google_gemini"
    is_mock = False

    def __init__(
        self,
        model_name: str | None = None,
        settings: Settings | None = None,
        max_retries: int = 3,
        base_backoff_sec: float = 2.0,
    ):
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.gemini_text_model
        self.max_retries = max(1, int(max_retries))
        self.base_backoff_sec = max(0.1, float(base_backoff_sec))
        if not self.settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for live GeminiLLMProvider.")
        self.client = build_genai_client(self.settings)

    def _candidate_models(self) -> list[str]:
        candidates = [self.model_name]
        raw_fallbacks = getattr(self.settings, "gemini_fallback_models", "") or ""
        for item in raw_fallbacks.split(","):
            mid = item.strip()
            if mid and mid not in candidates:
                candidates.append(mid)
        return candidates

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        response_schema: Any = None,
    ) -> LLMResult:
        config_kwargs: dict[str, Any] = {}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction

        is_pydantic_schema = isinstance(response_schema, type) and issubclass(response_schema, BaseModel)
        has_structured_dict_schema = isinstance(response_schema, dict) and bool(response_schema.get("properties"))

        if response_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            if is_pydantic_schema or has_structured_dict_schema:
                config_kwargs["response_schema"] = response_schema

        gen_config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
        response = None
        last_exc: Exception | None = None
        used_model = self.model_name

        for candidate_model in self._candidate_models():
            used_model = candidate_model
            for attempt in range(1, self.max_retries + 1):
                try:
                    response = self.client.models.generate_content(
                        model=candidate_model,
                        contents=prompt,
                        config=gen_config,
                    )
                    break
                except Exception as exc:
                    last_exc = exc
                    msg_low = str(exc).lower()
                    is_daily_or_missing = any(
                        m in msg_low for m in ("per day", "free_tier_requests", "404", "not_found", "no longer available")
                    )
                    # Do not waste sleep retries on a hard daily limit or retired model; cascade immediately.
                    if is_daily_or_missing:
                        logger.warning(
                            "Gemini model '%s' unavailable/quota-capped (%s); cascading to next fallback.",
                            candidate_model,
                            type(exc).__name__,
                        )
                        break
                    if attempt >= self.max_retries or not _is_transient_llm_error(exc):
                        if _should_cascade_fallback_model(exc):
                            break
                        raise
                    delay = self.base_backoff_sec * (2 ** (attempt - 1)) + random.uniform(0.0, 0.5)
                    logger.warning(
                        "Transient Gemini error on '%s' attempt %d/%d (%s); retrying in %.2fs",
                        candidate_model,
                        attempt,
                        self.max_retries,
                        type(exc).__name__,
                        delay,
                    )
                    time.sleep(delay)
            if response is not None:
                break

        if response is None and last_exc is not None:
            raise last_exc
        self.model_name = used_model
        text = response.text or ""
        parsed: dict[str, Any] | list[Any] | None = None
        if response_schema is not None and text.strip():
            cleaned = _strip_json_fences(text)
            try:
                raw_obj = json.loads(cleaned)
                if is_pydantic_schema:
                    try:
                        parsed = response_schema.model_validate(raw_obj).model_dump()
                    except Exception:
                        parsed = raw_obj
                else:
                    parsed = raw_obj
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
            model=used_model,
            is_mock=False,
        )
