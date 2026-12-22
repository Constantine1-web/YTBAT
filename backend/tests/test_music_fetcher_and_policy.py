"""Tests for Openverse royalty-free music fetcher and pre-upload YouTube policy/music risk scanner."""

import pytest

from app.core.exceptions import RightsVerificationError
from app.db.models import AssetRights, MediaAsset, Production, ScriptVersion
from app.workers.audio_worker import AudioWorker
from app.workers.music_fetcher import RoyaltyFreeMusicFetcher, assess_music_license_safety
from app.workers.policy_scanner import scan_production_policy_risk
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from tests.conftest import OWNER_ID


def test_music_license_safety_blocks_noncommercial_and_noderivs():
    assert assess_music_license_safety("cc0", "commercial", "wikimedia")["allowed"] is True
    assert assess_music_license_safety("by", "commercial", "freesound")["allowed"] is True
    assert assess_music_license_safety("by", "commercial", "freesound")["attribution_required"] is True
    assert assess_music_license_safety("by", "commercial", "freesound")["content_id_risk"] == "medium"

    assert assess_music_license_safety("by-nc", "noncommercial", "jamendo")["allowed"] is False
    assert assess_music_license_safety("by-nd", "commercial", "freesound")["allowed"] is False
    assert assess_music_license_safety("unknown", "", "web")["allowed"] is False


def test_fetcher_rejects_disallowed_license_and_registers_cc0(db_session, test_settings):
    fetcher = RoyaltyFreeMusicFetcher(db_session, settings=test_settings, use_mock=True)

    with pytest.raises(RightsVerificationError):
        fetcher.download_and_register(
            owner_user_id=OWNER_ID,
            track={"title": "NC Track", "license": "by-nc", "source": "jamendo", "url": "https://x.test/a.mp3"},
        )

    results = fetcher.search_tracks("suspense documentary", limit=3)
    assert len(results) == 1
    asset = fetcher.download_and_register(owner_user_id=OWNER_ID, track=results[0])
    assert asset.asset_type == "music_track"
    rights = db_session.get(AssetRights, asset.rights_id)
    assert rights is not None and rights.commercial_use_allowed is True


def test_policy_scanner_detects_high_risk_content_and_missing_attribution(db_session, seeded_channel):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Guaranteed cure doctors don't want you to know",
        working_topic="risky claim test",
        proposed_youtube_title="Guaranteed cure",
        proposed_youtube_description="Short description with no music credit",
        contains_synthetic_media=True,
    )
    db_session.add(prod)
    db_session.flush()

    sv = ScriptVersion(
        owner_user_id=OWNER_ID,
        production_id=prod.id,
        version_number=1,
        hook="This guaranteed cure works instantly.",
        context="ctx",
        development="dev",
        supporting_facts="facts",
        conclusion="end",
        full_narration="This guaranteed cure doctors don't want you to know.",
        is_active=True,
    )
    db_session.add(sv)

    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="explicitly_licensed",
        license_name="CC-BY-4.0",
        attribution_required=True,
        attribution_text='"Dark Pulse" by Composer X (CC-BY 4.0)',
        commercial_use_allowed=True,
        evidence_metadata={"content_id_risk": "medium"},
    )
    db_session.add(rights)
    db_session.flush()

    db_session.add(
        MediaAsset(
            owner_user_id=OWNER_ID,
            production_id=prod.id,
            rights_id=rights.id,
            asset_type="music_track",
            storage_backend="local",
            storage_key="music_library/test.mp3",
            mime_type="audio/mpeg",
        )
    )
    db_session.commit()

    report = scan_production_policy_risk(db_session, prod)
    assert report["overall_risk"] == "high"
    assert report["verdict"] == "blocked_policy_risk"
    assert len(report["content_flags"]) >= 1
    assert len(report["missing_attributions"]) == 1


def test_audio_worker_auto_fetches_music_when_library_empty(db_session, seeded_channel, test_settings):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Auto Music Test",
        working_topic="auto music",
    )
    db_session.add(prod)
    db_session.commit()
    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)

    AudioWorker(db_session, settings=test_settings, use_mock=True).generate_narration(prod, seeded_channel, script)
    music = db_session.query(MediaAsset).filter_by(owner_user_id=OWNER_ID, asset_type="music_track").all()
    assert len(music) == 1
