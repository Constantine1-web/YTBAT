"""AI Edit Director Worker: smart clip arrangement, caption contrast/safe-zone placement, audio balance & YouTube policy audit."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
from pathlib import Path
import re
import shutil
import struct
import subprocess
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.cost.engine import CostEngine
from app.db.models import (
    AgentRun,
    AssetRights,
    AuditLog,
    ChannelProfile,
    MediaAsset,
    Production,
    ProductionScene,
    ScriptVersion,
    Storyboard,
)
from app.providers.factory import get_llm_provider
from app.providers.storage_r2 import get_storage_provider
from app.workers.policy_scanner import scan_production_policy_risk
from app.workers.visual_matcher import evaluate_clip_narration_alignment, extract_keyframe_bytes

logger = logging.getLogger("ytbat.ai_edit_director")

DIVERSE_MOTIONS = ("pan_right", "zoom_out", "pan_left", "tilt_up", "zoom_in")
DIVERSE_TRANSITIONS = ("fade", "slide_left", "dissolve", "wipe_left", "slide_right")


class AIEditCritiqueOutput(BaseModel):
    hook_score: int = Field(ge=0, le=100)
    pacing_score: int = Field(ge=0, le=100)
    caption_legibility_score: int = Field(ge=0, le=100)
    audio_balance_score: int = Field(ge=0, le=100)
    policy_safety_score: int = Field(ge=0, le=100)
    director_notes: str
    suggested_hook_callout: str | None = Field(
        default=None,
        description="Optional 2-4 uppercase word hook badge if Scene 1 lacks an on-screen callout",
    )


def _probe_image_dimensions_from_bytes(path: Path) -> tuple[int, int] | None:
    """Fast pure-Python header dimension probe for PNG and JPEG without requiring Pillow."""
    try:
        data = path.read_bytes()
    except Exception:
        return None
    if len(data) >= 24 and data.startswith(b"\x89PNG\r\n\x1a\n"):
        w, h = struct.unpack(">II", data[16:24])
        if w > 0 and h > 0:
            return int(w), int(h)
    # Minimal JPEG SOF marker parser
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        idx = 2
        while idx + 8 < len(data):
            if data[idx] != 0xFF:
                idx += 1
                continue
            marker = data[idx + 1]
            idx += 2
            if marker in {0xD8, 0xD9, 0x01} or (0xD0 <= marker <= 0xD7):
                continue
            if idx + 2 > len(data):
                break
            seg_len = struct.unpack(">H", data[idx : idx + 2])[0]
            if seg_len < 2 or idx + seg_len > len(data):
                break
            if marker in {0xC0, 0xC1, 0xC2, 0xC3} and idx + 7 < len(data):
                h, w = struct.unpack(">HH", data[idx + 3 : idx + 7])
                if w > 0 and h > 0:
                    return int(w), int(h)
            idx += seg_len
    return None


def _measure_bottom_safezone_luminance(ffmpeg_bin: str, media_path: Path, is_video: bool = False) -> float | None:
    """Measure normalized 0.0-1.0 average luminance in the bottom Shorts caption safe-zone via FFmpeg signalstats."""
    if shutil.which(ffmpeg_bin) is None or not media_path.exists():
        return None
    vf = (
        "scale=360:640:force_original_aspect_ratio=increase,crop=360:640,"
        "crop=360:140:0:400,signalstats,metadata=print:file=-"
    )
    cmd = [ffmpeg_bin, "-v", "quiet"]
    if is_video:
        cmd.extend(["-ss", "0.5"])
    cmd.extend(["-i", str(media_path), "-vframes", "1", "-vf", vf, "-f", "null", "-"])
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
        matches = re.findall(r"lavfi\.signalstats\.YAVG=([0-9]+(?:\.[0-9]+)?)", res.stdout + "\n" + res.stderr)
        if matches:
            yavg = float(matches[0])
            return round(max(0.0, min(1.0, yavg / 255.0)), 3)
    except Exception:
        return None
    return None


def _measure_audio_levels(ffmpeg_bin: str, audio_path: Path) -> dict[str, Any]:
    """Run FFmpeg volumedetect on narration or mixed master audio."""
    if shutil.which(ffmpeg_bin) is None or not audio_path.exists():
        return {"probed": False, "mean_volume_db": None, "max_volume_db": None, "clipping_risk": False}
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-i", str(audio_path), "-af", "volumedetect", "-vn", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        mean_m = re.search(r"mean_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB", res.stderr)
        max_m = re.search(r"max_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB", res.stderr)
        mean_db = float(mean_m.group(1)) if mean_m else None
        max_db = float(max_m.group(1)) if max_m else None
        return {
            "probed": mean_db is not None or max_db is not None,
            "mean_volume_db": mean_db,
            "max_volume_db": max_db,
            "clipping_risk": bool(max_db is not None and max_db >= -0.2),
        }
    except Exception:
        return {"probed": False, "mean_volume_db": None, "max_volume_db": None, "clipping_risk": False}


def compute_adaptive_caption_style(
    luminance_samples: list[float],
    has_upper_callouts: bool = False,
    has_wide_captions: bool = False,
) -> dict[str, Any]:
    """Select legible Shorts-safe ASS caption styling avoiding UI overlays and bright-frame washout."""
    avg_lum = round(sum(luminance_samples) / len(luminance_samples), 3) if luminance_samples else 0.42
    bright_backdrop = avg_lum >= 0.54
    font_size = 68 if has_wide_captions else 72
    # Stay strictly in YouTube Shorts safe band (>= 340 above bottom controls, far below y=250 upper callout)
    margin_v = 375 if bright_backdrop else (360 if has_upper_callouts else 385)
    return {
        "avg_bottom_luminance": avg_lum,
        "bright_backdrop_detected": bright_backdrop,
        "font_name": "Liberation Sans",
        "font_size": font_size,
        "margin_v": margin_v,
        "margin_lr": 115,
        "border_style": 3 if bright_backdrop else 1,
        "outline": 12 if bright_backdrop else 6,
        "back_colour_bgr": "&HC40B0A12&" if bright_backdrop else "&H96000000&",
        "placement_note": (
            f"Dark frosted pill enabled (bottom luminance {avg_lum:.2f} >= 0.54); positioned at MarginV={margin_v}px in Shorts safe zone."
            if bright_backdrop
            else f"High-contrast outlined karaoke at MarginV={margin_v}px clear of YouTube bottom controls."
        ),
    }


class AIEditDirectorWorker:
    """Inspects clips, hook timing, caption contrast/placement, audio levels, and YouTube policies before render."""

    worker_name = "ai_edit_director"

    def __init__(self, db: Session, settings: Settings | None = None, use_mock: bool = False):
        self.db = db
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.storage = get_storage_provider(self.settings)

    def optimize_and_audit(
        self,
        production: Production,
        storyboard_id: UUID,
        apply_changes: bool = True,
    ) -> dict[str, Any]:
        """Audit clip arrangement, luminance/caption safety, audio balance & YouTube policy; apply safe upgrades."""
        scenes = list(
            self.db.scalars(
                select(ProductionScene)
                .where(ProductionScene.storyboard_id == storyboard_id)
                .order_by(ProductionScene.scene_number.asc())
            )
        )
        if not scenes:
            raise RuntimeError("No storyboard scenes found for AI Edit Director inspection.")

        script = self.db.scalar(
            select(ScriptVersion)
            .where(
                ScriptVersion.production_id == production.id,
                ScriptVersion.is_active.is_(True),
            )
            .order_by(ScriptVersion.version_number.desc())
        )
        channel = self.db.get(ChannelProfile, production.channel_id)

        changes_applied: list[str] = []
        scene_diagnostics: list[dict[str, Any]] = []
        luminance_samples: list[float] = []
        fallback_count = 0
        duplicate_adjacent_assets = 0
        ai_asset_detected = False
        mismatched_scenes: list[int] = []
        alignment_scores: list[int] = []

        prev_asset_key: str | None = None
        for idx, sc in enumerate(scenes):
            asset = self.db.get(MediaAsset, sc.selected_asset_id) if sc.selected_asset_id else None
            is_fallback = bool(asset and asset.provider == "ffmpeg_editorial")
            if is_fallback:
                fallback_count += 1
            if asset:
                rights = self.db.get(AssetRights, asset.rights_id)
                if rights and rights.source_type == "ai_generated":
                    ai_asset_detected = True

            asset_key = asset.storage_key if asset else None
            if asset_key and asset_key == prev_asset_key:
                duplicate_adjacent_assets += 1
            prev_asset_key = asset_key

            dims: tuple[int, int] | None = None
            lum: float | None = None
            visual_align: dict[str, Any] | None = None
            if asset:
                if asset.width and asset.height:
                    dims = (int(asset.width), int(asset.height))
                try:
                    local_path = Path(self.storage.get_local_path(asset.storage_key))
                    is_vid = asset.asset_type in {"scene_video", "stock_video"}
                    if dims is None and not is_vid:
                        dims = _probe_image_dimensions_from_bytes(local_path)
                    lum = _measure_bottom_safezone_luminance(self.settings.ffmpeg_bin, local_path, is_video=is_vid)
                    if lum is not None:
                        luminance_samples.append(lum)

                    cached_align = (asset.ffprobe_metadata or {}).get("visual_alignment")
                    if isinstance(cached_align, dict) and "match_score" in cached_align:
                        visual_align = cached_align
                    else:
                        probe = extract_keyframe_bytes(
                            media_path=local_path,
                            mime_type=asset.mime_type,
                            ffmpeg_bin=self.settings.ffmpeg_bin,
                        )
                        visual_align = evaluate_clip_narration_alignment(
                            image_bytes=probe[0] if probe else None,
                            mime_type=probe[1] if probe else asset.mime_type,
                            narration_segment=sc.narration_segment,
                            visual_description=sc.visual_description,
                            provider_name=asset.provider or "",
                            settings=self.settings,
                            use_mock=self.use_mock,
                            db=self.db,
                            owner_user_id=production.owner_user_id,
                            production_id=production.id,
                        )
                        asset.ffprobe_metadata = {**(asset.ffprobe_metadata or {}), "visual_alignment": visual_align}
                except Exception:
                    pass

            if visual_align:
                alignment_scores.append(int(visual_align.get("match_score", 75)))
                if not visual_align.get("aligned", True):
                    mismatched_scenes.append(sc.scene_number)

            # 1) Auto-optimize camera direction for wide landscape assets in 9:16 frame
            is_landscape = bool(dims and dims[1] > 0 and (dims[0] / dims[1]) > 1.15)
            if apply_changes and is_landscape and sc.camera_direction in {"static", "zoom_in"} and asset and asset.asset_type == "scene_image":
                new_cam = "pan_right" if idx % 2 == 0 else "pan_left"
                sc.camera_direction = new_cam
                changes_applied.append(
                    f"Scene {sc.scene_number}: wide image ({dims[0]}x{dims[1]}) updated to '{new_cam}' for full-frame 9:16 sweep."
                )

            scene_diagnostics.append(
                {
                    "scene_number": sc.scene_number,
                    "duration_sec": float(sc.duration_sec),
                    "visual_type": sc.visual_type,
                    "camera_direction": sc.camera_direction,
                    "transition": sc.transition,
                    "dimensions": list(dims) if dims else None,
                    "is_landscape": is_landscape,
                    "bottom_luminance": lum,
                    "is_fallback_card": is_fallback,
                    "has_callout": bool((sc.on_screen_text or "").strip()),
                    "visual_alignment": visual_align,
                }
            )

        # 2) Enforce < 3.8s high-retention Scene 1 hook pacing when multi-scene
        if apply_changes and len(scenes) >= 2 and float(scenes[0].duration_sec) > 3.8:
            old_dur = float(scenes[0].duration_sec)
            trim_delta = round(old_dur - 3.5, 2)
            scenes[0].duration_sec = Decimal("3.50")
            scenes[1].duration_sec = Decimal(str(round(min(15.0, float(scenes[1].duration_sec) + trim_delta), 2)))
            changes_applied.append(
                f"Scene 1 hook tightened from {old_dur:.1f}s to 3.5s (shifted +{trim_delta:.1f}s to Scene 2) for stronger 0-3s retention."
            )

        # 3) Eliminate monotonous consecutive camera motions and consecutive transitions
        if apply_changes and len(scenes) >= 2:
            for idx in range(1, len(scenes)):
                if scenes[idx].camera_direction == scenes[idx - 1].camera_direction:
                    alt_cam = DIVERSE_MOTIONS[(idx + 1) % len(DIVERSE_MOTIONS)]
                    if alt_cam == scenes[idx - 1].camera_direction:
                        alt_cam = DIVERSE_MOTIONS[(idx + 2) % len(DIVERSE_MOTIONS)]
                    old_cam = scenes[idx].camera_direction
                    scenes[idx].camera_direction = alt_cam
                    changes_applied.append(
                        f"Scene {scenes[idx].scene_number}: diversified camera '{old_cam}' -> '{alt_cam}' to avoid consecutive motion repeat."
                    )
                if scenes[idx].transition == scenes[idx - 1].transition:
                    alt_tr = DIVERSE_TRANSITIONS[idx % len(DIVERSE_TRANSITIONS)]
                    if alt_tr == scenes[idx - 1].transition:
                        alt_tr = DIVERSE_TRANSITIONS[(idx + 1) % len(DIVERSE_TRANSITIONS)]
                    old_tr = scenes[idx].transition
                    scenes[idx].transition = alt_tr
                    changes_applied.append(
                        f"Scene {scenes[idx].scene_number}: diversified cut transition '{old_tr}' -> '{alt_tr}'."
                    )

        # 4) Adaptive Shorts caption style & safe-zone positioning
        has_upper_callouts = any(bool((s.on_screen_text or "").strip()) for s in scenes)
        avg_word_len = (
            sum(len(w) for w in (script.full_narration or "").split()) / max(1, len((script.full_narration or "").split()))
            if script
            else 5.0
        )
        caption_style = compute_adaptive_caption_style(
            luminance_samples=luminance_samples,
            has_upper_callouts=has_upper_callouts,
            has_wide_captions=avg_word_len > 6.2,
        )

        # 5) Audio level inspection + ensure licensed background music is linked when narration exists
        audio_asset = self.db.scalar(
            select(MediaAsset)
            .where(
                MediaAsset.production_id == production.id,
                MediaAsset.asset_type.in_(["mixed_audio", "narration_audio"]),
            )
            .order_by(MediaAsset.created_at.desc())
        )
        audio_diag: dict[str, Any] = {
            "has_audio": audio_asset is not None,
            "duration_sec": float(audio_asset.duration_sec) if audio_asset and audio_asset.duration_sec else None,
            "has_music": production.music_asset_id is not None,
            "probed": False,
            "mean_volume_db": None,
            "max_volume_db": None,
            "clipping_risk": False,
        }
        if audio_asset is not None:
            try:
                audio_path = Path(self.storage.get_local_path(audio_asset.storage_key))
                audio_diag.update(_measure_audio_levels(self.settings.ffmpeg_bin, audio_path))
            except Exception:
                pass
            if apply_changes and production.music_asset_id is None:
                from app.workers.audio_worker import AudioWorker

                lib_track = AudioWorker(self.db, self.settings, use_mock=self.use_mock).select_licensed_music(
                    production.owner_user_id
                )
                if lib_track is not None:
                    production.music_asset_id = lib_track.id
                    audio_diag["has_music"] = True
                    changes_applied.append("Linked rights-verified background music track from channel library.")

        # 6) Synthetic media disclosure + full YouTube Policy / Content-ID scan
        if apply_changes and ai_asset_detected and not production.contains_synthetic_media:
            production.contains_synthetic_media = True
            changes_applied.append("Enabled YouTube synthetic-media disclosure flag due to AI-generated scene asset.")

        policy_risk = scan_production_policy_risk(self.db, production)
        high_flags = [f for f in policy_risk["content_flags"] + policy_risk["music_flags"] if f.get("severity") == "high"]

        # Deterministic baseline scores
        hook_score = 90 if float(scenes[0].duration_sec) <= 3.8 else 72
        if has_upper_callouts:
            hook_score = min(98, hook_score + 5)
        avg_align = round(sum(alignment_scores) / len(alignment_scores)) if alignment_scores else 82
        pacing_score = max(45, min(95, round((92 - fallback_count * 6 - duplicate_adjacent_assets * 8 - len(mismatched_scenes) * 9 + avg_align) / 2)))
        caption_score = 94 if caption_style["margin_v"] >= 340 else 75
        audio_score = 92 if (audio_diag["has_audio"] and not audio_diag["clipping_risk"]) else 78
        if audio_diag["has_audio"] and not audio_diag["has_music"]:
            audio_score = min(audio_score, 82)
        policy_score = max(35, 98 - len(high_flags) * 30 - len(policy_risk["content_flags"] + policy_risk["music_flags"]) * 6)

        from app.cost.hooks import ProviderCostHooks

        llm_hooks = ProviderCostHooks(
            db=self.db,
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            operation_type="text_generation",
            expected_units=0.8,
            scope="ai_edit_director",
            is_mock=self.use_mock,
            record_ledger=True,
        )
        llm = get_llm_provider(use_mock=self.use_mock, cost_hooks=llm_hooks)
        if llm.is_mock:
            CostEngine(self.db).check_preflight_budget(
                owner_user_id=production.owner_user_id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                expected_units=0.8,
                production_id=production.id,
                is_mock=True,
            )

        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="AI_EDIT_OPTIMIZATION",
            provider=llm.provider_name,
            model=llm.model_name,
            status="running",
            input_summary={"scene_count": len(scenes), "fallback_count": fallback_count},
        )
        self.db.add(run)
        self.db.commit()

        director_notes = (
            f"Optimized {len(scenes)} scene(s) with Shorts safe-zone captions (MarginV={caption_style['margin_v']}px), "
            f"diversified camera motion/xfade transitions, and YouTube policy pre-check."
        )
        model_used = llm.model_name
        provider_used = llm.provider_name
        try:
            prompt = (
                f"TASK: ai_edit_director_critique\n"
                f"Channel Niche: {channel.niche if channel else 'YouTube Shorts'}\n"
                f"Title: {production.proposed_youtube_title or production.title}\n"
                f"Hook Narration: {script.hook if script else scenes[0].narration_segment}\n"
                f"Scenes Summary: {json.dumps(scene_diagnostics)}\n"
                f"Caption Placement Analysis: {json.dumps(caption_style)}\n"
                f"Audio Diagnostics: {json.dumps(audio_diag)}\n"
                f"YouTube Policy Pre-Scan: {json.dumps(policy_risk)}\n"
                f"Automated Edit Optimizations Applied: {json.dumps(changes_applied)}\n\n"
                f"Evaluate hook strength, pacing, caption contrast & safe-zone legibility, audio mix, and YouTube policy safety.\n"
                f"If Scene 1 has has_callout=false, propose a 2-4 uppercase word suggested_hook_callout.\n"
            )
            res = llm.generate(
                prompt=prompt,
                system_instruction="You are a senior YouTube Shorts supervising editor & policy reviewer. Output strict JSON.",
                response_schema=AIEditCritiqueOutput,
            )
            model_used = res.model or llm.model_name
            provider_used = res.provider or llm.provider_name
            if isinstance(res.parsed_json, dict):
                hook_score = int(round((hook_score + float(res.parsed_json.get("hook_score", hook_score))) / 2.0))
                pacing_score = int(round((pacing_score + float(res.parsed_json.get("pacing_score", pacing_score))) / 2.0))
                caption_score = int(
                    round((caption_score + float(res.parsed_json.get("caption_legibility_score", caption_score))) / 2.0)
                )
                audio_score = int(round((audio_score + float(res.parsed_json.get("audio_balance_score", audio_score))) / 2.0))
                policy_score = int(min(policy_score, float(res.parsed_json.get("policy_safety_score", policy_score))))
                if res.parsed_json.get("director_notes"):
                    director_notes = str(res.parsed_json["director_notes"]).strip()
                suggested_callout = str(res.parsed_json.get("suggested_hook_callout") or "").strip()
                if apply_changes and suggested_callout and not (scenes[0].on_screen_text or "").strip():
                    scenes[0].on_screen_text = suggested_callout[:36].upper()
                    changes_applied.append(f"Added Scene 1 opening hook badge '{scenes[0].on_screen_text}'.")
        except Exception as llm_exc:
            logger.warning("AI Edit Director LLM critique fell back to deterministic metrics (%s).", llm_exc)

        overall_score = round(
            hook_score * 0.24 + pacing_score * 0.22 + caption_score * 0.20 + audio_score * 0.16 + policy_score * 0.18
        )
        report = {
            "overall_score": overall_score,
            "scores": {
                "hook": hook_score,
                "pacing": pacing_score,
                "captions": caption_score,
                "audio": audio_score,
                "policy_safety": policy_score,
            },
            "youtube_policy_clear": len(high_flags) == 0,
            "policy_risk": policy_risk,
            "caption_style": caption_style,
            "audio_diagnostics": audio_diag,
            "fallback_scenes_count": fallback_count,
            "duplicate_adjacent_assets": duplicate_adjacent_assets,
            "visual_narration_mismatches": mismatched_scenes,
            "avg_visual_alignment_score": avg_align,
            "changes_applied": changes_applied,
            "director_notes": director_notes,
            "scene_diagnostics": scene_diagnostics,
            "audited_at": datetime.now(timezone.utc).isoformat(),
            "model_used": model_used,
        }

        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        run.provider = provider_used
        run.model = model_used
        run.output_summary = report
        self.db.add(
            AuditLog(
                owner_user_id=production.owner_user_id,
                actor="ai_worker",
                action="ai_edit_director_optimized",
                resource_type="production",
                resource_id=str(production.id),
                details={
                    "overall_score": overall_score,
                    "youtube_policy_clear": report["youtube_policy_clear"],
                    "changes_count": len(changes_applied),
                    "margin_v": caption_style["margin_v"],
                    "border_style": caption_style["border_style"],
                },
            )
        )
        self.db.commit()
        return report
