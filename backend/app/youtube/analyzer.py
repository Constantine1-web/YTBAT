"""YouTube Channel Analyzer: inspects connected YouTube metadata & recent uploads to detect niche and suggest pivots."""

from datetime import datetime, timezone
import json
import logging
from typing import Any
from uuid import UUID

from googleapiclient.discovery import build
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, AuditLog, ChannelProfile, OAuthCredential
from app.providers.factory import get_llm_provider
from app.youtube.oauth import YouTubeOAuthManager

logger = logging.getLogger("ytbat.youtube_analyzer")


class NicheSuggestionItem(BaseModel):
    label: str = Field(description="Short 2-4 word preset label")
    niche: str = Field(description="Specific Shorts channel niche string")
    target_audience: str
    editorial_direction: str
    brand_voice_tone: str
    why_it_fits: str


class ChannelAnalysisOutput(BaseModel):
    detected_niche: str
    channel_summary: str
    target_audience: str
    editorial_direction: str
    brand_voice_tone: str
    visual_style_guide: str
    recent_video_themes: list[str] = Field(default_factory=list)
    suggested_niches: list[NicheSuggestionItem] = Field(default_factory=list)


def default_niche_presets() -> list[dict[str, str]]:
    """Built-in high-retention Shorts niche presets available even before connecting YouTube."""
    return [
        {
            "label": "Vox Investigative Explainers",
            "niche": "Vox-style investigative animation, visual journalism & deep-dive explainers",
            "target_audience": "Curious viewers who love Vox-style visual journalism, archival evidence, and clever explainers",
            "editorial_direction": "Explain the hidden system behind every story using verified primary records, real archival photography, maps, yellow highlighter callouts, and sharp 3.6s cuts.",
            "brand_voice_tone": "curious, journalistic, crisp, engaging",
            "visual_style_guide": "Vox-style investigative journalism: real archival photo/video cutouts on graph paper frames with yellow highlighter callouts, no text baked into source images, no watermarks",
            "why_it_fits": "Signature visual-journalism identity with high retention and real evidence on every single scene.",
        },
        {
            "label": "Vox History & Geopolitics",
            "niche": "Vox-style history, borders, maps & geopolitical explainers",
            "target_audience": "Lifelong learners drawn to visual maps, historical turning points, and global context",
            "editorial_direction": "Ground every episode in real historical maps, documents, and locations with fast editorial pacing and crisp narration.",
            "brand_voice_tone": "authoritative, curious, lucid, rhythmic",
            "visual_style_guide": "Vox-style map & archival documentary framing, real historical photos and cartography, uncluttered center framing, no watermarks",
            "why_it_fits": "Turns complex borders and history into clear, replayable 50-second stories.",
        },
        {
            "label": "Vox Science & Tech",
            "niche": "Vox-style science, engineering & how-things-work explainers",
            "target_audience": "Tech-curious viewers who love seeing complex systems broken down clearly",
            "editorial_direction": "Open with a surprising constraint or paradox in under 3 seconds and visualize real machines, instruments, and environments.",
            "brand_voice_tone": "clear, sharp, inquisitive, grounded",
            "visual_style_guide": "Vox-style editorial science journalism: real laboratory, engineering, and space imagery framed cleanly for 9:16, no watermarks",
            "why_it_fits": "Strong visual clarity and replayable numerical hooks.",
        },
        {
            "label": "Hidden History",
            "niche": "Declassified history & forgotten investigative mysteries",
            "target_audience": "Curious adults who love primary-source mysteries and secret archival stories",
            "editorial_direction": "Anchor every episode in verifiable archival records, dates, and eyewitness testimony without baseless sensationalism.",
            "brand_voice_tone": "tense, forensic, authoritative, cinematic",
            "visual_style_guide": "Documentary 9:16 pacing with crisp text callouts and varied visual treatments",
            "why_it_fits": "High-retention storytelling built around surprising historical receipts.",
        },
    ]


