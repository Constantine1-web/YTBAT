"""Quality Assurance Worker: technical FFprobe/FFmpeg checks, editorial checks, originality & compliance."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.formats import resolve_production_format
from app.db.models import (
    AgentRun,
    ApprovalEvent,
    AssetRights,
    FactualClaim,
    MediaAsset,
    Production,
    ProductionScene,
    QualityReport,
    ResearchSource,
    ScriptVersion,
    Storyboard,
)
from app.providers.storage_r2 import get_storage_provider


class QualityAssuranceWorker:
    """Inspects rendered outputs and produces a structured advisory QA report."""

    worker_name = "qa_worker"

    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()
        self.storage = get_storage_provider(self.settings)

    def _check_black_frames_and_clipping(self, video_path: Path) -> tuple[bool, bool]:
        """Run FFmpeg blackdetect and volumedetect filters when FFmpeg is present."""
        if shutil.which(self.settings.ffmpeg_bin) is None or not video_path.exists():
            return False, False
        black_res = subprocess.run(
            [
                self.settings.ffmpeg_bin,
                "-i",
                str(video_path),
                "-vf",
                "blackdetect=d=1.5:pix_th=0.10",
                "-an",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
        )
        has_unexpected_black = "black_start:" in black_res.stderr

        vol_res = subprocess.run(
            [
                self.settings.ffmpeg_bin,
                "-i",
                str(video_path),
                "-af",
                "volumedetect",
                "-vn",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
        )
        has_clipping = "max_volume: 0.0 dB" in vol_res.stderr
        return has_unexpected_black, has_clipping

    def inspect(self, production: Production) -> QualityReport:
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="QUALITY_ASSURANCE",
            status="running",
        )
        self.db.add(run)
        self.db.commit()

        issues: list[str] = []
        warnings: list[str] = []

        try:
            final_asset = (
                self.db.get(MediaAsset, production.final_video_asset_id)
                if production.final_video_asset_id
                else None
            )
            latest_sb = self.db.scalar(
                select(Storyboard)
                .where(Storyboard.production_id == production.id)
                .order_by(Storyboard.version_number.desc())
            )
            scenes = (
                list(
                    self.db.scalars(
                        select(ProductionScene)
                        .where(ProductionScene.storyboard_id == latest_sb.id)
                        .order_by(ProductionScene.scene_number.asc())
                    )
                )
                if latest_sb is not None
                else list(
                    self.db.scalars(
                        select(ProductionScene)
                        .where(ProductionScene.production_id == production.id)
                        .order_by(ProductionScene.scene_number.asc())
                    )
                )
            )
            sources = list(
                self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
            )
            claims = list(
                self.db.scalars(select(FactualClaim).where(FactualClaim.production_id == production.id))
            )
            script = self.db.scalar(
                select(ScriptVersion).where(
                    ScriptVersion.production_id == production.id,
                    ScriptVersion.is_active.is_(True),
                )
            )
            assets = list(
                self.db.scalars(select(MediaAsset).where(MediaAsset.production_id == production.id))
            )
            if production.music_asset_id:
                linked_music = self.db.get(MediaAsset, production.music_asset_id)
                if linked_music is not None and all(a.id != linked_music.id for a in assets):
                    assets.append(linked_music)

            # 1. Technical checks
            dims_ok = False
            duration_ok = False
            streams_ok = False
            black_frames = False
            audio_clipping = False
            all_scenes_ready = bool(scenes) and all(s.status == "ready" for s in scenes)
            captions_ok = production.captions_asset_id is not None

            fmt = resolve_production_format(production)
            if final_asset is None:
                issues.append("Final rendered video asset is missing.")
            else:
                dims_ok = final_asset.width == fmt.width and final_asset.height == fmt.height
                if not dims_ok:
                    issues.append(
                        f"Expected {fmt.width}x{fmt.height} ({fmt.aspect_ratio}) dimensions, got {final_asset.width}x{final_asset.height}."
                    )
                dur = float(final_asset.duration_sec or 0)
                max_allowed_dur = float(fmt.max_duration_sec + (0.0 if fmt.format_id == "shorts_9x16" else 30.0))
                duration_ok = 3.0 <= dur <= max_allowed_dur
                if not duration_ok:
                    issues.append(f"Duration {dur:.2f}s outside valid {fmt.label} range (<={int(max_allowed_dur)}s).")
                streams_ok = (final_asset.codec_video in {"h264", "libx264"}) and (final_asset.codec_audio == "aac")
                if not streams_ok:
                    issues.append(f"Unexpected codecs video={final_asset.codec_video}, audio={final_asset.codec_audio}.")
                if final_asset.storage_backend == "local":
                    black_frames, audio_clipping = self._check_black_frames_and_clipping(
                        Path(self.storage.get_local_path(final_asset.storage_key))
                    )
                if black_frames:
                    warnings.append("Detected sustained dark/black frames (>1.5s).")
                if audio_clipping:
                    warnings.append("Audio peak reaches 0.0 dB; check loudness limiter.")

            if not all_scenes_ready:
                issues.append("One or more storyboard scenes are not in 'ready' state.")
            if not captions_ok:
                warnings.append("Synchronized captions asset is missing.")

            # Visual source transparency audit (AI vs stock vs degraded FFmpeg editorial cards)
            asset_by_id = {a.id: a for a in assets}
            visual_breakdown = {
                "ai_generated": 0,
                "stock_video": 0,
                "stock_photo": 0,
                "degraded_fallback_card": 0,
                "missing": 0,
            }
            for sc in scenes:
                sc_asset = asset_by_id.get(sc.selected_asset_id) if sc.selected_asset_id else None
                if sc_asset is None:
                    visual_breakdown["missing"] += 1
                    continue
                sc_rights = self.db.get(AssetRights, sc_asset.rights_id)
                if sc_asset.provider == "ffmpeg_editorial":
                    visual_breakdown["degraded_fallback_card"] += 1
                elif sc_asset.asset_type == "stock_video":
                    visual_breakdown["stock_video"] += 1
                elif (sc_rights and sc_rights.source_type == "ai_generated") or (
                    sc_asset.provider in {"google_veo", "google_omni", "google_gemini"}
                ):
                    visual_breakdown["ai_generated"] += 1
                else:
                    visual_breakdown["stock_photo"] += 1

            fallback_count = visual_breakdown["degraded_fallback_card"]
            fallback_ratio = round(fallback_count / len(scenes), 3) if scenes else 0.0
            if fallback_count > 0:
                pct = int(round(fallback_ratio * 100))
                warnings.append(
                    f"Degraded fallback visuals: {fallback_count}/{len(scenes)} scenes ({pct}%) used static FFmpeg "
                    f"editorial cards instead of stock or AI visuals. Inspect and replace in Production Studio before uploading."
                )
            if production.music_asset_id is None:
                warnings.append("No licensed background music track was mixed into this production (narration-only audio).")

            technical_checks = {
                "output_format": fmt.format_id,
                "format_profile_version": fmt.profile_version,
                "target_dimensions": f"{fmt.width}x{fmt.height}",
                "dimensions_1080x1920": dims_ok if fmt.format_id == "shorts_9x16" else None,
                "dimensions_match_format": dims_ok,
                "duration_valid": duration_ok,
                "h264_aac_streams": streams_ok,
                "all_scenes_present": all_scenes_ready,
                "captions_present": captions_ok,
                "unexpected_black_frames": black_frames,
                "severe_audio_clipping": audio_clipping,
                "visual_breakdown": visual_breakdown,
                "fallback_ratio": fallback_ratio,
            }

            # 2. Editorial checks (real URL integrity + claim-to-source verification)
            has_sources = len(sources) > 0
            verified_claims = [c for c in claims if c.verification_status == "verified"]
            has_script = script is not None and len(script.full_narration.strip()) > 0
            invalid_urls: list[str] = []
            for src in sources:
                parsed_url = urlparse((src.url or "").strip())
                if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc or not (src.title or "").strip():
                    invalid_urls.append(src.url or "(empty)")
            fabricated_detected = len(invalid_urls) > 0
            if fabricated_detected:
                issues.append(f"Invalid or malformed research source URLs detected: {invalid_urls}")
            if not has_sources:
                issues.append("No research sources recorded for production.")
            if not verified_claims:
                warnings.append("No verified factual claims recorded; verify accuracy manually.")
            if not has_script:
                issues.append("Active narration script is missing.")

            editorial_checks = {
                "sources_recorded": len(sources),
                "verified_claims": len(verified_claims),
                "script_present": has_script,
                "fabricated_sources_detected": fabricated_detected,
                "invalid_source_urls": invalid_urls,
            }

            # 3. Originality checks
            orig_score = float(production.originality_score or 0.0)
            orig_ok = orig_score >= 80.0 and production.editorial_verdict == "approved"
            if not orig_ok:
                warnings.append(f"Originality score is {orig_score:.1f}/100 (verdict: {production.editorial_verdict}).")

            originality_checks = {
                "score": orig_score,
                "verdict": production.editorial_verdict,
                "passed_internal_threshold": orig_ok,
            }

            # 4. Compliance & Rights checks
            unlicensed = []
            has_ai_visuals = visual_breakdown["ai_generated"] > 0
            has_ai_voice = False
            for a in assets:
                rights = self.db.get(AssetRights, a.rights_id)
                if rights is None or not rights.commercial_use_allowed:
                    unlicensed.append(str(a.id))
                if rights and rights.source_type == "ai_generated" and a.asset_type == "narration_audio":
                    has_ai_voice = True

            if unlicensed:
                issues.append(f"Assets missing commercial-use rights: {unlicensed}")

            from app.workers.policy_scanner import scan_production_policy_risk

            policy_risk = scan_production_policy_risk(self.db, production)
            for flag in policy_risk["content_flags"] + policy_risk["music_flags"]:
                if flag["severity"] == "high":
                    issues.append(flag["message"])
                else:
                    warnings.append(flag["message"])

            stage_one_approval = self.db.scalar(
                select(ApprovalEvent.id).where(
                    ApprovalEvent.production_id == production.id,
                    ApprovalEvent.stage == "production",
                )
            )
            compliance_checks = {
                "all_asset_rights_verified": len(unlicensed) == 0,
                "synthetic_media_flag": production.contains_synthetic_media,
                "has_ai_visuals": has_ai_visuals,
                "has_ai_voice": has_ai_voice,
                "made_for_kids_reviewed": stage_one_approval is not None,
                "sponsorship_disclosure": production.sponsorship_disclosure,
                "policy_risk": policy_risk,
            }

            overall_passed = len(issues) == 0
            report = QualityReport(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                overall_passed=overall_passed,
                technical_checks=technical_checks,
                editorial_checks=editorial_checks,
                originality_checks=originality_checks,
                compliance_checks=compliance_checks,
                synthetic_media_recommended=has_ai_visuals or has_ai_voice,
                issues=issues,
                warnings=warnings,
            )
            self.db.add(report)
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"overall_passed": overall_passed, "issues": issues, "warnings": warnings}
            self.db.commit()
            self.db.refresh(report)
            return report
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
