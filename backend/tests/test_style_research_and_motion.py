"""Tests for 3-layer animated MP4 scene generation, live online video-style research, and Cloudflare creds."""

import shutil
import subprocess
import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.config import Settings
from app.providers.cloudflare_creds import get_cloudflare_credentials, save_cloudflare_credentials
from app.providers.mocks import build_minimal_png
from app.providers.original_visuals import (
    animate_raster_to_motion_mp4,
    build_procedural_vox_svg,
    render_three_layer_motion_mp4,
    split_svg_into_three_layers,
)
from app.workers.niche_blueprint import NicheBlueprintAnalyzer
from app.workers.style_researcher import VideoStyleResearcher, _extract_yt_initial_videos


THREE_LAYER_SAMPLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <g id="layer-bg">
    <rect width="1080" height="1920" fill="#0B1226"/>
    <line x1="0" y1="640" x2="1080" y2="640" stroke="#FFFFFF" stroke-opacity="0.08" stroke-width="2"/>
  </g>
  <g id="layer-subject">
    <circle cx="540" cy="860" r="220" fill="#38BDF8"/>
    <rect x="340" y="1060" width="400" height="140" rx="16" fill="#1E293B"/>
  </g>
  <g id="layer-callout">
    <rect x="260" y="500" width="560" height="80" rx="10" fill="#FACC15"/>
    <line x1="540" y1="580" x2="540" y2="640" stroke="#FACC15" stroke-width="8"/>
  </g>
