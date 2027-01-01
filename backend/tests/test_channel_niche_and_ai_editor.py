"""Tests for high-headroom free LLM failover, YouTube channel analysis, dynamic niche switching, and AI Edit Director."""

from decimal import Decimal
import json
from types import SimpleNamespace

from app.cost.engine import CostEngine
from app.core.state_machine import ProductionState
from app.db.models import (
    AgentRun,
    AssetRights,
    ChannelProfile,
    ContentIdea,
    MediaAsset,
    OAuthCredential,
    Production,
    ProductionJob,
    ProductionScene,
    ScriptVersion,
    Storyboard,
)
from app.providers.factory import ResilientLLMProvider, get_llm_provider
from app.providers.gemini_llm import GeminiLLMProvider, get_model_cooldown_status
from app.providers.mocks import build_minimal_png, build_silent_wav
from app.workers.ai_edit_director import AIEditDirectorWorker, compute_adaptive_caption_style
from app.workers.caption_worker import CaptionWorker, build_ass_from_segments
from tests.conftest import OWNER_ID


def test_gemma_prompt_folded_fallback_and_daily_cooldown_cache(test_settings, monkeypatch):
    """Daily-capped models enter cooldown across instances, and Gemma 400 structured errors fall back cleanly."""
    test_settings.google_api_key = "test-key-pool"
    test_settings.gemini_text_model = "gemini-3.5-flash"
    test_settings.gemini_fallback_models = "gemma-4-26b-a4b-it,gemini-3.7-flash"

    calls: list[tuple[str, bool]] = []

    class _FakeModels:
        def generate_content(self, model, contents, config=None, **kwargs):
            has_sys = bool(getattr(config, "system_instruction", None))
            calls.append((model, has_sys))
            if model == "gemini-3.5-flash":
                raise RuntimeError("429 RESOURCE_EXHAUSTED: limit 20 per day free_tier_requests")
            if model == "gemma-4-26b-a4b-it" and has_sys:
                raise ValueError("400 INVALID_ARGUMENT: Developer instruction is not enabled for models/gemma-4-26b-a4b-it")
            return SimpleNamespace(
                text='Here is your JSON:\n```json\n{"status": "gemma_ok", "score": 95}\n```',
                usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=20),
            )

    monkeypatch.setattr(
        "app.providers.gemini_llm.build_genai_client",
        lambda _cfg: SimpleNamespace(models=_FakeModels()),
    )

    p1 = GeminiLLMProvider(settings=test_settings, max_retries=2, base_backoff_sec=0.05)
    res1 = p1.generate(
        prompt="Evaluate edit",
        system_instruction="Return strict JSON",
        response_schema={"properties": {"status": {"type": "string"}, "score": {"type": "integer"}}},
    )
    assert res1.model == "gemma-4-26b-a4b-it"
    assert res1.parsed_json == {"status": "gemma_ok", "score": 95}

    # Verify cooldown status marks gemini-3.5-flash in cooldown so second provider instance skips it completely
    statuses = get_model_cooldown_status(["gemini-3.5-flash", "gemma-4-26b-a4b-it"], api_key="test-key-pool")
    assert statuses[0]["status"] == "cooldown"
    assert statuses[0]["reason"] == "daily_free_tier_quota"
    assert statuses[1]["status"] == "available"

    calls.clear()
    p2 = GeminiLLMProvider(settings=test_settings, max_retries=2, base_backoff_sec=0.05)
    res2 = p2.generate(prompt="Second call", system_instruction="Strict JSON", response_schema={"properties": {"status": {"type": "string"}}})
    assert res2.model == "gemma-4-26b-a4b-it"
    assert all(m != "gemini-3.5-flash" for m, _ in calls)


