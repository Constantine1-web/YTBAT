"""Editorial Intelligence Worker: 100-point originality scorecard preventing repetitive mass content."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, ChannelProfile, FactualClaim, Production, ResearchSource
from app.providers.factory import get_llm_provider

ORIGINALITY_THRESHOLD = 80.0

SCORECARD_WEIGHTS = {
    "original_editorial_angle": 20.0,
    "research_quality": 25.0,
    "original_narration_commentary": 20.0,
    "storytelling": 15.0,
    "visual_audio_treatment": 10.0,
    "distinction_from_previous": 10.0,
}


@dataclass(frozen=True)
class EditorialAssessment:
    total_score: float
    breakdown: dict[str, float]
    verdict: str  # approved | requires_improvement | rejected
    rationale: str
    advisory_label: str = "Internal editorial quality-control score only (not a YouTube monetization guarantee)."


class EditorialIntelligenceWorker:
    """Evaluates originality and research depth against prior channel productions."""

    worker_name = "editorial_intelligence"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def evaluate(self, production: Production, channel: ChannelProfile) -> EditorialAssessment:
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            idea_id=production.idea_id,
            worker_name=self.worker_name,
            stage="EDITORIAL_EVALUATION",
            status="running",
            input_summary={"topic": production.working_topic},
        )
        self.db.add(run)
        self.db.commit()

        try:
            prior_productions = list(
                self.db.scalars(
                    select(Production)
                    .where(
                        Production.owner_user_id == production.owner_user_id,
                        Production.id != production.id,
                    )
                    .order_by(Production.created_at.desc())
                    .limit(20)
                )
            )
            sources = list(
                self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
            )
            claims = list(
                self.db.scalars(select(FactualClaim).where(FactualClaim.production_id == production.id))
            )

            # Deterministic similarity check against prior titles/topics
            topic_words = {w.lower() for w in production.working_topic.split() if len(w) > 3}
            max_overlap = 0.0
            for prev in prior_productions:
                prev_words = {w.lower() for w in prev.working_topic.split() if len(w) > 3}
                if topic_words and prev_words:
                    overlap = len(topic_words & prev_words) / len(topic_words | prev_words)
                    max_overlap = max(max_overlap, overlap)

            llm = get_llm_provider(use_mock=self.use_mock)
            cost_engine = CostEngine(self.db)
            estimate = cost_engine.check_preflight_budget(
                owner_user_id=production.owner_user_id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                expected_units=1.0,
                production_id=production.id,
                is_mock=llm.is_mock,
            )

            prompt = (
                f"TASK: originality scorecard\n"
                f"Channel Niche: {channel.niche}\n"
                f"Editorial Direction: {channel.editorial_direction}\n"
                f"Candidate Title: {production.title}\n"
                f"Candidate Topic: {production.working_topic}\n"
                f"Retrieved Sources Count: {len(sources)}\n"
                f"Verified Claims Count: {sum(1 for c in claims if c.verification_status == 'verified')}\n"
                f"Prior Channel Topics: {[p.working_topic for p in prior_productions[:10]]}\n"
                f"Score strictly on weights {SCORECARD_WEIGHTS} summing to 100."
            )
            result = llm.generate(
                prompt=prompt,
                system_instruction="You are an uncompromising editorial standards board preventing repetitive content.",
                response_schema={"type": "object"},
            )
            parsed = result.parsed_json if isinstance(result.parsed_json, dict) else json.loads(result.text)

            breakdown: dict[str, float] = {}
            for key, max_w in SCORECARD_WEIGHTS.items():
                raw_val = float(parsed.get(key, max_w * 0.8))
                breakdown[key] = round(max(0.0, min(max_w, raw_val)), 2)

            # Enforce deterministic penalties for missing research or high topic overlap
            if len(sources) == 0:
                breakdown["research_quality"] = min(breakdown["research_quality"], 5.0)
            if max_overlap >= 0.70:
                breakdown["distinction_from_previous"] = min(breakdown["distinction_from_previous"], 2.0)

            total = round(sum(breakdown.values()), 2)
            if total >= ORIGINALITY_THRESHOLD:
                verdict = "approved"
            elif total >= 60.0:
                verdict = "requires_improvement"
            else:
                verdict = "rejected"

            rationale = str(parsed.get("rationale", "Evaluated against originality scorecard."))
            if max_overlap >= 0.70:
                rationale += f" High topic overlap ({max_overlap:.0%}) detected with prior channel uploads."

            production.originality_score = Decimal(str(total))
            production.originality_breakdown = breakdown
            production.editorial_verdict = verdict

            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                usage_units=1.0,
                unit_type="1k_tokens",
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=True,
            )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"total_score": total, "verdict": verdict, "breakdown": breakdown}
            self.db.commit()

            return EditorialAssessment(
                total_score=total,
                breakdown=breakdown,
                verdict=verdict,
                rationale=rationale,
            )
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
