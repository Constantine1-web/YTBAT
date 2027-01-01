"""Channel onboarding and configuration API routes."""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.rate_limit import rate_limit_owner
from app.db.models import AuditLog, ChannelProfile, ContentIdea
from app.db.session import get_db
from app.youtube.analyzer import default_niche_presets, get_latest_channel_analysis
from app.workers.niche_blueprint import (
    NicheBlueprintAnalyzer,
    apply_blueprint_to_channel,
    build_deterministic_blueprint,
)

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
            "provider": "kokoro_tts",
            "voice_name": "am_michael",
            "speaking_rate": 1.0,
            "pitch": 0.0,
        }
    )
    default_duration_target_sec: int = Field(default=55, ge=15, le=1800)
    default_output_format: str = Field(default="shorts_9x16", pattern="^(shorts_9x16|longform_16x9)$")
    require_storyboard_approval: bool = True
    default_contains_synthetic_media: bool = True
    default_made_for_kids: bool = False

    @model_validator(mode="after")
    def _validate_duration_matches_format(self) -> "ChannelUpsertRequest":
        if self.default_output_format == "shorts_9x16" and self.default_duration_target_sec > 180:
            raise ValueError("shorts_9x16 default_duration_target_sec must be between 15 and 180 seconds.")
        if self.default_output_format == "longform_16x9" and self.default_duration_target_sec < 180:
            raise ValueError("longform_16x9 default_duration_target_sec must be between 180 and 1800 seconds.")
        return self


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
    default_output_format: str = "shorts_9x16"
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
    previous_niche = profile.niche if profile is not None else None
    if profile is None:
        profile = ChannelProfile(owner_user_id=owner.user_id, **payload.model_dump())
        db.add(profile)
        action = "channel_configured"
    else:
        for field, value in payload.model_dump().items():
            setattr(profile, field, value)

    vp = dict(profile.default_voice_profile or {})
    niche_changed = previous_niche is None or previous_niche.strip().lower() != payload.niche.strip().lower()
    if not isinstance(vp.get("niche_blueprint"), dict) or niche_changed:
        bp = (
            vp["niche_blueprint"]
            if isinstance(vp.get("niche_blueprint"), dict)
            and str(vp["niche_blueprint"].get("niche") or "").strip().lower() == payload.niche.strip().lower()
            else build_deterministic_blueprint(
                niche=payload.niche,
                description=payload.editorial_direction,
                visual_hint=payload.visual_style_guide,
            )
        )
        apply_blueprint_to_channel(profile, bp, preserve_explicit_voice=True, overwrite_editorial=False)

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


class NicheAnalyzeRequest(BaseModel):
    niche: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    visual_style_hint: str = Field(default="", max_length=500)
    reference_style: str = Field(default="", max_length=300)
    use_mock: bool = False


@router.post("/analyze-niche", dependencies=[Depends(rate_limit_owner("analyze_niche", 15, 60))])
def analyze_channel_niche(
    payload: NicheAnalyzeRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
) -> dict[str, Any]:
    """Research any requested video style online and return its matched editing, palette, voice & SFX blueprint."""
    _ = owner
    blueprint = NicheBlueprintAnalyzer(use_mock=payload.use_mock).analyze(
        niche=payload.niche.strip(),
        description=payload.description.strip(),
        visual_style_hint=payload.visual_style_hint.strip(),
        reference_style=payload.reference_style.strip(),
    )
    return {"blueprint": blueprint}


class NicheSwitchRequest(BaseModel):
    niche: str = Field(min_length=2, max_length=200)
    target_audience: str | None = Field(default=None, max_length=400)
    editorial_direction: str | None = Field(default=None, max_length=2000)
    brand_voice_tone: str | None = Field(default=None, max_length=300)
    visual_style_guide: str | None = Field(default=None, max_length=2000)
    reference_style: str | None = Field(default=None, max_length=300)
    channel_name: str | None = Field(default=None, min_length=2, max_length=120)
    youtube_channel_id: str | None = None
    youtube_channel_title: str | None = None
    archive_stale_drafts: bool = True
    auto_apply_blueprint: bool = True
    niche_blueprint: dict[str, Any] | None = None
    use_mock: bool = False


