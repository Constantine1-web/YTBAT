"""Storyboard, scene media generation, failure isolation, regeneration caps, and storage adapter tests."""

from datetime import datetime, timedelta, timezone
import pytest

from app.core.exceptions import BudgetExceededError
from app.db.models import Production
from app.providers.storage_local import LocalStorageProvider, cleanup_expired_intermediates
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_scene_regeneration_preserves_sibling_assets_and_enforces_cap(db_session, seeded_channel, test_settings):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Atomic Clocks",
        working_topic="How atomic clocks prevent GPS drift",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    storyboard, scenes = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    assert len(scenes) >= 3

    worker = VideoGenerationWorker(db_session, settings=test_settings, use_mock=True)
    assets = worker.run_for_production(prod, storyboard.id)
    assert len(assets) == len(scenes)

    sibling_asset_id = scenes[1].selected_asset_id
    # Regenerate scene 0 twice (allowed cap=2)
    regen_1 = worker.generate_scene_asset(prod, scenes[0], is_regen=True)
    assert regen_1.id != assets[0].id
    db_session.refresh(scenes[1])
    assert scenes[1].selected_asset_id == sibling_asset_id

    worker.generate_scene_asset(prod, scenes[0], is_regen=True)
    # 3rd regen must fail with BudgetExceededError
    with pytest.raises(BudgetExceededError):
        worker.generate_scene_asset(prod, scenes[0], is_regen=True)


def test_storage_path_traversal_and_intermediate_expiration(db_session, seeded_channel, test_settings):
    storage = LocalStorageProvider(test_settings.local_media_directory, test_settings)
    with pytest.raises(ValueError):
        storage.save_bytes("../escape.txt", b"bad")

    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Storage Cleanup",
        working_topic="Retention",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    storyboard, _ = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    assets = VideoGenerationWorker(db_session, settings=test_settings, use_mock=True).run_for_production(prod, storyboard.id)

    # Mark first intermediate asset as expired
    assets[0].expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    db_session.commit()
    removed = cleanup_expired_intermediates(db_session, storage)
    assert removed == 1
    assert not storage.exists(assets[0].storage_key)
    assert storage.exists(assets[1].storage_key)