class YouTubeChannelAnalyzer:
    """Analyzes a synced YouTube channel's metadata and recent uploads to infer niche and creative direction."""

    worker_name = "youtube_channel_analyzer"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def _fetch_channel_snapshot(self, owner_user_id: UUID, yt_client: Any = None) -> dict[str, Any]:
        cred = self.db.scalar(
            select(OAuthCredential).where(
                OAuthCredential.owner_user_id == owner_user_id,
                OAuthCredential.provider == "youtube",
            )
        )
        if cred is None and yt_client is None and not self.use_mock:
            raise RuntimeError("Connect your YouTube channel via OAuth before analyzing it.")

        if self.use_mock and yt_client is None:
            title = (cred.channel_title if cred and cred.channel_title else "Studio Mock Channel")
            return {
                "youtube_channel_id": (cred.channel_id if cred and cred.channel_id else "UC_MOCK_CHANNEL"),
                "youtube_channel_title": title,
                "custom_url": "@studiomock",
                "description": f"Investigative short documentaries and hidden truths on {title}.",
                "keywords": "mysteries history declassified documentary shorts",
                "subscriber_count": 1240,
                "video_count": 4,
                "recent_videos": [
                    {"title": "The 1953 Project That Vanished Overnight", "description": "Declassified documents explain what happened."},
                    {"title": "Why Deep Sea Cables Hold the Internet Together", "description": "Submarine infrastructure explained."},
                    {"title": "The Forgotten Radio Signal From 1977", "description": "Astronomers still study this pulse."},
                ],
            }

        yt = yt_client
        if yt is None:
            creds = YouTubeOAuthManager(self.db).get_credentials(owner_user_id)
            yt = build("youtube", "v3", credentials=creds)

        ch_resp = yt.channels().list(
            part="snippet,brandingSettings,contentDetails,statistics",
            mine=True,
        ).execute()
        items = ch_resp.get("items", [])
        if not items:
            raise RuntimeError("Authenticated YouTube account returned no channel profile.")

        ch = items[0]
        snippet = ch.get("snippet", {})
        branding = ch.get("brandingSettings", {}).get("channel", {})
        stats = ch.get("statistics", {})
        uploads_id = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")

        recent_videos: list[dict[str, str]] = []
        if uploads_id:
            try:
                pl_resp = yt.playlistItems().list(
                    part="snippet",
                    playlistId=uploads_id,
                    maxResults=15,
                ).execute()
                for entry in pl_resp.get("items", []):
                    v_snip = entry.get("snippet", {})
                    v_title = str(v_snip.get("title", "")).strip()
                    if v_title and v_title.lower() != "deleted video":
                        recent_videos.append(
                            {
                                "title": v_title[:140],
                                "description": str(v_snip.get("description", ""))[:180],
                            }
                        )
            except Exception as pl_exc:
                logger.warning("Playlist scan skipped during channel analysis: %s", pl_exc)

        return {
            "youtube_channel_id": ch.get("id") or (cred.channel_id if cred else None),
            "youtube_channel_title": snippet.get("title") or (cred.channel_title if cred else "YouTube Channel"),
            "custom_url": snippet.get("customUrl"),
            "description": str(snippet.get("description") or branding.get("description") or "")[:600],
            "keywords": str(branding.get("keywords") or "")[:300],
            "subscriber_count": int(stats.get("subscriberCount", 0) or 0),
            "video_count": int(stats.get("videoCount", 0) or 0),
            "recent_videos": recent_videos,
        }

    def analyze(
        self,
        owner_user_id: UUID,
        yt_client: Any = None,
    ) -> dict[str, Any]:
        """Inspect connected YouTube channel metadata & recent uploads, infer niche, and save AuditLog snapshot."""
        snapshot = self._fetch_channel_snapshot(owner_user_id, yt_client=yt_client)
        existing_profile = self.db.scalar(
            select(ChannelProfile).where(ChannelProfile.owner_user_id == owner_user_id)
        )

        # Keep existing profile updated with YouTube channel id/title if present
        if existing_profile is not None and snapshot.get("youtube_channel_id"):
            existing_profile.youtube_channel_id = snapshot["youtube_channel_id"]
            existing_profile.youtube_channel_title = snapshot.get("youtube_channel_title")

        from app.cost.hooks import ProviderCostHooks

        llm_hooks = ProviderCostHooks(
            db=self.db,
            owner_user_id=owner_user_id,
            operation_type="text_generation",
            expected_units=1.2,
            scope="channel_analysis",
            is_mock=self.use_mock,
            record_ledger=True,
        )
        llm = get_llm_provider(use_mock=self.use_mock, cost_hooks=llm_hooks)
        if llm.is_mock:
            CostEngine(self.db).check_preflight_budget(
                owner_user_id=owner_user_id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                expected_units=1.2,
                is_mock=True,
            )

        run = AgentRun(
            owner_user_id=owner_user_id,
            worker_name=self.worker_name,
            stage="CHANNEL_ANALYSIS",
            provider=llm.provider_name,
            model=llm.model_name,
            status="running",
            input_summary={
                "youtube_channel_id": snapshot.get("youtube_channel_id"),
                "recent_video_count": len(snapshot.get("recent_videos", [])),
            },
        )
        self.db.add(run)
        self.db.commit()

        try:
            prompt = (
                f"TASK: youtube_channel_analysis\n"
                f"YouTube Channel Title: {snapshot.get('youtube_channel_title')}\n"
                f"Handle/Custom URL: {snapshot.get('custom_url') or 'None'}\n"
                f"Channel Description: {snapshot.get('description') or 'Empty'}\n"
                f"Channel Keywords: {snapshot.get('keywords') or 'None'}\n"
                f"Total Public Videos: {snapshot.get('video_count', 0)}\n"
                f"Recent Uploads (up to 15): {json.dumps(snapshot.get('recent_videos', []))}\n"
                f"Current Studio Profile Niche (if configured): {existing_profile.niche if existing_profile else 'None'}\n\n"
                f"Analyze what this creator posts or should post on YouTube Shorts based on the title, branding, and uploads.\n"
                f"Return strict JSON matching ChannelAnalysisOutput:\n"
                f"- detected_niche: concise 4-10 word niche definition fitting their brand.\n"
                f"- channel_summary: 2-sentence editorial summary of channel identity and positioning.\n"
                f"- target_audience: concrete viewer persona.\n"
                f"- editorial_direction: clear content & sourcing standards for Shorts.\n"
                f"- brand_voice_tone: 3-4 adjectives (e.g. 'tense, forensic, curious, crisp').\n"
                f"- visual_style_guide: 1-sentence 9:16 visual treatment guide.\n"
                f"- recent_video_themes: 3-5 themes observed (or recommended starter themes if 0 uploads).\n"
                f"- suggested_niches: 4 distinct niche options (1 primary match + 3 high-upside sub-niche pivots the user can switch to).\n"
            )
            res = llm.generate(
                prompt=prompt,
                system_instruction="You are a YouTube channel strategist analyzing a creator's Shorts channel identity. Output valid JSON only.",
                response_schema=ChannelAnalysisOutput,
            )

            parsed = res.parsed_json if isinstance(res.parsed_json, dict) else {}
            if not parsed or not parsed.get("detected_niche"):
                ch_title = snapshot.get("youtube_channel_title") or "YouTube Shorts"
                fallback_niche = (
                    existing_profile.niche
                    if existing_profile and existing_profile.niche
                    else f"Investigative short explainers & hidden stories for {ch_title}"
                )
                video_titles = [v["title"] for v in snapshot.get("recent_videos", [])[:5]]
                parsed = {
                    "detected_niche": fallback_niche,
                    "channel_summary": f"Channel '{ch_title}' focuses on punchy, visually led YouTube Shorts grounded in verifiable facts ({len(video_titles)} recent uploads scanned).",
                    "target_audience": (
                        existing_profile.target_audience
                        if existing_profile
                        else "Curious viewers who enjoy fast, evidence-based 45-60s Shorts"
                    ),
                    "editorial_direction": (
                        existing_profile.editorial_direction
                        if existing_profile
                        else "Open with a strong visual hook in under 3 seconds, back every claim with credible sources, and vary visual pacing."
                    ),
                    "brand_voice_tone": (
                        existing_profile.brand_voice_tone if existing_profile else "clear, curious, authoritative"
                    ),
                    "visual_style_guide": (
                        existing_profile.visual_style_guide
                        if existing_profile and existing_profile.visual_style_guide
                        else "9:16 vertical storytelling with kinetic zoom/pan motion and safe-zone captions."
                    ),
                    "recent_video_themes": video_titles or ["Hidden history", "Surprising science", "Untold origin stories"],
                    "suggested_niches": default_niche_presets(),
                }

            analysis_payload = {
                **parsed,
                "youtube_channel_id": snapshot.get("youtube_channel_id"),
                "youtube_channel_title": snapshot.get("youtube_channel_title"),
                "custom_url": snapshot.get("custom_url"),
                "subscriber_count": snapshot.get("subscriber_count", 0),
                "video_count": snapshot.get("video_count", 0),
                "analyzed_video_count": len(snapshot.get("recent_videos", [])),
                "analyzed_at": datetime.now(timezone.utc).isoformat(),
                "model_used": res.model or llm.model_name,
            }

            self.db.add(
                AuditLog(
                    owner_user_id=owner_user_id,
                    actor="ai_worker",
                    action="youtube_channel_analyzed",
                    resource_type="channel",
                    resource_id=str(snapshot.get("youtube_channel_id") or owner_user_id),
                    details=analysis_payload,
                )
            )
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.provider = res.provider or llm.provider_name
            run.model = res.model or llm.model_name
            run.output_summary = {
                "detected_niche": analysis_payload["detected_niche"],
                "suggested_count": len(analysis_payload.get("suggested_niches", [])),
            }
            self.db.commit()
            return analysis_payload
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise


def get_latest_channel_analysis(db: Session, owner_user_id: UUID) -> dict[str, Any] | None:
    """Return the most recent saved YouTube channel analysis from AuditLog, if any."""
    log = db.scalar(
        select(AuditLog)
        .where(
            AuditLog.owner_user_id == owner_user_id,
            AuditLog.action == "youtube_channel_analyzed",
        )
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    return log.details if log and isinstance(log.details, dict) else None
