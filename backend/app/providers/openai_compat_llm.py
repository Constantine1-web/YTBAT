"""Zero-cost OpenAI-compatible LLM adapter (supports Groq free tier, OpenRouter free models, or local Ollama)."""

import json
import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.providers.interfaces import LLMResult

logger = logging.getLogger("ytbat.openai_compat_llm")


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _extract_json_value(raw_text: str) -> dict[str, Any] | list[Any] | None:
    cleaned = _strip_json_fences(raw_text)
    if not cleaned:
        return None
    try:
        val = json.loads(cleaned)
        if isinstance(val, (dict, list)):
            return val
    except json.JSONDecodeError:
        pass
    for start_char, end_char in (("{", "}"), ("[", "]")):
        idx_start = cleaned.find(start_char)
        idx_end = cleaned.rfind(end_char)
        if idx_start != -1 and idx_end > idx_start:
            try:
                val = json.loads(cleaned[idx_start : idx_end + 1])
                if isinstance(val, (dict, list)):
                    return val
            except json.JSONDecodeError:
                continue
    return None


class OpenAICompatLLMProvider:
    """OpenAI-compatible chat completions adapter for zero-card endpoints (Groq, OpenRouter, Ollama)."""

    provider_name = "openai_compat_free"
    is_mock = False

    def __init__(self, model_name: str | None = None, settings: Settings | None = None, cost_hooks: Any = None):
        self.settings = settings or get_settings()
        self.base_url = self.settings.openai_compat_base_url.rstrip("/")
        self.api_key = self.settings.openai_compat_api_key.strip()
        self.model_name = model_name or self.settings.openai_compat_model
        self.cost_hooks = cost_hooks
        if not self.base_url:
            raise RuntimeError("OPENAI_COMPAT_BASE_URL must be configured for openai_compat LLM provider.")
        if not self.api_key and "localhost" not in self.base_url and "127.0.0.1" not in self.base_url and "host.docker.internal" not in self.base_url:
            raise RuntimeError("OPENAI_COMPAT_API_KEY is required for hosted OpenAI-compatible endpoints.")

    def _candidate_models(self) -> list[str]:
        candidates = [self.model_name]
        raw_fallbacks = getattr(self.settings, "openai_compat_fallback_models", "") or ""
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

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        body: dict[str, Any] | None = None
        last_exc: Exception | None = None
        used_model = self.model_name

        for candidate_model in self._candidate_models():
            used_model = candidate_model
            res_id = None
            if self.cost_hooks is not None:
                res_id = self.cost_hooks.preflight(self.provider_name, candidate_model)
            payload: dict[str, Any] = {
                "model": candidate_model,
                "messages": messages,
                "temperature": 0.4,
            }
            if response_schema is not None:
                payload["response_format"] = {"type": "json_object"}

            try:
                resp = httpx.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=45.0,
                )
                resp.raise_for_status()
                body = resp.json()
                usage = body.get("usage") or {}
                if self.cost_hooks is not None and res_id is not None:
                    tot = int(usage.get("prompt_tokens", 0) or 0) + int(usage.get("completion_tokens", 0) or 0)
                    actual_k = round(max(0.01, tot / 1000.0), 4) if tot > 0 else None
                    self.cost_hooks.settle(res_id, provider=self.provider_name, model=candidate_model, actual_units=actual_k)
                break
            except Exception as exc:
                last_exc = exc
                msg = f"{type(exc).__name__} {exc}".lower()
                # If a local/compat model rejects response_format json_object, retry plain once
                if response_schema is not None and "response_format" in msg:
                    try:
                        payload.pop("response_format", None)
                        resp = httpx.post(
                            f"{self.base_url}/chat/completions",
                            headers=headers,
                            json=payload,
                            timeout=45.0,
                        )
                        resp.raise_for_status()
                        body = resp.json()
                        usage = body.get("usage") or {}
                        if self.cost_hooks is not None and res_id is not None:
                            tot = int(usage.get("prompt_tokens", 0) or 0) + int(usage.get("completion_tokens", 0) or 0)
                            actual_k = round(max(0.01, tot / 1000.0), 4) if tot > 0 else None
                            self.cost_hooks.settle(res_id, provider=self.provider_name, model=candidate_model, actual_units=actual_k)
                        break
                    except Exception as inner_exc:
                        last_exc = inner_exc
                if self.cost_hooks is not None and res_id is not None:
                    self.cost_hooks.release(res_id, reason=f"{type(last_exc).__name__}:{str(last_exc)[:120]}")
                logger.warning("OpenAI-compat model '%s' failed (%s); cascading if fallbacks remain.", candidate_model, exc)

        if body is None and last_exc is not None:
            raise last_exc
        assert body is not None

        self.model_name = used_model
        choices = body.get("choices", [])
        text = str(choices[0]["message"]["content"]) if choices else ""
        parsed = None
        if response_schema is not None and text.strip():
            raw_obj = _extract_json_value(text)
            if raw_obj is not None:
                if is_pydantic:
                    try:
                        parsed = response_schema.model_validate(raw_obj).model_dump()
                    except Exception:
                        parsed = raw_obj
                else:
                    parsed = raw_obj

        usage = body.get("usage") or {}
        return LLMResult(
            text=text,
            parsed_json=parsed,
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
            provider=self.provider_name,
            model=used_model,
            is_mock=False,
        )
