"""Channel onboarding and configuration API routes."""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.db.models import AuditLog, ChannelProfile
from app.db.session import get_db

router = APIRouter(prefix="/channel", tags=["channel"])


class ChannelUpsertRequest(BaseModel):
    channel_name: str = Field(min_length=2, max_length=120)
    channel_handle: str | None = Field(default=None, max_length=80)
    niche: str = Field(min_length=2, max_length=200)
    target_audience: str = Field(min_length=2, max_length=400)
    editorial_direction: str = Field(min_length=5, max_length=2000)
    brand_voice_tone: str = Field(default="clear, authoritative, engaging", max_length=300)
    visual_style_guide: str = Field(default="", max_length=2000)
    brand_colors: dict[str, str] = Field(
        default_factory=lambda: {"primary": "#0F172A", "accent": "#EF4444", "text": "#F8FAFC"}
    )
    default_voice_profile: dict[str, Any] = Field(
        default_factory=lambda: {
            "provider": "google_cloud_tts",
            "voice_name": "en-US-Neural2-J",
            "speaking_rate": 1.02,
            "pitch": 0.0,
        }
    )
    default_duration_target_sec: int = Field(default=55, ge=15, le=180)
    require_storyboard_approval: bool = True
    default_contains_synthetic_media: bool = True
    default_made_for_kids: bool = False


class ChannelProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner_user_id: UUID
    channel_name: str
    channel_handle: str | None
    niche: str
    target_audience: str
    editorial_direction: str
    brand_voice_tone: str
    visual_style_guide: str
    brand_colors: dict[str, str]
    default_voice_profile: dict[str, Any]
    default_duration_target_sec: int
    require_storyboard_approval: bool
    default_contains_synthetic_media: bool
    default_made_for_kids: bool
    youtube_channel_id: str | None
    youtube_channel_title: str | None
    created_at: datetime
    updated_at: datetime


@router.get("", response_model=ChannelProfileOut | None)
def get_channel_profile(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> ChannelProfileOut | None:
    profile = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner.user_id))
    if profile is None:
        return None
    return ChannelProfileOut.model_validate(profile)


@router.put("", response_model=ChannelProfileOut)
def upsert_channel_profile(
    payload: ChannelUpsertRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> ChannelProfileOut:
    profile = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner.user_id))
    action = "channel_updated"
    if profile is None:
        profile = ChannelProfile(owner_user_id=owner.user_id, **payload.model_dump())
        db.add(profile)
        action = "channel_configured"
    else:
        for field, value in payload.model_dump().items():
            setattr(profile, field, value)

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action=action,
            resource_type="channel_profile",
            details={"channel_name": payload.channel_name, "niche": payload.niche},
        )
    )
    db.commit()
    db.refresh(profile)
    return ChannelProfileOut.model_validate(profile)
