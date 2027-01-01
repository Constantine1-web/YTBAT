"""Channel Algorithm Intelligence: winning format DNA, peak drop-time prediction & comment-mined Part-2 sequels."""

from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any
from uuid import UUID

from googleapiclient.discovery import build
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import (
    AgentRun,
    AuditLog,
    ChannelProfile,
    ContentIdea,
    OAuthCredential,
    Production,
    ScriptVersion,
    VideoAnalyticsSnapshot,
    YouTubeUpload,
)
from app.providers.factory import get_llm_provider
from app.youtube.oauth import YouTubeOAuthManager

logger = logging.getLogger("ytbat.algorithm_intel")

# Approximate evening/peak local-hour UTC offsets mapped by primary YouTube audience country codes
COUNTRY_PEAK_UTC_HOURS: dict[str, int] = {
    "US": 22,  # ~17:00 EST / 14:00 PST
    "CA": 22,
    "GB": 18,  # ~18:00 GMT / 19:00 BST
    "NG": 18,  # ~19:00 WAT
    "DE": 18,
    "FR": 18,
    "BR": 21,
    "IN": 13,  # ~18:30 IST
    "AU": 8,   # ~18:00 AEST
}


class SequelPitchItem(BaseModel):
    parent_title: str
    title: str = Field(description="Punchy Part-2 title matching Part 1 style, under 70 chars")
    topic: str
    editorial_angle: str
    escalation_hook: str = Field(description="Stronger <2.5s opening hook referencing Part 1 & viewer debate")
    viewer_question_addressed: str
    audience_interest_score: float = Field(ge=0.0, le=100.0)


class SequelPitchesOutput(BaseModel):
    sequels: list[SequelPitchItem]


def _classify_hook_style(hook_text: str) -> str:
    txt = (hook_text or "").strip()
    if "?" in txt:
        return "Curiosity Question"
    if any(ch.isdigit() for ch in txt):
        return "Specific Date / Metric Shock"
    if any(w in txt.lower() for w in ("never", "secret", "banned", "impossible", "hidden", "stopped", "vanished")):
        return "Contrarian / Paradox Reveal"
    return "Direct Narrative Cold Open"


def _format_local_datetime_input(dt_utc: datetime) -> str:
    return dt_utc.strftime("%Y-%m-%dT%H:%M")


