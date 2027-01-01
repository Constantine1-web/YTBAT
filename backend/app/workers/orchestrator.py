"""Central Production Orchestrator executing deterministic state transitions and bounded workers."""

from datetime import datetime, timezone
import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger("ytbat.orchestrator")

from app.core.notifications import send_alert_webhook
from app.core.state_machine import PIPELINE_STATES, ProductionState, validate_transition
from app.db.models import (
    AuditLog,
    ChannelProfile,
    MediaAsset,
    Production,
    ProductionJob,
    ProductionScene,
    ScriptVersion,
    Storyboard,
)
from app.workers.audio_worker import AudioWorker
from app.workers.caption_worker import CaptionWorker
from app.workers.editing_worker import EditingWorker
from app.workers.editorial_worker import EditorialIntelligenceWorker
from app.workers.qa_worker import QualityAssuranceWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.visual_director import VisualDirectorWorker


class ProductionOrchestrator:
    """Runs bounded workers step-by-step and preserves completed assets across failures."""

    def __init__(self, db: Session):
        self.db = db

    def transition_state(self, production: Production, target: ProductionState, reason: str | None = None) -> None:
        validate_transition(production.state, target)
        production.previous_state = production.state
        production.state = target.value
        production.paused_reason = reason
        self.db.add(
            AuditLog(
                owner_user_id=production.owner_user_id,
                actor="orchestrator",
                action="state_transition",
                resource_type="production",
                resource_id=str(production.id),
                details={"from": production.previous_state, "to": target.value, "reason": reason},
            )
        )
        self.db.commit()

    def execute_job(self, job_id: UUID) -> None:
        job = self.db.get(ProductionJob, job_id)
        if job is None or job.production_id is None:
            return
        production = self.db.get(Production, job.production_id)
        if production is None:
            return

        use_mock = bool((job.payload or {}).get("use_mock", False))
        channel = self.db.get(ChannelProfile, production.channel_id)
        if channel is None:
            raise RuntimeError("Channel profile not found for production.")

        # Recover cleanly when PostgreSQL queue auto-retries a job after a transient failure
        if (
            production.state == ProductionState.FAILED.value
            and production.previous_state
            and production.previous_state in {s.value for s in PIPELINE_STATES}
            and job.job_type in {"run_pipeline", "resume_after_storyboard", "rebuild_edit"}
        ):
            self.transition_state(production, ProductionState(production.previous_state))
            production.last_error = None
            self.db.commit()

        try:
            if job.job_type == "run_pipeline":
                self._run_to_storyboard_or_final(
                    production, channel, use_mock=use_mock, job_payload=job.payload
                )
            elif job.job_type == "resume_after_storyboard":
                self._run_media_to_qa(production, channel, use_mock=use_mock)
            elif job.job_type == "regenerate_scene":
                scene_id = UUID(str(job.payload["scene_id"]))
                self._regenerate_single_scene(production, scene_id, use_mock=use_mock)
            elif job.job_type == "rebuild_edit":
                self._rebuild_audio_and_edit(production, channel, use_mock=use_mock)
            elif job.job_type == "rebuild_captions":
                self._rebuild_captions_fast(production, channel, use_mock=use_mock)
            elif job.job_type == "poll_youtube_processing":
                from app.youtube.client import YouTubeService

                YouTubeService(self.db, use_mock=use_mock).poll_processing_status(production.id)
        except Exception as exc:
            if production.state not in {ProductionState.BUDGET_EXCEEDED.value, ProductionState.CANCELLED.value}:
                if production.state != ProductionState.FAILED.value:
                    production.previous_state = production.state
                production.state = ProductionState.FAILED.value
                production.last_error = str(exc)[:2000]
                self.db.commit()
            if job.attempt_count >= job.max_attempts:
                send_alert_webhook(
                    "job_failed",
                    f"Job Failed: {production.title}",
                    f"Job '{job.job_type}' failed terminally: {str(exc)[:300]}",
                    details={"production_id": str(production.id), "job_type": job.job_type},
                )
            raise

    def _run_to_storyboard_or_final(
        self,
        production: Production,
        channel: ChannelProfile,
        use_mock: bool = False,
        job_payload: dict | None = None,
    ) -> None:
        payload = job_payload or {}
        autopilot = bool(payload.get("autopilot", False))
        # Backward-compatible: if pause_at_script is omitted, preserve legacy autopilot script pause
        pause_at_script = bool(payload["pause_at_script"]) if "pause_at_script" in payload else autopilot
        skip_storyboard_pause = bool(payload.get("skip_storyboard_pause", False))
        discover_topic_in_worker = bool(payload.get("discover_topic_in_worker", False))
        editorial_guidance = ""

        if production.state == ProductionState.IDEA_CREATED.value and discover_topic_in_worker:
            from app.workers.content_director import ContentDirectorWorker

            suggestions = ContentDirectorWorker(self.db, use_mock=use_mock).suggest_topics(
                owner_user_id=production.owner_user_id,
                channel=channel,
                seed_theme="",
                count=1,
            )
            if suggestions:
                chosen = suggestions[0]
                chosen.status = "in_production"
                production.idea_id = chosen.id
                production.title = chosen.title
                production.working_topic = chosen.topic
                self.db.commit()

        if production.state == ProductionState.IDEA_CREATED.value:
            self.transition_state(production, ProductionState.RESEARCHING)

        if production.state == ProductionState.RESEARCHING.value:
            ResearchWorker(self.db, use_mock=use_mock).run(production)
            self.transition_state(production, ProductionState.EDITORIAL_EVALUATION)

        if production.state == ProductionState.EDITORIAL_EVALUATION.value:
            assessment = EditorialIntelligenceWorker(self.db, use_mock=use_mock).evaluate(production, channel)
            if assessment.verdict != "approved":
                can_auto_sharpen = (
                    autopilot
                    and assessment.verdict == "requires_improvement"
                    and "overlap" not in assessment.rationale.lower()
                )
                if not can_auto_sharpen:
                    self.transition_state(
                        production,
                        ProductionState.AWAITING_OWNER_ACTION,
                        reason=f"Editorial originality score {assessment.total_score}/100 ({assessment.verdict}). Review required.",
                    )
                    return
                editorial_guidance = f"Sharpen investigative commentary to address editorial note: {assessment.rationale}"
            self.transition_state(production, ProductionState.SCRIPT_DEVELOPMENT)

        if production.state == ProductionState.SCRIPT_DEVELOPMENT.value:
            revision_notes = str(payload.get("revision_notes") or editorial_guidance or "").strip()
            ScriptwriterWorker(self.db, use_mock=use_mock).generate_script(
                production, channel, revision_notes=revision_notes
            )
            if pause_at_script:
                self.transition_state(
                    production,
                    ProductionState.AWAITING_OWNER_ACTION,
                    reason="SCRIPT_APPROVAL: AI topic & script ready — review script and approve to auto-produce Short.",
                )
                return
            self.transition_state(production, ProductionState.STORYBOARD_GENERATION)

        if production.state == ProductionState.STORYBOARD_GENERATION.value:
            script = self.db.scalar(
                select(ScriptVersion).where(
                    ScriptVersion.production_id == production.id,
                    ScriptVersion.is_active.is_(True),
                )
            )
            if script is None:
                raise RuntimeError("Active script missing after script development.")
            VisualDirectorWorker(self.db, use_mock=use_mock).create_storyboard(production, channel, script)

            if channel.require_storyboard_approval and not skip_storyboard_pause:
                self.transition_state(
                    production,
                    ProductionState.AWAITING_OWNER_ACTION,
                    reason="Storyboard ready for owner inspection prior to media generation.",
                )
                return
            self.transition_state(production, ProductionState.MEDIA_GENERATION)

        if production.state in {
            ProductionState.MEDIA_GENERATION.value,
            ProductionState.AUDIO_PRODUCTION.value,
            ProductionState.VIDEO_EDITING.value,
            ProductionState.QUALITY_ASSURANCE.value,
        }:
            self._run_media_to_qa(production, channel, use_mock=use_mock)

    def _run_media_to_qa(self, production: Production, channel: ChannelProfile, use_mock: bool = False) -> None:
        from app.workers.video_worker import VideoGenerationWorker

        storyboard = self.db.scalar(
            select(Storyboard)
            .where(Storyboard.production_id == production.id)
            .order_by(Storyboard.version_number.desc())
        )
        if storyboard is None:
            raise RuntimeError("Storyboard not found.")

        if production.state in {ProductionState.STORYBOARD_GENERATION.value, ProductionState.AWAITING_OWNER_ACTION.value}:
            self.transition_state(production, ProductionState.MEDIA_GENERATION)
        if production.state == ProductionState.MEDIA_GENERATION.value:
            VideoGenerationWorker(self.db, use_mock=use_mock).run_for_production(production, storyboard.id)
            self.transition_state(production, ProductionState.AUDIO_PRODUCTION)

        self._rebuild_audio_and_edit(production, channel, use_mock=use_mock)

    def _rebuild_audio_and_edit(self, production: Production, channel: ChannelProfile, use_mock: bool = False) -> None:
        script = self.db.scalar(
            select(ScriptVersion).where(
                ScriptVersion.production_id == production.id,
                ScriptVersion.is_active.is_(True),
            )
        )
        storyboard = self.db.scalar(
            select(Storyboard)
            .where(Storyboard.production_id == production.id)
            .order_by(Storyboard.version_number.desc())
        )
        if script is None or storyboard is None:
            raise RuntimeError("Script or storyboard missing for audio/editing.")

        if production.state == ProductionState.AUDIO_PRODUCTION.value:
            audio_asset = AudioWorker(self.db, use_mock=use_mock).generate_narration(production, channel, script)
            # Transcribe clean voice-only narration (without background music interference) when available
            clean_narration = self.db.scalar(
                select(MediaAsset)
                .where(
                    MediaAsset.production_id == production.id,
                    MediaAsset.asset_type == "narration_audio",
                )
                .order_by(MediaAsset.created_at.desc())
            )
            cap_asset, _segs = CaptionWorker(self.db).generate_captions(
                production, script, clean_narration or audio_asset, use_faster_whisper=not use_mock
            )
            self.transition_state(production, ProductionState.VIDEO_EDITING)
        else:
            audio_asset = self.db.scalar(
                select(MediaAsset)
                .where(
                    MediaAsset.production_id == production.id,
                    MediaAsset.asset_type.in_(["mixed_audio", "narration_audio"]),
                )
                .order_by(MediaAsset.created_at.desc())
            )
            cap_asset = (
                self.db.get(MediaAsset, production.captions_asset_id)
                if production.captions_asset_id
                else None
            )

        if production.state == ProductionState.VIDEO_EDITING.value:
            if audio_asset is None:
                raise RuntimeError("Audio asset missing for video editing.")
            from app.workers.ai_edit_director import AIEditDirectorWorker

            try:
                edit_report = AIEditDirectorWorker(self.db, use_mock=use_mock).optimize_and_audit(
                    production, storyboard.id, apply_changes=True
                )
                if cap_asset is not None and isinstance(edit_report.get("caption_style"), dict):
                    cap_asset = (
                        CaptionWorker(self.db).restyle_existing_captions(
                            production, edit_report["caption_style"]
                        )
                        or cap_asset
                    )
            except Exception as exc:
                logger.warning("AI Edit Director non-fatal pre-render skip on %s: %s", production.id, exc)
            EditingWorker(self.db).assemble_production(production, storyboard.id, audio_asset, cap_asset)
            self.transition_state(production, ProductionState.QUALITY_ASSURANCE)

        if production.state == ProductionState.QUALITY_ASSURANCE.value:
            QualityAssuranceWorker(self.db).inspect(production)
            self.transition_state(production, ProductionState.AWAITING_PRODUCTION_APPROVAL)
            send_alert_webhook(
                "render_ready",
                f"Ready for Review: {production.title}",
                "Final video rendered and passed QA. Open Review Queue to approve private upload.",
                details={"production_id": str(production.id), "output_format": getattr(production, "output_format", "shorts_9x16")},
            )

    def _rebuild_captions_fast(self, production: Production, channel: ChannelProfile, use_mock: bool = False) -> None:
        """Fast <20s caption-only re-burn using cached pre-caption clean_master; falls back to full rebuild if missing."""
        cap_asset = (
            self.db.get(MediaAsset, production.captions_asset_id)
            if production.captions_asset_id
            else None
        )
        if not use_mock and cap_asset is not None:
            rebuilt = EditingWorker(self.db).rebuild_captions_only(production, cap_asset)
            if rebuilt is not None:
                self.transition_state(production, ProductionState.QUALITY_ASSURANCE)
                QualityAssuranceWorker(self.db).inspect(production)
                self.transition_state(production, ProductionState.AWAITING_PRODUCTION_APPROVAL)
                return

        # Fallback cleanly if no cached clean_master exists yet
        self._rebuild_audio_and_edit(production, channel, use_mock=use_mock)

    def _regenerate_single_scene(self, production: Production, scene_id: UUID, use_mock: bool = False) -> None:
        from app.workers.video_worker import VideoGenerationWorker

        scene = self.db.get(ProductionScene, scene_id)
        if scene is None or scene.production_id != production.id:
            raise RuntimeError("Scene not found for production.")
        VideoGenerationWorker(self.db, use_mock=use_mock).generate_scene_asset(production, scene, is_regen=True)
        self.db.commit()
