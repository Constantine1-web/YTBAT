"""Core API schemas for health, overview, jobs, and audit logs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthResponse(BaseModel):
    status: str
    app_name: str
    app_env: str
    database: str
    ffmpeg_available: bool
    ffprobe_available: bool
    timestamp: datetime


class JobOut(ORMModel):
    id: UUID
    production_id: UUID | None
    job_type: str
    payload: dict[str, Any]
    status: str
    priority: int
    attempt_count: int
    max_attempts: int
    locked_by: str | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class OverviewStats(BaseModel):
    total_productions: int
    completed_videos: int
    published_shorts: int
    awaiting_approval: int
    active_productions: int
    failed_jobs: int
    monthly_expenditure_usd: float
    monthly_budget_usd: float
    recent_activity: list[dict[str, Any]]
