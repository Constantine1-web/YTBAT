"""Google Gemini / Gemma API adapter with verified free-tier model rotation, cooldown caching, and JSON fallback."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import random
import re
import threading
import time
from typing import Any

from google.genai import types
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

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
    "504",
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

# Process-wide cooldown cache keyed by (api_key_fingerprint, model_name) -> (expires_monotonic, reason)
# Also synced to Postgres table `llm_model_cooldowns` so ytbat-backend and ytbat-worker share state.
_COOLDOWN_LOCK = threading.Lock()
_MODEL_COOLDOWNS: dict[tuple[str, str], tuple[float, str]] = {}
_LAST_SYNC_STATUS: str = "uninitialized"
_LAST_SYNCED_AT: datetime | None = None


def get_cooldown_sync_metadata() -> dict[str, Any]:
    """Return explicit cooldown synchronization health for API & dashboard visibility."""
    with _COOLDOWN_LOCK:
        return {
            "cooldown_sync_status": _LAST_SYNC_STATUS,
            "last_synced_at": _LAST_SYNCED_AT.isoformat() if _LAST_SYNCED_AT is not None else None,
        }


def _set_sync_state(status: str, synced_at: datetime | None = None) -> None:
    global _LAST_SYNC_STATUS, _LAST_SYNCED_AT
    with _COOLDOWN_LOCK:
        _LAST_SYNC_STATUS = status
        if synced_at is not None:
            _LAST_SYNCED_AT = synced_at


def _key_fingerprint(api_key: str) -> str:
    raw = (api_key or "").strip()
    if not raw:
        return "empty"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _get_pg_sync_session() -> tuple[Session, bool] | None:
    """Open a short-lived session ONLY on PostgreSQL so unit tests on SQLite stay isolated."""
    try:
        from app.db.session import get_engine, get_session_factory

        eng = get_engine()
        if eng.dialect.name != "postgresql":
            return None
        return get_session_factory()(), True
    except Exception:
        return None


def mark_model_cooldown(
    model_name: str,
    seconds: float,
    reason: str = "rate_limited",
    api_key: str = "",
    db: Session | None = None,
) -> None:
    dur = max(1.0, float(seconds))
    fp = _key_fingerprint(api_key)
    expires_mono = time.monotonic() + dur
    with _COOLDOWN_LOCK:
        _MODEL_COOLDOWNS[(fp, model_name)] = (expires_mono, reason)

    sess_info = (db, False) if db is not None else _get_pg_sync_session()
    if sess_info is None:
        return
    sess, should_close = sess_info
    try:
        from app.db.models import LLMModelCooldown

        now_utc = datetime.now(timezone.utc)
        expires_utc = now_utc + timedelta(seconds=dur)
        existing = sess.get(LLMModelCooldown, (fp, model_name))
        if existing is None:
            sess.add(
                LLMModelCooldown(
                    key_fingerprint=fp,
                    model_name=model_name,
                    expires_at=expires_utc,
                    reason=reason,
                    updated_at=now_utc,
                )
            )
        else:
            existing.expires_at = expires_utc
            existing.reason = reason
            existing.updated_at = now_utc
        sess.commit()
        _set_sync_state("postgres_synced", now_utc)
    except Exception as exc:
        logger.error("cooldown_sync_degraded write failed for %s: %s", model_name, type(exc).__name__)
        _set_sync_state("degraded_local_only")
        if should_close:
            sess.rollback()
    finally:
        if should_close:
            sess.close()


def _load_db_cooldowns(fp: str, db: Session | None = None) -> tuple[bool, dict[str, tuple[datetime, str]]]:
    """Return (sync_ok, rows).

    - sync_ok=True with rows={} means Postgres succeeded and NO models are in cooldown (purge stale local RAM).
    - sync_ok=False means DB is unavailable or failed; callers must NOT treat local state as globally synced.
    """
    sess_info = (db, False) if db is not None else _get_pg_sync_session()
    if sess_info is None:
        _set_sync_state("local_only")
        return False, {}
    sess, should_close = sess_info
    try:
        from app.db.models import LLMModelCooldown

        now_utc = datetime.now(timezone.utc)
        rows = list(
            sess.scalars(
                select(LLMModelCooldown).where(
                    LLMModelCooldown.key_fingerprint == fp,
                    LLMModelCooldown.expires_at > now_utc,
                )
            )
        )
        out: dict[str, tuple[datetime, str]] = {}
        for r in rows:
            exp = r.expires_at.replace(tzinfo=timezone.utc) if r.expires_at.tzinfo is None else r.expires_at.astimezone(timezone.utc)
            out[r.model_name] = (exp, r.reason)
        _set_sync_state("postgres_synced", now_utc)
        return True, out
    except Exception as exc:
        logger.error("cooldown_sync_degraded read failed: %s", type(exc).__name__)
        _set_sync_state("degraded_local_only")
        return False, {}
    finally:
        if should_close:
            sess.close()


def is_model_in_cooldown(model_name: str, api_key: str = "", db: Session | None = None) -> bool:
    fp = _key_fingerprint(api_key)
    sync_ok, db_rows = _load_db_cooldowns(fp, db=db)
    if sync_ok:
        # Authoritative DB response: purge any stale local entry if absent or expired in Postgres
        db_entry = db_rows.get(model_name)
        if db_entry is not None:
            rem = (db_entry[0] - datetime.now(timezone.utc)).total_seconds()
            if rem > 0:
                with _COOLDOWN_LOCK:
                    _MODEL_COOLDOWNS[(fp, model_name)] = (time.monotonic() + rem, db_entry[1])
                return True
        with _COOLDOWN_LOCK:
            _MODEL_COOLDOWNS.pop((fp, model_name), None)
        return False

    # DB unavailable / SQLite unit test mode: fall back conservatively to local RAM only
    key = (fp, model_name)
    now = time.monotonic()
    with _COOLDOWN_LOCK:
        entry = _MODEL_COOLDOWNS.get(key)
        if entry is None:
            return False
        if entry[0] <= now:
            _MODEL_COOLDOWNS.pop(key, None)
            return False
        return True


def clear_model_cooldowns(db: Session | None = None) -> bool:
    """Clear durable Postgres cooldowns and local RAM. Returns False if durable DB clear failed."""
    sess_info = (db, False) if db is not None else _get_pg_sync_session()
    db_ok = True
    if sess_info is not None:
        sess, should_close = sess_info
        try:
            from app.db.models import LLMModelCooldown

            sess.execute(delete(LLMModelCooldown))
            sess.commit()
            _set_sync_state("postgres_synced", datetime.now(timezone.utc))
        except Exception as exc:
            logger.error("cooldown_sync_degraded reset failed: %s", type(exc).__name__)
            _set_sync_state("degraded_local_only")
            db_ok = False
            try:
                sess.rollback()
            except Exception:
                pass
        finally:
            if should_close:
                sess.close()

    if db_ok:
        with _COOLDOWN_LOCK:
            _MODEL_COOLDOWNS.clear()
    return db_ok


def get_model_cooldown_status(models: list[str], api_key: str = "", db: Session | None = None) -> list[dict[str, Any]]:
    fp = _key_fingerprint(api_key)
    sync_ok, db_rows = _load_db_cooldowns(fp, db=db)
    now_utc = datetime.now(timezone.utc)
    now = time.monotonic()
    out: list[dict[str, Any]] = []
    with _COOLDOWN_LOCK:
        if sync_ok:
            # Purge any stale local entries for this key fingerprint that are not active in Postgres
            for k in [k for k in list(_MODEL_COOLDOWNS.keys()) if k[0] == fp and k[1] not in db_rows]:
                _MODEL_COOLDOWNS.pop(k, None)
        for mid in models:
            if mid in db_rows:
                rem = int(round(max(0.0, (db_rows[mid][0] - now_utc).total_seconds())))
                if rem > 0:
                    out.append(
                        {
                            "model": mid,
                            "status": "cooldown",
                            "cooldown_sec_remaining": rem,
                            "reason": db_rows[mid][1],
                        }
                    )
                    continue
            elif sync_ok:
                out.append(
                    {
                        "model": mid,
                        "status": "available",
                        "cooldown_sec_remaining": 0,
                        "reason": None,
                    }
                )
                continue

            entry = _MODEL_COOLDOWNS.get((fp, mid))
            if entry and entry[0] > now:
                out.append(
                    {
                        "model": mid,
                        "status": "cooldown",
                        "cooldown_sec_remaining": int(round(entry[0] - now)),
                        "reason": entry[1],
                    }
                )
            else:
                if entry is not None:
                    _MODEL_COOLDOWNS.pop((fp, mid), None)
                out.append(
                    {
                        "model": mid,
                        "status": "available",
                        "cooldown_sec_remaining": 0,
                        "reason": None,
                    }
                )
    return out


def _is_transient_llm_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    msg = f"{type(exc).__name__} {exc}".lower()
    return any(marker in msg for marker in TRANSIENT_ERROR_MARKERS)


def _classify_quota_or_missing(exc: Exception) -> tuple[bool, float, str]:
    """Return (should_cooldown_and_cascade, cooldown_seconds, reason)."""
    msg = f"{type(exc).__name__} {exc}".lower()
    if any(m in msg for m in ("404", "not_found", "no longer available")):
        return True, 86400.0, "model_unavailable_or_retired"
    if any(m in msg for m in ("per day", "free_tier_requests")):
        return True, 3600.0, "daily_free_tier_quota"
    if any(m in msg for m in ("429", "resource_exhausted", "rate limit")):
        return True, 45.0, "rpm_rate_limit"
    return False, 0.0, ""


def _should_cascade_fallback_model(exc: Exception) -> bool:
    """Detect quota exhaustion, overload, or retired model errors where trying an alternate model helps."""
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
            "503",
            "504",
            "deadline_exceeded",
            "unavailable",
        )
    )


def _is_structured_feature_unsupported(exc: Exception) -> bool:
    """Detect models (such as some Gemma variants) that reject system_instruction or JSON config fields."""
    msg = f"{type(exc).__name__} {exc}".lower()
    if "400" not in msg and "invalid_argument" not in msg:
        return False
    return any(
        m in msg
        for m in (
            "developer instruction",
            "system_instruction",
            "response_mime_type",
            "response_schema",
            "json mode",
            "structured output",
        )
    )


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

    # Recover first embedded JSON object/array when model wraps output in prose
    for start_char, end_char in (("{", "}"), ("[", "]")):
        idx_start = cleaned.find(start_char)
        idx_end = cleaned.rfind(end_char)
        if idx_start != -1 and idx_end > idx_start:
            snippet = cleaned[idx_start : idx_end + 1]
            try:
                val = json.loads(snippet)
                if isinstance(val, (dict, list)):
                    return val
            except json.JSONDecodeError:
                continue
    return None


def _build_prompt_folded_contents(prompt: str, system_instruction: str, response_schema: Any) -> str:
    parts: list[str] = []
    if system_instruction and system_instruction.strip():
        parts.append(f"SYSTEM INSTRUCTIONS:\n{system_instruction.strip()}")
    if response_schema is not None:
        schema_hint = ""
        if isinstance(response_schema, type) and issubclass(response_schema, BaseModel):
            try:
                schema_hint = json.dumps(response_schema.model_json_schema())
            except Exception:
                schema_hint = ""
        elif isinstance(response_schema, dict):
            try:
                schema_hint = json.dumps(response_schema)
            except Exception:
                schema_hint = ""
        rule = "OUTPUT FORMAT: Respond ONLY with valid raw JSON (no markdown fences, no commentary)."
        if schema_hint:
            rule += f"\nSCHEMA:\n{schema_hint}"
        parts.append(rule)
    parts.append(prompt)
    return "\n\n".join(parts)


class GeminiLLMProvider:
    """Configurable Gemini/Gemma reasoning adapter with free-tier rotation, cooldown caching & JSON enforcement."""

    provider_name = "google_gemini"
    is_mock = False

    def __init__(
        self,
        model_name: str | None = None,
        settings: Settings | None = None,
        max_retries: int = 3,
        base_backoff_sec: float = 2.0,
        cost_hooks: Any = None,
    ):
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.gemini_text_model
        self.max_retries = max(1, int(max_retries))
        self.base_backoff_sec = max(0.1, float(base_backoff_sec))
        self.cost_hooks = cost_hooks
        if not self.settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for live GeminiLLMProvider.")
        self.client = build_genai_client(self.settings)

    def _all_configured_models(self) -> list[str]:
        candidates = [self.model_name]
        raw_fallbacks = getattr(self.settings, "gemini_fallback_models", "") or ""
        for item in raw_fallbacks.split(","):
            mid = item.strip()
            if mid and mid not in candidates:
                candidates.append(mid)
        return candidates

    def _candidate_models(self) -> list[str]:
        candidates = self._all_configured_models()
        api_key = getattr(self.settings, "google_api_key", "") or ""
        active = [m for m in candidates if not is_model_in_cooldown(m, api_key)]
        if active:
            return active
        # If every model is in temporary cooldown, avoid retired 404 models and try remaining models anyway
        fp = _key_fingerprint(api_key)
        with _COOLDOWN_LOCK:
            non_retired = [
                m
                for m in candidates
                if (_COOLDOWN_LOCK and _MODEL_COOLDOWNS.get((fp, m), (0.0, ""))[1] != "model_unavailable_or_retired")
            ]
        return non_retired or candidates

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
        api_key = getattr(self.settings, "google_api_key", "") or ""
        response = None
        last_exc: Exception | None = None
        used_model = self.model_name

        for candidate_model in self._candidate_models():
            used_model = candidate_model
            res_id = None
            if self.cost_hooks is not None:
                res_id = self.cost_hooks.preflight(self.provider_name, candidate_model)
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

                    # If candidate (e.g., a Gemma variant) rejects structured config fields, retry plain prompt-folded once
                    if (system_instruction or response_schema is not None) and _is_structured_feature_unsupported(exc):
                        try:
                            folded = _build_prompt_folded_contents(prompt, system_instruction, response_schema)
                            response = self.client.models.generate_content(
                                model=candidate_model,
                                contents=folded,
                                config=types.GenerateContentConfig(temperature=0.3),
                            )
                            break
                        except Exception as plain_exc:
                            last_exc = plain_exc
                            exc = plain_exc

                    cooldown_hit, cooldown_sec, reason = _classify_quota_or_missing(exc)
                    if cooldown_hit:
                        mark_model_cooldown(candidate_model, cooldown_sec, reason=reason, api_key=api_key)
                        logger.warning(
                            "Model '%s' hit %s (%s); cached %ds cooldown and cascading to next free model.",
                            candidate_model,
                            reason,
                            type(exc).__name__,
                            int(cooldown_sec),
                        )
                        break

                    if attempt >= self.max_retries or not _is_transient_llm_error(exc):
                        if _should_cascade_fallback_model(exc):
                            mark_model_cooldown(candidate_model, 30.0, reason="overload_cascade", api_key=api_key)
                            break
                        if self.cost_hooks is not None and res_id is not None:
                            self.cost_hooks.release(res_id, reason=f"{type(exc).__name__}:{str(exc)[:120]}")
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
                usage = getattr(response, "usage_metadata", None)
                in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
                out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
                if self.cost_hooks is not None and res_id is not None:
                    actual_k = round(max(0.01, (in_tokens + out_tokens) / 1000.0), 4) if (in_tokens + out_tokens) > 0 else None
                    self.cost_hooks.settle(
                        res_id,
                        provider=self.provider_name,
                        model=candidate_model,
                        actual_units=actual_k,
                        metadata={"input_tokens": in_tokens, "output_tokens": out_tokens},
                    )
                break
            if self.cost_hooks is not None and res_id is not None:
                self.cost_hooks.release(res_id, reason=f"candidate_failed:{type(last_exc).__name__ if last_exc else 'unknown'}")

        if response is None and last_exc is not None:
            raise last_exc

        self.model_name = used_model
        text = response.text or ""
        parsed: dict[str, Any] | list[Any] | None = None
        if response_schema is not None and text.strip():
            raw_obj = _extract_json_value(text)
            if raw_obj is not None:
                if is_pydantic_schema:
                    try:
                        parsed = response_schema.model_validate(raw_obj).model_dump()
                    except Exception:
                        parsed = raw_obj
                else:
                    parsed = raw_obj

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
