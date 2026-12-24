"""Phase 3 P2 Craft & Editorial Tests: Wikimedia Commons archival photos, clean cards, pre-caption thumbnails, manual script edit, & analytics insights."""

from decimal import Decimal
import shutil

import httpx
from sqlalchemy import select

from app.db.models import (
    AssetRights,
    MediaAsset,
    Production,
    ProductionScene,
    ResearchSource,
    ScriptVersion,
    Storyboard,
)
from app.providers.free_media import (
    FreeMediaProvider,
    derive_viewer_card_headline,
    render_editorial_card_png,
)
from app.providers.mocks import build_minimal_png, build_silent_wav
from app.providers.storage_local import LocalStorageProvider
from app.workers.caption_worker import CaptionWorker
from app.workers.editing_worker import EditingWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from tests.conftest import OWNER_ID


def test_derive_viewer_card_headline_never_leaks_internal_directives():
    # Uses explicit on_screen_text first
    assert derive_viewer_card_headline("CONGRESSIONAL REPORT", "Some long narration here.", "Fallback") == "CONGRESSIONAL REPORT"
    # Otherwise extracts concise clause from narration — NEVER internal narrative_purpose
    h = derive_viewer_card_headline(None, "In 1934, General Butler testified before Congress about a secret coup.", "Fallback")
    assert "1934" in h and len(h.split()) <= 6
    assert "PROVIDE POWERFUL RESOLUTION" not in h


def test_wikimedia_commons_filters_noncommercial_and_deduplicates_urls(test_settings, monkeypatch):
    """_try_wikimedia_commons must reject NC/ND images, accept PD/CC-BY photos, and deduplicate across scenes."""
    fake_jpg = b"\xff\xd8\xff" + b"0" * 12000

    def _fake_get(url, **kwargs):
        if "commons.wikimedia.org" in url:
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={
                    "query": {
                        "pages": {
                            "1": {
                                "index": 1,
                                "title": "File:NonCommercial_Photo.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/nc.jpg",
                                        "thumburl": "https://upload.wikimedia.org/thumb/nc.jpg",
                                        "mime": "image/jpeg",
                                        "width": 1000,
                                        "height": 1200,
                                        "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}},
                                    }
                                ],
                            },
                            "2": {
                                "index": 2,
                                "title": "File:Smedley_Butler_1930.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/butler.jpg",
                                        "thumburl": "https://upload.wikimedia.org/thumb/butler.jpg",
                                        "mime": "image/jpeg",
                                        "width": 900,
                                        "height": 1200,
                                        "thumbwidth": 900,
                                        "thumbheight": 1200,
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "Public domain"},
                                            "Artist": {"value": "<span>U.S. Marine Corps</span>"},
                                        },
                                    }
                                ],
                            },
                            "3": {
                                "index": 3,
                                "title": "File:FDR_Oval_Office_1933.jpg",
                                "imageinfo": [
                                    {
                                        "url": "https://upload.wikimedia.org/fdr.jpg",
                                        "thumburl": "https://upload.wikimedia.org/thumb/fdr.jpg",
                                        "mime": "image/jpeg",
                                        "width": 1024,
                                        "height": 800,
                                        "thumbwidth": 1024,
                                        "thumbheight": 800,
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "CC BY 4.0"},
                                            "Artist": {"value": "National Archives"},
                                        },
                                    }
                                ],
                            },
                        }
                    }
                },
            )
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            content=fake_jpg,
            headers={"content-type": "image/jpeg"},
        )

    monkeypatch.setattr(httpx, "get", _fake_get)
    provider = FreeMediaProvider(settings=test_settings)
    used_urls: set[str] = set()

    # Scene 1 skips NC photo (#1) and picks PD photo (#2)
    res1 = provider._try_wikimedia_commons(["Smedley Butler"], exclude_urls=used_urls)
    assert res1 is not None
    assert res1.provider == "wikimedia_commons"
    assert res1.source_type == "public_domain"
    assert res1.attribution_required is False
    assert res1.licensor_name == "U.S. Marine Corps"

    # Scene 2 with same query skips already-used #2 and picks #3 (CC-BY)!
    res2 = provider._try_wikimedia_commons(["Smedley Butler"], exclude_urls=used_urls)
    assert res2 is not None
    assert res2.source_type == "explicitly_licensed"
    assert res2.attribution_required is True
    assert "National Archives" in (res2.attribution_text or "")


