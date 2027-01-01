"""Hands-Free Autopilot Scheduler: buffer replenishment, scheduled-publish watcher & retention cleanup."""

from datetime import datetime, timedelta, timezone
import logging
from typing import Any
from uuid import UUID

from googleapiclient.discovery import build
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.state_machine import ProductionState, validate_transition
from app.db.models import (
    AuditLog,
    AutopilotSchedule,
    ChannelProfile,
    ContentIdea,
    Production,
    YouTubeUpload,
)
from app.providers.storage_local import cleanup_expired_intermediates
from app.queue.postgres_queue import PostgresJobQueue
from app.workers.content_director import ContentDirectorWorker
from app.youtube.oauth import YouTubeOAuthManager

logger = logging.getLogger("ytbat.autopilot_scheduler")


class AutopilotScheduleConfig(BaseModel):
    enabled: bool = False
    target_script_buffer: int = Field(default=2, ge=0, le=6)
    cooldown_minutes: int = Field(default=180, ge=1, le=1440)
    max_pitches_per_day: int = Field(default=3, ge=1, le=10)
    auto_sync_scheduled_publishes: bool = True
    auto_cleanup_intermediates: bool = True
    use_mock: bool = False


class AutopilotScheduleUpdate(BaseModel):
    enabled: bool | None = None
    target_script_buffer: int | None = Field(default=None, ge=0, le=6)
    cooldown_minutes: int | None = Field(default=None, ge=1, le=1440)
    max_pitches_per_day: int | None = Field(default=None, ge=1, le=10)
    auto_sync_scheduled_publishes: bool | None = None
    auto_cleanup_intermediates: bool | None = None
    use_mock: bool | None = None


def get_autopilot_schedule(db: Session, owner_user_id: UUID) -> dict[str, Any]:
    """Load owner's Autopilot settings from dedicated autopilot_schedules table (legacy AuditLog fallback)."""
    sched = db.get(AutopilotSchedule, owner_user_id)
    if sched is not None:
        return AutopilotScheduleConfig(
            enabled=sched.enabled,
            target_script_buffer=sched.target_script_buffer,
            cooldown_minutes=sched.cooldown_minutes,
            max_pitches_per_day=sched.max_pitches_per_day,
            auto_sync_scheduled_publishes=sched.auto_sync_scheduled_publishes,
            auto_cleanup_intermediates=sched.auto_cleanup_intermediates,
            use_mock=sched.use_mock,
        ).model_dump()

    row = db.scalar(
        select(AuditLog)
        .where(
            AuditLog.owner_user_id == owner_user_id,
            AuditLog.action == "autopilot_schedule_config",
        )
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    cfg = AutopilotScheduleConfig(**(row.details if row and isinstance(row.details, dict) else {}))
    return cfg.model_dump()


def save_autopilot_schedule(db: Session, owner_user_id: UUID, cfg: AutopilotScheduleConfig) -> dict[str, Any]:
    data = cfg.model_dump()
    sched = db.get(AutopilotSchedule, owner_user_id)
    if sched is None:
        sched = AutopilotSchedule(owner_user_id=owner_user_id, **data)
        db.add(sched)
    else:
        for k, v in data.items():
            setattr(sched, k, v)
    sched.updated_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            owner_user_id=owner_user_id,
            actor="owner",
            action="autopilot_schedule_config_updated",
            resource_type="channel",
            resource_id=str(owner_user_id),
            details=data,
        )
    )
    db.commit()
    return data


