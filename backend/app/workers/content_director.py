"""Content Director worker: analytics-informed topic ideation, deduplication, and production briefs."""

import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, ChannelProfile, ContentIdea, Production
from app.providers.factory import get_llm_provider
from app.schemas.llm_outputs import TopicSuggestionsOutput
from app.youtube.algorithm_intel import ChannelAlgorithmAdvisor
from app.youtube.analytics import YouTubeAnalyticsService


class ContentDirectorWorker:
    """Generates and evaluates original Shorts topics informed by channel analytics without cloning past uploads."""

    worker_name = "content_director"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def suggest_topics(
        self,
        owner_user_id: UUID,
        channel: ChannelProfile,
        seed_theme: str = "",
        count: int = 3,
    ) -> list[ContentIdea]:
        existing_titles = list(
            self.db.scalars(
                select(Production.title)
                .where(Production.owner_user_id == owner_user_id)
                .order_by(Production.created_at.desc())
                .limit(25)
            )
        )
        existing_ideas = list(
            self.db.scalars(
                select(ContentIdea.title)
                .where(ContentIdea.owner_user_id == owner_user_id)
                .order_by(ContentIdea.created_at.desc())
                .limit(25)
            )
        )

        perf_summary = YouTubeAnalyticsService(self.db).get_channel_performance_summary(owner_user_id)
        dna = ChannelAlgorithmAdvisor(self.db, use_mock=self.use_mock).analyze_channel_dna(owner_user_id)
        try:
            from app.workers.trend_scanner import fetch_trending_news_sources

            live_trends = fetch_trending_news_sources(
                seed_theme.strip() or channel.niche,
                limit=4,
                use_mock=self.use_mock,
            )
        except Exception:
            live_trends = []

        from app.cost.hooks import ProviderCostHooks

        cost_engine = CostEngine(self.db)
        llm_hooks = ProviderCostHooks(
            db=self.db,
            owner_user_id=owner_user_id,
            operation_type="text_generation",
            expected_units=1.5,
            scope="content_director",
            is_mock=self.use_mock,
            record_ledger=True,
        )
        llm = get_llm_provider(use_mock=self.use_mock, cost_hooks=llm_hooks)
        estimate = (
            cost_engine.check_preflight_budget(
                owner_user_id=owner_user_id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                expected_units=1.5,
                is_mock=True,
            )
            if llm.is_mock
            else None
        )

        run = AgentRun(
            owner_user_id=owner_user_id,
            worker_name=self.worker_name,
            stage="IDEATION",
            provider=llm.provider_name,
            model=llm.model_name,
            status="running",
            input_summary={
                "channel": channel.channel_name,
                "niche": channel.niche,
                "seed_theme": seed_theme,
                "analytics_feedback_active": perf_summary["has_data"],
            },
        )
        self.db.add(run)
        self.db.commit()

        perf_block = ""
        if perf_summary["has_data"]:
            perf_block = (
                f"\nCHANNEL PERFORMANCE & ALGORITHM DNA (use for hook/framing calibration ONLY — NEVER clone or repeat topics):\n"
                f"Summary: {perf_summary['insights']}\n"
                f"Format DNA: {dna['summary']}\n"
                f"Top Performers: {json.dumps(perf_summary['top_performers'][:3])}\n"
                f"Underperformers: {json.dumps(perf_summary['underperformers'][:2])}\n"
            )

        trends_block = ""
        if live_trends:
            trends_block = (
                f"\nLIVE NEWS & CURRENT TRENDS MATCHING NICHE (use fresh angles when relevant):\n"
                f"{json.dumps([{'title': t['title'], 'publisher': t['publisher'], 'published_at': t.get('published_at')} for t in live_trends])}\n"
            )

        prompt = (
            f"TASK: topic_suggestions\n"
            f"Channel: {channel.channel_name}\n"
            f"Niche: {channel.niche}\n"
            f"Target audience: {channel.target_audience}\n"
            f"Editorial direction: {channel.editorial_direction}\n"
            f"Brand voice tone: {channel.brand_voice_tone}\n"
            f"Target Short duration: {channel.default_duration_target_sec} seconds\n"
            f"Seed theme: {seed_theme or 'Any high-craft, verifiable topic matching the channel niche'}\n"
            f"{trends_block}"
            f"{perf_block}"
            f"STRICT DEDUPLICATION — Do NOT repeat, reword, or superficially remix any of these prior titles/ideas:\n"
            f"{json.dumps((existing_titles + existing_ideas)[:40])}\n\n"
            f"REQUIREMENTS:\n"
            f"1. Propose exactly {count} original, researchable YouTube Shorts ideas rooted in real documented events, science, history, or verifiable records.\n"
            f"2. Each title must be crisp, curiosity-driven, under 70 characters, and free of clickbait spam.\n"
            f"3. Each editorial_angle must specify the unique investigative lens that makes this Short stand apart.\n"
            f"4. Return strict JSON matching schema: "
            f'{{"ideas": [{{"title": str, "topic": str, "editorial_angle": str, "audience_interest_score": number}}]}}.'
        )

        try:
            result = llm.generate(
                prompt=prompt,
                system_instruction=(
                    "You are a senior editorial director for original short-form documentaries and explainers. "
                    "Prioritize factual verifiability, originality, and high viewer retention over mass-produced templates."
                ),
                response_schema=TopicSuggestionsOutput,
            )
            data = result.parsed_json if isinstance(result.parsed_json, dict) else json.loads(result.text)
            raw_ideas = data.get("ideas", [])[:count]

            created: list[ContentIdea] = []
            for item in raw_ideas:
                idea = ContentIdea(
                    owner_user_id=owner_user_id,
                    channel_id=channel.id,
                    title=str(item.get("title", "Untitled Topic")).strip(),
                    topic=str(item.get("topic", seed_theme or channel.niche)).strip(),
                    editorial_angle=str(item.get("editorial_angle", "")).strip(),
                    source_type="ai_suggested",
                    status="draft",
                    audience_interest_score=item.get("audience_interest_score", 75.0),
                    brief={
                        "channel_niche": channel.niche,
                        "target_duration_sec": channel.default_duration_target_sec,
                        "tone": channel.brand_voice_tone,
                        "analytics_informed": perf_summary["has_data"],
                    },
                )
                self.db.add(idea)
                created.append(idea)

            total_k_tokens = max(0.1, (result.input_tokens + result.output_tokens) / 1000.0)
            if llm.is_mock and estimate is not None:
                cost_engine.record_usage(
                    owner_user_id=owner_user_id,
                    provider=llm.provider_name,
                    model=llm.model_name,
                    operation_type="text_generation",
                    usage_units=total_k_tokens,
                    unit_type="1k_tokens",
                    estimated_cost_usd=estimate.estimated_cost_usd,
                    credit_bucket=estimate.credit_bucket,
                    is_estimated=True,
                )

            run.status = "completed"
            run.output_summary = {
                "ideas_created": len(created),
                "analytics_feedback_used": perf_summary["has_data"],
            }
            self.db.commit()
            for idea in created:
                self.db.refresh(idea)
            return created
        except Exception as exc:
            run.status = "failed"
            run.error_message = str(exc)
            self.db.commit()
            raise
