"""Visual Director worker: translates scripts & beats into 9:16 safe-zone storyboards synced to FFmpeg presets."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.formats import get_format_profile
from app.cost.engine import CostEngine
from app.db.models import AgentRun, ChannelProfile, Production, ProductionScene, ScriptVersion, Storyboard
from app.providers.factory import get_llm_provider
from app.schemas.llm_outputs import StoryboardOutput
from app.workers.niche_blueprint import get_channel_niche_blueprint

SUPPORTED_VISUAL_TYPES = {
    "ai_video",
    "ai_image",
    "licensed_stock",
    "animated_map",
    "motion_graphic",
    "data_viz",
    "historical_illustration",
}

SUPPORTED_CAMERA_DIRECTIONS = {"zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up", "static"}
SUPPORTED_TRANSITIONS = {"cut", "crossfade", "fade", "slide_left", "slide_right", "wipe_left", "fade_black"}

VOXEL_STYLE_SUFFIX = (
    "3D isometric voxel art diorama, crisp cubic blocks, vibrant stylized miniature world, "
    "soft global illumination, center-framed vertical 9:16 composition, no text, no watermarks"
)


def is_vox_channel(channel: ChannelProfile) -> bool:
    """Detect Vox-style investigative editorial animation (strictly excluding 3D voxel blocks)."""
    combined = f"{channel.niche or ''} {channel.visual_style_guide or ''} {channel.editorial_direction or ''}".lower()
    has_vox = bool(re.search(r"\bvox\b", combined)) or any(
        tok in combined for tok in ("visual journalism", "explainer journalism", "investigative explainer", "map explainer")
    )
    has_voxel = any(tok in combined for tok in ("voxel", "3d block", "magicavoxel"))
    return has_vox and not has_voxel


def is_voxel_channel(channel: ChannelProfile) -> bool:
    """Detect whether the configured channel uses 3D voxel block art."""
    combined = f"{channel.niche or ''} {channel.visual_style_guide or ''} {channel.editorial_direction or ''}".lower()
    return any(tok in combined for tok in ("voxel", "3d block", "minecraft-style", "isometric block"))


def ensure_voxel_generation_prompt(prompt: str) -> str:
    """Ensure every scene prompt carries explicit 3D isometric voxel art framing."""
    clean = (prompt or "").strip()
    if "voxel" in clean.lower():
        return clean
    return f"{clean}. {VOXEL_STYLE_SUFFIX}" if clean else VOXEL_STYLE_SUFFIX


class VisualDirectorWorker:
    """Builds executable 9:16 storyboards with 3-7s cuts, safe-zone composition, and FFmpeg-aligned motion presets."""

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
            from app.cost.hooks import ProviderCostHooks

            cost_engine = CostEngine(self.db)
            llm_hooks = ProviderCostHooks(
                db=self.db,
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                operation_type="text_generation",
                expected_units=1.8,
                scope="visual_director",
                is_mock=self.use_mock,
                record_ledger=True,
            )
            llm = get_llm_provider(use_mock=self.use_mock, cost_hooks=llm_hooks)
            run.provider = llm.provider_name
            run.model = llm.model_name
            estimate = (
                cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=llm.provider_name,
                    model=llm.model_name,
                    operation_type="text_generation",
                    expected_units=1.8,
                    production_id=production.id,
                    is_mock=True,
                )
                if llm.is_mock
                else None
            )

            blueprint = get_channel_niche_blueprint(channel)
            pacing = blueprint["pacing_profile"]
            avg_scene_sec = float(pacing.get("avg_scene_duration_sec", 5.5) or 5.5)
            preferred_transitions = pacing.get("preferred_transitions") or sorted(SUPPORTED_TRANSITIONS)
            preferred_motions = pacing.get("preferred_motions") or sorted(SUPPORTED_CAMERA_DIRECTIONS)
            cut_style = pacing.get("cut_style", "kinetic_slides")

            fmt = get_format_profile(getattr(production, "output_format", "shorts_9x16"))
            target_dur = int(production.target_duration_sec or fmt.default_duration_sec)
            target_scenes = max(fmt.min_scenes, min(fmt.max_scenes, round(target_dur / max(2.6, avg_scene_sec))))
            vox_mode = is_vox_channel(channel) or bool(blueprint["visual_style"].get("is_vox"))
            voxel_mode = (not vox_mode) and (is_voxel_channel(channel) or bool(blueprint["visual_style"].get("is_voxel")))
            if vox_mode:
                visual_directive = (
                    "3. VOX INVESTIGATIVE EXPLAINER MODE (100% ORIGINAL ANIMATED MOTION — NO STOCK): Every scene MUST describe a concrete, "
                    "multi-layer custom animated illustration, cutaway diagram, editorial map, comparative chart, or stylized visual metaphor "
                    "for that exact spoken narration line. Cycle visual_type across ['motion_graphic', 'animated_map', 'data_viz', "
                    "'historical_illustration', 'ai_video'] so every scene renders as a lively animated clip with varied treatments. "
                    "Include a punchy 2-5 word journalistic on_screen_text callout on key beats."
                )
            elif voxel_mode:
                visual_directive = (
                    "3. VOXEL ANIMATION MODE: This channel produces 3D VOXEL ANIMATED Shorts. "
                    "Set visual_type='ai_video' for EVERY scene and craft every generation_prompt as a vivid 3D isometric voxel art diorama "
                    "(crisp cubic blocks, stylized miniature lighting, expressive voxel characters/props, center-framed 9:16 composition, no text, no watermarks)."
                )
            else:
                ref_style_note = (
                    f" Replicate aesthetic '{blueprint.get('reference_style') or blueprint.get('detected_category')}' "
                    f"({blueprint.get('visual_treatment_notes') or ''})."
                )
                visual_directive = (
                    f"3. VISUAL DIVERSITY (100% ORIGINAL ANIMATED SCENES): Mix visual_type values across {sorted(SUPPORTED_VISUAL_TYPES)} rather than repeating one style,"
                    f" and describe concrete multi-layer animated scenes, diagrams, maps, or illustrations to generate specifically for each narration line.{ref_style_note}"
                )

            safe_framing_rule = (
                f"2. WIDESCREEN {fmt.aspect_ratio} ({fmt.width}x{fmt.height}) SAFE-ZONE FRAMING: Every generation_prompt must compose the subject "
                f"horizontally across the central safe band (leaving top/bottom margins uncluttered for lower-third subtitles) and include 'no text, no watermarks'.\n"
                if fmt.width > fmt.height
                else f"2. VERTICAL {fmt.aspect_ratio} ({fmt.width}x{fmt.height}) SAFE-ZONE FRAMING: Every generation_prompt must explicitly compose the primary focal subject inside the CENTER VERTICAL THIRD "
                f"(leaving the top 15% and bottom 25% visually uncluttered for Shorts UI & captions) and include 'no text, no watermarks'.\n"
            )
            prompt = (
                f"TASK: storyboard scenes\n"
                f"Format: {fmt.label} ({fmt.aspect_ratio}, {fmt.width}x{fmt.height})\n"
                f"Detected Niche Style: {blueprint['detected_category']} ({cut_style}, ~{avg_scene_sec:.1f}s/cut)\n"
                f"Reference Style to Replicate: {blueprint.get('reference_style') or blueprint['detected_category']}\n"
                f"Animation Style Spec: {blueprint.get('visual_treatment_notes') or blueprint['style_summary']}\n"
                f"Style Palette: {json.dumps(blueprint.get('palette_colors') or {})}\n"
                f"Channel Visual Style Guide: {channel.visual_style_guide or blueprint['visual_style']['visual_style_guide']}\n"
                f"Channel Brand Colors: {json.dumps(channel.brand_colors or {})}\n"
                f"Topic: {production.working_topic}\n"
                f"Target Duration: {target_dur}s (design {target_scenes} crisp visual scenes, ~{avg_scene_sec:.1f} seconds each)\n"
                f"Full Script Narration:\n{script.full_narration}\n"
                f"Planned Scene Allocations:\n{json.dumps(script.scene_allocations or [])}\n"
                f"On-Screen Callouts:\n{json.dumps(script.on_screen_text or [])}\n\n"
                f"STRICT DIRECTIVES:\n"
                f"1. 1:1 NARRATION COVERAGE: Every single sentence of Full Script Narration must appear across the scenes' narration_segment fields in order.\n"
                f"{safe_framing_rule}"
                f"{visual_directive}\n"
                f"4. NICHE-MATCHED CAMERA & TRANSITION ENUMS (mapped directly to our FFmpeg engine):\n"
                f"   - camera_direction MUST be one of {sorted(SUPPORTED_CAMERA_DIRECTIONS)} (prefer {preferred_motions}, alternating consecutive scenes!).\n"
                f"   - transition MUST be one of {sorted(SUPPORTED_TRANSITIONS)} (prefer {preferred_transitions} for '{cut_style}' rhythm).\n"
                f"5. Return strict JSON matching StoryboardOutput: creative_treatment, pacing_notes, and scenes[]."
            )
            result = llm.generate(
                prompt=prompt,
                system_instruction=(
                    f"You are a senior visual director designing cinematic {fmt.aspect_ratio} {fmt.label} storyboards. "
                    "Design varied, visually arresting shots framed cleanly for the target screen format."
                ),
                response_schema=StoryboardOutput,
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
                pacing_notes=str(data.get("pacing_notes", f"Dynamic {fmt.aspect_ratio} pacing")),
                owner_approved=False,
            )
            self.db.add(storyboard)
            self.db.flush()

            scenes: list[ProductionScene] = []
            for idx, item in enumerate(data.get("scenes", []), start=1):
                vtype = "ai_image" if voxel_mode else str(item.get("visual_type", "ai_image"))
                if vtype not in SUPPORTED_VISUAL_TYPES:
                    vtype = "ai_image"
                raw_prompt = str(item.get("generation_prompt", ""))
                gen_prompt = ensure_voxel_generation_prompt(raw_prompt) if voxel_mode else raw_prompt
                cam_dir = str(item.get("camera_direction", "zoom_in")).strip().lower().replace("-", "_")
                if cam_dir not in SUPPORTED_CAMERA_DIRECTIONS:
                    cam_dir = ("zoom_in", "pan_right", "zoom_out", "pan_left", "tilt_up")[(idx - 1) % 5]
                trans = str(item.get("transition", "crossfade")).strip().lower().replace("-", "_")
                if trans not in SUPPORTED_TRANSITIONS:
                    trans = "crossfade"

                scene = ProductionScene(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    storyboard_id=storyboard.id,
                    scene_number=int(item.get("scene_number", idx)),
                    duration_sec=Decimal(str(max(2.0, float(item.get("duration_sec", 5.5))))),
                    narrative_purpose=str(item.get("narrative_purpose", "Story beat")),
                    visual_description=str(item.get("visual_description", "")),
                    generation_prompt=gen_prompt,
                    camera_direction=cam_dir,
                    lighting=str(item.get("lighting", "natural")),
                    aspect_ratio=fmt.aspect_ratio,
                    narration_segment=str(item.get("narration_segment", "")),
                    on_screen_text=item.get("on_screen_text"),
                    transition=trans,
                    visual_type=vtype,
                    status="pending",
                )
                self.db.add(scene)
                scenes.append(scene)

            usage_k_tokens = max(0.1, (result.input_tokens + result.output_tokens) / 1000.0)
            if llm.is_mock and estimate is not None:
                cost_engine.record_usage(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    provider=llm.provider_name,
                    model=llm.model_name,
                    operation_type="text_generation",
                    usage_units=usage_k_tokens,
                    unit_type="1k_tokens",
                    estimated_cost_usd=estimate.estimated_cost_usd,
                    credit_bucket=estimate.credit_bucket,
                    is_estimated=estimate.is_estimated,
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