class AutopilotSchedulerWorker:
    """Keeps script buffer filled cleanly, transitions past-due SCHEDULED YouTube drops, and prunes scratch assets."""

    def __init__(self, db: Session):
        self.db = db

    def sync_due_scheduled_uploads(self, owner_user_id: UUID | None = None, use_mock: bool = False) -> int:
        """Check SCHEDULED productions past publishAt and mark PUBLISHED once live on YouTube."""
        now = datetime.now(timezone.utc)
        q = select(Production).where(Production.state == ProductionState.SCHEDULED.value)
        if owner_user_id is not None:
            q = q.where(Production.owner_user_id == owner_user_id)
        scheduled_prods = list(self.db.scalars(q))
        transitioned = 0

        for prod in scheduled_prods:
            upload = self.db.scalar(
                select(YouTubeUpload)
                .where(YouTubeUpload.production_id == prod.id)
                .order_by(YouTubeUpload.created_at.desc())
            )
            if upload is None or upload.scheduled_publish_at is None:
                continue
            sched_at = (
                upload.scheduled_publish_at.replace(tzinfo=timezone.utc)
                if upload.scheduled_publish_at.tzinfo is None
                else upload.scheduled_publish_at.astimezone(timezone.utc)
            )
            if sched_at > now:
                continue

            is_live = False
            if use_mock:
                is_live = True
            elif upload.youtube_video_id:
                try:
                    creds = YouTubeOAuthManager(self.db).get_credentials(prod.owner_user_id)
                    yt = build("youtube", "v3", credentials=creds)
                    resp = yt.videos().list(part="status", id=upload.youtube_video_id).execute()
                    items = resp.get("items", [])
                    if items and items[0].get("status", {}).get("privacyStatus") == "public":
                        is_live = True
                except Exception as exc:
                    logger.debug("Scheduled upload status check skipped for %s: %s", prod.id, exc)

            if is_live:
                validate_transition(prod.state, ProductionState.PUBLISHED)
                prod.previous_state = prod.state
                prod.state = ProductionState.PUBLISHED.value
                prod.published_at = now
                upload.privacy_status = "public"
                upload.published_at = now
                self.db.add(
                    AuditLog(
                        owner_user_id=prod.owner_user_id,
                        actor="autopilot_scheduler",
                        action="scheduled_publish_completed",
                        resource_type="production",
                        resource_id=str(prod.id),
                        details={"youtube_video_id": upload.youtube_video_id, "scheduled_at": sched_at.isoformat()},
                    )
                )
                transitioned += 1

        if transitioned:
            self.db.commit()
        return transitioned

    def replenish_owner_buffer(self, owner_user_id: UUID, force: bool = False) -> dict[str, Any]:
        """Pitch fresh balanced scripts into the owner's inbox when enabled and buffer drops below target."""
        cfg_dict = get_autopilot_schedule(self.db, owner_user_id)
        cfg = AutopilotScheduleConfig(**cfg_dict)
        if not cfg.enabled and not force:
            return {"pitched": 0, "reason": "autopilot_schedule_disabled"}

        channel = self.db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner_user_id))
        if channel is None:
            return {"pitched": 0, "reason": "channel_not_configured"}

        # Count scripts already ready in Inbox + actively running pipelines
        ready_and_active = list(
            self.db.scalars(
                select(Production).where(
                    Production.owner_user_id == owner_user_id,
                    Production.state.in_(
                        [
                            "IDEA_CREATED",
                            "RESEARCHING",
                            "EDITORIAL_EVALUATION",
                            "SCRIPT_DEVELOPMENT",
                            "AWAITING_OWNER_ACTION",
                        ]
                    ),
                )
            )
        )
        if len(ready_and_active) >= cfg.target_script_buffer and not force:
            return {"pitched": 0, "reason": "buffer_full", "current_buffer": len(ready_and_active)}

        now = datetime.now(timezone.utc)
        if not force:
            recent_logs = list(
                self.db.scalars(
                    select(AuditLog)
                    .where(
                        AuditLog.owner_user_id == owner_user_id,
                        AuditLog.action == "autopilot_scheduled_pitch",
                        AuditLog.created_at >= now - timedelta(hours=24),
                    )
                    .order_by(AuditLog.created_at.desc())
                )
            )
            if len(recent_logs) >= cfg.max_pitches_per_day:
                return {"pitched": 0, "reason": "daily_pitch_cap_reached"}
            if recent_logs:
                last_ts = (
                    recent_logs[0].created_at.replace(tzinfo=timezone.utc)
                    if recent_logs[0].created_at.tzinfo is None
                    else recent_logs[0].created_at.astimezone(timezone.utc)
                )
                if (now - last_ts).total_seconds() < cfg.cooldown_minutes * 60:
                    return {"pitched": 0, "reason": "cooldown_active"}

        ideas = ContentDirectorWorker(self.db, use_mock=cfg.use_mock).suggest_topics(
            owner_user_id=owner_user_id,
            channel=channel,
            seed_theme="",
            count=1,
        )
        if not ideas:
            return {"pitched": 0, "reason": "no_ideas_generated"}

        from app.core.formats import FORMAT_PROFILE_VERSION, clamp_duration_for_format, get_format_profile, serialize_format_snapshot

        fmt = get_format_profile(getattr(channel, "default_output_format", "shorts_9x16"))
        chosen = ideas[0]
        chosen.status = "in_production"
        prod = Production(
            owner_user_id=owner_user_id,
            channel_id=channel.id,
            idea_id=chosen.id,
            title=chosen.title,
            working_topic=chosen.topic,
            state="IDEA_CREATED",
            output_format=fmt.format_id,
            format_profile_version=FORMAT_PROFILE_VERSION,
            format_config_snapshot=serialize_format_snapshot(fmt.format_id),
            renderer_metadata={},
            target_duration_sec=clamp_duration_for_format(channel.default_duration_target_sec, fmt.format_id),
            contains_synthetic_media=channel.default_contains_synthetic_media,
            made_for_kids=channel.default_made_for_kids,
        )
        self.db.add(prod)
        self.db.flush()

        job = PostgresJobQueue(self.db).enqueue(
            owner_user_id=owner_user_id,
            production_id=prod.id,
            job_type="run_pipeline",
            payload={"use_mock": cfg.use_mock, "autopilot": True},
        )
        self.db.add(
            AuditLog(
                owner_user_id=owner_user_id,
                actor="autopilot_scheduler",
                action="autopilot_scheduled_pitch",
                resource_type="production",
                resource_id=str(prod.id),
                details={"title": prod.title, "job_id": str(job.id)},
            )
        )
        self.db.commit()
        return {"pitched": 1, "production_id": str(prod.id), "job_id": str(job.id), "title": prod.title}

    def run_maintenance_tick(
        self,
        owner_user_id: UUID | None = None,
        use_mock: bool = False,
        force_replenish: bool = False,
    ) -> dict[str, Any]:
        """Execute scheduled upload sync, cleanup, rate-limit pruning, reservation recovery, and buffer replenish."""
        from app.core.rate_limit import prune_expired_rate_limits
        from app.cost.engine import CostEngine
        from app.workers.retention import sweep_clean_masters

        published_synced = self.sync_due_scheduled_uploads(owner_user_id=owner_user_id, use_mock=use_mock)
        pruned_assets = cleanup_expired_intermediates(self.db)
        cm_sweep = sweep_clean_masters(self.db, dry_run=False, owner_user_id=owner_user_id)
        pruned_rate_limits = prune_expired_rate_limits(self.db)
        expired_reservations = CostEngine(self.db).recover_abandoned_reservations()

        owners: list[UUID] = (
            [owner_user_id]
            if owner_user_id is not None
            else list(self.db.scalars(select(ChannelProfile.owner_user_id)))
        )
        pitched_runs: list[dict[str, Any]] = []
        for oid in owners:
            try:
                res = self.replenish_owner_buffer(oid, force=force_replenish)
                if res.get("pitched", 0) > 0:
                    pitched_runs.append(res)
            except Exception as exc:
                logger.warning("Autopilot buffer replenish skipped for %s: %s", oid, exc)

        return {
            "scheduled_published_synced": published_synced,
            "expired_assets_pruned": pruned_assets,
            "clean_masters_pruned": cm_sweep["pruned_count"],
            "expired_rate_limits_pruned": pruned_rate_limits,
            "expired_reservations_recovered": expired_reservations,
            "autopilot_pitched": pitched_runs,
        }
