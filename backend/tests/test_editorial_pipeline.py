"""Editorial Engine tests: research sources, claim verification, 100-pt originality scorecard, and script versioning."""

from app.db.models import Production
from app.workers.editorial_worker import EditorialIntelligenceWorker, ORIGINALITY_THRESHOLD
from app.workers.research_worker import ResearchWorker
from app.workers.scriptwriter import ScriptwriterWorker
from tests.conftest import OWNER_ID


def test_research_editorial_scorecard_and_script_versioning(db_session, seeded_channel):
    prod = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Submarine Fiber Cables",
        working_topic="How submarine fiber-optic cables survive abyssal trenches",
    )
    db_session.add(prod)
    db_session.commit()

    sources, claims = ResearchWorker(db_session, use_mock=True).run(prod)
    assert len(sources) >= 2
    assert any(c.verification_status == "verified" for c in claims)

    assessment = EditorialIntelligenceWorker(db_session, use_mock=True).evaluate(prod, seeded_channel)
    assert assessment.total_score >= ORIGINALITY_THRESHOLD
    assert assessment.verdict == "approved"
    assert "monetisation" not in assessment.advisory_label.lower() or "not a youtube monetization" in assessment.advisory_label.lower()

    v1 = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel)
    v2 = ScriptwriterWorker(db_session, use_mock=True).generate_script(prod, seeded_channel, revision_notes="Tighten hook")
    db_session.refresh(v1)
    assert v1.version_number == 1 and v1.is_active is False
    assert v2.version_number == 2 and v2.is_active is True


def test_duplicate_topic_penalized_in_originality_scorecard(db_session, seeded_channel):
    prior = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Deep Sea Fiber Cables",
        working_topic="submarine fiber optic cables ocean trenches",
    )
    candidate = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Submarine Fiber Optic Cables Again",
        working_topic="submarine fiber optic cables ocean trenches",
    )
    db_session.add_all([prior, candidate])
    db_session.commit()

    ResearchWorker(db_session, use_mock=True).run(candidate)
    assessment = EditorialIntelligenceWorker(db_session, use_mock=True).evaluate(candidate, seeded_channel)
    assert assessment.breakdown["distinction_from_previous"] <= 2.0
