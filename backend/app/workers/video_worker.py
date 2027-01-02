"""Video & Image Generation Worker: budget-gated scene generation, retries, and asset preservation."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import BudgetExceededError
from app.core.formats import resolve_production_format
from app.cost.engine import CostEngine
from app.db.models import (
    AgentRun,
    AssetRights,
    ChannelProfile,
    GenerationJob,
    MediaAsset,
    Production,
    ProductionScene,
    ResearchSource,
)
from app.providers.factory import get_image_provider, get_video_provider
from app.providers.storage_r2 import get_storage_provider


class VideoGenerationWorker:
    """Generates scene visuals safely: preserves completed sibling scenes and checks budgets pre-flight."""

    worker_name = "video_generation_worker"

    def __init__(self, db: Session, settings: Settings | None = None, use_mock: bool = False):
        self.db = db
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.storage = get_storage_provider(self.settings)

    def _create_ai_rights_record(self, owner_user_id, provider: str, model: str) -> AssetRights:
        rights = AssetRights(
            owner_user_id=owner_user_id,
            source_type="ai_generated",
            licensor_name=provider,
            license_name=f"Generated via {provider} ({model}) under owner account terms",
            commercial_use_allowed=True,
            verified_by_owner=True,
            notes="Synthetic media disclosure assessment required before YouTube upload.",
        )
        self.db.add(rights)
        self.db.flush()
        return rights

    def generate_scene_asset(
        self,
        production: Production,
        scene: ProductionScene,
        is_regen: bool = False,
        entity_queries: list[str] | None = None,
        exclude_urls: set[str] | None = None,
    ) -> MediaAsset:
        """Generate or regenerate a single scene without disturbing other completed scenes."""
        cost_engine = CostEngine(self.db, self.settings)
        budget = cost_engine.get_or_create_budget_settings(production.owner_user_id)

        if is_regen and scene.regen_count >= budget.max_regens_per_scene:
            raise BudgetExceededError(
                f"Scene {scene.scene_number} reached max regenerations ({budget.max_regens_per_scene})."
            )

        # Skip already-ready scene unless explicitly regenerating
        if not is_regen and scene.status == "ready" and scene.selected_asset_id is not None:
            existing = self.db.get(MediaAsset, scene.selected_asset_id)
            if existing is not None:
                return existing

        # Decide whether scene uses video generation or image/graphic generation
        use_video = scene.visual_type == "ai_video"
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="MEDIA_GENERATION",
            status="running",
            input_summary={"scene_number": scene.scene_number, "visual_type": scene.visual_type, "is_regen": is_regen},
        )
        self.db.add(run)
        scene.status = "generating"
        self.db.commit()

        try:
            fmt = resolve_production_format(production)
            # DB BudgetSettings is the single runtime source of truth for paid media toggles
            channel = self.db.get(ChannelProfile, production.channel_id) if production.channel_id else None
            vp = (channel.default_voice_profile or {}) if channel else {}
            configured_mode = str(vp.get("visual_source_mode") or "").strip().lower()
            if configured_mode not in {"original_ai_only", "stock_archive"}:
                configured_mode = "original_ai_only" if self.settings.original_visuals_only else "stock_archive"

            from app.workers.visual_director import is_vox_channel, is_voxel_channel
            from app.workers.niche_blueprint import get_channel_niche_blueprint

            blueprint = get_channel_niche_blueprint(channel) if channel else {"visual_style": {}}
            vox_mode = (is_vox_channel(channel) if channel else False) or bool(blueprint.get("visual_style", {}).get("is_vox"))
            voxel_mode = (not vox_mode) and (
                (is_voxel_channel(channel) if channel else False) or bool(blueprint.get("visual_style", {}).get("is_voxel"))
            )

            video_enabled = bool(budget.video_generation_enabled and budget.allow_paid_api_calls)
            image_enabled = bool(budget.image_generation_enabled and budget.allow_paid_api_calls)
            use_original_ai = (
                not self.use_mock
                and configured_mode == "original_ai_only"
                and not (use_video and video_enabled)
                and not (not use_video and image_enabled)
            )
            use_free_fallback = (
                not use_original_ai
                and not self.use_mock
                and (
                    (use_video and not video_enabled and self.settings.free_media_enabled)
                    or (not use_video and not image_enabled and self.settings.free_media_enabled)
                )
            )

            alignment: dict | None = None
            if use_original_ai:
                from app.cost.hooks import ProviderCostHooks
                from app.providers.cloudflare_creds import get_cloudflare_credentials
                from app.providers.free_media import derive_viewer_card_headline
                from app.providers.original_visuals import OriginalVisualGenerator
                from app.workers.visual_matcher import evaluate_clip_narration_alignment, extract_keyframe_bytes

                # Pre-flight original visual generation BEFORE invoking any external API/LLM
                preflight_provider = "procedural_vox_svg" if self.use_mock else "gemini_vox_svg"
                preflight_model = "procedural-motion-v2" if self.use_mock else "gemini-animated-motion-v2"
                cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=preflight_provider,
                    model=preflight_model,
                    operation_type="image_generation",
                    expected_units=1,
                    production_id=production.id,
                    is_mock=self.use_mock,
                )
                svg_llm_hooks = ProviderCostHooks(
                    db=self.db,
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    operation_type="text_generation",
                    expected_units=2.0,
                    scope=f"svg_scene_{scene.scene_number}",
                    is_mock=self.use_mock,
                    record_ledger=True,
                )

                cf_creds = get_cloudflare_credentials(self.db, production.owner_user_id, self.settings)
                orig_gen = OriginalVisualGenerator(
                    settings=self.settings,
                    use_mock=self.use_mock,
                    cloudflare_account_id=cf_creds["account_id"],
                    cloudflare_api_token=cf_creds["ai_api_token"],
                    llm_cost_hooks=svg_llm_hooks,
                )
                clean_headline = derive_viewer_card_headline(
                    on_screen_text=scene.on_screen_text,
                    narration_segment=scene.narration_segment,
                    fallback=production.title,
                )
                scene_dur = float(scene.duration_sec or 4.5)
                pal_colors = blueprint.get("palette_colors") or {}
                anim_preset = str(blueprint.get("animation_preset") or "editorial_cutout")
                style_notes = str(blueprint.get("visual_treatment_notes") or blueprint.get("style_summary") or "")
                ref_style = str(blueprint.get("reference_style") or "")
                from app.providers.original_visuals import resolve_locked_palette_theme

                expected_theme, *_ = resolve_locked_palette_theme(
                    pal_colors, style_notes=style_notes, reference_style=ref_style
                )
                ch_niche = str(channel.niche or "") if channel else ""
                ch_style_guide = str(channel.visual_style_guide or "") if channel else ""

                res_orig = orig_gen.generate_visual_for_scene(
                    narration_segment=scene.narration_segment,
                    visual_description=scene.visual_description,
                    generation_prompt=scene.generation_prompt,
                    visual_type=scene.visual_type,
                    headline=clean_headline,
                    topic=production.title or production.working_topic,
                    scene_index=scene.scene_number - 1,
                    duration_sec=scene_dur,
                    vox_mode=vox_mode,
                    voxel_mode=voxel_mode,
                    seed_offset=scene.regen_count + (1 if is_regen else 0),
                    palette_colors=pal_colors,
                    animation_preset=anim_preset,
                    style_notes=style_notes,
                    reference_style=ref_style,
                    animate_to_mp4=True,
                    width=fmt.width,
                    height=fmt.height,
                )
                if res_orig.preview_image_bytes:
                    frame_probe = (res_orig.preview_image_bytes, "image/png")
                else:
                    frame_probe = extract_keyframe_bytes(
                        media_bytes=res_orig.media_bytes,
                        mime_type=res_orig.mime_type,
                        ffmpeg_bin=self.settings.ffmpeg_bin,
                    )
                alignment = evaluate_clip_narration_alignment(
                    image_bytes=frame_probe[0] if frame_probe else None,
                    mime_type=frame_probe[1] if frame_probe else res_orig.mime_type,
                    narration_segment=scene.narration_segment,
                    visual_description=scene.visual_description,
                    provider_name=res_orig.provider,
                    channel_niche=ch_niche,
                    visual_style_guide=ch_style_guide,
                    expected_palette_theme=expected_theme,
                    settings=self.settings,
                    use_mock=self.use_mock,
                    db=self.db,
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                )
                needs_heal = (
                    not alignment.get("aligned", True)
                    and (
                        alignment.get("match_score", 100) < 62
                        or not alignment.get("style_consistent", True)
                        or bool(alignment.get("visual_defects"))
                    )
                )
                if not self.use_mock and needs_heal:
                    reason_hint = str(alignment.get("reason") or "Match the exact spoken line visually.")
                    defect_hint = ", ".join(alignment.get("visual_defects") or [])
                    combined_hint = f"Fix alignment/style issue: {reason_hint}" + (f" (Avoid: {defect_hint})" if defect_hint else "")
                    alt_orig = orig_gen.generate_visual_for_scene(
                        narration_segment=scene.narration_segment,
                        visual_description=scene.visual_description,
                        generation_prompt=scene.generation_prompt,
                        visual_type=scene.visual_type,
                        headline=clean_headline,
                        topic=production.title or production.working_topic,
                        scene_index=scene.scene_number - 1,
                        duration_sec=scene_dur,
                        vox_mode=vox_mode,
                        voxel_mode=voxel_mode,
                        seed_offset=scene.regen_count + 2,
                        corrective_hint=combined_hint,
                        palette_colors=pal_colors,
                        animation_preset=anim_preset,
                        style_notes=style_notes,
                        reference_style=ref_style,
                        animate_to_mp4=True,
                        width=fmt.width,
                        height=fmt.height,
                    )
                    if alt_orig.preview_image_bytes:
                        alt_probe = (alt_orig.preview_image_bytes, "image/png")
                    else:
                        alt_probe = extract_keyframe_bytes(
                            media_bytes=alt_orig.media_bytes,
                            mime_type=alt_orig.mime_type,
                            ffmpeg_bin=self.settings.ffmpeg_bin,
                        )
                    alt_align = evaluate_clip_narration_alignment(
                        image_bytes=alt_probe[0] if alt_probe else None,
                        mime_type=alt_probe[1] if alt_probe else alt_orig.mime_type,
                        narration_segment=scene.narration_segment,
                        visual_description=scene.visual_description,
                        provider_name=alt_orig.provider,
                        channel_niche=ch_niche,
                        visual_style_guide=ch_style_guide,
                        expected_palette_theme=expected_theme,
                        settings=self.settings,
                        use_mock=self.use_mock,
                        db=self.db,
                        owner_user_id=production.owner_user_id,
                        production_id=production.id,
                    )
                    if alt_align.get("match_score", 0) >= alignment.get("match_score", 0):
                        res_orig = alt_orig
                        alignment = alt_align

                estimate = cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=res_orig.provider,
                    model=res_orig.model,
                    operation_type="image_generation",
                    expected_units=1,
                    production_id=production.id,
                    is_mock=self.use_mock,
                )
                gen_job = GenerationJob(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    scene_id=scene.id,
                    job_kind="video" if res_orig.asset_type == "scene_video" else "image",
                    provider=res_orig.provider,
                    model=res_orig.model,
                    request_payload={
                        "prompt": scene.generation_prompt,
                        "visual_type": scene.visual_type,
                        "mode": "original_ai_only",
                        "animation_preset": anim_preset,
                    },
                    status="completed",
                    attempt_count=1,
                    estimated_cost_usd=Decimal("0.0000"),
                    submitted_at=datetime.now(timezone.utc),
                    completed_at=datetime.now(timezone.utc),
                )
                self.db.add(gen_job)
                self.db.flush()

                ext = res_orig.ext
                asset_type = res_orig.asset_type
                mime = res_orig.mime_type
                raw_bytes = res_orig.media_bytes
                width, height = res_orig.width, res_orig.height
                dur = scene.duration_sec
                usage_units = 1
                unit_type = "image"
                op_type = "image_generation"
                provider_label = res_orig.provider
                model_label = res_orig.model
                rights = AssetRights(
                    owner_user_id=production.owner_user_id,
                    source_type=res_orig.source_type,
                    licensor_name=res_orig.licensor_name,
                    license_name=res_orig.license_name,
                    attribution_required=res_orig.attribution_required,
                    attribution_text=res_orig.attribution_text,
                    commercial_use_allowed=True,
                    verified_by_owner=True,
                    notes="100% original animated zero-stock AI scene clip.",
                )
                self.db.add(rights)
                self.db.flush()
            elif use_free_fallback:
                from app.providers.free_media import FreeMediaProvider, derive_viewer_card_headline
                from app.workers.visual_matcher import evaluate_clip_narration_alignment, extract_keyframe_bytes

                if entity_queries is None:
                    sources = list(
                        self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
                    )
                    entity_queries = [
                        s.title.strip()
                        for s in sources
                        if s.title and not s.title.lower().startswith("list of ")
                    ]

                # Pre-flight stock archive fetch BEFORE hitting external archive APIs
                cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider="ffmpeg_editorial",
                    model="editorial-card-1080x1920",
                    operation_type="stock_media",
                    expected_units=1,
                    production_id=production.id,
                    is_mock=False,
                )
                free_provider = FreeMediaProvider(settings=self.settings)
                clean_headline = derive_viewer_card_headline(
                    on_screen_text=scene.on_screen_text,
                    narration_segment=scene.narration_segment,
                    fallback=production.title,
                )
                res_free = free_provider.fetch_visual_for_scene(
                    prompt=scene.generation_prompt,
                    visual_type=scene.visual_type,
                    headline=clean_headline,
                    fallback_topic=production.title or production.working_topic,
                    scene_index=scene.scene_number - 1,
                    entity_queries=entity_queries,
                    exclude_urls=exclude_urls,
                    narration_segment=scene.narration_segment,
                )
                frame_probe = extract_keyframe_bytes(
                    media_bytes=res_free.media_bytes if res_free.asset_type == "scene_image" else None,
                    mime_type=res_free.mime_type,
                    ffmpeg_bin=self.settings.ffmpeg_bin,
                )
                ch_niche = str(channel.niche or "") if channel else ""
                ch_style_guide = str(channel.visual_style_guide or "") if channel else ""
                alignment = evaluate_clip_narration_alignment(
                    image_bytes=frame_probe[0] if frame_probe else None,
                    mime_type=frame_probe[1] if frame_probe else res_free.mime_type,
                    narration_segment=scene.narration_segment,
                    visual_description=scene.visual_description,
                    provider_name=res_free.provider,
                    channel_niche=ch_niche,
                    visual_style_guide=ch_style_guide,
                    settings=self.settings,
                    use_mock=self.use_mock,
                    db=self.db,
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                )
                # Auto-heal once if Vision detects a mismatched or watermarked image
                if not alignment.get("aligned", True) and res_free.provider != "ffmpeg_editorial":
                    alt = free_provider.fetch_visual_for_scene(
                        prompt=f"{scene.narration_segment} {scene.generation_prompt}",
                        visual_type=scene.visual_type,
                        headline=clean_headline,
                        fallback_topic=production.title or production.working_topic,
                        scene_index=scene.scene_number,
                        entity_queries=entity_queries,
                        exclude_urls=exclude_urls,
                        narration_segment=scene.narration_segment,
                    )
                    if alt.provider != "ffmpeg_editorial" and alt.media_bytes != res_free.media_bytes:
                        alt_probe = extract_keyframe_bytes(
                            media_bytes=alt.media_bytes if alt.asset_type == "scene_image" else None,
                            mime_type=alt.mime_type,
                            ffmpeg_bin=self.settings.ffmpeg_bin,
                        )
                        alt_align = evaluate_clip_narration_alignment(
                            image_bytes=alt_probe[0] if alt_probe else None,
                            mime_type=alt_probe[1] if alt_probe else alt.mime_type,
                            narration_segment=scene.narration_segment,
                            visual_description=scene.visual_description,
                            provider_name=alt.provider,
                            settings=self.settings,
                            use_mock=self.use_mock,
                            db=self.db,
                            owner_user_id=production.owner_user_id,
                            production_id=production.id,
                        )
                        if alt_align.get("match_score", 0) > alignment.get("match_score", 0):
                            res_free = alt
                            alignment = alt_align
                estimate = cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=res_free.provider,
                    model=res_free.model,
                    operation_type="stock_media",
                    expected_units=1,
                    production_id=production.id,
                    is_mock=False,
                )
                gen_job = GenerationJob(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    scene_id=scene.id,
                    job_kind="video" if res_free.asset_type == "stock_video" else "image",
                    provider=res_free.provider,
                    model=res_free.model,
                    request_payload={"prompt": scene.generation_prompt, "visual_type": scene.visual_type, "mode": "zero_cost"},
                    status="completed",
                    attempt_count=1,
                    estimated_cost_usd=Decimal("0.0000"),
                    submitted_at=datetime.now(timezone.utc),
                    completed_at=datetime.now(timezone.utc),
                )
                self.db.add(gen_job)
                self.db.flush()

                ext = res_free.ext
                asset_type = res_free.asset_type
                mime = res_free.mime_type
                raw_bytes = res_free.media_bytes
                width, height = res_free.width, res_free.height
                # Never leave an ai_video scene as a bare static image even in stock_archive mode!
                if use_video and asset_type == "scene_image":
                    from app.providers.original_visuals import animate_raster_to_motion_mp4

                    try:
                        raw_bytes = animate_raster_to_motion_mp4(
                            image_bytes=raw_bytes,
                            ext=ext,
                            narration_segment=scene.narration_segment,
                            headline=clean_headline,
                            duration_sec=float(scene.duration_sec or 4.5),
                            animation_preset=str(blueprint.get("animation_preset") or "editorial_cutout"),
                            accent_hex=str((blueprint.get("palette_colors") or {}).get("accent") or "#FACC15"),
                            ffmpeg_bin=self.settings.ffmpeg_bin,
                            width=fmt.width,
                            height=fmt.height,
                        )
                        asset_type = "scene_video"
                        mime = "video/mp4"
                        ext = "mp4"
                        width, height = fmt.width, fmt.height
                    except Exception:
                        pass
                dur = scene.duration_sec
                usage_units = 1
                unit_type = "free_unit"
                op_type = "stock_media"
                provider_label = res_free.provider
                model_label = res_free.model
                rights = AssetRights(
                    owner_user_id=production.owner_user_id,
                    source_type=res_free.source_type,
                    licensor_name=res_free.licensor_name,
                    license_name=res_free.license_name,
                    license_url=res_free.license_url,
                    attribution_required=res_free.attribution_required,
                    attribution_text=res_free.attribution_text,
                    commercial_use_allowed=True,
                    verified_by_owner=res_free.source_type == "channel_owned",
                    notes="Auto-fetched via $0 zero-card visual media resolver.",
                )
                self.db.add(rights)
                self.db.flush()
                if res_free.attribution_required and res_free.attribution_text:
                    desc = production.proposed_youtube_description or ""
                    if res_free.attribution_text not in desc:
                        production.proposed_youtube_description = f"{desc.rstrip()}\nVisuals: {res_free.attribution_text}".strip()
            elif use_video:
                provider = get_video_provider(
                    settings=self.settings, use_mock=self.use_mock, enabled_override=budget.video_generation_enabled
                )
                duration_int = max(3, min(15, int(round(float(scene.duration_sec)))))
                estimate = cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=provider.provider_name,
                    model=provider.model_name,
                    operation_type="video_generation",
                    expected_units=duration_int,
                    production_id=production.id,
                    is_mock=provider.is_mock,
                )
                gen_job = GenerationJob(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    scene_id=scene.id,
                    job_kind="video",
                    provider=provider.provider_name,
                    model=provider.model_name,
                    request_payload={"prompt": scene.generation_prompt, "duration_sec": duration_int, "aspect_ratio": fmt.aspect_ratio},
                    status="submitted",
                    attempt_count=1,
                    estimated_cost_usd=estimate.estimated_cost_usd,
                    submitted_at=datetime.now(timezone.utc),
                )
                self.db.add(gen_job)
                self.db.flush()

                res = provider.submit_generation(
                    prompt=scene.generation_prompt,
                    duration_sec=duration_int,
                    aspect_ratio=fmt.aspect_ratio,
                    resolution="720p",
                )
                gen_job.external_operation_id = res.external_operation_id

                # Poll async operations cleanly when required
                polls = 0
                while res.status in {"submitted", "polling"} and polls < 12:
                    time.sleep(0.1 if self.use_mock else 5.0)
                    res = provider.poll_generation(res.external_operation_id)
                    polls += 1

                if res.status != "completed" or not res.local_bytes:
                    raise RuntimeError(res.error_message or f"Video generation did not complete (status={res.status}).")

                ext = "mp4"
                asset_type = "scene_video"
                mime = res.mime_type
                raw_bytes = res.local_bytes
                width, height = res.width, res.height
                dur = Decimal(str(res.duration_sec or duration_int))
                usage_units = duration_int
                unit_type = "video_second"
                op_type = "video_generation"
                provider_label = provider.provider_name
                model_label = provider.model_name
                rights = self._create_ai_rights_record(production.owner_user_id, provider_label, model_label)
            else:
                # Image / diagram / map / illustration asset rendered via image adapter (or motion still)
                provider = get_image_provider(
                    settings=self.settings, use_mock=self.use_mock, enabled_override=budget.image_generation_enabled
                )
                estimate = cost_engine.check_preflight_budget(
                    owner_user_id=production.owner_user_id,
                    provider=provider.provider_name,
                    model=provider.model_name,
                    operation_type="image_generation",
                    expected_units=1,
                    production_id=production.id,
                    is_mock=provider.is_mock,
                )
                gen_job = GenerationJob(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    scene_id=scene.id,
                    job_kind="image",
                    provider=provider.provider_name,
                    model=provider.model_name,
                    request_payload={"prompt": scene.generation_prompt, "visual_type": scene.visual_type},
                    status="submitted",
                    attempt_count=1,
                    estimated_cost_usd=estimate.estimated_cost_usd,
                    submitted_at=datetime.now(timezone.utc),
                )
                self.db.add(gen_job)
                self.db.flush()

                res = provider.generate_image(prompt=scene.generation_prompt, aspect_ratio=fmt.aspect_ratio)
                ext = "png"
                asset_type = "scene_image"
                mime = res.mime_type
                raw_bytes = res.image_bytes
                width, height = res.width, res.height
                dur = scene.duration_sec
                usage_units = 1
                unit_type = "image"
                op_type = "image_generation"
                provider_label = provider.provider_name
                model_label = provider.model_name
                rights = self._create_ai_rights_record(production.owner_user_id, provider_label, model_label)

            storage_key = f"productions/{production.id}/scenes/scene_{scene.scene_number}_v{scene.regen_count + 1}.{ext}"
            self.storage.save_bytes(storage_key, raw_bytes, content_type=mime)

            expires_at = datetime.now(timezone.utc) + timedelta(days=self.settings.intermediate_retention_days)
            meta_payload: dict = {}
            if (use_original_ai or use_free_fallback) and alignment is not None:
                meta_payload["visual_alignment"] = alignment
            if use_original_ai:
                meta_payload["visual_origin"] = "original_zero_stock"
            asset = MediaAsset(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                scene_id=scene.id,
                rights_id=rights.id,
                asset_type=asset_type,
                storage_backend=self.storage.backend_name,
                storage_key=storage_key,
                mime_type=mime,
                file_size_bytes=len(raw_bytes),
                duration_sec=dur,
                width=width,
                height=height,
                fps=Decimal("30.00") if asset_type in {"scene_video", "stock_video"} else None,
                codec_video="h264" if asset_type in {"scene_video", "stock_video"} else None,
                sha256=hashlib.sha256(raw_bytes).hexdigest(),
                prompt=scene.generation_prompt,
                provider=provider_label,
                model=model_label,
                is_intermediate=True,
                expires_at=expires_at,
                ffprobe_metadata=meta_payload,
            )
            self.db.add(asset)
            self.db.flush()

            gen_job.status = "completed"
            gen_job.output_asset_id = asset.id
            gen_job.completed_at = datetime.now(timezone.utc)

            scene.selected_asset_id = asset.id
            scene.status = "ready"
            scene.last_error = None
            if is_regen:
                scene.regen_count += 1

            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                generation_job_id=gen_job.id,
                provider=provider_label,
                model=model_label,
                operation_type=op_type,
                usage_units=usage_units,
                unit_type=unit_type,
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=estimate.is_estimated,
            )

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {"asset_id": str(asset.id), "storage_key": storage_key}
            self.db.commit()
            self.db.refresh(asset)
            return asset
        except Exception as exc:
            scene.status = "failed"
            scene.last_error = str(exc)
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise

    def run_for_production(self, production: Production, storyboard_id) -> list[MediaAsset]:
        scenes = list(
            self.db.scalars(
                select(ProductionScene)
                .where(ProductionScene.storyboard_id == storyboard_id)
                .order_by(ProductionScene.scene_number.asc())
            )
        )
        sources = list(
            self.db.scalars(select(ResearchSource).where(ResearchSource.production_id == production.id))
        )
        entity_queries = [
            s.title.strip()
            for s in sources
            if s.title and not s.title.lower().startswith("list of ")
        ]
        used_urls: set[str] = set()
        assets: list[MediaAsset] = []
        for scene in scenes:
            assets.append(
                self.generate_scene_asset(
                    production,
                    scene,
                    is_regen=False,
                    entity_queries=entity_queries,
                    exclude_urls=used_urls,
                )
            )

        # Sibling-visual safety net: never leave any scene as a lazy text-only card if real media exists!
        if not self.use_mock:
            real_siblings = [
                a for a in assets if a is not None and a.provider != "ffmpeg_editorial" and a.asset_type in {"scene_image", "stock_video"}
            ]
            if real_siblings:
                from pathlib import Path

                for idx, (scene, asset) in enumerate(zip(scenes, assets)):
                    if asset is not None and asset.provider != "ffmpeg_editorial":
                        continue
                    donor = real_siblings[idx % len(real_siblings)]
                    donor_path = Path(self.storage.get_local_path(donor.storage_key))
                    if not donor_path.exists() or donor_path.stat().st_size < 1024:
                        continue
                    # Alternate camera direction so reused sibling frame feels intentionally re-framed
                    alt_motions = ("zoom_out", "pan_left", "tilt_up", "pan_right")
                    if scene.camera_direction == alt_motions[idx % len(alt_motions)]:
                        scene.camera_direction = alt_motions[(idx + 1) % len(alt_motions)]
                    ext = "mp4" if donor.mime_type == "video/mp4" else ("png" if "png" in donor.mime_type else "jpg")
                    donor_rights = self.db.get(AssetRights, donor.rights_id)
                    replaced = self.bind_custom_scene_media(
                        production,
                        scene,
                        raw_bytes=donor_path.read_bytes(),
                        asset_type=donor.asset_type,
                        mime_type=donor.mime_type,
                        ext=ext,
                        width=int(donor.width or 1080),
                        height=int(donor.height or 1920),
                        provider_label=donor.provider,
                        model_label=f"{donor.model or 'archive'}_reframed",
                        source_type=(donor_rights.source_type if donor_rights else "public_domain"),
                        licensor_name=(donor_rights.licensor_name if donor_rights else donor.provider),
                        license_name=(donor_rights.license_name if donor_rights else "Cleared sibling visual"),
                        license_url=(donor_rights.license_url if donor_rights else None),
                        attribution_required=bool(donor_rights.attribution_required if donor_rights else False),
                        attribution_text=(donor_rights.attribution_text if donor_rights else None),
                        verified_by_owner=True,
                    )
                    assets[idx] = replaced
        return assets

    def bind_custom_scene_media(
        self,
        production: Production,
        scene: ProductionScene,
        *,
        raw_bytes: bytes,
        asset_type: str,
        mime_type: str,
        ext: str,
        width: int,
        height: int,
        provider_label: str,
        model_label: str,
        source_type: str,
        licensor_name: str,
        license_name: str,
        license_url: str | None = None,
        attribution_required: bool = False,
        attribution_text: str | None = None,
        verified_by_owner: bool = True,
    ) -> MediaAsset:
        """Bind a user-selected candidate or custom uploaded image/video onto a scene and evaluate alignment."""
        from app.workers.visual_matcher import evaluate_clip_narration_alignment, extract_keyframe_bytes

        rights = AssetRights(
            owner_user_id=production.owner_user_id,
            source_type=source_type,
            licensor_name=licensor_name,
            license_name=license_name,
            license_url=license_url,
            attribution_required=attribution_required,
            attribution_text=attribution_text,
            commercial_use_allowed=True,
            verified_by_owner=verified_by_owner,
        )
        self.db.add(rights)
        self.db.flush()

        digest = hashlib.sha256(raw_bytes).hexdigest()
        storage_key = f"productions/{production.id}/scenes/scene_{scene.scene_number}_custom_{digest[:10]}.{ext}"
        self.storage.save_bytes(storage_key, raw_bytes, content_type=mime_type)
        local_path = self.storage.get_local_path(storage_key)

        from pathlib import Path

        frame_probe = extract_keyframe_bytes(
            media_bytes=raw_bytes if asset_type == "scene_image" else None,
            media_path=Path(local_path),
            mime_type=mime_type,
            ffmpeg_bin=self.settings.ffmpeg_bin,
        )
        alignment = evaluate_clip_narration_alignment(
            image_bytes=frame_probe[0] if frame_probe else None,
            mime_type=frame_probe[1] if frame_probe else mime_type,
            narration_segment=scene.narration_segment,
            visual_description=scene.visual_description,
            provider_name=provider_label,
            settings=self.settings,
            use_mock=self.use_mock,
            db=self.db,
            owner_user_id=production.owner_user_id,
            production_id=production.id,
        )

        if attribution_required and attribution_text:
            desc = production.proposed_youtube_description or ""
            if attribution_text not in desc:
                production.proposed_youtube_description = f"{desc.rstrip()}\nVisuals: {attribution_text}".strip()

        asset = MediaAsset(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            scene_id=scene.id,
            rights_id=rights.id,
            asset_type=asset_type,
            storage_backend=self.storage.backend_name,
            storage_key=storage_key,
            mime_type=mime_type,
            file_size_bytes=len(raw_bytes),
            duration_sec=scene.duration_sec,
            width=width,
            height=height,
            sha256=digest,
            prompt=scene.generation_prompt,
            provider=provider_label,
            model=model_label,
            is_intermediate=True,
            expires_at=datetime.now(timezone.utc) + timedelta(days=self.settings.intermediate_retention_days),
            ffprobe_metadata={"visual_alignment": alignment},
        )
        self.db.add(asset)
        self.db.flush()
        scene.selected_asset_id = asset.id
        scene.status = "ready"
        scene.last_error = None
        self.db.commit()
        self.db.refresh(asset)
        return asset
