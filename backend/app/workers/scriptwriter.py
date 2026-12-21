"""Scriptwriter worker: spoken-word Shorts scripts with versioning and source citations."""

from datetime import datetime, timezone
from decimal import Decimal
import json

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, ChannelProfile, FactualClaim, Production, ResearchSource, ScriptVersion
from app.providers.factory import get_llm_provider


class ScriptwriterWorker:
    """Writes natural spoken-word Shorts scripts (hook, context, development, facts, conclusion)."""

    worker_name = "scriptwriter"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def generate_script(self, production: Production, channel: ChannelProfile, revision_notes: str = "") -> ScriptVersion:
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="SCRIPT_DEVELOPMENT",
            status="running",
            input_summary={"topic": production.working_topic, "revision_notes": revision_notes},
        )
        self.db.add(run)
        self.db.commit()

        try:
            sources = list(
                self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
            )
            claims = list(
                self.db.scalars(select(FactualClaim).where(FactualClaim.production_id == production.id))
            )

            llm = get_llm_provider(use_mock=self.use_mock)
            cost_engine = CostEngine(self.db)
            estimate = cost_engine.check_preflight_budget(
                owner_user_id=production.owner_user_id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                expected_units=1.5,
                production_id=production.id,
                is_mock=llm.is_mock,
            )

            prompt = (
                f"TASK: script narration\n"
                f"Channel: {channel.channel_name} | Tone: {channel.brand_voice_tone}\n"
                f"Topic: {production.working_topic}\n"
                f"Target duration: {production.target_duration_sec} seconds\n"
                f"Verified claims: {[c.claim_text for c in claims if c.verification_status == 'verified']}\n"
                f"Sources: {[s.url for s in sources]}\n"
                f"Owner revision notes: {revision_notes or 'None'}\n"
                "Avoid generic AI intros like 'In today's fast-paced world'. Make every sentence crisp and natural when spoken aloud."
            )
            result = llm.generate(
                prompt=prompt,
                system_instruction="You write tight, natural, human-sounding YouTube Shorts narration.",
                response_schema={"type": "object"},
            )
            data = result.parsed_json if isinstance(result.parsed_json, dict) else json.loads(result.text)

            hook = str(data.get("hook", "")).strip()
            context = str(data.get("context", "")).strip()
            development = str(data.get("development", "")).strip()
            supporting_facts = str(data.get("supporting_facts", "")).strip()
            conclusion = str(data.get("conclusion", "")).strip()
            full_narration = " ".join(p for p in [hook, context, development, supporting_facts, conclusion] if p)

            max_ver = self.db.scalar(
                select(func.coalesce(func.max(ScriptVersion.version_number), 0)).where(
                    ScriptVersion.production_id == production.id
                )
            )
            next_ver = int(max_ver or 0) + 1

            self.db.execute(
                update(ScriptVersion)
                .where(ScriptVersion.production_id == production.id)
                .values(is_active=False)
            )

            scene_allocs = data.get("scene_allocations") or [
                {"beat": "hook", "text": hook, "est_sec": 7},
                {"beat": "context", "text": context, "est_sec": 12},
                {"beat": "development", "text": development, "est_sec": 16},
                {"beat": "supporting_facts", "text": supporting_facts, "est_sec": 10},
                {"beat": "conclusion", "text": conclusion, "est_sec": 8},
            ]

            script = ScriptVersion(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                version_number=next_ver,
                hook=hook,
                context=context,
                development=development,
                supporting_facts=supporting_facts,
                conclusion=conclusion,
                full_narration=full_narration,
                scene_allocations=scene_allocs,
                on_screen_text=data.get("on_screen_text", []),
                pronunciation_notes=data.get("pronunciation_notes", {}),
                estimated_duration_sec=Decimal(str(data.get("estimated_duration_sec", production.target_duration_sec))),
                source_references=[s.url for s in sources],
                is_active=True,
                created_by=self.worker_name,
            )
            self.db.add(script)

            # Populate initial proposed metadata if unset
            if not production.proposed_youtube_title:
                production.proposed_youtube_title = production.title[:95]
            if not production.proposed_youtube_description:
                source_lines = "\n".join(f"- {s.title}: {s.url}" for s in sources[:5])
                production.proposed_youtube_description = (
                    f"{hook}\n\nSources:\n{source_lines}" if source_lines else hook
                )

            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                usage_units=1.2,
                unit_type="1k_tokens",
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=True,
            )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"version_number": next_ver, "word_count": len(full_narration.split())}
            self.db.commit()
            self.db.refresh(script)
            return script
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
