"""Tests for $0 zero-credit-card workflow: EdgeTTS, FreeMediaProvider, OpenAI-compat LLM, and CostEngine."""

from decimal import Decimal
import sys
from types import ModuleType, SimpleNamespace

import pytest

from app.config import Settings
from app.core.exceptions import PaidIntegrationDisabledError
from app.db.models import AssetRights, Production, ProductionScene, Storyboard, UsageLedger
from app.providers.factory import get_llm_provider, get_voice_provider
from app.providers.free_media import FreeMediaProvider, FreeVisualResult, extract_visual_keywords
from app.providers.mocks import build_minimal_png, build_silent_wav
from app.providers.voice_edge import EdgeTTSProvider, resolve_edge_voice
from app.schemas.llm_outputs import TopicSuggestionsOutput
from app.workers.audio_worker import AudioWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from tests.conftest import OWNER_ID


def test_edge_tts_voice_mapping_and_zero_cost_audio_worker(db_session, seeded_channel, test_settings, monkeypatch):
    assert resolve_edge_voice("en-US-Neural2-J") == "en-US-ChristopherNeural"
    assert resolve_edge_voice("en-GB-RyanNeural") == "en-GB-RyanNeural"

    fake_edge = ModuleType("edge_tts")

    class _FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str, pitch: str):
            self.voice = voice

        async def save(self, path: str) -> None:
            from pathlib import Path

            Path(path).write_bytes(build_silent_wav(duration_sec=2.0))

    fake_edge.Communicate = _FakeCommunicate
    monkeypatch.setitem(sys.modules, "edge_tts", fake_edge)

    cfg = Settings(
        app_env="development",
        database_url=test_settings.database_url,
        local_media_directory=test_settings.local_media_directory,
        voice_provider="edge_tts",
        edge_tts_enabled=True,
        google_cloud_tts_enabled=False,
        allow_paid_api_calls=False,
        ffmpeg_bin="__nonexistent_ffmpeg__",  # test pure pass-through without requiring host ffmpeg
    )
    voice_provider = get_voice_provider(settings=cfg, use_mock=False)
    assert isinstance(voice_provider, EdgeTTSProvider)

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Zero Cost Voice Short",
        working_topic="Zero cost Edge TTS narration",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)

    monkeypatch.setattr("app.workers.audio_worker.get_voice_provider", lambda settings=None, use_mock=False: voice_provider)
    monkeypatch.setattr(AudioWorker, "select_licensed_music", lambda self, uid: None)
    monkeypatch.setattr("app.workers.music_fetcher.RoyaltyFreeMusicFetcher.fetch_best_for_production", lambda *a, **kw: None)
    asset = AudioWorker(db_session, settings=cfg, use_mock=False).generate_narration(prod, seeded_channel, script)
    assert asset.provider == "edge_tts"
    assert asset.model == "en-US-ChristopherNeural"

    ledger_entries = db_session.query(UsageLedger).filter_by(production_id=prod.id, operation_type="voice_narration").all()
    assert len(ledger_entries) == 1
    assert ledger_entries[0].credit_bucket == "free_tier"
    assert ledger_entries[0].estimated_cost_usd == Decimal("0")