@router.get("/niche-options")
def list_niche_options(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return built-in Shorts presets, YouTube channel-detected suggestions, and previously used niches."""
    profile = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner.user_id))
    history_logs = list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.owner_user_id == owner.user_id,
                AuditLog.action == "channel_niche_switched",
            )
            .order_by(AuditLog.created_at.desc())
            .limit(12)
        )
    )
    seen: set[str] = set()
    recent_niches: list[dict[str, Any]] = []
    for log in history_logs:
        details = log.details or {}
        for field in ("new_niche", "previous_niche"):
            val = str(details.get(field) or "").strip()
            if val and val.lower() not in seen and (profile is None or val.lower() != profile.niche.strip().lower()):
                seen.add(val.lower())
                recent_niches.append(
                    {
                        "niche": val,
                        "switched_at": log.created_at.isoformat(),
                    }
                )
    return {
        "current_niche": profile.niche if profile else None,
        "presets": default_niche_presets(),
        "youtube_analysis": get_latest_channel_analysis(db, owner.user_id),
        "recent_niches": recent_niches[:6],
    }


@router.post("/switch-niche")
def switch_channel_niche(
    payload: NicheSwitchRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Switch the studio's active channel niche cleanly while preserving existing productions & archiving stale draft pitches."""
    profile = db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner.user_id))
    previous_niche: str | None = profile.niche if profile else None
    new_niche = payload.niche.strip()

    if profile is None:
        profile = ChannelProfile(
            owner_user_id=owner.user_id,
            channel_name=(payload.channel_name or payload.youtube_channel_title or "My Shorts Studio").strip(),
            niche=new_niche,
            target_audience=(
                payload.target_audience.strip()
                if payload.target_audience and payload.target_audience.strip()
                else f"Curious viewers drawn to {new_niche}"
            ),
            editorial_direction=(
                payload.editorial_direction.strip()
                if payload.editorial_direction and payload.editorial_direction.strip()
                else f"Create crisp, source-backed Shorts about {new_niche} with a hook under 3 seconds and varied visuals."
            ),
            brand_voice_tone=(
                payload.brand_voice_tone.strip()
                if payload.brand_voice_tone and payload.brand_voice_tone.strip()
                else "clear, authoritative, engaging"
            ),
            visual_style_guide=(
                payload.visual_style_guide.strip()
                if payload.visual_style_guide and payload.visual_style_guide.strip()
                else "Documentary 9:16 pacing with crisp text callouts and dynamic motion"
            ),
            youtube_channel_id=payload.youtube_channel_id,
            youtube_channel_title=payload.youtube_channel_title,
        )
        db.add(profile)
        db.flush()
    else:
        profile.niche = new_niche
        if payload.channel_name and payload.channel_name.strip():
            profile.channel_name = payload.channel_name.strip()
        if payload.target_audience and payload.target_audience.strip():
            profile.target_audience = payload.target_audience.strip()
        if payload.editorial_direction and payload.editorial_direction.strip():
            profile.editorial_direction = payload.editorial_direction.strip()
        if payload.brand_voice_tone and payload.brand_voice_tone.strip():
            profile.brand_voice_tone = payload.brand_voice_tone.strip()
        if payload.visual_style_guide and payload.visual_style_guide.strip():
            profile.visual_style_guide = payload.visual_style_guide.strip()
        if payload.youtube_channel_id:
            profile.youtube_channel_id = payload.youtube_channel_id
        if payload.youtube_channel_title:
            profile.youtube_channel_title = payload.youtube_channel_title

    archived_count = 0
    if payload.archive_stale_drafts and previous_niche and previous_niche.strip().lower() != new_niche.lower():
        stale_ideas = list(
            db.scalars(
                select(ContentIdea).where(
                    ContentIdea.owner_user_id == owner.user_id,
                    ContentIdea.status.in_(["draft", "suggested"]),
                )
            )
        )
        for idea in stale_ideas:
            idea.status = "archived"
            idea.rejection_reason = f"Archived after switching niche from '{previous_niche}' to '{new_niche}'."
            archived_count += 1

    applied_blueprint: dict[str, Any] | None = None
    if payload.auto_apply_blueprint:
        bp_input = payload.niche_blueprint or NicheBlueprintAnalyzer(use_mock=payload.use_mock).analyze(
            niche=new_niche,
            description=payload.editorial_direction or "",
            visual_style_hint=payload.visual_style_guide or "",
            reference_style=payload.reference_style or "",
        )
        applied_blueprint = apply_blueprint_to_channel(
            profile,
            bp_input,
            preserve_explicit_voice=False,
            overwrite_editorial=True,
        )
        if payload.brand_voice_tone and payload.brand_voice_tone.strip():
            profile.brand_voice_tone = payload.brand_voice_tone.strip()
        if payload.visual_style_guide and payload.visual_style_guide.strip():
            profile.visual_style_guide = payload.visual_style_guide.strip()
        if payload.target_audience and payload.target_audience.strip():
            profile.target_audience = payload.target_audience.strip()
        if payload.editorial_direction and payload.editorial_direction.strip():
            profile.editorial_direction = payload.editorial_direction.strip()

    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="channel_niche_switched",
            resource_type="channel",
            resource_id=str(profile.id),
            details={
                "previous_niche": previous_niche,
                "new_niche": new_niche,
                "archived_draft_ideas": archived_count,
                "channel_name": profile.channel_name,
                "archetype": applied_blueprint.get("archetype") if applied_blueprint else None,
            },
        )
    )
    db.commit()
    db.refresh(profile)
    return {
        "profile": ChannelProfileOut.model_validate(profile).model_dump(mode="json"),
        "previous_niche": previous_niche,
        "archived_draft_ideas": archived_count,
        "niche_blueprint": applied_blueprint,
    }
