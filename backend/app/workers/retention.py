"""Clean-master retention sweep (Decision B: 30d post-publish / 7d superseded grace unless pinned)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import AuditLog, MediaAsset, Production, ProductionJob, RenderCheckpoint
from app.providers.storage_r2 import get_storage_provider

logger = logging.getLogger("ytbat.retention")


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def sweep_clean_masters(
    db: Session,
    *,
    dry_run: bool = True,
    now: datetime | None = None,
    storage: Any = None,
    owner_user_id: UUID | None = None,
    active_retention_days: int | None = None,
    superseded_grace_days: int | None = None,
) -> dict[str, Any]:
    """Evaluate and optionally prune eligible clean_master artifacts safely.

    Protections (never pruned):
      - Any asset where asset_type != 'clean_master'.
      - Pinned clean masters (pinned=True).
      - Assets referenced directly on Production FK columns.
      - Any clean master for a production with pending/active jobs.
      - Active (non-superseded) clean masters on non-PUBLISHED productions or < 30d after confirmed published_at.
      - Superseded clean masters still within the 7-day grace period OR referenced by an active checkpoint?
        (Superseded rows clear checkpoint.asset_id safely only when past 7d grace and no job is running.)
    """
    cfg = get_settings()
    ref_now = _to_utc(now) or datetime.now(timezone.utc)
    active_days = int(active_retention_days if active_retention_days is not None else cfg.clean_master_retention_days)
    grace_days = int(superseded_grace_days if superseded_grace_days is not None else cfg.clean_master_superseded_grace_days)
    active_storage = storage or get_storage_provider(cfg)

    stmt = select(MediaAsset).where(MediaAsset.asset_type == "clean_master")
    if owner_user_id is not None:
        stmt = stmt.where(MediaAsset.owner_user_id == owner_user_id)
    masters = list(db.scalars(stmt))

    # Active running/queued job production IDs
    running_prod_ids: set[UUID] = set(
        db.scalars(
            select(ProductionJob.production_id).where(
                ProductionJob.status.in_(["pending", "active"]),
                ProductionJob.production_id.is_not(None),
            )
        )
    )

    # All direct FK pointers on Productions
    fk_protected: set[UUID] = set()
    prods_by_id: dict[UUID, Production] = {}
    for p in db.scalars(select(Production)):
        prods_by_id[p.id] = p
        for col in (p.final_video_asset_id, p.thumbnail_asset_id, p.captions_asset_id, p.music_asset_id):
            if col is not None:
                fk_protected.add(col)

    eligible: list[dict[str, Any]] = []
    protected: list[dict[str, Any]] = []
    pruned_count = 0
    reclaimed_bytes = 0
    errors: list[str] = []

    for asset in masters:
        meta = asset.ffprobe_metadata if isinstance(asset.ffprobe_metadata, dict) else {}
        if meta.get("pruned_at"):
            continue
        prod = prods_by_id.get(asset.production_id) if asset.production_id else None
        sup_at = _to_utc(getattr(asset, "superseded_at", None))
        pub_at = _to_utc(getattr(prod, "published_at", None)) if prod else None

        reason: str | None = None
        if getattr(asset, "pinned", False):
            protected.append({"asset_id": str(asset.id), "reason": "pinned"})
            continue
        if asset.id in fk_protected:
            protected.append({"asset_id": str(asset.id), "reason": "production_fk_referenced"})
            continue
        if asset.production_id is not None and asset.production_id in running_prod_ids:
            protected.append({"asset_id": str(asset.id), "reason": "active_or_pending_job"})
            continue

        if sup_at is not None:
            if ref_now >= sup_at + timedelta(days=grace_days):
                reason = f"superseded_grace_elapsed_{grace_days}d"
            else:
                protected.append({"asset_id": str(asset.id), "reason": "superseded_within_grace"})
                continue
        elif prod is not None and prod.state == "PUBLISHED" and pub_at is not None:
            if ref_now >= pub_at + timedelta(days=active_days):
                reason = f"post_publish_retention_elapsed_{active_days}d"
            else:
                protected.append({"asset_id": str(asset.id), "reason": "post_publish_within_retention"})
                continue
        else:
            protected.append(
                {
                    "asset_id": str(asset.id),
                    "reason": f"non_published_state:{prod.state if prod else 'orphan'}",
                }
            )
            continue

        item = {
            "asset_id": str(asset.id),
            "production_id": str(asset.production_id) if asset.production_id else None,
            "storage_key": asset.storage_key,
            "file_size_bytes": int(asset.file_size_bytes or 0),
            "reason": reason,
        }
        eligible.append(item)

        if not dry_run:
            try:
                if asset.storage_backend == active_storage.backend_name and active_storage.exists(asset.storage_key):
                    active_storage.delete(asset.storage_key)
                # Clear checkpoint pointers referencing this pruned clean_master safely
                for cp in db.scalars(select(RenderCheckpoint).where(RenderCheckpoint.asset_id == asset.id)):
                    cp.asset_id = None
                    cp.updated_at = ref_now
                asset.ffprobe_metadata = {**meta, "pruned_at": ref_now.isoformat(), "prune_reason": reason}
                db.add(
                    AuditLog(
                        owner_user_id=asset.owner_user_id,
                        actor="retention_policy",
                        action="clean_master_pruned",
                        resource_type="media_asset",
                        resource_id=str(asset.id),
                        details={
                            "production_id": item["production_id"],
                            "storage_key": asset.storage_key,
                            "file_size_bytes": item["file_size_bytes"],
                            "reason": reason,
                        },
                    )
                )
                pruned_count += 1
                reclaimed_bytes += item["file_size_bytes"]
            except Exception as exc:
                msg = f"Failed pruning clean_master {asset.id}: {type(exc).__name__}: {exc}"
                logger.warning(msg)
                errors.append(msg)

    if not dry_run and pruned_count:
        db.commit()

    return {
        "dry_run": dry_run,
        "evaluated_at": ref_now.isoformat(),
        "active_retention_days": active_days,
        "superseded_grace_days": grace_days,
        "eligible_count": len(eligible),
        "protected_count": len(protected),
        "pruned_count": pruned_count,
        "reclaimed_bytes": reclaimed_bytes,
        "errors": errors,
        "eligible": eligible,
        "protected": protected,
    }