</svg>"""


def test_split_svg_into_three_layers_preserves_explicit_and_heuristic_groups():
    bg, fg, ann = split_svg_into_three_layers(THREE_LAYER_SAMPLE_SVG)
    assert "layer-bg" in bg
    assert "layer-subject" in fg
    assert "layer-callout" in ann

    flat_svg = """<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
      <rect width="1080" height="1920" fill="#EFECE4"/>
      <circle cx="540" cy="850" r="200" fill="#2563EB"/>
      <rect x="280" y="640" width="520" height="160" fill="#18181B"/>
      <text x="540" y="500">CALLOUT</text>
    </svg>"""
    bg2, fg2, ann2 = split_svg_into_three_layers(flat_svg)
    assert "#EFECE4" in bg2
    assert "#2563EB" in fg2
    assert "CALLOUT" in ann2


def test_render_three_layer_motion_mp4_produces_playable_1080x1920_30fps_video(tmp_path):
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg/ffprobe not installed")

    svg = build_procedural_vox_svg(
        visual_type="animated_map",
        scene_index=0,
        narration_segment="Gravity locks lift giant ocean ships 85 feet using only rainwater.",
        headline="85 FT BY RAINWATER",
        topic="Panama Canal",
        palette_colors={"bg": "#0B1226", "accent": "#38BDF8", "secondary": "#FACC15"},
    )
    mp4_bytes, preview_png = render_three_layer_motion_mp4(
        svg_xml=svg,
        duration_sec=2.6,
        animation_preset="cosmic_parallax",
        accent_hex="#38BDF8",
        fallback_bg="#0B1226",
        ffmpeg_bin="ffmpeg",
    )
    assert preview_png.startswith(b"\x89PNG")
    out_mp4 = tmp_path / "three_layer.mp4"
    out_mp4.write_bytes(mp4_bytes)
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height,r_frame_rate",
            "-of",
            "csv=p=0",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "h264,1080,1920,30/1" in probe.stdout


def test_animate_raster_to_motion_mp4_converts_image_to_mp4(tmp_path):
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg/ffprobe not installed")

    png = build_minimal_png(768, 1344, color=(25, 45, 75))
    mp4 = animate_raster_to_motion_mp4(
        image_bytes=png,
        ext="png",
        narration_segment="Every modern cabin window is oval.",
        headline="OVAL STRESS FLOW",
        duration_sec=2.5,
        animation_preset="kinetic_whip",
        accent_hex="#FACC15",
        ffmpeg_bin="ffmpeg",
    )
    assert b"ftyp" in mp4[:64]
    assert len(mp4) > 5000


def test_extract_yt_initial_videos_and_style_blueprint_research():
    sample_html = (
        '<script>var ytInitialData = {"contents":{"twoColumnSearchResultsRenderer":{"primaryContents":'
        '{"sectionListRenderer":{"contents":[{"itemSectionRenderer":{"contents":[{"videoRenderer":'
        '{"videoId":"abcStyle123","title":{"runs":[{"text":"How Kurzgesagt Animates Flat Vector Worlds"}]},'
        '"ownerText":{"runs":[{"text":"Motion Design Studio"}]},"lengthText":{"simpleText":"8:42"},'
        '"detailedMetadataSnippets":[{"snippetText":{"runs":[{"text":"Clean rounded geometry, layered parallax stars, bold teal & amber gradients."}]}}]}}]}}]}}}}};</script>'
    )
    vids = _extract_yt_initial_videos(sample_html, limit=4)
    assert len(vids) == 1
    assert vids[0]["title"] == "How Kurzgesagt Animates Flat Vector Worlds"
    assert vids[0]["duration"] == "8:42"
    assert "parallax" in vids[0]["snippet"]

    bp = NicheBlueprintAnalyzer(use_mock=True).analyze(
        niche="Space & Physics Explainers",
        reference_style="Kurzgesagt flat vector explainers",
    )
    assert bp["reference_style"] == "Kurzgesagt flat vector explainers"
    assert len(bp["style_sources"]) >= 2
    assert bp["animation_preset"] in {"editorial_cutout", "bold_vector_pop", "noir_slow_push", "kinetic_whip", "cosmic_parallax"}
    assert bp["palette_colors"]["accent"].startswith("#")


def test_online_style_research_feeds_gemini_style_replication(db_session):
    from tests.conftest import OWNER_ID

    fake_research = {
        "query": "Kurzgesagt",
        "sources": [
            {
                "title": "Kurzgesagt",
                "url": "https://en.wikipedia.org/wiki/Kurzgesagt",
                "source": "Wikipedia",
                "snippet": "Flat vector animation studio featuring geometric gradients, vibrant cosmic palettes, and fast educational cuts.",
            }
        ],
        "summary_text": "[Wikipedia] Kurzgesagt: Flat vector animation studio featuring geometric gradients.",
    }
    fake_llm = MagicMock()
    fake_llm.is_mock = False
    fake_llm.generate.return_value = MagicMock(
        parsed_json={
            "detected_category": "Kurzgesagt-Style Vector Explainers",
            "style_summary": "Smooth layered vector cosmology with glowing geometric depth and crisp cosmic transitions.",
            "target_audience": "Science & philosophy Shorts viewers",
            "editorial_direction": "Explain complex cosmic & biological ideas with playful geometric clarity.",
            "hook_formula": "Open with an awe-inspiring scale paradox in 2 seconds.",
            "visual_style_guide": "Flat geometric vector art with rich gradients, clean circular motifs, dark cosmic backdrops, no text",
            "visual_treatment_notes": "Bold geometric vector shapes, teal-indigo space canvas, luminous accent glows, smooth orbital parallax.",
            "animation_preset": "cosmic_parallax",
            "palette_bg_hex": "#0B1226",
            "palette_ink_hex": "#F8FAFC",
            "palette_accent_hex": "#38BDF8",
            "palette_secondary_hex": "#FACC15",
            "tone_keywords": "curious, lucid, awe-inspired",
            "music_mood_query": "synth ambient",
            "avg_scene_duration_sec": 3.5,
            "target_duration_sec": 50,
            "cut_style": "smooth_dissolves",
            "sfx_palette": "sharp_whoosh",
            "speaking_rate": 1.03,
        }
    )

    with (
        patch.object(VideoStyleResearcher, "research", return_value=fake_research),
        patch("app.workers.niche_blueprint.get_llm_provider", return_value=fake_llm),
    ):
        bp = NicheBlueprintAnalyzer(use_mock=False, db=db_session, owner_user_id=OWNER_ID).analyze(
            niche="Space & Physics",
            reference_style="Kurzgesagt flat vector explainers",
        )
    assert bp["analysis_source"] == "online_researched"
    assert bp["animation_preset"] == "cosmic_parallax"
    assert bp["palette_colors"]["bg"] == "#0B1226"
    assert bp["palette_colors"]["accent"] == "#38BDF8"
    assert "Kurzgesagt" in bp["style_sources"][0]["title"]


def test_cloudflare_credentials_encrypted_roundtrip(db_session):
    from cryptography.fernet import Fernet

    owner_id = uuid.uuid4()
    cfg = Settings(token_encryption_key=Fernet.generate_key().decode("ascii"))
    saved = save_cloudflare_credentials(
        db_session,
        owner_id,
        account_id="acct_cf_998877",
        ai_api_token="secret_cf_token_abc",
        r2_bucket_name="ytbat-prod",
        r2_access_key_id="r2key",
        r2_secret_access_key="r2secret",
        settings=cfg,
    )
    assert saved["ai_configured"] is True
    assert saved["r2_configured"] is True

    loaded = get_cloudflare_credentials(db_session, owner_id, cfg)
    assert loaded["account_id"] == "acct_cf_998877"
    assert loaded["ai_api_token"] == "secret_cf_token_abc"
    assert loaded["r2_bucket_name"] == "ytbat-prod"
    assert loaded["source"] == "db"


def test_youtube_connection_verify_flags_expired_refresh_token(client, owner_headers, db_session, test_settings, monkeypatch):
    from google.auth.exceptions import RefreshError
    from app.core.security import encrypt_secret
    from app.db.models import OAuthCredential
    from tests.conftest import OWNER_ID

    monkeypatch.setattr("app.youtube.oauth.get_settings", lambda: test_settings)

    cred = OAuthCredential(
        owner_user_id=OWNER_ID,
        provider="youtube",
        channel_id="UCverify123",
        channel_title="Verify Channel",
        encrypted_refresh_token=encrypt_secret("stale-refresh-token", test_settings),
        encrypted_access_token=encrypt_secret("stale-access-token", test_settings),
        scopes=["https://www.googleapis.com/auth/youtube.readonly"],
    )
    db_session.add(cred)
    db_session.commit()

    # Without verify=true it shouldn't hit Google refresh endpoint
    res_fast = client.get("/api/v1/youtube/connection", headers=owner_headers)
    assert res_fast.status_code == 200
    assert res_fast.json()["needs_reauth"] is False

    # With verify=true it forces refresh even when expiry=None and catches invalid_grant
    with patch(
        "app.youtube.oauth.Credentials.refresh",
        side_effect=RefreshError("invalid_grant: Token has been expired or revoked."),
    ):
        res_verified = client.get("/api/v1/youtube/connection?verify=true", headers=owner_headers)

    assert res_verified.status_code == 200
    body = res_verified.json()
    assert body["connected"] is True
    assert body["needs_reauth"] is True
    assert "Reconnect YouTube" in (body.get("auth_error") or "")
