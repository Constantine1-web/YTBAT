"""Visual Director worker: translates scripts into heterogeneous scene-by-scene storyboards."""

from datetime import datetime, timezone
from decimal import Decimal
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cost.engine import CostEngine
from app.db.models import AgentRun, ChannelProfile, Production, ProductionScene, ScriptVersion, Storyboard
from app.providers.factory import get_llm_provider

SUPPORTED_VISUAL_TYPES = {
    "ai_video",
    "ai_image",
    "licensed_stock",
    "animated_map",
    "motion_graphic",
    "data_viz",
    "historical_illustration",
}


class VisualDirectorWorker:
    """Builds executable storyboards using diverse visual treatments suited to the story."""

    worker_name = "visual_director"

    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.use_mock = use_mock

    def create_storyboard(
        self,
        production: Production,
        channel: ChannelProfile,
        script: ScriptVersion,
    ) -> tuple[Storyboard, list[ProductionScene]]:
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="STORYBOARD_GENERATION",
            status="running",
            input_summary={"script_version": script.version_number},
        )
        self.db.add(run)
        self.db.commit()

        try:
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
                f"TASK: storyboard scenes\n"
                f"Channel Visual Guide: {channel.visual_style_guide}\n"
                f"Topic: {production.working_topic}\n"
                f"Target duration: {production.target_duration_sec}s\n"
                f"Script Narration: {script.full_narration}\n"
                f"Use varied visual types from {sorted(SUPPORTED_VISUAL_TYPES)} rather than forcing one generic template."
            )
            result = llm.generate(
                prompt=prompt,
                system_instruction="You are a senior visual director designing 9:16 YouTube Shorts storyboards.",
                response_schema={"type": "object"},
            )
            data = result.parsed_json if isinstance(result.parsed_json, dict) else json.loads(result.text)

            max_sb = self.db.scalar(
                select(func.coalesce(func.max(Storyboard.version_number), 0)).where(
                    Storyboard.production_id == production.id
                )
            )
            storyboard = Storyboard(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                script_version_id=script.id,
                version_number=int(max_sb or 0) + 1,
                creative_treatment=str(data.get("creative_treatment", "Documentary visual mix")),
                pacing_notes=str(data.get("pacing_notes", "Dynamic 9:16 pacing")),
                owner_approved=False,
            )
            self.db.add(storyboard)
            self.db.flush()

            scenes: list[ProductionScene] = []
            for idx, item in enumerate(data.get("scenes", []), start=1):
                vtype = str(item.get("visual_type", "ai_image"))
                if vtype not in SUPPORTED_VISUAL_TYPES:
                    vtype = "ai_image"
                scene = ProductionScene(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    storyboard_id=storyboard.id,
                    scene_number=int(item.get("scene_number", idx)),
                    duration_sec=Decimal(str(max(2.0, float(item.get("duration_sec", 6.0))))),
                    narrative_purpose=str(item.get("narrative_purpose", "Story beat")),
                    visual_description=str(item.get("visual_description", "")),
                    generation_prompt=str(item.get("generation_prompt", "")),
                    camera_direction=str(item.get("camera_direction", "static")),
                    lighting=str(item.get("lighting", "natural")),
                    aspect_ratio="9:16",
                    narration_segment=str(item.get("narration_segment", "")),
                    on_screen_text=item.get("on_screen_text"),
                    transition=str(item.get("transition", "cut")),
                    visual_type=vtype,
                    status="pending",
                )
                self.db.add(scene)
                scenes.append(scene)

            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                provider=llm.provider_name,
                model=llm.model_name,
                operation_type="text_generation",
                usage_units=1.3,
                unit_type="1k_tokens",
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=True,
            )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"storyboard_id": str(storyboard.id), "scene_count": len(scenes)}
            self.db.commit()
            self.db.refresh(storyboard)
            for sc in scenes:
                self.db.refresh(sc)
            return storyboard, scenes
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
