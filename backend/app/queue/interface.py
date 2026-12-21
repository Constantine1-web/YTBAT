"""Modular JobQueue interface so PostgreSQL queue can later swap to Redis/Cloud Tasks without rewrites."""

from typing import Any, Protocol
from uuid import UUID

from app.db.models import ProductionJob


class JobQueue(Protocol):
    """Protocol for production background job queues."""

    def enqueue(
        self,
        owner_user_id: UUID,
        job_type: str,
        payload: dict[str, Any],
        production_id: UUID | None = None,
        priority: int = 100,
        max_attempts: int = 3,
        idempotency_key: str | None = None,
    ) -> ProductionJob:
        ...

    def claim_next(self, worker_id: str, lease_seconds: int = 120) -> ProductionJob | None:
        ...

    def heartbeat(self, job_id: UUID, worker_id: str, lease_seconds: int = 120) -> bool:
        ...

    def complete(self, job_id: UUID, worker_id: str) -> None:
        ...

    def fail(self, job_id: UUID, worker_id: str, error_message: str, retry_delay_seconds: int = 15) -> ProductionJob:
        ...

    def recover_abandoned(self) -> int:
        ...