def test_cross_provider_resilient_failover_and_zero_cost_preflight(db_session, test_settings, client, owner_headers, monkeypatch):
    """When Gemini pool exhausts and Groq/OpenAI-compat is configured, ResilientLLMProvider fails over at $0 cost."""
    test_settings.google_api_key = "test-key-resilient"
    test_settings.gemini_text_model = "gemini-3.5-flash-lite"
    test_settings.gemini_fallback_models = ""
    test_settings.openai_compat_base_url = "https://api.groq.com/openai/v1"
    test_settings.openai_compat_api_key = "gsk_free_test_key"
    test_settings.openai_compat_model = "llama-3.3-70b-versatile"
    test_settings.llm_auto_failover = True

    monkeypatch.setattr(
        "app.providers.gemini_llm.build_genai_client",
        lambda _cfg: SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kw: (_ for _ in ()).throw(
                    RuntimeError("429 RESOURCE_EXHAUSTED: per day free_tier_requests")
                )
            )
        ),
    )

    class _MockCompatResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [{"message": {"content": '{"answer": "groq_failover_worked"}'}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 15},
            }

    monkeypatch.setattr("app.providers.openai_compat_llm.httpx.post", lambda *a, **kw: _MockCompatResp())

    provider = get_llm_provider(settings=test_settings, use_mock=False)
    assert isinstance(provider, ResilientLLMProvider)

    res = provider.generate("Test failover", response_schema={"properties": {"answer": {"type": "string"}}})
    assert res.provider == "openai_compat_free"
    assert res.parsed_json == {"answer": "groq_failover_worked"}
    assert provider.provider_name == "openai_compat_free"

    est = CostEngine(db_session, test_settings).check_preflight_budget(
        owner_user_id=OWNER_ID,
        provider=res.provider,
        model=res.model,
        operation_type="text_generation",
        expected_units=2.0,
    )
    assert est.estimated_cost_usd == Decimal("0")
    assert est.credit_bucket == "free_tier"
    assert est.within_free_allowance is True

    # Verify /billing/llm-pool & reset-cooldowns API endpoints
    pool_res = client.get("/api/v1/billing/llm-pool", headers=owner_headers)
    assert pool_res.status_code == 200
    assert "gemini_models" in pool_res.json()

    reset_res = client.post("/api/v1/billing/llm-pool/reset-cooldowns", headers=owner_headers)
    assert reset_res.status_code == 200
    assert reset_res.json()["reset"] is True