def test_free_media_fallback_runs_at_zero_cost_when_paid_generation_disabled(
    db_session, seeded_channel, test_settings, monkeypatch
):
    kw = extract_visual_keywords(
        "Vertical 9:16 cinematic macro of armored fiber-optic cable centered on ocean floor, no text",
        "Submarine cables",
    )
    assert "armored" in kw and "vertical" not in kw.lower()

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Zero Cost Media Short",
        working_topic="Declassified submarine archive",
        proposed_youtube_description="Documentary short.",
    )
    db_session.add(prod)
    db_session.flush()

    sb = Storyboard(owner_user_id=OWNER_ID, production_id=prod.id, version_number=1)
    db_session.add(sb)
    db_session.flush()

    scene = ProductionScene(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=1,
        duration_sec=Decimal("5.0"),
        narrative_purpose="Opening hook",
        visual_description="Archival declassified submarine diagram",
        generation_prompt="Declassified submarine ocean archive document, no text",
        narration_segment="Declassified archives reveal what happened below.",
        on_screen_text="DECLASSIFIED 1962",
        visual_type="ai_video",
    )
    db_session.add(scene)
    db_session.commit()

    # 1. With free_media_enabled=False and paid generation disabled, VideoGenerationWorker still blocks!
    strict_cfg = Settings(
        app_env="development",
        database_url=test_settings.database_url,
        local_media_directory=test_settings.local_media_directory,
        allow_paid_api_calls=False,
        video_generation_enabled=False,
        image_generation_enabled=False,
        free_media_enabled=False,
    )
    with pytest.raises(PaidIntegrationDisabledError):
        VideoGenerationWorker(db_session, settings=strict_cfg, use_mock=False).generate_scene_asset(prod, scene)

    # Reset scene state after expected failure
    scene.status = "pending"
    db_session.commit()

    # 2. With free_media_enabled=True, VideoGenerationWorker resolves free CC-BY archival media at $0.00!
    free_cfg = Settings(
        app_env="development",
        database_url=test_settings.database_url,
        local_media_directory=test_settings.local_media_directory,
        allow_paid_api_calls=False,
        video_generation_enabled=False,
        image_generation_enabled=False,
        free_media_enabled=True,
    )

    def _mock_fetch(self, prompt: str, visual_type: str, headline: str = "", fallback_topic: str = "", scene_index: int = 0, **_kwargs):
        return FreeVisualResult(
            media_bytes=build_minimal_png(1080, 1920),
            asset_type="scene_image",
            mime_type="image/png",
            ext="png",
            width=1080,
            height=1920,
            provider="openverse",
            model="wikimedia",
            source_type="explicitly_licensed",
            licensor_name="National Archives",
            license_name="CC-BY-4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            attribution_required=True,
            attribution_text='"Submarine Survey" by National Archives (CC-BY 4.0)',
        )

    monkeypatch.setattr(FreeMediaProvider, "fetch_visual_for_scene", _mock_fetch)
    asset = VideoGenerationWorker(db_session, settings=free_cfg, use_mock=False).generate_scene_asset(prod, scene)
    assert asset.provider == "openverse"
    assert asset.asset_type == "scene_image"
    rights = db_session.get(AssetRights, asset.rights_id)
    assert rights is not None and rights.commercial_use_allowed is True
    assert "National Archives" in (prod.proposed_youtube_description or "")

    # Offline fallback produces a clean editorial card when no web source responds
    monkeypatch.undo()
    real_free = FreeMediaProvider(settings=Settings(ffmpeg_bin="__nonexistent_ffmpeg__"))
    monkeypatch.setattr(real_free, "_try_pexels", lambda q, prefer_video=False, **_kw: None)
    monkeypatch.setattr(real_free, "_try_pixabay", lambda q, prefer_video=False, **_kw: None)
    monkeypatch.setattr(real_free, "_try_wikimedia_video", lambda q, **_kw: None)
    monkeypatch.setattr(real_free, "_try_wikimedia_commons", lambda q, **_kw: None)
    monkeypatch.setattr(real_free, "_try_openverse_images", lambda q, **_kw: None)
    offline_card = real_free.fetch_visual_for_scene("hidden signal", "data_viz", headline="TEST CARD")
    assert offline_card.provider == "ffmpeg_editorial"
    assert offline_card.source_type == "channel_owned"
    assert offline_card.media_bytes.startswith(b"\x89PNG")


def test_openai_compat_llm_provider_parses_strict_pydantic_schema(monkeypatch):
    cfg = Settings(
        app_env="development",
        llm_provider="openai_compat",
        openai_compat_base_url="https://api.groq.com/openai/v1",
        openai_compat_api_key="gsk_test_placeholder",
        openai_compat_model="llama-3.3-70b-versatile",
    )
    provider = get_llm_provider(settings=cfg, use_mock=False)

    class _MockResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"ideas": [{"title": "The 1954 Arctic Radio Anomaly", "topic": "Cold War polar radar", "editorial_angle": "Declassified logbooks", "audience_interest_score": 89.0}]}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 110, "completion_tokens": 95},
            }

    monkeypatch.setattr("app.providers.openai_compat_llm.httpx.post", lambda *a, **kw: _MockResp())
    res = provider.generate("Suggest 1 idea", response_schema=TopicSuggestionsOutput)
    assert res.provider == "openai_compat_free"
    assert res.parsed_json["ideas"][0]["title"] == "The 1954 Arctic Radio Anomaly"
