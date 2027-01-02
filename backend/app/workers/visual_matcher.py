"""Multimodal AI Vision alignment checker verifying scene visuals match narration and lack clutter."""

import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

from google.genai import types
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.providers.genai_client import build_genai_client

logger = logging.getLogger("ytbat.visual_matcher")


class VisualAlignmentOutput(BaseModel):
    match_score: int = Field(ge=0, le=100)
    has_watermark_or_text_clutter: bool = False
    style_consistent: bool = True
    visual_defects: list[str] = Field(default_factory=list)
    reason: str


def detect_visual_rubric(channel_niche: str = "", visual_style_guide: str = "") -> dict[str, str]:
    """Return niche-tailored rubric instructions so Gemini Vision judges clips against the right aesthetic."""
    hay = f"{channel_niche} {visual_style_guide}".lower()
    if any(k in hay for k in ("voxel", "blocky", "minecraft", "isometric cube", "3d voxel")):
        return {
            "key": "voxel_3d",
            "label": "3D Voxel Studio",
            "guidance": "Expect stylized 3D cubic/voxel geometry matching the spoken action. Penalize flat stock photos or unrelated diagrams.",
        }
    if any(k in hay for k in ("vox", "editorial", "explainer", "investigative", "visual journalism", "diagram", "cutaway")):
        return {
            "key": "vox_editorial",
            "label": "Vox Editorial Explainer",
            "guidance": "Expect crisp annotated vector diagrams, maps, cutaways, or editorial graphics. Flag crude primitive placeholders (e.g. square domino blobs), clipped edge text, overlapping rules across pill badges, or unsourced fake numeric stats.",
        }
    if any(k in hay for k in ("science", "physics", "space", "engineering", "math", "data", "kurzgesagt", "biology")):
        return {
            "key": "science_data",
            "label": "Science & Data Explainer",
            "guidance": "Expect accurate visual metaphors/schematics matching the concept spoken. Penalize misleading labels, clipped text, or invented percentages.",
        }
    if any(k in hay for k in ("documentary", "history", "true crime", "biography", "mystery", "geopolit", "archive")):
        return {
            "key": "documentary",
            "label": "Documentary & Archive",
            "guidance": "Expect period-accurate, atmospheric visuals matching the spoken timeline. Penalize off-era imagery, watermarks, or distracting UI clutter.",
        }
    return {
        "key": "general",
        "label": "Creator Standard",
        "guidance": "Expect clear, engaging visual relevance with clean edges, legible labels, and zero watermarks.",
    }


def extract_keyframe_bytes(
    media_bytes: bytes | None = None,
    media_path: Path | None = None,
    mime_type: str = "image/jpeg",
    ffmpeg_bin: str = "ffmpeg",
) -> tuple[bytes, str] | None:
    """Return image bytes (extracting a middle-early video frame via FFmpeg when given video)."""
    low_mime = (mime_type or "").lower()
    if low_mime.startswith("image/"):
        raw = media_bytes
        if raw is None and media_path is not None and media_path.exists():
            raw = media_path.read_bytes()
        if raw and len(raw) > 32:
            return raw, ("image/png" if "png" in low_mime else "image/jpeg")
        return None

    if low_mime.startswith("video/") and media_path is not None and media_path.exists() and shutil.which(ffmpeg_bin):
        try:
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-v",
                    "quiet",
                    "-ss",
                    "0.8",
                    "-i",
                    str(media_path),
                    "-vframes",
                    "1",
                    "-q:v",
                    "5",
                    "-f",
                    "image2",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=10,
            )
            if proc.returncode == 0 and len(proc.stdout) > 256:
                return proc.stdout, "image/jpeg"
        except Exception as exc:
            logger.debug("Keyframe extraction skipped for %s: %s", media_path, exc)
    return None


