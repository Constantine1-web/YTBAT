"""Asset rights validation and Quality Assurance report tests."""

from decimal import Decimal
import pytest

from app.core.exceptions import RightsVerificationError
from app.db.models import AssetRights, MediaAsset, Production
from app.workers.audio_worker import AudioWorker
from app.workers.qa_worker import QualityAssuranceWorker
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from app.workers.video_worker import VideoGenerationWorker
from app.workers.visual_director import VisualDirectorWorker
from tests.conftest import OWNER_ID


def test_unlicensed_music_track_rejected(db_session, test_settings):
    bad_rights = AssetRights(
        owner_user_id=OWNER_ID,
        source_type="explicitly_licensed",
        license_name="Non-commercial personal only",
        commercial_use_allowed=False,
    )
    db_session.add(bad_rights)
    db_session.flush()

    bad_track = MediaAsset(
        owner_user_id=OWNER_ID,
        rights_id=bad_rights.id,
        asset_type="music_track",
        storage_backend="local",
        storage_key="music/unlicensed.mp3",
        mime_type="audio/mpeg",
    )
    db_session.add(bad_track)
    db_session.commit()

    worker = AudioWorker(db_session, settings=test_settings, use_mock=True)
    with pytest.raises(RightsVerificationError):
        worker.validate_music_rights(bad_track.id)


def test_qa_report_flags_missing_final_video_and_records_synthetic_disclosure(db_session, seeded_channel, test_settings):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="QA Inspection Test",
        working_topic="QA checks",
        originality_score=Decimal("87.5"),
        editorial_verdict="approved",
    )
    db_session.add(prod)
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(prod)
    script = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    storyboard, _ = VisualDirectorWorker(db_session, use_mock=True).create_storyboard(prod, seeded_channel, script)
    VideoGenerationWorker(db_session, settings=test_settings, use_mock=True).run_for_production(prod, storyboard.id)

    report = QualityAssuranceWorker(db_session, settings=test_settings).inspect(prod)
    assert report.overall_passed is False
    assert any("Final rendered video" in issue for issue in report.issues)
    assert report.synthetic_media_recommended is True
    assert "human owner review" in report.advisory_notice.lower()