class ChannelAlgorithmAdvisor:
    """Studies channel retention/timing/audience history and viewer comments to elevate future Shorts & Part 2s."""

    worker_name = "channel_algorithm_advisor"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def _fetch_audience_countries(self, owner_user_id: UUID) -> list[dict[str, Any]]:
        if self.use_mock:
            return []
        cred = self.db.scalar(
            select(OAuthCredential).where(
                OAuthCredential.owner_user_id == owner_user_id,
                OAuthCredential.provider == "youtube",
            )
        )
        if cred is None:
            return []
        try:
            creds = YouTubeOAuthManager(self.db).get_credentials(owner_user_id)
            yta = build("youtubeAnalytics", "v2", credentials=creds)
            end_date = datetime.now(timezone.utc).date()
            start_date = end_date - timedelta(days=90)
            resp = (
                yta.reports()
                .query(
                    ids="channel==MINE",
                    startDate=start_date.isoformat(),
                    endDate=end_date.isoformat(),
                    metrics="views,averageViewPercentage",
                    dimensions="country",
                    sort="-views",
                    maxResults=5,
                )
                .execute()
            )
            out: list[dict[str, Any]] = []
            for row in resp.get("rows", []):
                if len(row) >= 3:
                    out.append(
                        {
                            "country": str(row[0]),
                            "views": int(row[1]),
                            "avg_view_percentage": float(row[2]),
                        }
                    )
            return out
        except Exception:
            return []

    def analyze_channel_dna(self, owner_user_id: UUID) -> dict[str, Any]:
        """Compute Channel Algorithm DNA: duration sweet spot, winning hook patterns & posting timing."""
        channel = self.db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner_user_id))
        published = list(
            self.db.scalars(
                select(Production)
                .where(
                    Production.owner_user_id == owner_user_id,
                    Production.state == "PUBLISHED",
                )
                .order_by(Production.published_at.desc())
            )
        )
        snaps = list(
            self.db.scalars(
                select(VideoAnalyticsSnapshot)
                .where(VideoAnalyticsSnapshot.owner_user_id == owner_user_id)
                .order_by(VideoAnalyticsSnapshot.captured_at.desc())
            )
        )
        latest_snap: dict[UUID, VideoAnalyticsSnapshot] = {}
        for s in snaps:
            if s.production_id not in latest_snap:
                latest_snap[s.production_id] = s

        duration_buckets: dict[str, list[float]] = {
            "25-39s (Rapid)": [],
            "40-52s (Sweet Spot)": [],
            "53-65s (Deep Story)": [],
        }
        hook_scores: dict[str, list[float]] = {}
        hour_scores: dict[int, list[float]] = {}
        weekday_scores: dict[int, list[float]] = {}
        title_lengths: list[int] = []

        ranked_videos: list[dict[str, Any]] = []
        for prod in published:
            snap = latest_snap.get(prod.id)
            views = int(snap.views) if snap else 0
            likes = int(snap.likes) if snap else 0
            comments = int(snap.comments) if snap else 0
            like_ratio = (likes / views * 100.0) if views > 0 else 0.0
            ret_pct = float(snap.avg_view_percentage) if snap and snap.avg_view_percentage is not None else 68.0
            composite = max(1.0, views * (1.0 + like_ratio / 15.0) * (ret_pct / 65.0))

            dur = float(prod.actual_duration_sec or prod.target_duration_sec or 50.0)
            if dur < 40.0:
                duration_buckets["25-39s (Rapid)"].append(composite)
            elif dur <= 52.0:
                duration_buckets["40-52s (Sweet Spot)"].append(composite)
            else:
                duration_buckets["53-65s (Deep Story)"].append(composite)

            sv = self.db.scalar(
                select(ScriptVersion).where(
                    ScriptVersion.production_id == prod.id,
                    ScriptVersion.is_active.is_(True),
                )
            )
            hook_style = _classify_hook_style(sv.hook if sv else prod.title)
            hook_scores.setdefault(hook_style, []).append(composite)

            pub_dt = prod.published_at or prod.updated_at
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
            hour_scores.setdefault(pub_dt.hour, []).append(composite)
            weekday_scores.setdefault(pub_dt.weekday(), []).append(composite)

            title_text = prod.proposed_youtube_title or prod.title
            title_lengths.append(len(title_text))
            ranked_videos.append(
                {
                    "production_id": str(prod.id),
                    "youtube_video_id": prod.published_youtube_id,
                    "title": title_text,
                    "views": views,
                    "likes": likes,
                    "comments": comments,
                    "like_ratio_pct": round(like_ratio, 2),
                    "avg_view_percentage": float(snap.avg_view_percentage) if snap and snap.avg_view_percentage is not None else None,
                    "duration_sec": round(dur, 1),
                    "hook": sv.hook if sv else "",
                    "hook_style": hook_style,
                    "composite_score": round(composite, 1),
                }
            )

        ranked_videos.sort(key=lambda r: r["composite_score"], reverse=True)

        best_dur_bucket = max(
            ((k, sum(v) / len(v)) for k, v in duration_buckets.items() if v),
            key=lambda kv: kv[1],
            default=("40-52s (Sweet Spot)", 0.0),
        )[0]
        recommended_target_sec = (
            35 if "25-39" in best_dur_bucket else (58 if "53-65" in best_dur_bucket else (channel.default_duration_target_sec if channel else 48))
        )
        best_hook_style = max(
            ((k, sum(v) / len(v)) for k, v in hook_scores.items() if v),
            key=lambda kv: kv[1],
            default=("Contrarian / Paradox Reveal", 0.0),
        )[0]
        avg_title_len = round(sum(title_lengths) / len(title_lengths)) if title_lengths else 52
        countries = self._fetch_audience_countries(owner_user_id)

        return {
            "has_channel_history": len(published) > 0,
            "published_count": len(published),
            "winning_duration_bucket": best_dur_bucket,
            "recommended_target_duration_sec": recommended_target_sec,
            "winning_hook_style": best_hook_style,
            "ideal_title_length_chars": avg_title_len,
            "top_viewer_countries": countries,
            "posting_style_tone": channel.brand_voice_tone if channel else "clear, authoritative, curious",
            "top_videos": ranked_videos[:4],
            "hour_performance": {
                str(h): round(sum(vals) / len(vals), 1) for h, vals in sorted(hour_scores.items())
            },
            "summary": (
                f"Analyzed {len(published)} published Short(s): best hook archetype is '{best_hook_style}', "
                f"sweet spot duration is {best_dur_bucket} (~{recommended_target_sec}s), ideal title ~{avg_title_len} chars."
                if published
                else "Not enough published Shorts yet — using Shorts retention baseline (40-52s, paradox cold-open hook)."
            ),
        }

    def recommend_peak_publish_slots(self, owner_user_id: UUID, count: int = 4) -> list[dict[str, Any]]:
        """Rank upcoming peak UTC publishAt timestamps using channel history, viewer regions & conflict spacing."""
        dna = self.analyze_channel_dna(owner_user_id)
        hour_perf = {int(h): float(v) for h, v in dna.get("hour_performance", {}).items()}
        countries = dna.get("top_viewer_countries", [])

        # Existing scheduled uploads so we avoid stacking two Shorts inside +/- 3 hours
        scheduled_rows = list(
            self.db.scalars(
                select(YouTubeUpload.scheduled_publish_at).where(
                    YouTubeUpload.owner_user_id == owner_user_id,
                    YouTubeUpload.scheduled_publish_at.is_not(None),
                )
            )
        )
        busy_times = [
            dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
            for dt in scheduled_rows
            if dt is not None
        ]

        preferred_hours: list[tuple[int, float, str]] = []
        if hour_perf and dna["published_count"] >= 2:
            max_s = max(hour_perf.values()) or 1.0
            for hr, sc in sorted(hour_perf.items(), key=lambda x: x[1], reverse=True):
                preferred_hours.append(
                    (
                        hr,
                        round(75 + (sc / max_s) * 23, 1),
                        f"Historical channel winners posted around {hr:02d}:00 UTC outperformed channel average.",
                    )
                )

        if countries:
            for idx, c in enumerate(countries[:3]):
                code = str(c.get("country", "")).upper()
                if code in COUNTRY_PEAK_UTC_HOURS:
                    pk_hr = COUNTRY_PEAK_UTC_HOURS[code]
                    if all(ph[0] != pk_hr for ph in preferred_hours):
                        preferred_hours.append(
                            (
                                pk_hr,
                                86.0 - idx * 3,
                                f"Matches peak evening scroll window for top audience region ({code}).",
                            )
                        )

        baseline_hours = [
            (18, 84.0, "High cross-Atlantic Shorts feed window (18:00 UTC evening EMEA / afternoon US)."),
            (21, 82.0, "Peak North & South America after-work Shorts window (21:00 UTC)."),
            (15, 78.0, "Strong afternoon discovery wave ahead of peak evening traffic (15:00 UTC)."),
        ]
        for hr, sc, reason in baseline_hours:
            if all(ph[0] != hr for ph in preferred_hours):
                preferred_hours.append((hr, sc, reason))

        now = datetime.now(timezone.utc)
        candidates: list[dict[str, Any]] = []
        for day_offset in range(0, 4):
            base_day = (now + timedelta(days=day_offset)).replace(minute=0, second=0, microsecond=0)
            for hr, score, reason in preferred_hours:
                slot = base_day.replace(hour=hr)
                if (slot - now).total_seconds() < 1800:  # At least 30 min from now
                    continue
                if any(abs((slot - b).total_seconds()) < 10800 for b in busy_times):
                    continue
                # Slight bonus for Thu/Fri/Sat/Sun higher Shorts engagement
                day_bonus = 3.0 if slot.weekday() in {3, 4, 5, 6} else 0.0
                final_score = round(min(99.0, score + day_bonus), 1)
                candidates.append(
                    {
                        "iso_utc": slot.isoformat(),
                        "datetime_local_input": _format_local_datetime_input(slot),
                        "label": slot.strftime("%a %b %d • %H:%M UTC"),
                        "score": final_score,
                        "reason": reason,
                        "data_basis": "channel_history" if (hour_perf and dna["published_count"] >= 2) else ("audience_regions" if countries else "shorts_prime_baseline"),
                    }
                )

        candidates.sort(key=lambda c: (-c["score"], c["iso_utc"]))
        return candidates[:count]

    def mine_comments_and_suggest_sequels(
        self,
        owner_user_id: UUID,
        limit: int = 3,
        yt_client: Any = None,
    ) -> dict[str, Any]:
        """Read top viewer comments on published Shorts and pitch escalated 'Beat Part 1' sequel ideas."""
        channel = self.db.scalar(select(ChannelProfile).where(ChannelProfile.owner_user_id == owner_user_id))
        if channel is None:
            raise RuntimeError("Configure your Channel Profile before mining comments for sequels.")

        dna = self.analyze_channel_dna(owner_user_id)
        peak_slots = self.recommend_peak_publish_slots(owner_user_id, count=2)
        top_videos = dna.get("top_videos", [])
        if not top_videos:
            raise RuntimeError("Publish at least one Short first so the AI can study viewer comments and Part 1 performance.")

        comments_by_video: list[dict[str, Any]] = []
        total_comments_scanned = 0

        if self.use_mock and yt_client is None:
            for v in top_videos[:3]:
                mock_comments = [
                    f"Wait how did they even recover it afterward? Need a Part 2 on '{v['title']}'!",
                    "What happened to the crew 10 years later? Please cover the aftermath!",
                ]
                total_comments_scanned += len(mock_comments)
                comments_by_video.append({**v, "top_comments": mock_comments})
        else:
            yt = yt_client
            if yt is None:
                creds = YouTubeOAuthManager(self.db).get_credentials(owner_user_id)
                yt = build("youtube", "v3", credentials=creds)
            for v in top_videos[:5]:
                vid_id = v.get("youtube_video_id")
                if not vid_id:
                    continue
                fetched_texts: list[str] = []
                try:
                    resp = yt.commentThreads().list(
                        part="snippet",
                        videoId=vid_id,
                        order="relevance",
                        maxResults=15,
                    ).execute()
                    for item in resp.get("items", []):
                        txt = str(
                            item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {}).get("textDisplay", "")
                        ).strip()
                        if txt:
                            fetched_texts.append(txt[:240])
                except Exception as exc:
                    logger.info("Comment fetch skipped for video %s: %s", vid_id, exc)
                total_comments_scanned += len(fetched_texts)
                comments_by_video.append({**v, "top_comments": fetched_texts})

        from app.cost.hooks import ProviderCostHooks

        llm_hooks = ProviderCostHooks(
            db=self.db,
            owner_user_id=owner_user_id,
            operation_type="text_generation",
            expected_units=1.6,
            scope="sequel_mining",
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
                expected_units=1.6,
                is_mock=True,
            )

        run = AgentRun(
            owner_user_id=owner_user_id,
            worker_name=self.worker_name,
            stage="SEQUEL_MINING",
            provider=llm.provider_name,
            model=llm.model_name,
            status="running",
            input_summary={"videos_analyzed": len(comments_by_video), "comments_scanned": total_comments_scanned},
        )
        self.db.add(run)
        self.db.commit()

        try:
            prompt = (
                f"TASK: beat_part1_sequel_ideation\n"
                f"Channel Name: {channel.channel_name} | Niche: {channel.niche}\n"
                f"Channel Posting Style & Voice Tone: {channel.brand_voice_tone}\n"
                f"Channel Winning DNA: {json.dumps(dna)}\n"
                f"Past Published Shorts + Actual Performance + Viewer Comments:\n{json.dumps(comments_by_video)}\n\n"
                f"RULES FOR EVERY PART 2 / SEQUEL PITCH:\n"
                f"1. Match Part 1's exact posting tone, editorial DNA, and subject world so existing subscribers feel instant continuity.\n"
                f"2. Directly answer an unanswered question, debate, or 'Part 2' request surfaced in top_comments (or expand the highest-stakes mystery if comments were few).\n"
                f"3. MUST BE STRONGER THAN PART 1: design an even punchier <2.5s escalation_hook (<=14 words) that creates stronger tension/payoff than Part 1's hook.\n"
                f"4. Produce up to {limit} strict JSON sequel pitches matching SequelPitchesOutput.\n"
            )
            res = llm.generate(
                prompt=prompt,
                system_instruction="You are a master YouTube Shorts strategist designing high-retention Part 2 sequels that outperform Part 1.",
                response_schema=SequelPitchesOutput,
            )
            raw_sequels = (
                res.parsed_json.get("sequels", [])
                if isinstance(res.parsed_json, dict)
                else []
            )
            if not raw_sequels:
                # Deterministic escalated Part-2 fallback if model returns prose or mock generic JSON
                raw_sequels = [
                    {
                        "parent_title": cv["title"],
                        "title": f"{cv['title'][:46]}: What Happened Next",
                        "topic": f"Part 2 aftermath & unanswered evidence from {cv['title']}",
                        "editorial_angle": f"Escalate Part 1 with newly uncovered records and answer viewer debate: {(cv['top_comments'][0] if cv['top_comments'] else 'what happened afterward')[:120]}",
                        "escalation_hook": f"You asked what happened next in {cv['title'][:28]} — the real answer is darker.",
                        "viewer_question_addressed": (cv["top_comments"][0] if cv["top_comments"] else "Viewer aftermath curiosity")[:180],
                        "audience_interest_score": 92.0,
                    }
                    for cv in comments_by_video[:limit]
                ]

            created_ideas: list[ContentIdea] = []
            parent_lookup = {v["title"].lower(): v for v in comments_by_video}
            for item in raw_sequels[:limit]:
                parent_meta = parent_lookup.get(str(item.get("parent_title", "")).lower()) or comments_by_video[0]
                idea = ContentIdea(
                    owner_user_id=owner_user_id,
                    channel_id=channel.id,
                    title=str(item.get("title", "Part 2 Follow-Up"))[:180],
                    topic=str(item.get("topic", parent_meta["title"])).strip(),
                    editorial_angle=str(item.get("editorial_angle", "")).strip(),
                    source_type="sequel_comment_mined",
                    status="draft",
                    audience_interest_score=item.get("audience_interest_score", 90.0),
                    brief={
                        "sequel_to_production_id": parent_meta["production_id"],
                        "parent_title": parent_meta["title"],
                        "parent_views": parent_meta.get("views", 0),
                        "parent_hook": parent_meta.get("hook", ""),
                        "escalation_hook": str(item.get("escalation_hook", "")).strip(),
                        "viewer_question_addressed": str(item.get("viewer_question_addressed", "")).strip(),
                        "recommended_publish_slot": peak_slots[0] if peak_slots else None,
                        "channel_tone": channel.brand_voice_tone,
                    },
                )
                self.db.add(idea)
                created_ideas.append(idea)

            self.db.add(
                AuditLog(
                    owner_user_id=owner_user_id,
                    actor="ai_worker",
                    action="sequel_comments_mined",
                    resource_type="channel",
                    resource_id=str(channel.id),
                    details={"ideas_created": len(created_ideas), "comments_scanned": total_comments_scanned},
                )
            )
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"ideas_created": len(created_ideas), "comments_scanned": total_comments_scanned}
            self.db.commit()
            for idea in created_ideas:
                self.db.refresh(idea)
            return {
                "comments_scanned": total_comments_scanned,
                "videos_analyzed": len(comments_by_video),
                "recommended_peak_slot": peak_slots[0] if peak_slots else None,
                "ideas": [
                    {
                        "id": str(i.id),
                        "title": i.title,
                        "topic": i.topic,
                        "editorial_angle": i.editorial_angle,
                        "audience_interest_score": float(i.audience_interest_score or 0),
                        "brief": i.brief,
                    }
                    for i in created_ideas
                ],
            }
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
