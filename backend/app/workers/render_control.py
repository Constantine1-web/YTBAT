"""EPIC 3 render concurrency leases (with monotonic fencing), disk-space guard, and DAG checkpoints."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
from pathlib import Path
import shutil
from typing import Any
from uuid import UUID

from sqlalchemy import and_, select, text, update
from sqlalchemy.orm import Session

from app.db.models import MediaAsset, RenderCheckpoint, RenderSlotLease

logger = logging.getLogger("ytbat.render_control")


class RenderSlotUnavailableError(RuntimeError):
    """Raised when all host-level render slots are currently leased by another worker."""


class RenderFenceLostError(RuntimeError):
    """Raised when a worker attempts to promote/write assets after losing its fencing token."""


@dataclass(frozen=True)
class RenderSlotLeaseHandle:
    host_key: str
    slot_index: int
    worker_id: str
    fencing_token: int


def _fmt_dt_for_dialect(db: Session, dt: datetime) -> datetime | str:
    utc = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    if dialect == "sqlite":
        return utc.strftime("%Y-%m-%d %H:%M:%S.%f")
    return utc


class RenderSlotLeaseManager:
    """Host-level DB-coordinated render slot leases (no open transactions during FFmpeg!)."""

    @staticmethod
    def acquire(
        db: Session,
        *,
        host_key: str,
        worker_id: str,
        production_id: UUID | None = None,
        max_concurrency: int = 1,
        lease_seconds: int = 180,
        now: datetime | None = None,
    ) -> RenderSlotLeaseHandle:
        ref = now or datetime.now(timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        exp = ref + timedelta(seconds=max(30, int(lease_seconds)))
        now_p = _fmt_dt_for_dialect(db, ref)
        exp_p = _fmt_dt_for_dialect(db, exp)
        prod_p = str(production_id) if (production_id is not None and db.bind is not None and db.bind.dialect.name == "sqlite") else production_id
        # Strip dashes for SQLite UUID columns created by SQLAlchemy Uuid type
        if production_id is not None and db.bind is not None and db.bind.dialect.name == "sqlite":
            prod_p = production_id.hex

        cap = max(1, int(max_concurrency))
        for slot in range(cap):
            row = db.execute(
                text(
                    """
                    INSERT INTO render_slot_leases (
                        host_key, slot_index, fencing_token, worker_id, production_id,
                        lease_expires_at, heartbeat_at, updated_at
                    )
                    VALUES (:host_key, :slot_index, 1, :worker_id, :production_id, :exp, :now, :now)
                    ON CONFLICT (host_key, slot_index) DO UPDATE
                    SET
                        fencing_token = render_slot_leases.fencing_token + 1,
                        worker_id = EXCLUDED.worker_id,
                        production_id = EXCLUDED.production_id,
                        lease_expires_at = EXCLUDED.lease_expires_at,
                        heartbeat_at = EXCLUDED.heartbeat_at,
                        updated_at = EXCLUDED.updated_at
                    WHERE render_slot_leases.lease_expires_at <= :now
                    RETURNING fencing_token
                    """
                ),
                {
                    "host_key": host_key,
                    "slot_index": slot,
                    "worker_id": worker_id,
                    "production_id": prod_p,
                    "exp": exp_p,
                    "now": now_p,
                },
            ).fetchone()
            db.commit()
            if row is not None:
                return RenderSlotLeaseHandle(
                    host_key=host_key,
                    slot_index=slot,
                    worker_id=worker_id,
                    fencing_token=int(row[0]),
                )

        raise RenderSlotUnavailableError(
            f"All {cap} render slot(s) on host '{host_key}' are currently busy."
        )

    @staticmethod
    def heartbeat(
        db: Session,
        handle: RenderSlotLeaseHandle,
        *,
        lease_seconds: int = 180,
        now: datetime | None = None,
    ) -> bool:
        ref = now or datetime.now(timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        exp = ref + timedelta(seconds=max(30, int(lease_seconds)))
        res = db.execute(
            update(RenderSlotLease)
            .where(
                and_(
                    RenderSlotLease.host_key == handle.host_key,
                    RenderSlotLease.slot_index == handle.slot_index,
                    RenderSlotLease.worker_id == handle.worker_id,
                    RenderSlotLease.fencing_token == handle.fencing_token,
                    RenderSlotLease.lease_expires_at > ref,
                )
            )
            .values(lease_expires_at=exp, heartbeat_at=ref, updated_at=ref)
        )
        db.commit()
        return int(res.rowcount or 0) == 1

    @staticmethod
    def verify_fence(
        db: Session,
        handle: RenderSlotLeaseHandle,
        *,
        now: datetime | None = None,
    ) -> bool:
        ref = now or datetime.now(timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        row = db.scalar(
            select(RenderSlotLease).where(
                and_(
                    RenderSlotLease.host_key == handle.host_key,
                    RenderSlotLease.slot_index == handle.slot_index,
                    RenderSlotLease.worker_id == handle.worker_id,
                    RenderSlotLease.fencing_token == handle.fencing_token,
                    RenderSlotLease.lease_expires_at > ref,
                )
            )
        )
        return row is not None

    @staticmethod
    def release(
        db: Session,
        handle: RenderSlotLeaseHandle,
        *,
        now: datetime | None = None,
    ) -> bool:
        ref = now or datetime.now(timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        # Expire lease ONLY if we still own the exact fencing token (never clobber a new owner!)
        res = db.execute(
            update(RenderSlotLease)
            .where(
                and_(
                    RenderSlotLease.host_key == handle.host_key,
                    RenderSlotLease.slot_index == handle.slot_index,
                    RenderSlotLease.worker_id == handle.worker_id,
                    RenderSlotLease.fencing_token == handle.fencing_token,
                )
            )
            .values(lease_expires_at=ref - timedelta(seconds=1), updated_at=ref)
        )
        db.commit()
        return int(res.rowcount or 0) == 1


def check_disk_space_budget(
    target_dir: str | Path,
    *,
    expected_output_bytes: int,
    intermediate_bytes: int = 0,
    temp_bytes: int = 0,
    min_free_bytes: int = 2_147_483_648,
) -> dict[str, int]:
    """Verify free space covers expected output + intermediates + FFmpeg temp + configured floor."""
    path = Path(target_dir)
    path.mkdir(parents=True, exist_ok=True)
    free_bytes = int(shutil.disk_usage(path).free)
    required_bytes = (
        max(0, int(expected_output_bytes))
        + max(0, int(intermediate_bytes))
        + max(0, int(temp_bytes))
        + max(0, int(min_free_bytes))
    )
    if free_bytes < required_bytes:
        raise RuntimeError(
            f"Insufficient disk space for render in '{path}': "
            f"free={free_bytes / (1024**3):.2f} GB < required={required_bytes / (1024**3):.2f} GB "
            f"(floor={min_free_bytes / (1024**3):.2f} GB, work={(required_bytes - min_free_bytes) / (1024**2):.0f} MB)."
        )
    return {"free_bytes": free_bytes, "required_bytes": required_bytes}


def compute_scene_input_hash(
    *,
    asset_sha256: str | None,
    asset_type: str,
    target_duration_sec: float,
    camera_direction: str | None,
    transition: str | None,
    on_screen_text: str | None,
    zoom_intensity: float,
    vox_mode: bool,
    accent_hex: str,
    width: int,
    height: int,
    fps: int,
    format_profile_version: str,
) -> str:
    """Compute deterministic SHA-256 cache key for a single normalized scene clip."""
    payload = {
        "v": "scene_norm_v1",
        "asset_sha256": asset_sha256 or "",
        "asset_type": asset_type,
        "target_duration_sec": round(float(target_duration_sec), 3),
        "camera_direction": (camera_direction or "").strip().lower(),
        "transition": (transition or "").strip().lower(),
        "on_screen_text": (on_screen_text or "").strip(),
        "zoom_intensity": round(float(zoom_intensity), 3),
        "vox_mode": bool(vox_mode),
        "accent_hex": accent_hex,
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
        "format_profile_version": format_profile_version,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def lookup_reusable_checkpoint(
    db: Session,
    *,
    production_id: UUID,
    stage: str,
    input_hash: str,
    storage: Any,
) -> MediaAsset | None:
    """Return cached MediaAsset if checkpoint matches exact input_hash and file still exists on disk."""
    cp = db.scalar(
        select(RenderCheckpoint).where(
            and_(
                RenderCheckpoint.production_id == production_id,
                RenderCheckpoint.stage == stage,
                RenderCheckpoint.input_hash == input_hash,
            )
        )
    )
    if cp is None or cp.asset_id is None:
        return None
    asset = db.get(MediaAsset, cp.asset_id)
    if asset is None:
        return None
    meta = asset.ffprobe_metadata if isinstance(asset.ffprobe_metadata, dict) else {}
    if meta.get("pruned_at"):
        return None
    try:
        if not storage.exists(asset.storage_key):
            return None
        path = Path(storage.get_local_path(asset.storage_key))
        if not path.exists() or path.stat().st_size < 1024:
            return None
    except Exception:
        return None
    return asset


def upsert_checkpoint(
    db: Session,
    *,
    owner_user_id: UUID,
    production_id: UUID,
    scene_id: UUID | None,
    stage: str,
    input_hash: str,
    asset_id: UUID,
    format_profile_version: str,
    fencing_token: int | None,
    metadata: dict[str, Any] | None = None,
) -> RenderCheckpoint:
    """Idempotently record or update a verified render checkpoint."""
    existing = db.scalar(
        select(RenderCheckpoint).where(
            and_(
                RenderCheckpoint.production_id == production_id,
                RenderCheckpoint.stage == stage,
                RenderCheckpoint.input_hash == input_hash,
            )
        )
    )
    now = datetime.now(timezone.utc)
    if existing is None:
        existing = RenderCheckpoint(
            owner_user_id=owner_user_id,
            production_id=production_id,
            scene_id=scene_id,
            stage=stage,
            input_hash=input_hash,
            asset_id=asset_id,
            format_profile_version=format_profile_version,
            fencing_token=fencing_token,
            metadata_json=metadata or {},
            created_at=now,
            updated_at=now,
        )
        db.add(existing)
    else:
        existing.asset_id = asset_id
        existing.fencing_token = fencing_token
        existing.format_profile_version = format_profile_version
        existing.metadata_json = metadata or {}
        existing.updated_at = now
    db.flush()
    return existing
