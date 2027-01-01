"""Strict Pydantic v2 schemas forwarded to Gemini Structured Outputs (response_schema)."""

from typing import Literal

from pydantic import BaseModel, Field


class TopicIdeaItem(BaseModel):
    title: str = Field(description="Punchy, curiosity-driven Shorts working title (under 70 chars)")
    topic: str = Field(description="Specific verifiable subject matter to research")
    editorial_angle: str = Field(description="Distinctive framing or fresh investigative perspective")
    audience_interest_score: float = Field(ge=0.0, le=100.0)


class TopicSuggestionsOutput(BaseModel):
    ideas: list[TopicIdeaItem]


class ExtractedClaimItem(BaseModel):
    claim_text: str = Field(description="Concrete, attributable factual statement grounded in retrieved sources")
    verification_status: Literal["verified", "disputed", "speculation", "unverified"]
    supporting_source_ids: list[str] = Field(default_factory=list)
    conflict_notes: str | None = None
    confidence: float = Field(ge=0.0, le=100.0)


class ResearchClaimsOutput(BaseModel):
    claims: list[ExtractedClaimItem]


class OriginalityScorecardOutput(BaseModel):
    original_editorial_angle: float = Field(ge=0.0, le=20.0)
    research_quality: float = Field(ge=0.0, le=25.0)
    original_narration_commentary: float = Field(ge=0.0, le=20.0)
    storytelling: float = Field(ge=0.0, le=15.0)
    visual_audio_treatment: float = Field(ge=0.0, le=10.0)
    distinction_from_previous: float = Field(ge=0.0, le=10.0)
    verdict: Literal["approved", "requires_improvement", "rejected"]
    rationale: str


class SceneAllocationItem(BaseModel):
    beat: str
    text: str
    est_sec: float = Field(ge=0.5, le=45.0)


class PronunciationNoteItem(BaseModel):
    term: str
    guide: str


class ScriptOutput(BaseModel):
    hook: str = Field(description="0-2.5s cold-open pattern-interrupt hook under 15 words")
    context: str
    development: str
    supporting_facts: str
    conclusion: str = Field(description="Memorable ending that loops seamlessly back toward the opening hook")
    scene_allocations: list[SceneAllocationItem] = Field(default_factory=list)
    on_screen_text: list[str] = Field(default_factory=list)
    pronunciation_notes: list[PronunciationNoteItem] = Field(default_factory=list)
    estimated_duration_sec: float = Field(ge=15.0, le=1200.0)
    proposed_youtube_title: str = Field(description="High-retention Shorts title under 70 characters without spam clickbait")
    proposed_tags: list[str] = Field(default_factory=list)
    music_mood_query: str = Field(description="Concise 2-word royalty-free background music mood query, e.g. 'dark suspense'")


CameraDirectionEnum = Literal["zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up", "static"]
TransitionEnum = Literal["cut", "crossfade", "fade", "slide_left", "slide_right", "wipe_left", "fade_black"]
VisualTypeEnum = Literal[
    "ai_video",
    "ai_image",
    "licensed_stock",
    "animated_map",
    "motion_graphic",
    "data_viz",
    "historical_illustration",
]


class StoryboardSceneItem(BaseModel):
    scene_number: int = Field(ge=1)
    duration_sec: float = Field(ge=2.0, le=45.0)
    narrative_purpose: str
    visual_description: str
    generation_prompt: str = Field(description="Format-matched visual prompt (9:16 vertical or 16:9 widescreen) with clean safe zone and zero baked-in text")
    camera_direction: CameraDirectionEnum
    lighting: str
    aspect_ratio: Literal["9:16", "16:9"] = "9:16"
    narration_segment: str
    on_screen_text: str | None = None
    transition: TransitionEnum
    visual_type: VisualTypeEnum


class StoryboardOutput(BaseModel):
    creative_treatment: str
    pacing_notes: str
    scenes: list[StoryboardSceneItem]