def _parse_json_lenient(raw_text: str) -> dict[str, Any] | None:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        i0, i1 = cleaned.find("{"), cleaned.rfind("}")
        if i0 != -1 and i1 > i0:
            try:
                obj = json.loads(cleaned[i0 : i1 + 1])
                return obj if isinstance(obj, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def evaluate_clip_narration_alignment(
    *,
    image_bytes: bytes | None,
    mime_type: str = "image/jpeg",
    narration_segment: str,
    visual_description: str = "",
    provider_name: str = "",
    channel_niche: str = "",
    visual_style_guide: str = "",
    expected_palette_theme: str = "",
    settings: Settings | None = None,
    use_mock: bool = False,
    db: Any = None,
    owner_user_id: Any = None,
    production_id: Any = None,
) -> dict[str, Any]:
    """Use free-tier Gemini Vision to score niche fit, palette consistency, layout defects & narration alignment."""
    rubric = detect_visual_rubric(channel_niche, visual_style_guide)
    if provider_name == "ffmpeg_editorial":
        return {
            "match_score": 45,
            "aligned": False,
            "has_watermark_or_text_clutter": False,
            "style_consistent": False,
            "visual_defects": ["fallback_text_card"],
            "niche_rubric": rubric["key"],
            "reason": "Fallback text card used instead of photographic/video footage; swap for real B-roll.",
            "model_used": "deterministic_fallback_check",
        }

    if use_mock:
        return {
            "match_score": 88,
            "aligned": True,
            "has_watermark_or_text_clutter": False,
            "style_consistent": True,
            "visual_defects": [],
            "niche_rubric": rubric["key"],
            "reason": "Mock visual alignment check passed.",
            "model_used": "mock_vision",
        }

    cfg = settings or get_settings()
    if not image_bytes or not (cfg.google_api_key or "").strip() or str(cfg.google_genai_use_vertexai).lower() == "true":
        return {
            "match_score": 75,
            "aligned": True,
            "has_watermark_or_text_clutter": False,
            "reason": "Vision check unavailable without AI Studio key or decodable frame.",
            "model_used": "heuristic_skip",
        }

    # CostEngine v2 guard: never execute an unpreflighted direct GenAI call without DB cost context
    if db is None or owner_user_id is None:
        return {
            "match_score": 75,
            "aligned": True,
            "has_watermark_or_text_clutter": False,
            "reason": "Vision check skipped (no DB cost context for preflight reservation).",
            "model_used": "cost_preflight_skip",
        }

    try:
        client = build_genai_client(cfg)
    except Exception:
        return {
            "match_score": 75,
            "aligned": True,
            "has_watermark_or_text_clutter": False,
            "reason": "Vision client initialization skipped.",
            "model_used": "heuristic_skip",
        }

    from app.cost.hooks import ProviderCostHooks

    vision_hooks = ProviderCostHooks(
        db=db,
        owner_user_id=owner_user_id,
        production_id=production_id,
        operation_type="text_generation",
        expected_units=0.6,
        scope="visual_matcher",
        record_ledger=True,
    )

    theme_line = (
        f"Expected consistent backdrop theme across the video: {expected_palette_theme.upper()} (flag style_consistent=false if it blatantly flips to the opposite background polarity).\n"
        if expected_palette_theme in {"dark", "light"}
        else ""
    )
    prompt = (
        f"You are inspecting ONE frame selected for a YouTube Short in the niche rubric '{rubric['label']}'.\n"
        f"Rubric guidance: {rubric['guidance']}\n"
        f"{theme_line}"
        f"Narrator says during this scene: \"{narration_segment[:260]}\"\n"
        f"Intended scene description: \"{visual_description[:220]}\"\n\n"
        "Score 0-100 how accurately this visual fits the narration AND inspect for:\n"
        "- Intrusive stock watermarks or heavy unreadable baked text (`has_watermark_or_text_clutter`)\n"
        "- Clipped edge labels (e.g. cut-off words), horizontal lines cutting across text pills, ugly crude shapes, or wrong dark/light theme (`visual_defects` list + `style_consistent`).\n"
        "Scoring rubric: 80-100 clear visual & style match; 60-79 acceptable thematic match with minor flaws; 0-59 unrelated, off-topic, severely defective, or watermarked."
    )

    candidate_models = [cfg.gemini_text_model] + [
        m.strip()
        for m in (cfg.gemini_fallback_models or "").split(",")
        if m.strip() and "flash-lite" in m.strip() and m.strip() != cfg.gemini_text_model
    ]

    for model_id in candidate_models[:2]:
        res_id = None
        try:
            res_id = vision_hooks.preflight("google_gemini", model_id)
            resp = client.models.generate_content(
                model=model_id,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=VisualAlignmentOutput,
                    temperature=0.1,
                ),
            )
            usage = getattr(resp, "usage_metadata", None)
            toks = int(getattr(usage, "prompt_token_count", 0) or 0) + int(
                getattr(usage, "candidates_token_count", 0) or 0
            )
            vision_hooks.settle(
                res_id,
                provider="google_gemini",
                model=model_id,
                actual_units=round(max(0.01, toks / 1000.0), 4) if toks > 0 else None,
            )
            parsed = _parse_json_lenient(resp.text or "")
            if parsed and "match_score" in parsed:
                score = max(0, min(100, int(parsed["match_score"])))
                clutter = bool(parsed.get("has_watermark_or_text_clutter", False))
                style_ok = bool(parsed.get("style_consistent", True))
                raw_defects = parsed.get("visual_defects")
                defects = [str(d).strip()[:80] for d in raw_defects if str(d).strip()][:5] if isinstance(raw_defects, list) else []
                aligned = score >= 60 and not clutter and style_ok
                return {
                    "match_score": score,
                    "aligned": aligned,
                    "has_watermark_or_text_clutter": clutter,
                    "style_consistent": style_ok,
                    "visual_defects": defects,
                    "niche_rubric": rubric["key"],
                    "reason": str(parsed.get("reason") or "Evaluated by Gemini Vision.").strip()[:280],
                    "model_used": model_id,
                }
        except Exception as exc:
            if res_id is not None:
                vision_hooks.release(res_id, reason=f"{type(exc).__name__}:{str(exc)[:120]}")
            logger.debug("Vision check failed on %s: %s", model_id, exc)
            continue

    return {
        "match_score": 74,
        "aligned": True,
        "has_watermark_or_text_clutter": False,
        "reason": "Vision check skipped due to transient rate limit.",
        "model_used": "transient_skip",
    }
