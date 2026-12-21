"""Content Director worker: topic ideation, historical deduplication, and production briefs."""

import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, ChannelProfile, ContentIdea, Production
from app.providers.factory import get_llm_provider


class ContentDirectorWorker:
    """Generates and evaluates candidate Shorts topics without inventing a hardcoded niche."""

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

        llm = get_llm_provider(use_mock=self.use_mock)
        cost_engine = CostEngine(self.db)
        estimate = cost_engine.check_preflight_budget(
            owner_user_id=owner_user_id,
            provider=llm.provider_name,
            model=llm.model_name,
            operation_type="text_generation",
            expected_units=1.5,
            is_mock=llm.is_mock,
        )

        run = AgentRun(
            owner_user_id=owner_user_id,
            worker_name=self.worker_name,
            stage="IDEATION",
            provider=llm.provider_name,
            model=llm.model_name,
            status="running",
            input_summary={"channel": channel.channel_name, "niche": channel.niche, "seed_theme": seed_theme},
        )
        self.db.add(run)
        self.db.commit()

        prompt = (
            f"TASK: topic_suggestions\n"
            f"Channel: {channel.channel_name}\n"
            f"Niche: {channel.niche}\n"
            f"Target audience: {channel.target_audience}\n"
            f"Editorial direction: {channel.editorial_direction}\n"
            f"Seed theme: {seed_theme or 'Any high-craft topic matching channel niche'}\n"
            f"Avoid repeating previous titles/ideas: {existing_titles + existing_ideas}\n"
            f"Return JSON object {{'ideas': [{{'title': str, 'topic': str, 'editorial_angle': str, 'audience_interest_score': number}}]}} "
            f"with up to {count} original YouTube Shorts ideas."
        )

        try:
            result = llm.generate(
                prompt=prompt,
                system_instruction="You are a senior editorial director for original short-form documentaries and explainers.",
                response_schema={"type": "object"},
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
                    },
                )
                self.db.add(idea)
                created.append(idea)

            total_k_tokens = max(0.1, (result.input_tokens + result.output_tokens) / 1000.0)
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
            run.output_summary = {"ideas_created": len(created)}
            self.db.commit()
            for idea in created:
                self.db.refresh(idea)
            return created
        except Exception as exc:
            run.status = "failed"
            run.error_message = str(exc)
            self.db.commit()
            raise
