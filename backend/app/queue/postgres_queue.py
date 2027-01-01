"""PostgreSQL-backed job queue using row-level locking (SKIP LOCKED), leases, and heartbeats."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, select, update
from sqlalchemy.orm import Session

from app.db.models import ProductionJob

FAST_LANE_JOBS: frozenset[str] = frozenset(
    {
        "poll_youtube_processing",
        "analytics_sync",
        "regenerate_scene",
        "rebuild_captions",
        "ai_optimize_edit",
        "sync_channel",
    }
)


def resolve_job_lane(job_type: str, explicit_lane: str | None = None) -> str:
    """Assign quick interactive/polling jobs to 'fast' lane and heavy renders to 'render' lane."""
    if explicit_lane in {"fast", "render"}:
        return explicit_lane
    return "fast" if job_type in FAST_LANE_JOBS else "render"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class PostgresJobQueue:
    """Reliable database-backed job queue with atomic claiming, leases, and recovery."""

    def __init__(self, db: Session):
        self.db = db

    def enqueue(
        self,
        owner_user_id: UUID,
        job_type: str,
        payload: dict[str, Any],
        production_id: UUID | None = None,
        priority: int = 100,
        max_attempts: int = 3,
        idempotency_key: str | None = None,
        lane: str | None = None,
    ) -> ProductionJob:
        """Enqueue a new job idempotently onto either the 'fast' or 'render' lane."""
        if idempotency_key:
            existing = self.db.scalar(
                select(ProductionJob).where(ProductionJob.idempotency_key == idempotency_key)
            )
            if existing is not None:
                return existing

        resolved_lane = resolve_job_lane(job_type, explicit_lane=lane)
        resolved_priority = min(priority, 50) if resolved_lane == "fast" else priority
        job = ProductionJob(
            owner_user_id=owner_user_id,
            production_id=production_id,
            job_type=job_type,
            lane=resolved_lane,
            payload=payload,
            status="pending",
            priority=resolved_priority,
            max_attempts=max_attempts,
            idempotency_key=idempotency_key,
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def claim_next(
        self,
        worker_id: str,
        lease_seconds: int = 120,
        lane: str | None = None,
    ) -> ProductionJob | None:
        """Atomically claim the highest-priority ready job (prioritizing 'fast' ahead of 'render' when lane=None)."""
        now = _utcnow()
        filters = [
            ProductionJob.status == "pending",
            ProductionJob.available_at <= now,
        ]
        if lane in {"fast", "render"}:
            filters.append(ProductionJob.lane == lane)

        lane_rank = case((ProductionJob.lane == "fast", 0), else_=1)
        stmt = (
            select(ProductionJob)
            .where(and_(*filters))
            .order_by(lane_rank.asc(), ProductionJob.priority.asc(), ProductionJob.created_at.asc())
            .limit(1)
        )
        if self.db.bind is not None and self.db.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)

        job = self.db.scalar(stmt)
        if job is None:
            return None

        job.status = "active"
        job.locked_by = worker_id
        job.attempt_count += 1
        job.started_at = job.started_at or now
        job.heartbeat_at = now
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        self.db.commit()
        self.db.refresh(job)
        return job

    def heartbeat(self, job_id: UUID, worker_id: str, lease_seconds: int = 120) -> bool:
        """Extend the lease for an actively running job."""
        now = _utcnow()
        result = self.db.execute(
            update(ProductionJob)
            .where(
                and_(
                    ProductionJob.id == job_id,
                    ProductionJob.status == "active",
                    ProductionJob.locked_by == worker_id,
                )
            )
            .values(
                heartbeat_at=now,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                updated_at=now,
            )
        )
        self.db.commit()
        return result.rowcount > 0

    def complete(self, job_id: UUID, worker_id: str) -> None:
        """Mark an active job as completed."""
        now = _utcnow()
        job = self.db.get(ProductionJob, job_id)
        if job is None:
            return
        if job.locked_by and job.locked_by != worker_id:
            raise PermissionError(f"Job {job_id} is locked by '{job.locked_by}', not '{worker_id}'.")
        job.status = "completed"
        job.completed_at = now
        job.lease_expires_at = None
        job.locked_by = None
        self.db.commit()

    def fail(
        self,
        job_id: UUID,
        worker_id: str,
        error_message: str,
        retry_delay_seconds: int = 15,
    ) -> ProductionJob:
        """Record failure and re-queue with exponential backoff if attempts remain."""
        now = _utcnow()
        job = self.db.get(ProductionJob, job_id)
        if job is None:
            raise ValueError(f"Job {job_id} not found.")

        job.last_error = error_message[:4000]
        job.locked_by = None
        job.lease_expires_at = None

        if job.attempt_count < job.max_attempts:
            backoff = retry_delay_seconds * (2 ** max(0, job.attempt_count - 1))
            job.status = "pending"
            job.available_at = now + timedelta(seconds=backoff)
        else:
            job.status = "failed"
            job.completed_at = now

        self.db.commit()
        self.db.refresh(job)
        return job

    def recover_abandoned(self) -> int:
        """Re-queue or fail active jobs whose leases expired due to worker crash/restart."""
        now = _utcnow()
        expired_jobs = list(
            self.db.scalars(
                select(ProductionJob).where(ProductionJob.status == "active")
            )
        )
        recovered = 0
        for job in expired_jobs:
            lease = _ensure_utc(job.lease_expires_at)
            if lease is not None and lease <= now:
                job.locked_by = None
                job.lease_expires_at = None
                job.last_error = "Recovered abandoned job after lease expiration."
                if job.attempt_count < job.max_attempts:
                    job.status = "pending"
                    job.available_at = now
                else:
                    job.status = "failed"
                    job.completed_at = now
                recovered += 1
        if recovered:
            self.db.commit()
        return recovered
