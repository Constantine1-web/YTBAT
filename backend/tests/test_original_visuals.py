"""Tests for the 100% Original Zero-Stock AI Visuals Engine (Vox SVG + free FLUX providers)."""

import base64
from decimal import Decimal
import shutil
import uuid
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select

from app.api.v1.productions import classify_visual_source_tier
from app.config import Settings
from app.db.models import (
    AssetRights,
    ChannelProfile,
    MediaAsset,
    Production,
    ProductionScene,
    Storyboard,
    UsageLedger,
)
from app.providers.original_visuals import (
    CloudflareFluxGenerator,
    OriginalVisualGenerator,
    build_procedural_vox_svg,
    rasterize_svg_to_png,
    sanitize_and_validate_svg,
)
from app.workers.video_worker import VideoGenerationWorker


VALID_SAMPLE_SVG = """```svg
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <rect width="1080" height="1920" fill="#EFECE4"/>
  <rect x="120" y="460" width="840" height="860" fill="#FFFFFF" stroke="#18181B" stroke-width="4"/>
  <rect x="180" y="880" width="120" height="320" fill="#2563EB"/>
  <rect x="360" y="760" width="120" height="440" fill="#FACC15"/>
  <rect x="540" y="640" width="120" height="560" fill="#DC2626"/>
  <line x1="150" y1="1200" x2="900" y2="1200" stroke="#18181B" stroke-width="6"/>
  <circle cx="780" cy="600" r="44" fill="#FACC15"/>
  <script>alert('xss')</script>
  <image href="https://evil.example.com/tracker.png" x="0" y="0" width="10" height="10"/>
</svg>
```"""


def test_sanitize_and_validate_svg_strips_unsafe_and_counts_shapes():
    clean, shape_count = sanitize_and_validate_svg(VALID_SAMPLE_SVG, min_shapes=6)
    assert shape_count >= 6
    assert "<script" not in clean.lower()
    assert "evil.example.com" not in clean.lower()
    assert 'width="1080"' in clean
    assert 'height="1920"' in clean
    assert 'viewBox="0 0 1080 1920"' in clean


def test_sanitize_and_validate_svg_rejects_malformed_and_sparse():
    with pytest.raises(ValueError):
        sanitize_and_validate_svg("<svg><rect></svg>")

    with pytest.raises(ValueError):
        sanitize_and_validate_svg(
            '<svg xmlns="http://www.w3.org/2000/svg"><rect width="1080" height="1920"/></svg>',
            min_shapes=6,
        )


def test_rasterize_procedural_vox_svg_to_1080x1920_png():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed in test environment")
    for idx, vtype in enumerate(("data_viz", "animated_map", "motion_graphic", "historical_illustration")):
        svg = build_procedural_vox_svg(
            visual_type=vtype,
            scene_index=idx,
            narration_segment="Massive ships climb 85 feet using only rainwater gravity locks.",
            headline="85 FEET UP",
            topic="Panama Canal Gravity Locks",
        )
        png = rasterize_svg_to_png(svg, ffmpeg_bin="ffmpeg")
        assert png.startswith(b"\x89PNG")
        assert len(png) > 8000


def test_original_visual_generator_uses_gemini_svg_and_never_stock():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed in test environment")

    fake_llm = MagicMock()
    fake_llm.model_name = "gemini-3.5-flash-lite"
    fake_llm.generate.return_value = MagicMock(text=VALID_SAMPLE_SVG)

    settings = Settings(
        original_visuals_only=True,
        cloudflare_account_id="",
        cloudflare_ai_api_token="",
        huggingface_api_key="",
        ai_svg_illustration_enabled=True,
    )
    gen = OriginalVisualGenerator(settings=settings, use_mock=False)
    with patch("app.providers.factory.get_llm_provider", return_value=fake_llm):
        res = gen.generate_visual_for_scene(
            narration_segment="Water levels drop by 50 percent during El Nino droughts.",
            visual_description="Bar chart comparing Gatun Lake depth over five years.",
            generation_prompt="Clean Vox bar chart of lake levels",
            visual_type="data_viz",
            headline="LAKE LEVELS DROP",
            topic="Panama Canal",
            scene_index=0,
            vox_mode=True,
        )
    assert res.provider == "gemini_vox_svg"
    assert res.source_type == "ai_generated"
    assert res.asset_type == "scene_video"
    assert res.mime_type == "video/mp4"
    assert b"ftyp" in res.media_bytes[:64]
    assert res.preview_image_bytes is not None and res.preview_image_bytes.startswith(b"\x89PNG")
    assert fake_llm.generate.call_count == 1


