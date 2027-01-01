"""Database schema, foreign key, and constraint integrity tests."""

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.db.models import AssetRights, ContentIdea, MediaAsset, Production
from tests.conftest import OWNER_ID


def test_all_required_tables_exist(db_session):
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    required = {
        "channel_profiles",
        "content_ideas",
        "research_sources",
        "factual_claims",
        "productions",
        "script_versions",
        "storyboards",
        "production_scenes",
        "media_assets",
        "asset_rights",
        "generation_jobs",
        "production_jobs",
        "agent_runs",
        "quality_reports",
        "approval_events",
        "youtube_uploads",
        "usage_ledger",
        "audit_logs",
    }
    assert required.issubset(tables)


def test_foreign_key_restrict_prevents_deleting_referenced_rights(db_session, seeded_channel):
    rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="channel_owned",
        license_name="Owned",
        commercial_use_allowed=True,
    )
    db_session.add(rights)
    db_session.flush()

    asset = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=rights.id,
        asset_type="music_track",
        storage_backend="local",
        storage_key="music/test.mp3",
        mime_type="audio/mpeg",
    )
    db_session.add(asset)
    db_session.commit()

    db_session.delete(rights)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_target_duration_check_constraint(db_session, seeded_channel):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Too Long Production",
        working_topic="Invalid duration",
        target_duration_sec=7201,  # exceeds 7200s DB headroom ceiling (app enforces 1800s Long-Form v1)
    )
    db_session.add(prod)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
