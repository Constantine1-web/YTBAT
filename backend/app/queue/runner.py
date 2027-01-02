"""Background worker runner polling PostgreSQL job queue with heartbeats and recovery."""

import argparse
import logging
import os
import socket
import threading
import time
from uuid import UUID

from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.db.session import get_session_factory, init_db_for_dev
from app.queue.postgres_queue import PostgresJobQueue

logger = logging.getLogger("ytbat.worker")


def process_job_dispatch(job_id: UUID) -> None:
    """Route a claimed job to the central production orchestrator."""
    from app.workers.orchestrator import ProductionOrchestrator

    factory = get_session_factory()
    with factory() as db:
        orchestrator = ProductionOrchestrator(db)
        orchestrator.execute_job(job_id)


def run_worker_loop(stop_event: threading.Event | None = None, lane: str | None = None) -> None:
    """Main worker loop supporting two-lane claiming ('fast' / 'render' / all), heartbeats, and recovery."""
    settings = get_settings()
    init_db_for_dev()
    active_lane = lane if lane in {"fast", "render"} else None
    worker_id = f"{socket.gethostname()}-{os.getpid()}-{active_lane or 'all'}"
    logger.info("Starting production worker %s (lane=%s)", worker_id, active_lane or "all")

    factory = get_session_factory()
    last_recovery = 0.0
    last_maintenance = 0.0
    transient_failures = 0

    def _sleep_backoff(exc: Exception, phase: str) -> None:
        nonlocal transient_failures
        transient_failures += 1
        delay = min(15.0, float(2 ** min(transient_failures - 1, 4)))
        logger.warning(
            "Transient DB error during %s (%s); retrying in %.1fs (streak=%d)",
            phase,
            str(exc).splitlines()[0][:180],
            delay,
            transient_failures,
        )
        time.sleep(delay)

    while stop_event is None or not stop_event.is_set():
        now = time.monotonic()
        if now - last_recovery >= 30.0:
            try:
                with factory() as db:
                    recovered = PostgresJobQueue(db).recover_abandoned()
                    if recovered:
                        logger.warning("Recovered %d abandoned jobs", recovered)
                last_recovery = now
                transient_failures = 0
            except OperationalError as exc:
                _sleep_backoff(exc, "recover_abandoned")
                continue

        if now - last_maintenance >= 300.0:
            try:
                from app.workers.autopilot_scheduler import AutopilotSchedulerWorker

                with factory() as m_db:
                    tick_res = AutopilotSchedulerWorker(m_db).run_maintenance_tick()
                    if (
                        tick_res.get("scheduled_published_synced")
                        or tick_res.get("expired_assets_pruned")
                        or tick_res.get("autopilot_pitched")
                    ):
                        logger.info("Autopilot maintenance tick summary: %s", tick_res)
            except OperationalError as exc:
                _sleep_backoff(exc, "maintenance_tick")
                continue
            except Exception:
                logger.exception("Autopilot periodic maintenance tick encountered an error")
            last_maintenance = now

        try:
            with factory() as db:
                queue = PostgresJobQueue(db)
                job = queue.claim_next(worker_id, lease_seconds=settings.queue_lease_seconds, lane=active_lane)
            transient_failures = 0
        except OperationalError as exc:
            _sleep_backoff(exc, "claim_next")
            continue

        if job is None:
            time.sleep(settings.queue_poll_interval_seconds)
            continue

        hb_stop = threading.Event()

        def _heartbeat_loop():
            interval = max(10.0, settings.queue_lease_seconds / 3.0)
            while not hb_stop.wait(interval):
                try:
                    with factory() as hb_db:
                        PostgresJobQueue(hb_db).heartbeat(
                            job.id, worker_id, lease_seconds=settings.queue_lease_seconds
                        )
                except Exception:
                    logger.exception("Heartbeat failed for job %s", job.id)

        hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True)
        hb_thread.start()
        try:
            process_job_dispatch(job.id)
            with factory() as db:
                PostgresJobQueue(db).complete(job.id, worker_id)
        except Exception as exc:
            from app.workers.render_control import RenderSlotUnavailableError

            if isinstance(exc, RenderSlotUnavailableError):
                # Requeue cleanly without penalizing attempt_count or failing the production
                logger.info("Render slot busy for job %s; requeueing in 15s.", job.id)
                with factory() as db:
                    from datetime import datetime, timedelta, timezone
                    from app.db.models import ProductionJob

                    j = db.get(ProductionJob, job.id)
                    if j is not None:
                        j.status = "pending"
                        j.locked_by = None
                        j.lease_expires_at = None
                        j.attempt_count = max(0, (j.attempt_count or 1) - 1)
                        j.available_at = datetime.now(timezone.utc) + timedelta(seconds=15)
                        j.last_error = str(exc)[:300]
                        db.commit()
            else:
                logger.exception("Job %s failed: %s", job.id, exc)
                with factory() as db:
                    PostgresJobQueue(db).fail(job.id, worker_id, str(exc))
        finally:
            hb_stop.set()
            hb_thread.join(timeout=2.0)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="YTBAT PostgreSQL background job worker")
    parser.add_argument("--lane", choices=["all", "fast", "render"], default=os.getenv("WORKER_LANE", "all"))
    args = parser.parse_args()
    run_worker_loop(lane=None if args.lane == "all" else args.lane)
