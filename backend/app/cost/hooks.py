"""Reusable per-attempt CostEngine v2 reservation hooks for LLM and voice failover chains."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import threading
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.cost.engine import CostEngine, PreflightEstimate


@dataclass
class ProviderCostHooks:
    """Thread-safe hooks invoked around EVERY candidate model/provider attempt."""

    db: Session
    owner_user_id: UUID
    operation_type: str
    expected_units: Decimal | float | int
    production_id: UUID | None = None
    scope: str = "provider"
    is_mock: bool = False
    record_ledger: bool = True
    ttl_seconds: int = 600
    last_estimate: PreflightEstimate | None = field(default=None, init=False)
    last_reservation_id: UUID | None = field(default=None, init=False)
    last_winning_provider: str | None = field(default=None, init=False)
    last_winning_model: str | None = field(default=None, init=False)
    attempt_history: list[dict[str, Any]] = field(default_factory=list, init=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def preflight(self, provider: str, model: str, expected_units: Decimal | float | int | None = None) -> UUID:
        units = self.expected_units if expected_units is None else expected_units
        idemp_key = f"{self.scope}:{self.owner_user_id}:{provider}:{model}:{uuid4().hex}"
        engine = CostEngine(self.db)
        res, est = engine.acquire_reservation(
            idempotency_key=idemp_key,
            owner_user_id=self.owner_user_id,
            provider=provider,
            model=model,
            operation_type=self.operation_type,
            expected_units=units,
            production_id=self.production_id,
            is_mock=self.is_mock,
            ttl_seconds=self.ttl_seconds,
        )
        with self._lock:
            self.last_estimate = est
            self.last_reservation_id = res.id
            self.attempt_history.append(
                {
                    "provider": provider,
                    "model": est.model,
                    "reservation_id": str(res.id),
                    "classification": est.classification.value,
                    "status": "held",
                }
            )
        return res.id

    def settle(
        self,
        reservation_id: UUID,
        provider: str | None = None,
        model: str | None = None,
        actual_units: Decimal | float | int | None = None,
        actual_cost_usd: Decimal | float | None = None,
        generation_job_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        engine = CostEngine(self.db)
        engine.settle_reservation(
            reservation_id=reservation_id,
            actual_units=actual_units,
            actual_cost_usd=actual_cost_usd,
            generation_job_id=generation_job_id,
            metadata=metadata,
            record_ledger=self.record_ledger,
        )
        with self._lock:
            if provider:
                self.last_winning_provider = provider
            if model:
                self.last_winning_model = model
            for entry in reversed(self.attempt_history):
                if entry["reservation_id"] == str(reservation_id):
                    entry["status"] = "settled"
                    break

    def release(self, reservation_id: UUID, reason: str = "attempt_failed") -> None:
        engine = CostEngine(self.db)
        engine.release_reservation(reservation_id=reservation_id, reason=reason)
        with self._lock:
            for entry in reversed(self.attempt_history):
                if entry["reservation_id"] == str(reservation_id):
                    entry["status"] = "released"
                    entry["reason"] = reason[:200]
                    break
