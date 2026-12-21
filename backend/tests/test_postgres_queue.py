"""PostgreSQL-backed job queue tests: claiming, leases, heartbeats, backoff retries, and recovery."""

from datetime import datetime, timedelta, timezone

from app.queue.postgres_queue import PostgresJobQueue
from tests.conftest import OWNER_ID


def test_enqueue_claim_heartbeat_and_complete(db_session):
    q = PostgresJobQueue(db_session)
    j1 = q.enqueue(OWNER_ID, "run_pipeline", {"step": 1}, idempotency_key="k1")
    j1_dup = q.enqueue(OWNER_ID, "run_pipeline", {"step": 1}, idempotency_key="k1")
    assert j1.id == j1_dup.id

    claimed = q.claim_next("worker-a", lease_seconds=60)
    assert claimed is not None
    assert claimed.id == j1.id
    assert claimed.status == "active"
    assert claimed.attempt_count == 1

    assert q.heartbeat(claimed.id, "worker-a", lease_seconds=90) is True
    q.complete(claimed.id, "worker-a")
    db_session.refresh(claimed)
    assert claimed.status == "completed"


def test_job_failure_backoff_and_abandoned_lease_recovery(db_session):
    q = PostgresJobQueue(db_session)
    job = q.enqueue(OWNER_ID, "run_pipeline", {}, max_attempts=2)

    claimed = q.claim_next("worker-1", lease_seconds=10)
    assert claimed is not None

    # Simulate crashed worker with expired lease
    claimed.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.commit()

    recovered = q.recover_abandoned()
    assert recovered == 1
    db_session.refresh(claimed)
    assert claimed.status == "pending"

    # Re-claim and exhaust remaining attempt
    claimed2 = q.claim_next("worker-2", lease_seconds=10)
    assert claimed2 is not None and claimed2.attempt_count == 2
    failed = q.fail(claimed2.id, "worker-2", "Provider timeout")
    assert failed.status == "failed"
