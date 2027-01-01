"""EPIC 1B & 1E tests: audited asset unlink, CAPTIONING stage separation, and IQR-filtered rolling ETA ranges."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from app.db.models import AgentRun, AssetRights, AuditLog, ChannelProfile, MediaAsset, Production
from app.workers.progress import compute_pipeline_progress, compute_rolling_eta_range, filter_iqr_outliers
from tests.conftest import OWNER_ID


def _seed_prod_with_thumb(db_session, owner_id, state: str = "CANCELLED"):
    ch = ChannelProfile(
        owner_user_id=owner_id,
        channel_name="Test Channel",
        niche="Vox explainers",
        target_audience="Adults",
        editorial_direction="Evidence based",
    )
    db_session.add(ch)
    db_session.flush()
    rights = AssetRights(owner_user_id=owner_id, source_type="channel_owned", license_name="Owned")
    db_session.add(rights)
    db_session.flush()
    thumb = MediaAsset(
        owner_user_id=owner_id,
        rights_id=rights.id,
        asset_type="thumbnail",
        storage_backend="local",
        storage_key="productions/test/thumb.png",
        mime_type="image/png",
        file_size_bytes=1234,
    )
    db_session.add(thumb)
    db_session.flush()
    prod = Production(
        owner_user_id=owner_id,
        channel_id=ch.id,
        title="Test Short",
        working_topic="Testing unlink",
        state=state,
        thumbnail_asset_id=thumb.id,
    )
    db_session.add(prod)
    db_session.commit()
    return prod, thumb


def test_unlink_endpoint_enforces_state_and_writes_audit_log(client, db_session, owner_headers):
    owner_id = OWNER_ID
    prod_pub, _thumb_pub = _seed_prod_with_thumb(db_session, owner_id, state="PUBLISHED")
    r_denied = client.post(
        f"/api/v1/productions/{prod_pub.id}/assets/thumbnail/unlink",
        json={"reason": "Attempt unlink on published"},
        headers=owner_headers,
    )
    assert r_denied.status_code == 409

    prod_cancel = Production(
        owner_user_id=owner_id,
        channel_id=prod_pub.channel_id,
        title="Cancelled Short",
        working_topic="Draft cleanup",
        state="CANCELLED",
        thumbnail_asset_id=prod_pub.thumbnail_asset_id,
    )
    db_session.add(prod_cancel)
    db_session.commit()

    # Shared thumbnail referenced by prod_pub MUST be refused
    r_shared = client.post(
        f"/api/v1/productions/{prod_cancel.id}/assets/thumbnail/unlink",
        json={"reason": "Shared check"},
        headers=owner_headers,
    )
    assert r_shared.status_code == 409

    # Dedicated unshared thumbnail on CANCELLED production succeeds & writes AuditLog
    rights = AssetRights(owner_user_id=owner_id, source_type="channel_owned", license_name="Owned")
    db_session.add(rights)
    db_session.flush()
    solo_thumb = MediaAsset(
        owner_user_id=owner_id,
        rights_id=rights.id,
        asset_type="thumbnail",
        storage_backend="local",
        storage_key="productions/solo/thumb.png",
        mime_type="image/png",
        file_size_bytes=512,
    )
    db_session.add(solo_thumb)
    db_session.flush()
    prod_cancel.thumbnail_asset_id = solo_thumb.id
    db_session.commit()

    r_ok = client.post(
        f"/api/v1/productions/{prod_cancel.id}/assets/thumbnail/unlink",
        json={"reason": "Preparing to prune obsolete cancelled draft"},
        headers=owner_headers,
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "unlinked"
    db_session.refresh(prod_cancel)
    assert prod_cancel.thumbnail_asset_id is None
    audit = db_session.query(AuditLog).filter_by(action="production_asset_unlinked", resource_id=str(prod_cancel.id)).one()
    assert audit.details["previous_asset_id"] == str(solo_thumb.id)


def test_iqr_outlier_filter_and_min_sample_estimating(db_session):
    owner_id = OWNER_ID
    # Extreme 6340s cold/stall outlier is removed
    kept = filter_iqr_outliers([50, 55, 60, 62, 65, 70, 6340])
    assert 6340.0 not in kept

    # Fewer than 5 samples (e.g. kokoro_tts n=2) returns basis="estimating"
    now = datetime.now(timezone.utc)
    for idx, dur_s in enumerate((134, 298)):
        db_session.add(
            AgentRun(
                owner_user_id=owner_id,
                worker_name="audio_worker",
                stage="AUDIO_PRODUCTION",
                provider="kokoro_tts",
                status="completed",
                duration_ms=dur_s * 1000,
                input_summary={"output_format": "shorts_9x16", "is_cold_start": False},
                started_at=now - timedelta(seconds=dur_s + idx),
                completed_at=now - timedelta(seconds=idx),
            )
        )
    db_session.commit()
    eta_few = compute_rolling_eta_range(db_session, "AUDIO_PRODUCTION", provider="kokoro_tts", output_format="shorts_9x16")
    assert eta_few["basis"] == "estimating"
    assert eta_few["min_sec"] is None

    # 6 warm CAPTIONING runs + 1 cold_start outlier produce rolling_p50_p80 excluding cold run
    for idx, dur_s in enumerate((40, 45, 50, 55, 60, 65)):
        db_session.add(
            AgentRun(
                owner_user_id=owner_id,
                worker_name="caption_worker",
                stage="CAPTIONING",
                provider="local_faster_whisper",
                status="completed",
                duration_ms=dur_s * 1000,
                input_summary={"output_format": "shorts_9x16", "is_cold_start": False},
                started_at=now - timedelta(seconds=dur_s + idx),
                completed_at=now - timedelta(seconds=idx),
            )
        )
    db_session.add(
        AgentRun(
            owner_user_id=owner_id,
            worker_name="caption_worker",
            stage="CAPTIONING",
            provider="local_faster_whisper",
            status="completed",
            duration_ms=6340 * 1000,
            input_summary={"output_format": "shorts_9x16", "is_cold_start": True},
            started_at=now - timedelta(seconds=6400),
            completed_at=now,
        )
    )
    db_session.commit()
    eta_cap = compute_rolling_eta_range(db_session, "CAPTIONING", provider="local_faster_whisper", output_format="shorts_9x16")
    assert eta_cap["basis"] == "rolling_p50_p80"
    assert eta_cap["sample_count"] == 6
    assert 45 <= eta_cap["min_sec"] <= 60
    assert eta_cap["max_sec"] <= 70


def test_captioning_step_reported_separately_in_pipeline_progress():
    now = datetime.now(timezone.utc)
    prod = SimpleNamespace(
        state="AUDIO_PRODUCTION",
        previous_state="MEDIA_GENERATION",
        output_format="shorts_9x16",
        owner_user_id=None,
        created_at=now - timedelta(seconds=120),
        updated_at=now - timedelta(seconds=15),
    )
    runs = [
        SimpleNamespace(stage="CAPTIONING", status="running", started_at=now - timedelta(seconds=10), provider="local_faster_whisper"),
    ]
    prog = compute_pipeline_progress(prod, runs=runs, now=now)
    assert prog["current_stage_key"] == "CAPTIONING"
    assert any(s["key"] == "CAPTIONING" and s["status"] == "active" for s in prog["steps"])
    assert prog["eta_label"] == "Estimating…"