def test_youtube_channel_analyzer_and_niche_switching(
    db_session, client, owner_headers, seeded_channel, monkeypatch
):
    """YouTube analyzer inspects uploads & persists niche analysis; switch-niche archives stale drafts safely."""
    from app.youtube.analyzer import YouTubeChannelAnalyzer

    cred = OAuthCredential(
        owner_user_id=OWNER_ID,
        provider="youtube",
        encrypted_refresh_token="enc_mock_refresh",
        encrypted_access_token="enc_mock_access",
        scopes=["https://www.googleapis.com/auth/youtube.readonly"],
        channel_id="UC_TEST_ANALYZER",
        channel_title="Mystery Vault Shorts",
    )
    db_session.add(cred)

    stale_draft = ContentIdea(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Old Engineering Draft",
        topic="Old turbine bridge topic",
        source_type="ai_suggested",
        status="suggested",
    )
    existing_prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Keep Existing Production",
        working_topic="Must survive niche switch",
        state=ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
    )
    db_session.add_all([stale_draft, existing_prod])
    db_session.commit()

    class _FakeExec:
        def __init__(self, payload: dict):
            self._payload = payload

        def execute(self):
            return self._payload

    fake_yt = SimpleNamespace(
        channels=lambda: SimpleNamespace(
            list=lambda **_kw: _FakeExec(
                {
                    "items": [
                        {
                            "id": "UC_TEST_ANALYZER",
                            "snippet": {
                                "title": "Mystery Vault Shorts",
                                "customUrl": "@mysteryvault",
                                "description": "Declassified files, unsolved disappearances and forgotten experiments.",
                            },
                            "brandingSettings": {"channel": {"keywords": "mysteries declassified history"}},
                            "statistics": {"subscriberCount": "4500", "videoCount": "12"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_TEST_UPLOADS"}},
                        }
                    ]
                }
            )
        ),
        playlistItems=lambda: SimpleNamespace(
            list=lambda **_kw: _FakeExec(
                {
                    "items": [
                        {"snippet": {"title": "The 1947 Flight That Vanished Over Andes", "description": "Stardust mystery"}},
                        {"snippet": {"title": "Inside Operation Paperclip's Secret Bunker", "description": "Archival files"}},
                    ]
                }
            )
        ),
    )

    class _AnalyzerSpyLLM:
        provider_name = "google_gemini"
        model_name = "gemini-3.5-flash-lite"
        is_mock = True

        def generate(self, prompt, system_instruction="", response_schema=None):
            payload = {
                "detected_niche": "Declassified history & unsolved archival mysteries",
                "channel_summary": "Investigates documented disappearances and declassified operations in rapid vertical format.",
                "target_audience": "Curious adults who love real-life archival mysteries",
                "editorial_direction": "Verify every claim against declassified records and avoid fabricated sensationalism.",
                "brand_voice_tone": "tense, forensic, authoritative",
                "visual_style_guide": "Moody archival stills with crisp kinetic pans and safe-zone captions",
                "recent_video_themes": ["1947 Flight Mystery", "Operation Paperclip"],
                "suggested_niches": [
                    {
                        "label": "Cold War Secrets",
                        "niche": "Cold War intelligence & forgotten engineering mysteries",
                        "target_audience": "History & espionage enthusiasts",
                        "editorial_direction": "Rely on primary diplomatic cables and museum archives.",
                        "brand_voice_tone": "sharp, suspenseful, factual",
                        "why_it_fits": "Natural expansion of recent bunker and aviation mysteries.",
                    }
                ],
            }
            return SimpleNamespace(
                text=json.dumps(payload),
                parsed_json=payload,
                provider="google_gemini",
                model="gemini-3.5-flash-lite",
                is_mock=True,
            )

    monkeypatch.setattr("app.youtube.analyzer.get_llm_provider", lambda use_mock=False, **_kw: _AnalyzerSpyLLM())
    analysis = YouTubeChannelAnalyzer(db_session, use_mock=False).analyze(OWNER_ID, yt_client=fake_yt)
    assert analysis["detected_niche"] == "Declassified history & unsolved archival mysteries"
    assert analysis["analyzed_video_count"] == 2
    assert len(analysis["suggested_niches"]) == 1

    # Mocked endpoint + GET /youtube/connection must surface latest_analysis
    conn_res = client.get("/api/v1/youtube/connection", headers=owner_headers)
    assert conn_res.status_code == 200
    assert conn_res.json()["latest_analysis"]["detected_niche"] == "Declassified history & unsolved archival mysteries"

    mock_ep = client.post("/api/v1/youtube/analyze-channel?use_mock=true", headers=owner_headers)
    assert mock_ep.status_code == 200
    assert "detected_niche" in mock_ep.json()

    # Switch niche dynamically via API -> archives stale draft, keeps existing Production untouched
    sw_res = client.post(
        "/api/v1/channel/switch-niche",
        headers=owner_headers,
        json={
            "niche": "Cold War intelligence & forgotten engineering mysteries",
            "target_audience": "History & espionage enthusiasts",
            "archive_stale_drafts": True,
        },
    )
    assert sw_res.status_code == 200
    sw_body = sw_res.json()
    assert sw_body["previous_niche"] == "Infrastructure & physics explainers"
    assert sw_body["archived_draft_ideas"] == 1
    assert sw_body["profile"]["niche"] == "Cold War intelligence & forgotten engineering mysteries"

    db_session.refresh(stale_draft)
    db_session.refresh(existing_prod)
    assert stale_draft.status == "archived"
    assert existing_prod.working_topic == "Must survive niche switch"

    opts_res = client.get("/api/v1/channel/niche-options", headers=owner_headers)
    assert opts_res.status_code == 200
    opts = opts_res.json()
    assert opts["current_niche"] == "Cold War intelligence & forgotten engineering mysteries"
    assert len(opts["presets"]) >= 4
    assert len(opts["recent_niches"]) >= 1


def test_ai_edit_director_optimizes_hook_captions_and_api_queue(
    db_session, client, owner_headers, seeded_channel, test_settings, monkeypatch
):
    """AIEditDirectorWorker trims slow Scene 1 hook, switches landscape pans, computes bright caption box & queues re-render."""
    # Bright luminance test for compute_adaptive_caption_style
    bright_style = compute_adaptive_caption_style([0.74, 0.68], has_upper_callouts=True)
    assert bright_style["bright_backdrop_detected"] is True
    assert bright_style["border_style"] == 3
    assert bright_style["margin_v"] >= 340

    ass_with_box = build_ass_from_segments(
        [{"start": 0.0, "end": 2.0, "text": "Wait until you see this."}],
        margin_v=bright_style["margin_v"],
        border_style=bright_style["border_style"],
        outline=bright_style["outline"],
        back_colour_bgr=bright_style["back_colour_bgr"],
    )
    assert f",{bright_style['margin_v']},1" in ass_with_box
    assert f",{bright_style['border_style']},{bright_style['outline']},0,2," in ass_with_box

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="How One Bolt Delayed a Tunnel",
        working_topic="Gotthard engineering bolt failure",
        state=ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
        proposed_youtube_title="One Bolt Almost Halted This Mega Tunnel",
        contains_synthetic_media=False,
    )
    db_session.add(prod)
    db_session.flush()

    sv = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        hook="One tiny bolt froze a billion dollar drill under the Alps.",
        context="In 2006 engineers struck an unexpected fault zone.",
        development="Custom titanium fasteners solved the shear load.",
        supporting_facts="Confirmed by Alpine Transit 2008 report.",
        conclusion="Precision beats brute force.",
        full_narration="One tiny bolt froze a billion dollar drill under the Alps. Custom fasteners solved the shear load.",
        estimated_duration_sec=Decimal("42.0"),
        is_active=True,
    )
    sb = Storyboard(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        script_version_id=sv.id,
        version_number=1,
        creative_treatment="Archival photo + crisp motion",
        pacing_notes="Fast hook",
    )
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="ai_generated",
        licensor_name="test",
        license_name="test_ai_visual",
        commercial_use_allowed=True,
        verified_by_owner=True,
    )
    db_session.add_all([sv, sb, rights])
    db_session.flush()

    from app.providers.storage_r2 import get_storage_provider

    storage = get_storage_provider(test_settings)
    wide_png = build_minimal_png(1600, 900, color=(235, 235, 235))
    img_key = f"productions/{prod.id}/scene1.png"
    storage.save_bytes(img_key, wide_png, content_type="image/png")
    img_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="scene_image",
        storage_backend=storage.backend_name,
        storage_key=img_key,
        mime_type="image/png",
        file_size_bytes=len(wide_png),
        width=1600,
        height=900,
        provider="openverse",
    )
    wav_bytes = build_silent_wav(6.0)
    wav_key = f"productions/{prod.id}/mixed.wav"
    storage.save_bytes(wav_key, wav_bytes, content_type="audio/wav")
    audio_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        rights_id=rights.id,
        asset_type="mixed_audio",
        storage_backend=storage.backend_name,
        storage_key=wav_key,
        mime_type="audio/wav",
        file_size_bytes=len(wav_bytes),
        duration_sec=Decimal("6.000"),
        provider="ffmpeg",
    )
    music_key = f"library/music/test_track.wav"
    storage.save_bytes(music_key, wav_bytes, content_type="audio/wav")
    music_asset = MediaAsset(
        owner_user_id=OWNER_ID,
        production_id=None,
        rights_id=rights.id,
        asset_type="music_track",
        storage_backend=storage.backend_name,
        storage_key=music_key,
        mime_type="audio/wav",
        file_size_bytes=len(wav_bytes),
        provider="openverse",
    )
    # Force rights.source_type for music asset to public_domain
    music_rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="public_domain",
        licensor_name="Test Artist",
        license_name="CC0 1.0",
        commercial_use_allowed=True,
        verified_by_owner=True,
    )
    db_session.add_all([img_asset, audio_asset, music_rights])
    db_session.flush()
    music_asset.rights_id = music_rights.id
    db_session.add(music_asset)
    db_session.flush()

    cap_asset, _ = CaptionWorker(db_session, test_settings).generate_captions(
        prod, sv, audio_asset, use_faster_whisper=False
    )

    sc1 = ProductionScene(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=1,
        duration_sec=Decimal("6.0"),
        narrative_purpose="Hook",
        visual_description="Wide tunnel shot",
        generation_prompt="Wide Alpine tunnel bore",
        camera_direction="zoom_in",
        lighting="cool",
        aspect_ratio="9:16",
        narration_segment="One tiny bolt froze a billion dollar drill.",
        on_screen_text=None,
        transition="cut",
        visual_type="licensed_stock",
        selected_asset_id=img_asset.id,
    )
    sc2 = ProductionScene(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        storyboard_id=sb.id,
        scene_number=2,
        duration_sec=Decimal("5.0"),
        narrative_purpose="Development",
        visual_description="Detail shot",
        generation_prompt="Titanium shear bolt close-up",
        camera_direction="zoom_in",
        lighting="dramatic",
        aspect_ratio="9:16",
        narration_segment="Custom fasteners solved the shear load.",
        on_screen_text="SHEAR LOAD",
        transition="cut",
        visual_type="licensed_stock",
        selected_asset_id=img_asset.id,
    )
    db_session.add_all([sc1, sc2])
    db_session.commit()

    # Simulate bright luminance probe even on host where ffmpeg might not be installed
    monkeypatch.setattr(
        "app.workers.ai_edit_director._measure_bottom_safezone_luminance",
        lambda *_a, **_kw: 0.72,
    )

    res = client.post(
        f"/api/v1/productions/{prod.id}/ai-optimize-edit",
        headers=owner_headers,
        json={"re_render": True, "use_mock": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["re_render_queued"] is True
    report = body["report"]
    assert report["overall_score"] >= 70
    assert report["youtube_policy_clear"] is True
    assert report["caption_style"]["border_style"] == 3
    assert report["caption_style"]["margin_v"] >= 340
    assert len(report["changes_applied"]) >= 3

    db_session.refresh(sc1)
    db_session.refresh(sc2)
    db_session.refresh(prod)
    assert float(sc1.duration_sec) <= 3.8  # Hook tightened automatically
    assert sc1.camera_direction == "pan_right"  # Wide landscape image given horizontal sweep
    assert sc2.camera_direction != sc1.camera_direction  # Consecutive motions diversified
    assert sc2.transition != sc1.transition  # Consecutive transitions diversified
    assert prod.music_asset_id == music_asset.id  # Library music auto-linked
    assert prod.contains_synthetic_media is True  # Synthetic flag auto-synced
    assert prod.state == ProductionState.VIDEO_EDITING.value  # Re-render queued

    # Verify captions.ass was recompiled with frosted dark backdrop box
    restyled_ass = storage.read_bytes(cap_asset.storage_key).decode("utf-8")
    assert ",3,12,0,2," in restyled_ass

    # Verify GET /productions/{id} includes latest_ai_edit_report
    detail_res = client.get(f"/api/v1/productions/{prod.id}", headers=owner_headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["latest_ai_edit_report"]["overall_score"] == report["overall_score"]
