"""Verification tests for YTBAT 3.0 speedups, batched inbox serialization, non-blocking pitch, and straight-through workflow."""

from uuid import UUID

from app.core.state_machine import ProductionState
from app.db.models import Production, ProductionJob, ResearchSource, ScriptVersion, Storyboard
from app.workers.orchestrator import ProductionOrchestrator
from tests.conftest import OWNER_ID


def test_batched_autopilot_inbox_accuracy(db_session, client, owner_headers, seeded_channel):
    """GET /api/v1/autopilot/inbox batches queries and groups scripts, reviews, and active runs identically."""
    p_script = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Script Waiting Short",
        working_topic="Voxel history of clocks",
        state=ProductionState.AWAITING_OWNER_ACTION.value,
    )
    p_review = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Final Review Ready Short",
        working_topic="Deep sea hydrothermal vents",
        state=ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
    )
    p_active = Production(
        owner_user_id=OWNER_ID,
        channel_id=seeded_channel.id,
        title="Active Pipeline Short",
        working_topic="Ancient Roman concrete",
        state=ProductionState.MEDIA_GENERATION.value,
    )
    db_session.add_all([p_script, p_review, p_active])
    db_session.flush()

    db_session.add(
        ScriptVersion(
            owner_user_id=OWNER_ID,
            production_id=p_script.id,
            version_number=1,
            is_active=True,
            hook="Hook line",
            context="Context line",
            development="Dev line",
            supporting_facts="Facts",
            conclusion="Outro",
            full_narration="Hook line Context line Dev line",
            estimated_duration_sec=50.0,
        )
    )
    db_session.add(
        ResearchSource(
            owner_user_id=OWNER_ID,
            production_id=p_script.id,
            title="Primary Study",
            url="https://example.org/study",
            source_tier="primary",
            credibility_score=92.0,
            summary="Key evidence.",
        )
    )
    db_session.add(
        Storyboard(
            owner_user_id=OWNER_ID,
            production_id=p_review.id,
            version_number=1,
            creative_treatment="3D voxel animation",
        )
    )
    db_session.commit()

    resp = client.get("/api/v1/autopilot/inbox", headers=owner_headers)
    assert resp.status_code == 200
    data = resp.json()

    script_ids = [c["id"] for c in data["scripts_to_approve"]]
    review_ids = [c["id"] for c in data["ready_for_upload"]]
    active_ids = [c["id"] for c in data["active_pipelines"]]

    assert str(p_script.id) in script_ids
    assert str(p_review.id) in review_ids
    assert str(p_active.id) in active_ids

    script_card = next(c for c in data["scripts_to_approve"] if c["id"] == str(p_script.id))
    assert script_card["has_script"] is True
    assert script_card["has_storyboard"] is False
    assert len(script_card["sources"]) == 1
    assert script_card["script"]["hook"] == "Hook line"


def test_non_blocking_pitch_and_straight_through_pipeline(
    db_session, client, owner_headers, seeded_channel
):
    """POST /api/v1/autopilot/pitch returns immediately with discover_topic_in_worker=True and pause_at_script=False."""
    resp = client.post(
        "/api/v1/autopilot/pitch",
        json={"seed_theme": "", "pause_at_script": False, "use_mock": True},
        headers=owner_headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["state"] == ProductionState.IDEA_CREATED.value
    assert body["pause_at_script"] is False
    assert body["discover_topic_in_worker"] is True

    job = db_session.get(ProductionJob, UUID(body["job_id"]))
    assert job is not None
    assert job.payload["pause_at_script"] is False
    assert job.payload["skip_storyboard_pause"] is True
    assert job.payload["discover_topic_in_worker"] is True

    # Running the job straight through should pause ONLY at Stage 1 Final Review (never auto-publish!)
    ProductionOrchestrator(db_session).execute_job(job.id)
    prod = db_session.get(Production, UUID(body["production_id"]))
    assert prod is not None
    assert prod.state == ProductionState.AWAITING_PRODUCTION_APPROVAL.value

    # Stage 2 public publish must remain strictly locked without approvals
    pub_resp = client.post(
        f"/api/v1/youtube/productions/{prod.id}/publish",
        headers=owner_headers,
    )
    assert pub_resp.status_code in (400, 403, 409)


def test_overview_single_query_aggregation(db_session, client, owner_headers, seeded_channel):
    """GET /api/v1/overview returns accurate counts via conditional aggregation."""
    db_session.add_all(
        [
            Production(
                owner_user_id=OWNER_ID,
                channel_id=seeded_channel.id,
                title="Active One",
                working_topic="Topic A",
                state=ProductionState.RESEARCHING.value,
            ),
            Production(
                owner_user_id=OWNER_ID,
                channel_id=seeded_channel.id,
                title="Awaiting One",
                working_topic="Topic B",
                state=ProductionState.AWAITING_PRODUCTION_APPROVAL.value,
            ),
            Production(
                owner_user_id=OWNER_ID,
                channel_id=seeded_channel.id,
                title="Published One",
                working_topic="Topic C",
                state=ProductionState.PUBLISHED.value,
            ),
        ]
    )
    db_session.commit()

    resp = client.get("/api/v1/overview", headers=owner_headers)
    assert resp.status_code == 200
    stats = resp.json()
    assert stats["total_productions"] >= 3
    assert stats["active_productions"] >= 1
    assert stats["awaiting_approval"] >= 1
    assert stats["published_shorts"] >= 1