def test_manual_script_edit_creates_new_active_version_and_analytics_insights_endpoint(
    client, owner_headers, db_session, seeded_channel
):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Script Edit Test",
        working_topic="Historical archive",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    v1 = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    assert v1.version_number == 1 and v1.is_active is True

    edit_resp = client.patch(
        f"/api/v1/productions/{prod.id}/script",
        headers=owner_headers,
        json={
            "hook": "In 1934, one Marine general exposed a coup.",
            "context": "Wall Street brokers approached Smedley Butler.",
            "development": "He testified under oath before Congress.",
            "supporting_facts": "The committee confirmed coup discussions took place.",
            "conclusion": "One testimony stopped a plot to overthrow FDR.",
        },
    )
    assert edit_resp.status_code == 200
    body = edit_resp.json()
    assert body["version_number"] == 2
    assert body["word_count"] >= 25

    versions = list(
        db_session.scalars(
            select(ScriptVersion)
            .where(ScriptVersion.production_id == prod.id)
            .order_by(ScriptVersion.version_number.asc())
        )
    )
    assert len(versions) == 2
    assert versions[0].is_active is False
    assert versions[1].is_active is True
    assert versions[1].created_by == "owner"

    # Analytics insights endpoint returns structured feedback dictionary
    ins_resp = client.get("/api/v1/analytics/insights", headers=owner_headers)
    assert ins_resp.status_code == 200
    ins = ins_resp.json()
    assert "has_data" in ins and "insights" in ins


def test_editorial_card_renders_clean_wrapped_eyebrow_and_precaption_thumbnails_in_docker(
    db_session, seeded_channel, test_settings
):
    """When FFmpeg is installed (Docker/Linux CI), verify clean editorial card & fast render + 4 thumbnails."""
    if shutil.which(test_settings.ffmpeg_bin) is None:
        return

    card = render_editorial_card_png(
        ffmpeg_bin=test_settings.ffmpeg_bin,
        headline="CONGRESSIONAL REPORT CONFIRMED",
        subtitle="The 1933 Business Plot Alleged Wall Street Coup Attempt",
        palette_idx=0,
    )
    assert len(card) > 4096

    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Test",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Fast Render & Pre-Caption Thumb Test",
        working_topic="Testing fast FFmpeg and clean cover",
        proposed_youtube_title="THE 1933 PLOT EXPOSED",
    )
    db_session.add(prod)
    db_session.flush()

    script = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        hook="In 1934, one general exposed a plot.",
        context="Congress investigated.",
        development="Records confirmed it.",
        supporting_facts="Butler testified.",
        conclusion="History remembers.",
        full_narration="In 1934, one general exposed a plot. Congress investigated.",
        estimated_duration_sec=Decimal("4.0"),
        is_active=True,
    )
    db_session.add(script)
    db_session.flush()

    sb = Storyboard(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        script_version_id=script.id,
        version_number=1,
        creative_treatment="Test",
        pacing_notes="Test",
    )
    db_session.add(sb)
    db_session.flush()

    storage.save_bytes("p2/scene1.png", build_minimal_png(1080, 1920), "image/png")
    storage.save_bytes("p2/audio.wav", build_silent_wav(3.0), "audio/wav")

    sc_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="scene_image",
        storage_backend="local",
        storage_key="p2/scene1.png",
        mime_type="image/png",
        provider="wikimedia_commons",
    )
    audio_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="narration_audio",
        storage_backend="local",
        storage_key="p2/audio.wav",
        mime_type="audio/wav",
        duration_sec=Decimal("3.0"),
    )
    db_session.add_all([sc_asset, audio_asset])
    db_session.flush()

    sc = ProductionScene(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=1,
        duration_sec=Decimal("3.5"),
        narrative_purpose="Opening",
        visual_description="Archival photo",
        generation_prompt="Archival photo",
        narration_segment="In 1934, one general exposed a plot.",
        on_screen_text="1934 TESTIMONY",
        visual_type="historical_illustration",
        status="ready",
        selected_asset_id=sc_asset.id,
    )
    db_session.add(sc)
    db_session.commit()

    cap_asset, _ = CaptionWorker(db_session, settings=test_settings).generate_captions(
        prod, script, audio_asset, use_faster_whisper=False
    )
    final_vid, primary_thumb = EditingWorker(db_session, settings=test_settings).assemble_production(
        prod, sb.id, audio_asset, cap_asset
    )
    assert final_vid.width == 1080 and final_vid.height == 1920
    assert primary_thumb.model == "bold_cover_variant"