def test_original_visual_generator_falls_back_to_procedural_svg_on_invalid_xml():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed in test environment")

    bad_llm = MagicMock()
    bad_llm.model_name = "gemini-3.5-flash-lite"
    bad_llm.generate.return_value = MagicMock(text="Sorry I cannot output XML right now.")

    settings = Settings(original_visuals_only=True, ai_svg_illustration_enabled=True)
    gen = OriginalVisualGenerator(settings=settings, use_mock=False)
    with patch("app.providers.factory.get_llm_provider", return_value=bad_llm):
        res = gen.generate_visual_for_scene(
            narration_segment="The ocean is actually level on both sides of the canal.",
            visual_description="Split map showing Atlantic and Pacific sea levels.",
            generation_prompt="Map of Panama canal sea levels",
            visual_type="animated_map",
            topic="Panama Canal",
            scene_index=1,
            vox_mode=True,
        )
    assert res.provider == "procedural_vox_svg"
    assert res.asset_type == "scene_video"
    assert b"ftyp" in res.media_bytes[:64]
    assert bad_llm.generate.call_count == 2


def test_cloudflare_flux_parses_json_base64_and_raw_png():
    fake_png = b"\x89PNG\r\n\x1a\n" + (b"\x00" * 5000)
    settings = Settings(
        cloudflare_account_id="acct123",
        cloudflare_ai_api_token="tok123",
        cloudflare_image_model="@cf/black-forest-labs/flux-1-schnell",
    )
    cf = CloudflareFluxGenerator(settings=settings)

    # JSON base64 response
    json_resp = MagicMock()
    json_resp.status_code = 200
    json_resp.headers = {"content-type": "application/json"}
    json_resp.json.return_value = {"result": {"image": base64.b64encode(fake_png).decode()}}
    with patch("app.providers.original_visuals.httpx.post", return_value=json_resp):
        res = cf.generate(prompt="Vox collage of Panama Canal lock gate")
    assert res.provider == "cloudflare_flux"
    assert res.mime_type == "image/png"
    assert res.media_bytes == fake_png

    # Raw binary PNG response
    raw_resp = MagicMock()
    raw_resp.status_code = 200
    raw_resp.headers = {"content-type": "image/png"}
    raw_resp.content = fake_png
    with patch("app.providers.original_visuals.httpx.post", return_value=raw_resp):
        res2 = cf.generate(prompt="Vox collage of ship")
    assert res2.media_bytes == fake_png


def test_video_worker_original_ai_only_never_calls_free_media(db_session):
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed in test environment")

    owner_id = uuid.uuid4()
    channel = ChannelProfile(
        owner_user_id=owner_id,
        channel_name="Vox Test",
        niche="Vox-style investigative animation & visual journalism",
        target_audience="Curious adults",
        editorial_direction="Original deep-dive explainers",
        brand_voice_tone="curious",
        visual_style_guide="Vox editorial animation",
        default_voice_profile={"visual_source_mode": "original_ai_only"},
    )
    db_session.add(channel)
    db_session.flush()

    prod = Production(
        owner_user_id=owner_id,
        channel_id=channel.id,
        title="How Rainwater Lifts Ships",
        working_topic="Panama Canal rainwater locks",
        state="MEDIA_GENERATION",
    )
    db_session.add(prod)
    db_session.flush()

    sb = Storyboard(
        owner_user_id=owner_id,
        production_id=prod.id,
        version_number=1,
        creative_treatment="Vox explainers",
        pacing_notes="Snappy",
    )
    db_session.add(sb)
    db_session.flush()

    scene = ProductionScene(
        owner_user_id=owner_id,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=1,
        duration_sec=Decimal("5.0"),
        narrative_purpose="Hook",
        visual_description="Stylized diagram of a cargo ship rising through canal locks.",
        generation_prompt="Vox cutaway diagram of a cargo ship inside a rainwater lock",
        camera_direction="zoom_in",
        lighting="studio",
        aspect_ratio="9:16",
        narration_segment="Every ship crossing the Panama Canal is lifted 85 feet by pure rainwater.",
        on_screen_text="85 FEET BY RAIN",
        transition="crossfade",
        visual_type="motion_graphic",
        status="pending",
    )
    db_session.add(scene)
    db_session.commit()

    fake_llm = MagicMock()
    fake_llm.model_name = "gemini-3.5-flash-lite"
    fake_llm.generate.return_value = MagicMock(text=VALID_SAMPLE_SVG)

    settings = Settings(original_visuals_only=True, free_media_enabled=True, allow_paid_api_calls=False)
    worker = VideoGenerationWorker(db_session, settings=settings, use_mock=False)
    with (
        patch("app.providers.factory.get_llm_provider", return_value=fake_llm),
        patch(
            "app.workers.visual_matcher.evaluate_clip_narration_alignment",
            return_value={"aligned": True, "match_score": 92, "reason": "Matches diagram"},
        ),
        patch("app.providers.free_media.FreeMediaProvider.fetch_visual_for_scene") as mock_stock,
    ):
        asset = worker.generate_scene_asset(prod, scene)
        mock_stock.assert_not_called()

    rights = db_session.get(AssetRights, asset.rights_id)
    assert asset.provider == "gemini_vox_svg"
    assert asset.asset_type == "scene_video"
    assert asset.mime_type == "video/mp4"
    assert classify_visual_source_tier(asset, rights) == "ai_generated"

    ledger = list(db_session.scalars(select(UsageLedger).where(UsageLedger.production_id == prod.id)))
    assert len(ledger) == 1
    assert ledger[0].estimated_cost_usd == Decimal("0.0000")
    assert ledger[0].credit_bucket == "free_tier"
