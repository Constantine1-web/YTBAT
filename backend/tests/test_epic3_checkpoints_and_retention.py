"""EPIC 3 tests: render slot leases/fencing, disk-space budget, scene checkpoints, preservation on failure, & clean-master retention."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from app.db.models import AssetRights, AuditLog, MediaAsset, Production, ProductionJob, RenderCheckpoint
from app.providers.storage_local import LocalStorageProvider
from app.workers.render_control import (
    RenderFenceLostError,
    RenderSlotLeaseManager,
    RenderSlotUnavailableError,
    check_disk_space_budget,
    compute_scene_input_hash,
    lookup_reusable_checkpoint,
    upsert_checkpoint,
)
from app.workers.retention import sweep_clean_masters
from tests.conftest import OWNER_ID


def _make_asset(db_session, storage, owner_id, prod_id, *, asset_type="clean_master", key="cm.mp4", pinned=False, superseded_at=None):
    rights = AssetRights(owner_user_id=owner_id, source_type="channel_owned", license_name="Owned")
    db_session.add(rights)
    db_session.flush()
    storage.save_bytes(key, b"0" * 2048, content_type="video/mp4")
    asset = MediaAsset(
        owner_user_id=owner_id,
        production_id=prod_id,
        rights_id=rights.id,
        asset_type=asset_type,
        storage_backend=storage.backend_name,
        storage_key=key,
        mime_type="video/mp4",
        file_size_bytes=2048,
        sha256="a" * 64,
        pinned=pinned,
        superseded_at=superseded_at,
        is_intermediate=asset_type in {"clean_master", "scene_normalized_clip"},
    )
    db_session.add(asset)
    db_session.commit()
    return asset


def test_render_slot_leases_enforce_host_concurrency_and_fencing(db_session, seeded_channel):
    prod = Production(owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="Lease Test", working_topic="t")
    db_session.add(prod)
    db_session.commit()
    t0 = datetime(2027, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    h1 = RenderSlotLeaseManager.acquire(
        db_session, host_key="host-a", worker_id="w1", production_id=prod.id, max_concurrency=1, lease_seconds=60, now=t0
    )
    assert h1.slot_index == 0 and h1.fencing_token == 1

    # Second container on same host MUST be blocked while MAX_RENDER_CONCURRENCY=1
    with pytest.raises(RenderSlotUnavailableError):
        RenderSlotLeaseManager.acquire(
            db_session, host_key="host-a", worker_id="w2", production_id=prod.id, max_concurrency=1, lease_seconds=60, now=t0 + timedelta(seconds=10)
        )

    # After expiry, w2 steals slot with incremented fencing_token=2; stale w1 fails verify_fence AND cannot release w2!
    h2 = RenderSlotLeaseManager.acquire(
        db_session, host_key="host-a", worker_id="w2", production_id=prod.id, max_concurrency=1, lease_seconds=60, now=t0 + timedelta(seconds=120)
    )
    assert h2.fencing_token == 2
    assert RenderSlotLeaseManager.verify_fence(db_session, h1, now=t0 + timedelta(seconds=125)) is False
    assert RenderSlotLeaseManager.verify_fence(db_session, h2, now=t0 + timedelta(seconds=125)) is True
    assert RenderSlotLeaseManager.release(db_session, h1, now=t0 + timedelta(seconds=125)) is False
    assert RenderSlotLeaseManager.verify_fence(db_session, h2, now=t0 + timedelta(seconds=125)) is True
    assert RenderSlotLeaseManager.release(db_session, h2, now=t0 + timedelta(seconds=125)) is True


def test_disk_space_budget_accounts_for_working_space_and_floor(tmp_path: Path):
    fake_usage = type("U", (), {"total": 10**10, "used": 10**9, "free": 2_200_000_000})()
    with patch("app.workers.render_control.shutil.disk_usage", return_value=fake_usage):
        # Floor alone (2 GB) passes, but floor + 300 MB working space MUST fail!
        with pytest.raises(RuntimeError, match="Insufficient disk space"):
            check_disk_space_budget(
                tmp_path,
                expected_output_bytes=100_000_000,
                intermediate_bytes=150_000_000,
                temp_bytes=50_000_000,
                min_free_bytes=2_147_483_648,
            )
        ok = check_disk_space_budget(
            tmp_path,
            expected_output_bytes=10_000_000,
            intermediate_bytes=10_000_000,
            temp_bytes=5_000_000,
            min_free_bytes=2_147_483_648,
        )
        assert ok["free_bytes"] >= ok["required_bytes"]


def test_scene_checkpoint_lookup_and_invalidation(db_session, seeded_channel, test_settings):
    storage = LocalStorageProvider(base_dir=test_settings.media_dir_path)
    prod = Production(owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="DAG", working_topic="d")
    db_session.add(prod)
    db_session.commit()

    clip = _make_asset(db_session, storage, OWNER_ID, prod.id, asset_type="scene_normalized_clip", key="norm/s1.mp4")
    h1 = compute_scene_input_hash(
        asset_sha256="abc", asset_type="scene_video", target_duration_sec=5.0,
        camera_direction="zoom_in", transition="crossfade", on_screen_text="TEST",
        zoom_intensity=0.12, vox_mode=True, accent_hex="#FACC15",
        width=1080, height=1920, fps=30, format_profile_version="1.0.0",
    )
    h2 = compute_scene_input_hash(
        asset_sha256="xyz", asset_type="scene_video", target_duration_sec=5.0,
        camera_direction="zoom_in", transition="crossfade", on_screen_text="TEST",
        zoom_intensity=0.12, vox_mode=True, accent_hex="#FACC15",
        width=1080, height=1920, fps=30, format_profile_version="1.0.0",
    )
    upsert_checkpoint(
        db_session, owner_user_id=OWNER_ID, production_id=prod.id, scene_id=None,
        stage="scene_norm", input_hash=h1, asset_id=clip.id, format_profile_version="1.0.0", fencing_token=1,
    )
    db_session.commit()

    assert lookup_reusable_checkpoint(db_session, production_id=prod.id, stage="scene_norm", input_hash=h1, storage=storage).id == clip.id
    assert lookup_reusable_checkpoint(db_session, production_id=prod.id, stage="scene_norm", input_hash=h2, storage=storage) is None


def test_clean_master_retention_30d_7d_pin_and_active_job_guards(client, db_session, owner_headers, seeded_channel, test_settings):
    storage = LocalStorageProvider(base_dir=test_settings.media_dir_path)
    now = datetime(2027, 2, 15, 12, 0, 0, tzinfo=timezone.utc)

    # 1. Published 35d ago -> eligible (unpinned)
    p_old = Production(
        owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="Old Pub", working_topic="t",
        state="PUBLISHED", published_at=now - timedelta(days=35),
    )
    # 2. Published 35d ago -> pinned -> protected!
    p_pin = Production(
        owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="Pinned Pub", working_topic="t",
        state="PUBLISHED", published_at=now - timedelta(days=35),
    )
    # 3. Published 15d ago -> within 30d -> protected!
    p_recent = Production(
        owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="Recent Pub", working_topic="t",
        state="PUBLISHED", published_at=now - timedelta(days=15),
    )
    # 4. Draft with superseded clean_masters (10d ago eligible, 3d ago protected)
    p_draft = Production(
        owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="Draft", working_topic="t",
        state="AWAITING_PRODUCTION_APPROVAL",
    )
    # 5. Published 40d ago WITH active job -> protected!
    p_busy = Production(
        owner_user_id=OWNER_ID, channel_id=seeded_channel.id, title="Busy Pub", working_topic="t",
        state="PUBLISHED", published_at=now - timedelta(days=40),
    )
    db_session.add_all([p_old, p_pin, p_recent, p_draft, p_busy])
    db_session.flush()
    db_session.add(ProductionJob(owner_user_id=OWNER_ID, production_id=p_busy.id, job_type="rebuild_captions", status="pending"))
    db_session.commit()

    cm_old = _make_asset(db_session, storage, OWNER_ID, p_old.id, key="cm_old.mp4")
    cm_pin = _make_asset(db_session, storage, OWNER_ID, p_pin.id, key="cm_pin.mp4", pinned=True)
    cm_recent = _make_asset(db_session, storage, OWNER_ID, p_recent.id, key="cm_recent.mp4")
    cm_sup_old = _make_asset(db_session, storage, OWNER_ID, p_draft.id, key="cm_sup_old.mp4", superseded_at=now - timedelta(days=10))
    cm_sup_new = _make_asset(db_session, storage, OWNER_ID, p_draft.id, key="cm_sup_new.mp4", superseded_at=now - timedelta(days=3))
    cm_draft_act = _make_asset(db_session, storage, OWNER_ID, p_draft.id, key="cm_draft_act.mp4")
    cm_busy = _make_asset(db_session, storage, OWNER_ID, p_busy.id, key="cm_busy.mp4")

    # Dry-run finds exactly cm_old and cm_sup_old without deleting files
    dry = sweep_clean_masters(db_session, dry_run=True, now=now, storage=storage)
    assert {e["asset_id"] for e in dry["eligible"]} == {str(cm_old.id), str(cm_sup_old.id)}
    assert dry["pruned_count"] == 0
    assert storage.exists("cm_old.mp4") and storage.exists("cm_sup_old.mp4")

    # Execute sweep
    real = sweep_clean_masters(db_session, dry_run=False, now=now, storage=storage)
    assert real["pruned_count"] == 2
    assert not storage.exists("cm_old.mp4") and not storage.exists("cm_sup_old.mp4")
    for keep_key in ("cm_pin.mp4", "cm_recent.mp4", "cm_sup_new.mp4", "cm_draft_act.mp4", "cm_busy.mp4"):
        assert storage.exists(keep_key)
    assert db_session.query(AuditLog).filter_by(action="clean_master_pruned").count() == 2

    # Pin toggle API + dry-run endpoint work cleanly
    r_unpin = client.patch(f"/api/v1/assets/{cm_pin.id}/pin", json={"pinned": False}, headers=owner_headers)
    assert r_unpin.status_code == 200 and r_unpin.json()["pinned"] is False
    r_sweep = client.post("/api/v1/assets/clean-masters/retention-sweep", json={"dry_run": True}, headers=owner_headers)
    assert r_sweep.status_code == 200 and r_sweep.json()["dry_run"] is True
